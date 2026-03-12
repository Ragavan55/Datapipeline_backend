from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.services.profiling import DataProfilingService
from app.models.models import Dataset, ProfileReport
from app.schemas.schemas import ProfileReportRead

router = APIRouter(prefix="/datasets", tags=["profile"])


def get_profiler(db: Session = Depends(get_db)):
    return DataProfilingService(db)


@router.post("/{dataset_id}/profile", response_model=ProfileReportRead)
def run_profile(dataset_id: str, db: Session = Depends(get_db), profiler: DataProfilingService = Depends(get_profiler)):
    """Generate a profile report for the dataset"""
    ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")
    
    if not ds.row_count or ds.row_count == 0:
        raise HTTPException(status_code=400, detail="Dataset has no rows to profile")
    
    try:
        report = profiler.profile_dataset(ds)
        return report
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Profiling failed: {str(e)}")


@router.get("/{dataset_id}/profile", response_model=ProfileReportRead)
def get_profile(dataset_id: str, db: Session = Depends(get_db)):
    """Get the latest profile report for a dataset"""
    # Check if dataset exists
    ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")
    
    pr = db.query(ProfileReport).filter(
        ProfileReport.dataset_id == dataset_id
    ).order_by(ProfileReport.generated_at.desc()).first()
    
    if not pr:
        raise HTTPException(status_code=404, detail="Profile not found. Run profiling first using POST /{dataset_id}/profile")
    return pr
