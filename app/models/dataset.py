"""Dataset model."""

import uuid
from typing import Any

from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSON, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel


class Dataset(BaseModel):
    """Dataset model - collection of test cases."""

    __tablename__ = "datasets"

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
    storage_uri: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    format: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="jsonl",
    )
    row_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )
    schema_json: Mapped[dict[str, Any] | None] = mapped_column(
        JSON,
        nullable=True,
    )

    # Relationships
    project = relationship("Project", back_populates="datasets")
    suites = relationship("Suite", back_populates="dataset")

    def __repr__(self) -> str:
        return f"<Dataset(id={self.id}, name={self.name}, rows={self.row_count})>"
