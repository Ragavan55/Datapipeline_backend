from fastapi import APIRouter, Depends, UploadFile, File, BackgroundTasks, HTTPException
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.services.ingestion import DataIngestionService
from app.services.connectors import (
    DatabaseConnector, MongoDBConnector, S3Connector, 
    RESTAPIConnector, GoogleSheetsConnector, FTPConnector
)
from app.schemas.schemas import DatasetCreate, DatasetRead, IngestPayload, JobRead
from app.schemas.connector_schemas import (
    PostgreSQLConnectionConfig, MySQLConnectionConfig, SQLiteConnectionConfig,
    MongoDBConnectionConfig, S3ConnectionConfig, RESTAPIConnectionConfig,
    GoogleSheetsConnectionConfig, SFTPConnectionConfig
)
from app.models.models import Dataset, IngestionJob
from typing import Optional
from app.utils.logger import setup_logging
import logging

router = APIRouter(prefix="/datasets", tags=["datasets"])

logger = logging.getLogger("app.datasets")
setup_logging()


def get_ingestor(db: Session = Depends(get_db)):
    return DataIngestionService(db, logger=logger)


@router.post("/ingest", response_model=JobRead)
def ingest(
    dataset: Optional[str] = None, 
    payload: Optional[IngestPayload] = None, 
    file: Optional[UploadFile] = File(None), 
    background_tasks: BackgroundTasks = None, 
    ingestor: DataIngestionService = Depends(get_ingestor), 
    db: Session = Depends(get_db)
):
    """Ingest data from file upload or URL"""
    # Create dataset
    name = dataset or (file.filename if file else payload and payload.connection and payload.connection.get("name")) or "uploaded"
    source_type = (payload.source_type if payload else ("upload" if file else "unknown"))
    original_format = (payload.format if payload else (file.filename.split('.')[-1] if file and '.' in file.filename else None))
    
    ds = ingestor.create_dataset(
        name=name, 
        source_type=source_type, 
        original_format=original_format
    )
    
    # Note: ingest_from_file and ingest_from_url already create and manage their own jobs
    if file:
        content = file.file.read()
        # Run synchronously to return proper job
        try:
            job = ingestor.ingest_from_file(ds, content, file.filename)
            return job
        except Exception as e:
            logger.error(f"Ingestion failed: {str(e)}")
            raise HTTPException(status_code=500, detail=f"Ingestion failed: {str(e)}")
    elif payload and payload.source_type == "url":
        url = payload.connection.get("url")
        try:
            job = ingestor.ingest_from_url(ds, url, payload.format)
            return job
        except Exception as e:
            logger.error(f"URL ingestion failed: {str(e)}")
            raise HTTPException(status_code=500, detail=f"URL ingestion failed: {str(e)}")
    else:
        raise HTTPException(status_code=400, detail="No input provided (file or URL required)")


@router.get("", response_model=list[DatasetRead])
def list_datasets(skip: int = 0, limit: int = 100, include_empty: bool = False, db: Session = Depends(get_db)):
    """
    List datasets with pagination. 
    By default, only datasets with data are shown.
    Set include_empty=true to show all datasets including empty ones.
    """
    from app.models.models import DataRow
    
    query = db.query(Dataset)
    
    if not include_empty:
        # Only include datasets that have rows (default behavior)
        dataset_ids_with_rows = db.query(DataRow.dataset_id).distinct().all()
        dataset_ids = [row[0] for row in dataset_ids_with_rows]
        if dataset_ids:
            query = query.filter(Dataset.id.in_(dataset_ids))
        else:
            return []
    
    ds = query.order_by(Dataset.created_at.desc()).offset(skip).limit(limit).all()
    return ds


@router.get("/{dataset_id}", response_model=DatasetRead)
def get_dataset(dataset_id: str, db: Session = Depends(get_db)):
    """Get dataset details"""
    ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")
    return ds


