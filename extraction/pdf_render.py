"""PDF page-to-image rendering and text extraction using PyMuPDF."""

from pathlib import Path

import fitz


def render_pdf_pages_to_png_bytes(pdf_path: Path, dpi: int = 150) -> list[bytes]:
    """Render each page of a PDF file to PNG bytes using PyMuPDF."""
    zoom = dpi / 72.0
    matrix = fitz.Matrix(zoom, zoom)
    pages_png: list[bytes] = []
    with fitz.open(str(pdf_path)) as doc:
        for page in doc:
            pix = page.get_pixmap(matrix=matrix, alpha=False)
            pages_png.append(pix.tobytes("png"))
    return pages_png


def extract_pdf_text_layer(pdf_path: Path) -> str:
    """Extract the embedded text layer from all pages of a PDF file."""
    chunks: list[str] = []
    with fitz.open(str(pdf_path)) as doc:
        for page in doc:
            chunks.append(page.get_text("text"))
    return "\n".join(chunks).strip()
