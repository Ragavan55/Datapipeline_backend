from pydantic import BaseModel, Field
from typing import Optional, Dict, Any


class PostgreSQLConnectionConfig(BaseModel):
    host: str
    database: str
    user: str
    password: str
    port: int = 5432
    query: Optional[str] = None
    table: Optional[str] = None


class MySQLConnectionConfig(BaseModel):
    host: str
    database: str
    user: str
    password: str
    port: int = 3306
    query: Optional[str] = None
    table: Optional[str] = None


class SQLiteConnectionConfig(BaseModel):
    database_path: str
    query: Optional[str] = None
    table: Optional[str] = None


class MongoDBConnectionConfig(BaseModel):
    host: str
    database: str
    collection: str
    user: Optional[str] = None
    password: Optional[str] = None
    port: int = 27017
    query: Optional[Dict[str, Any]] = None
    limit: int = 10000


class S3ConnectionConfig(BaseModel):
    bucket: str
    key: str
    aws_access_key_id: Optional[str] = None
    aws_secret_access_key: Optional[str] = None
    region: str = "us-east-1"
    endpoint_url: Optional[str] = None


class RESTAPIConnectionConfig(BaseModel):
    url: str
    method: str = "GET"
    headers: Optional[Dict[str, str]] = None
    params: Optional[Dict[str, Any]] = None
    auth_type: Optional[str] = Field(None, description="'api_key', 'basic', 'bearer', or None")
    api_key: Optional[str] = None
    username: Optional[str] = None
    password: Optional[str] = None
    data_path: Optional[str] = Field(None, description="JSON path to extract data (e.g., 'data.results')")


class GoogleSheetsConnectionConfig(BaseModel):
    spreadsheet_id: str
    sheet_name: str = "Sheet1"
    credentials_json: Optional[Dict[str, Any]] = None
    api_key: Optional[str] = None


class SFTPConnectionConfig(BaseModel):
    host: str
    remote_path: str
    username: str
    password: Optional[str] = None
    private_key_path: Optional[str] = None
    port: int = 22
