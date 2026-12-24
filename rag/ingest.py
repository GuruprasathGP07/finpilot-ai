"""Idempotent PDF ingestion into pgvector keyed by document SHA-256 hash."""

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from langchain_community.document_loaders import PyPDFLoader

from api.settings import get_settings
from rag.chunking import chunk_pages
from rag.embedder import BaseEmbedder, HuggingFaceBgeEmbedder
from rag.store import (
    create_vector_store,
    delete_document_chunks,
    get_ingested_doc_hashes,
    load_rag_config,
)

DEFAULT_CORPUS_DIR = Path(__file__).resolve().parent / "corpus"


def compute_file_hash(path: Path) -> str:
    """Compute SHA-256 hex digest of a PDF file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def ingest_pdf(
    pdf_path: Path,
    embedder: BaseEmbedder,
    collection_name: str | None = None,
    connection_string: str | None = None,
    chunk_size: int = 800,
    chunk_overlap: int = 100,
) -> dict[str, Any]:
    """Ingest a single PDF idempotently by SHA-256 doc_hash."""
    cfg = load_rag_config()
    col = collection_name or str(cfg.get("collection_name", "gst_corpus"))
    conn = connection_string or get_settings().database_url

    doc_name = pdf_path.name
    doc_hash = compute_file_hash(pdf_path)

    store = create_vector_store(embedder=embedder, collection_name=col, connection_string=conn)
    existing_hashes = get_ingested_doc_hashes(conn, col).get(doc_name, set())

    if existing_hashes == {doc_hash}:
        return {
            "document": doc_name,
            "doc_hash": doc_hash,
            "status": "skipped",
            "chunks_added": 0,
        }

    if existing_hashes:
        delete_document_chunks(conn, col, doc_name)

    loader = PyPDFLoader(str(pdf_path))
    pages = loader.load()
    chunks = chunk_pages(
        pages=pages,
        document_name=doc_name,
        doc_hash=doc_hash,
        embedding_model=embedder.model_name,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )

    if chunks:
        ids = [str(c.metadata["chunk_id"]) for c in chunks]
        batch_size = 128
        for start in range(0, len(chunks), batch_size):
            store.add_documents(
                chunks[start : start + batch_size],
                ids=ids[start : start + batch_size],
            )

    return {
        "document": doc_name,
        "doc_hash": doc_hash,
        "status": "ingested",
        "chunks_added": len(chunks),
    }


def ingest_corpus(
    corpus_dir: Path = DEFAULT_CORPUS_DIR,
    embedder: BaseEmbedder | None = None,
    collection_name: str | None = None,
    connection_string: str | None = None,
) -> dict[str, Any]:
    """Ingest all PDFs in corpus_dir idempotently into pgvector."""
    cfg = load_rag_config()
    chunk_size = int(cfg.get("chunk_size", 800))
    chunk_overlap = int(cfg.get("chunk_overlap", 100))
    resolved_embedder = embedder or HuggingFaceBgeEmbedder(
        model_name=str(cfg.get("embedding_model", "BAAI/bge-small-en-v1.5"))
    )

    pdfs = sorted(corpus_dir.glob("*.pdf"))
    results: list[dict[str, Any]] = []
    for pdf_path in pdfs:
        res = ingest_pdf(
            pdf_path=pdf_path,
            embedder=resolved_embedder,
            collection_name=collection_name,
            connection_string=connection_string,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )
        results.append(res)

    return {
        "corpus_dir": str(corpus_dir),
        "embedding_model": resolved_embedder.model_name,
        "files_processed": len(results),
        "total_chunks_added": sum(r["chunks_added"] for r in results),
        "files": results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest GST PDFs into pgvector.")
    parser.add_argument("--corpus-dir", type=Path, default=DEFAULT_CORPUS_DIR)
    parser.add_argument("--collection", type=str, default=None)
    args = parser.parse_args()

    summary = ingest_corpus(corpus_dir=args.corpus_dir, collection_name=args.collection)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
