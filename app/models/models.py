import enum
import uuid
from sqlalchemy import Column, String, Integer, DateTime, Enum, ForeignKey, JSON, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from app.db.base import Base


def gen_uuid():
    return str(uuid.uuid4())


class ActorType(str, enum.Enum):
    user = "user"
    system = "system"


class JobStatus(str, enum.Enum):
    pending = "pending"
    running = "running"
    completed = "completed"
    failed = "failed"


class User(Base):
    __tablename__ = "users"
    id = Column(String, primary_key=True, default=gen_uuid)
    name = Column(String, nullable=True)
    email = Column(String, unique=True, nullable=True)
    api_key = Column(String, unique=True, nullable=False)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class Dataset(Base):
    __tablename__ = "datasets"
    id = Column(String, primary_key=True, default=gen_uuid)
    name = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    source_type = Column(String, nullable=False)
    original_format = Column(String, nullable=True)
    row_count = Column(Integer, nullable=True)
    column_count = Column(Integer, nullable=True)
    schema_json = Column(JSON, nullable=True)
    language_info = Column(JSON, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    sources = relationship("DataSource", back_populates="dataset")
    rows = relationship("DataRow", back_populates="dataset")


class DataSource(Base):
    __tablename__ = "data_sources"
    id = Column(String, primary_key=True, default=gen_uuid)
    dataset_id = Column(String, ForeignKey("datasets.id"), nullable=False)
    type = Column(String, nullable=False)
    connection_details = Column(JSON, nullable=True)
    last_fetched_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    dataset = relationship("Dataset", back_populates="sources")


class IngestionJob(Base):
    __tablename__ = "ingestion_jobs"
    id = Column(String, primary_key=True, default=gen_uuid)
    dataset_id = Column(String, ForeignKey("datasets.id"), nullable=False)
    status = Column(Enum(JobStatus), default=JobStatus.pending)
    start_time = Column(DateTime, nullable=True)
    end_time = Column(DateTime, nullable=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    dataset = relationship("Dataset")


class ProfileReport(Base):
    __tablename__ = "profile_reports"
    id = Column(String, primary_key=True, default=gen_uuid)
    dataset_id = Column(String, ForeignKey("datasets.id"), nullable=False)
    summary_stats_json = Column(JSON, nullable=True)
    generated_at = Column(DateTime, server_default=func.now())

    dataset = relationship("Dataset")


class QualityIssue(Base):
    __tablename__ = "quality_issues"
    id = Column(String, primary_key=True, default=gen_uuid)
    dataset_id = Column(String, ForeignKey("datasets.id"), nullable=False)
    issue_type = Column(String, nullable=False)
    column_name = Column(String, nullable=True)
    row_identifier = Column(String, nullable=True)
    severity = Column(String, nullable=True)
    details_json = Column(JSON, nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    dataset = relationship("Dataset")


class CleaningRule(Base):
    __tablename__ = "cleaning_rules"
    id = Column(String, primary_key=True, default=gen_uuid)
    dataset_id = Column(String, ForeignKey("datasets.id"), nullable=True)
    name = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    rule_type = Column(String, nullable=False)
    rule_definition_json = Column(JSON, nullable=True)
    created_by_user_id = Column(String, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    dataset = relationship("Dataset")


class CleaningAction(Base):
    __tablename__ = "cleaning_actions"
    id = Column(String, primary_key=True, default=gen_uuid)
    dataset_id = Column(String, ForeignKey("datasets.id"), nullable=False)
    rule_id = Column(String, ForeignKey("cleaning_rules.id"), nullable=True)
    issue_id = Column(String, ForeignKey("quality_issues.id"), nullable=True)
    action_type = Column(String, nullable=False)
    before_value = Column(JSON, nullable=True)
    after_value = Column(JSON, nullable=True)
    row_identifier = Column(String, nullable=True)
    column_name = Column(String, nullable=True)
    executed_at = Column(DateTime, server_default=func.now())
    executed_by_user_id = Column(String, ForeignKey("users.id"), nullable=True)

    dataset = relationship("Dataset")


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id = Column(String, primary_key=True, default=gen_uuid)
    timestamp = Column(DateTime, server_default=func.now())
    actor_type = Column(Enum(ActorType), nullable=False)
    actor_id = Column(String, nullable=True)
    action_type = Column(String, nullable=False)
    dataset_id = Column(String, ForeignKey("datasets.id"), nullable=True)
    job_id = Column(String, ForeignKey("ingestion_jobs.id"), nullable=True)
    request_id = Column(String, nullable=True)
    details_json = Column(JSON, nullable=True)


class ChatSession(Base):
    __tablename__ = "chat_sessions"
    id = Column(String, primary_key=True, default=gen_uuid)
    user_id = Column(String, ForeignKey("users.id"), nullable=False)
    dataset_id = Column(String, ForeignKey("datasets.id"), nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    id = Column(String, primary_key=True, default=gen_uuid)
    session_id = Column(String, ForeignKey("chat_sessions.id"), nullable=False)
    sender = Column(String, nullable=False)
    message_text = Column(Text, nullable=False)
    created_at = Column(DateTime, server_default=func.now())


class DataRow(Base):
    __tablename__ = "data_rows"
    id = Column(String, primary_key=True, default=gen_uuid)
    dataset_id = Column(String, ForeignKey("datasets.id"), nullable=False)
    row_index = Column(Integer, nullable=True)
    parent_data = Column(JSON, nullable=True)  # Original/baseline data
    data = Column(JSON, nullable=True)  # Working/modified data (child)

    dataset = relationship("Dataset", back_populates="rows")
