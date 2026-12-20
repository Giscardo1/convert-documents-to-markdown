"""Copy some pages of a PDF into a new PDF: extract_pages.py IN OUT 2,3,5 (pages numbered from 1).
Runs with the skill's .venv Python (pypdfium2, installed with Docling)."""
import sys

import pypdfium2 as pdfium


def main(argv):
    src, out, pages = argv[1], argv[2], [int(x) - 1 for x in argv[3].split(",")]
    doc, new = pdfium.PdfDocument(src), pdfium.PdfDocument.new()
    new.import_pages(doc, pages)
    new.save(out)


if __name__ == "__main__":
    main(sys.argv)
