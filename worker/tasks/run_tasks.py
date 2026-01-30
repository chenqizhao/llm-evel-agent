"""Celery tasks for run execution."""

import asyncio
import json
import os
import uuid
from datetime import datetime, timezone
from typing import Any

from celery import chord, shared_task
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.models.dataset import Dataset
from app.models.run import Run
from app.models.run_case import RunCase
from app.models.suite import Suite
from app.models.version import Version

# Sync database connection for Celery tasks
DATABASE_URL_SYNC = os.getenv(
    "DATABASE_URL_SYNC",
    "postgresql+psycopg2://postgres:postgres@localhost:5432/llm_eval",
)
engine = create_engine(DATABASE_URL_SYNC, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine)


def get_db_session() -> Session:
    """Get a sync database session for Celery tasks."""
    return SessionLocal()


@shared_task(bind=True, max_retries=3)
def start_run(self, run_id: str) -> None:
    """Start a run by loading data and dispatching case tasks.

    This task:
    1. Sets run status to RUNNING
    2. Loads the dataset cases
    3. Creates RunCase records for each case
    4. Dispatches execute_case tasks as a chord with finalize_run callback
    """
    db = get_db_session()
    try:
        # Load run with related data
        run = db.execute(select(Run).where(Run.id == uuid.UUID(run_id))).scalar_one_or_none()
        if not run:
            raise ValueError(f"Run {run_id} not found")

        # Check if already running or completed
        if run.status not in ("PENDING", "RUNNING"):
            return

        # Update status
        run.status = "RUNNING"
        run.started_at = datetime.now(timezone.utc)
        db.commit()

        # Load suite and dataset
        suite = db.execute(select(Suite).where(Suite.id == run.suite_id)).scalar_one()
        if not suite.dataset_id:
            raise ValueError("Suite has no dataset configured")

        dataset = db.execute(
            select(Dataset).where(Dataset.id == suite.dataset_id)
        ).scalar_one()

        # Load versions
        baseline_version = db.execute(
            select(Version).where(Version.id == run.baseline_version_id)
        ).scalar_one()
        candidate_version = db.execute(
            select(Version).where(Version.id == run.candidate_version_id)
        ).scalar_one()

        # Load cases from storage
        cases = _load_cases_sync(dataset.storage_uri)

        if not cases:
            run.status = "FAILED"
            run.error_message = "Dataset is empty"
            run.finished_at = datetime.now(timezone.utc)
            db.commit()
            return

        # Create RunCase records
        case_tasks = []
        for case in cases:
            run_case = RunCase(
                run_id=run.id,
                case_id=case["id"],
                status="PENDING",
            )
            db.add(run_case)
            db.flush()

            # Prepare task data
            task_data = {
                "run_id": str(run.id),
                "run_case_id": str(run_case.id),
                "case": case,
                "suite_config": {
                    "target_type": suite.target_type,
                    "target_config": suite.target_config_json or {},
                    "evaluator_config": suite.evaluator_config_json or {},
                },
                "baseline_config": baseline_version.config_json or {},
                "candidate_config": candidate_version.config_json or {},
            }
            case_tasks.append(execute_case.s(task_data))

        db.commit()

        # Dispatch as chord: all execute_case tasks, then finalize_run
        if case_tasks:
            callback = finalize_run.s(run_id)
            chord(case_tasks)(callback)

    except Exception as e:
        db.rollback()
        # Update run status to failed
        try:
            run = db.execute(
                select(Run).where(Run.id == uuid.UUID(run_id))
            ).scalar_one_or_none()
            if run:
                run.status = "FAILED"
                run.error_message = str(e)
                run.finished_at = datetime.now(timezone.utc)
                db.commit()
        except Exception:
            pass
        raise self.retry(exc=e, countdown=60)
    finally:
        db.close()


@shared_task(bind=True, max_retries=3, rate_limit="50/m")
def execute_case(self, task_data: dict[str, Any]) -> dict[str, Any]:
    """Execute a single test case for both baseline and candidate.

    This task:
    1. Runs the case against baseline version
    2. Runs the case against candidate version
    3. Evaluates both outputs
    4. Stores artifacts and updates RunCase record
    """
    db = get_db_session()
    try:
        run_id = task_data["run_id"]
        run_case_id = task_data["run_case_id"]
        case = task_data["case"]
        suite_config = task_data["suite_config"]
        baseline_config = task_data["baseline_config"]
        candidate_config = task_data["candidate_config"]

        # Update case status
        run_case = db.execute(
            select(RunCase).where(RunCase.id == uuid.UUID(run_case_id))
        ).scalar_one()
        run_case.status = "RUNNING"
        db.commit()

        # Run async execution
        result = asyncio.run(
            _execute_case_async(
                case=case,
                suite_config=suite_config,
                baseline_config=baseline_config,
                candidate_config=candidate_config,
                run_id=run_id,
                case_id=case["id"],
            )
        )

        # Update RunCase with results
        run_case.status = "COMPLETED" if not result.get("error") else "FAILED"
        run_case.baseline_artifact_uri = result.get("baseline_artifact_uri")
        run_case.candidate_artifact_uri = result.get("candidate_artifact_uri")
        run_case.metrics_json = result.get("metrics")
        run_case.pass_fail = result.get("passed")
        run_case.fail_reasons_json = result.get("fail_reasons")
        run_case.latency_ms_baseline = result.get("latency_baseline")
        run_case.latency_ms_candidate = result.get("latency_candidate")
        run_case.tokens_baseline = result.get("tokens_baseline")
        run_case.tokens_candidate = result.get("tokens_candidate")

        db.commit()

        return {
            "run_case_id": run_case_id,
            "passed": result.get("passed", False),
            "error": result.get("error"),
        }

    except Exception as e:
        db.rollback()
        # Mark case as failed
        try:
            run_case = db.execute(
                select(RunCase).where(RunCase.id == uuid.UUID(task_data["run_case_id"]))
            ).scalar_one_or_none()
            if run_case:
                run_case.status = "FAILED"
                run_case.fail_reasons_json = [str(e)]
                db.commit()
        except Exception:
            pass
        raise self.retry(exc=e, countdown=30)
    finally:
        db.close()


