from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.models.models import AuditLog
from typing import Optional

router = APIRouter(prefix="/logs", tags=["audit"])


@router.get("/audit")
def list_audit_logs(
    dataset_id: Optional[str] = Query(None),
    action_type: Optional[str] = Query(None),
    limit: int = Query(100),
    db: Session = Depends(get_db)
):
    query = db.query(AuditLog)
    if dataset_id:
        query = query.filter(AuditLog.dataset_id == dataset_id)
    if action_type:
        query = query.filter(AuditLog.action_type == action_type)
    logs = query.order_by(AuditLog.timestamp.desc()).limit(limit).all()
    return [
        {
            "id": log.id,
            "timestamp": str(log.timestamp),
            "actor_type": log.actor_type.value,
            "action_type": log.action_type,
            "dataset_id": log.dataset_id,
            "details": log.details_json
        }
        for log in logs
    ]
