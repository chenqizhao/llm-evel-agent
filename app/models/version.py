"""Version model."""

import uuid
from typing import Any

from sqlalchemy import ForeignKey, String
from sqlalchemy.dialects.postgresql import JSON, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel


class Version(BaseModel):
    """Version model - specific configuration snapshot for a suite."""

    __tablename__ = "versions"

    suite_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("suites.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    label: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    config_json: Mapped[dict[str, Any] | None] = mapped_column(
        JSON,
        nullable=True,
    )

    # Relationships
    suite = relationship("Suite", back_populates="versions")
    baseline_runs = relationship(
        "Run",
        back_populates="baseline_version",
        foreign_keys="Run.baseline_version_id",
    )
    candidate_runs = relationship(
        "Run",
        back_populates="candidate_version",
        foreign_keys="Run.candidate_version_id",
    )

    def __repr__(self) -> str:
        return f"<Version(id={self.id}, label={self.label})>"
