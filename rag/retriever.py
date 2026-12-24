"""Top-k retrieval with cosine distance scores from pgvector."""

from dataclasses import dataclass
from typing import Any

from rag.embedder import BaseEmbedder
from rag.store import create_vector_store, load_rag_config


@dataclass(frozen=True)
class RetrievedChunk:
    """Single retrieved chunk with its metadata and cosine distance (lower is better)."""

    chunk_id: str
    document: str
    section: str
    page: int
    text: str
    distance: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "chunk_id": self.chunk_id,
            "document": self.document,
            "section": self.section,
            "page": self.page,
            "text": self.text,
            "distance": round(self.distance, 6),
        }


def retrieve_top_k(
    question: str,
    embedder: BaseEmbedder,
    k: int = 4,
    collection_name: str | None = None,
    connection_string: str | None = None,
) -> list[RetrievedChunk]:
    """Retrieve the top-k nearest chunks with cosine distance (lower is closer)."""
    cfg = load_rag_config()
    col = collection_name or str(cfg.get("collection_name", "gst_corpus"))
    store = create_vector_store(
        embedder=embedder,
        collection_name=col,
        connection_string=connection_string,
    )
    results = store.similarity_search_with_score(question, k=k)
    chunks: list[RetrievedChunk] = []
    for doc, score in results:
        meta = doc.metadata or {}
        chunks.append(
            RetrievedChunk(
                chunk_id=str(meta.get("chunk_id", "")),
                document=str(meta.get("document", "unknown")),
                section=str(meta.get("section", "General")),
                page=int(meta.get("page", 1)),
                text=doc.page_content,
                distance=float(score),
            )
        )
    chunks.sort(key=lambda c: c.distance)
    return chunks
