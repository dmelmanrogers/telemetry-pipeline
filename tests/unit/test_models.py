"""Unit tests for trace models and validation."""

import pytest
from datetime import datetime
from uuid import uuid4

from shared.models import (
    TraceStatus,
    EventType,
    TelemetryEvent,
    TraceSubmission,
    RepositoryInfo,
    IssueInfo,
    SessionInfo,
    TraceMetadata,
    FinalSolution,
    FileChange,
    LLMScores
)


class TestModels:
    """Test Pydantic models and validation."""
    
    def test_telemetry_event_creation(self):
        """Test creating a telemetry event."""
        event = TelemetryEvent(
            type=EventType.CODE_EDIT,
            data={
                "file_path": "/src/test.py",
                "line_start": 10,
                "line_end": 15,
                "old_content": "old code",
                "new_content": "new code"
            }
        )
        
        assert event.id.startswith("evt-")
        assert event.type == EventType.CODE_EDIT
        assert event.data["file_path"] == "/src/test.py"
        assert isinstance(event.timestamp, datetime)
    
    def test_trace_metadata_validation(self):
        """Test trace metadata validation."""
        metadata = TraceMetadata(
            developer_id="dev-001",
            repository=RepositoryInfo(
                url="https://github.com/test/repo",
                branch="main",
                commit_hash="abc123",
                language="python"
            ),
            issue=IssueInfo(
                id="ISSUE-1",
                title="Test Issue",
                description="Test description",
                labels=["bug"],
                created_at=datetime.utcnow()
            ),
            session=SessionInfo(
                start_time=datetime.utcnow(),
                environment="vscode",
                os="linux"
            )
        )
        
        assert metadata.developer_id == "dev-001"
        assert metadata.repository.url == "https://github.com/test/repo"
        assert metadata.issue.title == "Test Issue"
        assert metadata.session.environment == "vscode"
    
    def test_llm_scores_validation(self):
        """Test LLM scores validation."""
        # Valid scores
        scores = LLMScores(
            reasoning_clarity=4.5,
            solution_efficiency=3.5,
            code_quality=5.0,
            debugging_methodology=4.0
        )
        
        assert scores.reasoning_clarity == 4.5
        assert scores.code_quality == 5.0
        
        # Test validation bounds
        with pytest.raises(ValueError):
            LLMScores(
                reasoning_clarity=6.0,  # > 5
                solution_efficiency=3.0,
                code_quality=4.0,
                debugging_methodology=4.0
            )
        
        with pytest.raises(ValueError):
            LLMScores(
                reasoning_clarity=-1.0,  # < 0
                solution_efficiency=3.0,
                code_quality=4.0,
                debugging_methodology=4.0
            )
    
    def test_trace_submission_complete(self):
        """Test complete trace submission."""
        submission = TraceSubmission(
            metadata=TraceMetadata(
                developer_id="dev-001",
                repository=RepositoryInfo(
                    url="https://github.com/test/repo",
                    branch="main",
                    commit_hash="abc123",
                    language="python"
                ),
                issue=IssueInfo(
                    id="BUG-1",
                    title="Test Bug",
                    description="Bug description",
                    created_at=datetime.utcnow()
                ),
                session=SessionInfo(
                    start_time=datetime.utcnow(),
                    environment="vscode",
                    os="macos"
                )
            ),
            events=[
                TelemetryEvent(
                    type=EventType.FILE_OPEN,
                    data={"file_path": "/src/main.py"}
                ),
                TelemetryEvent(
                    type=EventType.THOUGHT,
                    data={"content": "Found the issue", "confidence": 0.9}
                )
            ],
            final_solution=FinalSolution(
                files_changed=[
                    FileChange(
                        path="/src/main.py",
                        additions=5,
                        deletions=2
                    )
                ],
                commit_message="Fix the bug"
            )
        )
        
        assert len(submission.events) == 2
        assert submission.final_solution.commit_message == "Fix the bug"
        assert len(submission.final_solution.files_changed) == 1
    
    def test_event_type_enum(self):
        """Test event type enumeration."""
        assert EventType.FILE_OPEN == "file_open"
        assert EventType.CODE_EDIT == "code_edit"
        assert EventType.TERMINAL_COMMAND == "terminal_command"
        assert EventType.THOUGHT == "thought"
        
        # All event types should be strings
        for event_type in EventType:
            assert isinstance(event_type.value, str)
    
    def test_trace_status_enum(self):
        """Test trace status enumeration."""
        assert TraceStatus.IN_PROGRESS == "in_progress"
        assert TraceStatus.SUBMITTED == "submitted"
        assert TraceStatus.VALIDATING == "validating"
        assert TraceStatus.VALIDATED == "validated"
        assert TraceStatus.FAILED == "failed"
        
        # All statuses should be strings
        for status in TraceStatus:
            assert isinstance(status.value, str)


class TestValidation:
    """Test data validation and edge cases."""
    
    def test_empty_events_list(self):
        """Test handling of empty events list."""
        submission = TraceSubmission(
            metadata=self._create_test_metadata(),
            events=[],  # Empty events
            final_solution=FinalSolution(
                files_changed=[],
                commit_message="No changes"
            )
        )
        
        assert len(submission.events) == 0
        assert submission.final_solution.commit_message == "No changes"
    
    def test_optional_fields(self):
        """Test optional fields in models."""
        repo = RepositoryInfo(
            url="https://github.com/test/repo",
            branch="main",
            commit_hash="abc123",
            language="python",
            size_loc=None  # Optional field
        )
        
        assert repo.size_loc is None
        
        session = SessionInfo(
            start_time=datetime.utcnow(),
            environment="vscode",
            os="linux",
            end_time=None,  # Optional field
            duration_minutes=None  # Optional field
        )
        
        assert session.end_time is None
        assert session.duration_minutes is None
    
    def test_json_serialization(self):
        """Test JSON serialization of models."""
        event = TelemetryEvent(
            type=EventType.THOUGHT,
            data={
                "content": "Test thought",
                "confidence": 0.95,
                "tags": ["debugging", "analysis"]
            }
        )
        
        # Convert to dict
        event_dict = event.model_dump()
        
        assert "id" in event_dict
        assert "timestamp" in event_dict
        assert event_dict["type"] == "thought"
        assert event_dict["data"]["confidence"] == 0.95
        
        # Convert to JSON string
        event_json = event.model_dump_json()
        assert isinstance(event_json, str)
        assert "thought" in event_json
    
    def _create_test_metadata(self) -> TraceMetadata:
        """Helper to create test metadata."""
        return TraceMetadata(
            developer_id="test-dev",
            repository=RepositoryInfo(
                url="https://github.com/test/repo",
                branch="main",
                commit_hash="test123",
                language="python"
            ),
            issue=IssueInfo(
                id="TEST-1",
                title="Test Issue",
                description="Test",
                created_at=datetime.utcnow()
            ),
            session=SessionInfo(
                start_time=datetime.utcnow(),
                environment="test",
                os="linux"
            )
        )


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
