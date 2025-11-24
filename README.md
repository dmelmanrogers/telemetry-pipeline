# Developer Telemetry Pipeline

A high-fidelity data collection system for capturing developer bug-fixing workflows, designed to train frontier AI coding capabilities.

## Stage 1: Project Plan & Specification

### 1. Clarifying Questions

Before implementation, I would ask the researcher:

1. **What is the expected volume and frequency of data collection?**
   - *Assumption: 100-1000 traces per day, with each trace potentially containing thousands of events*
   - *Impact: Influences storage architecture and processing pipeline design*

2. **What level of PII sanitization is required for the collected data?**
   - *Assumption: All API keys, passwords, and personal identifiers must be redacted*
   - *Impact: Need to implement automatic sanitization before persistence*

3. **Should the system support real-time streaming of events or batch uploads only?**
   - *Assumption: Support both for flexibility - streaming for large sessions, batch for smaller ones*
   - *Impact: API design must handle both incremental and bulk submissions*

4. **What are the key quality metrics that determine a "good" bug fix for training purposes?**
   - *Assumption: Test passage, reasoning clarity, solution efficiency, and minimal code changes*
   - *Impact: Shapes the LLM judge rubric and validation pipeline*

5. **Do we need to capture browser activity, documentation lookups, or only IDE/terminal events?**
   - *Assumption: Focus on IDE and terminal for MVP, with extensibility for future sources*
   - *Impact: Defines the event taxonomy and schema boundaries*

### 2. Proposed Data Schema

```json
{
  "trace_id": "uuid-v4",
  "version": "1.0.0",
  "metadata": {
    "developer_id": "anonymized-hash",
    "repository": {
      "url": "https://github.com/org/repo",
      "branch": "main",
      "commit_hash": "abc123",
      "language": "python",
      "size_loc": 10000
    },
    "issue": {
      "id": "ISSUE-123",
      "title": "Fix null pointer exception in user service",
      "description": "...",
      "labels": ["bug", "high-priority"],
      "created_at": "2024-01-15T10:00:00Z"
    },
    "session": {
      "start_time": "2024-01-15T14:30:00Z",
      "end_time": "2024-01-15T15:45:00Z",
      "duration_minutes": 75,
      "environment": "vscode",
      "os": "macos"
    }
  },
  "events": [
    {
      "id": "evt-001",
      "timestamp": "2024-01-15T14:30:00.123Z",
      "type": "file_open",
      "data": {
        "file_path": "/src/services/user.py",
        "line_number": 1
      }
    },
    {
      "id": "evt-002",
      "timestamp": "2024-01-15T14:31:15.456Z",
      "type": "code_edit",
      "data": {
        "file_path": "/src/services/user.py",
        "line_start": 45,
        "line_end": 47,
        "old_content": "user = get_user(id)\nreturn user.name",
        "new_content": "user = get_user(id)\nif user:\n    return user.name\nreturn None",
        "edit_reason": "Added null check to prevent exception"
      }
    },
    {
      "id": "evt-003",
      "timestamp": "2024-01-15T14:32:00.789Z",
      "type": "terminal_command",
      "data": {
        "command": "pytest tests/test_user.py",
        "working_directory": "/project",
        "exit_code": 1,
        "output_snippet": "FAILED: test_user_not_found - AssertionError"
      }
    },
    {
      "id": "evt-004",
      "timestamp": "2024-01-15T14:33:00.000Z",
      "type": "thought",
      "data": {
        "content": "Test is failing because it expects an exception, not None. Need to check test expectations.",
        "confidence": 0.8,
        "tags": ["debugging", "test-analysis"]
      }
    }
  ],
  "final_solution": {
    "files_changed": [
      {
        "path": "/src/services/user.py",
        "additions": 3,
        "deletions": 1,
        "diff": "..."
      }
    ],
    "commit_message": "Fix null pointer exception in user service",
    "pull_request_url": "https://github.com/org/repo/pull/456"
  },
  "qa_results": {
    "tests": {
      "passed": true,
      "total": 45,
      "failed": 0,
      "coverage_change": "+0.5%",
      "execution_time_ms": 3456
    },
    "llm_evaluation": {
      "model": "gpt-4-turbo",
      "evaluated_at": "2024-01-15T16:00:00Z",
      "scores": {
        "reasoning_clarity": 4.5,
        "solution_efficiency": 4.0,
        "code_quality": 4.8,
        "debugging_methodology": 4.2
      },
      "feedback": "Clear systematic approach to debugging. Good use of tests to validate fix.",
      "overall_score": 4.4
    },
    "validation_status": "approved"
  }
}
```

**Design Justifications:**
- **Hierarchical structure**: Separates metadata, events, solution, and QA for clarity
- **Event-based timeline**: Captures the temporal flow of developer actions
- **Rich event types**: Distinguishes between code edits, commands, file operations, and thoughts
- **Thought capture**: Includes developer reasoning with confidence scores for training chain-of-thought
- **Comprehensive QA**: Both automated testing and LLM evaluation for multi-dimensional quality assessment

### 3. High-Level Technical Plan

