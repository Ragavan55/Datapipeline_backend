from typing import Optional, Dict, Any
from pydantic import BaseModel, Field
from datetime import datetime


class DatasetVersionCreate(BaseModel):
    description: Optional[str] = None
    created_by: Optional[str] = None


class DatasetVersionRead(BaseModel):
    id: str
    dataset_id: str
    version_number: int
    description: Optional[str]
    created_by: Optional[str]
    row_count: Optional[int]
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True


class ValidationRuleCreate(BaseModel):
    name: str
    rule_type: str
    column_name: Optional[str] = None
    parameters: Optional[Dict[str, Any]] = None
    severity: str = "error"


class ExportRequest(BaseModel):
    format: str = Field(..., description="csv, excel, json, or parquet")
    columns: Optional[list[str]] = Field(None, description="Columns to include (None = all)")
    row_selection: Optional[str] = Field(None, description="Row selection: empty=all, '1,3,5'=specific rows, '1-5'=range, '1-5,8-10'=multiple ranges")
    filters: Optional[Dict[str, Any]] = None


class NotificationCreate(BaseModel):
    user_id: str
    type: str
    title: str
    message: str
    severity: str = "info"
    related_entity_id: Optional[str] = None
    meta_data: Optional[Dict[str, Any]] = None


class NotificationResponse(BaseModel):
    id: str
    user_id: str
    type: str
    title: str
    message: str
    severity: str
    related_entity_id: Optional[str]
    meta_data: Optional[Dict[str, Any]]
    is_read: bool
    read_at: Optional[datetime]
    created_at: datetime

    class Config:
        from_attributes = True


class QualityScoreRead(BaseModel):
    id: str
    dataset_id: str
    overall_score: Optional[float]
    completeness_score: Optional[float]
    accuracy_score: Optional[float]
    consistency_score: Optional[float]
    validity_score: Optional[float]
    generated_at: datetime

    class Config:
        from_attributes = True


class PaginationParams(BaseModel):
    skip: int = Field(0, ge=0)
    limit: int = Field(100, ge=1, le=1000)


class TransformationRequest(BaseModel):
    transformation_type: str
    column_name: Optional[str] = None
    parameters: Optional[Dict[str, Any]] = None


class ScheduledJobCreate(BaseModel):
    name: Optional[str] = None
    job_type: str
    cron_expression: str
    config: Dict[str, Any]
    user_id: str


class ScheduledJobUpdate(BaseModel):
    cron_expression: Optional[str] = None
    config: Optional[Dict[str, Any]] = None
    is_active: Optional[bool] = None


class ScheduledJobResponse(BaseModel):
    id: str
    name: str
    job_type: str
    cron_expression: str
    config: Dict[str, Any]
    next_run_at: Optional[datetime]
    last_run_at: Optional[datetime]
    run_count: Optional[int]
    is_active: bool
    created_at: datetime
    created_by: str

    class Config:
        from_attributes = True
