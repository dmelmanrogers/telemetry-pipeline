"""Celery worker for QA pipeline processing."""

import os
import json
import structlog
from datetime import datetime
from celery import Celery
from sqlalchemy.orm import Session as DBSession

from shared.database import get_db_session
from shared.models import Trace, TraceStatus, QAResults
from qa.test_runner import DockerTestRunner
from qa.llm_judge import LLMJudge

# Configure logging
logger = structlog.get_logger()

# Initialize Celery
app = Celery(
    "qa",
    broker=os.getenv("REDIS_URL", "redis://redis:6379/0"),
    backend=os.getenv("REDIS_URL", "redis://redis:6379/0")
)

# Configure Celery
app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=600,  # 10 minutes max per task
    task_soft_time_limit=540,  # 9 minutes soft limit
)


@app.task(name="qa.worker.process_trace")
def process_trace(trace_id: str) -> dict:
    """Process a trace through the QA pipeline."""
    logger.info("Starting QA pipeline", trace_id=trace_id)
    
    try:
        with get_db_session() as db:
            # Get trace from database
            trace = db.query(Trace).filter(Trace.id == trace_id).first()
            
            if not trace:
                logger.error("Trace not found", trace_id=trace_id)
                return {"error": f"Trace {trace_id} not found"}
            
            # Update status to validating
            trace.status = TraceStatus.VALIDATING.value
            db.commit()
            
            # Initialize QA results
            qa_results = {
                "tests": None,
                "llm_evaluation": None,
                "validation_status": "in_progress"
            }
            
            # Run test validation if repository info is available
            test_results = None
            if trace.trace_metadata.get("repository"):
                try:
                    logger.info("Running test validation", trace_id=trace_id)
                    test_runner = DockerTestRunner()
                    test_results = test_runner.run_tests(
                        repository_url=trace.trace_metadata["repository"]["url"],
                        commit_hash=trace.trace_metadata["repository"]["commit_hash"],
                        file_changes=trace.final_solution.get("files_changed", [])
                    )
                    qa_results["tests"] = test_results
                    logger.info("Test validation completed", trace_id=trace_id, results=test_results)
                except Exception as e:
                    logger.error("Test validation failed", trace_id=trace_id, error=str(e))
                    qa_results["tests"] = {
                        "passed": False,
                        "total": 0,
                        "failed": 0,
                        "execution_time_ms": 0,
                        "error": str(e)
                    }
            
            # Run LLM evaluation
            try:
                logger.info("Running LLM evaluation", trace_id=trace_id)
                llm_judge = LLMJudge()
                llm_evaluation = llm_judge.evaluate_trace(
                    events=trace.events,
                    final_solution=trace.final_solution,
                    metadata=trace.trace_metadata
                )
                qa_results["llm_evaluation"] = llm_evaluation
                logger.info("LLM evaluation completed", trace_id=trace_id, evaluation=llm_evaluation)
            except Exception as e:
                logger.error("LLM evaluation failed", trace_id=trace_id, error=str(e))
                qa_results["llm_evaluation"] = {
                    "model": "error",
                    "evaluated_at": datetime.utcnow().isoformat(),
                    "scores": {
                        "reasoning_clarity": 0,
                        "solution_efficiency": 0,
                        "code_quality": 0,
                        "debugging_methodology": 0
                    },
                    "feedback": f"Evaluation failed: {str(e)}",
                    "overall_score": 0
                }
            
            # Determine validation status
            tests_passed = qa_results.get("tests", {}).get("passed", True) if qa_results.get("tests") else True
            llm_score = qa_results.get("llm_evaluation", {}).get("overall_score", 0) if qa_results.get("llm_evaluation") else 0
            
            if tests_passed and llm_score >= 3.0:
                qa_results["validation_status"] = "approved"
            elif tests_passed and llm_score >= 2.0:
                qa_results["validation_status"] = "needs_review"
            else:
                qa_results["validation_status"] = "rejected"
            
            # Update trace with QA results
            trace.qa_results = qa_results
            trace.status = TraceStatus.VALIDATED.value
            db.commit()
            
            logger.info(
                "QA pipeline completed",
                trace_id=trace_id,
                validation_status=qa_results["validation_status"]
            )
            
            return {
                "trace_id": trace_id,
                "status": "completed",
                "validation_status": qa_results["validation_status"]
            }
            
    except Exception as e:
        logger.error("QA pipeline failed", trace_id=trace_id, error=str(e), exc_info=e)
        
        # Update trace status to failed
        try:
            with get_db_session() as db:
                trace = db.query(Trace).filter(Trace.id == trace_id).first()
                if trace:
                    trace.status = TraceStatus.FAILED.value
                    trace.qa_results = {
                        "validation_status": "failed",
                        "error": str(e)
                    }
                    db.commit()
        except Exception as update_error:
            logger.error("Failed to update trace status", trace_id=trace_id, error=str(update_error))
        
        return {
            "trace_id": trace_id,
            "status": "failed",
            "error": str(e)
        }


@app.task(name="qa.worker.health_check")
def health_check():
    """Health check task for monitoring."""
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat()
    }
