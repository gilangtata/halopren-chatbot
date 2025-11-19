"""
PDF Text Extraction Service

Handles extraction of text content from PDF files with preprocessing,
metadata extraction, and structure preservation.

Features:
- Text extraction using pdfplumber and pypdf
- Text preprocessing and normalization
- Metadata extraction (headings, tables, page numbers)
- Structure preservation
- Error handling and validation
"""

import logging
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass
from io import BytesIO

import pdfplumber
from pypdf import PdfReader

logger = logging.getLogger(__name__)


@dataclass
class PDFMetadata:
    """Metadata extracted from PDF document."""
    title: Optional[str] = None
    author: Optional[str] = None
    subject: Optional[str] = None
    creator: Optional[str] = None
    producer: Optional[str] = None
    creation_date: Optional[str] = None
    modification_date: Optional[str] = None
    page_count: int = 0
    file_size_bytes: int = 0


@dataclass
class PageContent:
    """Content extracted from a single PDF page."""
    page_number: int
    text: str
    tables: List[List[List[str]]]  # List of tables (each table is list of rows)
    images_count: int
    has_text: bool
    char_count: int


@dataclass
class PDFExtractionResult:
    """Complete result of PDF extraction."""
    text: str
    metadata: PDFMetadata
    pages: List[PageContent]
    total_chars: int
    total_pages: int
    extraction_method: str
    errors: List[str]


