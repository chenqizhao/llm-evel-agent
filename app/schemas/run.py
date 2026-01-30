"""Run Pydantic schemas."""

import uuid
from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class RunStatus(str, Enum):
    """Possible statuses for a run."""

    PENDING = "PENDING"
    RUNNING = "RUNNING"
    DONE = "DONE"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class CaseStatus(str, Enum):
    """Possible statuses for a run case."""

    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"


class RunCreate(BaseModel):
    """Schema for creating a new run."""

    baseline_version_id: uuid.UUID = Field(..., description="Baseline version ID for comparison")
    candidate_version_id: uuid.UUID = Field(..., description="Candidate version ID to test")


class RunStatusUpdate(BaseModel):
    """Schema for updating run status."""

    status: RunStatus = Field(..., description="New run status")
    error_message: str | None = Field(default=None, description="Error message if failed")


class RunSummary(BaseModel):
    """Schema for run summary statistics."""

    total_cases: int = Field(default=0, description="Total number of test cases")
    completed_cases: int = Field(default=0, description="Number of completed cases")
    passed_cases: int = Field(default=0, description="Number of passing cases")
    failed_cases: int = Field(default=0, description="Number of failing cases")
    pass_rate: float = Field(default=0.0, description="Pass rate (0.0 to 1.0)")
    avg_latency_baseline: float | None = Field(
        default=None, description="Average baseline latency (ms)"
    )
    avg_latency_candidate: float | None = Field(
        default=None, description="Average candidate latency (ms)"
    )
    avg_judge_score_baseline: float | None = Field(
        default=None, description="Average baseline LLM judge score"
    )
    avg_judge_score_candidate: float | None = Field(
        default=None, description="Average candidate LLM judge score"
    )
    p0_pass_rate: float | None = Field(default=None, description="P0 cases pass rate")
    gating_passed: bool | None = Field(default=None, description="Whether gating criteria passed")
    gating_reasons: list[str] | None = Field(
        default=None, description="Reasons for gating pass/fail"
    )


class RunResponse(BaseModel):
    """Schema for run response."""

    id: uuid.UUID = Field(..., description="Run unique identifier")
    suite_id: uuid.UUID = Field(..., description="Parent suite ID")
    baseline_version_id: uuid.UUID | None = Field(default=None, description="Baseline version ID")
    candidate_version_id: uuid.UUID | None = Field(
        default=None, description="Candidate version ID"
    )
    status: str = Field(..., description="Current run status")
    started_at: datetime | None = Field(default=None, description="Run start timestamp")
    finished_at: datetime | None = Field(default=None, description="Run finish timestamp")
    summary_json: dict[str, Any] | None = Field(default=None, description="Run summary statistics")
    error_message: str | None = Field(default=None, description="Error message if failed")
    created_at: datetime = Field(..., description="Run creation timestamp")

    model_config = {"from_attributes": True}


class RunCaseResponse(BaseModel):
    """Schema for run case response."""

    id: uuid.UUID = Field(..., description="Run case unique identifier")
    run_id: uuid.UUID = Field(..., description="Parent run ID")
    case_id: str = Field(..., description="Test case identifier from dataset")
    status: str = Field(..., description="Case execution status")
    baseline_artifact_uri: str | None = Field(
        default=None, description="URI to baseline output artifact"
    )
    candidate_artifact_uri: str | None = Field(
        default=None, description="URI to candidate output artifact"
    )
    metrics_json: dict[str, Any] | None = Field(
        default=None, description="Evaluation metrics for this case"
    )
    pass_fail: bool | None = Field(default=None, description="Overall pass/fail result")
    fail_reasons_json: list[str] | None = Field(
        default=None, description="Reasons for failure if any"
    )
    latency_ms_baseline: float | None = Field(default=None, description="Baseline latency (ms)")
    latency_ms_candidate: float | None = Field(default=None, description="Candidate latency (ms)")
    tokens_baseline: int | None = Field(default=None, description="Baseline tokens used")
    tokens_candidate: int | None = Field(default=None, description="Candidate tokens used")
    created_at: datetime = Field(..., description="Case creation timestamp")

    model_config = {"from_attributes": True}
