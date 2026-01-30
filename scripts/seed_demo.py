#!/usr/bin/env python3
"""Demo script to seed database and trigger a test run."""

import json
import os
import sys
import time

import httpx

# Configuration
API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000/api/v1")

# Demo data
DEMO_USER = {
    "email": "demo@example.com",
    "password": "demo-password-123",
}

DEMO_CASES = [
    {
        "id": "case_001",
        "input": {"question": "What is 2 + 2?"},
        "expected": "4",
        "priority": 0,
        "meta": {"category": "math"},
    },
    {
        "id": "case_002",
        "input": {"question": "What is the capital of France?"},
        "expected": "Paris",
        "priority": 1,
        "meta": {"category": "geography"},
    },
    {
        "id": "case_003",
        "input": {"question": "Who wrote Romeo and Juliet?"},
        "expected": "William Shakespeare",
        "priority": 1,
        "meta": {"category": "literature"},
    },
    {
        "id": "case_004",
        "input": {"question": "What is the chemical symbol for water?"},
        "expected": "H2O",
        "priority": 1,
        "meta": {"category": "chemistry"},
    },
    {
        "id": "case_005",
        "input": {"question": "How many continents are there?"},
        "expected": "7",
        "priority": 2,
        "meta": {"category": "geography"},
    },
]


