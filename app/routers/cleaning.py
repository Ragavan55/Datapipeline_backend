from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.services.cleaning import DataCleaningEngine
from app.models.models import Dataset, CleaningRule
from app.schemas.schemas import CleaningRuleCreate

router = APIRouter(prefix="/datasets", tags=["cleaning"])


def get_cleaner(db: Session = Depends(get_db)):
    return DataCleaningEngine(db)


@router.post("/{dataset_id}/rules")
def create_rule(dataset_id: str, payload: CleaningRuleCreate, db: Session = Depends(get_db)):
    """Create a new cleaning rule for a dataset"""
    ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")
    
    rule = CleaningRule(
        dataset_id=dataset_id, 
        name=payload.name, 
        rule_type=payload.rule_type, 
        rule_definition_json=payload.rule_definition_json, 
        description=payload.description
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return {
        "id": rule.id, 
        "name": rule.name, 
        "rule_type": rule.rule_type,
        "created_at": rule.created_at.isoformat() if rule.created_at else None
    }


@router.post("/{dataset_id}/clean")
def run_clean(dataset_id: str, db: Session = Depends(get_db), cleaner: DataCleaningEngine = Depends(get_cleaner)):
    """Execute all cleaning rules for a dataset"""
    ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")
    
    try:
        actions = cleaner.run_cleaning(ds)
        # Refresh dataset to get updated row_count
        db.refresh(ds)
        
        # Create version after cleaning
        if actions:
            from app.services.versioning import VersioningService
            versioning_svc = VersioningService(db)
            versioning_svc.create_version(
                ds, 
                description=f"Applied {len(actions)} cleaning rules"
            )
        
        return {
            "actions": len(actions),
            "dataset_id": dataset_id,
            "current_row_count": ds.row_count,
            "message": f"Successfully applied {len(actions)} cleaning actions"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Cleaning failed: {str(e)}")


@router.get("/{dataset_id}/cleaned-preview")
def preview_cleaned(dataset_id: str, limit: int = 10, db: Session = Depends(get_db)):
    """Preview cleaned dataset rows"""
    from app.models.models import DataRow
    
    ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")
    
    rows = db.query(DataRow).filter(
        DataRow.dataset_id == dataset_id
    ).order_by(DataRow.row_index).limit(limit).all()
    
    return {
        "dataset_id": dataset_id,
        "total_rows": ds.row_count or 0,
        "preview": [{"row_index": r.row_index, "data": r.data or {}} for r in rows]
    }
