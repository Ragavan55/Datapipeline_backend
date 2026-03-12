"""
Script to fix existing datasets that have null metadata
This updates row_count, column_count, and schema_json for all datasets
"""
import sys
from sqlalchemy.orm import Session
from app.db.session import SessionLocal
from app.models.models import Dataset, DataRow
from app.services.ingestion import DataIngestionService
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def fix_dataset_metadata(db: Session, dataset: Dataset):
    """Fix metadata for a single dataset"""
    try:
        # Count rows
        row_count = db.query(DataRow).filter(DataRow.dataset_id == dataset.id).count()
        
        if row_count == 0:
            logger.warning(f"Dataset {dataset.id} ({dataset.name}) has no rows - skipping")
            return False
        
        # Get a sample row to determine columns
        sample_row = db.query(DataRow).filter(DataRow.dataset_id == dataset.id).first()
        
        if not sample_row or not sample_row.data:
            logger.warning(f"Dataset {dataset.id} ({dataset.name}) has no valid data - skipping")
            return False
        
        # Get all rows to calculate proper statistics
        all_rows = db.query(DataRow).filter(DataRow.dataset_id == dataset.id).all()
        
        # Build column info
        column_info = {}
        for row in all_rows:
            if not row.data:
                continue
            for col, val in row.data.items():
                if col not in column_info:
                    column_info[col] = {
                        'name': str(col),
                        'dtype': 'object',
                        'values': [],
                        'null_count': 0
                    }
                
                if val is None:
                    column_info[col]['null_count'] += 1
                else:
                    column_info[col]['values'].append(val)
        
        # Generate schema
        schema_columns = []
        for col_name, col_data in column_info.items():
            col_schema = {
                'name': col_data['name'],
                'dtype': col_data['dtype'],
                'null_count': col_data['null_count'],
                'unique_count': len(set(str(v) for v in col_data['values']))
            }
            
            # Try to detect numeric columns and calculate stats
            numeric_values = []
            for v in col_data['values']:
                try:
                    numeric_values.append(float(v))
                except (ValueError, TypeError):
                    pass
            
            if len(numeric_values) > len(col_data['values']) * 0.5:  # More than 50% are numeric
                col_schema['dtype'] = 'int64' if all(float(v).is_integer() for v in numeric_values) else 'float64'
                col_schema['min'] = float(min(numeric_values))
                col_schema['max'] = float(max(numeric_values))
                col_schema['mean'] = float(sum(numeric_values) / len(numeric_values))
            
            schema_columns.append(col_schema)
        
        # Update dataset
        dataset.row_count = row_count
        dataset.column_count = len(column_info)
        dataset.schema_json = {'columns': schema_columns}
        
        db.add(dataset)
        db.commit()
        
        logger.info(f"✓ Fixed dataset {dataset.id} ({dataset.name}): {row_count} rows, {len(column_info)} columns")
        return True
        
    except Exception as e:
        logger.error(f"✗ Failed to fix dataset {dataset.id} ({dataset.name}): {str(e)}")
        db.rollback()
        return False


def main():
    """Fix all datasets with null metadata"""
    db = SessionLocal()
    
    try:
        # Find datasets with null metadata
        datasets = db.query(Dataset).filter(
            (Dataset.row_count == None) | 
            (Dataset.column_count == None) | 
            (Dataset.schema_json == None)
        ).all()
        
        if not datasets:
            logger.info("No datasets need fixing - all have proper metadata!")
            return
        
        logger.info(f"Found {len(datasets)} datasets to fix")
        logger.info("=" * 80)
        
        fixed = 0
        skipped = 0
        
        for dataset in datasets:
            if fix_dataset_metadata(db, dataset):
                fixed += 1
            else:
                skipped += 1
        
        logger.info("=" * 80)
        logger.info(f"Summary: Fixed {fixed}, Skipped {skipped}, Total {len(datasets)}")
        
        # Show all datasets now
        all_datasets = db.query(Dataset).all()
        logger.info("\nAll Datasets:")
        for ds in all_datasets:
            status = "✓" if ds.row_count and ds.column_count else "✗"
            logger.info(f"{status} {ds.name}: {ds.row_count or 0} rows, {ds.column_count or 0} cols")
        
    finally:
        db.close()


if __name__ == "__main__":
    main()
