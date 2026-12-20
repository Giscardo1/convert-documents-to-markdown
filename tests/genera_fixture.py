"""Creates the test PDFs in tests/fixture/ (run with the skill's .venv Python: Pillow and pypdfium2).

digitale.pdf      2 pages with a text layer
scansione.pdf     2 pages that are images only (text drawn by Pillow)
misto.pdf         digital page 1, scanned page 1, digital page 2
scansione_ocr.pdf 1 page: full-page image plus an invisible text layer (as scanners write it)
No copyrighted document is used: every text is written here.
"""
import io
import os
import textwrap

import pypdfium2 as pdfium
from PIL import Image, ImageDraw, ImageFilter, ImageFont

QUI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixture")
TESTI = [
    "Prova di conversione: il paziente di 34 anni pratica nuoto agonistico da dieci anni. Pressione 120/80 mmHg, "
    "frequenza 58 battiti al minuto, nessun sintomo riferito durante lo sforzo massimale.",
    "Seconda pagina: ECG a riposo nella norma; test da sforzo massimale senza aritmie. Idoneità concessa per dodici "
    "mesi con controllo ecocardiografico annuale e visita di verifica.",
]
FONTS = ["/System/Library/Fonts/Supplemental/Arial.ttf", "/Library/Fonts/Arial.ttf",
         "/System/Library/Fonts/Helvetica.ttc", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]


def carattere(size):
    for f in FONTS:
        if os.path.exists(f):
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def pagina_immagine(testo):
    img = Image.new("RGB", (1240, 1754), "white")
    d, font, y = ImageDraw.Draw(img), carattere(34), 150
    for riga in textwrap.wrap(testo, 55):
        d.text((110, y), riga, fill="black", font=font)
        y += 52
    return img.filter(ImageFilter.GaussianBlur(0.6))


def testo_pdf(testo, invisibile=False):
    s = "BT /F1 12 Tf 16 TL 56 780 Td " + ("3 Tr " if invisibile else "")
    for riga in textwrap.wrap(testo, 80):
        s += "(" + riga.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ") Tj T* "
    return (s + "ET").encode("cp1252")


def scrivi_pdf(path, pagine):
    """pagine: [(content stream, (jpeg, w, h) or None)] -> minimal valid A4 PDF with Helvetica."""
    objs = {1: b"<< /Type /Catalog /Pages 2 0 R >>",
            3: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"}
    kids, n = [], 4
    for contenuto, immagine in pagine:
        page_n, cont_n, n, xobj = n, n + 1, n + 2, ""
        if immagine:
            jpg, w, h = immagine
            objs[n] = (b"<< /Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace /DeviceRGB "
                       b"/BitsPerComponent 8 /Filter /DCTDecode /Length %d >>\nstream\n" % (w, h, len(jpg))
                       + jpg + b"\nendstream")
            xobj, n = f" /XObject << /Im1 {n} 0 R >>", n + 1
        objs[page_n] = (f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R >>"
                        f"{xobj} >> /Contents {cont_n} 0 R >>").encode()
        objs[cont_n] = b"<< /Length %d >>\nstream\n" % len(contenuto) + contenuto + b"\nendstream"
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
    os.makedirs(QUI, exist_ok=True)
    scrivi_pdf(os.path.join(QUI, "digitale.pdf"), [(testo_pdf(t), None) for t in TESTI])
    imgs = [pagina_immagine(t) for t in TESTI]
    imgs[0].save(os.path.join(QUI, "scansione.pdf"), "PDF", resolution=150, save_all=True, append_images=imgs[1:])
    dig, scan, mix = (pdfium.PdfDocument(os.path.join(QUI, "digitale.pdf")),
                      pdfium.PdfDocument(os.path.join(QUI, "scansione.pdf")), pdfium.PdfDocument.new())
    mix.import_pages(dig, [0])
    mix.import_pages(scan, [0])
    mix.import_pages(dig, [1])
    mix.save(os.path.join(QUI, "misto.pdf"))
    buf = io.BytesIO()
    imgs[0].save(buf, "JPEG", quality=85)
    scrivi_pdf(os.path.join(QUI, "scansione_ocr.pdf"),
               [(b"q 595 0 0 842 0 0 cm /Im1 Do Q " + testo_pdf(TESTI[0], invisibile=True),
                 (buf.getvalue(), imgs[0].width, imgs[0].height))])
    imgs[0].save(os.path.join(QUI, "pagina.png"))


if __name__ == "__main__":
    main()
