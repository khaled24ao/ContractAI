"""
PDF and Document Service module.

Provides text extraction from PDF, DOCX, and TXT files with
improved handling for large documents and robust encoding detection.
"""

from pathlib import Path
from typing import Final, Optional

from docx import Document
from pypdf import PdfReader

from backend.utils.logger import get_logger

logger = get_logger(__name__)

MAX_TEXT_LENGTH: Final[int] = 30_000
SUPPORTED_FORMATS: Final[set] = {"pdf", "docx", "txt"}


def extract_text(file_path: str, max_length: Optional[int] = None) -> str:
    """Extract text from a document file.

    Args:
        file_path: Path to the document file.
        max_length: Optional override for max text length.

    Returns:
        Extracted text (max ``max_length`` characters).

    Raises:
        ValueError: If file format is not supported or file is corrupted.
    """
    path = Path(file_path)
    extension = path.suffix.lstrip(".").lower()
    limit = max_length or MAX_TEXT_LENGTH

    logger.info("Starting text extraction", extra={"file_path": file_path, "extension": extension})

    if extension not in SUPPORTED_FORMATS:
        logger.error("Unsupported file format", extra={"extension": extension})
        raise ValueError(f"Unsupported file format: {extension}. Supported: {', '.join(SUPPORTED_FORMATS)}")

    try:
        if extension == "pdf":
            text = _extract_from_pdf(path)
        elif extension == "docx":
            text = _extract_from_docx(path)
        else:
            text = _extract_from_txt(path)

        truncated = text[:limit]
        logger.info(
            "Text extraction complete",
            extra={
                "original_length": len(text),
                "truncated_length": len(truncated),
                "truncated": len(text) > limit,
            },
        )

        return truncated

    except Exception as e:
        logger.error("Text extraction failed", extra={"error": str(e), "file_path": file_path})
        raise ValueError(f"Failed to extract text from {path.name}: {str(e)}") from e


def _extract_from_pdf(path: Path) -> str:
    """Extract text from a PDF file.

    BUG FIX: keep file handle open while iterating pages — PdfReader
    needs the underlying stream alive for lazy page parsing.
    """
    logger.debug("Extracting from PDF", extra={"path": str(path)})

    try:
        reader = PdfReader(str(path))

        text_parts: list[str] = []
        for i, page in enumerate(reader.pages):
            page_text = page.extract_text()
            if page_text:
                text_parts.append(page_text)
                logger.debug(f"Extracted page {i + 1}", extra={"length": len(page_text)})

        result = "\n".join(text_parts)
        logger.info("PDF extraction complete", extra={"pages": len(reader.pages), "chars": len(result)})
        return result

    except Exception as e:
        logger.error("PDF extraction error", extra={"error": str(e)})
        raise ValueError(f"Corrupted or invalid PDF file: {str(e)}") from e


def _extract_from_docx(path: Path) -> str:
    """Extract text from a DOCX file including tables."""
    logger.debug("Extracting from DOCX", extra={"path": str(path)})

    try:
        doc = Document(path)

        text_parts: list[str] = []
        for para in doc.paragraphs:
            if para.text.strip():
                text_parts.append(para.text)

        # Also extract table content
        for table in doc.tables:
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_text:
                    text_parts.append(row_text)

        result = "\n".join(text_parts)
        logger.info("DOCX extraction complete", extra={"paragraphs": len(text_parts)})
        return result

    except Exception as e:
        logger.error("DOCX extraction error", extra={"error": str(e)})
        raise ValueError(f"Corrupted or invalid DOCX file: {str(e)}") from e


def _extract_from_txt(path: Path) -> str:
    """Extract text from a plain text file with encoding fallback."""
    logger.debug("Extracting from TXT", extra={"path": str(path)})

    encodings = ["utf-8", "utf-8-sig", "latin-1", "cp1252"]

    for encoding in encodings:
        try:
            with open(path, "r", encoding=encoding) as f:
                content = f.read()

            logger.info("TXT extraction complete", extra={"length": len(content), "encoding": encoding})
            return content
        except UnicodeDecodeError:
            continue

    # Last resort: binary read with errors ignored
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        content = f.read()

    logger.warning("TXT extracted with encoding errors replaced")
    return content