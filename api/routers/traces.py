"""Traces API endpoints."""

import json
import structlog
from datetime import datetime
from typing import List, Optional
from uuid import uuid4, UUID

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, Query
from sqlalchemy.orm import Session
from celery import Celery

from shared.database import get_db
from shared.models import (
    Trace, TraceStatus, TraceSubmission, TraceResponse,
    QAResults, TraceMetadata, TelemetryEvent, FinalSolution
)

def serialize_for_db(obj):
    """Convert Pydantic model to JSON-serializable dict."""
    import json
    from datetime import datetime
    
    def json_serial(obj):
        if isinstance(obj, datetime):
            return obj.isoformat()
        raise TypeError(f"Type {type(obj)} not serializable")
    
    # Convert to JSON string with custom serializer, then parse back to dict
    return json.loads(json.dumps(obj, default=json_serial))

logger = structlog.get_logger()

# Initialize Celery
celery_app = Celery("qa", broker="redis://redis:6379/0")

router = APIRouter()


@router.post("/traces", response_model=TraceResponse)
async def submit_trace(
    trace_data: TraceSubmission,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """Submit a complete telemetry trace for processing."""
    try:
        # Create new trace record
        trace_id = uuid4()
        
        # Store trace in database
        db_trace = Trace(
            id=trace_id,
            status=TraceStatus.SUBMITTED.value,  # Use .value for enum
            trace_metadata=serialize_for_db(trace_data.metadata.model_dump()),
            events=serialize_for_db([event.model_dump() for event in trace_data.events]),
            final_solution=serialize_for_db(trace_data.final_solution.model_dump()) if trace_data.final_solution else None
        )
        
        db.add(db_trace)
        db.commit()
        
        logger.info("Trace submitted successfully", trace_id=str(trace_id))
        
        # Trigger QA pipeline asynchronously
        try:
            celery_app.send_task("qa.worker.process_trace", args=[str(trace_id)])
        except Exception as celery_error:
            logger.warning("Failed to queue QA task", trace_id=str(trace_id), error=str(celery_error))
            # Continue anyway - QA can be triggered manually later
        
        # Prepare response
        response = TraceResponse(
            trace_id=str(trace_id),
            metadata=trace_data.metadata,
            events=trace_data.events,
            final_solution=trace_data.final_solution,
            status=TraceStatus.SUBMITTED
        )
        
        return response
        
    except Exception as e:
        db.rollback()
        logger.error("Error submitting trace", error=str(e), exc_info=e)
        raise HTTPException(status_code=500, detail=f"Error submitting trace: {str(e)}")


@router.get("/traces/{trace_id}", response_model=TraceResponse)
async def get_trace(
    trace_id: str,
    db: Session = Depends(get_db)
):
    """Retrieve a specific trace by ID."""
    try:
        # Validate UUID format
        try:
            uuid_obj = UUID(trace_id)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid trace_id format: {trace_id}")
        
        # Query trace from database
        db_trace = db.query(Trace).filter(Trace.id == uuid_obj).first()
        
        if not db_trace:
            raise HTTPException(status_code=404, detail=f"Trace {trace_id} not found")
        
        # Convert to response model
        response = TraceResponse(
            trace_id=str(db_trace.id),
            metadata=TraceMetadata(**db_trace.trace_metadata),
            events=[TelemetryEvent(**event) for event in db_trace.events],
            final_solution=FinalSolution(**db_trace.final_solution) if db_trace.final_solution else None,
            qa_results=QAResults(**db_trace.qa_results) if db_trace.qa_results else None,
            status=TraceStatus(db_trace.status)  # Convert string to enum
        )
        
        return response
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error retrieving trace", trace_id=trace_id, error=str(e))
        raise HTTPException(status_code=500, detail=f"Error retrieving trace: {str(e)}")


@router.get("/traces", response_model=List[TraceResponse])
async def list_traces(
    status: Optional[TraceStatus] = Query(None, description="Filter by status"),
    limit: int = Query(10, ge=1, le=100, description="Maximum number of traces to return"),
    offset: int = Query(0, ge=0, description="Offset for pagination"),
    db: Session = Depends(get_db)
):
    """List traces with optional filtering."""
    try:
        # Build query
        query = db.query(Trace)
        
        if status:
            query = query.filter(Trace.status == status.value)  # Convert enum to string
        
        # Apply pagination
        traces = query.order_by(Trace.created_at.desc()).offset(offset).limit(limit).all()
        
        # Convert to response models
        responses = []
        for trace in traces:
            responses.append(TraceResponse(
                trace_id=str(trace.id),
                metadata=TraceMetadata(**trace.trace_metadata),
                events=[TelemetryEvent(**event) for event in trace.events],
                final_solution=FinalSolution(**trace.final_solution) if trace.final_solution else None,
                qa_results=QAResults(**trace.qa_results) if trace.qa_results else None,
                status=TraceStatus(trace.status)  # Convert string to enum
            ))
        
        return responses
        
    except Exception as e:
        logger.error("Error listing traces", error=str(e))
        raise HTTPException(status_code=500, detail=f"Error listing traces: {str(e)}")


@router.delete("/traces/{trace_id}")
async def delete_trace(
    trace_id: str,
    db: Session = Depends(get_db)
):
    """Delete a specific trace."""
    try:
        # Validate UUID format
        try:
            uuid_obj = UUID(trace_id)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid trace_id format: {trace_id}")
        
        # Find and delete trace
        db_trace = db.query(Trace).filter(Trace.id == uuid_obj).first()
        
        if not db_trace:
            raise HTTPException(status_code=404, detail=f"Trace {trace_id} not found")
        
        db.delete(db_trace)
        db.commit()
        
        logger.info("Trace deleted successfully", trace_id=trace_id)
        
        return {"message": f"Trace {trace_id} deleted successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error("Error deleting trace", trace_id=trace_id, error=str(e))
        raise HTTPException(status_code=500, detail=f"Error deleting trace: {str(e)}")


@router.post("/traces/{trace_id}/reprocess")
async def reprocess_trace(
    trace_id: str,
    db: Session = Depends(get_db)
):
    """Trigger reprocessing of QA pipeline for a trace."""
    try:
        # Validate UUID format
        try:
            uuid_obj = UUID(trace_id)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid trace_id format: {trace_id}")
        
        # Check if trace exists
        db_trace = db.query(Trace).filter(Trace.id == uuid_obj).first()
        
        if not db_trace:
            raise HTTPException(status_code=404, detail=f"Trace {trace_id} not found")
        
        # Update status
        db_trace.status = TraceStatus.VALIDATING.value
        db.commit()
        
        # Trigger QA pipeline
        try:
            celery_app.send_task("qa.worker.process_trace", args=[trace_id])
        except Exception as celery_error:
            logger.warning("Failed to queue QA task", trace_id=trace_id, error=str(celery_error))
            # Continue anyway - can be retried
        
        logger.info("Trace reprocessing triggered", trace_id=trace_id)
        
        return {"message": f"Reprocessing triggered for trace {trace_id}"}
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error("Error reprocessing trace", trace_id=trace_id, error=str(e))
        raise HTTPException(status_code=500, detail=f"Error reprocessing trace: {str(e)}")
