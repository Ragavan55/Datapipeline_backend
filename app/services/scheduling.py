from sqlalchemy.orm import Session
from app.models.extended_models import ScheduledJob
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
import uuid
from croniter import croniter


class SchedulingService:
    """Service for managing scheduled jobs"""
    
    def __init__(self, db: Session):
        self.db = db

    def create_schedule(
        self,
        job_type: str,
        cron_expression: str,
        config: Dict[str, Any],
        user_id: str,
        name: Optional[str] = None
    ) -> ScheduledJob:
        """Create a new scheduled job"""
        # Validate cron expression
        if not croniter.is_valid(cron_expression):
            raise ValueError(f"Invalid cron expression: {cron_expression}")

        # Calculate next run time
        cron = croniter(cron_expression, datetime.utcnow())
        next_run = cron.get_next(datetime)

        schedule = ScheduledJob(
            id=str(uuid.uuid4()),
            name=name or f"{job_type}_schedule",
            job_type=job_type,
            cron_expression=cron_expression,
            config=config,
            next_run_at=next_run,
            created_by=user_id,
            is_active=True
        )

        self.db.add(schedule)
        self.db.commit()
        self.db.refresh(schedule)

        return schedule

    def get_due_jobs(self) -> List[ScheduledJob]:
        """Get all jobs that are due to run"""
        now = datetime.utcnow()
        return self.db.query(ScheduledJob).filter(
            ScheduledJob.is_active == True,
            ScheduledJob.next_run_at <= now
        ).all()

    def mark_job_executed(self, job_id: str) -> ScheduledJob:
        """Mark job as executed and calculate next run time"""
        job = self.db.query(ScheduledJob).filter(ScheduledJob.id == job_id).first()
        if not job:
            raise ValueError(f"Job {job_id} not found")

        # Update last run time
        job.last_run_at = datetime.utcnow()

        # Calculate next run time
        cron = croniter(job.cron_expression, datetime.utcnow())
        job.next_run_at = cron.get_next(datetime)

        # Update run count
        job.run_count = (job.run_count or 0) + 1

        self.db.commit()
        self.db.refresh(job)

        return job

    def activate_schedule(self, job_id: str) -> ScheduledJob:
        """Activate a paused schedule"""
        job = self.db.query(ScheduledJob).filter(ScheduledJob.id == job_id).first()
        if not job:
            raise ValueError(f"Job {job_id} not found")

        job.is_active = True
        
        # Recalculate next run time
        cron = croniter(job.cron_expression, datetime.utcnow())
        job.next_run_at = cron.get_next(datetime)

        self.db.commit()
        self.db.refresh(job)

        return job

    def deactivate_schedule(self, job_id: str) -> ScheduledJob:
        """Deactivate a schedule"""
        job = self.db.query(ScheduledJob).filter(ScheduledJob.id == job_id).first()
        if not job:
            raise ValueError(f"Job {job_id} not found")

        job.is_active = False
        self.db.commit()
        self.db.refresh(job)

        return job

    def delete_schedule(self, job_id: str) -> bool:
        """Delete a scheduled job"""
        job = self.db.query(ScheduledJob).filter(ScheduledJob.id == job_id).first()
        if not job:
            return False

        self.db.delete(job)
        self.db.commit()

        return True

    def update_schedule(
        self,
        job_id: str,
        cron_expression: Optional[str] = None,
        config: Optional[Dict[str, Any]] = None,
        is_active: Optional[bool] = None
    ) -> ScheduledJob:
        """Update scheduled job configuration"""
        job = self.db.query(ScheduledJob).filter(ScheduledJob.id == job_id).first()
        if not job:
            raise ValueError(f"Job {job_id} not found")

        if cron_expression:
            if not croniter.is_valid(cron_expression):
                raise ValueError(f"Invalid cron expression: {cron_expression}")
            job.cron_expression = cron_expression
            
            # Recalculate next run time
            cron = croniter(cron_expression, datetime.utcnow())
            job.next_run_at = cron.get_next(datetime)

        if config is not None:
            job.config = config

        if is_active is not None:
            job.is_active = is_active

        self.db.commit()
        self.db.refresh(job)

        return job

    def list_schedules(
        self,
        user_id: Optional[str] = None,
        job_type: Optional[str] = None,
        is_active: Optional[bool] = None
    ) -> List[ScheduledJob]:
        """List scheduled jobs with optional filtering"""
        query = self.db.query(ScheduledJob)

        if user_id:
            query = query.filter(ScheduledJob.created_by == user_id)
        if job_type:
            query = query.filter(ScheduledJob.job_type == job_type)
        if is_active is not None:
            query = query.filter(ScheduledJob.is_active == is_active)

        return query.order_by(ScheduledJob.next_run_at).all()

    def get_schedule(self, job_id: str) -> Optional[ScheduledJob]:
        """Get a specific scheduled job"""
        return self.db.query(ScheduledJob).filter(ScheduledJob.id == job_id).first()

    def get_schedule_history(self, job_id: str, limit: int = 10) -> Dict[str, Any]:
        """Get execution history for a scheduled job"""
        job = self.db.query(ScheduledJob).filter(ScheduledJob.id == job_id).first()
        if not job:
            raise ValueError(f"Job {job_id} not found")

        return {
            "job_id": job.id,
            "name": job.name,
            "run_count": job.run_count or 0,
            "last_run_at": job.last_run_at.isoformat() if job.last_run_at else None,
            "next_run_at": job.next_run_at.isoformat() if job.next_run_at else None,
            "average_interval": self._calculate_avg_interval(job.cron_expression)
        }

    def _calculate_avg_interval(self, cron_expression: str) -> str:
        """Calculate average interval between runs"""
        cron = croniter(cron_expression, datetime.utcnow())
        runs = [cron.get_next(datetime) for _ in range(5)]
        
        if len(runs) < 2:
            return "unknown"

        intervals = [(runs[i] - runs[i-1]).total_seconds() for i in range(1, len(runs))]
        avg_seconds = sum(intervals) / len(intervals)

        if avg_seconds < 60:
            return f"{avg_seconds:.0f} seconds"
        elif avg_seconds < 3600:
            return f"{avg_seconds/60:.0f} minutes"
        elif avg_seconds < 86400:
            return f"{avg_seconds/3600:.0f} hours"
        else:
            return f"{avg_seconds/86400:.0f} days"
