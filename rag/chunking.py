"""Section-aware PDF text chunking for Indian GST Acts, Rules, and guides."""

from dataclasses import dataclass
import re
from typing import Any

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

EXPLICIT_HEADING_RE = re.compile(
    r"^\s*((?:Section|Rule)\s+\d+[A-Z]?(?:\s*[-—.:]\s*[^\n]{0,100})?|CHAPTER\s+[IVXLCDM]+(?:\s+[^\n]{0,80})?)\s*$",
    re.IGNORECASE,
)

STATUTORY_NUMBERED_RE = re.compile(
    r"^\s*(\d+[A-Z]?)\.\s*([A-Z][^\n]{2,110}?)(?:\.—|\.-|\.\s*—)"
)


@dataclass(frozen=True)
class SectionBlock:
    section: str
    text: str


def _detect_heading(line: str, document_name: str) -> str | None:
    stripped = line.strip()
    if not stripped or len(stripped) > 150:
        return None

    m_exp = EXPLICIT_HEADING_RE.match(stripped)
    if m_exp:
        return " ".join(m_exp.group(1).split())

    m_stat = STATUTORY_NUMBERED_RE.match(stripped)
    if m_stat:
        num = m_stat.group(1)
        title = " ".join(m_stat.group(2).split())
        prefix = "Rule" if "rule" in document_name.lower() else "Section"
        return f"{prefix} {num}: {title}"

    return None


def split_text_by_sections(
    text: str,
    document_name: str,
    initial_section: str = "General",
) -> tuple[list[SectionBlock], str]:
    """Split a page's text on Section/Rule/Chapter headings, carrying forward active section."""
    blocks: list[SectionBlock] = []
    current_section = initial_section
    current_lines: list[str] = []

    for line in text.splitlines():
        heading = _detect_heading(line, document_name)
        if heading is not None:
            joined = "\n".join(current_lines).strip()
            if joined:
                blocks.append(SectionBlock(section=current_section, text=joined))
            current_section = heading
            current_lines = [line]
        else:
            current_lines.append(line)

    tail = "\n".join(current_lines).strip()
    if tail:
        blocks.append(SectionBlock(section=current_section, text=tail))

    return blocks, current_section


def chunk_pages(
    pages: list[Document],
    document_name: str,
    doc_hash: str,
    embedding_model: str,
    chunk_size: int = 800,
    chunk_overlap: int = 100,
) -> list[Document]:
    """Produce section-aware chunks with required metadata: document, page, section, chunk_id."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n\n", "\n", ". ", " ", ""],
    )

    chunks: list[Document] = []
    active_section = "General"

    for idx, page_doc in enumerate(pages):
        raw_page = page_doc.metadata.get("page")
        page_num = int(raw_page) + 1 if raw_page is not None else (idx + 1)
        text = (page_doc.page_content or "").strip()
        if not text:
            continue

        blocks, active_section = split_text_by_sections(
            text=text,
            document_name=document_name,
            initial_section=active_section,
        )

        page_chunk_idx = 0
        for block in blocks:
            sub_texts = (
                [block.text]
                if len(block.text) <= chunk_size
                else splitter.split_text(block.text)
            )
            for sub in sub_texts:
                cleaned = sub.strip()
                if not cleaned:
                    continue
                chunk_id = f"{document_name}::p{page_num}::c{page_chunk_idx}"
                page_chunk_idx += 1
                meta: dict[str, Any] = {
                    "document": document_name,
                    "page": page_num,
                    "section": block.section,
                    "chunk_id": chunk_id,
                    "doc_hash": doc_hash,
                    "embedding_model": embedding_model,
                }
                chunks.append(Document(page_content=cleaned, metadata=meta))

    return chunks
