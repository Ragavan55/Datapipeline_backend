"""
Test that exports correctly use context from previous fetches
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.config import settings
from app.services.ai_service import AIService
from app.services.export import ExportService
from app.models.models import Dataset
import json

# Database setup
DATABASE_URL = settings.DATABASE_URL
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine)

def test_export_with_fetch_context():
    """Test that export respects the fetch configuration (limit, filters, etc.)"""
    print("\n" + "="*80)
    print("TEST: Export with Fetch Context")
    print("="*80)
    
    db = SessionLocal()
    ai_service = AIService(db)
    export_service = ExportService(db)
    
    # Get a dataset
    dataset = db.query(Dataset).first()
    if not dataset:
        print("No dataset found")
        db.close()
        return
    
    dataset_id = str(dataset.id)
    
    # Scenario 1: Fetch specific rows, then export
    print("\n--- Scenario 1: Fetch first 10 rows, then export ---")
    
    # Parse fetch query
    fetch_query = "show me first 10 rows"
    fetch_config = ai_service.parse_enhanced_fetch_query(dataset_id, fetch_query)
    
    print(f"Fetch config: limit={fetch_config.get('limit')}, offset={fetch_config.get('offset')}")
    
    # Now export using that config
    export_data = export_service.export_dataset(
        dataset,
        format='json',
        columns=fetch_config.get('columns'),
        filters=fetch_config.get('filters'),
        limit=fetch_config.get('limit'),
        offset=fetch_config.get('offset', 0),
        multiple_fetches=fetch_config.get('multiple_fetches'),
        sort_by=fetch_config.get('sort_by'),
        sort_order=fetch_config.get('sort_order', 'asc')
    )
    
    # Parse exported JSON to count rows
    exported_json = json.loads(export_data.decode('utf-8'))
    exported_rows = len(exported_json)
    
    print(f"Exported rows: {exported_rows}")
    print(f"Expected: 10")
    print(f"Result: {'PASS' if exported_rows == 10 else 'FAIL'}")
    
    # Scenario 2: Fetch with filters
    print("\n--- Scenario 2: Fetch with filter (age > 22), limit 20 ---")
    
    fetch_query = "show 20 rows where age > 22"
    fetch_config = ai_service.parse_enhanced_fetch_query(dataset_id, fetch_query)
    
    print(f"Fetch config: filters={fetch_config.get('filters')}, limit={fetch_config.get('limit')}")
    
    export_data = export_service.export_dataset(
        dataset,
        format='json',
        columns=fetch_config.get('columns'),
        filters=fetch_config.get('filters'),
        limit=fetch_config.get('limit'),
        offset=fetch_config.get('offset', 0),
        multiple_fetches=fetch_config.get('multiple_fetches'),
        sort_by=fetch_config.get('sort_by'),
        sort_order=fetch_config.get('sort_order', 'asc')
    )
    
    exported_json = json.loads(export_data.decode('utf-8'))
    exported_rows = len(exported_json)
    
    print(f"Exported rows: {exported_rows}")
    print(f"Expected: 20 (or less if filter matches fewer rows)")
    
    # Verify all rows match the filter
    all_match_filter = all(row.get('age', 0) > 22 for row in exported_json)
    print(f"All rows match filter (age > 22): {all_match_filter}")
    print(f"Result: {'PASS' if all_match_filter else 'FAIL'}")
    
    # Scenario 3: Multiple fetches (first AND last)
    print("\n--- Scenario 3: First 5 AND Last 5 rows ---")
    
    fetch_query = "show first 5 and last 5 rows"
    fetch_config = ai_service.parse_enhanced_fetch_query(dataset_id, fetch_query)
    
    print(f"Fetch config: multiple_fetches={fetch_config.get('multiple_fetches')}")
    
    export_data = export_service.export_dataset(
        dataset,
        format='json',
        columns=fetch_config.get('columns'),
        filters=fetch_config.get('filters'),
        limit=fetch_config.get('limit'),
        offset=fetch_config.get('offset', 0),
        multiple_fetches=fetch_config.get('multiple_fetches'),
        sort_by=fetch_config.get('sort_by'),
        sort_order=fetch_config.get('sort_order', 'asc')
    )
    
    exported_json = json.loads(export_data.decode('utf-8'))
    exported_rows = len(exported_json)
    
    print(f"Exported rows: {exported_rows}")
    print(f"Expected: 10 (first 5 + last 5)")
    print(f"Result: {'PASS' if exported_rows == 10 else 'FAIL'}")
    
    # Scenario 4: Specific columns
    print("\n--- Scenario 4: Specific columns (age, gender) with limit 15 ---")
    
    fetch_query = "show age and gender columns for first 15 rows"
    fetch_config = ai_service.parse_enhanced_fetch_query(dataset_id, fetch_query)
    
    print(f"Fetch config: columns={fetch_config.get('columns')}, limit={fetch_config.get('limit')}")
    
    export_data = export_service.export_dataset(
        dataset,
        format='json',
        columns=fetch_config.get('columns'),
        filters=fetch_config.get('filters'),
        limit=fetch_config.get('limit'),
        offset=fetch_config.get('offset', 0),
        multiple_fetches=fetch_config.get('multiple_fetches'),
        sort_by=fetch_config.get('sort_by'),
        sort_order=fetch_config.get('sort_order', 'asc')
    )
    
    exported_json = json.loads(export_data.decode('utf-8'))
    exported_rows = len(exported_json)
    columns_exported = list(exported_json[0].keys()) if exported_json else []
    
    print(f"Exported rows: {exported_rows}")
    print(f"Columns exported: {columns_exported}")
    print(f"Expected rows: 15")
    print(f"Expected columns: ['age', 'gender']")
    print(f"Result: {'PASS' if exported_rows == 15 and set(columns_exported) == {'age', 'gender'} else 'FAIL'}")
    
    db.close()
    
    print("\n" + "="*80)
    print("ALL EXPORT CONTEXT TESTS COMPLETED")
    print("="*80)

if __name__ == "__main__":
    test_export_with_fetch_context()
