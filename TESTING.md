# Testing Guide

This guide explains how to test the telemetry pipeline, especially the test runner functionality.

## Prerequisites

1. **Docker and Docker Compose** installed and running
2. **Git** installed (for local testing)
3. **OpenAI API Key** (optional, for LLM evaluation - will use mock if not provided)

## Quick Start

### 1. Start the Services

```bash
# Start all services
docker-compose up

# Or run in background
docker-compose up -d
```

This will start:
- PostgreSQL database (port 5432)
- Redis (port 6379)
- API server (port 8000)
- QA worker (Celery)
- Web UI (port 3000)

### 2. Verify Services are Running

```bash
# Check API health
curl http://localhost:8000/health

# Check all services
docker-compose ps
```

## Testing the Test Runner

### Option 1: Automated E2E Test (Recommended)

Run the comprehensive test script that uses a real repository:

```bash
# Make sure services are running first
docker-compose up -d

# Run the test script
python scripts/test_runner_e2e.py
```

This script will:
1. Check API health
2. Submit a trace with a real GitHub repository
3. Wait for QA processing (clones repo, runs tests)
4. Display the results

### Option 2: Manual API Testing

#### Step 1: Submit a Trace

```bash
curl -X POST http://localhost:8000/api/v1/traces \
  -H "X-API-Key: default-api-key" \
  -H "Content-Type: application/json" \
  -d '{
    "metadata": {
      "developer_id": "test-user",
      "repository": {
        "url": "https://github.com/pytest-dev/pytest",
        "branch": "main",
        "commit_hash": "main",
        "language": "python"
      },
      "issue": {
        "id": "TEST-001",
        "title": "Test bug fix",
        "description": "Testing the test runner",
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
        {
          "path": "/test_file.py",
          "additions": 1,
          "deletions": 0
        }
      ],
      "commit_message": "Test commit"
    }
  }'
```

Save the `trace_id` from the response.

#### Step 2: Check QA Processing Status

```bash
# Replace {trace_id} with the actual trace ID
curl http://localhost:8000/api/v1/traces/{trace_id} \
  -H "X-API-Key: default-api-key"
```

Wait 1-2 minutes for processing, then check again. Look for `qa_results` in the response.

#### Step 3: View Results in Web UI

Open http://localhost:3000 in your browser to see all traces and their QA results.

### Option 3: Using Python Scripts

```bash
# Simple test
python test_simple.py

# Full E2E demo
python scripts/final_e2e_demo.py

# Test runner specific test
python scripts/test_runner_e2e.py
```

## Monitoring and Debugging

### View Logs

```bash
# All services
docker-compose logs -f

# Just QA worker (where test runner executes)
docker-compose logs -f qa

# Just API
docker-compose logs -f api
```

### Check QA Worker Status

```bash
# Check if Celery worker is processing tasks
docker-compose exec qa celery -A qa.worker inspect active
```

### Test with Different Repositories

You can test with any public GitHub repository. Update the `repository.url` and `commit_hash` in your trace submission:

**Python Projects:**
- `https://github.com/pytest-dev/pytest`
- `https://github.com/pallets/flask`
- `https://github.com/psf/requests`

**JavaScript Projects:**
- `https://github.com/facebook/react`
- `https://github.com/nodejs/node`

**Go Projects:**
- `https://github.com/golang/go`
- `https://github.com/gin-gonic/gin`

## What to Expect

### Successful Test Run

When the test runner works correctly, you should see:

1. **In QA logs** (`docker-compose logs qa`):
   ```
   Starting test execution repo=... commit=...
   Cloning repository temp_dir=...
   Repository cloned successfully
   Checked out commit
   Running tests in container command=...
   Test execution completed results={...}
   ```

2. **In API response** (`GET /traces/{trace_id}`):
   ```json
   {
     "qa_results": {
       "tests": {
         "passed": true,
         "total": 42,
         "failed": 0,
         "execution_time_ms": 3456
       },
       "validation_status": "approved"
     }
   }
   ```

### Common Issues

#### Issue: "Docker connection failed"
**Solution:** Ensure Docker is running and the QA container has access to Docker socket:
```bash
# Check Docker is running
docker ps

# Verify docker socket is mounted
docker-compose exec qa ls -la /var/run/docker.sock
```

#### Issue: "Failed to clone repository"
**Solution:** 
- Check network connectivity
- Verify repository URL is correct and public
- Check git is installed in QA container:
```bash
docker-compose exec qa git --version
```

#### Issue: "Could not detect test command"
**Solution:** The repository might not have a standard test setup. Check:
- Python: `pytest.ini`, `setup.py`, or `requirements.txt`
- JavaScript: `package.json` with test script
- Go: Standard Go test structure

#### Issue: Tests timeout
**Solution:** Large repositories or slow tests may timeout. Check:
- QA worker timeout settings in `qa/worker.py`
- Docker container timeout in `qa/test_runner.py`

## Testing Different Scenarios

### Test with File Changes (Diffs)

To test applying actual code changes, include a `diff` in your file changes:

```json
{
  "files_changed": [
    {
      "path": "/src/file.py",
      "additions": 3,
      "deletions": 1,
      "diff": "--- a/src/file.py\n+++ b/src/file.py\n@@ -1,3 +1,5 @@\n def test():\n+    # New code\n     return True\n"
    }
  ]
}
```

### Test with Different Languages

Update the `language` field and use appropriate repositories:
- `python` - Use Python repos
- `javascript` - Use Node.js repos  
- `go` - Use Go repos
- `rust` - Use Rust repos
- `java` - Use Java/Maven repos

## Performance Testing

For load testing, you can submit multiple traces:

```bash
# Submit 10 traces
for i in {1..10}; do
  python test_simple.py &
done
wait
```

Monitor resource usage:
```bash
docker stats
```

## Next Steps

- Check the web UI at http://localhost:3000
- Review API documentation at http://localhost:8000/docs
- Examine test results in the database
- Review QA worker logs for detailed execution information

