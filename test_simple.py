import requests

# Test the API
url = "http://localhost:8000/api/v1/traces"
headers = {"X-API-Key": "test-api-key", "Content-Type": "application/json"}

data = {
    "metadata": {
        "developer_id": "quick-test",
        "repository": {
            "url": "https://github.com/test/repo",
            "branch": "main",
            "commit_hash": "abc123",
            "language": "python"
        },
        "issue": {
            "id": "TEST-999",
            "title": "Quick Test",
            "description": "Testing the pipeline",
            "labels": ["test"],
            "created_at": "2024-01-15T10:00:00Z"
        },
        "session": {
            "start_time": "2024-01-15T14:00:00Z",
            "end_time": "2024-01-15T14:30:00Z",
            "duration_minutes": 30,
            "environment": "vscode",
            "os": "linux"
        }
    },
    "events": [
        {
            "id": "evt-001",
            "timestamp": "2024-01-15T14:00:00Z",
            "type": "thought",
            "data": {"content": "Testing", "confidence": 0.9}
        }
    ],
    "final_solution": {
        "files_changed": [
            {"path": "/test.py", "additions": 1, "deletions": 0}
        ],
        "commit_message": "Test"
    }
}

response = requests.post(url, headers=headers, json=data)
if response.status_code == 200:
    print(f"✅ SUCCESS! Created trace: {response.json()['trace_id']}")
    print("Go to http://localhost:3000 and refresh to see it!")
else:
    print(f"Error {response.status_code}: {response.text}")
