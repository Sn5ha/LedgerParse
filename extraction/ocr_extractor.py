"""Image OCR with Tesseract (via pytesseract) and Pillow."""
import os

from dotenv import load_dotenv
import pytesseract
from pytesseract import Output
from PIL import Image, ImageOps

from .layout import words_to_lines  # noqa: E402

load_dotenv()

Image.MAX_IMAGE_PIXELS = 25_000_000  # protects against decompression bombs

if os.getenv("TESSERACT_CMD"):  # optional: path to tesseract on Windows
    pytesseract.pytesseract.tesseract_cmd = os.getenv("TESSERACT_CMD")

OCR_TIMEOUT = int(os.getenv("OCR_TIMEOUT", "30"))  # seconds per image
MIN_CONFIDENCE = 30  # Tesseract word confidence (0-100); lower = probably noise


class OCRError(Exception):
    pass


def preprocess(image: Image.Image) -> Image.Image:
    """Basic clean-up only: grayscale, auto-contrast, enlarge small images."""
    image = ImageOps.exif_transpose(image).convert("L")
    image = ImageOps.autocontrast(image)
    if image.width < 1200:
        scale = 1200 / image.width
        image = image.resize((1200, int(image.height * scale)), Image.LANCZOS)
    return image


def ocr_image(image: Image.Image) -> str:
    """Run Tesseract on a PIL image and return the text (one row per line)."""
    try:
        # psm 6 = "assume a single uniform block of text" - good for invoices.
        # image_to_data gives word positions, so we can keep column gaps.
        data = pytesseract.image_to_data(preprocess(image), config="--psm 6",
                                         output_type=Output.DICT, timeout=OCR_TIMEOUT)
    except pytesseract.TesseractNotFoundError:
        raise OCRError("Tesseract OCR is not installed on the server.")
    except RuntimeError:
        raise OCRError("OCR took too long and was stopped.")
    words = []
    for i, text in enumerate(data["text"]):
        if text.strip() and float(data["conf"][i]) >= MIN_CONFIDENCE:  # drop OCR noise
            x, y, w, h = (data[k][i] for k in ("left", "top", "width", "height"))
            words.append((x, y, x + w, y + h, text))
    return words_to_lines(words)


def extract_text_from_image(path: str) -> str:
    try:
        with Image.open(path) as img:
            img.load()
            return ocr_image(img)
    except OCRError:
        raise
    except Exception:
        raise OCRError("The image could not be read.")
