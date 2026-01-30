"""Suite Pydantic schemas."""

import uuid
from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class TargetType(str, Enum):
    """Supported target types for suite execution."""

    PROMPT_TEMPLATE = "PROMPT_TEMPLATE"
    HTTP_ENDPOINT = "HTTP_ENDPOINT"


class SuiteCreate(BaseModel):
    """Schema for creating a new suite."""

    name: str = Field(..., min_length=1, max_length=255, description="Suite name")
    dataset_id: uuid.UUID | None = Field(default=None, description="Associated dataset ID")
    target_type: TargetType = Field(
        default=TargetType.PROMPT_TEMPLATE, description="Type of target to execute"
    )
    target_config_json: dict[str, Any] | None = Field(
        default=None,
        description="Target configuration (template, endpoint URL, etc.)",
    )
    evaluator_config_json: dict[str, Any] | None = Field(
        default=None,
        description="Evaluator configurations (deterministic checks, LLM judge, etc.)",
    )


class SuiteUpdate(BaseModel):
    """Schema for updating a suite."""

    name: str | None = Field(default=None, min_length=1, max_length=255, description="Suite name")
    dataset_id: uuid.UUID | None = Field(default=None, description="Associated dataset ID")
    target_type: TargetType | None = Field(default=None, description="Type of target to execute")
    target_config_json: dict[str, Any] | None = Field(
        default=None,
        description="Target configuration",
    )
    evaluator_config_json: dict[str, Any] | None = Field(
        default=None,
        description="Evaluator configurations",
    )


class SuiteResponse(BaseModel):
    """Schema for suite response."""

    id: uuid.UUID = Field(..., description="Suite unique identifier")
    project_id: uuid.UUID = Field(..., description="Parent project ID")
    name: str = Field(..., description="Suite name")
    dataset_id: uuid.UUID | None = Field(default=None, description="Associated dataset ID")
    target_type: str = Field(..., description="Type of target to execute")
    target_config_json: dict[str, Any] | None = Field(
        default=None, description="Target configuration"
    )
    evaluator_config_json: dict[str, Any] | None = Field(
        default=None, description="Evaluator configurations"
    )
    created_at: datetime = Field(..., description="Suite creation timestamp")
    updated_at: datetime = Field(..., description="Suite last update timestamp")

    model_config = {"from_attributes": True}


class TargetConfig(BaseModel):
    """Base configuration for targets."""

    pass


class PromptTemplateConfig(TargetConfig):
    """Configuration for PROMPT_TEMPLATE target type."""

    template: str = Field(..., description="Jinja2 template for the prompt")
    model: str = Field(default="gpt-4o-mini", description="LLM model to use")
    temperature: float = Field(default=0.0, ge=0.0, le=2.0, description="Sampling temperature")
    max_tokens: int | None = Field(default=None, description="Maximum tokens to generate")


class HttpEndpointConfig(TargetConfig):
    """Configuration for HTTP_ENDPOINT target type."""

    url: str = Field(..., description="HTTP endpoint URL")
    method: str = Field(default="POST", description="HTTP method")
    headers: dict[str, str] | None = Field(default=None, description="HTTP headers")
    body_template: str | None = Field(default=None, description="Jinja2 template for request body")
    timeout_seconds: int = Field(default=30, description="Request timeout in seconds")


class EvaluatorConfig(BaseModel):
    """Configuration for a single evaluator."""

    type: str = Field(..., description="Evaluator type (json_parse, regex, latency, llm_judge)")
    config: dict[str, Any] = Field(default_factory=dict, description="Evaluator-specific config")
    weight: float = Field(default=1.0, ge=0.0, description="Weight for scoring")
    required: bool = Field(default=False, description="Whether this evaluator must pass")
