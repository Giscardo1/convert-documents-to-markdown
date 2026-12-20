"""Words of a Markdown text, normalized for comparing OCR readings, each with its position in the original text.

tokens(md, page) -> [Tok]: markup is skipped (HTML tags and comments, images, link targets, Markdown markers at
the start of a line), inline LaTeX becomes text (all its tokens share the span of the whole $...$), a number in
superscript is a "reference" (citation mark), hyphenation at a line end is rejoined. Standard library only (Python 3.9).
"""
import html
import re
import unicodedata
from collections import namedtuple

Tok = namedtuple("Tok", "text norm base kind start end page")

SYMBOLS = "≥≤±×µμ°%<>=→←↑↓"
_LATEX_SYMBOLS = {"geq": "≥", "ge": "≥", "geqslant": "≥", "leq": "≤", "le": "≤", "leqslant": "≤", "pm": "±",
                  "times": "×", "mu": "µ", "circ": "°", "%": "%", "rightarrow": "→", "to": "→", "leftarrow": "←",
                  "uparrow": "↑", "downarrow": "↓", "lt": "<", "gt": ">"}
_LATEX_ARG = re.compile(r"\\(?:dot|ddot|bar|hat|tilde|vec|mathrm|text|textrm|textit|textbf|mathbf|mathit|mathsf|"
                        r"operatorname|boldsymbol|underline|overline)\s*\{([^{}]*)\}")
_SUP_ON, _SUP_OFF = "\ue000", "\ue001"
_SUPERSCRIPTS = str.maketrans("\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079", "0123456789")
_LET = r"[^\W_\u00b2\u00b3\u00b9\u2070-\u2079]"
_NUM = r"\d+(?:[.,]\d+)*(?:[ \t]?[\u2013\u2014-][ \t]?\d+(?:[.,]\d+)*)?"
TOKEN = re.compile(
    r"(?P<ent>&(?:[A-Za-z]+|#\d+|#x[0-9A-Fa-f]+);)"
    r"|(?P<cmd>\\(?:geqslant|leqslant|geq|leq|ge|le|pm|times|mu|circ|rightarrow|leftarrow|uparrow|downarrow|lt|gt|to)"
    r"(?![A-Za-z])|\\%)"
    rf"|(?P<num>{_NUM})"
    r"|(?P<sup>[\u00b2\u00b3\u00b9\u2070-\u2079]+)"
    rf"|(?P<word>{_LET}(?:{_LET}|\u00ad)*(?:-[ \t]*\r?\n[ \t]*{_LET}+)*)"
    rf"|(?P<sym>[{re.escape(SYMBOLS)}])")
SPECIAL = re.compile(
    r"(?P<skip><!--\s*image\s*-->(?:[ \t]*\n\s*image[ \t]*$)?|<!--.*?-->|!\[[^\]]*\]\([^)]*\)|</?[A-Za-z][^<>]*>"
    r"|\]\([^)]*\))"   # a picture placeholder, with the lone 'image' that LightOnOCR through Docling writes after it
    r"|(?P<latex>\$\$.+?\$\$|\$[^$\n]+\$)"
    r"|(?P<marker>^[ \t]*(?:(?:>[ \t]+)+|#{1,6}[ \t]+|[-*+][ \t]+|\d+[.)][ \t]+))", re.S | re.M)
_LINE_BREAK = re.compile(r"-[ \t]*\r?\n[ \t]*")
_QUOTE = str.maketrans({"\u2019": "'", "\u2018": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-",
                        "\u03bc": "\u00b5"})


def norm_number(s):
    """'0,05' -> '0.05', '1–3' -> '1-3', no spaces: two spellings of one number compare equal."""
    s = s.translate(_QUOTE).replace(",", ".")
    return re.sub(r"[ \t\u00a0\u2009\u202f]", "", s)


def _norm(s):
    return unicodedata.normalize("NFC", s.replace("\u00ad", "")).casefold().translate(_QUOTE)


def _base(s):
    return unicodedata.normalize("NFC", "".join(c for c in unicodedata.normalize("NFD", s)
                                                 if unicodedata.category(c) != "Mn"))


def _from_match(m, start, end, page, superscript=False):
    """One Tok from a TOKEN match (positions given by the caller), or None."""
    g, t = m.lastgroup, m.group()
    if g == "ent":
        t = html.unescape(t)
        return Tok(t, t, t, "symbol", start, end, page) if t in SYMBOLS else None
    if g == "cmd":   # a LaTeX command written without $ (Marker writes \geq2)
        s = _LATEX_SYMBOLS.get(t[1:], t[1:])
        return Tok(t, s, s, "symbol", start, end, page)
    if g == "num":
        n = norm_number(t)
        return Tok(t, n, n, "reference" if superscript else "number", start, end, page)
    if g == "sup":
        n = t.translate(_SUPERSCRIPTS)
        return Tok(t, n, n, "reference", start, end, page)
    if g == "word":
        n = _norm(_LINE_BREAK.sub("", t))
        kind = "reference" if superscript and any(c.isdigit() for c in n) else "word"
        return Tok(t, n, _base(n), kind, start, end, page)
    n = t.translate(_QUOTE)
    return Tok(t, n, n, "symbol", start, end, page)


def _simple(md, a, b, page):
    out = []
    for m in TOKEN.finditer(md, a, b):
        tok = _from_match(m, m.start(), m.end(), page)
        if tok:
            out.append(tok)
    return out


def _latex_text(s):
    """LaTeX of a formula -> plain text; superscripts wrapped in private markers (citation marks, exponents)."""
    prev = None
    while prev != s:
        prev, s = s, _LATEX_ARG.sub(r"\1", s)
    s = re.sub(r"\^\{([^{}]*)\}|\^(\w)", lambda m: _SUP_ON + (m.group(1) or m.group(2)) + _SUP_OFF, s)
    s = re.sub(r"_\{([^{}]*)\}|_(\w)", lambda m: m.group(1) or m.group(2), s)
    s = re.sub(r"\\([A-Za-z]+|%)", lambda m: _LATEX_SYMBOLS.get(m.group(1), " "), s)
    s = re.sub(r"\\[,;: !]", " ", s)
    return s.replace("{", "").replace("}", "").replace("~", " ")


def _from_latex(m, page):
    body = m.group().strip("$")
    out, superscript = [], False
    for part in re.split(f"({_SUP_ON}|{_SUP_OFF})", _latex_text(body)):
        if part in (_SUP_ON, _SUP_OFF):
            superscript = part == _SUP_ON
            continue
        for t in TOKEN.finditer(part):
            tok = _from_match(t, m.start(), m.end(), page, superscript)
            if tok:
                out.append(tok)
    return out


def tokens(md, page=0):
    """Normalized tokens of a Markdown text; start/end index the original string (see module docstring)."""
    out, pos = [], 0
    for m in SPECIAL.finditer(md):
        out += _simple(md, pos, m.start(), page)
        if m.lastgroup == "latex":
            out += _from_latex(m, page)
        pos = m.end()
    return out + _simple(md, pos, len(md), page)