async def _execute_case_async(
    case: dict[str, Any],
    suite_config: dict[str, Any],
    baseline_config: dict[str, Any],
    candidate_config: dict[str, Any],
    run_id: str,
    case_id: str,
) -> dict[str, Any]:
    """Async execution of a single case."""
    from app.services.artifact_service import get_artifact_service
    from worker.evaluators.base import get_evaluator
    from worker.runners.base import get_runner

    result: dict[str, Any] = {}

    # Get runner
    target_type = suite_config["target_type"]
    runner = get_runner(target_type)

    try:
        # Merge configs
        baseline_full_config = {**suite_config.get("target_config", {}), **baseline_config}
        candidate_full_config = {**suite_config.get("target_config", {}), **candidate_config}

        # Run baseline
        baseline_output = await runner.run(case["input"], baseline_full_config)
        result["latency_baseline"] = baseline_output.latency_ms
        result["tokens_baseline"] = baseline_output.tokens

        # Run candidate
        candidate_output = await runner.run(case["input"], candidate_full_config)
        result["latency_candidate"] = candidate_output.latency_ms
        result["tokens_candidate"] = candidate_output.tokens

        # Store artifacts
        artifact_service = get_artifact_service()
        baseline_artifact = {
            "output": baseline_output.output,
            "latency_ms": baseline_output.latency_ms,
            "tokens": baseline_output.tokens,
            "error": baseline_output.error,
            "meta": baseline_output.raw_provider_meta,
        }
        candidate_artifact = {
            "output": candidate_output.output,
            "latency_ms": candidate_output.latency_ms,
            "tokens": candidate_output.tokens,
            "error": candidate_output.error,
            "meta": candidate_output.raw_provider_meta,
        }

        # Save artifacts
        baseline_uri = f"{run_id}/{case_id}/baseline.json"
        candidate_uri = f"{run_id}/{case_id}/candidate.json"
        await artifact_service.save(baseline_uri, baseline_artifact)
        await artifact_service.save(candidate_uri, candidate_artifact)

        result["baseline_artifact_uri"] = baseline_uri
        result["candidate_artifact_uri"] = candidate_uri

        # Check for runner errors
        if baseline_output.error:
            result["error"] = f"Baseline error: {baseline_output.error}"
            result["passed"] = False
            result["fail_reasons"] = [result["error"]]
            return result

        if candidate_output.error:
            result["error"] = f"Candidate error: {candidate_output.error}"
            result["passed"] = False
            result["fail_reasons"] = [result["error"]]
            return result

        # Run evaluators
        evaluator_configs = suite_config.get("evaluator_config", {}).get("evaluators", [])
        all_metrics: dict[str, Any] = {}
        all_reasons: list[str] = []
        all_passed = True
        total_score = 0.0
        total_weight = 0.0

        for eval_config in evaluator_configs:
            eval_type = eval_config.get("type")
            eval_settings = eval_config.get("config", {})
            weight = eval_config.get("weight", 1.0)
            required = eval_config.get("required", False)

            # Add runtime data to config
            eval_settings["latency_ms"] = candidate_output.latency_ms
            eval_settings["tokens"] = candidate_output.tokens
            eval_settings["input"] = case.get("input")

            try:
                evaluator = get_evaluator(eval_type)
                eval_result = await evaluator.evaluate(
                    output=candidate_output.output,
                    expected=case.get("expected"),
                    config=eval_settings,
                )

                all_metrics[evaluator.name] = eval_result.metrics
                all_metrics[f"{evaluator.name}_score"] = eval_result.score

                total_score += eval_result.score * weight
                total_weight += weight

                if not eval_result.passed:
                    all_reasons.extend(eval_result.reasons)
                    if required:
                        all_passed = False

            except Exception as e:
                all_metrics[eval_type] = {"error": str(e)}
                all_reasons.append(f"Evaluator {eval_type} error: {e}")
                if required:
                    all_passed = False

        # Calculate final score
        final_score = total_score / total_weight if total_weight > 0 else 0.0
        all_metrics["final_score"] = final_score

        result["metrics"] = all_metrics
        result["passed"] = all_passed and len(all_reasons) == 0
        result["fail_reasons"] = all_reasons if all_reasons else None

        return result

    finally:
        await runner.close()


