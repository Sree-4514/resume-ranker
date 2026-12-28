"""Cross-platform text extraction and multi-language OCR for PDF, DOCX, JPG, and PNG."""

from __future__ import annotations

import io
import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import pymupdf  # PyMuPDF
from docx import Document
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table
from docx.text.paragraph import Paragraph
from dotenv import load_dotenv
from PIL import Image, ImageOps

try:
    import pytesseract
except ImportError:  # pragma: no cover - optional fallback if package is missing
    pytesseract = None

PROJECT_DIR = Path(__file__).resolve().parent
ENV_PATH = PROJECT_DIR / ".env"
PROJECT_TESSDATA_DIR = PROJECT_DIR / "tessdata"
WINDOWS_DEFAULT_TESSERACT_CMD = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

MIN_TEXT_CHARS_PER_PDF_PAGE = 50
OCR_RENDER_DPI = 250
DEFAULT_OCR_LANG = "eng+tam+hin"


def _load_local_env() -> None:
    """Load local .env if present (taking priority over stale OS env vars)."""
    if ENV_PATH.is_file():
        load_dotenv(dotenv_path=ENV_PATH, override=True)


def _find_tesseract_cmd() -> str:
    """Locate the Tesseract executable across Windows, Linux (Streamlit Cloud), and macOS."""
    _load_local_env()

    env_cmd = os.getenv("TESSERACT_CMD", "").strip()
    if env_cmd and Path(env_cmd).is_file():
        return env_cmd

    which_cmd = shutil.which("tesseract")
    if which_cmd:
        return which_cmd

    if os.name == "nt" and Path(WINDOWS_DEFAULT_TESSERACT_CMD).is_file():
        return WINDOWS_DEFAULT_TESSERACT_CMD

    return env_cmd or which_cmd or ""


def configure_tesseract() -> str:
    """Configure pytesseract executable and prefer project-local tessdata if present."""
    cmd = _find_tesseract_cmd()
    if pytesseract is not None and cmd:
        pytesseract.pytesseract.tesseract_cmd = cmd

    if PROJECT_TESSDATA_DIR.is_dir() and any(PROJECT_TESSDATA_DIR.glob("*.traineddata")):
        os.environ["TESSDATA_PREFIX"] = str(PROJECT_TESSDATA_DIR)

    return cmd


def is_tesseract_available() -> tuple[bool, str]:
    """Return (available, path) safely without raising even when Tesseract is absent."""
    if pytesseract is None:
        return False, ""
    cmd = configure_tesseract()
    return bool(cmd and Path(cmd).is_file()), cmd


def get_available_ocr_languages() -> list[str]:
    """Return sorted list of usable OCR language codes (combining project + system tessdata)."""
    langs: set[str] = set()

    if PROJECT_TESSDATA_DIR.is_dir():
        for path in PROJECT_TESSDATA_DIR.glob("*.traineddata"):
            if path.stem != "osd":
                langs.add(path.stem)

    available, _ = is_tesseract_available()
    if available and pytesseract is not None:
        try:
            for code in pytesseract.get_languages(config=""):
                if code != "osd":
                    langs.add(code)
        except Exception:
            pass

    return sorted(langs)


def _resolve_ocr_languages(requested_lang: str) -> tuple[str, list[str]]:
    """Resolve requested 'eng+tam+hin' against installed traineddata files."""
    requested = [part.strip() for part in requested_lang.split("+") if part.strip()]
    if not requested:
        requested = ["eng"]

    available = set(get_available_ocr_languages())
    if not available:
        return "+".join(requested), []

    matched = [code for code in requested if code in available]
    missing = [code for code in requested if code not in available]

    if matched:
        return "+".join(matched), missing
    if "eng" in available:
        return "eng", missing
    return sorted(available)[0], missing


@dataclass
class ExtractionResult:
    """Extracted resume text and metadata."""

    filename: str
    text: str
    method: str
    page_count: int = 1
    ocr_pages: int = 0
    ocr_lang_used: str = ""
    warning: Optional[str] = None
    error: Optional[str] = None

    @property
    def word_count(self) -> int:
        return len(self.text.split()) if self.text else 0


