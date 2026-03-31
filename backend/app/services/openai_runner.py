from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, TypeVar

from openai import APIConnectionError, APIError, APIStatusError, APITimeoutError
from langfuse.openai import OpenAI
from pydantic import BaseModel

from app.core.config import Settings, get_settings

StructuredModel = TypeVar("StructuredModel", bound=BaseModel)


class LLMExecutionError(RuntimeError):
    def __init__(self, detail: str, *, metadata: dict[str, Any] | None = None) -> None:
        super().__init__(detail)
        self.detail = detail
        self.metadata = metadata or {}


@dataclass
class LLMStructuredResult:
    parsed: BaseModel
    response_id: str | None
    model: str
    input_tokens: int
    output_tokens: int
    total_tokens: int
    estimated_cost_usd: float


class OpenAIRunner:
    PRICE_PER_MILLION: dict[str, dict[str, float]] = {
        "gpt-5.2": {"input": 1.75, "output": 14.0},
        "gpt-5-mini": {"input": 0.25, "output": 2.0},
    }

    def __init__(self, *, settings: Settings | None = None, client: OpenAI | None = None) -> None:
        self.settings = settings or get_settings()
        self.client = client or self._build_client()

    def run_structured(
        self,
        *,
        model: str,
        system_prompt: str,
        user_payload: dict[str, Any],
        response_model: type[StructuredModel],
    ) -> LLMStructuredResult:
        try:
            response = self.client.responses.parse(
                model=model,
                input=[
                    {"role": "system", "content": system_prompt},
                    {
                        "role": "user",
                        "content": json.dumps(user_payload, ensure_ascii=False),
                    },
                ],
                text_format=response_model,
            )
        except APITimeoutError as exc:
            raise LLMExecutionError("openai_timeout", metadata={"error": str(exc)}) from exc
        except APIConnectionError as exc:
            raise LLMExecutionError("openai_connection_error", metadata={"error": str(exc)}) from exc
        except APIStatusError as exc:
            raise LLMExecutionError(
                f"openai_status_error_{exc.status_code}",
                metadata={"error": str(exc), "status_code": exc.status_code},
            ) from exc
        except APIError as exc:
            raise LLMExecutionError("openai_api_error", metadata={"error": str(exc)}) from exc
        except Exception as exc:
            raise LLMExecutionError("openai_unexpected_error", metadata={"error": str(exc)}) from exc

        parsed = getattr(response, "output_parsed", None)
        if parsed is None:
            raise LLMExecutionError("openai_empty_structured_output")

        usage = getattr(response, "usage", None)
        input_tokens = int(getattr(usage, "input_tokens", 0) or 0)
        output_tokens = int(getattr(usage, "output_tokens", 0) or 0)
        total_tokens = int(getattr(usage, "total_tokens", input_tokens + output_tokens) or (input_tokens + output_tokens))

        return LLMStructuredResult(
            parsed=parsed,
            response_id=getattr(response, "id", None),
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
            estimated_cost_usd=self._estimate_cost(model=model, input_tokens=input_tokens, output_tokens=output_tokens),
        )

    def _build_client(self) -> OpenAI:
        if not self.settings.openai_api_key:
            raise LLMExecutionError("openai_not_configured")
        return OpenAI(api_key=self.settings.openai_api_key, timeout=self.settings.openai_timeout_seconds)

    def _estimate_cost(self, *, model: str, input_tokens: int, output_tokens: int) -> float:
        pricing = self.PRICE_PER_MILLION.get(model)
        if pricing is None:
            return 0.0
        input_cost = (input_tokens / 1_000_000) * pricing["input"]
        output_cost = (output_tokens / 1_000_000) * pricing["output"]
        return round(input_cost + output_cost, 6)
