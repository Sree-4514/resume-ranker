"""Text extraction and OCR utilities for PDF, DOCX, JPG, and PNG resumes."""

from __future__ import annotations

import io
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import pymupdf  # PyMuPDF
import pytesseract
from docx import Document
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table
from docx.text.paragraph import Paragraph
from dotenv import load_dotenv
from PIL import Image, ImageOps

load_dotenv()

DEFAULT_TESSERACT_CMD = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
MIN_TEXT_CHARS_PER_PDF_PAGE = 50
OCR_RENDER_DPI = 250


def configure_tesseract() -> str:
    """Configure pytesseract executable path from env or default Windows location."""
    cmd = os.getenv("TESSERACT_CMD", "").strip() or DEFAULT_TESSERACT_CMD
    pytesseract.pytesseract.tesseract_cmd = cmd
    return cmd


def is_tesseract_available() -> tuple[bool, str]:
    """Return whether Tesseract OCR executable exists and its configured path."""
    cmd = configure_tesseract()
    return Path(cmd).is_file(), cmd


@dataclass
class ExtractionResult:
    """Extracted resume text and metadata."""

    filename: str
    text: str
    method: str
    page_count: int = 1
    ocr_pages: int = 0
    error: Optional[str] = None

    @property
    def word_count(self) -> int:
        return len(self.text.split()) if self.text else 0


def _clean_text(text: str) -> str:
    """Normalize whitespace while keeping line and section breaks intact."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\u00a0", " ")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    cleaned = "\n".join(lines)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def _preprocess_for_ocr(image: Image.Image) -> Image.Image:
    """Lightly preprocess an image to improve pytesseract accuracy."""
    img = ImageOps.exif_transpose(image)
    gray = ImageOps.grayscale(img)

    # Upscale small images so Tesseract can read smaller fonts accurately.
    if gray.width < 1200:
        scale = min(2.5, 1200 / max(gray.width, 1))
        new_size = (int(gray.width * scale), int(gray.height * scale))
        gray = gray.resize(new_size, Image.Resampling.LANCZOS)

    gray = ImageOps.autocontrast(gray)
    return gray


def _ocr_image_bytes(image_bytes: bytes) -> str:
    """Run pytesseract OCR on raw image bytes."""
    available, cmd = is_tesseract_available()
    if not available:
        raise FileNotFoundError(
            f"Tesseract executable not found at: {cmd}. "
            "Install Tesseract-OCR or set TESSERACT_CMD in your .env file."
        )

    with Image.open(io.BytesIO(image_bytes)) as img:
        processed = _preprocess_for_ocr(img)
        return pytesseract.image_to_string(processed, config="--oem 3 --psm 3")


def _extract_pdf(filename: str, file_bytes: bytes) -> ExtractionResult:
    """Extract text from PDF via PyMuPDF, falling back to OCR on scanned pages."""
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
                ocr_text = _ocr_image_bytes(pix.tobytes("png")).strip()
                if ocr_text:
                    page_texts.append(ocr_text)
                elif extracted:
                    page_texts.append(extracted)
                ocr_pages += 1

        combined = _clean_text("\n\n".join(page_texts))
        if ocr_pages == 0:
            method = "PyMuPDF"
        elif text_pages == 0:
            method = "OCR (PyMuPDF + pytesseract)"
        else:
            method = "PyMuPDF + OCR"

        if not combined:
            return ExtractionResult(
                filename=filename,
                text="",
                method=method,
                page_count=doc.page_count,
                ocr_pages=ocr_pages,
                error="No readable text could be extracted from this PDF.",
            )

        return ExtractionResult(
            filename=filename,
            text=combined,
            method=method,
            page_count=doc.page_count,
            ocr_pages=ocr_pages,
        )
    finally:
        doc.close()


def _extract_docx(filename: str, file_bytes: bytes) -> ExtractionResult:
    """Extract text from DOCX paragraphs and tables in document order."""
    doc = Document(io.BytesIO(file_bytes))
    parts: list[str] = []

    # Preserve document order across paragraphs and tables (common in resume templates).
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
                    # Avoid repeating merged cells.
                    if cell_text and cell_text != last_text:
                        row_cells.append(cell_text)
                    last_text = cell_text
                if row_cells:
                    parts.append(" | ".join(row_cells))

    # Include header/footer text if it contains contact details.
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


def _extract_image(filename: str, file_bytes: bytes) -> ExtractionResult:
    """Extract text from JPG/PNG images using pytesseract."""
    text = _clean_text(_ocr_image_bytes(file_bytes))
    if not text:
        return ExtractionResult(
            filename=filename,
            text="",
            method="OCR (pytesseract)",
            page_count=1,
            ocr_pages=1,
            error="No readable text could be extracted from this image.",
        )

    return ExtractionResult(
        filename=filename,
        text=text,
        method="OCR (pytesseract)",
        page_count=1,
        ocr_pages=1,
    )


def extract_resume_text(filename: str, file_bytes: bytes) -> ExtractionResult:
    """Dispatch resume extraction by file extension."""
    ext = Path(filename).suffix.lower()
    try:
        if ext == ".pdf":
            return _extract_pdf(filename, file_bytes)
        if ext == ".docx":
            return _extract_docx(filename, file_bytes)
        if ext in {".jpg", ".jpeg", ".png"}:
            return _extract_image(filename, file_bytes)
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
