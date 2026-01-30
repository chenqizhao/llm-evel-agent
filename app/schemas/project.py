"""Project Pydantic schemas."""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class ProjectCreate(BaseModel):
    """Schema for creating a new project."""

    name: str = Field(..., min_length=1, max_length=255, description="Project name")


class ProjectUpdate(BaseModel):
    """Schema for updating a project."""

    name: str | None = Field(default=None, min_length=1, max_length=255, description="Project name")


class ProjectResponse(BaseModel):
    """Schema for project response."""

    id: uuid.UUID = Field(..., description="Project unique identifier")
    owner_user_id: uuid.UUID = Field(..., description="Owner user ID")
    name: str = Field(..., description="Project name")
    created_at: datetime = Field(..., description="Project creation timestamp")

    model_config = {"from_attributes": True}
