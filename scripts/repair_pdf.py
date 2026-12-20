#!/usr/bin/env python3
"""Pre-flight check and repair of one PDF before conversion (run with the skill's .venv: pypdfium2,
BSD-3/Apache-2.0). The original file is never modified: a repaired copy is written only when needed.

Usage: repair_pdf.py SRC COPY
A password, when one is needed, comes on standard input (never on the command line, never printed).
Prints one JSON line: {"status": ..., "pages": n, "copy": COPY or null, "encrypted": bool, "error": ...}
  intact          opens normally, no copy needed
  unlocked        copy and print restrictions only (owner password): copy written without them
  rebuilt         damaged internal structure (cross-reference table): copy rebuilt by PDFium
  decrypted       opened with the password given on stdin: copy written without encryption
  password        an opening password is needed
  wrong_password  the password given on stdin is wrong
  unreadable      no page can be opened (truncated download or corrupt file)
"""
import json
import os
import re
import sys

import pypdfium2 as pdfium


def structure_ok(path):
    """True if the file ends with %%EOF and its last startxref points at a cross-reference section."""
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        f.seek(max(0, size - 2048))
        tail = f.read()
        found = list(re.finditer(rb"startxref\s+(\d+)", tail))
        if b"%%EOF" not in tail or not found:
            return False
        off = int(found[-1].group(1))
        if off >= size:
            return False
        f.seek(off)
        head = f.read(64)
    return head.startswith(b"xref") or re.match(rb"\s*\d+\s+\d+\s+obj", head) is not None


def main(src, copy):
    pw = sys.stdin.read().rstrip("\r\n") if not sys.stdin.isatty() else ""
    rec = {"status": "intact", "pages": None, "copy": None, "encrypted": False, "error": ""}
    try:
        pdf = pdfium.PdfDocument(src, password=pw or None)
    except pdfium.PdfiumError as e:
        msg = str(e)
        rec["status"] = ("wrong_password" if pw else "password") if "password" in msg.lower() else "unreadable"
        rec["error"] = msg[:200]
        print(json.dumps(rec))
        return 0
    try:
        rec["pages"] = len(pdf)
        rec["encrypted"] = pdfium.raw.FPDF_GetSecurityHandlerRevision(pdf.raw) != -1
        damaged = not structure_ok(src)
        if rec["pages"] == 0:
            rec["status"] = "unreadable"
        elif rec["encrypted"] or damaged:
            pdf.save(copy, flags=pdfium.raw.FPDF_REMOVE_SECURITY)
            rec["copy"] = copy
            rec["status"] = "decrypted" if pw else "unlocked" if rec["encrypted"] else "rebuilt"
    except Exception as e:   # a copy that cannot be written leaves the original path in use
        rec["error"] = f"{type(e).__name__}: {str(e)[:150]}"
    finally:
        pdf.close()
    print(json.dumps(rec))
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("usage: repair_pdf.py SRC COPY", file=sys.stderr)
        sys.exit(2)
    sys.exit(main(sys.argv[1], sys.argv[2]))
