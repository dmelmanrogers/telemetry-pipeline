"""Sessions API endpoints for incremental event submission."""

import structlog
from datetime import datetime
from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from celery import Celery

from shared.database import get_db
from shared.models import (
    Session as SessionModel, Trace, TraceStatus,
    SessionCreateResponse, EventsSubmission, SessionFinalizeRequest,
    TraceMetadata
)

logger = structlog.get_logger()

# Initialize Celery
celery_app = Celery("qa", broker="redis://redis:6379/0")

router = APIRouter()


@router.post("/sessions", response_model=SessionCreateResponse)
async def create_session(
    metadata: Optional[TraceMetadata] = None,
    db: Session = Depends(get_db)
):
    """Create a new session for incremental event submission."""
    try:
        session_id = str(uuid4())
        trace_id = str(uuid4())
        
        # Create session record
        db_session = SessionModel(
            id=session_id,
            trace_id=trace_id,
            session_metadata=metadata.model_dump() if metadata else None,
            events_buffer=[]
        )
        
        db.add(db_session)
        db.commit()
        
        logger.info("Session created", session_id=session_id, trace_id=trace_id)
        
        return SessionCreateResponse(
            session_id=session_id,
            trace_id=trace_id
        )
        
    except Exception as e:
        logger.error("Error creating session", error=str(e))
        raise HTTPException(status_code=500, detail=f"Error creating session: {str(e)}")


@router.post("/sessions/{session_id}/events")
async def submit_events(
    session_id: str,
    events_data: EventsSubmission,
    db: Session = Depends(get_db)
):
    """Submit events incrementally to a session."""
    try:
        # Get session
        db_session = db.query(SessionModel).filter(SessionModel.id == session_id).first()
        
        if not db_session:
            raise HTTPException(status_code=404, detail=f"Session {session_id} not found")
        
        if db_session.finalized_at:
            raise HTTPException(status_code=400, detail="Session has already been finalized")
        
        # Append events to buffer
        current_events = db_session.events_buffer or []
        new_events = [event.model_dump() for event in events_data.events]
        db_session.events_buffer = current_events + new_events
        
        db.commit()
        
        logger.info(
            "Events added to session",
            session_id=session_id,
            event_count=len(events_data.events),
            total_events=len(db_session.events_buffer)
        )
        
        return {
            "message": f"Added {len(events_data.events)} events to session",
            "total_events": len(db_session.events_buffer)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error submitting events", session_id=session_id, error=str(e))
        raise HTTPException(status_code=500, detail=f"Error submitting events: {str(e)}")


@router.post("/sessions/{session_id}/finalize")
async def finalize_session(
    session_id: str,
    finalize_data: SessionFinalizeRequest,
    db: Session = Depends(get_db)
):
    """Finalize a session and create the complete trace."""
    try:
        # Get session
        db_session = db.query(SessionModel).filter(SessionModel.id == session_id).first()
        
        if not db_session:
            raise HTTPException(status_code=404, detail=f"Session {session_id} not found")
        
        if db_session.finalized_at:
            raise HTTPException(status_code=400, detail="Session has already been finalized")
        
        # Use provided metadata or session metadata
        metadata = finalize_data.metadata.model_dump() if finalize_data.metadata else db_session.session_metadata
        
        if not metadata:
            raise HTTPException(status_code=400, detail="Metadata is required to finalize session")
        
        # Create trace from session data
        trace = Trace(
            id=db_session.trace_id,
            status=TraceStatus.SUBMITTED,
            trace_metadata=metadata,
            events=db_session.events_buffer or [],
            final_solution=finalize_data.final_solution.model_dump()
        )
        
        db.add(trace)
        
        # Mark session as finalized
        db_session.finalized_at = datetime.utcnow()
        
        db.commit()
        
        logger.info(
            "Session finalized",
            session_id=session_id,
            trace_id=str(db_session.trace_id),
            event_count=len(db_session.events_buffer or [])
        )
        
        # Trigger QA pipeline
        celery_app.send_task("qa.worker.process_trace", args=[str(db_session.trace_id)])
        
        return {
            "message": "Session finalized successfully",
            "trace_id": str(db_session.trace_id),
            "event_count": len(db_session.events_buffer or [])
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error finalizing session", session_id=session_id, error=str(e))
        raise HTTPException(status_code=500, detail=f"Error finalizing session: {str(e)}")


@router.get("/sessions/{session_id}")
async def get_session(
    session_id: str,
    db: Session = Depends(get_db)
):
    """Get session information."""
    try:
        # Get session
        db_session = db.query(SessionModel).filter(SessionModel.id == session_id).first()
        
        if not db_session:
            raise HTTPException(status_code=404, detail=f"Session {session_id} not found")
        
        return {
            "session_id": str(db_session.id),
            "trace_id": str(db_session.trace_id),
            "event_count": len(db_session.events_buffer or []),
            "metadata": db_session.session_metadata,
            "created_at": db_session.created_at.isoformat(),
            "finalized_at": db_session.finalized_at.isoformat() if db_session.finalized_at else None,
            "is_finalized": db_session.finalized_at is not None
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error getting session", session_id=session_id, error=str(e))
        raise HTTPException(status_code=500, detail=f"Error getting session: {str(e)}")


@router.delete("/sessions/{session_id}")
async def delete_session(
    session_id: str,
    db: Session = Depends(get_db)
):
    """Delete a session and its buffered events."""
    try:
        # Get session
        db_session = db.query(SessionModel).filter(SessionModel.id == session_id).first()
        
        if not db_session:
            raise HTTPException(status_code=404, detail=f"Session {session_id} not found")
        
        if db_session.finalized_at:
            raise HTTPException(status_code=400, detail="Cannot delete finalized session")
        
        db.delete(db_session)
        db.commit()
        
        logger.info("Session deleted", session_id=session_id)
        
        return {"message": f"Session {session_id} deleted successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error deleting session", session_id=session_id, error=str(e))
        raise HTTPException(status_code=500, detail=f"Error deleting session: {str(e)}")
