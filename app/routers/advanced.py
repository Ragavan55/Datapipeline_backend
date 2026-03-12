from fastapi import APIRouter, Depends, HTTPException, Response, Body
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.services.export import ExportService
from app.services.versioning import VersioningService
from app.services.advanced_cleaning import AdvancedCleaningEngine
from app.services.validation import ValidationService
from app.models.models import Dataset, DataRow
from app.schemas.extended_schemas import (
    ExportRequest, DatasetVersionCreate, DatasetVersionRead,
    ValidationRuleCreate, TransformationRequest, QualityScoreRead
)
from typing import List, Dict, Any
import io
import pandas as pd

router = APIRouter(prefix="/datasets/advanced", tags=["advanced"])


def parse_row_selection(row_selection: str, total_rows: int) -> list[int]:
    """Parse row selection string into list of 0-based row indices.
    
    Supports:
    - Empty/None: all rows
    - '1,3,5': specific rows (1-based)
    - '1-5': range of rows (1-based, inclusive)
    - '1-5,8-10': multiple ranges
    - '1,3,5-8,12': mixed specific and ranges
    """
    if not row_selection or not row_selection.strip():
        return list(range(total_rows))
    
    indices = set()
    parts = [p.strip() for p in row_selection.split(',')]
    
    for part in parts:
        if not part:
            continue
        if '-' in part:
            bounds = part.split('-', 1)
            try:
                start = int(bounds[0].strip())
                end = int(bounds[1].strip())
            except (ValueError, IndexError):
                raise ValueError(f"Invalid range: '{part}'. Use format like '1-5'.")
            if start < 1 or end < 1:
                raise ValueError(f"Row numbers must be >= 1, got: '{part}'")
            if start > end:
                start, end = end, start
            for i in range(start, end + 1):
                if 1 <= i <= total_rows:
                    indices.add(i - 1)  # Convert to 0-based
        else:
            try:
                row_num = int(part.strip())
            except ValueError:
                raise ValueError(f"Invalid row number: '{part}'")
            if row_num < 1:
                raise ValueError(f"Row numbers must be >= 1, got: {row_num}")
            if 1 <= row_num <= total_rows:
                indices.add(row_num - 1)  # Convert to 0-based
    
    if not indices:
        raise ValueError("No valid rows found for the given selection.")
    
    return sorted(indices)


# Export endpoints
@router.post("/{dataset_id}/export")
def export_dataset(
    dataset_id: str,
    request: ExportRequest,
    db: Session = Depends(get_db)
):
    """Export dataset in specified format with optional column and row selection.
    
    Row selection supports:
    - Empty: export all rows
    - '1,3,5': specific rows
    - '1-5': range (inclusive)
    - '1-5,8-10': multiple ranges
    - '1,3,5-8,12': mixed
    """
    ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")

    export_svc = ExportService(db)
    
    # Get total row count for row selection parsing
    total_rows = db.query(DataRow).filter(DataRow.dataset_id == dataset_id).count()
    
    # Parse row selection into indices
    row_indices = None
    if request.row_selection and request.row_selection.strip():
        try:
            row_indices = parse_row_selection(request.row_selection, total_rows)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
    
    # Fetch all rows ordered by index
    rows = db.query(DataRow).filter(
        DataRow.dataset_id == dataset_id
    ).order_by(DataRow.row_index).all()
    
    all_data = [row.data for row in rows if row.data]
    
    if not all_data:
        raise HTTPException(status_code=400, detail="No data to export")
    
    df = pd.DataFrame(all_data)
    
    # Apply row selection
    if row_indices is not None:
        valid_indices = [i for i in row_indices if i < len(df)]
        if not valid_indices:
            raise HTTPException(status_code=400, detail="No valid rows for the given selection")
        df = df.iloc[valid_indices].reset_index(drop=True)
    
    # Apply column selection
    if request.columns:
        # Direct match first
        available = [c for c in request.columns if c in df.columns]
        
        # Case-insensitive fallback if direct match fails
        if not available:
            col_lower_map = {c.lower().strip(): c for c in df.columns}
            available = []
            for req_col in request.columns:
                matched = col_lower_map.get(req_col.lower().strip())
                if matched:
                    available.append(matched)
        
        if not available:
            raise HTTPException(
                status_code=400, 
                detail=f"None of the selected columns exist in the dataset. "
                       f"Available columns: {list(df.columns)}"
            )
        df = df[available]
    
    # Convert DataFrame to the requested format
    if request.format == "csv":
        data = df.to_csv(index=False).encode('utf-8')
    elif request.format in ["excel", "xlsx"]:
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df.to_excel(writer, index=False, sheet_name='Data')
        data = output.getvalue()
    elif request.format == "json":
        data = df.to_json(orient='records', indent=2).encode('utf-8')
    elif request.format == "parquet":
        output = io.BytesIO()
        df.to_parquet(output, index=False, compression='snappy')
        data = output.getvalue()
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported format: {request.format}")

    # Determine content type and filename
    content_types = {
        "csv": "text/csv",
        "excel": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "json": "application/json",
        "parquet": "application/octet-stream"
    }
    extensions = {
        "csv": "csv",
        "excel": "xlsx",
        "json": "json",
        "parquet": "parquet"
    }

    return StreamingResponse(
        io.BytesIO(data),
        media_type=content_types.get(request.format, "application/octet-stream"),
        headers={
            "Content-Disposition": f"attachment; filename={ds.name}.{extensions.get(request.format, 'txt')}"
        }
    )


