"""
Utility: Create Dynamic Tables for All Datasets
Run this to enable advanced SQL operations on existing datasets
"""
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.db.session import get_db
from app.models.models import Dataset
from app.services.dynamic_tables import DynamicTableService
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def create_all_dynamic_tables():
    """Create dynamic tables for all datasets that don't have one"""
    
    db = next(get_db())
    dyn_svc = DynamicTableService(db)
    
    # Get all datasets
    datasets = db.query(Dataset).all()
    
    logger.info(f"📊 Found {len(datasets)} datasets")
    
    results = {
        "created": [],
        "already_exists": [],
        "failed": []
    }
    
    for dataset in datasets:
        logger.info(f"\n{'='*60}")
        logger.info(f"Processing: {dataset.name} (ID: {dataset.id})")
        logger.info(f"Rows: {dataset.row_count}")
        
        # Check if already has table
        if dyn_svc.has_dynamic_table(dataset.id):
            logger.info(f"✓ Already has dynamic table")
            results["already_exists"].append({
                "id": dataset.id,
                "name": dataset.name,
                "table": dataset.schema_json.get('dynamic_table')
            })
            continue
        
        # Create table
        logger.info(f"🔨 Creating dynamic table...")
        result = dyn_svc.create_table_for_dataset(dataset.id)
        
        if result.get("success"):
            logger.info(f"✅ Successfully created table: {result.get('table_name')}")
            logger.info(f"   Columns: {len(result.get('columns', []))}")
            logger.info(f"   Rows inserted: {result.get('rows_inserted')}")
            results["created"].append({
                "id": dataset.id,
                "name": dataset.name,
                "table": result.get('table_name'),
                "rows": result.get('rows_inserted')
            })
        else:
            logger.error(f"❌ Failed: {result.get('error')}")
            results["failed"].append({
                "id": dataset.id,
                "name": dataset.name,
                "error": result.get('error')
            })
    
    # Print summary
    logger.info(f"\n{'='*60}")
    logger.info(f"📊 SUMMARY")
    logger.info(f"{'='*60}")
    logger.info(f"✅ Tables created: {len(results['created'])}")
    logger.info(f"✓  Already existed: {len(results['already_exists'])}")
    logger.info(f"❌ Failed: {len(results['failed'])}")
    
    if results['created']:
        logger.info(f"\n📋 New tables created:")
        for r in results['created']:
            logger.info(f"   • {r['name']}: {r['table']} ({r['rows']} rows)")
    
    if results['failed']:
        logger.info(f"\n❌ Failed datasets:")
        for r in results['failed']:
            logger.info(f"   • {r['name']}: {r['error']}")
    
    logger.info(f"\n{'='*60}")
    logger.info(f"✨ Done! You can now use advanced SQL operations on {len(results['created']) + len(results['already_exists'])} datasets.")
    logger.info(f"{'='*60}\n")
    
    return results


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Create dynamic tables for datasets")
    parser.add_argument('--force', action='store_true', help='Recreate existing tables')
    parser.add_argument('--dataset-id', type=str, help='Create table for specific dataset only')
    
    args = parser.parse_args()
    
    if args.dataset_id:
        # Create for specific dataset
        logger.info(f"Creating dynamic table for dataset: {args.dataset_id}")
        db = next(get_db())
        dyn_svc = DynamicTableService(db)
        result = dyn_svc.create_table_for_dataset(args.dataset_id, force_recreate=args.force)
        
        if result.get("success"):
            logger.info(f"✅ Success!")
            logger.info(f"   Table: {result.get('table_name')}")
            logger.info(f"   Columns: {len(result.get('columns', []))}")
            logger.info(f"   Rows: {result.get('rows_inserted')}")
        else:
            logger.error(f"❌ Failed: {result.get('error')}")
    else:
        # Create for all datasets
        create_all_dynamic_tables()
