"""Embedder abstraction with HuggingFace BGE, Google fallback, and deterministic FakeEmbedder."""

from abc import ABC, abstractmethod
import hashlib
import math
import os
import re

from dotenv import load_dotenv
from langchain_core.embeddings import Embeddings


class BaseEmbedder(Embeddings, ABC):
    """Small LangChain-compatible embedder interface with explicit model metadata."""

    model_name: str
    dimension: int

    @abstractmethod
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of document texts."""

    @abstractmethod
    def embed_query(self, text: str) -> list[float]:
        """Embed a single query text."""


class HuggingFaceBgeEmbedder(BaseEmbedder):
    """Local BAAI/bge-small-en-v1.5 embeddings via langchain-huggingface."""

    def __init__(self, model_name: str = "BAAI/bge-small-en-v1.5") -> None:
        from langchain_huggingface import HuggingFaceEmbeddings

        self.model_name = model_name
        self.dimension = 384
        self._inner = HuggingFaceEmbeddings(
            model_name=model_name,
            model_kwargs={"device": "cpu"},
            encode_kwargs={"normalize_embeddings": True},
        )

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._inner.embed_documents(texts)

    def embed_query(self, text: str) -> list[float]:
        return self._inner.embed_query(text)


class GoogleApiEmbedder(BaseEmbedder):
    """Fallback embedder using Google's embedding API behind the same interface."""

    def __init__(
        self,
        model_name: str = "models/text-embedding-004",
        api_key: str | None = None,
    ) -> None:
        from langchain_google_genai import GoogleGenerativeAIEmbeddings

        load_dotenv()
        resolved_key = api_key or os.getenv("GOOGLE_API_KEY")
        if not resolved_key:
            raise ValueError("GOOGLE_API_KEY is required for GoogleApiEmbedder.")
        self.model_name = model_name
        self.dimension = 768
        self._inner = GoogleGenerativeAIEmbeddings(
            model=model_name,
            google_api_key=resolved_key,
        )

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._inner.embed_documents(texts)

    def embed_query(self, text: str) -> list[float]:
        return self._inner.embed_query(text)


class FakeEmbedder(BaseEmbedder):
    """Deterministic offline bag-of-tokens hash embedder for unit and integration tests."""

    def __init__(self, dimension: int = 64, model_name: str = "fake-embedder-v1") -> None:
        self.model_name = model_name
        self.dimension = dimension

    def _embed_one(self, text: str) -> list[float]:
        vec = [0.0] * self.dimension
        tokens = re.findall(r"[a-z0-9]+", text.lower())
        if not tokens:
            vec[0] = 1.0
            return vec
        for tok in tokens:
            digest = hashlib.sha256(tok.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:4], "big") % self.dimension
            sign = 1.0 if (digest[4] % 2 == 0) else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed_one(text)
