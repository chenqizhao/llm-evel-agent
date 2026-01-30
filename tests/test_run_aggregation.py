"""Tests for run aggregation and gating logic."""

from typing import Any
from unittest.mock import MagicMock

import pytest


def calculate_summary(
    cases: list[dict[str, Any]],
    gating_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Calculate run summary from cases (mirrors finalize_run logic)."""
    gating_config = gating_config or {}

    total_cases = len(cases)
    completed_cases = sum(1 for c in cases if c.get("status") == "COMPLETED")
    passed_cases = sum(1 for c in cases if c.get("pass_fail") is True)
    failed_cases = sum(1 for c in cases if c.get("pass_fail") is False)

    # Calculate latency averages
    latencies_baseline = [c.get("latency_ms_baseline") for c in cases if c.get("latency_ms_baseline")]
    latencies_candidate = [c.get("latency_ms_candidate") for c in cases if c.get("latency_ms_candidate")]

    avg_latency_baseline = sum(latencies_baseline) / len(latencies_baseline) if latencies_baseline else None
    avg_latency_candidate = sum(latencies_candidate) / len(latencies_candidate) if latencies_candidate else None

    # P0 pass rate
    p0_cases = [c for c in cases if c.get("priority", 1) == 0]
    p0_passed = sum(1 for c in p0_cases if c.get("pass_fail") is True)
    p0_pass_rate = p0_passed / len(p0_cases) if p0_cases else None

    # Apply gating rules
    gating_reasons: list[str] = []
    gating_passed = True

    # Rule: P0 must all pass
    if gating_config.get("p0_must_pass", True) and p0_cases:
        if p0_passed < len(p0_cases):
            gating_passed = False
            gating_reasons.append(f"P0 cases: {p0_passed}/{len(p0_cases)} passed")

    # Rule: Max fail rate increase
    max_fail_rate_increase = gating_config.get("max_fail_rate_increase", 0.05)
    baseline_fail_rate = gating_config.get("baseline_fail_rate", 0.0)
    current_fail_rate = failed_cases / total_cases if total_cases > 0 else 0.0

    if current_fail_rate - baseline_fail_rate > max_fail_rate_increase:
        gating_passed = False
        gating_reasons.append(
            f"Fail rate increased by {(current_fail_rate - baseline_fail_rate) * 100:.1f}%"
        )

    # Rule: Min pass rate
    min_pass_rate = gating_config.get("min_pass_rate")
    if min_pass_rate is not None:
        pass_rate = passed_cases / total_cases if total_cases > 0 else 0.0
        if pass_rate < min_pass_rate:
            gating_passed = False
            gating_reasons.append(f"Pass rate {pass_rate * 100:.1f}% below minimum {min_pass_rate * 100:.1f}%")

    return {
        "total_cases": total_cases,
        "completed_cases": completed_cases,
        "passed_cases": passed_cases,
        "failed_cases": failed_cases,
        "pass_rate": passed_cases / total_cases if total_cases > 0 else 0.0,
        "avg_latency_baseline": avg_latency_baseline,
        "avg_latency_candidate": avg_latency_candidate,
        "p0_pass_rate": p0_pass_rate,
        "gating_passed": gating_passed,
        "gating_reasons": gating_reasons,
    }


class TestRunAggregation:
    """Tests for run aggregation logic."""

    def test_basic_aggregation(self):
        """Test basic metric aggregation."""
        cases = [
            {"status": "COMPLETED", "pass_fail": True, "latency_ms_candidate": 100},
            {"status": "COMPLETED", "pass_fail": True, "latency_ms_candidate": 200},
            {"status": "COMPLETED", "pass_fail": False, "latency_ms_candidate": 150},
        ]

        summary = calculate_summary(cases)

        assert summary["total_cases"] == 3
        assert summary["completed_cases"] == 3
        assert summary["passed_cases"] == 2
        assert summary["failed_cases"] == 1
        assert summary["pass_rate"] == pytest.approx(2 / 3)
        assert summary["avg_latency_candidate"] == pytest.approx(150)

    def test_p0_all_pass_gating(self):
        """Test P0 gating when all P0 cases pass."""
        cases = [
            {"status": "COMPLETED", "pass_fail": True, "priority": 0},
            {"status": "COMPLETED", "pass_fail": True, "priority": 0},
            {"status": "COMPLETED", "pass_fail": False, "priority": 1},
        ]

        gating_config = {"p0_must_pass": True, "max_fail_rate_increase": 1.0}
        summary = calculate_summary(cases, gating_config)

        assert summary["p0_pass_rate"] == 1.0
        assert summary["gating_passed"] is True

    def test_p0_fail_gating(self):
        """Test P0 gating when a P0 case fails."""
        cases = [
            {"status": "COMPLETED", "pass_fail": True, "priority": 0},
            {"status": "COMPLETED", "pass_fail": False, "priority": 0},
            {"status": "COMPLETED", "pass_fail": True, "priority": 1},
        ]

        gating_config = {"p0_must_pass": True, "max_fail_rate_increase": 1.0}
        summary = calculate_summary(cases, gating_config)

        assert summary["p0_pass_rate"] == 0.5
        assert summary["gating_passed"] is False
        assert any("P0" in r for r in summary["gating_reasons"])

    def test_fail_rate_increase_gating(self):
        """Test fail rate increase gating."""
        cases = [
            {"status": "COMPLETED", "pass_fail": False},
            {"status": "COMPLETED", "pass_fail": False},
            {"status": "COMPLETED", "pass_fail": False},
            {"status": "COMPLETED", "pass_fail": True},
            {"status": "COMPLETED", "pass_fail": True},
        ]

        # 60% fail rate, baseline was 10%, increase is 50%
        gating_config = {
            "p0_must_pass": False,
            "baseline_fail_rate": 0.1,
            "max_fail_rate_increase": 0.05,
        }
        summary = calculate_summary(cases, gating_config)

        assert summary["gating_passed"] is False
        assert any("Fail rate increased" in r for r in summary["gating_reasons"])

    def test_fail_rate_within_threshold(self):
        """Test fail rate within acceptable threshold."""
        cases = [
            {"status": "COMPLETED", "pass_fail": False},
            {"status": "COMPLETED", "pass_fail": True},
            {"status": "COMPLETED", "pass_fail": True},
            {"status": "COMPLETED", "pass_fail": True},
            {"status": "COMPLETED", "pass_fail": True},
        ]

        # 20% fail rate, baseline was 15%, increase is 5%
        gating_config = {
            "p0_must_pass": False,
            "baseline_fail_rate": 0.15,
            "max_fail_rate_increase": 0.10,
        }
        summary = calculate_summary(cases, gating_config)

        assert summary["gating_passed"] is True

    def test_min_pass_rate_gating(self):
        """Test minimum pass rate gating."""
        cases = [
            {"status": "COMPLETED", "pass_fail": True},
            {"status": "COMPLETED", "pass_fail": True},
            {"status": "COMPLETED", "pass_fail": False},
            {"status": "COMPLETED", "pass_fail": False},
            {"status": "COMPLETED", "pass_fail": False},
        ]

        # 40% pass rate, minimum is 50%
        gating_config = {
            "p0_must_pass": False,
            "max_fail_rate_increase": 1.0,
            "min_pass_rate": 0.5,
        }
        summary = calculate_summary(cases, gating_config)

        assert summary["gating_passed"] is False
        assert any("Pass rate" in r for r in summary["gating_reasons"])

    def test_empty_cases(self):
        """Test handling of empty cases list."""
        summary = calculate_summary([])

        assert summary["total_cases"] == 0
        assert summary["pass_rate"] == 0.0
        assert summary["gating_passed"] is True  # No failures = pass

    def test_latency_aggregation(self):
        """Test latency aggregation with missing values."""
        cases = [
            {"status": "COMPLETED", "pass_fail": True, "latency_ms_baseline": 100, "latency_ms_candidate": 150},
            {"status": "COMPLETED", "pass_fail": True, "latency_ms_baseline": 200, "latency_ms_candidate": 250},
            {"status": "COMPLETED", "pass_fail": True},  # Missing latency
        ]

        summary = calculate_summary(cases)

        assert summary["avg_latency_baseline"] == pytest.approx(150)
        assert summary["avg_latency_candidate"] == pytest.approx(200)

    def test_no_p0_cases(self):
        """Test behavior when no P0 cases exist."""
        cases = [
            {"status": "COMPLETED", "pass_fail": True, "priority": 1},
            {"status": "COMPLETED", "pass_fail": False, "priority": 2},
        ]

        gating_config = {"p0_must_pass": True, "max_fail_rate_increase": 1.0}
        summary = calculate_summary(cases, gating_config)

        assert summary["p0_pass_rate"] is None
        assert summary["gating_passed"] is True  # No P0 cases to fail

    def test_multiple_gating_failures(self):
        """Test multiple gating rule failures."""
        cases = [
            {"status": "COMPLETED", "pass_fail": False, "priority": 0},
            {"status": "COMPLETED", "pass_fail": False, "priority": 1},
            {"status": "COMPLETED", "pass_fail": False, "priority": 1},
        ]

        gating_config = {
            "p0_must_pass": True,
            "baseline_fail_rate": 0.0,
            "max_fail_rate_increase": 0.1,
            "min_pass_rate": 0.5,
        }
        summary = calculate_summary(cases, gating_config)

        assert summary["gating_passed"] is False
        assert len(summary["gating_reasons"]) >= 2  # Multiple failures

    def test_all_cases_pass(self):
        """Test when all cases pass."""
        cases = [
            {"status": "COMPLETED", "pass_fail": True, "priority": 0},
            {"status": "COMPLETED", "pass_fail": True, "priority": 1},
            {"status": "COMPLETED", "pass_fail": True, "priority": 2},
        ]

        gating_config = {
            "p0_must_pass": True,
            "max_fail_rate_increase": 0.0,
            "min_pass_rate": 0.9,
        }
        summary = calculate_summary(cases, gating_config)

        assert summary["pass_rate"] == 1.0
        assert summary["gating_passed"] is True
        assert len(summary["gating_reasons"]) == 0
