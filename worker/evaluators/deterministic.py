"""Deterministic evaluators for JSON parsing, regex matching, latency, and token limits."""

import json
import re
from typing import Any

from worker.evaluators.base import EvalResult, Evaluator


class JSONParseEvaluator(Evaluator):
    """Evaluator that checks if output is valid JSON and has required fields."""

    @property
    def name(self) -> str:
        return "json_parse"

    async def evaluate(
        self,
        output: str,
        expected: Any | None,
        config: dict[str, Any],
    ) -> EvalResult:
        """Evaluate JSON parsing and structure.

        Config options:
            - required_fields: List of field names that must be present
            - forbidden_fields: List of field names that must not be present
            - expected_type: Expected JSON type ("object", "array", "string", "number")
        """
        reasons: list[str] = []
        metrics: dict[str, Any] = {}

        # Try to parse JSON
        try:
            parsed = json.loads(output)
            metrics["is_valid_json"] = True
        except json.JSONDecodeError as e:
            return EvalResult(
                passed=False,
                score=0.0,
                reasons=[f"Invalid JSON: {e}"],
                metrics={"is_valid_json": False},
            )

        # Check expected type
        expected_type = config.get("expected_type")
        if expected_type:
            type_map = {
                "object": dict,
                "array": list,
                "string": str,
                "number": (int, float),
                "boolean": bool,
                "null": type(None),
            }
            expected_python_type = type_map.get(expected_type)
            if expected_python_type and not isinstance(parsed, expected_python_type):
                reasons.append(f"Expected {expected_type}, got {type(parsed).__name__}")

        # Check required fields
        required_fields = config.get("required_fields", [])
        if required_fields and isinstance(parsed, dict):
            missing = [f for f in required_fields if f not in parsed]
            if missing:
                reasons.append(f"Missing required fields: {missing}")
            metrics["missing_fields"] = missing

        # Check forbidden fields
        forbidden_fields = config.get("forbidden_fields", [])
        if forbidden_fields and isinstance(parsed, dict):
            present_forbidden = [f for f in forbidden_fields if f in parsed]
            if present_forbidden:
                reasons.append(f"Forbidden fields present: {present_forbidden}")
            metrics["forbidden_fields_present"] = present_forbidden

        passed = len(reasons) == 0
        score = 1.0 if passed else 0.0

        return EvalResult(passed=passed, score=score, reasons=reasons, metrics=metrics)


class RegexEvaluator(Evaluator):
    """Evaluator that checks output against regex patterns."""

    @property
    def name(self) -> str:
        return "regex"

    async def evaluate(
        self,
        output: str,
        expected: Any | None,
        config: dict[str, Any],
    ) -> EvalResult:
        """Evaluate output against regex patterns.

        Config options:
            - include_patterns: List of patterns that must match
            - exclude_patterns: List of patterns that must not match
            - case_sensitive: Whether patterns are case-sensitive (default: True)
        """
        reasons: list[str] = []
        metrics: dict[str, Any] = {}

        case_sensitive = config.get("case_sensitive", True)
        flags = 0 if case_sensitive else re.IGNORECASE

        # Check include patterns
        include_patterns = config.get("include_patterns", [])
        for pattern in include_patterns:
            try:
                if not re.search(pattern, output, flags):
                    reasons.append(f"Required pattern not found: {pattern}")
            except re.error as e:
                reasons.append(f"Invalid regex pattern '{pattern}': {e}")

        # Check exclude patterns
        exclude_patterns = config.get("exclude_patterns", [])
        for pattern in exclude_patterns:
            try:
                if re.search(pattern, output, flags):
                    reasons.append(f"Forbidden pattern found: {pattern}")
            except re.error as e:
                reasons.append(f"Invalid regex pattern '{pattern}': {e}")

        metrics["include_patterns_checked"] = len(include_patterns)
        metrics["exclude_patterns_checked"] = len(exclude_patterns)

        passed = len(reasons) == 0
        score = 1.0 if passed else 0.0

        return EvalResult(passed=passed, score=score, reasons=reasons, metrics=metrics)


class LatencyEvaluator(Evaluator):
    """Evaluator that checks if latency is within threshold."""

    @property
    def name(self) -> str:
        return "latency"

    async def evaluate(
        self,
        output: str,
        expected: Any | None,
        config: dict[str, Any],
    ) -> EvalResult:
        """Evaluate latency against threshold.

        Config options:
            - max_latency_ms: Maximum allowed latency in milliseconds
            - latency_ms: Actual latency (passed in config from runner output)
        """
        reasons: list[str] = []
        metrics: dict[str, Any] = {}

        max_latency = config.get("max_latency_ms", float("inf"))
        actual_latency = config.get("latency_ms", 0)

        metrics["latency_ms"] = actual_latency
        metrics["max_latency_ms"] = max_latency

        if actual_latency > max_latency:
            reasons.append(f"Latency {actual_latency:.1f}ms exceeds max {max_latency}ms")
            # Calculate score based on how much over the threshold
            score = max(0.0, 1.0 - (actual_latency - max_latency) / max_latency)
        else:
            score = 1.0

        passed = len(reasons) == 0

        return EvalResult(passed=passed, score=score, reasons=reasons, metrics=metrics)


class TokensEvaluator(Evaluator):
    """Evaluator that checks if token usage is within threshold."""

    @property
    def name(self) -> str:
        return "tokens"

    async def evaluate(
        self,
        output: str,
        expected: Any | None,
        config: dict[str, Any],
    ) -> EvalResult:
        """Evaluate token usage against threshold.

        Config options:
            - max_tokens: Maximum allowed tokens
            - tokens: Actual token count (passed in config from runner output)
        """
        reasons: list[str] = []
        metrics: dict[str, Any] = {}

        max_tokens = config.get("max_tokens", float("inf"))
        actual_tokens = config.get("tokens", 0)

        metrics["tokens"] = actual_tokens
        metrics["max_tokens"] = max_tokens

        if actual_tokens > max_tokens:
            reasons.append(f"Token count {actual_tokens} exceeds max {max_tokens}")
            # Calculate score based on how much over the threshold
            score = max(0.0, 1.0 - (actual_tokens - max_tokens) / max_tokens)
        else:
            score = 1.0

        passed = len(reasons) == 0

        return EvalResult(passed=passed, score=score, reasons=reasons, metrics=metrics)
