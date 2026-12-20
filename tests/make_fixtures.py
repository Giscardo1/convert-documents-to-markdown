"""Creates the test PDFs in tests/fixture/ (run with the skill's .venv Python: Pillow and pypdfium2).

born_digital.pdf  2 pages with a text layer
scan.pdf          2 pages that are images only (text drawn by Pillow)
mixed.pdf         digital page 1, scanned page 1, digital page 2
scan_ocr.pdf      1 page: full-page image plus an invisible text layer (as scanners write it)
No copyrighted document is used: every text is written here. The sample text is Italian on purpose: the skill was
built for Italian documents and its rules check Italian accents.
"""
import io
import os
import textwrap

import pypdfium2 as pdfium
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixture")
TEXTS = [
    "Prova di conversione: il paziente di 34 anni pratica nuoto agonistico da dieci anni. Pressione 120/80 mmHg, "
    "frequenza 58 battiti al minuto, nessun sintomo riferito durante lo sforzo massimale.",
    "Seconda pagina: ECG a riposo nella norma; test da sforzo massimale senza aritmie. Idoneità concessa per dodici "
    "mesi con controllo ecocardiografico annuale e visita di verifica.",
]
FONTS = ["/System/Library/Fonts/Supplemental/Arial.ttf", "/Library/Fonts/Arial.ttf",
         "/System/Library/Fonts/Helvetica.ttc", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]


def character(size):
    for f in FONTS:
        if os.path.exists(f):
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def image_page(text):
    img = Image.new("RGB", (1240, 1754), "white")
    d, font, y = ImageDraw.Draw(img), character(34), 150
    for row in textwrap.wrap(text, 55):
        d.text((110, y), row, fill="black", font=font)
        y += 52
    return img.filter(ImageFilter.GaussianBlur(0.6))


def pdf_text(text, invisible=False):
    s = "BT /F1 12 Tf 16 TL 56 780 Td " + ("3 Tr " if invisible else "")
    for row in textwrap.wrap(text, 80):
        s += "(" + row.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ") Tj T* "
    return (s + "ET").encode("cp1252")


def write_pdf(path, pages):
    """pages: [(content stream, (jpeg, w, h) or None)] -> minimal valid A4 PDF with Helvetica."""
    objs = {1: b"<< /Type /Catalog /Pages 2 0 R >>",
            3: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"}
    kids, n = [], 4
    for content_, image in pages:
        page_n, cont_n, n, xobj = n, n + 1, n + 2, ""
        if image:
            jpg, w, h = image
            objs[n] = (b"<< /Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace /DeviceRGB "
                       b"/BitsPerComponent 8 /Filter /DCTDecode /Length %d >>\nstream\n" % (w, h, len(jpg))
                       + jpg + b"\nendstream")
            xobj, n = f" /XObject << /Im1 {n} 0 R >>", n + 1
        objs[page_n] = (f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R >>"
                        f"{xobj} >> /Contents {cont_n} 0 R >>").encode()
        objs[cont_n] = b"<< /Length %d >>\nstream\n" % len(content_) + content_ + b"\nendstream"
        kids.append(page_n)
    objs[2] = f"<< /Type /Pages /Kids [{' '.join(f'{k} 0 R' for k in kids)}] /Count {len(kids)} >>".encode()
    out, offs = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"), {}
    for k in sorted(objs):
        offs[k] = len(out)
        out += b"%d 0 obj\n" % k + objs[k] + b"\nendobj\n"
    xref, size = len(out), max(objs) + 1
    out += b"xref\n0 %d\n0000000000 65535 f \n" % size
    for k in range(1, size):
        out += b"%010d 00000 n \n" % offs[k]
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (size, xref)
    with open(path, "wb") as f:
        f.write(out)


def main():
    os.makedirs(HERE, exist_ok=True)
    write_pdf(os.path.join(HERE, "born_digital.pdf"), [(pdf_text(t), None) for t in TEXTS])
    imgs = [image_page(t) for t in TEXTS]
    imgs[0].save(os.path.join(HERE, "scan.pdf"), "PDF", resolution=150, save_all=True, append_images=imgs[1:])
    dig, scan, mix = (pdfium.PdfDocument(os.path.join(HERE, "born_digital.pdf")),
                      pdfium.PdfDocument(os.path.join(HERE, "scan.pdf")), pdfium.PdfDocument.new())
    mix.import_pages(dig, [0])
    mix.import_pages(scan, [0])
    mix.import_pages(dig, [1])
    mix.save(os.path.join(HERE, "mixed.pdf"))
    buf = io.BytesIO()
    imgs[0].save(buf, "JPEG", quality=85)
    write_pdf(os.path.join(HERE, "scan_ocr.pdf"),
               [(b"q 595 0 0 842 0 0 cm /Im1 Do Q " + pdf_text(TEXTS[0], invisible=True),
                 (buf.getvalue(), imgs[0].width, imgs[0].height))])
    imgs[0].save(os.path.join(HERE, "page.png"))


if __name__ == "__main__":
    main()
