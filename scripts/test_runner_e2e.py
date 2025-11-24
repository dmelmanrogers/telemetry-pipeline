#!/usr/bin/env python3
"""End-to-end test for the test runner with a real repository."""

import os
import requests
import time
import json
from datetime import datetime

print("\n" + "="*70)
print("TEST RUNNER E2E TEST")
print("="*70 + "\n")

API_URL = "http://localhost:8000/api/v1"
# Try common API keys (matches other test scripts)
API_KEY = os.getenv("API_KEY", "test-api-key")
HEADERS = {"X-API-Key": API_KEY, "Content-Type": "application/json"}

# Test with a real public repository
# Using a small Python project for testing
TEST_REPO = "https://github.com/pytest-dev/pytest"
# Using a known commit that should exist
TEST_COMMIT = "main"  # Will checkout main branch

print("Testing with real repository:")
print(f"  Repository: {TEST_REPO}")
print(f"  Commit/Branch: {TEST_COMMIT}\n")

# Step 1: Health Check
print("1. Checking API health...")
try:
    response = requests.get("http://localhost:8000/health", timeout=5)
    if response.status_code == 200:
        print("   ✅ API is healthy\n")
    else:
        print(f"   ❌ API health check failed: {response.status_code}\n")
        exit(1)
except Exception as e:
    print(f"   ❌ Cannot connect to API: {e}\n")
    print("   Make sure docker-compose is running: docker-compose up\n")
    exit(1)

# Step 2: Submit a trace with a real repository
print("2. Submitting trace with real repository...")
trace_data = {
    "metadata": {
        "developer_id": "test-runner-e2e",
        "repository": {
            "url": TEST_REPO,
            "branch": "main",
            "commit_hash": TEST_COMMIT,
            "language": "python"
        },
        "issue": {
            "id": "TEST-RUNNER-001",
            "title": "Test the test runner with real repository",
            "description": "E2E test to verify the test runner clones repos and runs tests",
            "labels": ["test", "e2e"],
            "created_at": datetime.utcnow().isoformat() + "Z"
        },
        "session": {
            "start_time": datetime.utcnow().isoformat() + "Z",
            "end_time": datetime.utcnow().isoformat() + "Z",
            "duration_minutes": 30,  # Estimated duration for test
            "environment": "test",
            "os": "linux"
        }
    },
    "events": [
        {
            "id": "evt-test-001",
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "type": "thought",
            "data": {
                "content": "Testing the test runner with a real repository",
                "confidence": 1.0,
                "tags": ["testing", "e2e"]
            }
        }
    ],
    "final_solution": {
        "files_changed": [
            {
                "path": "/testing/test_example.py",
                "additions": 5,
                "deletions": 2,
                "diff": None  # In real scenario, this would contain the actual diff
            }
        ],
        "commit_message": "Test: Verify test runner functionality",
        "pull_request_url": None
    }
}

try:
    response = requests.post(
        f"{API_URL}/traces",
        headers=HEADERS,
        json=trace_data,
        timeout=10
    )
    
    if response.status_code == 200:
        trace_id = response.json()["trace_id"]
        print(f"   ✅ Trace created: {trace_id}\n")
    else:
        print(f"   ❌ Failed to create trace: {response.status_code}")
        print(f"   Response: {response.text}\n")
        exit(1)
except Exception as e:
    print(f"   ❌ Error creating trace: {e}\n")
    exit(1)

# Step 3: Wait for QA processing
print("3. Waiting for QA pipeline to process...")
print("   (This may take 1-2 minutes as it clones the repo and runs tests)\n")

max_wait = 180  # 3 minutes max
wait_interval = 5
elapsed = 0

while elapsed < max_wait:
    try:
        response = requests.get(
            f"{API_URL}/traces/{trace_id}",
            headers=HEADERS,
            timeout=5
        )
        
        if response.status_code == 200:
            trace = response.json()
            status = trace.get("status", "unknown")
            qa_results = trace.get("qa_results")
            
            print(f"   Status: {status}", end="")
            
            if qa_results:
                tests = qa_results.get("tests")
                if tests:
                    passed = tests.get("passed", False)
                    total = tests.get("total", 0)
                    failed = tests.get("failed", 0)
                    error = tests.get("error")
                    
                    if error:
                        print(f" | Error: {error[:50]}...")
                    else:
                        print(f" | Tests: {total} total, {failed} failed")
                    
                    if status in ["validated", "failed"]:
                        print(f"\n   ✅ QA processing complete!\n")
                        break
                else:
                    print(" | Tests: pending...")
            else:
                print(" | QA: pending...")
        else:
            print(f"   ⚠️  Could not fetch trace status: {response.status_code}")
    
    except Exception as e:
        print(f"   ⚠️  Error checking status: {e}")
    
    time.sleep(wait_interval)
    elapsed += wait_interval
    print(f"   ({elapsed}s elapsed...)")

if elapsed >= max_wait:
    print(f"\n   ⚠️  Timeout waiting for QA processing (waited {max_wait}s)")
    print("   Check the QA worker logs: docker-compose logs qa\n")

# Step 4: Display results
print("\n4. Final Results:")
print("-" * 70)
try:
    response = requests.get(
        f"{API_URL}/traces/{trace_id}",
        headers=HEADERS,
        timeout=5
    )
    
    if response.status_code == 200:
        trace = response.json()
        
        print(f"Trace ID: {trace_id}")
        print(f"Status: {trace.get('status', 'unknown')}")
        
        qa_results = trace.get("qa_results")
        if qa_results:
            print("\nQA Results:")
            
            # Test results
            tests = qa_results.get("tests")
            if tests:
                print("  Test Execution:")
                print(f"    Passed: {tests.get('passed', False)}")
                print(f"    Total: {tests.get('total', 0)}")
                print(f"    Failed: {tests.get('failed', 0)}")
                print(f"    Execution Time: {tests.get('execution_time_ms', 0)}ms")
                if tests.get('error'):
                    print(f"    Error: {tests.get('error')}")
            else:
                print("  Test Execution: Not available")
            
            # LLM evaluation
            llm_eval = qa_results.get("llm_evaluation")
            if llm_eval:
                print("\n  LLM Evaluation:")
                scores = llm_eval.get("scores", {})
                print(f"    Overall Score: {llm_eval.get('overall_score', 'N/A')}/5")
                print(f"    Reasoning Clarity: {scores.get('reasoning_clarity', 'N/A')}/5")
                print(f"    Solution Efficiency: {scores.get('solution_efficiency', 'N/A')}/5")
                print(f"    Code Quality: {scores.get('code_quality', 'N/A')}/5")
                print(f"    Feedback: {llm_eval.get('feedback', 'N/A')[:100]}...")
            
            print(f"\n  Validation Status: {qa_results.get('validation_status', 'unknown')}")
        else:
            print("\nQA Results: Still processing or not available")
            print("Check QA worker logs: docker-compose logs -f qa")
        
        print("\n" + "-" * 70)
        print(f"View trace in web UI: http://localhost:3000")
        print(f"View trace via API: GET {API_URL}/traces/{trace_id}")
        
    else:
        print(f"❌ Could not fetch trace: {response.status_code}")
        print(f"   Response: {response.text}")
        
except Exception as e:
    print(f"❌ Error fetching results: {e}")

print("\n" + "="*70)
print("TEST COMPLETE")
print("="*70 + "\n")

print("Troubleshooting:")
print("  - If tests didn't run, check: docker-compose logs qa")
print("  - If Docker errors, ensure Docker is running and accessible")
print("  - If git clone fails, check network connectivity")
print("  - View trace details: http://localhost:3000\n")

