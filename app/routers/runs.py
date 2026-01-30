"""Run routes."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.database import get_db
from app.models.project import Project
from app.models.run import Run
from app.models.run_case import RunCase
from app.models.suite import Suite
from app.models.user import User
from app.models.version import Version
from app.schemas.common import PaginatedResponse
from app.schemas.run import RunCaseResponse, RunCreate, RunResponse
from app.services.run_service import RunService

router = APIRouter(prefix="/projects/{project_id}/suites/{suite_id}/runs", tags=["runs"])


async def get_suite_or_404(
    project_id: uuid.UUID,
    suite_id: uuid.UUID,
    current_user: User,
    db: AsyncSession,
) -> Suite:
    """Get suite and verify ownership through project."""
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


@router.post("", response_model=RunResponse, status_code=status.HTTP_201_CREATED)
async def create_run(
    project_id: uuid.UUID,
    suite_id: uuid.UUID,
    run_data: RunCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> RunResponse:
    """Create and start a new run."""
    suite = await get_suite_or_404(project_id, suite_id, current_user, db)

    # Verify versions exist and belong to this suite
    for version_id in [run_data.baseline_version_id, run_data.candidate_version_id]:
        version_query = select(Version).where(
            Version.id == version_id,
            Version.suite_id == suite_id,
        )
        version_result = await db.execute(version_query)
        if not version_result.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Version {version_id} not found in suite",
            )

    run_service = RunService(db)
    run = await run_service.create_run(
        suite_id=suite.id,
        baseline_version_id=run_data.baseline_version_id,
        candidate_version_id=run_data.candidate_version_id,
    )

    return RunResponse.model_validate(run)


@router.get("", response_model=PaginatedResponse[RunResponse])
async def list_runs(
    project_id: uuid.UUID,
    suite_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    status_filter: str | None = Query(default=None, alias="status"),
) -> PaginatedResponse[RunResponse]:
    """List runs for a suite."""
    await get_suite_or_404(project_id, suite_id, current_user, db)

    # Build query conditions
    conditions = [Run.suite_id == suite_id]
    if status_filter:
        conditions.append(Run.status == status_filter)

    # Get total count
    count_query = select(func.count()).select_from(Run).where(*conditions)
    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    # Get items
    query = (
        select(Run)
        .where(*conditions)
        .order_by(Run.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    result = await db.execute(query)
    runs = result.scalars().all()

    return PaginatedResponse(
        items=[RunResponse.model_validate(r) for r in runs],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.get("/{run_id}", response_model=RunResponse)
async def get_run(
    project_id: uuid.UUID,
    suite_id: uuid.UUID,
    run_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> RunResponse:
    """Get a run by ID."""
    await get_suite_or_404(project_id, suite_id, current_user, db)

    query = select(Run).where(
        Run.id == run_id,
        Run.suite_id == suite_id,
    )
    result = await db.execute(query)
    run = result.scalar_one_or_none()

    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Run not found",
        )

    return RunResponse.model_validate(run)


@router.get("/{run_id}/cases", response_model=PaginatedResponse[RunCaseResponse])
async def list_run_cases(
    project_id: uuid.UUID,
    suite_id: uuid.UUID,
    run_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    only_failing: bool = Query(default=False),
) -> PaginatedResponse[RunCaseResponse]:
    """List cases for a run."""
    await get_suite_or_404(project_id, suite_id, current_user, db)

    # Verify run exists
    run_query = select(Run).where(
        Run.id == run_id,
        Run.suite_id == suite_id,
    )
    run_result = await db.execute(run_query)
    if not run_result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Run not found",
        )

    # Build query conditions
    conditions = [RunCase.run_id == run_id]
    if only_failing:
        conditions.append(RunCase.pass_fail == False)  # noqa: E712

    # Get total count
    count_query = select(func.count()).select_from(RunCase).where(*conditions)
    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    # Get items
    query = (
        select(RunCase)
        .where(*conditions)
        .order_by(RunCase.created_at)
        .offset(skip)
        .limit(limit)
    )
    result = await db.execute(query)
    cases = result.scalars().all()

    return PaginatedResponse(
        items=[RunCaseResponse.model_validate(c) for c in cases],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.post("/{run_id}/cancel", response_model=RunResponse)
async def cancel_run(
    project_id: uuid.UUID,
    suite_id: uuid.UUID,
    run_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> RunResponse:
    """Cancel a running or pending run."""
    await get_suite_or_404(project_id, suite_id, current_user, db)

    query = select(Run).where(
        Run.id == run_id,
        Run.suite_id == suite_id,
    )
    result = await db.execute(query)
    run = result.scalar_one_or_none()

    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Run not found",
        )

    if run.status not in ["PENDING", "RUNNING"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot cancel run with status {run.status}",
        )

    run.status = "CANCELLED"
    await db.flush()
    await db.refresh(run)

    return RunResponse.model_validate(run)
