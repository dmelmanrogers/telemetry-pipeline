"""Shared database models and schemas."""

from datetime import datetime
from enum import Enum
from typing import List, Dict, Any, Optional
from uuid import uuid4

from sqlalchemy import Column, String, JSON, DateTime, Float, Boolean, Integer, Text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.dialects.postgresql import UUID
from pydantic import BaseModel, Field, validator

Base = declarative_base()


class EventType(str, Enum):
    """Types of telemetry events."""
    FILE_OPEN = "file_open"
    FILE_CLOSE = "file_close"
    CODE_EDIT = "code_edit"
    TERMINAL_COMMAND = "terminal_command"
    THOUGHT = "thought"
    SEARCH = "search"
    NAVIGATION = "navigation"
    DEBUGGING = "debugging"


class TraceStatus(str, Enum):
    """Status of a telemetry trace."""
    IN_PROGRESS = "in_progress"
    SUBMITTED = "submitted"
    VALIDATING = "validating"
    VALIDATED = "validated"
    FAILED = "failed"


# SQLAlchemy Models
class Trace(Base):
    """Database model for telemetry traces."""
    __tablename__ = "traces"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    status = Column(String, default=TraceStatus.IN_PROGRESS)
    trace_metadata = Column("metadata", JSON, nullable=False)
    events = Column(JSON, default=list)
    final_solution = Column(JSON, nullable=True)
    qa_results = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class Session(Base):
    """Database model for incremental submission sessions."""
    __tablename__ = "sessions"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    trace_id = Column(UUID(as_uuid=True), nullable=True)
    events_buffer = Column(JSON, default=list)
    session_metadata = Column("metadata", JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    finalized_at = Column(DateTime, nullable=True)


# Pydantic Schemas
class RepositoryInfo(BaseModel):
    """Repository information schema."""
    url: str
    branch: str = "main"
    commit_hash: str
    language: str
    size_loc: Optional[int] = None


class IssueInfo(BaseModel):
    """Issue/bug information schema."""
    id: str
    title: str
    description: str
    labels: List[str] = []
    created_at: datetime


class SessionInfo(BaseModel):
    """Developer session information schema."""
    start_time: datetime
    end_time: Optional[datetime] = None
    duration_minutes: Optional[int] = None
    environment: str
    os: str


class TraceMetadata(BaseModel):
    """Metadata for a telemetry trace."""
    developer_id: str
    repository: RepositoryInfo
    issue: IssueInfo
    session: SessionInfo


class EventData(BaseModel):
    """Base event data schema."""
    class Config:
        extra = "allow"  # Allow additional fields


class TelemetryEvent(BaseModel):
    """Individual telemetry event schema."""
    id: str = Field(default_factory=lambda: f"evt-{uuid4().hex[:8]}")
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    type: EventType
    data: Dict[str, Any]


class FileChange(BaseModel):
    """File change information schema."""
    path: str
    additions: int
    deletions: int
    diff: Optional[str] = None


class FinalSolution(BaseModel):
    """Final solution information schema."""
    files_changed: List[FileChange]
    commit_message: str
    pull_request_url: Optional[str] = None


class TestResults(BaseModel):
    """Test execution results schema."""
    passed: bool
    total: int
    failed: int
    coverage_change: Optional[str] = None
    execution_time_ms: int


class LLMScores(BaseModel):
    """LLM evaluation scores schema."""
    reasoning_clarity: float = Field(ge=0, le=5)
    solution_efficiency: float = Field(ge=0, le=5)
    code_quality: float = Field(ge=0, le=5)
    debugging_methodology: float = Field(ge=0, le=5)


class LLMEvaluation(BaseModel):
    """LLM evaluation results schema."""
    model: str
    evaluated_at: datetime = Field(default_factory=datetime.utcnow)
    scores: LLMScores
    feedback: str
    overall_score: float = Field(ge=0, le=5)


class QAResults(BaseModel):
    """Quality assurance results schema."""
    tests: Optional[TestResults] = None
    llm_evaluation: Optional[LLMEvaluation] = None
    validation_status: str = "pending"


class TraceSubmission(BaseModel):
    """Complete trace submission schema."""
    metadata: TraceMetadata
    events: List[TelemetryEvent]
    final_solution: FinalSolution


class TraceResponse(BaseModel):
    """Trace response schema."""
    trace_id: str
    version: str = "1.0.0"
    metadata: TraceMetadata
    events: List[TelemetryEvent]
    final_solution: Optional[FinalSolution] = None
    qa_results: Optional[QAResults] = None
    status: TraceStatus


class SessionCreateResponse(BaseModel):
    """Session creation response schema."""
    session_id: str
    trace_id: str


class EventsSubmission(BaseModel):
    """Incremental events submission schema."""
    events: List[TelemetryEvent]


class SessionFinalizeRequest(BaseModel):
    """Session finalization request schema."""
    metadata: Optional[TraceMetadata] = None
    final_solution: FinalSolution
