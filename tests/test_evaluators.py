"""Tests for evaluators."""

import pytest

from worker.evaluators.deterministic import (
    JSONParseEvaluator,
    LatencyEvaluator,
    RegexEvaluator,
    TokensEvaluator,
)


class TestJSONParseEvaluator:
    """Tests for JSONParseEvaluator."""

    @pytest.fixture
    def evaluator(self) -> JSONParseEvaluator:
        return JSONParseEvaluator()

    @pytest.mark.asyncio
    async def test_valid_json_object(self, evaluator: JSONParseEvaluator):
        """Test evaluation of valid JSON object."""
        result = await evaluator.evaluate(
            output='{"name": "test", "value": 42}',
            expected=None,
            config={},
        )

        assert result.passed is True
        assert result.score == 1.0
        assert result.metrics["is_valid_json"] is True

    @pytest.mark.asyncio
    async def test_invalid_json(self, evaluator: JSONParseEvaluator):
        """Test evaluation of invalid JSON."""
        result = await evaluator.evaluate(
            output="not valid json",
            expected=None,
            config={},
        )

        assert result.passed is False
        assert result.score == 0.0
        assert result.metrics["is_valid_json"] is False
        assert any("Invalid JSON" in r for r in result.reasons)

    @pytest.mark.asyncio
    async def test_required_fields_present(self, evaluator: JSONParseEvaluator):
        """Test that required fields are checked."""
        result = await evaluator.evaluate(
            output='{"name": "test", "value": 42}',
            expected=None,
            config={"required_fields": ["name", "value"]},
        )

        assert result.passed is True
        assert result.metrics.get("missing_fields", []) == []

    @pytest.mark.asyncio
    async def test_required_fields_missing(self, evaluator: JSONParseEvaluator):
        """Test that missing required fields fail."""
        result = await evaluator.evaluate(
            output='{"name": "test"}',
            expected=None,
            config={"required_fields": ["name", "value", "extra"]},
        )

        assert result.passed is False
        assert "value" in result.metrics.get("missing_fields", [])
        assert "extra" in result.metrics.get("missing_fields", [])

    @pytest.mark.asyncio
    async def test_forbidden_fields(self, evaluator: JSONParseEvaluator):
        """Test that forbidden fields fail."""
        result = await evaluator.evaluate(
            output='{"name": "test", "secret": "password"}',
            expected=None,
            config={"forbidden_fields": ["secret", "password"]},
        )

        assert result.passed is False
        assert "secret" in result.metrics.get("forbidden_fields_present", [])

    @pytest.mark.asyncio
    async def test_expected_type_check(self, evaluator: JSONParseEvaluator):
        """Test expected type validation."""
        # Test array when object expected
        result = await evaluator.evaluate(
            output='[1, 2, 3]',
            expected=None,
            config={"expected_type": "object"},
        )

        assert result.passed is False
        assert any("Expected object" in r for r in result.reasons)


