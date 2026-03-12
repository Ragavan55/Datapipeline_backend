import enum
from sqlalchemy import Column, String, Integer, DateTime, Enum, ForeignKey, JSON, Text, func, Boolean, Float
from sqlalchemy.orm import relationship
from app.db.base import Base
from app.models.models import gen_uuid


class DatasetVersion(Base):
    """Track dataset versions for rollback capability"""
    __tablename__ = "dataset_versions"
    id = Column(String, primary_key=True, default=gen_uuid)
    dataset_id = Column(String, ForeignKey("datasets.id"), nullable=False)
    version_number = Column(Integer, nullable=False)
    snapshot_data = Column(JSON, nullable=True)  # Full data snapshot
    description = Column(Text, nullable=True)
    created_by = Column(String, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    row_count = Column(Integer, nullable=True)
    is_active = Column(Boolean, default=False)


class ValidationRule(Base):
    """Custom validation rules for data quality"""
    __tablename__ = "validation_rules"
    id = Column(String, primary_key=True, default=gen_uuid)
    dataset_id = Column(String, ForeignKey("datasets.id"), nullable=True)
    name = Column(String, nullable=False)
    rule_type = Column(String, nullable=False)  # regex, range, enum, unique, required
    column_name = Column(String, nullable=True)
    parameters = Column(JSON, nullable=True)
    is_active = Column(Boolean, default=True)
    severity = Column(String, default="error")  # error, warning, info
    created_at = Column(DateTime, server_default=func.now())


class Notification(Base):
    """Notification system for alerts"""
    __tablename__ = "notifications"
    id = Column(String, primary_key=True, default=gen_uuid)
    user_id = Column(String, ForeignKey("users.id"), nullable=True)
    type = Column(String, nullable=False)  # email, slack, webhook
    priority = Column(String, default="normal")  # low, normal, high, critical
    title = Column(String, nullable=False)
    message = Column(Text, nullable=False)
    status = Column(String, default="pending")  # pending, sent, failed
    meta_data = Column(JSON, nullable=True)  # Renamed from metadata (SQLAlchemy reserved word)
    created_at = Column(DateTime, server_default=func.now())
    sent_at = Column(DateTime, nullable=True)


class DataLineage(Base):
    """Track data lineage and transformations"""
    __tablename__ = "data_lineage"
    id = Column(String, primary_key=True, default=gen_uuid)
    source_dataset_id = Column(String, ForeignKey("datasets.id"), nullable=True)
    target_dataset_id = Column(String, ForeignKey("datasets.id"), nullable=True)
    transformation_type = Column(String, nullable=False)
    transformation_details = Column(JSON, nullable=True)
    created_at = Column(DateTime, server_default=func.now())


class ScheduledJob(Base):
    """Scheduled and recurring jobs"""
    __tablename__ = "scheduled_jobs"
    id = Column(String, primary_key=True, default=gen_uuid)
    name = Column(String, nullable=False)
    job_type = Column(String, nullable=False)  # ingestion, profiling, quality_check
    schedule = Column(String, nullable=False)  # cron expression
    dataset_id = Column(String, ForeignKey("datasets.id"), nullable=True)
    parameters = Column(JSON, nullable=True)
    is_active = Column(Boolean, default=True)
    last_run = Column(DateTime, nullable=True)
    next_run = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now())


class QualityScore(Base):
    """Overall quality scores for datasets"""
    __tablename__ = "quality_scores"
    id = Column(String, primary_key=True, default=gen_uuid)
    dataset_id = Column(String, ForeignKey("datasets.id"), nullable=False)
    overall_score = Column(Float, nullable=True)  # 0-100
    completeness_score = Column(Float, nullable=True)
    accuracy_score = Column(Float, nullable=True)
    consistency_score = Column(Float, nullable=True)
    validity_score = Column(Float, nullable=True)
    details = Column(JSON, nullable=True)
    generated_at = Column(DateTime, server_default=func.now())


class ExportJob(Base):
    """Track export/download jobs"""
    __tablename__ = "export_jobs"
    id = Column(String, primary_key=True, default=gen_uuid)
    dataset_id = Column(String, ForeignKey("datasets.id"), nullable=False)
    export_format = Column(String, nullable=False)  # csv, excel, json, parquet
    file_path = Column(String, nullable=True)
    status = Column(String, default="pending")
    created_by = Column(String, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    completed_at = Column(DateTime, nullable=True)


class TemporaryAPIKey(Base):
    """Temporary API keys for dataset access (24-hour validity)"""
    __tablename__ = "temporary_api_keys"
    id = Column(String, primary_key=True, default=gen_uuid)
    api_key = Column(String, unique=True, nullable=False, index=True)
    dataset_id = Column(String, ForeignKey("datasets.id"), nullable=False)
    name = Column(String, nullable=True)  # User-friendly name
    description = Column(Text, nullable=True)
    
    # Access configuration
    allowed_columns = Column(JSON, nullable=True)  # Specific columns allowed
    filters = Column(JSON, nullable=True)  # Pre-defined filters
    row_limit = Column(Integer, nullable=True)  # Maximum rows
    
    # Rate limiting
    max_requests = Column(Integer, default=1000)
    request_count = Column(Integer, default=0)
    
    # Validity
    created_at = Column(DateTime, server_default=func.now())
    expires_at = Column(DateTime, nullable=False)
    is_active = Column(Boolean, default=True)
    
    # Tracking
    last_used_at = Column(DateTime, nullable=True)
    created_by = Column(String, nullable=True)