def _clean_text(text: str) -> str:
    """Normalize whitespace while keeping line, section, and Unicode script breaks intact."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\u00a0", " ")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    cleaned = "\n".join(lines)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def _preprocess_for_ocr(image: Image.Image) -> Image.Image:
    """Lightly preprocess an image to improve OCR accuracy on English, Tamil, and Hindi."""
    img = ImageOps.exif_transpose(image)
    gray = ImageOps.grayscale(img)

    # Upscale small images so complex Tamil/Hindi ligatures stay sharp for Tesseract.
    if gray.width < 1400:
        scale = min(2.5, 1400 / max(gray.width, 1))
        new_size = (int(gray.width * scale), int(gray.height * scale))
        gray = gray.resize(new_size, Image.Resampling.LANCZOS)

    gray = ImageOps.autocontrast(gray)
    return gray


def _ocr_image_bytes(image_bytes: bytes, ocr_lang: str = DEFAULT_OCR_LANG) -> tuple[str, str, list[str]]:
    """Run pytesseract OCR on raw image bytes and return (text, lang_used, missing_langs)."""
    available, cmd = is_tesseract_available()
    if not available or pytesseract is None:
        raise FileNotFoundError(
            "Tesseract OCR is not installed in this environment "
            f"(checked PATH and '{cmd or WINDOWS_DEFAULT_TESSERACT_CMD}'). "
            "Digital PDFs and DOCX files still work; scanned PDFs and images require Tesseract."
        )

    lang_used, missing_langs = _resolve_ocr_languages(ocr_lang)
    with Image.open(io.BytesIO(image_bytes)) as img:
        processed = _preprocess_for_ocr(img)
        text = pytesseract.image_to_string(
            processed,
            lang=lang_used,
            config="--oem 3 --psm 3",
        )
    return text, lang_used, missing_langs


def _extract_pdf(filename: str, file_bytes: bytes, ocr_lang: str) -> ExtractionResult:
    """Extract text from PDF via PyMuPDF, falling back to multi-language OCR on scanned pages."""
    doc = pymupdf.open(stream=file_bytes, filetype="pdf")
    try:
        if doc.needs_pass:
            return ExtractionResult(
                filename=filename,
                text="",
                method="PDF (Encrypted)",
                page_count=doc.page_count,
                error="PDF is password-protected and cannot be read.",
            )

        page_texts: list[str] = []
        ocr_pages = 0
        text_pages = 0
        used_ocr_lang = ""
        missing_ocr_langs: list[str] = []
        zoom = OCR_RENDER_DPI / 72.0
        matrix = pymupdf.Matrix(zoom, zoom)

        for page_idx in range(doc.page_count):
            page = doc.load_page(page_idx)
            extracted = (page.get_text("text") or "").strip()

            if len(re.sub(r"\s+", "", extracted)) >= MIN_TEXT_CHARS_PER_PDF_PAGE:
                page_texts.append(extracted)
                text_pages += 1
            else:
                pix = page.get_pixmap(matrix=matrix, alpha=False)
                ocr_text, lang_used, missing = _ocr_image_bytes(pix.tobytes("png"), ocr_lang=ocr_lang)
                used_ocr_lang = lang_used
                for code in missing:
                    if code not in missing_ocr_langs:
                        missing_ocr_langs.append(code)
                ocr_text = ocr_text.strip()
                if ocr_text:
                    page_texts.append(ocr_text)
                elif extracted:
                    page_texts.append(extracted)
                ocr_pages += 1

        combined = _clean_text("\n\n".join(page_texts))
        if ocr_pages == 0:
            method = "PyMuPDF"
        elif text_pages == 0:
            method = f"OCR ({used_ocr_lang})" if used_ocr_lang else "OCR (PyMuPDF + pytesseract)"
        else:
            method = f"PyMuPDF + OCR ({used_ocr_lang})" if used_ocr_lang else "PyMuPDF + OCR"

        warning = None
        if missing_ocr_langs:
            warning = f"Missing OCR data: {', '.join(missing_ocr_langs)} (used {used_ocr_lang})"

        if not combined:
            return ExtractionResult(
                filename=filename,
                text="",
                method=method,
                page_count=doc.page_count,
                ocr_pages=ocr_pages,
                ocr_lang_used=used_ocr_lang,
                warning=warning,
                error="No readable text could be extracted from this PDF.",
            )

        return ExtractionResult(
            filename=filename,
            text=combined,
            method=method,
            page_count=doc.page_count,
            ocr_pages=ocr_pages,
            ocr_lang_used=used_ocr_lang,
            warning=warning,
        )
    finally:
        doc.close()


def _extract_docx(filename: str, file_bytes: bytes) -> ExtractionResult:
    """Extract UTF-8 text (including Tamil/Hindi) from DOCX paragraphs, tables, headers, and footers."""
    doc = Document(io.BytesIO(file_bytes))
    parts: list[str] = []

    for child in doc.element.body.iterchildren():
        if isinstance(child, CT_P):
            para = Paragraph(child, doc)
            text = para.text.strip()
            if text:
                parts.append(text)
        elif isinstance(child, CT_Tbl):
            table = Table(child, doc)
            for row in table.rows:
                row_cells: list[str] = []
                last_text: Optional[str] = None
                for cell in row.cells:
                    cell_text = re.sub(r"\s+", " ", cell.text).strip()
                    if cell_text and cell_text != last_text:
                        row_cells.append(cell_text)
                    last_text = cell_text
                if row_cells:
                    parts.append(" | ".join(row_cells))

    for section in doc.sections:
        for container in (section.header, section.footer):
            if container is None:
                continue
            for para in container.paragraphs:
                text = para.text.strip()
                if text and text not in parts:
                    parts.append(text)

    combined = _clean_text("\n".join(parts))
    if not combined:
        return ExtractionResult(
            filename=filename,
            text="",
            method="DOCX",
            error="No readable text found in this DOCX file.",
        )

    return ExtractionResult(
        filename=filename,
        text=combined,
        method="DOCX",
        page_count=1,
    )


def _extract_image(filename: str, file_bytes: bytes, ocr_lang: str) -> ExtractionResult:
    """Extract text from JPG/PNG images using multi-language pytesseract OCR."""
    raw_text, lang_used, missing = _ocr_image_bytes(file_bytes, ocr_lang=ocr_lang)
    text = _clean_text(raw_text)
    warning = None
    if missing:
        warning = f"Missing OCR data: {', '.join(missing)} (used {lang_used})"

    if not text:
        return ExtractionResult(
            filename=filename,
            text="",
            method=f"OCR ({lang_used})",
            page_count=1,
            ocr_pages=1,
            ocr_lang_used=lang_used,
            warning=warning,
            error="No readable text could be extracted from this image.",
        )

    return ExtractionResult(
        filename=filename,
        text=text,
        method=f"OCR ({lang_used})",
        page_count=1,
        ocr_pages=1,
        ocr_lang_used=lang_used,
        warning=warning,
    )


def extract_resume_text(
    filename: str,
    file_bytes: bytes,
    ocr_lang: str = DEFAULT_OCR_LANG,
) -> ExtractionResult:
    """Dispatch resume extraction by file extension."""
    ext = Path(filename).suffix.lower()
    try:
        if ext == ".pdf":
            return _extract_pdf(filename, file_bytes, ocr_lang=ocr_lang)
        if ext == ".docx":
            return _extract_docx(filename, file_bytes)
        if ext in {".jpg", ".jpeg", ".png"}:
            return _extract_image(filename, file_bytes, ocr_lang=ocr_lang)
        return ExtractionResult(
            filename=filename,
            text="",
            method="Unsupported",
            error=f"Unsupported file format '{ext}'. Upload PDF, DOCX, JPG, or PNG.",
        )
    except Exception as exc:
        return ExtractionResult(
            filename=filename,
            text="",
            method="Error",
            error=f"Failed to extract text: {exc}",
        )