class TestRegexEvaluator:
    """Tests for RegexEvaluator."""

    @pytest.fixture
    def evaluator(self) -> RegexEvaluator:
        return RegexEvaluator()

    @pytest.mark.asyncio
    async def test_include_pattern_match(self, evaluator: RegexEvaluator):
        """Test matching include patterns."""
        result = await evaluator.evaluate(
            output="The answer is 42",
            expected=None,
            config={"include_patterns": [r"\d+", r"answer"]},
        )

        assert result.passed is True
        assert result.score == 1.0

    @pytest.mark.asyncio
    async def test_include_pattern_no_match(self, evaluator: RegexEvaluator):
        """Test failing include patterns."""
        result = await evaluator.evaluate(
            output="No numbers here",
            expected=None,
            config={"include_patterns": [r"\d+"]},
        )

        assert result.passed is False
        assert any("not found" in r.lower() for r in result.reasons)

    @pytest.mark.asyncio
    async def test_exclude_pattern_match(self, evaluator: RegexEvaluator):
        """Test failing exclude patterns."""
        result = await evaluator.evaluate(
            output="This is an error message",
            expected=None,
            config={"exclude_patterns": [r"error", r"fail"]},
        )

        assert result.passed is False
        assert any("Forbidden pattern" in r for r in result.reasons)

    @pytest.mark.asyncio
    async def test_exclude_pattern_no_match(self, evaluator: RegexEvaluator):
        """Test passing exclude patterns."""
        result = await evaluator.evaluate(
            output="This is a success message",
            expected=None,
            config={"exclude_patterns": [r"error", r"fail"]},
        )

        assert result.passed is True

    @pytest.mark.asyncio
    async def test_case_insensitive(self, evaluator: RegexEvaluator):
        """Test case-insensitive matching."""
        result = await evaluator.evaluate(
            output="This is ERROR",
            expected=None,
            config={
                "exclude_patterns": [r"error"],
                "case_sensitive": False,
            },
        )

        assert result.passed is False

    @pytest.mark.asyncio
    async def test_invalid_regex(self, evaluator: RegexEvaluator):
        """Test handling of invalid regex patterns."""
        result = await evaluator.evaluate(
            output="test",
            expected=None,
            config={"include_patterns": [r"[invalid"]},
        )

        assert result.passed is False
        assert any("Invalid regex" in r for r in result.reasons)


class TestLatencyEvaluator:
    """Tests for LatencyEvaluator."""

    @pytest.fixture
    def evaluator(self) -> LatencyEvaluator:
        return LatencyEvaluator()

    @pytest.mark.asyncio
    async def test_latency_within_threshold(self, evaluator: LatencyEvaluator):
        """Test latency within threshold passes."""
        result = await evaluator.evaluate(
            output="",
            expected=None,
            config={"max_latency_ms": 1000, "latency_ms": 500},
        )

        assert result.passed is True
        assert result.score == 1.0
        assert result.metrics["latency_ms"] == 500

    @pytest.mark.asyncio
    async def test_latency_exceeds_threshold(self, evaluator: LatencyEvaluator):
        """Test latency exceeding threshold fails."""
        result = await evaluator.evaluate(
            output="",
            expected=None,
            config={"max_latency_ms": 1000, "latency_ms": 1500},
        )

        assert result.passed is False
        assert result.score < 1.0
        assert any("exceeds" in r.lower() for r in result.reasons)

    @pytest.mark.asyncio
    async def test_latency_exactly_at_threshold(self, evaluator: LatencyEvaluator):
        """Test latency exactly at threshold passes."""
        result = await evaluator.evaluate(
            output="",
            expected=None,
            config={"max_latency_ms": 1000, "latency_ms": 1000},
        )

        assert result.passed is True


class TestTokensEvaluator:
    """Tests for TokensEvaluator."""

    @pytest.fixture
    def evaluator(self) -> TokensEvaluator:
        return TokensEvaluator()

    @pytest.mark.asyncio
    async def test_tokens_within_threshold(self, evaluator: TokensEvaluator):
        """Test token count within threshold passes."""
        result = await evaluator.evaluate(
            output="",
            expected=None,
            config={"max_tokens": 1000, "tokens": 500},
        )

        assert result.passed is True
        assert result.score == 1.0

    @pytest.mark.asyncio
    async def test_tokens_exceeds_threshold(self, evaluator: TokensEvaluator):
        """Test token count exceeding threshold fails."""
        result = await evaluator.evaluate(
            output="",
            expected=None,
            config={"max_tokens": 1000, "tokens": 1500},
        )

        assert result.passed is False
        assert result.score < 1.0
        assert any("exceeds" in r.lower() for r in result.reasons)

    @pytest.mark.asyncio
    async def test_no_threshold(self, evaluator: TokensEvaluator):
        """Test that no threshold always passes."""
        result = await evaluator.evaluate(
            output="",
            expected=None,
            config={"tokens": 10000},  # No max_tokens set
        )

        assert result.passed is True
        assert result.score == 1.0