@router.get("/{dataset_id}/stats")
def get_dataset_stats(dataset_id: str, db: Session = Depends(get_db)):
    """Get comprehensive dataset statistics"""
    from app.models.models import ProfileReport, QualityIssue, CleaningRule, DataRow
    
    ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")
    
    # Get latest profile
    profile = db.query(ProfileReport).filter(
        ProfileReport.dataset_id == dataset_id
    ).order_by(ProfileReport.generated_at.desc()).first()
    
    # Count quality issues
    issue_count = db.query(QualityIssue).filter(
        QualityIssue.dataset_id == dataset_id
    ).count()
    
    # Count cleaning rules
    rule_count = db.query(CleaningRule).filter(
        CleaningRule.dataset_id == dataset_id
    ).count()
    
    # Get actual row count
    actual_row_count = db.query(DataRow).filter(
        DataRow.dataset_id == dataset_id
    ).count()
    
    return {
        "dataset_id": dataset_id,
        "name": ds.name,
        "source_type": ds.source_type,
        "row_count": actual_row_count,
        "column_count": ds.column_count,
        "created_at": ds.created_at.isoformat() if ds.created_at else None,
        "schema": ds.schema_json,
        "has_profile": profile is not None,
        "quality_issues": issue_count,
        "cleaning_rules": rule_count,
        "profile_summary": profile.summary_stats_json if profile else None
    }


@router.get("/{dataset_id}/rows")
def get_dataset_rows(
    dataset_id: str, 
    skip: int = 0, 
    limit: int = 100, 
    db: Session = Depends(get_db)
):
    """Get rows from a dataset with pagination"""
    from app.models.models import DataRow
    import json
    
    # Check if dataset exists
    ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")
    
    # Get rows with proper ordering
    rows = db.query(DataRow).filter(
        DataRow.dataset_id == dataset_id
    ).order_by(DataRow.row_index).offset(skip).limit(limit).all()
    
    # Return as list of dicts with proper serialization
    result = []
    for r in rows:
        row_data = r.data if isinstance(r.data, dict) else {}
        result.append({
            "row_index": r.row_index, 
            "data": row_data,
            "id": r.id
        })
    
    return {
        "dataset_id": dataset_id,
        "total_rows": ds.row_count or 0,
        "rows": result,
        "skip": skip,
        "limit": limit
    }


@router.delete("/{dataset_id}")
def delete_dataset(dataset_id: str, db: Session = Depends(get_db)):
    """Delete a dataset and all related data"""
    from app.models.models import DataRow
    
    # Check if dataset exists
    ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")
    
    # Delete all rows
    db.query(DataRow).filter(DataRow.dataset_id == dataset_id).delete()
    
    # Delete dataset
    db.delete(ds)
    db.commit()
    
    return {"message": "Dataset deleted successfully"}


@router.post("/{dataset_id}/restore")
def restore_dataset(dataset_id: str, db: Session = Depends(get_db)):
    """Restore dataset to original state by copying parent_data to data"""
    from app.models.models import DataRow
    from app.services.versioning import VersioningService
    
    # Check if dataset exists
    ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")
    
    # Use versioning service to restore and create version
    versioning_svc = VersioningService(db)
    restored_count = versioning_svc.restore_to_original(ds, create_backup=True)
    
    return {
        "message": "Dataset restored to original data successfully",
        "restored_rows": restored_count,
        "dataset_id": dataset_id
    }


@router.post("/{dataset_id}/restore-parent")
def restore_to_parent_data(dataset_id: str, db: Session = Depends(get_db)):
    """Restore dataset to parent data (original ingested data)"""
    from app.services.versioning import VersioningService
    
    # Check if dataset exists
    ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")
    
    # Use versioning service to restore to parent data
    versioning_svc = VersioningService(db)
    restored_count = versioning_svc.restore_to_original(ds, create_backup=True)
    
    return {
        "message": "Dataset restored to parent data successfully",
        "restored_rows": restored_count,
        "dataset_id": dataset_id,
        "versions_created": 2  # backup + restored state
    }


# Database Connectors

