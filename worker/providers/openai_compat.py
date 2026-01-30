"""OpenAI-compatible LLM provider adapter."""

import asyncio
import time
from typing import Any

import httpx

from worker.providers.base import ChatMessage, ChatResponse, LLMProvider


class OpenAICompatProvider(LLMProvider):
    """OpenAI-compatible API provider (works with OpenAI, Azure, vLLM, etc.)."""

    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.openai.com/v1",
        timeout: float = 120.0,
        max_retries: int = 3,
    ):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_retries = max_retries

        self.client = httpx.AsyncClient(
            base_url=self.base_url,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            timeout=httpx.Timeout(timeout),
        )

    async def chat_completion(
        self,
        messages: list[ChatMessage],
        model: str,
        temperature: float = 0.0,
        max_tokens: int | None = None,
        **kwargs: Any,
    ) -> ChatResponse:
        """Send a chat completion request with retry logic."""
        payload: dict[str, Any] = {
            "model": model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "temperature": temperature,
        }

        if max_tokens is not None:
            payload["max_tokens"] = max_tokens

        # Add any additional parameters
        payload.update(kwargs)

        last_exception: Exception | None = None
        for attempt in range(self.max_retries):
            try:
                start_time = time.perf_counter()
                response = await self.client.post("/chat/completions", json=payload)
                latency_ms = (time.perf_counter() - start_time) * 1000

                if response.status_code == 429:
                    # Rate limited - wait and retry
                    retry_after = int(response.headers.get("Retry-After", 60))
                    await asyncio.sleep(min(retry_after, 120))
                    continue

                response.raise_for_status()
                data = response.json()

                # Parse response
                choice = data["choices"][0]
                usage = data.get("usage", {})

                return ChatResponse(
                    content=choice["message"]["content"],
                    model=data.get("model", model),
                    prompt_tokens=usage.get("prompt_tokens", 0),
                    completion_tokens=usage.get("completion_tokens", 0),
                    total_tokens=usage.get("total_tokens", 0),
                    latency_ms=latency_ms,
                    raw_response=data,
                )

            except httpx.HTTPStatusError as e:
                last_exception = e
                if e.response.status_code in (500, 502, 503, 504):
                    # Server error - retry with backoff
                    await asyncio.sleep(2**attempt)
                    continue
                raise

            except httpx.RequestError as e:
                last_exception = e
                # Network error - retry with backoff
                await asyncio.sleep(2**attempt)
                continue

        raise last_exception or RuntimeError("Max retries exceeded")

    async def close(self) -> None:
        """Close the HTTP client."""
        await self.client.aclose()


def get_provider() -> OpenAICompatProvider:
    """Get a configured OpenAI-compatible provider instance."""
    import os

    return OpenAICompatProvider(
        api_key=os.getenv("LLM_API_KEY", ""),
        base_url=os.getenv("LLM_BASE_URL", "https://api.openai.com/v1"),
    )
