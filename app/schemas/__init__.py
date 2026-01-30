"""Pydantic schemas for request/response validation."""

from app.schemas.auth import LoginRequest, TokenResponse, UserCreate, UserResponse
from app.schemas.common import PaginatedResponse, PaginationParams
from app.schemas.dataset import DatasetCreate, DatasetResponse, DatasetUploadResponse
from app.schemas.project import ProjectCreate, ProjectResponse, ProjectUpdate
from app.schemas.run import (
    RunCaseResponse,
    RunCreate,
    RunResponse,
    RunStatusUpdate,
    RunSummary,
)
from app.schemas.suite import SuiteCreate, SuiteResponse, SuiteUpdate
from app.schemas.version import VersionCreate, VersionResponse

__all__ = [
    # Auth
    "UserCreate",
    "UserResponse",
    "LoginRequest",
    "TokenResponse",
    # Common
    "PaginationParams",
    "PaginatedResponse",
    # Project
    "ProjectCreate",
    "ProjectUpdate",
    "ProjectResponse",
    # Dataset
    "DatasetCreate",
    "DatasetResponse",
    "DatasetUploadResponse",
    # Suite
    "SuiteCreate",
    "SuiteUpdate",
    "SuiteResponse",
    # Version
    "VersionCreate",
    "VersionResponse",
    # Run
    "RunCreate",
    "RunResponse",
    "RunCaseResponse",
    "RunStatusUpdate",
    "RunSummary",
]