@router.post("/connect/postgresql", response_model=JobRead)
def connect_postgresql(
    config: PostgreSQLConnectionConfig,
    name: Optional[str] = None,
    background_tasks: BackgroundTasks = None,
    ingestor: DataIngestionService = Depends(get_ingestor),
    db: Session = Depends(get_db)
):
    """Connect to PostgreSQL database and import data"""
    dataset_name = name or f"PostgreSQL_{config.database}_{config.table or 'query'}"
    ds = ingestor.create_dataset(
        name=dataset_name,
        source_type="postgresql",
        original_format="sql",
        description=f"PostgreSQL: {config.host}/{config.database}"
    )
    
    def fetch_and_ingest():
        try:
            df = DatabaseConnector.connect_postgresql(
                host=config.host,
                database=config.database,
                user=config.user,
                password=config.password,
                port=config.port,
                query=config.query,
                table=config.table
            )
            df = ingestor._clean_dataframe(df)
            ingestor._store_rows(ds, df)
            ds.row_count = len(df)
            ds.column_count = len(df.columns)
            ds.schema_json = ingestor._generate_schema(df)
            db.add(ds)
            db.commit()
            db.refresh(ds)
            
            # Create Version 1 automatically
            try:
                from app.services.versioning import VersioningService
                versioning_svc = VersioningService(db)
                versioning_svc.create_version(ds, description="Initial PostgreSQL import", created_by="system")
            except Exception:
                pass
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"PostgreSQL connection failed: {str(e)}")
    
    job = ingestor.create_ingestion_job(ds)
    background_tasks.add_task(fetch_and_ingest)
    return job


@router.post("/connect/mysql", response_model=JobRead)
def connect_mysql(
    config: MySQLConnectionConfig,
    name: Optional[str] = None,
    background_tasks: BackgroundTasks = None,
    ingestor: DataIngestionService = Depends(get_ingestor),
    db: Session = Depends(get_db)
):
    """Connect to MySQL database and import data"""
    dataset_name = name or f"MySQL_{config.database}_{config.table or 'query'}"
    ds = ingestor.create_dataset(
        name=dataset_name,
        source_type="mysql",
        original_format="sql",
        description=f"MySQL: {config.host}/{config.database}"
    )
    
    def fetch_and_ingest():
        try:
            df = DatabaseConnector.connect_mysql(
                host=config.host,
                database=config.database,
                user=config.user,
                password=config.password,
                port=config.port,
                query=config.query,
                table=config.table
            )
            df = ingestor._clean_dataframe(df)
            ingestor._store_rows(ds, df)
            ds.row_count = len(df)
            ds.column_count = len(df.columns)
            ds.schema_json = ingestor._generate_schema(df)
            db.add(ds)
            db.commit()
            db.refresh(ds)
            
            # Create Version 1 automatically
            try:
                from app.services.versioning import VersioningService
                versioning_svc = VersioningService(db)
                versioning_svc.create_version(ds, description="Initial MySQL import", created_by="system")
            except Exception:
                pass
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"MySQL connection failed: {str(e)}")
    
    job = ingestor.create_ingestion_job(ds)
    background_tasks.add_task(fetch_and_ingest)
    return job


@router.post("/connect/sqlite", response_model=JobRead)
def connect_sqlite(
    config: SQLiteConnectionConfig,
    name: Optional[str] = None,
    background_tasks: BackgroundTasks = None,
    ingestor: DataIngestionService = Depends(get_ingestor),
    db: Session = Depends(get_db)
):
    """Connect to SQLite database and import data"""
    dataset_name = name or f"SQLite_{config.table or 'query'}"
    ds = ingestor.create_dataset(
        name=dataset_name,
        source_type="sqlite",
        original_format="sql",
        description=f"SQLite: {config.database_path}"
    )
    
    def fetch_and_ingest():
        try:
            df = DatabaseConnector.connect_sqlite(
                database_path=config.database_path,
                query=config.query,
                table=config.table
            )
            df = ingestor._clean_dataframe(df)
            ingestor._store_rows(ds, df)
            ds.row_count = len(df)
            ds.column_count = len(df.columns)
            ds.schema_json = ingestor._generate_schema(df)
            db.add(ds)
            db.commit()
            db.refresh(ds)
            
            # Create Version 1 automatically
            try:
                from app.services.versioning import VersioningService
                versioning_svc = VersioningService(db)
                versioning_svc.create_version(ds, description="Initial SQLite import", created_by="system")
            except Exception:
                pass
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"SQLite connection failed: {str(e)}")
    
    job = ingestor.create_ingestion_job(ds)
    background_tasks.add_task(fetch_and_ingest)
    return job


