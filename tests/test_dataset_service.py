"""Tests for the dataset service."""

import json
import uuid

import pytest

from app.services.artifact_service import LocalArtifactService
from app.services.dataset_service import DatasetService


class TestDatasetService:
    """Tests for DatasetService."""

    @pytest.fixture
    def artifact_service(self, temp_artifact_dir: str) -> LocalArtifactService:
        """Create a local artifact service for testing."""
        return LocalArtifactService(temp_artifact_dir)

    @pytest.fixture
    def dataset_service(self, artifact_service: LocalArtifactService) -> DatasetService:
        """Create a dataset service for testing."""
        return DatasetService(artifact_service)

    @pytest.mark.asyncio
    async def test_process_jsonl_upload(
        self,
        dataset_service: DatasetService,
        sample_jsonl_content: bytes,
    ):
        """Test processing a JSONL upload."""
        project_id = uuid.uuid4()

        result = await dataset_service.process_upload(
            project_id=project_id,
            name="Test Dataset",
            filename="test.jsonl",
            content=sample_jsonl_content,
        )

        assert result["row_count"] == 3
        assert result["storage_uri"].startswith(str(project_id))
        assert result["storage_uri"].endswith(".jsonl")
        assert "schema_json" in result
        assert result["schema_json"]["fields"]["id"]["present"]

    @pytest.mark.asyncio
    async def test_process_csv_upload(
        self,
        dataset_service: DatasetService,
        sample_csv_content: bytes,
    ):
        """Test processing a CSV upload."""
        project_id = uuid.uuid4()

        result = await dataset_service.process_upload(
            project_id=project_id,
            name="Test Dataset",
            filename="test.csv",
            content=sample_csv_content,
        )

        assert result["row_count"] == 2
        assert result["storage_uri"].endswith(".jsonl")
        assert len(result.get("warnings", [])) == 0

    @pytest.mark.asyncio
    async def test_missing_required_field(
        self,
        dataset_service: DatasetService,
    ):
        """Test handling of cases with missing required fields."""
        # Case missing 'input' field
        content = b'{"id": "case_001", "expected": "test"}'

        project_id = uuid.uuid4()

        with pytest.raises(ValueError, match="No valid cases"):
            await dataset_service.process_upload(
                project_id=project_id,
                name="Test Dataset",
                filename="test.jsonl",
                content=content,
            )

    @pytest.mark.asyncio
    async def test_auto_generate_id(
        self,
        dataset_service: DatasetService,
    ):
        """Test auto-generation of missing IDs."""
        content = b'{"input": {"question": "test"}}'

        project_id = uuid.uuid4()

        result = await dataset_service.process_upload(
            project_id=project_id,
            name="Test Dataset",
            filename="test.jsonl",
            content=content,
        )

        assert result["row_count"] == 1
        assert any("auto-generated" in w.lower() for w in result.get("warnings", []))

    @pytest.mark.asyncio
    async def test_duplicate_id_handling(
        self,
        dataset_service: DatasetService,
    ):
        """Test handling of duplicate IDs."""
        content = b"""{"id": "case_001", "input": {"q": "test1"}}
{"id": "case_001", "input": {"q": "test2"}}
{"id": "case_002", "input": {"q": "test3"}}"""

        project_id = uuid.uuid4()

        result = await dataset_service.process_upload(
            project_id=project_id,
            name="Test Dataset",
            filename="test.jsonl",
            content=content,
        )

        # Only 2 cases should remain (one duplicate removed)
        assert result["row_count"] == 2
        assert any("duplicate" in w.lower() for w in result.get("warnings", []))

    @pytest.mark.asyncio
    async def test_priority_normalization(
        self,
        dataset_service: DatasetService,
        artifact_service: LocalArtifactService,
    ):
        """Test that priority values are normalized to 0-2."""
        content = b"""{"id": "case_001", "input": {"q": "test"}, "priority": 5}
{"id": "case_002", "input": {"q": "test"}, "priority": -1}"""

        project_id = uuid.uuid4()

        result = await dataset_service.process_upload(
            project_id=project_id,
            name="Test Dataset",
            filename="test.jsonl",
            content=content,
        )

        # Load and verify
        cases = await dataset_service.load_cases(result["storage_uri"])
        priorities = [c["priority"] for c in cases]

        assert all(0 <= p <= 2 for p in priorities)

    @pytest.mark.asyncio
    async def test_empty_file_error(
        self,
        dataset_service: DatasetService,
    ):
        """Test handling of empty files."""
        project_id = uuid.uuid4()

        with pytest.raises(ValueError, match="empty"):
            await dataset_service.process_upload(
                project_id=project_id,
                name="Test Dataset",
                filename="test.jsonl",
                content=b"",
            )

    @pytest.mark.asyncio
    async def test_unsupported_format(
        self,
        dataset_service: DatasetService,
    ):
        """Test handling of unsupported file formats."""
        project_id = uuid.uuid4()

        with pytest.raises(ValueError, match="Unsupported"):
            await dataset_service.process_upload(
                project_id=project_id,
                name="Test Dataset",
                filename="test.xml",
                content=b"<root></root>",
            )

    @pytest.mark.asyncio
    async def test_load_cases(
        self,
        dataset_service: DatasetService,
        sample_jsonl_content: bytes,
    ):
        """Test loading cases from storage."""
        project_id = uuid.uuid4()

        result = await dataset_service.process_upload(
            project_id=project_id,
            name="Test Dataset",
            filename="test.jsonl",
            content=sample_jsonl_content,
        )

        cases = await dataset_service.load_cases(result["storage_uri"])

        assert len(cases) == 3
        assert cases[0]["id"] == "case_001"
        assert "input" in cases[0]

    @pytest.mark.asyncio
    async def test_input_normalization(
        self,
        dataset_service: DatasetService,
        artifact_service: LocalArtifactService,
    ):
        """Test that non-dict inputs are wrapped in a dict."""
        content = b'{"id": "case_001", "input": "just a string"}'

        project_id = uuid.uuid4()

        result = await dataset_service.process_upload(
            project_id=project_id,
            name="Test Dataset",
            filename="test.jsonl",
            content=content,
        )

        cases = await dataset_service.load_cases(result["storage_uri"])

        assert isinstance(cases[0]["input"], dict)
        assert cases[0]["input"]["value"] == "just a string"
