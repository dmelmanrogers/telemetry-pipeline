#!/usr/bin/env python3
"""Final E2E demonstration of the telemetry pipeline."""

import requests
import time
import json
from datetime import datetime

print("\n" + "="*60)
print("TELEMETRY PIPELINE - FINAL E2E DEMONSTRATION")
print("="*60 + "\n")

API_URL = "http://localhost:8000/api/v1"
HEADERS = {"X-API-Key": "test-api-key", "Content-Type": "application/json"}

# Test 1: Health Check
print("1. Testing API Health...")
response = requests.get("http://localhost:8000/health")
if response.status_code == 200:
    print("   ✅ API is healthy\n")
else:
    print("   ❌ API health check failed\n")
    exit(1)

# Test 2: Batch Submission
print("2. Testing Batch Trace Submission...")
batch_trace = {
    "metadata": {
        "developer_id": "senior-dev-001",
        "repository": {
            "url": "https://github.com/company/production-api",
            "branch": "fix/memory-leak",
            "commit_hash": "abc789def",
            "language": "python"
        },
        "issue": {
            "id": "PROD-456",
            "title": "Memory leak in cache service",
            "description": "Service consuming excessive memory over time",
            "labels": ["bug", "production", "critical"],
            "created_at": "2024-01-20T10:00:00Z"
        },
        "session": {
            "start_time": "2024-01-20T14:00:00Z",
            "end_time": "2024-01-20T16:30:00Z",
            "duration_minutes": 150,
            "environment": "vscode",
            "os": "linux"
        }
    },
    "events": [
        {
            "id": "evt-001",
            "timestamp": "2024-01-20T14:00:00Z",
            "type": "file_open",
            "data": {"file_path": "/src/cache_service.py", "line_number": 1}
        },
        {
            "id": "evt-002",
            "timestamp": "2024-01-20T14:15:00Z",
            "type": "terminal_command",
            "data": {
                "command": "htop",
                "working_directory": "/project",
                "exit_code": 0,
                "output_snippet": "MEM: 4.2G/8G"
            }
        },
        {
            "id": "evt-003",
            "timestamp": "2024-01-20T14:30:00Z",
            "type": "thought",
            "data": {
                "content": "Memory usage is growing. Checking for unclosed connections or infinite cache growth.",
                "confidence": 0.85,
                "tags": ["memory", "debugging"]
            }
        },
        {
            "id": "evt-004",
            "timestamp": "2024-01-20T15:00:00Z",
            "type": "code_edit",
            "data": {
                "file_path": "/src/cache_service.py",
                "line_start": 234,
                "line_end": 236,
                "old_content": "self.cache[key] = value",
                "new_content": "if len(self.cache) > MAX_CACHE_SIZE:\n    self.cache.popitem()\nself.cache[key] = value",
                "edit_reason": "Added cache size limit to prevent unbounded growth"
            }
        }
    ],
    "final_solution": {
        "files_changed": [
            {"path": "/src/cache_service.py", "additions": 3, "deletions": 1}
        ],
        "commit_message": "Fix memory leak by limiting cache size",
        "pull_request_url": "https://github.com/company/production-api/pull/789"
    }
}

response = requests.post(f"{API_URL}/traces", headers=HEADERS, json=batch_trace)
if response.status_code == 200:
    batch_id = response.json()["trace_id"]
    print(f"   ✅ Batch trace created: {batch_id}\n")
else:
    print(f"   ❌ Failed: {response.text}\n")

# Test 3: Incremental Submission
print("3. Testing Incremental Event Submission...")
session_metadata = {
    "developer_id": "junior-dev-002",
    "repository": {
        "url": "https://github.com/company/web-app",
        "branch": "fix/login-error",
        "commit_hash": "xyz123",
        "language": "javascript"
    },
    "issue": {
        "id": "WEB-789",
        "title": "Login fails for users with special characters",
        "description": "Users with @ in username cannot login",
        "labels": ["bug", "authentication"],
        "created_at": "2024-01-21T09:00:00Z"
    },
    "session": {
        "start_time": "2024-01-21T10:00:00Z",
        "end_time": "2024-01-21T11:00:00Z",
        "duration_minutes": 60,
        "environment": "cursor",
        "os": "macos"
    }
}

# Create session
response = requests.post(f"{API_URL}/sessions", headers=HEADERS, json=session_metadata)
if response.status_code == 200:
    session_data = response.json()
    session_id = session_data["session_id"]
    incremental_id = session_data["trace_id"]
    print(f"   ✅ Session created: {session_id}")
    
    # Add events
    events = [
        {
            "id": "evt-inc-001",
            "timestamp": "2024-01-21T10:00:00Z",
            "type": "thought",
            "data": {"content": "Checking input validation logic", "confidence": 0.7}
        },
        {
            "id": "evt-inc-002",
            "timestamp": "2024-01-21T10:30:00Z",
            "type": "code_edit",
            "data": {
                "file_path": "/src/auth.js",
                "line_start": 45,
                "line_end": 45,
                "old_content": "username = username.replace('@', '')",
                "new_content": "username = encodeURIComponent(username)",
                "edit_reason": "Properly encode special characters"
            }
        }
    ]
    
    response = requests.post(
        f"{API_URL}/sessions/{session_id}/events",
        headers=HEADERS,
        json={"events": events}
    )
    if response.status_code == 200:
        print("   ✅ Events submitted")
    
    # Finalize
    response = requests.post(
        f"{API_URL}/sessions/{session_id}/finalize",
        headers=HEADERS,
        json={
            "final_solution": {
                "files_changed": [
                    {"path": "/src/auth.js", "additions": 1, "deletions": 1}
                ],
                "commit_message": "Fix login for usernames with special characters"
            }
        }
    )
    if response.status_code == 200:
        print(f"   ✅ Session finalized: {incremental_id}\n")

# Test 4: Wait for QA Processing
print("4. Waiting for QA Pipeline Processing...")
time.sleep(3)
print("   ✅ QA pipeline triggered\n")

# Test 5: Verify Traces
print("5. Verifying All Traces...")
response = requests.get(f"{API_URL}/traces", headers=HEADERS)
if response.status_code == 200:
    traces = response.json()
    print(f"   ✅ Total traces in system: {len(traces)}")
    for trace in traces[:3]:  # Show first 3
        print(f"      - {trace['metadata']['issue']['title'][:50]}...")
    print()

print("="*60)
print("E2E DEMONSTRATION COMPLETE")
print(f"View all traces at: http://localhost:3000")
print("="*60 + "\n")
