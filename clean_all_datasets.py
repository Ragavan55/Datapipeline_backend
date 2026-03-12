"""
Script to completely clean all datasets from the database.
This ensures only user-uploaded data will be shown in the application.
"""
import sys
import os
sys.path.insert(0, os.path.abspath('.'))

from app.db.session import SessionLocal
from app.models.models import Dataset, DataRow, IngestionJob, QualityIssue, CleaningRule, ProfileReport
from app.models.extended_models import QualityScore


def clean_all_data():
    """Remove all datasets and related data from the database"""
    db = SessionLocal()
    
    try:
        # Count existing data
        dataset_count = db.query(Dataset).count()
        row_count = db.query(DataRow).count()
        job_count = db.query(IngestionJob).count()
        issue_count = db.query(QualityIssue).count()
        rule_count = db.query(CleaningRule).count()
        profile_count = db.query(ProfileReport).count()
        score_count = db.query(QualityScore).count()
        
        print(f"\n📊 Current Database Status:")
        print(f"   Datasets: {dataset_count}")
        print(f"   Data Rows: {row_count}")
        print(f"   Ingestion Jobs: {job_count}")
        print(f"   Quality Issues: {issue_count}")
        print(f"   Cleaning Rules: {rule_count}")
        print(f"   Profile Reports: {profile_count}")
        print(f"   Quality Scores: {score_count}")
        
        if dataset_count == 0:
            print("\n✅ Database is already clean! No datasets to remove.")
            return
        
        # Delete all related data (cascade should handle this, but being explicit)
        print(f"\n🗑️  Deleting all data...")
        
        # Delete in order to respect foreign key constraints
        deleted_scores = db.query(QualityScore).delete()
        deleted_profiles = db.query(ProfileReport).delete()
        deleted_rules = db.query(CleaningRule).delete()
        deleted_issues = db.query(QualityIssue).delete()
        deleted_jobs = db.query(IngestionJob).delete()
        deleted_rows = db.query(DataRow).delete()
        deleted_datasets = db.query(Dataset).delete()
        
        db.commit()
        
        print(f"\n✅ Successfully deleted:")
        print(f"   {deleted_datasets} datasets")
        print(f"   {deleted_rows} data rows")
        print(f"   {deleted_jobs} ingestion jobs")
        print(f"   {deleted_issues} quality issues")
        print(f"   {deleted_rules} cleaning rules")
        print(f"   {deleted_profiles} profile reports")
        print(f"   {deleted_scores} quality scores")
        
        print(f"\n🎉 Database cleaned! Only user-uploaded files will be shown now.")
        
    except Exception as e:
        print(f"\n❌ Error cleaning database: {str(e)}")
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    clean_all_data()
