# Quick Test Guide

## Step 1: Rebuild and Restart Services

```bash
# Rebuild the QA container with the Docker permission fixes
docker-compose build qa

# Restart all services
docker-compose up -d

# Verify services are running
docker-compose ps
```

## Step 2: Verify Docker Access

```bash
# Check if QA container can access Docker
docker-compose exec qa docker ps

# You should see a list of running containers, not a permission error
```

## Step 3: Run the Test

```bash
# Run the automated test script
python scripts/test_runner_e2e.py
```

This will:
- Submit a trace with a real GitHub repository (pytest)
- Wait for QA processing
- Show you the results

## Step 4: Monitor the Process

In another terminal, watch the QA worker logs:

```bash
# Watch QA logs in real-time
docker-compose logs -f qa
```

You should see:
- ✅ "Docker client initialized successfully"
- ✅ "Starting test execution"
- ✅ "Cloning repository"
- ✅ "Repository cloned successfully"
- ✅ "Running tests in container"
- ✅ "Test execution completed"

## Step 5: Check Results

### Via Web UI
Open http://localhost:3000 in your browser

### Via API
```bash
# Get the trace ID from the test script output, then:
curl http://localhost:8000/api/v1/traces/{trace_id} \
  -H "X-API-Key: test-api-key" | jq '.qa_results.tests'
```

## Troubleshooting

### If Docker still fails:
```bash
# Check Docker socket permissions
docker-compose exec qa ls -la /var/run/docker.sock

# Check if user is in docker group
docker-compose exec qa id

# Check QA logs for errors
docker-compose logs qa | grep -i error
```

### If test runner fails:
```bash
# Check detailed logs
docker-compose logs qa | tail -50

# Check if git is working
docker-compose exec qa git --version

# Check if Docker is accessible
docker-compose exec qa docker version
```

