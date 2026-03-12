from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.models.models import Dataset, QualityIssue, CleaningAction, AuditLog
from typing import Optional
import psutil
import time
from datetime import datetime

router = APIRouter(prefix="/monitoring", tags=["monitoring"])

start_time = time.time()


@router.get("/health")
def health_check():
    """Health check endpoint for load balancers"""
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
        "uptime_seconds": time.time() - start_time
    }


@router.get("/metrics")
def get_metrics(db: Session = Depends(get_db)):
    """Get system metrics and statistics"""
    return {
        "database": {
            "datasets": db.query(Dataset).count(),
            "quality_issues": db.query(QualityIssue).count(),
            "cleaning_actions": db.query(CleaningAction).count(),
            "audit_logs": db.query(AuditLog).count()
        },
        "system": {
            "cpu_percent": psutil.cpu_percent(interval=1),
            "memory_percent": psutil.virtual_memory().percent,
            "disk_percent": psutil.disk_usage('/').percent
        },
        "uptime_seconds": time.time() - start_time
    }


@router.get("/stats")
def get_statistics(db: Session = Depends(get_db)):
    """Get detailed application statistics"""
    from sqlalchemy import func
    from app.models.models import IngestionJob, ProfileReport
    
    return {
        "datasets": {
            "total": db.query(Dataset).count(),
            "avg_row_count": db.query(func.avg(Dataset.row_count)).scalar() or 0,
            "total_rows": db.query(func.sum(Dataset.row_count)).scalar() or 0
        },
        "jobs": {
            "total": db.query(IngestionJob).count(),
            "pending": db.query(IngestionJob).filter(IngestionJob.status == "pending").count(),
            "completed": db.query(IngestionJob).filter(IngestionJob.status == "completed").count(),
            "failed": db.query(IngestionJob).filter(IngestionJob.status == "failed").count()
        },
        "quality": {
            "total_issues": db.query(QualityIssue).count(),
            "critical": db.query(QualityIssue).filter(QualityIssue.severity == "critical").count(),
            "warnings": db.query(QualityIssue).filter(QualityIssue.severity == "warning").count()
        },
        "cleaning": {
            "total_actions": db.query(CleaningAction).count(),
            "profiles_generated": db.query(ProfileReport).count()
        }
    }


@router.get("/ready")
def readiness_check(db: Session = Depends(get_db)):
    """Readiness check for Kubernetes"""
    try:
        # Test database connection
        db.execute("SELECT 1")
        return {"ready": True}
    except Exception as e:
        return {"ready": False, "error": str(e)}


@router.get("/live")
def liveness_check():
    """Liveness check for Kubernetes"""
    return {"alive": True}
