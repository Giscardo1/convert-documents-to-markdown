"""Emergency text salvage from a PDF that no parser can open (typically a truncated download).

Modern PDFs keep the page tree near the end of the file, so when the end is missing every parser
sees zero pages even though most page contents are still there. This module inflates the content
streams that survived and reads their text operators directly: plain text, no layout, no tables.
Two-byte (CID) strings are decoded with the ToUnicode maps that survived, else with the standard
TrueType glyph order (code + 29); a block whose result does not look like words is dropped, never kept
as gibberish. Standard library only."""
import re
import zlib

STREAM = re.compile(rb"stream\r?\n")
TOKEN = re.compile(rb"\((?:\\.|[^\\()])*\)|<[0-9A-Fa-f\s]*>|\[|\]|-?\d*\.?\d+|[A-Za-z'\"*]+")
NUM = re.compile(rb"-?\d*\.?\d+")
ESC = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f", b"(": b"(", b")": b")", b"\\": b"\\"}
WORD = re.compile(r"[^\W\d_][^\W\d_'’-]{1,24}[.,;:)]?")


def _literal(tok):
    s, out, i = tok[1:-1], bytearray(), 0
    while i < len(s):
        if s[i:i + 1] == b"\\" and i + 1 < len(s):
            m = re.match(rb"[0-7]{1,3}", s[i + 1:i + 4])
            if m:
                out.append(int(m.group(), 8) & 0xFF)
                i += 1 + len(m.group())
                continue
            if s[i + 1:i + 2] in (b"\n", b"\r"):        # line continuation
                i += 2
                continue
            out += ESC.get(s[i + 1:i + 2], s[i + 1:i + 2])
            i += 2
            continue
        out.append(s[i])
        i += 1
    return bytes(out)


def _hex(tok):
    h = re.sub(rb"\s", b"", tok[1:-1]).decode()
    return bytes.fromhex(h + ("0" if len(h) % 2 else ""))


def _two_byte(b):
    return len(b) >= 2 and len(b) % 2 == 0 and b[0::2].count(0) >= 0.6 * (len(b) // 2)


def _u16(h):
    try:
        return bytes.fromhex(h.decode()).decode("utf-16-be")
    except (ValueError, UnicodeDecodeError):
        return ""


def _cmaps(buffers):
    """ToUnicode maps (code -> text) found among the surviving streams."""
    maps = []
    for buf in buffers:
        if b"begincmap" not in buf:
            continue
        m = {}
        for sect in re.findall(rb"beginbfchar(.*?)endbfchar", buf, re.S):
            for a, b in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]*)>", sect):
                m[int(a, 16)] = _u16(b)
        for sect in re.findall(rb"beginbfrange(.*?)endbfrange", buf, re.S):
            for a, b, c in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(<[0-9A-Fa-f]*>|\[[^\]]*\])", sect):
                lo, hi = int(a, 16), int(b, 16)
                if not 0 <= hi - lo <= 65535:
                    continue
                if c[:1] == b"<":
                    first = _u16(c[1:-1])
                    for k in range(hi - lo + 1):
                        if first and ord(first[-1]) + k < 0x110000:
                            m[lo + k] = first[:-1] + chr(ord(first[-1]) + k)
                else:
                    for k, d in enumerate(re.findall(rb"<([0-9A-Fa-f]*)>", c)):
                        m[lo + k] = _u16(d)
        if m:
            maps.append(m)
    return maps


def _codes(b):
    return [b[i] << 8 | b[i + 1] for i in range(0, len(b) - 1, 2)]


def _wordlike(text):
    toks = text.split()
    return sum(bool(WORD.fullmatch(t)) for t in toks) / len(toks) if toks else 0.0


