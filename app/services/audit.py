from sqlalchemy.orm import Session
from app.models.models import AuditLog, ActorType
from app.utils.idgen import new_id


class AuditService:
    def __init__(self, db: Session):
        self.db = db

    def log(self, action_type: str, actor_type: ActorType, actor_id: str = None, dataset_id: str = None, job_id: str = None, request_id: str = None, details: dict = None):
        log_entry = AuditLog(
            actor_type=actor_type,
            actor_id=actor_id,
            action_type=action_type,
            dataset_id=dataset_id,
            job_id=job_id,
            request_id=request_id,
            details_json=details or {}
        )
        self.db.add(log_entry)
        self.db.commit()
