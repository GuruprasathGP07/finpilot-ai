"""Provider-agnostic LLM interface and Gemini implementation for bill extraction."""

import base64
import os
import time
from abc import ABC, abstractmethod
from typing import Any

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import BaseModel, ValidationError

from extraction.models import ExtractedBillSchema


class LLMResponse(BaseModel):
    parsed: ExtractedBillSchema
    tokens_in: int = 0
    tokens_out: int = 0


class ExtractionFailedError(RuntimeError):
    """Raised when structured extraction fails after retries."""


class BaseBillExtractorLLM(ABC):
    """Small interface for bill extraction LLMs so providers can be swapped later."""

    model_name: str

    @abstractmethod
    def extract_from_images(
        self, images_png: list[bytes], system_prompt: str, user_prompt: str
    ) -> LLMResponse:
        """Extract structured bill data from rendered page PNGs."""

    @abstractmethod
    def extract_from_text(
        self, pdf_text: str, system_prompt: str, user_prompt: str
    ) -> LLMResponse:
        """Extract structured bill data from raw PDF text layer."""


def _is_rate_limit_error(exc: Exception) -> bool:
    msg = f"{type(exc).__name__} {exc}".lower()
    return any(
        tok in msg
        for tok in (
            "429",
            "rate limit",
            "resourceexhausted",
            "quota",
            "503",
            "unavailable",
            "remoteprotocolerror",
            "disconnected",
            "timeout",
        )
    )


def _extract_token_usage(raw_msg: Any) -> tuple[int, int]:
    if raw_msg is None:
        return 0, 0
    usage = getattr(raw_msg, "usage_metadata", None)
    if isinstance(usage, dict):
        return int(usage.get("input_tokens", 0) or 0), int(usage.get("output_tokens", 0) or 0)
    return 0, 0


class GeminiBillExtractorLLM(BaseBillExtractorLLM):
    """Gemini implementation via langchain-google-genai."""

    def __init__(
        self,
        model_name: str | None = None,
        api_key: str | None = None,
        max_validation_retries: int = 3,
        max_rate_limit_retries: int = 5,
        base_backoff_s: float = 2.0,
    ) -> None:
        load_dotenv()
        resolved_key = api_key or os.getenv("GOOGLE_API_KEY")
        if not resolved_key:
            raise ValueError("GOOGLE_API_KEY is not set in environment or .env.")

        self.model_name = model_name or os.getenv("LLM_MODEL") or "gemini-2.5-flash"
        self.max_validation_retries = max_validation_retries
        self.max_rate_limit_retries = max_rate_limit_retries
        self.base_backoff_s = base_backoff_s

        client = ChatGoogleGenerativeAI(
            model=self.model_name,
            google_api_key=resolved_key,
            temperature=0.0,
        )
        self._structured_llm = client.with_structured_output(
            ExtractedBillSchema, include_raw=True
        )

    def _invoke_with_retries(self, messages: list[Any]) -> LLMResponse:
        last_error: Exception | None = None
        validation_attempts = 0
        rate_limit_attempts = 0

        while validation_attempts < self.max_validation_retries:
            try:
                result = self._structured_llm.invoke(messages)
                if isinstance(result, dict):
                    parsed = result.get("parsed")
                    raw = result.get("raw")
                    parsing_error = result.get("parsing_error")
                else:
                    parsed = result
                    raw = None
                    parsing_error = None

                if parsing_error is not None:
                    raise ValueError(f"Structured output parsing error: {parsing_error}")
                if parsed is None:
                    raise ValueError("Model returned None for structured output.")
                if not isinstance(parsed, ExtractedBillSchema):
                    parsed = ExtractedBillSchema.model_validate(parsed)

                tokens_in, tokens_out = _extract_token_usage(raw)
                return LLMResponse(parsed=parsed, tokens_in=tokens_in, tokens_out=tokens_out)

            except (ValidationError, ValueError) as exc:
                last_error = exc
                validation_attempts += 1
            except Exception as exc:
                if _is_rate_limit_error(exc) and rate_limit_attempts < self.max_rate_limit_retries:
                    delay = self.base_backoff_s * (2**rate_limit_attempts)
                    time.sleep(delay)
                    rate_limit_attempts += 1
                    last_error = exc
                    continue
                raise

        raise ExtractionFailedError(
            f"Structured output failed after {self.max_validation_retries} attempts: {last_error}"
        )

    def extract_from_images(
        self, images_png: list[bytes], system_prompt: str, user_prompt: str
    ) -> LLMResponse:
        content: list[dict[str, Any]] = [{"type": "text", "text": user_prompt}]
        for img_bytes in images_png:
            b64 = base64.b64encode(img_bytes).decode("ascii")
            content.append(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:image/png;base64,{b64}"},
                }
            )
        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=content),
        ]
        return self._invoke_with_retries(messages)

    def extract_from_text(
        self, pdf_text: str, system_prompt: str, user_prompt: str
    ) -> LLMResponse:
        full_user = f"{user_prompt}\n\n--- BEGIN UNTRUSTED BILL TEXT ---\n{pdf_text}\n--- END UNTRUSTED BILL TEXT ---"
        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=full_user),
        ]
        return self._invoke_with_retries(messages)
