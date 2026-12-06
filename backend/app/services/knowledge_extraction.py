"""Safe text extraction and paragraph-aware chunking for medical references."""

from dataclasses import dataclass
from io import BytesIO
from pathlib import PurePath
from zipfile import BadZipFile, ZipFile


SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt"}


class DocumentExtractionError(ValueError):
    pass


@dataclass(frozen=True)
class TextSection:
    text: str
    page_number: int | None = None
    section_title: str | None = None


@dataclass(frozen=True)
class TextChunk:
    index: int
    text: str
    page_number: int | None
    section_title: str | None


def validate_document(filename: str, content: bytes, max_bytes: int) -> str:
    extension = PurePath(filename).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise DocumentExtractionError("Only PDF, DOCX, and TXT files are supported.")
    if not content:
        raise DocumentExtractionError("The uploaded document is empty.")
    if len(content) > max_bytes:
        raise DocumentExtractionError("The uploaded document exceeds the configured size limit.")
    if extension == ".pdf" and not content.lstrip().startswith(b"%PDF-"):
        raise DocumentExtractionError("The uploaded file is not a valid PDF document.")
    if extension == ".docx":
        try:
            with ZipFile(BytesIO(content)) as archive:
                names = set(archive.namelist())
                if "[Content_Types].xml" not in names or "word/document.xml" not in names:
                    raise DocumentExtractionError("The uploaded file is not a valid DOCX document.")
                if sum(info.file_size for info in archive.infolist()) > max_bytes * 4:
                    raise DocumentExtractionError("The DOCX document expands beyond the allowed size.")
        except BadZipFile as error:
            raise DocumentExtractionError("The uploaded file is not a valid DOCX document.") from error
    return extension


def extract_document(extension: str, content: bytes) -> list[TextSection]:
    if extension == ".txt":
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise DocumentExtractionError("TXT documents must use UTF-8 encoding.") from error
        return _sections_from_text(text)
    if extension == ".pdf":
        try:
            from pypdf import PdfReader

            reader = PdfReader(BytesIO(content), strict=True)
            if reader.is_encrypted:
                raise DocumentExtractionError("Encrypted PDF documents are not supported.")
            return [
                TextSection(text=(page.extract_text() or ""), page_number=index)
                for index, page in enumerate(reader.pages, start=1)
            ]
        except DocumentExtractionError:
            raise
        except Exception as error:
            raise DocumentExtractionError("The PDF document could not be read.") from error
    if extension == ".docx":
        try:
            from docx import Document

            document = Document(BytesIO(content))
            sections: list[TextSection] = []
            heading = None
            for paragraph in document.paragraphs:
                text = paragraph.text.strip()
                if not text:
                    continue
                if paragraph.style and paragraph.style.name.lower().startswith("heading"):
                    heading = text
                # Preserve heading text itself as searchable source content.
                sections.append(TextSection(text=text, section_title=heading))
            for table in document.tables:
                for row in table.rows:
                    text = " | ".join(cell.text.strip() for cell in row.cells).strip(" |")
                    if text:
                        sections.append(TextSection(text=text, section_title=heading))
            return sections
        except Exception as error:
            raise DocumentExtractionError("The DOCX document could not be read.") from error
    raise DocumentExtractionError("Unsupported document format.")


def _sections_from_text(text: str) -> list[TextSection]:
    sections: list[TextSection] = []
    heading: str | None = None
    for paragraph in text.replace("\r\n", "\n").split("\n\n"):
        value = " ".join(line.strip() for line in paragraph.splitlines()).strip()
        if not value:
            continue
        if len(value) < 120 and not value.endswith((".", "?", "!", ":")):
            heading = value
        # Keep short heading-like paragraphs searchable instead of dropping source text.
        sections.append(TextSection(text=value, section_title=heading))
    return sections


def chunk_sections(
    sections: list[TextSection], chunk_size: int = 1200, overlap: int = 150
) -> list[TextChunk]:
    if chunk_size < 1 or overlap < 0 or overlap >= chunk_size:
        raise ValueError("Chunk overlap must be non-negative and smaller than chunk size.")
    chunks: list[TextChunk] = []
    for section in sections:
        words = section.text.split()
        if not words:
            continue
        current = ""
        for word in words:
            candidate = f"{current} {word}".strip()
            if len(candidate) <= chunk_size:
                current = candidate
                continue
            if current:
                chunks.append(TextChunk(len(chunks), current, section.page_number, section.section_title))
            if len(word) > chunk_size:
                current = word[:chunk_size]
                remaining = word[chunk_size:]
                while remaining:
                    chunks.append(TextChunk(len(chunks), current, section.page_number, section.section_title))
                    current = remaining[:chunk_size]
                    remaining = remaining[chunk_size:]
            else:
                prefix = current[-overlap:] if overlap else ""
                current = f"{prefix} {word}".strip()
        if current:
            chunks.append(TextChunk(len(chunks), current, section.page_number, section.section_title))
    return chunks
