"""Version Pydantic schemas."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class VersionCreate(BaseModel):
    """Schema for creating a new version."""

    label: str = Field(..., min_length=1, max_length=255, description="Version label (e.g., v1.0)")
    config_json: dict[str, Any] | None = Field(
        default=None,
        description="Version-specific configuration overrides",
    )


class VersionResponse(BaseModel):
    """Schema for version response."""

    id: uuid.UUID = Field(..., description="Version unique identifier")
    suite_id: uuid.UUID = Field(..., description="Parent suite ID")
    label: str = Field(..., description="Version label")
    config_json: dict[str, Any] | None = Field(
        default=None, description="Version-specific configuration"
    )
    created_at: datetime = Field(..., description="Version creation timestamp")

    model_config = {"from_attributes": True}
