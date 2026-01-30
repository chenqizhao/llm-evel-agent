# LLM Eval - Prompt/Agent Regression Test Studio

A comprehensive backend MVP for regression testing prompts and AI agents. Compare baseline vs candidate configurations, run automated evaluations, and enforce quality gates before deployment.

## Table of Contents

- [Overview](#overview)
- [Features](#features)
- [Architecture](#architecture)
- [Project Structure](#project-structure)
- [Quick Start](#quick-start)
- [Implementation Details](#implementation-details)
- [Usage Guide](#usage-guide)
- [API Reference](#api-reference)
- [Configuration](#configuration)
- [Development](#development)
- [Deployment](#deployment)
- [Testing](#testing)
- [Troubleshooting](#troubleshooting)

---

## Overview

LLM Eval provides a systematic approach to testing changes in prompts, AI agents, or LLM-powered endpoints before deploying to production. It enables:

1. **A/B Comparison**: Run the same test cases against baseline and candidate configurations
2. **Automated Evaluation**: Apply deterministic checks and LLM-as-judge scoring
3. **Quality Gates**: Enforce pass/fail criteria based on configurable rules
4. **Artifact Storage**: Preserve all inputs/outputs for debugging and analysis

### Core Concepts

| Concept | Description |
|---------|-------------|
| **Project** | Container for organizing datasets, suites, and runs |
| **Dataset** | Collection of test cases (input/expected pairs) |
| **Suite** | Test configuration: target runner + evaluators + gating rules |
| **Version** | Snapshot of configuration (e.g., prompt template, model settings) |
| **Run** | Execution comparing baseline version vs candidate version |
| **RunCase** | Individual test case result within a run |

---

## Features

### Dataset Management
- Upload CSV or JSONL files with automatic format detection
- Schema inference and validation
- Automatic ID generation for cases without IDs
- Priority levels (P0, P1, P2) for gating rules
- Normalized JSONL storage for consistency

### Target Runners
- **PROMPT_TEMPLATE**: Jinja2 templates rendered and sent to LLM APIs
- **HTTP_ENDPOINT**: Call external HTTP APIs with templated requests

### Evaluators
- **json_parse**: Validate JSON structure, required/forbidden fields
- **regex**: Pattern matching with include/exclude rules
- **latency**: Response time threshold checks
- **tokens**: Token usage threshold checks
- **llm_judge**: LLM-as-judge with customizable rubrics and caching

### Gating Rules
- P0 cases must all pass
- Maximum fail rate increase from baseline
- Minimum overall pass rate
- Minimum LLM judge score threshold

### Infrastructure
- Async FastAPI with SQLAlchemy 2.x
- Celery workers with Redis broker
- PostgreSQL for metadata storage
- Local filesystem or S3 for artifacts
- JWT-based authentication
- Docker Compose for easy deployment

---

## Architecture

```
┌──────────────────────────────────────────────────────────────────┐
│                         Client (API)                              │
└──────────────────────────────────┬───────────────────────────────┘
                                   │
                                   ▼
┌──────────────────────────────────────────────────────────────────┐
│                      FastAPI Application                          │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐               │
│  │   Routers   │  │   Schemas   │  │  Services   │               │
│  │  (7 files)  │  │  (7 files)  │  │  (3 files)  │               │
│  └─────────────┘  └─────────────┘  └─────────────┘               │
│         │                │                │                       │
│         └────────────────┼────────────────┘                       │
│                          ▼                                        │
│  ┌─────────────────────────────────────────────────────────────┐ │
│  │                    SQLAlchemy Models                         │ │
│  │  User │ Project │ Dataset │ Suite │ Version │ Run │ RunCase │ │
│  └─────────────────────────────────────────────────────────────┘ │
└──────────────────────────────────┬───────────────────────────────┘
                                   │
              ┌────────────────────┼────────────────────┐
              ▼                    ▼                    ▼
┌─────────────────────┐ ┌─────────────────┐ ┌─────────────────────┐
│     PostgreSQL      │ │      Redis      │ │   Artifact Store    │
│   (Metadata DB)     │ │ (Celery Broker) │ │  (Local/S3)         │
└─────────────────────┘ └────────┬────────┘ └─────────────────────┘
                                 │
                                 ▼
┌──────────────────────────────────────────────────────────────────┐
│                       Celery Worker                               │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐               │
│  │    Tasks    │  │   Runners   │  │  Evaluators │               │
│  │  start_run  │  │  PROMPT_    │  │  json_parse │               │
│  │execute_case │  │  TEMPLATE   │  │    regex    │               │
│  │finalize_run │  │  HTTP_      │  │   latency   │               │
│  │             │  │  ENDPOINT   │  │  llm_judge  │               │
│  └─────────────┘  └─────────────┘  └─────────────┘               │
│                          │                                        │
│                          ▼                                        │
│  ┌─────────────────────────────────────────────────────────────┐ │
│  │                   LLM Providers                              │ │
│  │              OpenAI-Compatible Adapter                       │ │
│  │         (OpenAI, Azure, Anthropic, vLLM, etc.)              │ │
│  └─────────────────────────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────────────────┘
```

### Data Flow

1. **Create Run**: API creates Run record, dispatches `start_run` task
2. **Start Run**: Celery loads dataset, creates RunCase records, dispatches `execute_case` tasks as chord
3. **Execute Case**: Each case runs through runner (baseline + candidate), then evaluators
4. **Finalize Run**: Chord callback aggregates results, applies gating rules, updates Run status

---

## Project Structure

```
llm-eval/
├── app/                              # FastAPI application
│   ├── __init__.py
│   ├── main.py                       # App entry point, router registration
│   ├── config.py                     # Pydantic Settings configuration
│   ├── database.py                   # Async SQLAlchemy engine/session
│   ├── auth/                         # Authentication module
│   │   ├── __init__.py
│   │   ├── dependencies.py           # get_current_user dependency
│   │   ├── service.py                # Register/login logic
│   │   └── utils.py                  # Password hashing, JWT encode/decode
│   ├── models/                       # SQLAlchemy ORM models
│   │   ├── __init__.py               # Model exports
│   │   ├── base.py                   # BaseModel with UUID PK
│   │   ├── user.py                   # User model
│   │   ├── project.py                # Project model
│   │   ├── dataset.py                # Dataset model
│   │   ├── suite.py                  # Suite model
│   │   ├── version.py                # Version model
│   │   ├── run.py                    # Run model
│   │   └── run_case.py               # RunCase model
│   ├── schemas/                      # Pydantic request/response schemas
│   │   ├── __init__.py
│   │   ├── common.py                 # Pagination, errors
│   │   ├── auth.py                   # Auth schemas
│   │   ├── project.py                # Project schemas
│   │   ├── dataset.py                # Dataset schemas
│   │   ├── suite.py                  # Suite schemas
│   │   ├── version.py                # Version schemas
│   │   └── run.py                    # Run/RunCase schemas
│   ├── routers/                      # API route handlers
│   │   ├── __init__.py
│   │   ├── auth.py                   # /auth endpoints
│   │   ├── projects.py               # /projects CRUD
│   │   ├── datasets.py               # /datasets upload/CRUD
│   │   ├── suites.py                 # /suites CRUD
│   │   ├── versions.py               # /versions CRUD
│   │   ├── runs.py                   # /runs create/list/cancel
│   │   └── artifacts.py              # Presigned URL generation
│   └── services/                     # Business logic
│       ├── __init__.py
│       ├── artifact_service.py       # Local/S3 storage abstraction
│       ├── dataset_service.py        # CSV/JSONL parsing, validation
│       └── run_service.py            # Run creation, Celery dispatch
│
├── worker/                           # Celery worker application
│   ├── __init__.py
│   ├── celery_app.py                 # Celery configuration
│   ├── tasks/                        # Celery tasks
│   │   ├── __init__.py
│   │   └── run_tasks.py              # start_run, execute_case, finalize_run
│   ├── runners/                      # Target execution runners
│   │   ├── __init__.py
│   │   ├── base.py                   # Runner interface
│   │   ├── prompt_template.py        # LLM prompt runner
│   │   └── http_endpoint.py          # HTTP API runner
│   ├── evaluators/                   # Output evaluators
│   │   ├── __init__.py
│   │   ├── base.py                   # Evaluator interface
│   │   ├── deterministic.py          # JSON, regex, latency, tokens
│   │   └── llm_judge.py              # LLM-as-judge with caching
│   └── providers/                    # LLM API adapters
│       ├── __init__.py
│       ├── base.py                   # Provider interface
│       └── openai_compat.py          # OpenAI-compatible adapter
│
├── migrations/                       # Alembic database migrations
│   ├── env.py                        # Migration environment
│   ├── script.py.mako                # Migration template
│   └── versions/                     # Migration files
│       └── 20260130_000001_initial_migration.py
│
├── tests/                            # Unit tests
│   ├── __init__.py
│   ├── conftest.py                   # Pytest fixtures
│   ├── test_dataset_service.py       # Dataset parsing tests
│   ├── test_evaluators.py            # Evaluator tests
│   └── test_run_aggregation.py       # Gating logic tests
│
├── infra/                            # Infrastructure configs
│   ├── Dockerfile                    # Multi-stage Docker build
│   ├── docker-compose.yml            # Full stack deployment
│   └── local.env.example             # Example environment file
│
├── scripts/
│   └── seed_demo.py                  # Demo data seeding script
│
├── alembic.ini                       # Alembic configuration
├── requirements.txt                  # Python dependencies
├── pyproject.toml                    # Project metadata
└── README.md                         # This file
```

---

## Quick Start

### Option 1: Docker Compose (Recommended)

```bash
# Clone the repository
cd llm-eval

# Create environment file
cp infra/local.env.example .env

# Edit .env and set your LLM_API_KEY
nano .env

# Start all services
docker compose -f infra/docker-compose.yml up --build

# In another terminal, run the demo
pip install httpx  # If not installed
python scripts/seed_demo.py
```

### Option 2: Local Development

```bash
# 1. Setup Python environment
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 2. Create environment file
cp infra/local.env.example .env
# Edit .env with your settings

# 3. Start PostgreSQL and Redis (via Docker)
docker compose -f infra/docker-compose.yml up postgres redis -d

# 4. Run database migrations
alembic upgrade head

# 5. Start the API server
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# 6. Start Celery worker (in another terminal)
source .venv/bin/activate
celery -A worker.celery_app worker -Q default,runs,cases -c 4 --loglevel=info

# 7. Access the API
open http://localhost:8000/docs
```

---

## Implementation Details

### Database Models

#### User
```python
class User(BaseModel):
    id: UUID                    # Primary key
    email: str                  # Unique, indexed
    password_hash: str          # Bcrypt hash
    created_at: datetime        # Auto-generated
```

#### Project
```python
class Project(BaseModel):
    id: UUID
    owner_user_id: UUID         # FK to User
    name: str
    created_at: datetime
```

#### Dataset
```python
class Dataset(BaseModel):
    id: UUID
    project_id: UUID            # FK to Project
    name: str
    storage_uri: str            # Path to JSONL file
    format: str                 # Always "jsonl" after normalization
    row_count: int
    schema_json: dict           # Inferred schema
    created_at: datetime
```

#### Suite
```python
class Suite(BaseModel):
    id: UUID
    project_id: UUID            # FK to Project
    name: str
    dataset_id: UUID | None     # FK to Dataset
    target_type: str            # "PROMPT_TEMPLATE" or "HTTP_ENDPOINT"
    target_config_json: dict    # Runner configuration
    evaluator_config_json: dict # Evaluators and gating rules
    created_at: datetime
    updated_at: datetime
```

#### Version
```python
class Version(BaseModel):
    id: UUID
    suite_id: UUID              # FK to Suite
    label: str                  # e.g., "v1.0", "v1.1-candidate"
    config_json: dict           # Version-specific overrides
    created_at: datetime
```

#### Run
```python
class Run(BaseModel):
    id: UUID
    suite_id: UUID              # FK to Suite
    baseline_version_id: UUID   # FK to Version
    candidate_version_id: UUID  # FK to Version
    status: str                 # PENDING, RUNNING, DONE, FAILED, CANCELLED
    started_at: datetime | None
    finished_at: datetime | None
    summary_json: dict | None   # Aggregated metrics
    error_message: str | None
    created_at: datetime
```

#### RunCase
```python
class RunCase(BaseModel):
    id: UUID
    run_id: UUID                # FK to Run
    case_id: str                # From dataset
    status: str                 # PENDING, RUNNING, COMPLETED, FAILED, SKIPPED
    baseline_artifact_uri: str  # Path to baseline output
    candidate_artifact_uri: str # Path to candidate output
    metrics_json: dict          # Evaluator results
    pass_fail: bool | None
    fail_reasons_json: list[str]
    latency_ms_baseline: float
    latency_ms_candidate: float
    tokens_baseline: int
    tokens_candidate: int
    created_at: datetime
```

### Dataset Service

The dataset service (`app/services/dataset_service.py`) handles:

1. **Format Detection**: CSV vs JSONL based on file extension
2. **Parsing**: CSV uses DictReader, JSONL parses line by line
3. **Validation**:
   - Required field: `input` (auto-wraps primitives in `{"value": ...}`)
   - Auto-generates `id` if missing
   - Normalizes `priority` to 0-2 range
   - Detects and skips duplicate IDs
4. **Schema Inference**: Builds schema from first case
5. **Storage**: Saves as normalized JSONL to artifact store

```python
# Dataset case schema
{
    "id": "case_001",           # Required (auto-generated if missing)
    "input": {"question": "..."}, # Required (dict or primitive)
    "expected": "...",          # Optional (any type)
    "priority": 0,              # Optional (0=P0, 1=P1, 2=P2)
    "meta": {"tag": "..."}      # Optional (dict)
}
```

### Runners

#### PROMPT_TEMPLATE Runner

Renders Jinja2 templates with case input and calls LLM API:

```python
# Configuration
{
    "template": "Answer the question:\n\n{{ question }}\n\nAnswer:",
    "system_prompt": "You are a helpful assistant.",  # Optional
    "model": "gpt-4o-mini",
    "temperature": 0.0,
    "max_tokens": 500
}

# Template variables come from case input
case_input = {"question": "What is 2+2?"}
# Rendered: "Answer the question:\n\nWhat is 2+2?\n\nAnswer:"
```

#### HTTP_ENDPOINT Runner

Calls external HTTP APIs with templated requests:

```python
# Configuration
{
    "url": "https://api.example.com/v1/chat",
    "method": "POST",
    "headers": {
        "Authorization": "Bearer {{ api_key }}",
        "Content-Type": "application/json"
    },
    "body_template": "{\"prompt\": \"{{ question }}\"}",
    "timeout_seconds": 30,
    "response_path": "result.answer"  # JSON path to extract
}
```

### Evaluators

#### JSON Parse Evaluator
```python
{
    "type": "json_parse",
    "config": {
        "expected_type": "object",        # object, array, string, number
        "required_fields": ["answer"],    # Must be present
        "forbidden_fields": ["error"]     # Must not be present
    },
    "required": true  # Failing this evaluator fails the case
}
```

#### Regex Evaluator
```python
{
    "type": "regex",
    "config": {
        "include_patterns": ["\\d+", "answer"],  # Must match
        "exclude_patterns": ["error", "fail"],   # Must not match
        "case_sensitive": false
    },
    "required": false
}
```

#### Latency Evaluator
```python
{
    "type": "latency",
    "config": {
        "max_latency_ms": 5000
    },
    "required": false
}
```

#### Tokens Evaluator
```python
{
    "type": "tokens",
    "config": {
        "max_tokens": 1000
    },
    "required": false
}
```

#### LLM Judge Evaluator
```python
{
    "type": "llm_judge",
    "config": {
        "model": "gpt-4o-mini",
        "criteria": "Evaluate accuracy, completeness, and relevance.",
        "rubric": "...",        # Optional custom rubric template
        "pass_threshold": 7,    # Score 0-10, pass if >= threshold
        "cache_ttl": 86400      # Cache results for 24 hours
    },
    "weight": 2.0  # Weight for aggregated scoring
}
```

The LLM judge returns structured output:
```json
{
    "score": 8,
    "verdict": "PASS",
    "reasons": ["Accurate answer", "Well-structured response"]
}
```

### Gating Rules

Defined in `evaluator_config_json.gating`:

```python
{
    "gating": {
        "p0_must_pass": true,           # All P0 cases must pass
        "baseline_fail_rate": 0.05,     # Current baseline fail rate
        "max_fail_rate_increase": 0.05, # Max increase allowed
        "min_pass_rate": 0.90,          # Minimum overall pass rate
        "min_judge_score": 0.7          # Minimum average judge score
    }
}
```

### Celery Task Flow

```
start_run(run_id)
    │
    ├── Set status = RUNNING
    ├── Load dataset cases
    ├── Create RunCase records
    │
    └── chord(
            [execute_case(case_1), execute_case(case_2), ...],
            finalize_run(run_id)
        )

execute_case(task_data)
    │
    ├── Run baseline version
    ├── Run candidate version
    ├── Store artifacts
    ├── Run evaluators
    └── Update RunCase record

finalize_run(run_id)
    │
    ├── Aggregate metrics
    ├── Apply gating rules
    ├── Set status = DONE or FAILED
    └── Store summary
```

---

## Usage Guide

### Step 1: Authentication

```bash
# Register a new user
curl -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email": "user@example.com", "password": "securepass123"}'

# Login to get token
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "user@example.com", "password": "securepass123"}'

# Response: {"access_token": "eyJ...", "token_type": "bearer"}

# Use token in subsequent requests
export TOKEN="eyJ..."
```

### Step 2: Create a Project

```bash
curl -X POST http://localhost:8000/api/v1/projects \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"name": "My LLM Testing Project"}'

# Response: {"id": "uuid...", "name": "My LLM Testing Project", ...}
export PROJECT_ID="uuid..."
```

### Step 3: Upload a Dataset

Create a JSONL file (`test_cases.jsonl`):
```json
{"id": "math_001", "input": {"question": "What is 2 + 2?"}, "expected": "4", "priority": 0}
{"id": "geo_001", "input": {"question": "What is the capital of France?"}, "expected": "Paris", "priority": 1}
{"id": "sci_001", "input": {"question": "What is H2O?"}, "expected": "Water", "priority": 1}
```

Upload:
```bash
curl -X POST "http://localhost:8000/api/v1/projects/$PROJECT_ID/datasets?name=QA%20Test%20Cases" \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@test_cases.jsonl"

# Response includes dataset ID and row count
export DATASET_ID="uuid..."
```

### Step 4: Create a Suite

```bash
curl -X POST "http://localhost:8000/api/v1/projects/$PROJECT_ID/suites" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "QA Evaluation Suite",
    "dataset_id": "'$DATASET_ID'",
    "target_type": "PROMPT_TEMPLATE",
    "target_config_json": {
      "template": "Answer the following question concisely:\n\nQuestion: {{ question }}\n\nAnswer:",
      "model": "gpt-4o-mini",
      "temperature": 0.0,
      "max_tokens": 100
    },
    "evaluator_config_json": {
      "evaluators": [
        {
          "type": "regex",
          "config": {"include_patterns": [".+"]},
          "required": true
        },
        {
          "type": "latency",
          "config": {"max_latency_ms": 10000},
          "required": false
        },
        {
          "type": "llm_judge",
          "config": {
            "criteria": "Evaluate if the answer is correct and concise.",
            "pass_threshold": 7
          },
          "weight": 2.0
        }
      ],
      "gating": {
        "p0_must_pass": true,
        "max_fail_rate_increase": 0.1
      }
    }
  }'

export SUITE_ID="uuid..."
```

### Step 5: Create Versions

```bash
# Baseline version (current production config)
curl -X POST "http://localhost:8000/api/v1/projects/$PROJECT_ID/suites/$SUITE_ID/versions" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "label": "v1.0-baseline",
    "config_json": {
      "model": "gpt-4o-mini",
      "temperature": 0.0
    }
  }'

export BASELINE_ID="uuid..."

# Candidate version (proposed changes)
curl -X POST "http://localhost:8000/api/v1/projects/$PROJECT_ID/suites/$SUITE_ID/versions" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "label": "v1.1-candidate",
    "config_json": {
      "model": "gpt-4o-mini",
      "temperature": 0.1,
      "system_prompt": "You are a helpful and accurate assistant."
    }
  }'

export CANDIDATE_ID="uuid..."
```

### Step 6: Start a Run

```bash
curl -X POST "http://localhost:8000/api/v1/projects/$PROJECT_ID/suites/$SUITE_ID/runs" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "baseline_version_id": "'$BASELINE_ID'",
    "candidate_version_id": "'$CANDIDATE_ID'"
  }'

export RUN_ID="uuid..."
```

### Step 7: Monitor Run Progress

```bash
# Poll for status
curl "http://localhost:8000/api/v1/projects/$PROJECT_ID/suites/$SUITE_ID/runs/$RUN_ID" \
  -H "Authorization: Bearer $TOKEN"

# Response when complete:
# {
#   "id": "...",
#   "status": "DONE",
#   "summary_json": {
#     "total_cases": 3,
#     "passed_cases": 3,
#     "failed_cases": 0,
#     "pass_rate": 1.0,
#     "gating_passed": true,
#     ...
#   }
# }
```

### Step 8: View Results

```bash
# List all cases
curl "http://localhost:8000/api/v1/projects/$PROJECT_ID/suites/$SUITE_ID/runs/$RUN_ID/cases" \
  -H "Authorization: Bearer $TOKEN"

# List only failing cases
curl "http://localhost:8000/api/v1/projects/$PROJECT_ID/suites/$SUITE_ID/runs/$RUN_ID/cases?only_failing=true" \
  -H "Authorization: Bearer $TOKEN"
```

### Step 9: Access Artifacts

```bash
# Get presigned URL for baseline output
curl "http://localhost:8000/api/v1/artifacts/case/$CASE_ID/baseline" \
  -H "Authorization: Bearer $TOKEN"

# Get presigned URL for candidate output
curl "http://localhost:8000/api/v1/artifacts/case/$CASE_ID/candidate" \
  -H "Authorization: Bearer $TOKEN"
```

---

## API Reference

### Authentication

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/v1/auth/register` | POST | Register new user |
| `/api/v1/auth/login` | POST | Login, get JWT token |
| `/api/v1/auth/me` | GET | Get current user info |

### Projects

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/v1/projects` | POST | Create project |
| `/api/v1/projects` | GET | List projects (paginated) |
| `/api/v1/projects/{id}` | GET | Get project by ID |
| `/api/v1/projects/{id}` | PATCH | Update project |
| `/api/v1/projects/{id}` | DELETE | Delete project |

### Datasets

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/v1/projects/{pid}/datasets` | POST | Upload dataset (multipart) |
| `/api/v1/projects/{pid}/datasets` | GET | List datasets |
| `/api/v1/projects/{pid}/datasets/{id}` | GET | Get dataset |
| `/api/v1/projects/{pid}/datasets/{id}` | DELETE | Delete dataset |

### Suites

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/v1/projects/{pid}/suites` | POST | Create suite |
| `/api/v1/projects/{pid}/suites` | GET | List suites |
| `/api/v1/projects/{pid}/suites/{id}` | GET | Get suite |
| `/api/v1/projects/{pid}/suites/{id}` | PATCH | Update suite |
| `/api/v1/projects/{pid}/suites/{id}` | DELETE | Delete suite |

### Versions

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/v1/projects/{pid}/suites/{sid}/versions` | POST | Create version |
| `/api/v1/projects/{pid}/suites/{sid}/versions` | GET | List versions |
| `/api/v1/projects/{pid}/suites/{sid}/versions/{id}` | GET | Get version |
| `/api/v1/projects/{pid}/suites/{sid}/versions/{id}` | DELETE | Delete version |

### Runs

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/v1/projects/{pid}/suites/{sid}/runs` | POST | Create and start run |
| `/api/v1/projects/{pid}/suites/{sid}/runs` | GET | List runs |
| `/api/v1/projects/{pid}/suites/{sid}/runs/{id}` | GET | Get run with summary |
| `/api/v1/projects/{pid}/suites/{sid}/runs/{id}/cases` | GET | List run cases |
| `/api/v1/projects/{pid}/suites/{sid}/runs/{id}/cancel` | POST | Cancel run |

### Artifacts

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/v1/artifacts/case/{id}/baseline` | GET | Get baseline artifact URL |
| `/api/v1/artifacts/case/{id}/candidate` | GET | Get candidate artifact URL |

---

## Configuration

### Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| **Database** | | |
| `DATABASE_URL` | Async PostgreSQL URL | `postgresql+asyncpg://postgres:postgres@localhost:5432/llm_eval` |
| `DATABASE_URL_SYNC` | Sync PostgreSQL URL (for Celery) | `postgresql+psycopg2://postgres:postgres@localhost:5432/llm_eval` |
| **Redis** | | |
| `REDIS_URL` | Redis connection URL | `redis://localhost:6379/0` |
| `CELERY_BROKER_URL` | Celery broker URL | `redis://localhost:6379/0` |
| `CELERY_RESULT_BACKEND` | Celery result backend | `redis://localhost:6379/1` |
| **Artifacts** | | |
| `ARTIFACT_STORE` | Storage type: `local` or `s3` | `local` |
| `ARTIFACT_LOCAL_PATH` | Local storage path | `./artifacts` |
| `S3_BUCKET` | S3 bucket name | - |
| `AWS_REGION` | AWS region | `us-east-1` |
| `AWS_ACCESS_KEY_ID` | AWS access key | - |
| `AWS_SECRET_ACCESS_KEY` | AWS secret key | - |
| **Authentication** | | |
| `JWT_SECRET` | JWT signing secret | `change-me-in-production` |
| `JWT_ALGORITHM` | JWT algorithm | `HS256` |
| `JWT_EXPIRE_MINUTES` | Token expiration | `1440` (24 hours) |
| **LLM Provider** | | |
| `LLM_API_KEY` | OpenAI-compatible API key | - |
| `LLM_BASE_URL` | API base URL | `https://api.openai.com/v1` |
| `JUDGE_MODEL` | Model for LLM judge | `gpt-4o-mini` |
| **Server** | | |
| `DEBUG` | Enable debug mode | `false` |
| `API_PREFIX` | API route prefix | `/api/v1` |

---

## Development

### Setting Up Development Environment

```bash
# Install with dev dependencies
pip install -r requirements.txt
pip install black ruff mypy pytest-cov

# Run linting
ruff check app/ worker/ tests/

# Run type checking
mypy app/ worker/

# Format code
black app/ worker/ tests/
```

### Creating Database Migrations

```bash
# Auto-generate migration
alembic revision --autogenerate -m "Add new field"

# Apply migrations
alembic upgrade head

# Rollback one migration
alembic downgrade -1
```

### Running Tests

```bash
# Run all tests
pytest tests/ -v

# Run with coverage
pytest tests/ -v --cov=app --cov=worker --cov-report=html

# Run specific test file
pytest tests/test_evaluators.py -v

# Run specific test
pytest tests/test_evaluators.py::TestJSONParseEvaluator::test_valid_json_object -v
```

---

## Deployment

### Docker Compose (Production-like)

```bash
# Build and start all services
docker compose -f infra/docker-compose.yml up --build -d

# View logs
docker compose -f infra/docker-compose.yml logs -f api
docker compose -f infra/docker-compose.yml logs -f worker

# Scale workers
docker compose -f infra/docker-compose.yml up --scale worker=3 -d

# Stop all services
docker compose -f infra/docker-compose.yml down
```

### Production Recommendations

1. **API Server**: Use Gunicorn with Uvicorn workers
   ```bash
   gunicorn app.main:app -k uvicorn.workers.UvicornWorker -w 4 -b 0.0.0.0:8000
   ```

2. **Celery Worker**: Adjust concurrency based on workload
   ```bash
   celery -A worker.celery_app worker -Q default,runs,cases -c 8 --loglevel=info
   ```

3. **Database**: Use connection pooling (PgBouncer) for high concurrency

4. **Redis**: Use Redis Cluster or ElastiCache for production

5. **Secrets**: Use AWS Secrets Manager, HashiCorp Vault, or similar

6. **Monitoring**: Add Prometheus metrics, Sentry for errors

7. **S3 Storage**: Enable versioning and lifecycle policies

---

## Testing

### Test Structure

```
tests/
├── conftest.py              # Shared fixtures
├── test_dataset_service.py  # Dataset parsing, validation
├── test_evaluators.py       # Evaluator logic
└── test_run_aggregation.py  # Gating rules, aggregation
```

### Key Test Fixtures

- `db_session`: In-memory SQLite async session
- `test_user`: Pre-created test user
- `test_project`: Pre-created test project
- `test_dataset`: Pre-created test dataset
- `test_suite`: Pre-created test suite
- `test_versions`: Baseline + candidate versions
- `sample_cases`: Sample test case data
- `temp_artifact_dir`: Temporary artifact storage

### Running Tests

```bash
# Full test suite with coverage
pytest tests/ -v --cov=app --cov=worker --cov-report=term-missing

# Fast tests only (skip slow/integration)
pytest tests/ -v -m "not slow"
```

---

## Troubleshooting

### Common Issues

#### 1. Database Connection Error
```
sqlalchemy.exc.OperationalError: could not connect to server
```
**Solution**: Ensure PostgreSQL is running and `DATABASE_URL` is correct.

#### 2. Celery Tasks Not Running
```
Run stuck in PENDING status
```
**Solution**:
- Check Celery worker is running: `celery -A worker.celery_app inspect active`
- Check Redis connection: `redis-cli ping`
- Check worker logs for errors

#### 3. LLM API Rate Limiting
```
HTTP 429: Rate limit exceeded
```
**Solution**:
- Reduce Celery concurrency
- Add task rate limits in `celery_app.py`
- The OpenAI adapter retries automatically with backoff

#### 4. Artifact Storage Permission Error
```
PermissionError: [Errno 13] Permission denied
```
**Solution**:
- Check `ARTIFACT_LOCAL_PATH` is writable
- For S3, verify IAM permissions include `s3:PutObject`, `s3:GetObject`

#### 5. Migration Errors
```
alembic.util.exc.CommandError: Target database is not up to date
```
**Solution**:
```bash
alembic stamp head  # Mark current state
alembic upgrade head  # Apply pending
```

### Debug Mode

Enable debug logging:
```bash
export DEBUG=true
export PYTHONUNBUFFERED=1
uvicorn app.main:app --reload --log-level debug
```

### Health Checks

```bash
# API health
curl http://localhost:8000/health

# Celery worker status
celery -A worker.celery_app inspect ping

# Redis connectivity
redis-cli ping

# PostgreSQL connectivity
psql $DATABASE_URL_SYNC -c "SELECT 1"
```

---

## License

MIT License - see LICENSE file for details.

---

## Contributing

1. Fork the repository
2. Create a feature branch: `git checkout -b feature/my-feature`
3. Make changes and add tests
4. Run tests: `pytest tests/ -v`
5. Submit a pull request

---

## Support

- **Issues**: [GitHub Issues](https://github.com/your-org/llm-eval/issues)
- **Documentation**: [API Docs](http://localhost:8000/docs)
