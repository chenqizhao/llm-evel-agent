"""Dataset service for parsing and validating uploads."""

import csv
import io
import json
import uuid
from typing import Any

from app.services.artifact_service import ArtifactService


class DatasetService:
    """Service for processing dataset uploads."""

    REQUIRED_FIELDS = {"id", "input"}
    OPTIONAL_FIELDS = {"expected", "priority", "meta"}

    def __init__(self, artifact_service: ArtifactService):
        self.artifact_service = artifact_service

    async def process_upload(
        self,
        project_id: uuid.UUID,
        name: str,
        filename: str,
        content: bytes,
    ) -> dict[str, Any]:
        """Process an uploaded dataset file.

        Args:
            project_id: Project ID for storage path
            name: Dataset name
            filename: Original filename (used to determine format)
            content: File content as bytes

        Returns:
            Dict with storage_uri, row_count, schema_json, warnings
        """
        filename_lower = filename.lower()

        if filename_lower.endswith(".csv"):
            cases, warnings = self._parse_csv(content)
        elif filename_lower.endswith(".jsonl"):
            cases, warnings = self._parse_jsonl(content)
        else:
            raise ValueError(f"Unsupported file format: {filename}")

        if not cases:
            raise ValueError("Dataset is empty or contains no valid cases")

        # Validate and normalize cases
        normalized_cases, validation_warnings = self._validate_cases(cases)
        warnings.extend(validation_warnings)

        if not normalized_cases:
            raise ValueError("No valid cases after validation")

        # Build schema from first case
        schema_json = self._build_schema(normalized_cases[0])

        # Generate storage URI and save as JSONL
        dataset_id = uuid.uuid4()
        storage_uri = f"{project_id}/datasets/{dataset_id}.jsonl"

        # Convert to JSONL format
        jsonl_content = "\n".join(json.dumps(case) for case in normalized_cases)
        await self.artifact_service.save(storage_uri, jsonl_content)

        return {
            "storage_uri": storage_uri,
            "row_count": len(normalized_cases),
            "schema_json": schema_json,
            "warnings": warnings,
        }

    def _parse_csv(self, content: bytes) -> tuple[list[dict[str, Any]], list[str]]:
        """Parse CSV content into list of dicts."""
        warnings: list[str] = []
        cases: list[dict[str, Any]] = []

        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError:
            text = content.decode("latin-1")
            warnings.append("File was not UTF-8, decoded as Latin-1")

        reader = csv.DictReader(io.StringIO(text))

        if not reader.fieldnames:
            raise ValueError("CSV file has no headers")

        for i, row in enumerate(reader, start=1):
            # Try to parse JSON fields
            parsed_row: dict[str, Any] = {}
            for key, value in row.items():
                if key is None:
                    continue
                if value is None or value == "":
                    parsed_row[key] = None
                else:
                    # Try to parse as JSON for complex fields
                    if key in ("input", "expected", "meta"):
                        try:
                            parsed_row[key] = json.loads(value)
                        except json.JSONDecodeError:
                            # Keep as string if not valid JSON
                            parsed_row[key] = value
                    else:
                        parsed_row[key] = value

            cases.append(parsed_row)

        return cases, warnings

    def _parse_jsonl(self, content: bytes) -> tuple[list[dict[str, Any]], list[str]]:
        """Parse JSONL content into list of dicts."""
        warnings: list[str] = []
        cases: list[dict[str, Any]] = []

        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError:
            text = content.decode("latin-1")
            warnings.append("File was not UTF-8, decoded as Latin-1")

        for i, line in enumerate(text.strip().split("\n"), start=1):
            line = line.strip()
            if not line:
                continue

            try:
                case = json.loads(line)
                if not isinstance(case, dict):
                    warnings.append(f"Line {i}: Expected object, got {type(case).__name__}")
                    continue
                cases.append(case)
            except json.JSONDecodeError as e:
                warnings.append(f"Line {i}: Invalid JSON - {e}")

        return cases, warnings

    def _validate_cases(
        self, cases: list[dict[str, Any]]
    ) -> tuple[list[dict[str, Any]], list[str]]:
        """Validate and normalize cases."""
        warnings: list[str] = []
        normalized: list[dict[str, Any]] = []
        seen_ids: set[str] = set()

        for i, case in enumerate(cases, start=1):
            # Check required fields
            if "id" not in case:
                # Auto-generate ID if missing
                case["id"] = f"case_{i}"
                warnings.append(f"Case {i}: Missing 'id', auto-generated as '{case['id']}'")

            if "input" not in case:
                warnings.append(f"Case {i}: Missing required 'input' field, skipping")
                continue

            # Ensure ID is string
            case["id"] = str(case["id"])

            # Check for duplicate IDs
            if case["id"] in seen_ids:
                warnings.append(f"Case {i}: Duplicate ID '{case['id']}', skipping")
                continue
            seen_ids.add(case["id"])

            # Normalize priority
            if "priority" in case:
                try:
                    priority = int(case["priority"])
                    case["priority"] = max(0, min(2, priority))  # Clamp to 0-2
                except (ValueError, TypeError):
                    case["priority"] = 1
                    warnings.append(f"Case {i}: Invalid priority, defaulting to 1")
            else:
                case["priority"] = 1

            # Ensure input is a dict
            if not isinstance(case["input"], dict):
                case["input"] = {"value": case["input"]}

            # Normalize expected
            if "expected" not in case:
                case["expected"] = None

            # Normalize meta
            if "meta" not in case or not isinstance(case.get("meta"), dict):
                case["meta"] = case.get("meta", None)
                if case["meta"] is not None and not isinstance(case["meta"], dict):
                    case["meta"] = {"value": case["meta"]}

            normalized.append(case)

        return normalized, warnings

    def _build_schema(self, sample_case: dict[str, Any]) -> dict[str, Any]:
        """Build a schema description from a sample case."""
        schema: dict[str, Any] = {
            "fields": {},
            "input_fields": [],
        }

        # Document top-level fields
        for field in ["id", "input", "expected", "priority", "meta"]:
            if field in sample_case:
                value = sample_case[field]
                schema["fields"][field] = {
                    "type": type(value).__name__ if value is not None else "null",
                    "present": True,
                }
            else:
                schema["fields"][field] = {"present": False}

        # Document input fields
        if isinstance(sample_case.get("input"), dict):
            schema["input_fields"] = list(sample_case["input"].keys())

        return schema

    async def load_cases(self, storage_uri: str) -> list[dict[str, Any]]:
        """Load cases from storage."""
        content = await self.artifact_service.load(storage_uri)
        text = content.decode("utf-8")

        cases = []
        for line in text.strip().split("\n"):
            if line.strip():
                cases.append(json.loads(line))

        return cases
