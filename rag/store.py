"""pgvector store wrapper via langchain-postgres with embedding-model mismatch detection."""

from pathlib import Path
import json
from typing import Any

from langchain_postgres import PGVector
from sqlalchemy import create_engine, text

from api.settings import get_settings
from rag.embedder import BaseEmbedder

RAG_CONFIG_PATH = Path(__file__).resolve().parent / "config.json"


class EmbeddingModelMismatchError(RuntimeError):
    """Raised when the pgvector collection contains embeddings from a different model."""


def load_rag_config(path: Path = RAG_CONFIG_PATH) -> dict[str, Any]:
    """Load RAG configuration (collection name, embedding model, distance_threshold)."""
    return json.loads(path.read_text(encoding="utf-8"))


def save_rag_config(cfg: dict[str, Any], path: Path = RAG_CONFIG_PATH) -> None:
    """Persist updated RAG configuration (e.g. dev-tuned threshold)."""
    path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")


def check_collection_model_match(
    connection_string: str,
    collection_name: str,
    expected_model: str,
) -> None:
    """Verify existing vectors in collection_name were embedded with expected_model."""
    engine = create_engine(connection_string, pool_pre_ping=True, future=True)
    try:
        with engine.connect() as conn:
            table_exists = conn.execute(
                text("SELECT to_regclass('public.langchain_pg_embedding')")
            ).scalar()
            if not table_exists:
                return
            rows = conn.execute(
                text(
                    "SELECT DISTINCT e.cmetadata->>'embedding_model' "
                    "FROM langchain_pg_embedding e "
                    "JOIN langchain_pg_collection c ON e.collection_id = c.uuid "
                    "WHERE c.name = :col_name "
                    "AND e.cmetadata ? 'embedding_model'"
                ),
                {"col_name": collection_name},
            ).scalars().all()
            existing_models = {m for m in rows if m}
            if existing_models and existing_models != {expected_model}:
                raise EmbeddingModelMismatchError(
                    f"Collection '{collection_name}' uses embedding model(s) "
                    f"{sorted(existing_models)}, expected '{expected_model}'."
                )
    finally:
        engine.dispose()


def get_ingested_doc_hashes(
    connection_string: str,
    collection_name: str,
) -> dict[str, set[str]]:
    """Return mapping {document_name: {doc_hash, ...}} currently stored in the collection."""
    engine = create_engine(connection_string, pool_pre_ping=True, future=True)
    try:
        with engine.connect() as conn:
            table_exists = conn.execute(
                text("SELECT to_regclass('public.langchain_pg_embedding')")
            ).scalar()
            if not table_exists:
                return {}
            rows = conn.execute(
                text(
                    "SELECT DISTINCT e.cmetadata->>'document', e.cmetadata->>'doc_hash' "
                    "FROM langchain_pg_embedding e "
                    "JOIN langchain_pg_collection c ON e.collection_id = c.uuid "
                    "WHERE c.name = :col_name"
                ),
                {"col_name": collection_name},
            ).all()
            result: dict[str, set[str]] = {}
            for doc_name, doc_hash in rows:
                if doc_name and doc_hash:
                    result.setdefault(doc_name, set()).add(doc_hash)
            return result
    finally:
        engine.dispose()


def delete_document_chunks(
    connection_string: str,
    collection_name: str,
    document_name: str,
) -> int:
    """Delete all stored chunks for a given document name inside collection_name."""
    engine = create_engine(connection_string, pool_pre_ping=True, future=True)
    try:
        with engine.begin() as conn:
            table_exists = conn.execute(
                text("SELECT to_regclass('public.langchain_pg_embedding')")
            ).scalar()
            if not table_exists:
                return 0
            res = conn.execute(
                text(
                    "DELETE FROM langchain_pg_embedding e "
                    "USING langchain_pg_collection c "
                    "WHERE e.collection_id = c.uuid "
                    "AND c.name = :col_name "
                    "AND e.cmetadata->>'document' = :doc_name"
                ),
                {"col_name": collection_name, "doc_name": document_name},
            )
            return int(res.rowcount or 0)
    finally:
        engine.dispose()


def create_vector_store(
    embedder: BaseEmbedder,
    collection_name: str | None = None,
    connection_string: str | None = None,
) -> PGVector:
    """Create a PGVector store instance after verifying embedding model consistency."""
    cfg = load_rag_config()
    col = collection_name or str(cfg.get("collection_name", "gst_corpus"))
    conn = connection_string or get_settings().database_url
    check_collection_model_match(conn, col, embedder.model_name)
    return PGVector(
        embeddings=embedder,
        collection_name=col,
        connection=conn,
        use_jsonb=True,
        embedding_length=embedder.dimension,
    )
