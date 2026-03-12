from typing import Optional, List, Any, Dict
from pydantic import BaseModel, Field, field_serializer
from enum import Enum
from datetime import datetime


class DatasetCreate(BaseModel):
    name: str
    description: Optional[str] = None
    source_type: str
    original_format: Optional[str] = None


class DatasetRead(BaseModel):
    id: str
    name: str
    description: Optional[str]
    source_type: str
    original_format: Optional[str]
    row_count: Optional[int]
    column_count: Optional[int]
    schema_json: Optional[Dict[str, Any]] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    @field_serializer('created_at', 'updated_at')
    def serialize_datetime(self, dt: Optional[datetime], _info):
        if dt is None:
            return None
        return dt.isoformat()

    class Config:
        from_attributes = True


class IngestPayload(BaseModel):
    source_type: str
    format: Optional[str] = None
    connection: Optional[Dict[str, Any]] = None


class JobRead(BaseModel):
    id: str
    dataset_id: str
    status: str

    class Config:
        from_attributes = True


class ProfileReportRead(BaseModel):
    id: str
    dataset_id: str
    summary_stats_json: Optional[Dict[str, Any]]
    generated_at: Optional[datetime]

    @field_serializer('generated_at')
    def serialize_datetime(self, dt: Optional[datetime], _info):
        if dt is None:
            return None
        return dt.isoformat()

    class Config:
        from_attributes = True


class QualityIssueRead(BaseModel):
    id: str
    dataset_id: str
    issue_type: str
    column_name: Optional[str]
    row_identifier: Optional[str]
    severity: Optional[str]
    details_json: Optional[Dict[str, Any]]

    class Config:
        from_attributes = True


class CleaningRuleCreate(BaseModel):
    name: str
    rule_type: str
    rule_definition_json: Dict[str, Any]
    description: Optional[str] = None


class ChatSessionCreate(BaseModel):
    user_id: str
    dataset_id: Optional[str] = None


class ChatMessageCreate(BaseModel):
    sender: str
    message_text: str