class PDFExtractor:
    """
    PDF text extraction service with preprocessing and metadata extraction.

    This service handles:
    - Text extraction from PDFs using pdfplumber (primary) and pypdf (fallback)
    - Text preprocessing (cleanup, normalization)
    - Metadata extraction
    - Table detection and extraction
    - Structure preservation
    - S3/MinIO storage integration
    """

    def __init__(self, storage_service=None):
        """
        Initialize PDF extractor.

        Args:
            storage_service: Optional StorageService instance for S3/MinIO support.
                           If provided, will download files from S3 before extraction.
        """
        self.logger = logging.getLogger(f"{__name__}.PDFExtractor")
        self.storage_service = storage_service

    def extract_from_file(self, file_path: str) -> PDFExtractionResult:
        """
        Extract text and metadata from a PDF file.

        Supports both local filesystem and S3-compatible storage (MinIO, AWS S3, etc).
        If storage_service is configured, will download from S3 first.

        Args:
            file_path: Path to PDF file (local path or S3 object key)

        Returns:
            PDFExtractionResult with extracted content

        Raises:
            FileNotFoundError: If PDF file doesn't exist
            ValueError: If file is not a valid PDF
        """
        # If storage service is available, download from S3/MinIO
        if self.storage_service:
            self.logger.info(f"Downloading PDF from S3 storage: {file_path}")
            try:
                # Download file from S3/MinIO
                file_data = self.storage_service.download_file(file_path)
                pdf_bytes = file_data.getvalue()

                # Extract from bytes
                return self.extract_from_bytes(pdf_bytes, filename=file_path)

            except Exception as e:
                self.logger.error(f"Failed to download/extract from S3: {e}")
                raise FileNotFoundError(f"PDF file not found in S3 storage: {file_path}") from e

        # Fallback to local filesystem
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"PDF file not found: {file_path}")

        if not path.suffix.lower() == '.pdf':
            raise ValueError(f"File is not a PDF: {file_path}")

        file_size = path.stat().st_size

        try:
            return self._extract_with_pdfplumber(file_path, file_size)
        except Exception as e:
            self.logger.warning(f"pdfplumber extraction failed, trying pypdf: {e}")
            try:
                return self._extract_with_pypdf(file_path, file_size)
            except Exception as pypdf_error:
                self.logger.error(f"Both extraction methods failed: {pypdf_error}")
                raise ValueError(f"Failed to extract PDF: {pypdf_error}") from pypdf_error

    def extract_from_bytes(self, pdf_bytes: bytes, filename: str = "document.pdf") -> PDFExtractionResult:
        """
        Extract text and metadata from PDF bytes.

        Args:
            pdf_bytes: PDF file content as bytes
            filename: Optional filename for logging

        Returns:
            PDFExtractionResult with extracted content
        """
        file_size = len(pdf_bytes)

        try:
            return self._extract_bytes_with_pdfplumber(pdf_bytes, file_size)
        except Exception as e:
            self.logger.warning(f"pdfplumber extraction failed, trying pypdf: {e}")
            try:
                return self._extract_bytes_with_pypdf(pdf_bytes, file_size)
            except Exception as pypdf_error:
                self.logger.error(f"Both extraction methods failed: {pypdf_error}")
                raise ValueError(f"Failed to extract PDF: {pypdf_error}") from pypdf_error

    def _extract_with_pdfplumber(self, file_path: str, file_size: int) -> PDFExtractionResult:
        """Extract using pdfplumber (preferred method)."""
        self.logger.info(f"Extracting PDF with pdfplumber: {file_path}")

        errors = []
        pages_content = []

        with pdfplumber.open(file_path) as pdf:
            # Extract metadata
            metadata = self._extract_metadata_pdfplumber(pdf, file_size)

            # Extract content from each page
            for page_num, page in enumerate(pdf.pages, start=1):
                try:
                    page_content = self._extract_page_pdfplumber(page, page_num)
                    pages_content.append(page_content)
                except Exception as e:
                    error_msg = f"Error extracting page {page_num}: {e}"
                    self.logger.warning(error_msg)
                    errors.append(error_msg)
                    # Add empty page content
                    pages_content.append(PageContent(
                        page_number=page_num,
                        text="",
                        tables=[],
                        images_count=0,
                        has_text=False,
                        char_count=0
                    ))

        # Combine all page text
        full_text = "\n\n".join([
            f"=== Page {p.page_number} ===\n{p.text}"
            for p in pages_content if p.has_text
        ])

        # Preprocess the full text
        preprocessed_text = self._preprocess_text(full_text)

        return PDFExtractionResult(
            text=preprocessed_text,
            metadata=metadata,
            pages=pages_content,
            total_chars=len(preprocessed_text),
            total_pages=len(pages_content),
            extraction_method="pdfplumber",
            errors=errors
        )

    def _extract_bytes_with_pdfplumber(self, pdf_bytes: bytes, file_size: int) -> PDFExtractionResult:
        """Extract from bytes using pdfplumber."""
        self.logger.info("Extracting PDF from bytes with pdfplumber")

        errors = []
        pages_content = []

        # Memory optimization: Build text incrementally instead of storing all page objects
        text_parts = []

        with pdfplumber.open(BytesIO(pdf_bytes)) as pdf:
            metadata = self._extract_metadata_pdfplumber(pdf, file_size)

            for page_num, page in enumerate(pdf.pages, start=1):
                try:
                    page_content = self._extract_page_pdfplumber(page, page_num)

                    # Only keep minimal page metadata, not full page content
                    pages_content.append(PageContent(
                        page_number=page_num,
                        text="",  # Don't store text in page content to save memory
                        tables=[],  # Skip tables to reduce memory usage
                        images_count=page_content.images_count,
                        has_text=page_content.has_text,
                        char_count=page_content.char_count
                    ))

                    # Build text incrementally
                    if page_content.has_text:
                        text_parts.append(f"=== Page {page_num} ===\n{page_content.text}")

                    # Log progress every 10 pages
                    if page_num % 10 == 0:
                        self.logger.info(f"Processed {page_num}/{metadata.page_count} pages")

                except Exception as e:
                    error_msg = f"Error extracting page {page_num}: {e}"
                    self.logger.warning(error_msg)
                    errors.append(error_msg)
                    pages_content.append(PageContent(
                        page_number=page_num,
                        text="",
                        tables=[],
                        images_count=0,
                        has_text=False,
                        char_count=0
                    ))

        # Join text parts efficiently
        full_text = "\n\n".join(text_parts)
        preprocessed_text = self._preprocess_text(full_text)

        # Clear text_parts to free memory
        text_parts.clear()

        return PDFExtractionResult(
            text=preprocessed_text,
            metadata=metadata,
            pages=pages_content,
            total_chars=len(preprocessed_text),
            total_pages=len(pages_content),
            extraction_method="pdfplumber",
            errors=errors
        )

    def _extract_page_pdfplumber(self, page, page_num: int) -> PageContent:
        """Extract content from a single page using pdfplumber."""
        # Extract text
        text = page.extract_text() or ""

        # Extract tables
        tables = []
        try:
            page_tables = page.extract_tables()
            if page_tables:
                tables = page_tables
        except Exception as e:
            self.logger.debug(f"Table extraction failed on page {page_num}: {e}")

        # Count images
        images_count = len(page.images) if hasattr(page, 'images') else 0

        return PageContent(
            page_number=page_num,
            text=text,
            tables=tables,
            images_count=images_count,
            has_text=bool(text.strip()),
            char_count=len(text)
        )

    def _extract_metadata_pdfplumber(self, pdf, file_size: int) -> PDFMetadata:
        """Extract metadata from PDF using pdfplumber."""
        metadata_dict = pdf.metadata or {}

        return PDFMetadata(
            title=metadata_dict.get('/Title'),
            author=metadata_dict.get('/Author'),
            subject=metadata_dict.get('/Subject'),
            creator=metadata_dict.get('/Creator'),
            producer=metadata_dict.get('/Producer'),
            creation_date=str(metadata_dict.get('/CreationDate')) if metadata_dict.get('/CreationDate') else None,
            modification_date=str(metadata_dict.get('/ModDate')) if metadata_dict.get('/ModDate') else None,
            page_count=len(pdf.pages),
            file_size_bytes=file_size
        )

    def _extract_with_pypdf(self, file_path: str, file_size: int) -> PDFExtractionResult:
        """Extract using pypdf (fallback method)."""
        self.logger.info(f"Extracting PDF with pypdf: {file_path}")

        errors = []
        pages_content = []

        with open(file_path, 'rb') as f:
            reader = PdfReader(f)

            # Extract metadata
            metadata = self._extract_metadata_pypdf(reader, file_size)

            # Extract content from each page
            for page_num, page in enumerate(reader.pages, start=1):
                try:
                    text = page.extract_text() or ""
                    pages_content.append(PageContent(
                        page_number=page_num,
                        text=text,
                        tables=[],  # pypdf doesn't extract tables
                        images_count=0,
                        has_text=bool(text.strip()),
                        char_count=len(text)
                    ))
                except Exception as e:
                    error_msg = f"Error extracting page {page_num}: {e}"
                    self.logger.warning(error_msg)
                    errors.append(error_msg)
                    pages_content.append(PageContent(
                        page_number=page_num,
                        text="",
                        tables=[],
                        images_count=0,
                        has_text=False,
                        char_count=0
                    ))

        full_text = "\n\n".join([
            f"=== Page {p.page_number} ===\n{p.text}"
            for p in pages_content if p.has_text
        ])

        preprocessed_text = self._preprocess_text(full_text)

        return PDFExtractionResult(
            text=preprocessed_text,
            metadata=metadata,
            pages=pages_content,
            total_chars=len(preprocessed_text),
            total_pages=len(pages_content),
            extraction_method="pypdf",
            errors=errors
        )

    def _extract_bytes_with_pypdf(self, pdf_bytes: bytes, file_size: int) -> PDFExtractionResult:
        """Extract from bytes using pypdf."""
        self.logger.info("Extracting PDF from bytes with pypdf")

        errors = []
        pages_content = []

        reader = PdfReader(BytesIO(pdf_bytes))
        metadata = self._extract_metadata_pypdf(reader, file_size)

        for page_num, page in enumerate(reader.pages, start=1):
            try:
                text = page.extract_text() or ""
                pages_content.append(PageContent(
                    page_number=page_num,
                    text=text,
                    tables=[],
                    images_count=0,
                    has_text=bool(text.strip()),
                    char_count=len(text)
                ))
            except Exception as e:
                error_msg = f"Error extracting page {page_num}: {e}"
                self.logger.warning(error_msg)
                errors.append(error_msg)
                pages_content.append(PageContent(
                    page_number=page_num,
                    text="",
                    tables=[],
                    images_count=0,
                    has_text=False,
                    char_count=0
                ))

        full_text = "\n\n".join([
            f"=== Page {p.page_number} ===\n{p.text}"
            for p in pages_content if p.has_text
        ])

        preprocessed_text = self._preprocess_text(full_text)

        return PDFExtractionResult(
            text=preprocessed_text,
            metadata=metadata,
            pages=pages_content,
            total_chars=len(preprocessed_text),
            total_pages=len(pages_content),
            extraction_method="pypdf",
            errors=errors
        )

    def _extract_metadata_pypdf(self, reader: PdfReader, file_size: int) -> PDFMetadata:
        """Extract metadata from PDF using pypdf."""
        metadata = reader.metadata or {}

        return PDFMetadata(
            title=metadata.get('/Title'),
            author=metadata.get('/Author'),
            subject=metadata.get('/Subject'),
            creator=metadata.get('/Creator'),
            producer=metadata.get('/Producer'),
            creation_date=str(metadata.get('/CreationDate')) if metadata.get('/CreationDate') else None,
            modification_date=str(metadata.get('/ModDate')) if metadata.get('/ModDate') else None,
            page_count=len(reader.pages),
            file_size_bytes=file_size
        )

    def _preprocess_text(self, text: str) -> str:
        """
        Preprocess extracted text for better quality.

        Operations:
        - Remove excessive whitespace
        - Normalize line breaks
        - Remove special characters if needed
        - Fix common OCR errors

        Args:
            text: Raw extracted text

        Returns:
            Preprocessed text
        """
        if not text:
            return ""

        # Replace multiple spaces with single space
        text = re.sub(r' +', ' ', text)

        # Replace multiple newlines with double newline
        text = re.sub(r'\n\n+', '\n\n', text)

        # Remove spaces before punctuation
        text = re.sub(r' ([.,;:!?])', r'\1', text)

        # Fix common hyphenation issues (word split across lines)
        text = re.sub(r'(\w+)-\n(\w+)', r'\1\2', text)

        # Strip leading/trailing whitespace
        text = text.strip()

        return text


# Singleton instance
_pdf_extractor_instance: Optional[PDFExtractor] = None


def get_pdf_extractor() -> PDFExtractor:
    """
    Get singleton PDF extractor instance with S3/MinIO support.

    The extractor is configured to download PDFs from S3-compatible storage
    (MinIO, AWS S3, DigitalOcean Spaces, etc) before extraction.
    """
    global _pdf_extractor_instance
    if _pdf_extractor_instance is None:
        # Import here to avoid circular dependency
        from app.services.storage_service import get_storage_service

        # Create extractor with S3/MinIO support
        storage_service = get_storage_service()
        _pdf_extractor_instance = PDFExtractor(storage_service=storage_service)

    return _pdf_extractor_instance