@router.post("/connect/mongodb", response_model=JobRead)
def connect_mongodb(
    config: MongoDBConnectionConfig,
    name: Optional[str] = None,
    background_tasks: BackgroundTasks = None,
    ingestor: DataIngestionService = Depends(get_ingestor),
    db: Session = Depends(get_db)
):
    """Connect to MongoDB and import data"""
    dataset_name = name or f"MongoDB_{config.database}_{config.collection}"
    ds = ingestor.create_dataset(
        name=dataset_name,
        source_type="mongodb",
        original_format="json",
        description=f"MongoDB: {config.host}/{config.database}/{config.collection}"
    )
    
    def fetch_and_ingest():
        try:
            df = MongoDBConnector.connect(
                host=config.host,
                database=config.database,
                collection=config.collection,
                user=config.user,
                password=config.password,
                port=config.port,
                query=config.query,
                limit=config.limit
            )
            df = ingestor._clean_dataframe(df)
            ingestor._store_rows(ds, df)
            ds.row_count = len(df)
            ds.column_count = len(df.columns)
            ds.schema_json = ingestor._generate_schema(df)
            db.add(ds)
            db.commit()
            db.refresh(ds)
            
            # Create Version 1 automatically
            try:
                from app.services.versioning import VersioningService
                versioning_svc = VersioningService(db)
                versioning_svc.create_version(ds, description="Initial MongoDB import", created_by="system")
            except Exception:
                pass
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"MongoDB connection failed: {str(e)}")
    
    job = ingestor.create_ingestion_job(ds)
    background_tasks.add_task(fetch_and_ingest)
    return job


# Cloud Storage Connectors

@router.post("/connect/s3", response_model=JobRead)
def connect_s3(
    config: S3ConnectionConfig,
    name: Optional[str] = None,
    background_tasks: BackgroundTasks = None,
    ingestor: DataIngestionService = Depends(get_ingestor),
    db: Session = Depends(get_db)
):
    """Connect to Amazon S3 and import file"""
    dataset_name = name or f"S3_{config.bucket}_{config.key.split('/')[-1]}"
    ds = ingestor.create_dataset(
        name=dataset_name,
        source_type="s3",
        original_format=config.key.split('.')[-1],
        description=f"S3: s3://{config.bucket}/{config.key}"
    )
    
    def fetch_and_ingest():
        try:
            file_bytes = S3Connector.connect(
                bucket=config.bucket,
                key=config.key,
                aws_access_key_id=config.aws_access_key_id,
                aws_secret_access_key=config.aws_secret_access_key,
                region=config.region,
                endpoint_url=config.endpoint_url
            )
            ingestor.ingest_from_file(ds, file_bytes, config.key)
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"S3 connection failed: {str(e)}")
    
    job = ingestor.create_ingestion_job(ds)
    background_tasks.add_task(fetch_and_ingest)
    return job


# API Connectors

