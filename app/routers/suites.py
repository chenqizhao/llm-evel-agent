"""Suite routes."""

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
from app.schemas.common import PaginatedResponse
from app.schemas.suite import SuiteCreate, SuiteResponse, SuiteUpdate

router = APIRouter(prefix="/projects/{project_id}/suites", tags=["suites"])


async def get_project_or_404(
    project_id: uuid.UUID,
    current_user: User,
    db: AsyncSession,
) -> Project:
    """Get project and verify ownership."""
    query = select(Project).where(
        Project.id == project_id,
        Project.owner_user_id == current_user.id,
    )
    result = await db.execute(query)
    project = result.scalar_one_or_none()

    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )
    return project


@router.post("", response_model=SuiteResponse, status_code=status.HTTP_201_CREATED)
async def create_suite(
    project_id: uuid.UUID,
    suite_data: SuiteCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SuiteResponse:
    """Create a new suite."""
    project = await get_project_or_404(project_id, current_user, db)

    suite = Suite(
        project_id=project.id,
        name=suite_data.name,
        dataset_id=suite_data.dataset_id,
        target_type=suite_data.target_type.value,
        target_config_json=suite_data.target_config_json,
        evaluator_config_json=suite_data.evaluator_config_json,
    )
    db.add(suite)
    await db.flush()
    await db.refresh(suite)
    return SuiteResponse.model_validate(suite)


@router.get("", response_model=PaginatedResponse[SuiteResponse])
async def list_suites(
    project_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
) -> PaginatedResponse[SuiteResponse]:
    """List suites for a project."""
    await get_project_or_404(project_id, current_user, db)

    # Get total count
    count_query = select(func.count()).select_from(Suite).where(Suite.project_id == project_id)
    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    # Get items
    query = (
        select(Suite)
        .where(Suite.project_id == project_id)
        .order_by(Suite.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    result = await db.execute(query)
    suites = result.scalars().all()

    return PaginatedResponse(
        items=[SuiteResponse.model_validate(s) for s in suites],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.get("/{suite_id}", response_model=SuiteResponse)
async def get_suite(
    project_id: uuid.UUID,
    suite_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SuiteResponse:
    """Get a suite by ID."""
    await get_project_or_404(project_id, current_user, db)

    query = select(Suite).where(
        Suite.id == suite_id,
        Suite.project_id == project_id,
    )
    result = await db.execute(query)
    suite = result.scalar_one_or_none()

    if not suite:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Suite not found",
        )

    return SuiteResponse.model_validate(suite)


@router.patch("/{suite_id}", response_model=SuiteResponse)
async def update_suite(
    project_id: uuid.UUID,
    suite_id: uuid.UUID,
    suite_data: SuiteUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SuiteResponse:
    """Update a suite."""
    await get_project_or_404(project_id, current_user, db)

    query = select(Suite).where(
        Suite.id == suite_id,
        Suite.project_id == project_id,
    )
    result = await db.execute(query)
    suite = result.scalar_one_or_none()

    if not suite:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Suite not found",
        )

    # Update fields
    update_data = suite_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        if field == "target_type" and value is not None:
            value = value.value
        setattr(suite, field, value)

    await db.flush()
    await db.refresh(suite)
    return SuiteResponse.model_validate(suite)


@router.delete("/{suite_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_suite(
    project_id: uuid.UUID,
    suite_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    """Delete a suite."""
    await get_project_or_404(project_id, current_user, db)

    query = select(Suite).where(
        Suite.id == suite_id,
        Suite.project_id == project_id,
    )
    result = await db.execute(query)
    suite = result.scalar_one_or_none()

    if not suite:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Suite not found",
        )

    await db.delete(suite)