**Architecture:**
```
┌─────────────────┐     ┌──────────────────┐     ┌─────────────────┐
│   Custom IDE    │────▶│   API Gateway    │────▶│  Event Processor│
│   (Frontend)    │     │   (FastAPI)      │     │   (Background)  │
└─────────────────┘     └──────────────────┘     └─────────────────┘
                                │                          │
                                ▼                          ▼
                        ┌──────────────────┐     ┌─────────────────┐
                        │   PostgreSQL     │     │   Redis Queue   │
                        │   (Persistence)  │     │   (Job Queue)   │
                        └──────────────────┘     └─────────────────┘
                                                           │
                                                           ▼
                        ┌──────────────────────────────────────────┐
                        │         QA Pipeline (Docker)            │
                        ├──────────────────┬───────────────────────┤
                        │  Test Executor   │    LLM Judge         │
                        │  (Docker-in-     │    (OpenAI API)      │
                        │   Docker)        │                      │
                        └──────────────────┴───────────────────────┘
```

**Tech Stack:**
- **API Layer**: FastAPI (Python) - async support, automatic OpenAPI docs, Pydantic validation
- **Database**: PostgreSQL with JSONB for flexible trace storage
- **Queue**: Redis + Celery for async QA processing
- **Containerization**: Docker Compose for orchestration
- **Testing**: Docker-in-Docker for isolated test execution
- **LLM Integration**: OpenAI API with fallback to Anthropic Claude

**Why This Stack:**
- FastAPI provides excellent async performance for handling streaming events
- PostgreSQL JSONB offers flexibility for evolving schemas with query performance
- Redis/Celery handles async QA pipeline reliably
- Docker ensures reproducible test environments

### 4. Scope & Trade-offs

**MVP Features (In Scope):**
- ✅ RESTful API for trace submission (batch and incremental)
- ✅ PostgreSQL persistence with JSONB
- ✅ Docker-based test execution
- ✅ LLM quality evaluation with GPT-4
- ✅ Single docker-compose deployment
- ✅ Basic web UI for viewing traces

**Nice-to-Have (Out of Scope for MVP):**
- ❌ Real-time WebSocket streaming
- ❌ Multi-tenant isolation
- ❌ Advanced analytics dashboard
- ❌ Automatic PII detection/redaction
- ❌ Distributed tracing across multiple services
- ❌ ML-based anomaly detection

**Key Trade-offs:**
- **Simplicity over Scale**: Monolithic architecture for faster development
- **Docker-in-Docker**: Simpler than Kubernetes but less scalable
- **Single LLM provider**: Faster to implement than multi-provider with fallbacks

---

## Stage 2: Implementation

### System Architecture

The system consists of three main components:

1. **API Service** (`/api`): FastAPI application handling trace ingestion
2. **QA Service** (`/qa`): Automated testing and LLM evaluation pipeline  
3. **Web UI** (`/web`): Simple interface for viewing traces

### Quick Start

```bash
# Clone the repository
git clone <repository-url>
cd telemetry-pipeline

# Set up environment variables
cp .env.example .env
# Edit .env with your OpenAI API key

# Start all services
docker-compose up

# The API will be available at http://localhost:8000
# The Web UI will be available at http://localhost:3000
```

### API Endpoints

#### Submit Complete Trace
```bash
POST /api/v1/traces
Content-Type: application/json

{
  "metadata": {...},
  "events": [...],
  "final_solution": {...}
}
```

#### Incremental Event Submission
```bash
# Start a session
POST /api/v1/sessions
Response: { "session_id": "uuid" }

# Send events incrementally
POST /api/v1/sessions/{session_id}/events
{
  "events": [...]
}

# Finalize the trace
POST /api/v1/sessions/{session_id}/finalize
{
  "final_solution": {...}
}
```

#### Retrieve Trace
```bash
GET /api/v1/traces/{trace_id}
```

### Running Tests

```bash
# Run unit tests
docker-compose run api pytest tests/unit

# Run integration tests
docker-compose run api pytest tests/integration

# Run end-to-end example
python scripts/run_e2e_example.py
```

### Development

```bash
# Install dependencies locally
pip install -r requirements.txt

# Run API locally (requires PostgreSQL and Redis)
uvicorn api.main:app --reload

# Run QA worker
celery -A qa.worker worker --loglevel=info
```

### LLM Judge Evaluation Rubric

The LLM Judge evaluates traces on four dimensions:

1. **Reasoning Clarity (0-5)**: How well does the developer explain their thought process?
2. **Solution Efficiency (0-5)**: Is the fix minimal and targeted?
3. **Code Quality (0-5)**: Does the code follow best practices?
4. **Debugging Methodology (0-5)**: Was the approach systematic and logical?

### Project Structure

```
telemetry-pipeline/
├── api/                    # FastAPI application
│   ├── main.py
│   ├── models.py          # Pydantic models
│   ├── database.py        # PostgreSQL connection
│   └── routers/           # API endpoints
├── qa/                    # QA pipeline
│   ├── worker.py          # Celery worker
│   ├── test_runner.py     # Docker test execution
│   └── llm_judge.py       # LLM evaluation
├── web/                   # Web UI
│   └── index.html         # Simple trace viewer
├── tests/                 # Test suite
│   ├── unit/
│   ├── integration/
│   └── fixtures/
├── scripts/               # Utility scripts
│   └── run_e2e_example.py
├── docker-compose.yml     # Service orchestration
├── Dockerfile.api
├── Dockerfile.qa
└── README.md
```

### Monitoring & Observability

- API metrics available at `/metrics` (Prometheus format)
- Health check endpoint at `/health`
- Structured logging with correlation IDs

### Security Considerations

- API key authentication for trace submission
- Rate limiting on all endpoints
- Input validation with Pydantic
- SQL injection prevention via SQLAlchemy ORM
- Secrets management via environment variables

## License

MIT

## Contact

For questions about this implementation, please open an issue on GitHub.
