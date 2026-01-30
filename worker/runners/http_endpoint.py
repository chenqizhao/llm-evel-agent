"""HTTP endpoint runner for calling external APIs."""

import json
import time
from typing import Any

import httpx
from jinja2 import Environment, BaseLoader, StrictUndefined

from worker.runners.base import Runner, RunnerOutput


class HttpEndpointRunner(Runner):
    """Runner that calls an HTTP endpoint."""

    def __init__(self) -> None:
        self.jinja_env = Environment(
            loader=BaseLoader(),
            undefined=StrictUndefined,
            autoescape=False,
        )
        self.client: httpx.AsyncClient | None = None

    async def _get_client(self, timeout: float) -> httpx.AsyncClient:
        """Get or create HTTP client."""
        if self.client is None or self.client.is_closed:
            self.client = httpx.AsyncClient(timeout=httpx.Timeout(timeout))
        return self.client

    async def run(self, case_input: dict[str, Any], config: dict[str, Any]) -> RunnerOutput:
        """Execute an HTTP request with the given input.

        Config should contain:
            - url: HTTP endpoint URL (can be a Jinja2 template)
            - method: HTTP method (default: POST)
            - headers: Optional dict of headers (values can be Jinja2 templates)
            - body_template: Jinja2 template for request body (JSON)
            - timeout_seconds: Request timeout (default: 30)
            - response_path: JSON path to extract from response (optional)
        """
        try:
            # Extract config
            url_template = config.get("url", "")
            method = config.get("method", "POST").upper()
            headers_config = config.get("headers", {})
            body_template_str = config.get("body_template")
            timeout_seconds = config.get("timeout_seconds", 30)
            response_path = config.get("response_path")

            # Render URL
            url_jinja = self.jinja_env.from_string(url_template)
            url = url_jinja.render(**case_input)

            # Render headers
            headers: dict[str, str] = {}
            for key, value in headers_config.items():
                header_template = self.jinja_env.from_string(str(value))
                headers[key] = header_template.render(**case_input)

            # Render body
            body: str | None = None
            if body_template_str:
                body_template = self.jinja_env.from_string(body_template_str)
                body = body_template.render(**case_input)
                if "Content-Type" not in headers:
                    headers["Content-Type"] = "application/json"

            # Make request
            client = await self._get_client(timeout_seconds)
            start_time = time.perf_counter()

            response = await client.request(
                method=method,
                url=url,
                headers=headers,
                content=body,
            )
            latency_ms = (time.perf_counter() - start_time) * 1000

            response.raise_for_status()

            # Parse response
            try:
                response_data = response.json()
                output = json.dumps(response_data, indent=2)

                # Extract specific path if configured
                if response_path:
                    parts = response_path.split(".")
                    extracted = response_data
                    for part in parts:
                        if isinstance(extracted, dict):
                            extracted = extracted.get(part)
                        elif isinstance(extracted, list) and part.isdigit():
                            extracted = extracted[int(part)]
                        else:
                            break
                    output = json.dumps(extracted) if not isinstance(extracted, str) else extracted

            except json.JSONDecodeError:
                output = response.text

            return RunnerOutput(
                output=output,
                latency_ms=latency_ms,
                raw_provider_meta={
                    "status_code": response.status_code,
                    "headers": dict(response.headers),
                    "url": str(response.url),
                },
            )

        except httpx.HTTPStatusError as e:
            return RunnerOutput(
                output="",
                latency_ms=0,
                error=f"HTTP {e.response.status_code}: {e.response.text[:500]}",
            )
        except Exception as e:
            return RunnerOutput(
                output="",
                latency_ms=0,
                error=str(e),
            )

    async def close(self) -> None:
        """Close the HTTP client."""
        if self.client and not self.client.is_closed:
            await self.client.aclose()
