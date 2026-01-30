"""Version routes."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.database import get_db
from app.models.project import Project
from app.models.suite import Suite
from app.models.user import User
from app.models.version import Version
from app.schemas.common import PaginatedResponse
from app.schemas.version import VersionCreate, VersionResponse

router = APIRouter(
    prefix="/projects/{project_id}/suites/{suite_id}/versions", tags=["versions"]
)


async def get_suite_or_404(
    project_id: uuid.UUID,
    suite_id: uuid.UUID,
    current_user: User,
    db: AsyncSession,
) -> Suite:
    """Get suite and verify ownership through project."""
    # First check project ownership
    project_query = select(Project).where(
        Project.id == project_id,
        Project.owner_user_id == current_user.id,
    )
    project_result = await db.execute(project_query)
    project = project_result.scalar_one_or_none()

    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )

    # Then get suite
    suite_query = select(Suite).where(
        Suite.id == suite_id,
        Suite.project_id == project_id,
    )
    suite_result = await db.execute(suite_query)
    suite = suite_result.scalar_one_or_none()

    if not suite:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Suite not found",
        )

    return suite


@router.post("", response_model=VersionResponse, status_code=status.HTTP_201_CREATED)
async def create_version(
    project_id: uuid.UUID,
    suite_id: uuid.UUID,
    version_data: VersionCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> VersionResponse:
    """Create a new version for a suite."""
    suite = await get_suite_or_404(project_id, suite_id, current_user, db)

    version = Version(
        suite_id=suite.id,
        label=version_data.label,
        config_json=version_data.config_json,
    )
    db.add(version)
    await db.flush()
    await db.refresh(version)
    return VersionResponse.model_validate(version)


@router.get("", response_model=PaginatedResponse[VersionResponse])
async def list_versions(
    project_id: uuid.UUID,
    suite_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
) -> PaginatedResponse[VersionResponse]:
    """List versions for a suite."""
    await get_suite_or_404(project_id, suite_id, current_user, db)

    # Get total count
    count_query = select(func.count()).select_from(Version).where(Version.suite_id == suite_id)
    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    # Get items
    query = (
        select(Version)
        .where(Version.suite_id == suite_id)
        .order_by(Version.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    result = await db.execute(query)
    versions = result.scalars().all()

    return PaginatedResponse(
        items=[VersionResponse.model_validate(v) for v in versions],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.get("/{version_id}", response_model=VersionResponse)
async def get_version(
    project_id: uuid.UUID,
    suite_id: uuid.UUID,
    version_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> VersionResponse:
    """Get a version by ID."""
    await get_suite_or_404(project_id, suite_id, current_user, db)

    query = select(Version).where(
        Version.id == version_id,
        Version.suite_id == suite_id,
    )
    result = await db.execute(query)
    version = result.scalar_one_or_none()

    if not version:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Version not found",
        )

    return VersionResponse.model_validate(version)


@router.delete("/{version_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_version(
    project_id: uuid.UUID,
    suite_id: uuid.UUID,
    version_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    """Delete a version."""
    await get_suite_or_404(project_id, suite_id, current_user, db)

    query = select(Version).where(
        Version.id == version_id,
        Version.suite_id == suite_id,
    )
    result = await db.execute(query)
    version = result.scalar_one_or_none()

    if not version:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Version not found",
        )

    await db.delete(version)