@router.post("/{dataset_id}/export-ai")
def export_dataset_with_ai(
    dataset_id: str,
    ai_config: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db)
):
    """
    Export dataset using AI-generated configuration.
    Supports advanced filtering, column selection, and format-specific options.
    
    Example config:
    {
      "format": "csv",
      "columns": ["name", "email"],  // empty = all columns
      "filters": {"age": {"operator": "gt", "value": 18}},
      "options": {"delimiter": ","}
    }
    """
    ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")

    export_svc = ExportService(db)
    
    try:
        data = export_svc.export_with_ai_config(dataset_id, ai_config)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Export failed: {str(e)}")

    # Determine content type and filename
    fmt = ai_config.get("format", "csv")
    content_types = {
        "csv": "text/csv",
        "excel": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "json": "application/json",
        "parquet": "application/octet-stream",
        "sql": "text/plain",
        "html": "text/html",
        "markdown": "text/markdown"
    }
    extensions = {
        "csv": "csv",
        "excel": "xlsx",
        "xlsx": "xlsx",
        "json": "json",
        "parquet": "parquet",
        "sql": "sql",
        "html": "html",
        "markdown": "md"
    }

    return StreamingResponse(
        io.BytesIO(data),
        media_type=content_types.get(fmt, "application/octet-stream"),
        headers={
            "Content-Disposition": f"attachment; filename={ds.name}.{extensions.get(fmt, 'txt')}"
        }
    )


# Versioning endpoints
@router.post("/{dataset_id}/versions", response_model=DatasetVersionRead)
def create_version(
    dataset_id: str,
    request: DatasetVersionCreate,
    db: Session = Depends(get_db)
):
    """Create a manual snapshot version of the dataset for rollback"""
    ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")

    versioning_svc = VersioningService(db)
    version = versioning_svc.create_version(
        ds, 
        description=request.description or "Manual snapshot",
        created_by=request.created_by or "user",
        activate=True
    )
    return version


@router.get("/{dataset_id}/versions", response_model=List[DatasetVersionRead])
def list_versions(dataset_id: str, db: Session = Depends(get_db)):
    """List all versions of a dataset"""
    versioning_svc = VersioningService(db)
    return versioning_svc.list_versions(dataset_id)


@router.post("/{dataset_id}/versions/{version_id}/rollback")
def rollback_version(
    dataset_id: str,
    version_id: str,
    db: Session = Depends(get_db)
):
    """Rollback dataset to a previous version (creates backup automatically)"""
    ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")

    versioning_svc = VersioningService(db)
    versioning_svc.rollback_to_version(ds, version_id, create_backup=True)
    return {"status": "success", "message": f"Rolled back to version {version_id}"}


# Advanced cleaning endpoints
@router.post("/{dataset_id}/transform")
def apply_transformation(
    dataset_id: str,
    request: TransformationRequest,
    db: Session = Depends(get_db)
):
    """Apply advanced transformations (uppercase, lowercase, trim, normalize, etc.)"""
    ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")

    if not request.column_name:
        raise HTTPException(status_code=400, detail="column_name is required")

    cleaning_engine = AdvancedCleaningEngine(db)
    actions = cleaning_engine.apply_transformation(
        ds,
        request.transformation_type,
        request.column_name,
        request.parameters or {}
    )
    return {"actions": len(actions), "transformation": request.transformation_type}


@router.post("/{dataset_id}/remove-outliers")
def remove_outliers(
    dataset_id: str,
    column_name: str,
    method: str = "iqr",
    db: Session = Depends(get_db)
):
    """Remove statistical outliers using IQR or Z-score method"""
    ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")

    cleaning_engine = AdvancedCleaningEngine(db)
    actions = cleaning_engine.remove_outliers(ds, column_name, method)
    return {"removed_rows": len(actions), "method": method}


@router.post("/{dataset_id}/fuzzy-deduplicate")
def fuzzy_deduplicate(
    dataset_id: str,
    column_name: str,
    threshold: float = 0.8,
    db: Session = Depends(get_db)
):
    """Deduplicate using fuzzy string matching"""
    ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")

    cleaning_engine = AdvancedCleaningEngine(db)
    actions = cleaning_engine.fuzzy_deduplicate(ds, column_name, threshold)
    return {"removed_duplicates": len(actions), "threshold": threshold}


@router.post("/{dataset_id}/impute")
def impute_missing_values(
    dataset_id: str,
    column_name: str,
    method: str = "mean",
    db: Session = Depends(get_db)
):
    """Impute missing values using mean, median, or mode"""
    ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")

    cleaning_engine = AdvancedCleaningEngine(db)
    actions = cleaning_engine.impute_missing(ds, column_name, method)
    return {"imputed_values": len(actions), "method": method}


# Validation endpoints
@router.post("/{dataset_id}/validation-rules")
def create_validation_rule(
    dataset_id: str,
    rule: ValidationRuleCreate,
    db: Session = Depends(get_db)
):
    """Create a custom validation rule"""
    from app.models.extended_models import ValidationRule
    
    ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")

    validation_rule = ValidationRule(
        dataset_id=dataset_id,
        name=rule.name,
        rule_type=rule.rule_type,
        column_name=rule.column_name,
        parameters=rule.parameters,
        severity=rule.severity
    )
    db.add(validation_rule)
    db.commit()
    db.refresh(validation_rule)
    return {"id": validation_rule.id, "name": validation_rule.name}


@router.post("/{dataset_id}/validate")
def validate_dataset(dataset_id: str, db: Session = Depends(get_db)):
    """Run all validation rules against the dataset"""
    ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")

    validation_svc = ValidationService(db)
    issues = validation_svc.validate_dataset(ds)
    return {"validation_issues": len(issues)}


@router.get("/{dataset_id}/quality-score", response_model=QualityScoreRead)
def get_quality_score(dataset_id: str, db: Session = Depends(get_db)):
    """Get comprehensive quality score for dataset"""
    ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")

    validation_svc = ValidationService(db)
    score = validation_svc.calculate_quality_score(ds)
    return score
