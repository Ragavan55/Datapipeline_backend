from fastapi import APIRouter, Depends, HTTPException, Body
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.models.models import Dataset
from app.services.visualization import VisualizationService
from typing import Dict, Any
from pydantic import BaseModel

router = APIRouter()


class ChartConfig(BaseModel):
    """Configuration for chart generation"""
    xAxis: str | None = None
    yAxis: str | None = None
    aggregation: str = "count"
    groupBy: str | None = None
    limit: int = 100
    bins: int = 10


@router.get("/datasets/{dataset_id}/visualization/overview", response_model=Dict[str, Any])
def get_dataset_overview(
    dataset_id: str,
    db: Session = Depends(get_db)
):
    """Get comprehensive dataset overview for dashboard"""
    dataset = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset not found")

    service = VisualizationService(db)
    return service.get_dataset_overview(dataset)


@router.get("/datasets/{dataset_id}/visualization/column/{column_name}/distribution", response_model=Dict[str, Any])
def get_column_distribution(
    dataset_id: str,
    column_name: str,
    db: Session = Depends(get_db)
):
    """Get value distribution for a specific column"""
    dataset = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset not found")

    service = VisualizationService(db)
    return service.get_column_distribution(dataset, column_name)


@router.get("/datasets/{dataset_id}/visualization/column/{column_name}/stats", response_model=Dict[str, Any])
def get_column_stats(
    dataset_id: str,
    column_name: str,
    db: Session = Depends(get_db)
):
    """Get statistical summary for a numeric column"""
    dataset = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset not found")

    service = VisualizationService(db)
    return service.get_numeric_stats(dataset, column_name)


@router.get("/datasets/{dataset_id}/visualization/quality-trends", response_model=Dict[str, Any])
def get_quality_trends(
    dataset_id: str,
    db: Session = Depends(get_db)
):
    """Get quality score trends over time"""
    dataset = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset not found")

    service = VisualizationService(db)
    return service.get_quality_trends(dataset_id)


@router.get("/datasets/{dataset_id}/visualization/issues-summary", response_model=Dict[str, Any])
def get_issues_summary(
    dataset_id: str,
    db: Session = Depends(get_db)
):
    """Get summary of quality issues by type and severity"""
    dataset = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset not found")

    service = VisualizationService(db)
    return service.get_issues_summary(dataset_id)


@router.post("/visualization/{dataset_id}/chart/{chart_type}", response_model=Dict[str, Any])
def generate_chart(
    dataset_id: str,
    chart_type: str,
    config: ChartConfig,
    db: Session = Depends(get_db)
):
    """Generate chart data for specified chart type and configuration"""
    dataset = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset not found")
    
    if chart_type not in ['bar', 'line', 'pie', 'scatter', 'histogram']:
        raise HTTPException(status_code=400, detail=f"Invalid chart type: {chart_type}")
    
    service = VisualizationService(db)
    return service.generate_chart_data(dataset, chart_type, config.model_dump())
