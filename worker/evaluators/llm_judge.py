"""LLM-as-judge evaluator with caching."""

import hashlib
import json
import os
import re
from typing import Any

import redis

from worker.evaluators.base import EvalResult, Evaluator
from worker.providers.base import ChatMessage
from worker.providers.openai_compat import OpenAICompatProvider


class LLMJudgeEvaluator(Evaluator):
    """Evaluator that uses an LLM to judge output quality."""

    DEFAULT_RUBRIC = """You are an expert evaluator. Assess the quality of the following output.

## Input
{input}

## Expected Output (if provided)
{expected}

## Actual Output
{output}

## Evaluation Criteria
{criteria}

## Instructions
Evaluate the output and provide your assessment in the following JSON format:
{{
    "score": <number between 0 and 10>,
    "verdict": "<PASS or FAIL>",
    "reasons": ["<reason 1>", "<reason 2>", ...]
}}

Only output the JSON, nothing else."""

    def __init__(self) -> None:
        self._provider: OpenAICompatProvider | None = None
        self._redis: redis.Redis | None = None

    @property
    def name(self) -> str:
        return "llm_judge"

    def _get_provider(self) -> OpenAICompatProvider:
        """Get or create LLM provider."""
        if self._provider is None:
            self._provider = OpenAICompatProvider(
                api_key=os.getenv("LLM_API_KEY", ""),
                base_url=os.getenv("LLM_BASE_URL", "https://api.openai.com/v1"),
            )
        return self._provider

    def _get_redis(self) -> redis.Redis | None:
        """Get Redis client for caching."""
        if self._redis is None:
            redis_url = os.getenv("REDIS_URL")
            if redis_url:
                try:
                    self._redis = redis.from_url(redis_url)
                except Exception:
                    pass
        return self._redis

    def _compute_cache_key(self, output: str, rubric: str, criteria: str) -> str:
        """Compute cache key from output and rubric."""
        content = f"{output}|{rubric}|{criteria}"
        return f"llm_judge:{hashlib.sha256(content.encode()).hexdigest()}"

    def _get_cached_result(self, cache_key: str) -> EvalResult | None:
        """Try to get a cached result."""
        redis_client = self._get_redis()
        if redis_client:
            try:
                cached = redis_client.get(cache_key)
                if cached:
                    data = json.loads(cached)
                    return EvalResult(
                        passed=data["passed"],
                        score=data["score"],
                        reasons=data["reasons"],
                        metrics=data["metrics"],
                    )
            except Exception:
                pass
        return None

    def _cache_result(self, cache_key: str, result: EvalResult, ttl: int = 86400) -> None:
        """Cache an evaluation result."""
        redis_client = self._get_redis()
        if redis_client:
            try:
                data = {
                    "passed": result.passed,
                    "score": result.score,
                    "reasons": result.reasons,
                    "metrics": result.metrics,
                }
                redis_client.setex(cache_key, ttl, json.dumps(data))
            except Exception:
                pass

    async def evaluate(
        self,
        output: str,
        expected: Any | None,
        config: dict[str, Any],
    ) -> EvalResult:
        """Evaluate output using LLM-as-judge.

        Config options:
            - rubric: Custom rubric template (uses DEFAULT_RUBRIC if not provided)
            - criteria: Evaluation criteria to include in prompt
            - model: LLM model to use (default: gpt-4o-mini)
            - pass_threshold: Score threshold for passing (default: 7)
            - input: Original input for context
            - cache_ttl: Cache TTL in seconds (default: 86400)
        """
        rubric = config.get("rubric", self.DEFAULT_RUBRIC)
        criteria = config.get("criteria", "Assess accuracy, completeness, and relevance.")
        model = config.get("model", os.getenv("JUDGE_MODEL", "gpt-4o-mini"))
        pass_threshold = config.get("pass_threshold", 7)
        case_input = config.get("input", "")
        cache_ttl = config.get("cache_ttl", 86400)

        # Check cache first
        cache_key = self._compute_cache_key(output, rubric, criteria)
        cached_result = self._get_cached_result(cache_key)
        if cached_result:
            cached_result.metrics["cached"] = True
            return cached_result

        # Format prompt
        expected_str = json.dumps(expected, indent=2) if expected else "Not provided"
        input_str = json.dumps(case_input, indent=2) if isinstance(case_input, dict) else str(case_input)

        prompt = rubric.format(
            input=input_str,
            expected=expected_str,
            output=output,
            criteria=criteria,
        )

        # Call LLM
        provider = self._get_provider()
        try:
            response = await provider.chat_completion(
                messages=[ChatMessage(role="user", content=prompt)],
                model=model,
                temperature=0.0,
            )

            # Parse response
            content = response.content.strip()
            # Try to extract JSON from response
            json_match = re.search(r'\{[^{}]*\}', content, re.DOTALL)
            if json_match:
                content = json_match.group()

            try:
                result_data = json.loads(content)
            except json.JSONDecodeError:
                return EvalResult(
                    passed=False,
                    score=0.0,
                    reasons=["Failed to parse LLM judge response as JSON"],
                    metrics={"raw_response": response.content},
                )

            # Extract fields
            score = float(result_data.get("score", 0))
            verdict = str(result_data.get("verdict", "FAIL")).upper()
            reasons = result_data.get("reasons", [])

            if not isinstance(reasons, list):
                reasons = [str(reasons)]

            # Normalize score to 0-1
            normalized_score = score / 10.0
            passed = verdict == "PASS" and score >= pass_threshold

            result = EvalResult(
                passed=passed,
                score=normalized_score,
                reasons=reasons,
                metrics={
                    "raw_score": score,
                    "verdict": verdict,
                    "model": model,
                    "tokens_used": response.total_tokens,
                    "cached": False,
                },
            )

            # Cache the result
            self._cache_result(cache_key, result, cache_ttl)

            return result

        except Exception as e:
            return EvalResult(
                passed=False,
                score=0.0,
                reasons=[f"LLM judge error: {str(e)}"],
                metrics={"error": str(e)},
            )
