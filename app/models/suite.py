"""Suite model."""

import uuid
from typing import Any

from sqlalchemy import ForeignKey, String
from sqlalchemy.dialects.postgresql import JSON, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel, TimestampMixin


class Suite(BaseModel, TimestampMixin):
    """Suite model - test configuration with target and evaluators."""

    __tablename__ = "suites"

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("datasets.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    target_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="PROMPT_TEMPLATE",
    )
    target_config_json: Mapped[dict[str, Any] | None] = mapped_column(
        JSON,
        nullable=True,
    )
    evaluator_config_json: Mapped[dict[str, Any] | None] = mapped_column(
        JSON,
        nullable=True,
    )

    # Relationships
    project = relationship("Project", back_populates="suites")
    dataset = relationship("Dataset", back_populates="suites")
    versions = relationship("Version", back_populates="suite", cascade="all, delete-orphan")
    runs = relationship("Run", back_populates="suite", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<Suite(id={self.id}, name={self.name}, target={self.target_type})>"
