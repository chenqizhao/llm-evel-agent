"""Artifact routes for presigned URL generation."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.database import get_db
from app.models.project import Project
from app.models.run import Run
from app.models.run_case import RunCase
from app.models.suite import Suite
from app.models.user import User
from app.services.artifact_service import get_artifact_service

router = APIRouter(prefix="/artifacts", tags=["artifacts"])


class PresignedUrlResponse(BaseModel):
    """Response containing a presigned URL."""

    url: str = Field(..., description="Presigned URL for artifact access")
    expires_in: int = Field(..., description="URL expiration time in seconds")


async def verify_case_access(
    case_id: uuid.UUID,
    current_user: User,
    db: AsyncSession,
) -> RunCase:
    """Verify user has access to a run case through project ownership."""
    # Join through run -> suite -> project to verify ownership
    query = (
        select(RunCase)
        .join(Run, RunCase.run_id == Run.id)
        .join(Suite, Run.suite_id == Suite.id)
        .join(Project, Suite.project_id == Project.id)
        .where(
            RunCase.id == case_id,
            Project.owner_user_id == current_user.id,
        )
    )
    result = await db.execute(query)
    case = result.scalar_one_or_none()

    if not case:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Run case not found or access denied",
        )

    return case


@router.get("/case/{case_id}/baseline", response_model=PresignedUrlResponse)
async def get_baseline_artifact_url(
    case_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    expires_in: int = Query(default=3600, ge=60, le=86400),
) -> PresignedUrlResponse:
    """Get presigned URL for baseline artifact."""
    case = await verify_case_access(case_id, current_user, db)

    if not case.baseline_artifact_uri:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Baseline artifact not found",
        )

    artifact_service = get_artifact_service()
    url = await artifact_service.get_presigned_url(case.baseline_artifact_uri, expires_in)

    return PresignedUrlResponse(url=url, expires_in=expires_in)


@router.get("/case/{case_id}/candidate", response_model=PresignedUrlResponse)
async def get_candidate_artifact_url(
    case_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    expires_in: int = Query(default=3600, ge=60, le=86400),
) -> PresignedUrlResponse:
    """Get presigned URL for candidate artifact."""
    case = await verify_case_access(case_id, current_user, db)

    if not case.candidate_artifact_uri:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Candidate artifact not found",
        )

    artifact_service = get_artifact_service()
    url = await artifact_service.get_presigned_url(case.candidate_artifact_uri, expires_in)

    return PresignedUrlResponse(url=url, expires_in=expires_in)


@router.get("/dataset/{uri:path}", response_model=PresignedUrlResponse)
async def get_dataset_artifact_url(
    uri: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    expires_in: int = Query(default=3600, ge=60, le=86400),
) -> PresignedUrlResponse:
    """Get presigned URL for a dataset artifact by URI.

    Note: This endpoint verifies access by checking if the URI corresponds
    to a dataset owned by the user.
    """
    # Extract project_id from URI pattern: {project_id}/datasets/...
    parts = uri.split("/")
    if len(parts) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid artifact URI",
        )

    try:
        project_id = uuid.UUID(parts[0])
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid project ID in URI",
        )

    # Verify project ownership
    query = select(Project).where(
        Project.id == project_id,
        Project.owner_user_id == current_user.id,
    )
    result = await db.execute(query)
    if not result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Artifact not found or access denied",
        )

    artifact_service = get_artifact_service()
    url = await artifact_service.get_presigned_url(uri, expires_in)

    return PresignedUrlResponse(url=url, expires_in=expires_in)
