"""RunCase model."""

import uuid
from typing import Any

from sqlalchemy import Boolean, Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSON, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel


class RunCase(BaseModel):
    """RunCase model - individual test case result within a run."""

    __tablename__ = "run_cases"

    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    case_id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="PENDING",
    )
    baseline_artifact_uri: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    candidate_artifact_uri: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    metrics_json: Mapped[dict[str, Any] | None] = mapped_column(
        JSON,
        nullable=True,
    )
    pass_fail: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
    )
    fail_reasons_json: Mapped[list[str] | None] = mapped_column(
        JSON,
        nullable=True,
    )
    latency_ms_baseline: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
    )
    latency_ms_candidate: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
    )
    tokens_baseline: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )
    tokens_candidate: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    # Relationships
    run = relationship("Run", back_populates="cases")

    def __repr__(self) -> str:
        return f"<RunCase(id={self.id}, case_id={self.case_id}, status={self.status})>"
