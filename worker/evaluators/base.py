"""Base evaluator interface."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class EvalResult:
    """Result from evaluating a test case output."""

    passed: bool
    score: float  # 0.0 to 1.0
    reasons: list[str] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)


class Evaluator(ABC):
    """Abstract base class for evaluators."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Return the evaluator name."""
        pass

    @abstractmethod
    async def evaluate(
        self,
        output: str,
        expected: Any | None,
        config: dict[str, Any],
    ) -> EvalResult:
        """Evaluate an output against expected value.

        Args:
            output: The actual output from the runner
            expected: The expected output (if any) from the test case
            config: Evaluator-specific configuration

        Returns:
            EvalResult with pass/fail, score, and reasons
        """
        pass


def get_evaluator(evaluator_type: str) -> Evaluator:
    """Factory function to get an evaluator by type."""
    from worker.evaluators.deterministic import (
        JSONParseEvaluator,
        LatencyEvaluator,
        RegexEvaluator,
        TokensEvaluator,
    )
    from worker.evaluators.llm_judge import LLMJudgeEvaluator

    evaluators: dict[str, type[Evaluator]] = {
        "json_parse": JSONParseEvaluator,
        "regex": RegexEvaluator,
        "latency": LatencyEvaluator,
        "tokens": TokensEvaluator,
        "llm_judge": LLMJudgeEvaluator,
    }

    evaluator_class = evaluators.get(evaluator_type)
    if not evaluator_class:
        raise ValueError(f"Unknown evaluator type: {evaluator_type}")

    return evaluator_class()
