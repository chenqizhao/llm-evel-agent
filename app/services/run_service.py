"""Run service for creating and managing runs."""

import uuid
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.run import Run


class RunService:
    """Service for run management."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_run(
        self,
        suite_id: uuid.UUID,
        baseline_version_id: uuid.UUID,
        candidate_version_id: uuid.UUID,
    ) -> Run:
        """Create a new run and dispatch it to Celery.

        Args:
            suite_id: Suite to run
            baseline_version_id: Baseline version for comparison
            candidate_version_id: Candidate version to test

        Returns:
            Created Run instance
        """
        run = Run(
            suite_id=suite_id,
            baseline_version_id=baseline_version_id,
            candidate_version_id=candidate_version_id,
            status="PENDING",
        )
        self.db.add(run)
        await self.db.flush()
        await self.db.refresh(run)

        # Dispatch to Celery
        self._dispatch_run(run.id)

        return run

    def _dispatch_run(self, run_id: uuid.UUID) -> None:
        """Dispatch run to Celery worker.

        This is separated to allow for easy mocking in tests.
        """
        try:
            from worker.tasks.run_tasks import start_run

            start_run.delay(str(run_id))
        except ImportError:
            # Worker not available (e.g., in tests without Celery)
            pass
