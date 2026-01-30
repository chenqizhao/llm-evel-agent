"""Pytest fixtures for LLM Eval tests."""

import asyncio
import os
import tempfile
import uuid
from collections.abc import AsyncGenerator, Generator
from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.database import Base, get_db
from app.main import app
from app.models import Dataset, Project, Run, RunCase, Suite, User, Version

# Use SQLite for testing
TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"


@pytest.fixture(scope="session")
def event_loop() -> Generator[asyncio.AbstractEventLoop, None, None]:
    """Create an event loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="function")
async def db_engine():
    """Create a test database engine."""
    engine = create_async_engine(TEST_DATABASE_URL, echo=False)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield engine

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

    await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def db_session(db_engine) -> AsyncGenerator[AsyncSession, None]:
    """Create a test database session."""
    async_session = async_sessionmaker(
        bind=db_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    async with async_session() as session:
        yield session
        await session.rollback()


@pytest_asyncio.fixture
async def test_user(db_session: AsyncSession) -> User:
    """Create a test user."""
    from app.auth.utils import hash_password

    user = User(
        id=uuid.uuid4(),
        email="test@example.com",
        password_hash=hash_password("testpassword123"),
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest_asyncio.fixture
async def test_project(db_session: AsyncSession, test_user: User) -> Project:
    """Create a test project."""
    project = Project(
        id=uuid.uuid4(),
        owner_user_id=test_user.id,
        name="Test Project",
    )
    db_session.add(project)
    await db_session.commit()
    await db_session.refresh(project)
    return project


@pytest_asyncio.fixture
async def test_dataset(db_session: AsyncSession, test_project: Project) -> Dataset:
    """Create a test dataset."""
    dataset = Dataset(
        id=uuid.uuid4(),
        project_id=test_project.id,
        name="Test Dataset",
        storage_uri=f"{test_project.id}/datasets/test.jsonl",
        format="jsonl",
        row_count=5,
        schema_json={"fields": {"id": {"type": "str"}}},
    )
    db_session.add(dataset)
    await db_session.commit()
    await db_session.refresh(dataset)
    return dataset


@pytest_asyncio.fixture
async def test_suite(
    db_session: AsyncSession,
    test_project: Project,
    test_dataset: Dataset,
) -> Suite:
    """Create a test suite."""
    suite = Suite(
        id=uuid.uuid4(),
        project_id=test_project.id,
        name="Test Suite",
        dataset_id=test_dataset.id,
        target_type="PROMPT_TEMPLATE",
        target_config_json={
            "template": "{{ question }}",
            "model": "gpt-4o-mini",
        },
        evaluator_config_json={
            "evaluators": [
                {"type": "regex", "config": {"include_patterns": [".+"]}, "required": True}
            ]
        },
    )
    db_session.add(suite)
    await db_session.commit()
    await db_session.refresh(suite)
    return suite


@pytest_asyncio.fixture
async def test_versions(db_session: AsyncSession, test_suite: Suite) -> tuple[Version, Version]:
    """Create baseline and candidate versions."""
    baseline = Version(
        id=uuid.uuid4(),
        suite_id=test_suite.id,
        label="v1.0-baseline",
        config_json={"model": "gpt-4o-mini", "temperature": 0.0},
    )
    candidate = Version(
        id=uuid.uuid4(),
        suite_id=test_suite.id,
        label="v1.1-candidate",
        config_json={"model": "gpt-4o-mini", "temperature": 0.1},
    )
    db_session.add(baseline)
    db_session.add(candidate)
    await db_session.commit()
    await db_session.refresh(baseline)
    await db_session.refresh(candidate)
    return baseline, candidate


@pytest.fixture
def temp_artifact_dir() -> Generator[str, None, None]:
    """Create a temporary directory for artifacts."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield tmpdir


@pytest.fixture
def sample_cases() -> list[dict[str, Any]]:
    """Sample test cases for testing."""
    return [
        {
            "id": "case_001",
            "input": {"question": "What is 2 + 2?"},
            "expected": "4",
            "priority": 0,
            "meta": {"category": "math"},
        },
        {
            "id": "case_002",
            "input": {"question": "Capital of France?"},
            "expected": "Paris",
            "priority": 1,
            "meta": {"category": "geography"},
        },
        {
            "id": "case_003",
            "input": {"question": "Largest planet?"},
            "expected": "Jupiter",
            "priority": 1,
            "meta": None,
        },
    ]


@pytest.fixture
def sample_csv_content() -> bytes:
    """Sample CSV content for testing."""
    return b"""id,input,expected,priority,meta
case_001,"{""question"": ""What is 2+2?""}","4",0,"{""category"": ""math""}"
case_002,"{""question"": ""Capital of France?""}","Paris",1,"{""category"": ""geography""}"
"""


@pytest.fixture
def sample_jsonl_content(sample_cases: list[dict[str, Any]]) -> bytes:
    """Sample JSONL content for testing."""
    import json

    return "\n".join(json.dumps(case) for case in sample_cases).encode("utf-8")
