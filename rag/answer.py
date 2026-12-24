"""Grounded GST Q&A with threshold refusal, citation validation, and disk caching."""

from abc import ABC, abstractmethod
import hashlib
import json
import os
import re
import time
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from rag.embedder import BaseEmbedder, HuggingFaceBgeEmbedder
from rag.prompts import (
    DISCLAIMER,
    PROMPT_VERSION,
    REFUSAL_BELOW_THRESHOLD,
    REFUSAL_UNSUPPORTED,
    SYSTEM_PROMPT,
    build_user_prompt,
)
from rag.retriever import RetrievedChunk, retrieve_top_k
from rag.store import load_rag_config

DEFAULT_CACHE_DIR = Path(__file__).resolve().parent / ".cache"
CITATION_RE = re.compile(r"\[(\d+)\]")


class BaseRagLLM(ABC):
    """Small provider-agnostic LLM interface for grounded RAG answering."""

    model_name: str

    @abstractmethod
    def generate(self, system_prompt: str, user_prompt: str) -> str:
        """Return the model's text answer."""


class GeminiRagLLM(BaseRagLLM):
    """Gemini text generation wrapper with polite 429 backoff (never loops infinitely)."""

    def __init__(
        self,
        model_name: str | None = None,
        api_key: str | None = None,
        max_retries: int = 3,
        base_backoff_s: float = 2.0,
    ) -> None:
        load_dotenv()
        resolved_key = api_key or os.getenv("GOOGLE_API_KEY")
        if not resolved_key:
            raise ValueError("GOOGLE_API_KEY is not set in environment or .env.")
        self.model_name = model_name or os.getenv("LLM_MODEL") or "gemini-2.5-flash"
        self.max_retries = max_retries
        self.base_backoff_s = base_backoff_s
        self._client = ChatGoogleGenerativeAI(
            model=self.model_name,
            google_api_key=resolved_key,
            temperature=0.0,
        )

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt),
        ]
        last_exc: Exception | None = None
        for attempt in range(self.max_retries):
            try:
                resp = self._client.invoke(messages)
                content = resp.content
                if isinstance(content, list):
                    return "".join(
                        part.get("text", "") if isinstance(part, dict) else str(part)
                        for part in content
                    ).strip()
                return str(content).strip()
            except Exception as exc:
                last_exc = exc
                msg = f"{type(exc).__name__} {exc}".lower()
                transient = any(tok in msg for tok in ("429", "quota", "rate", "503", "timeout"))
                if transient and attempt + 1 < self.max_retries:
                    time.sleep(self.base_backoff_s * (2**attempt))
                    continue
                raise
        raise RuntimeError(f"GeminiRagLLM failed: {last_exc}")


def _with_disclaimer(text: str) -> str:
    cleaned = text.strip()
    if DISCLAIMER.lower() in cleaned.lower():
        return cleaned
    return f"{cleaned}\n\n{DISCLAIMER}"


def validate_citations(
    raw_answer: str,
    chunks: list[RetrievedChunk],
) -> tuple[bool, list[int]]:
    """Verify at least one citation [N] exists and every cited N is in 1..len(chunks)."""
    found = [int(m.group(1)) for m in CITATION_RE.finditer(raw_answer)]
    if not found:
        return False, []
    if any(num < 1 or num > len(chunks) for num in found):
        return False, []
    seen: list[int] = []
    for num in found:
        if num not in seen:
            seen.append(num)
    return True, seen


def _build_cache_key(
    question: str,
    chunk_ids: list[str],
    model_name: str,
    prompt_version: str = PROMPT_VERSION,
) -> str:
    payload = json.dumps(
        {
            "q": question.strip(),
            "chunks": chunk_ids,
            "model": model_name,
            "pv": prompt_version,
        },
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def answer_from_chunks(
    question: str,
    chunks: list[RetrievedChunk],
    llm: BaseRagLLM,
    threshold: float,
    cache_dir: Path = DEFAULT_CACHE_DIR,
) -> dict[str, Any]:
    """Generate a grounded, citation-verified answer from pre-retrieved chunks."""
    if not chunks or chunks[0].distance > threshold:
        return {
            "answer": _with_disclaimer(REFUSAL_BELOW_THRESHOLD),
            "citations": [],
            "refused": True,
            "reason": "below_threshold",
            "best_distance": chunks[0].distance if chunks else None,
            "from_cache": False,
        }

    chunk_ids = [c.chunk_id for c in chunks]
    cache_key = _build_cache_key(question, chunk_ids, llm.model_name, PROMPT_VERSION)
    cache_file = cache_dir / f"{cache_key}.json"

    from_cache = False
    if cache_file.exists():
        raw_answer = str(json.loads(cache_file.read_text(encoding="utf-8"))["raw_answer"])
        from_cache = True
    else:
        user_prompt = build_user_prompt(question, [c.to_dict() for c in chunks])
        raw_answer = llm.generate(SYSTEM_PROMPT, user_prompt)
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(
            json.dumps(
                {
                    "question": question,
                    "chunk_ids": chunk_ids,
                    "model_name": llm.model_name,
                    "prompt_version": PROMPT_VERSION,
                    "raw_answer": raw_answer,
                },
                indent=2,
            ),
            encoding="utf-8",
        )

    if "INSUFFICIENT_CONTEXT" in raw_answer.upper():
        return {
            "answer": _with_disclaimer(REFUSAL_BELOW_THRESHOLD),
            "citations": [],
            "refused": True,
            "reason": "insufficient_context",
            "best_distance": chunks[0].distance,
            "from_cache": from_cache,
        }

    valid, cited_indices = validate_citations(raw_answer, chunks)
    if not valid:
        return {
            "answer": _with_disclaimer(REFUSAL_UNSUPPORTED),
            "citations": [],
            "refused": True,
            "reason": "unsupported_answer",
            "best_distance": chunks[0].distance,
            "from_cache": from_cache,
        }

    citations = [
        {
            "document": chunks[idx - 1].document,
            "section": chunks[idx - 1].section,
            "page": chunks[idx - 1].page,
            "excerpt": chunks[idx - 1].text[:240].strip(),
        }
        for idx in cited_indices
    ]
    return {
        "answer": _with_disclaimer(raw_answer),
        "citations": citations,
        "refused": False,
        "reason": "ok",
        "best_distance": chunks[0].distance,
        "from_cache": from_cache,
    }


def answer(
    question: str,
    embedder: BaseEmbedder | None = None,
    llm: BaseRagLLM | None = None,
    threshold: float | None = None,
    top_k: int | None = None,
    collection_name: str | None = None,
    connection_string: str | None = None,
    cache_dir: Path = DEFAULT_CACHE_DIR,
) -> dict[str, Any]:
    """Retrieve top-k chunks from pgvector and return a citation-verified GST answer."""
    cfg = load_rag_config()
    resolved_threshold = (
        float(threshold) if threshold is not None else float(cfg.get("distance_threshold", 0.45))
    )
    resolved_k = int(top_k) if top_k is not None else int(cfg.get("top_k", 4))
    resolved_embedder = embedder or HuggingFaceBgeEmbedder(
        model_name=str(cfg.get("embedding_model", "BAAI/bge-small-en-v1.5"))
    )
    resolved_llm = llm or GeminiRagLLM()

    chunks = retrieve_top_k(
        question=question,
        embedder=resolved_embedder,
        k=resolved_k,
        collection_name=collection_name,
        connection_string=connection_string,
    )
    return answer_from_chunks(
        question=question,
        chunks=chunks,
        llm=resolved_llm,
        threshold=resolved_threshold,
        cache_dir=cache_dir,
    )