@shared_task(bind=True)
def finalize_run(self, case_results: list[dict[str, Any]], run_id: str) -> None:
    """Finalize a run by aggregating results and applying gating rules.

    This task:
    1. Aggregates metrics from all cases
    2. Applies gating rules
    3. Updates run status and summary
    """
    db = get_db_session()
    try:
        run = db.execute(select(Run).where(Run.id == uuid.UUID(run_id))).scalar_one()

        # Load all cases
        cases = db.execute(
            select(RunCase).where(RunCase.run_id == run.id)
        ).scalars().all()

        # Load suite for gating config
        suite = db.execute(select(Suite).where(Suite.id == run.suite_id)).scalar_one()
        gating_config = (suite.evaluator_config_json or {}).get("gating", {})

        # Aggregate metrics
        total_cases = len(cases)
        completed_cases = sum(1 for c in cases if c.status == "COMPLETED")
        passed_cases = sum(1 for c in cases if c.pass_fail is True)
        failed_cases = sum(1 for c in cases if c.pass_fail is False)

        # Calculate averages
        latencies_baseline = [c.latency_ms_baseline for c in cases if c.latency_ms_baseline]
        latencies_candidate = [c.latency_ms_candidate for c in cases if c.latency_ms_candidate]

        avg_latency_baseline = sum(latencies_baseline) / len(latencies_baseline) if latencies_baseline else None
        avg_latency_candidate = sum(latencies_candidate) / len(latencies_candidate) if latencies_candidate else None

        # Calculate judge scores
        judge_scores_baseline: list[float] = []
        judge_scores_candidate: list[float] = []
        for case in cases:
            metrics = case.metrics_json or {}
            if "llm_judge_score" in metrics:
                judge_scores_candidate.append(metrics["llm_judge_score"])
            if "baseline_judge_score" in metrics:
                judge_scores_baseline.append(metrics["baseline_judge_score"])

        avg_judge_baseline = sum(judge_scores_baseline) / len(judge_scores_baseline) if judge_scores_baseline else None
        avg_judge_candidate = sum(judge_scores_candidate) / len(judge_scores_candidate) if judge_scores_candidate else None

        # P0 pass rate
        p0_cases = [c for c in cases if _get_case_priority(c) == 0]
        p0_passed = sum(1 for c in p0_cases if c.pass_fail is True)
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

        # Rule: Min judge score
        min_judge_score = gating_config.get("min_judge_score")
        if min_judge_score and avg_judge_candidate is not None:
            if avg_judge_candidate < min_judge_score:
                gating_passed = False
                gating_reasons.append(
                    f"Judge score {avg_judge_candidate:.2f} below minimum {min_judge_score}"
                )

        # Build summary
        summary = {
            "total_cases": total_cases,
            "completed_cases": completed_cases,
            "passed_cases": passed_cases,
            "failed_cases": failed_cases,
            "pass_rate": passed_cases / total_cases if total_cases > 0 else 0.0,
            "avg_latency_baseline": avg_latency_baseline,
            "avg_latency_candidate": avg_latency_candidate,
            "avg_judge_score_baseline": avg_judge_baseline,
            "avg_judge_score_candidate": avg_judge_candidate,
            "p0_pass_rate": p0_pass_rate,
            "gating_passed": gating_passed,
            "gating_reasons": gating_reasons,
        }

        # Update run
        run.summary_json = summary
        run.status = "DONE" if gating_passed else "FAILED"
        run.finished_at = datetime.now(timezone.utc)

        if not gating_passed:
            run.error_message = "; ".join(gating_reasons)

        db.commit()

    except Exception as e:
        db.rollback()
        try:
            run = db.execute(
                select(Run).where(Run.id == uuid.UUID(run_id))
            ).scalar_one_or_none()
            if run:
                run.status = "FAILED"
                run.error_message = f"Finalization error: {str(e)}"
                run.finished_at = datetime.now(timezone.utc)
                db.commit()
        except Exception:
            pass
        raise
    finally:
        db.close()


def _load_cases_sync(storage_uri: str) -> list[dict[str, Any]]:
    """Synchronously load cases from storage."""
    import os

    from app.config import get_settings

    settings = get_settings()

    if settings.artifact_store == "local":
        path = os.path.join(settings.artifact_local_path, storage_uri)
        with open(path, "r") as f:
            return [json.loads(line) for line in f if line.strip()]
    else:
        # S3 loading
        import boto3

        s3 = boto3.client("s3", region_name=settings.aws_region)
        response = s3.get_object(Bucket=settings.s3_bucket, Key=storage_uri)
        content = response["Body"].read().decode("utf-8")
        return [json.loads(line) for line in content.split("\n") if line.strip()]


def _get_case_priority(run_case: RunCase) -> int:
    """Get the priority of a case (from metrics or default to 1)."""
    metrics = run_case.metrics_json or {}
    return metrics.get("priority", 1)
