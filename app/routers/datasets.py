"""Dataset routes."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.database import get_db
from app.models.dataset import Dataset
from app.models.project import Project
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.dataset import DatasetResponse, DatasetUploadResponse
from app.services.artifact_service import get_artifact_service
from app.services.dataset_service import DatasetService

router = APIRouter(prefix="/projects/{project_id}/datasets", tags=["datasets"])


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


@router.post("", response_model=DatasetUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_dataset(
    project_id: uuid.UUID,
    name: str = Query(..., min_length=1, max_length=255),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DatasetUploadResponse:
    """Upload a dataset file (CSV or JSONL)."""
    project = await get_project_or_404(project_id, current_user, db)

    # Validate file type
    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Filename is required",
        )

    filename_lower = file.filename.lower()
    if not (filename_lower.endswith(".csv") or filename_lower.endswith(".jsonl")):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File must be CSV or JSONL format",
        )

    # Read file content
    content = await file.read()

    # Process dataset
    artifact_service = get_artifact_service()
    dataset_service = DatasetService(artifact_service)

    try:
        result = await dataset_service.process_upload(
            project_id=project.id,
            name=name,
            filename=file.filename,
            content=content,
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )

    # Create dataset record
    dataset = Dataset(
        project_id=project.id,
        name=name,
        storage_uri=result["storage_uri"],
        format="jsonl",  # Always normalized to JSONL
        row_count=result["row_count"],
        schema_json=result["schema_json"],
    )
    db.add(dataset)
    await db.flush()
    await db.refresh(dataset)

    return DatasetUploadResponse(
        dataset=DatasetResponse.model_validate(dataset),
        rows_processed=result["row_count"],
        warnings=result.get("warnings", []),
    )


@router.get("", response_model=PaginatedResponse[DatasetResponse])
async def list_datasets(
    project_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
) -> PaginatedResponse[DatasetResponse]:
    """List datasets for a project."""
    await get_project_or_404(project_id, current_user, db)

    # Get total count
    count_query = select(func.count()).select_from(Dataset).where(
        Dataset.project_id == project_id
    )
    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    # Get items
    query = (
        select(Dataset)
        .where(Dataset.project_id == project_id)
        .order_by(Dataset.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    result = await db.execute(query)
    datasets = result.scalars().all()

    return PaginatedResponse(
        items=[DatasetResponse.model_validate(d) for d in datasets],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.get("/{dataset_id}", response_model=DatasetResponse)
async def get_dataset(
    project_id: uuid.UUID,
    dataset_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DatasetResponse:
    """Get a dataset by ID."""
    await get_project_or_404(project_id, current_user, db)

    query = select(Dataset).where(
        Dataset.id == dataset_id,
        Dataset.project_id == project_id,
    )
    result = await db.execute(query)
    dataset = result.scalar_one_or_none()

    if not dataset:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Dataset not found",
        )

    return DatasetResponse.model_validate(dataset)


@router.delete("/{dataset_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_dataset(
    project_id: uuid.UUID,
    dataset_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    """Delete a dataset."""
    await get_project_or_404(project_id, current_user, db)

    query = select(Dataset).where(
        Dataset.id == dataset_id,
        Dataset.project_id == project_id,
    )
    result = await db.execute(query)
    dataset = result.scalar_one_or_none()

    if not dataset:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Dataset not found",
        )

    # Delete artifact
    artifact_service = get_artifact_service()
    try:
        await artifact_service.delete(dataset.storage_uri)
    except Exception:
        pass  # Best effort deletion

    await db.delete(dataset)