def main():
    """Run the demo seeding script."""
    client = httpx.Client(base_url=API_BASE_URL, timeout=30.0)

    print("=" * 60)
    print("LLM Eval Demo Seeding Script")
    print("=" * 60)

    # Step 1: Register user
    print("\n[1/7] Registering demo user...")
    try:
        response = client.post("/auth/register", json=DEMO_USER)
        if response.status_code == 201:
            user = response.json()
            print(f"  Created user: {user['email']}")
        elif response.status_code == 400 and "already exists" in response.text.lower():
            print("  User already exists, continuing...")
        else:
            print(f"  Error: {response.status_code} - {response.text}")
            return
    except Exception as e:
        print(f"  Error: {e}")
        return

    # Step 2: Login
    print("\n[2/7] Logging in...")
    try:
        response = client.post("/auth/login", json=DEMO_USER)
        if response.status_code != 200:
            print(f"  Error: {response.status_code} - {response.text}")
            return
        token = response.json()["access_token"]
        client.headers["Authorization"] = f"Bearer {token}"
        print("  Login successful")
    except Exception as e:
        print(f"  Error: {e}")
        return

    # Step 3: Create project
    print("\n[3/7] Creating demo project...")
    try:
        response = client.post("/projects", json={"name": "Demo Project"})
        if response.status_code != 201:
            print(f"  Error: {response.status_code} - {response.text}")
            return
        project = response.json()
        project_id = project["id"]
        print(f"  Created project: {project['name']} (ID: {project_id})")
    except Exception as e:
        print(f"  Error: {e}")
        return

    # Step 4: Upload dataset
    print("\n[4/7] Uploading demo dataset...")
    try:
        # Create JSONL content
        jsonl_content = "\n".join(json.dumps(case) for case in DEMO_CASES)
        files = {
            "file": ("demo_dataset.jsonl", jsonl_content, "application/x-jsonlines"),
        }
        response = client.post(
            f"/projects/{project_id}/datasets",
            params={"name": "Demo Dataset"},
            files=files,
        )
        if response.status_code != 201:
            print(f"  Error: {response.status_code} - {response.text}")
            return
        dataset = response.json()["dataset"]
        dataset_id = dataset["id"]
        print(f"  Created dataset: {dataset['name']} ({dataset['row_count']} cases)")
    except Exception as e:
        print(f"  Error: {e}")
        return

    # Step 5: Create suite
    print("\n[5/7] Creating test suite...")
    try:
        suite_data = {
            "name": "Demo Suite",
            "dataset_id": dataset_id,
            "target_type": "PROMPT_TEMPLATE",
            "target_config_json": {
                "template": "Answer the following question concisely:\n\nQuestion: {{ question }}\n\nAnswer:",
                "model": "gpt-4o-mini",
                "temperature": 0.0,
                "max_tokens": 100,
            },
            "evaluator_config_json": {
                "evaluators": [
                    {
                        "type": "regex",
                        "config": {
                            "include_patterns": [".+"],  # Must have some content
                        },
                        "required": True,
                    },
                    {
                        "type": "latency",
                        "config": {
                            "max_latency_ms": 10000,
                        },
                        "required": False,
                    },
                ],
                "gating": {
                    "p0_must_pass": True,
                    "max_fail_rate_increase": 0.1,
                },
            },
        }
        response = client.post(f"/projects/{project_id}/suites", json=suite_data)
        if response.status_code != 201:
            print(f"  Error: {response.status_code} - {response.text}")
            return
        suite = response.json()
        suite_id = suite["id"]
        print(f"  Created suite: {suite['name']} (ID: {suite_id})")
    except Exception as e:
        print(f"  Error: {e}")
        return

    # Step 6: Create versions
    print("\n[6/7] Creating baseline and candidate versions...")
    try:
        # Baseline version
        response = client.post(
            f"/projects/{project_id}/suites/{suite_id}/versions",
            json={
                "label": "v1.0-baseline",
                "config_json": {
                    "model": "gpt-4o-mini",
                    "temperature": 0.0,
                },
            },
        )
        if response.status_code != 201:
            print(f"  Error creating baseline: {response.status_code} - {response.text}")
            return
        baseline = response.json()
        baseline_id = baseline["id"]
        print(f"  Created baseline version: {baseline['label']}")

        # Candidate version
        response = client.post(
            f"/projects/{project_id}/suites/{suite_id}/versions",
            json={
                "label": "v1.1-candidate",
                "config_json": {
                    "model": "gpt-4o-mini",
                    "temperature": 0.1,  # Slightly different config
                },
            },
        )
        if response.status_code != 201:
            print(f"  Error creating candidate: {response.status_code} - {response.text}")
            return
        candidate = response.json()
        candidate_id = candidate["id"]
        print(f"  Created candidate version: {candidate['label']}")
    except Exception as e:
        print(f"  Error: {e}")
        return

    # Step 7: Create and trigger run
    print("\n[7/7] Creating and starting run...")
    try:
        response = client.post(
            f"/projects/{project_id}/suites/{suite_id}/runs",
            json={
                "baseline_version_id": baseline_id,
                "candidate_version_id": candidate_id,
            },
        )
        if response.status_code != 201:
            print(f"  Error: {response.status_code} - {response.text}")
            return
        run = response.json()
        run_id = run["id"]
        print(f"  Created run: {run_id}")
        print(f"  Status: {run['status']}")
    except Exception as e:
        print(f"  Error: {e}")
        return

    # Poll for completion
    print("\n" + "=" * 60)
    print("Polling for run completion...")
    print("=" * 60)

    max_polls = 60
    poll_interval = 5

    for i in range(max_polls):
        time.sleep(poll_interval)
        try:
            response = client.get(f"/projects/{project_id}/suites/{suite_id}/runs/{run_id}")
            if response.status_code != 200:
                print(f"  Error polling: {response.status_code}")
                continue

            run = response.json()
            status = run["status"]
            print(f"  [{i + 1}/{max_polls}] Status: {status}")

            if status in ("DONE", "FAILED", "CANCELLED"):
                print("\n" + "=" * 60)
                print("Run completed!")
                print("=" * 60)
                print(f"  Final Status: {status}")

                if run.get("summary_json"):
                    summary = run["summary_json"]
                    print(f"  Total Cases: {summary.get('total_cases', 'N/A')}")
                    print(f"  Passed Cases: {summary.get('passed_cases', 'N/A')}")
                    print(f"  Failed Cases: {summary.get('failed_cases', 'N/A')}")
                    print(f"  Pass Rate: {summary.get('pass_rate', 0) * 100:.1f}%")
                    print(f"  Gating Passed: {summary.get('gating_passed', 'N/A')}")

                if run.get("error_message"):
                    print(f"  Error: {run['error_message']}")

                # Get failing cases
                response = client.get(
                    f"/projects/{project_id}/suites/{suite_id}/runs/{run_id}/cases",
                    params={"only_failing": True},
                )
                if response.status_code == 200:
                    failing = response.json()
                    if failing["total"] > 0:
                        print(f"\n  Failing Cases ({failing['total']}):")
                        for case in failing["items"][:5]:
                            print(f"    - {case['case_id']}: {case.get('fail_reasons_json', [])}")

                break

        except Exception as e:
            print(f"  Error polling: {e}")

    else:
        print("\n  Timeout waiting for run to complete")

    print("\n" + "=" * 60)
    print("Demo complete!")
    print("=" * 60)
    print(f"\nAPI Docs: http://localhost:8000/docs")
    print(f"Project ID: {project_id}")
    print(f"Suite ID: {suite_id}")
    print(f"Run ID: {run_id}")


if __name__ == "__main__":
    main()
