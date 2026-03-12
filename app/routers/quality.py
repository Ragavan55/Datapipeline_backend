from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.services.quality import QualityAssessmentService
from app.models.models import Dataset, QualityIssue
from app.schemas.schemas import QualityIssueRead
from typing import Optional

router = APIRouter(prefix="/datasets", tags=["quality"])


def get_quality(db: Session = Depends(get_db)):
    return QualityAssessmentService(db)


@router.post("/{dataset_id}/quality-assess")
def assess(dataset_id: str, db: Session = Depends(get_db), qsvc: QualityAssessmentService = Depends(get_quality)):
    """Run quality assessment on a dataset"""
    from app.models.models import ProfileReport
    
    ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")
    
    # Get the latest profile if available
    profile = db.query(ProfileReport).filter(
        ProfileReport.dataset_id == dataset_id
    ).order_by(ProfileReport.generated_at.desc()).first()
    
    try:
        qsvc.assess(ds, profile)
        
        # Count issues by type
        issue_counts = db.query(
            QualityIssue.issue_type,
            QualityIssue.severity
        ).filter(
            QualityIssue.dataset_id == dataset_id
        ).all()
        
        summary = {}
        for issue_type, severity in issue_counts:
            key = f"{issue_type}_{severity}"
            summary[key] = summary.get(key, 0) + 1
        
        total_issues = sum(summary.values())
        
        return {
            "status": "completed",
            "dataset_id": dataset_id,
            "total_issues": total_issues,
            "summary": summary,
            "message": f"Quality assessment completed. Found {total_issues} issues."
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Quality assessment failed: {str(e)}")


@router.get("/{dataset_id}/issues", response_model=list[QualityIssueRead])
def list_issues(
    dataset_id: str, 
    skip: int = 0, 
    limit: int = 100, 
    severity: Optional[str] = None, 
    issue_type: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """List quality issues with pagination and filtering"""
    # Check if dataset exists
    ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")
    
    query = db.query(QualityIssue).filter(QualityIssue.dataset_id == dataset_id)
    if severity:
        query = query.filter(QualityIssue.severity == severity)
    if issue_type:
        query = query.filter(QualityIssue.issue_type == issue_type)
    
    issues = query.offset(skip).limit(limit).all()
    return issues
