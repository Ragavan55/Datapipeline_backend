"""
Cleanup script: Remove empty datasets that have no rows
"""
from sqlalchemy.orm import Session
from app.db.session import SessionLocal
from app.models.models import Dataset, DataRow, IngestionJob, CleaningRule, QualityIssue, ProfileReport
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def cleanup_empty_datasets():
    """Remove datasets that have no rows"""
    db = SessionLocal()
    
    try:
        all_datasets = db.query(Dataset).all()
        
        logger.info(f"Checking {len(all_datasets)} datasets...")
        logger.info("=" * 80)
        
        deleted_count = 0
        kept_count = 0
        
        for dataset in all_datasets:
            row_count = db.query(DataRow).filter(DataRow.dataset_id == dataset.id).count()
            
            if row_count == 0:
                logger.info(f"Deleting empty dataset: {dataset.name} (ID: {dataset.id})")
                
                # Delete related records
                db.query(IngestionJob).filter(IngestionJob.dataset_id == dataset.id).delete()
                db.query(CleaningRule).filter(CleaningRule.dataset_id == dataset.id).delete()
                db.query(QualityIssue).filter(QualityIssue.dataset_id == dataset.id).delete()
                db.query(ProfileReport).filter(ProfileReport.dataset_id == dataset.id).delete()
                
                # Delete dataset
                db.delete(dataset)
                deleted_count += 1
            else:
                logger.info(f"Keeping dataset: {dataset.name} ({row_count} rows)")
                kept_count += 1
        
        db.commit()
        
        logger.info("=" * 80)
        logger.info(f"Summary: Deleted {deleted_count} empty datasets, Kept {kept_count} datasets")
        
    except Exception as e:
        logger.error(f"Error during cleanup: {str(e)}")
        db.rollback()
    finally:
        db.close()


if __name__ == "__main__":
    cleanup_empty_datasets()
