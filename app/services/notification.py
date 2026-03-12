from sqlalchemy.orm import Session
from app.models.extended_models import Notification
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
import uuid
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import requests
import os


class NotificationService:
    """Service for managing and sending notifications"""
    
    def __init__(self, db: Session):
        self.db = db
        self.smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com")
        self.smtp_port = int(os.getenv("SMTP_PORT", "587"))
        self.smtp_user = os.getenv("SMTP_USER")
        self.smtp_password = os.getenv("SMTP_PASSWORD")
        self.slack_webhook_url = os.getenv("SLACK_WEBHOOK_URL")

    def create_notification(
        self,
        user_id: str,
        notification_type: str,
        title: str,
        message: str,
        severity: str = "info",
        related_entity_id: Optional[str] = None,
        meta_data: Optional[Dict[str, Any]] = None
    ) -> Notification:
        """Create a new notification"""
        notification = Notification(
            id=str(uuid.uuid4()),
            user_id=user_id,
            type=notification_type,
            title=title,
            message=message,
            severity=severity,
            related_entity_id=related_entity_id,
            meta_data=meta_data or {},
            is_read=False
        )

        self.db.add(notification)
        self.db.commit()
        self.db.refresh(notification)

        return notification

    def send_email(
        self,
        to_email: str,
        subject: str,
        body: str,
        is_html: bool = False
    ) -> bool:
        """Send email notification"""
        if not self.smtp_user or not self.smtp_password:
            return False

        try:
            msg = MIMEMultipart("alternative")
            msg["From"] = self.smtp_user
            msg["To"] = to_email
            msg["Subject"] = subject

            content_type = "html" if is_html else "plain"
            msg.attach(MIMEText(body, content_type))

            with smtplib.SMTP(self.smtp_host, self.smtp_port) as server:
                server.starttls()
                server.login(self.smtp_user, self.smtp_password)
                server.send_message(msg)

            return True
        except Exception as e:
            print(f"Email sending failed: {str(e)}")
            return False

    def send_slack_notification(
        self,
        message: str,
        channel: Optional[str] = None,
        username: str = "Data Quality Pipeline"
    ) -> bool:
        """Send Slack notification"""
        if not self.slack_webhook_url:
            return False

        try:
            payload = {
                "text": message,
                "username": username
            }
            if channel:
                payload["channel"] = channel

            response = requests.post(
                self.slack_webhook_url,
                json=payload,
                timeout=10
            )

            return response.status_code == 200
        except Exception as e:
            print(f"Slack notification failed: {str(e)}")
            return False

    def send_webhook(
        self,
        webhook_url: str,
        data: Dict[str, Any]
    ) -> bool:
        """Send webhook notification"""
        try:
            response = requests.post(
                webhook_url,
                json=data,
                headers={"Content-Type": "application/json"},
                timeout=10
            )

            return response.status_code in [200, 201, 202]
        except Exception as e:
            print(f"Webhook sending failed: {str(e)}")
            return False

    def notify_quality_issue(
        self,
        user_id: str,
        dataset_name: str,
        issue_count: int,
        severity: str
    ) -> Notification:
        """Create notification for quality issues"""
        title = f"Quality Issues Detected: {dataset_name}"
        message = f"Found {issue_count} {severity} quality issues in dataset {dataset_name}"

        return self.create_notification(
            user_id=user_id,
            notification_type="quality_issue",
            title=title,
            message=message,
            severity=severity,
            meta_data={"dataset_name": dataset_name, "issue_count": issue_count}
        )

    def notify_job_completion(
        self,
        user_id: str,
        job_type: str,
        job_id: str,
        status: str
    ) -> Notification:
        """Create notification for job completion"""
        severity = "info" if status == "completed" else "error"
        title = f"Job {status.title()}: {job_type}"
        message = f"Job {job_id} has {status}"

        return self.create_notification(
            user_id=user_id,
            notification_type="job_status",
            title=title,
            message=message,
            severity=severity,
            related_entity_id=job_id,
            meta_data={"job_type": job_type, "status": status}
        )

    def mark_as_read(self, notification_id: str) -> Optional[Notification]:
        """Mark notification as read"""
        notification = self.db.query(Notification).filter(
            Notification.id == notification_id
        ).first()

        if notification:
            notification.is_read = True
            notification.read_at = datetime.utcnow()
            self.db.commit()
            self.db.refresh(notification)

        return notification

    def mark_all_as_read(self, user_id: str) -> int:
        """Mark all notifications as read for a user"""
        count = self.db.query(Notification).filter(
            Notification.user_id == user_id,
            Notification.is_read == False
        ).update({
            "is_read": True,
            "read_at": datetime.utcnow()
        })

        self.db.commit()
        return count

    def get_user_notifications(
        self,
        user_id: str,
        unread_only: bool = False,
        notification_type: Optional[str] = None,
        limit: int = 50
    ) -> List[Notification]:
        """Get notifications for a user"""
        query = self.db.query(Notification).filter(Notification.user_id == user_id)

        if unread_only:
            query = query.filter(Notification.is_read == False)

        if notification_type:
            query = query.filter(Notification.type == notification_type)

        return query.order_by(Notification.created_at.desc()).limit(limit).all()

    def get_unread_count(self, user_id: str) -> int:
        """Get count of unread notifications"""
        return self.db.query(Notification).filter(
            Notification.user_id == user_id,
            Notification.is_read == False
        ).count()

    def delete_notification(self, notification_id: str) -> bool:
        """Delete a notification"""
        notification = self.db.query(Notification).filter(
            Notification.id == notification_id
        ).first()

        if notification:
            self.db.delete(notification)
            self.db.commit()
            return True

        return False

    def delete_old_notifications(self, days: int = 30) -> int:
        """Delete notifications older than specified days"""
        cutoff_date = datetime.utcnow() - timedelta(days=days)

        count = self.db.query(Notification).filter(
            Notification.created_at < cutoff_date
        ).delete()

        self.db.commit()
        return count
