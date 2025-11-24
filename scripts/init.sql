-- Initialize telemetry database schema

-- Create extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Create tables if they don't exist
CREATE TABLE IF NOT EXISTS traces (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    status VARCHAR(50) NOT NULL DEFAULT 'in_progress',
    metadata JSONB NOT NULL,
    events JSONB DEFAULT '[]'::jsonb,
    final_solution JSONB,
    qa_results JSONB,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS sessions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    trace_id UUID,
    events_buffer JSONB DEFAULT '[]'::jsonb,
    metadata JSONB,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    finalized_at TIMESTAMP
);

-- Create indexes for better query performance
CREATE INDEX IF NOT EXISTS idx_traces_status ON traces(status);
CREATE INDEX IF NOT EXISTS idx_traces_created_at ON traces(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_traces_metadata ON traces USING gin(metadata);
CREATE INDEX IF NOT EXISTS idx_sessions_trace_id ON sessions(trace_id);
CREATE INDEX IF NOT EXISTS idx_sessions_finalized ON sessions(finalized_at);

-- Create update trigger for updated_at
CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER update_traces_updated_at
    BEFORE UPDATE ON traces
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at();

-- Grant permissions
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO telemetry_user;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO telemetry_user;

-- Insert sample trace for demonstration
INSERT INTO traces (
    id,
    status,
    metadata,
    events,
    final_solution,
    qa_results
) VALUES (
    'a1b2c3d4-e5f6-7890-abcd-ef1234567890',
    'validated',
    '{
        "developer_id": "dev-001",
        "repository": {
            "url": "https://github.com/example/project",
            "branch": "main",
            "commit_hash": "abc123",
            "language": "python",
            "size_loc": 5000
        },
        "issue": {
            "id": "BUG-42",
            "title": "Fix null pointer exception in user service",
            "description": "Users are seeing 500 errors when accessing profile",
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
    }'::jsonb,
    '[
        {
            "id": "evt-001",
            "timestamp": "2024-01-15T14:30:00Z",
            "type": "file_open",
            "data": {"file_path": "/src/services/user.py", "line_number": 1}
        },
        {
            "id": "evt-002",
            "timestamp": "2024-01-15T14:31:15Z",
            "type": "thought",
            "data": {"content": "Looking at the error trace, seems like user object might be null", "confidence": 0.8}
        }
    ]'::jsonb,
    '{
        "files_changed": [
            {"path": "/src/services/user.py", "additions": 3, "deletions": 1}
        ],
        "commit_message": "Fix null pointer exception in user service",
        "pull_request_url": "https://github.com/example/project/pull/456"
    }'::jsonb,
    '{
        "tests": {
            "passed": true,
            "total": 42,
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
    }'::jsonb
) ON CONFLICT (id) DO NOTHING;

-- Confirm setup
SELECT 'Database initialized successfully' as status;
