"""Dataset Pydantic schemas."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class DatasetCreate(BaseModel):
    """Schema for creating a dataset (metadata only, file uploaded separately)."""

    name: str = Field(..., min_length=1, max_length=255, description="Dataset name")


class DatasetResponse(BaseModel):
    """Schema for dataset response."""

    id: uuid.UUID = Field(..., description="Dataset unique identifier")
    project_id: uuid.UUID = Field(..., description="Parent project ID")
    name: str = Field(..., description="Dataset name")
    storage_uri: str = Field(..., description="URI where dataset file is stored")
    format: str = Field(..., description="Dataset format (csv, jsonl)")
    row_count: int = Field(..., description="Number of rows/cases in the dataset")
    schema_json: dict[str, Any] | None = Field(
        default=None, description="Detected schema of the dataset"
    )
    created_at: datetime = Field(..., description="Dataset creation timestamp")

    model_config = {"from_attributes": True}


class DatasetUploadResponse(BaseModel):
    """Schema for dataset upload response."""

    dataset: DatasetResponse = Field(..., description="Created dataset metadata")
    rows_processed: int = Field(..., description="Number of rows successfully processed")
    warnings: list[str] = Field(default_factory=list, description="Any warnings during processing")


class DatasetCase(BaseModel):
    """Schema for a single test case in a dataset."""

    id: str = Field(..., description="Unique case identifier")
    input: dict[str, Any] = Field(..., description="Input data for the test case")
    expected: dict[str, Any] | str | None = Field(
        default=None, description="Expected output for evaluation"
    )
    priority: int = Field(default=1, ge=0, le=2, description="Case priority (0=P0, 1=P1, 2=P2)")
    meta: dict[str, Any] | None = Field(default=None, description="Additional metadata")
