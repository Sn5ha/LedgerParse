"""PDF text extraction with PyMuPDF; falls back to OCR for scanned PDFs."""
import os

import pymupdf
from PIL import Image

from .layout import words_to_lines
from .ocr_extractor import OCRError, ocr_image

MAX_PAGES = int(os.getenv("MAX_PDF_PAGES", "5"))
MIN_TEXT_CHARS = 20  # fewer characters than this = "no meaningful text"


def _page_lines(page) -> str:
    """Rebuild text lines from word positions so a table row stays on one line."""
    words = [(w[0], w[1], w[2], w[3], w[4]) for w in page.get_text("words")]
    return words_to_lines(words)


def extract_text_from_pdf(path: str):
    """Return (text, method) where method is 'pdf_text' or 'ocr'."""
    try:
        with open(path, "rb") as f:
            data = f.read()
        # Open from memory bytes so failed opens never leave a locked file handle on Windows.
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception:
        raise OCRError("The PDF could not be opened (it may be corrupt or password protected).")
    with doc:
        if doc.needs_pass:
            raise OCRError("Password-protected PDFs are not supported.")
        pages = list(doc)[:MAX_PAGES]
        text = "\n".join(_page_lines(p) for p in pages)
        if len(text.strip()) >= MIN_TEXT_CHARS:
            return text, "pdf_text"
        # No real text layer -> scanned PDF: render each page to an image, then OCR.
        ocr_text = []
        for page in pages:
            pix = page.get_pixmap(dpi=200)
            img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            ocr_text.append(ocr_image(img))
        return "\n".join(ocr_text), "ocr"