def _resolve(parts, cmaps):
    """Join a text block, choosing one decoding for all its two-byte strings."""
    cids = [p[1] for p in parts if isinstance(p, tuple)]
    decoders = [lambda codes: "".join(chr(c + 29) if 32 <= c + 29 <= 126 else "\ufffd" for c in codes)]
    if cids:
        codes = [c for b in cids for c in _codes(b)]
        hits = sorted(((sum(c in m for c in codes) / max(1, len(codes)), i) for i, m in enumerate(cmaps)), reverse=True)
        for hit, i in hits[:8]:
            if hit >= 0.9:
                decoders.append(lambda cs, m=cmaps[i]: "".join(m.get(c, "\ufffd") for c in cs))
    best, best_score = "", -1.0
    for dec in decoders:
        text = "".join(p if isinstance(p, str) else dec(_codes(p[1])) for p in parts)
        score = _wordlike(text) - text.count("\ufffd") / max(1, len(text))
        if score > best_score:
            best, best_score = text, score
        if not cids:
            break
    return best


def _part(b):
    return ("c", b) if _two_byte(b) else b.decode("latin-1")


def _blocks(buf):
    """Text blocks (BT ... ET) of one content stream, as lists of parts."""
    out, line, stack, arr, in_bt = [], [], [], None, False
    for m in TOKEN.finditer(buf):
        t = m.group()
        if t == b"[":
            arr = []
        elif t == b"]":
            if arr is not None:
                stack.append(("a", arr))
            arr = None
        elif arr is not None:
            if t[:1] == b"(":
                arr.append(_part(_literal(t)))
            elif t[:1] == b"<":
                arr.append(_part(_hex(t)))
            elif NUM.fullmatch(t):
                arr.append(float(t))
        elif t[:1] == b"(":
            stack.append(("s", _part(_literal(t))))
        elif t[:1] == b"<":
            stack.append(("s", _part(_hex(t))))
        elif NUM.fullmatch(t):
            stack.append(("n", float(t)))
        else:                                       # an operator acts on its operands, then they are cleared
            if t == b"BT":
                in_bt, line = True, []
            elif t == b"ET":
                in_bt = False
                if line:
                    out.append(line)
                line = []
            elif in_bt:
                top = stack[-1] if stack else None
                if t == b"Tj" and top and top[0] == "s":
                    line.append(top[1])
                elif t == b"TJ" and top and top[0] == "a":
                    for el in top[1]:
                        if isinstance(el, float):
                            if el < -180:           # a wide kern is a word space
                                line.append(" ")
                        else:
                            line.append(el)
                elif t in (b"'", b'"') and top and top[0] == "s":
                    line += ["\n", top[1]]
                elif t in (b"Td", b"TD"):
                    line.append("\n" if top and top[0] == "n" and top[1] != 0 else " ")
                elif t in (b"T*", b"Tm"):
                    line.append("\n")
            stack = []
    return out


def quality(text):
    toks = text.split()
    wl = _wordlike(text)
    return {"words": len(toks), "wordlike": round(wl, 3), "ok": len(toks) >= 50 and wl >= 0.5}


def salvage(data, limit=50_000_000):
    """Return (text, quality) for the raw bytes of a PDF that no parser can open."""
    buffers = []
    for m in STREAM.finditer(data):
        start = m.end()
        end = data.find(b"endstream", start)
        raw = data[start:end if end > 0 else len(data)]
        try:
            buf = zlib.decompressobj().decompress(raw, limit)
        except zlib.error:
            buf = raw if b"BT" in raw[:4096] else b""
        if b"BT" in buf or b"begincmap" in buf:
            buffers.append(buf)
    cmaps = _cmaps(buffers)
    kept = []
    for buf in buffers:
        if b"begincmap" in buf:
            continue
        for parts in _blocks(buf):
            text = _resolve(parts, cmaps)
            if not text.strip():
                continue
            good = sum(ch.isprintable() or ch in "\n\t" for ch in text) - text.count("\ufffd")
            if good < 0.9 * len(text):
                continue                            # undecodable block: drop it, never guess
            text = "".join(ch for ch in text if (ch.isprintable() or ch in "\n\t") and ch != "\ufffd")
            if len(text.split()) >= 4 and _wordlike(text) < 0.4:
                continue
            kept.append(text)
    text = re.sub(r"[ \t]+", " ", "\n".join(kept))
    text = re.sub(r"\n\s*\n\s*\n+", "\n\n", text).strip()
    return text, quality(text)