@router.post("/connect/rest-api", response_model=JobRead)
def connect_rest_api(
    config: RESTAPIConnectionConfig,
    name: Optional[str] = None,
    background_tasks: BackgroundTasks = None,
    ingestor: DataIngestionService = Depends(get_ingestor),
    db: Session = Depends(get_db)
):
    """Connect to REST API and import data"""
    dataset_name = name or f"API_{config.url.split('//')[-1].split('/')[0]}"
    ds = ingestor.create_dataset(
        name=dataset_name,
        source_type="rest_api",
        original_format="json",
        description=f"REST API: {config.url}"
    )
    
    def fetch_and_ingest():
        try:
            df = RESTAPIConnector.connect(
                url=config.url,
                method=config.method,
                headers=config.headers,
                params=config.params,
                auth_type=config.auth_type,
                api_key=config.api_key,
                username=config.username,
                password=config.password,
                data_path=config.data_path
            )
            df = ingestor._clean_dataframe(df)
            ingestor._store_rows(ds, df)
            ds.row_count = len(df)
            ds.column_count = len(df.columns)
            ds.schema_json = ingestor._generate_schema(df)
            db.add(ds)
            db.commit()
            db.refresh(ds)
            
            # Create Version 1 automatically
            try:
                from app.services.versioning import VersioningService
                versioning_svc = VersioningService(db)
                versioning_svc.create_version(ds, description="Initial REST API import", created_by="system")
            except Exception:
                pass
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"REST API connection failed: {str(e)}")
    
    job = ingestor.create_ingestion_job(ds)
    background_tasks.add_task(fetch_and_ingest)
    return job


@router.post("/connect/google-sheets", response_model=JobRead)
def connect_google_sheets(
    config: GoogleSheetsConnectionConfig,
    name: Optional[str] = None,
    background_tasks: BackgroundTasks = None,
    ingestor: DataIngestionService = Depends(get_ingestor),
    db: Session = Depends(get_db)
):
    """Connect to Google Sheets and import data"""
    dataset_name = name or f"GoogleSheets_{config.spreadsheet_id}_{config.sheet_name}"
    ds = ingestor.create_dataset(
        name=dataset_name,
        source_type="google_sheets",
        original_format="spreadsheet",
        description=f"Google Sheets: {config.spreadsheet_id}/{config.sheet_name}"
    )
    
    def fetch_and_ingest():
        try:
            df = GoogleSheetsConnector.connect(
                spreadsheet_id=config.spreadsheet_id,
                sheet_name=config.sheet_name,
                credentials_json=config.credentials_json,
                api_key=config.api_key
            )
            df = ingestor._clean_dataframe(df)
            ingestor._store_rows(ds, df)
            ds.row_count = len(df)
            ds.column_count = len(df.columns)
            ds.schema_json = ingestor._generate_schema(df)
            db.add(ds)
            db.commit()
            db.refresh(ds)
            
            # Create Version 1 automatically
            try:
                from app.services.versioning import VersioningService
                versioning_svc = VersioningService(db)
                versioning_svc.create_version(ds, description="Initial Google Sheets import", created_by="system")
            except Exception:
                pass
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Google Sheets connection failed: {str(e)}")
    
    job = ingestor.create_ingestion_job(ds)
    background_tasks.add_task(fetch_and_ingest)
    return job


# File Transfer Connectors

@router.post("/connect/sftp", response_model=JobRead)
def connect_sftp(
    config: SFTPConnectionConfig,
    name: Optional[str] = None,
    background_tasks: BackgroundTasks = None,
    ingestor: DataIngestionService = Depends(get_ingestor),
    db: Session = Depends(get_db)
):
    """Connect to SFTP server and import file"""
    dataset_name = name or f"SFTP_{config.host}_{config.remote_path.split('/')[-1]}"
    ds = ingestor.create_dataset(
        name=dataset_name,
        source_type="sftp",
        original_format=config.remote_path.split('.')[-1],
        description=f"SFTP: {config.host}{config.remote_path}"
    )
    
    def fetch_and_ingest():
        try:
            file_bytes = FTPConnector.connect_sftp(
                host=config.host,
                remote_path=config.remote_path,
                username=config.username,
                password=config.password,
                private_key_path=config.private_key_path,
                port=config.port
            )
            ingestor.ingest_from_file(ds, file_bytes, config.remote_path)
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"SFTP connection failed: {str(e)}")
    
    job = ingestor.create_ingestion_job(ds)
    background_tasks.add_task(fetch_and_ingest)
    return job
