"""Prompt template runner using LLM provider."""

import time
from typing import Any

from jinja2 import Environment, BaseLoader, StrictUndefined

from worker.providers.base import ChatMessage
from worker.providers.openai_compat import get_provider
from worker.runners.base import Runner, RunnerOutput


class PromptTemplateRunner(Runner):
    """Runner that renders a Jinja2 template and calls an LLM."""

    def __init__(self) -> None:
        self.provider = get_provider()
        self.jinja_env = Environment(
            loader=BaseLoader(),
            undefined=StrictUndefined,
            autoescape=False,
        )

    async def run(self, case_input: dict[str, Any], config: dict[str, Any]) -> RunnerOutput:
        """Execute a prompt template with the given input.

        Config should contain:
            - template: Jinja2 template string
            - model: LLM model to use (default: gpt-4o-mini)
            - temperature: Sampling temperature (default: 0.0)
            - max_tokens: Maximum tokens to generate (optional)
            - system_prompt: Optional system prompt
        """
        try:
            # Extract config
            template_str = config.get("template", "{{ input }}")
            model = config.get("model", "gpt-4o-mini")
            temperature = config.get("temperature", 0.0)
            max_tokens = config.get("max_tokens")
            system_prompt = config.get("system_prompt")

            # Render template
            template = self.jinja_env.from_string(template_str)
            rendered_prompt = template.render(**case_input)

            # Build messages
            messages: list[ChatMessage] = []
            if system_prompt:
                messages.append(ChatMessage(role="system", content=system_prompt))
            messages.append(ChatMessage(role="user", content=rendered_prompt))

            # Call LLM
            start_time = time.perf_counter()
            response = await self.provider.chat_completion(
                messages=messages,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            total_latency = (time.perf_counter() - start_time) * 1000

            return RunnerOutput(
                output=response.content,
                latency_ms=total_latency,
                tokens=response.total_tokens,
                raw_provider_meta={
                    "model": response.model,
                    "prompt_tokens": response.prompt_tokens,
                    "completion_tokens": response.completion_tokens,
                    "provider_latency_ms": response.latency_ms,
                },
            )

        except Exception as e:
            return RunnerOutput(
                output="",
                latency_ms=0,
                error=str(e),
            )

    async def close(self) -> None:
        """Close the LLM provider."""
        await self.provider.close()
