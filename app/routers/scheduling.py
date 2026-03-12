from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.schemas.extended_schemas import (
    ScheduledJobCreate, ScheduledJobUpdate, ScheduledJobResponse,
    NotificationCreate, NotificationResponse
)
from app.services.scheduling import SchedulingService
from app.services.notification import NotificationService
from typing import List, Optional

router = APIRouter()


# Scheduling endpoints
@router.post("/schedules", response_model=ScheduledJobResponse)
def create_schedule(
    schedule: ScheduledJobCreate,
    db: Session = Depends(get_db)
):
    """Create a new scheduled job"""
    service = SchedulingService(db)
    return service.create_schedule(
        job_type=schedule.job_type,
        cron_expression=schedule.cron_expression,
        config=schedule.config,
        user_id=schedule.user_id,
        name=schedule.name
    )


@router.get("/schedules", response_model=List[ScheduledJobResponse])
def list_schedules(
    user_id: Optional[str] = None,
    job_type: Optional[str] = None,
    is_active: Optional[bool] = None,
    db: Session = Depends(get_db)
):
    """List scheduled jobs with optional filtering"""
    service = SchedulingService(db)
    return service.list_schedules(user_id=user_id, job_type=job_type, is_active=is_active)


@router.get("/schedules/{schedule_id}", response_model=ScheduledJobResponse)
def get_schedule(
    schedule_id: str,
    db: Session = Depends(get_db)
):
    """Get a specific scheduled job"""
    service = SchedulingService(db)
    schedule = service.get_schedule(schedule_id)
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found")
    return schedule


@router.put("/schedules/{schedule_id}", response_model=ScheduledJobResponse)
def update_schedule(
    schedule_id: str,
    update: ScheduledJobUpdate,
    db: Session = Depends(get_db)
):
    """Update scheduled job configuration"""
    service = SchedulingService(db)
    return service.update_schedule(
        job_id=schedule_id,
        cron_expression=update.cron_expression,
        config=update.config,
        is_active=update.is_active
    )


@router.post("/schedules/{schedule_id}/activate", response_model=ScheduledJobResponse)
def activate_schedule(
    schedule_id: str,
    db: Session = Depends(get_db)
):
    """Activate a paused schedule"""
    service = SchedulingService(db)
    return service.activate_schedule(schedule_id)


@router.post("/schedules/{schedule_id}/deactivate", response_model=ScheduledJobResponse)
def deactivate_schedule(
    schedule_id: str,
    db: Session = Depends(get_db)
):
    """Deactivate a schedule"""
    service = SchedulingService(db)
    return service.deactivate_schedule(schedule_id)


@router.delete("/schedules/{schedule_id}")
def delete_schedule(
    schedule_id: str,
    db: Session = Depends(get_db)
):
    """Delete a scheduled job"""
    service = SchedulingService(db)
    success = service.delete_schedule(schedule_id)
    if not success:
        raise HTTPException(status_code=404, detail="Schedule not found")
    return {"message": "Schedule deleted successfully"}


@router.get("/schedules/{schedule_id}/history")
def get_schedule_history(
    schedule_id: str,
    db: Session = Depends(get_db)
):
    """Get execution history for a scheduled job"""
    service = SchedulingService(db)
    return service.get_schedule_history(schedule_id)


# Notification endpoints
@router.post("/notifications", response_model=NotificationResponse)
def create_notification(
    notification: NotificationCreate,
    db: Session = Depends(get_db)
):
    """Create a new notification"""
    service = NotificationService(db)
    return service.create_notification(
        user_id=notification.user_id,
        notification_type=notification.type,
        title=notification.title,
        message=notification.message,
        severity=notification.severity,
        related_entity_id=notification.related_entity_id,
        meta_data=notification.meta_data
    )


@router.get("/notifications", response_model=List[NotificationResponse])
def get_notifications(
    user_id: str,
    unread_only: bool = False,
    notification_type: Optional[str] = None,
    limit: int = 50,
    db: Session = Depends(get_db)
):
    """Get notifications for a user"""
    service = NotificationService(db)
    return service.get_user_notifications(
        user_id=user_id,
        unread_only=unread_only,
        notification_type=notification_type,
        limit=limit
    )


@router.get("/notifications/unread-count")
def get_unread_count(
    user_id: str,
    db: Session = Depends(get_db)
):
    """Get count of unread notifications"""
    service = NotificationService(db)
    return {"count": service.get_unread_count(user_id)}


@router.post("/notifications/{notification_id}/read", response_model=NotificationResponse)
def mark_notification_read(
    notification_id: str,
    db: Session = Depends(get_db)
):
    """Mark notification as read"""
    service = NotificationService(db)
    notification = service.mark_as_read(notification_id)
    if not notification:
        raise HTTPException(status_code=404, detail="Notification not found")
    return notification


@router.post("/notifications/mark-all-read")
def mark_all_notifications_read(
    user_id: str,
    db: Session = Depends(get_db)
):
    """Mark all notifications as read for a user"""
    service = NotificationService(db)
    count = service.mark_all_as_read(user_id)
    return {"message": f"Marked {count} notifications as read"}


@router.delete("/notifications/{notification_id}")
def delete_notification(
    notification_id: str,
    db: Session = Depends(get_db)
):
    """Delete a notification"""
    service = NotificationService(db)
    success = service.delete_notification(notification_id)
    if not success:
        raise HTTPException(status_code=404, detail="Notification not found")
    return {"message": "Notification deleted successfully"}


@router.post("/notifications/send-email")
def send_email_notification(
    to_email: str,
    subject: str,
    body: str,
    is_html: bool = False,
    db: Session = Depends(get_db)
):
    """Send email notification"""
    service = NotificationService(db)
    success = service.send_email(to_email, subject, body, is_html)
    if not success:
        raise HTTPException(status_code=500, detail="Failed to send email")
    return {"message": "Email sent successfully"}


@router.post("/notifications/send-slack")
def send_slack_notification(
    message: str,
    channel: Optional[str] = None,
    username: str = "Data Quality Pipeline",
    db: Session = Depends(get_db)
):
    """Send Slack notification"""
    service = NotificationService(db)
    success = service.send_slack_notification(message, channel, username)
    if not success:
        raise HTTPException(status_code=500, detail="Failed to send Slack notification")
    return {"message": "Slack notification sent successfully"}
