"""Base runner interface."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class RunnerOutput:
    """Output from running a test case."""

    output: str
    latency_ms: float
    tokens: int = 0
    raw_provider_meta: dict[str, Any] = field(default_factory=dict)
    error: str | None = None


class Runner(ABC):
    """Abstract base class for target runners."""

    @abstractmethod
    async def run(self, case_input: dict[str, Any], config: dict[str, Any]) -> RunnerOutput:
        """Execute a test case.

        Args:
            case_input: The input data from the test case
            config: Runner configuration (from version config)

        Returns:
            RunnerOutput with the result
        """
        pass

    @abstractmethod
    async def close(self) -> None:
        """Release any resources held by the runner."""
        pass


def get_runner(target_type: str) -> Runner:
    """Factory function to get a runner by target type."""
    from worker.runners.http_endpoint import HttpEndpointRunner
    from worker.runners.prompt_template import PromptTemplateRunner

    runners: dict[str, type[Runner]] = {
        "PROMPT_TEMPLATE": PromptTemplateRunner,
        "HTTP_ENDPOINT": HttpEndpointRunner,
    }

    runner_class = runners.get(target_type)
    if not runner_class:
        raise ValueError(f"Unknown target type: {target_type}")

    return runner_class()
