"""
Test specific row and column fetching with various patterns
"""
from app.db.session import SessionLocal
from app.services.api_access import APIAccessService
from app.services.ai_service import AIService
from app.models.models import Dataset
import json

def test_specific_fetching():
    db = SessionLocal()
    
    try:
        # Find a test dataset
        dataset = db.query(Dataset).first()
        
        if not dataset:
            print("❌ No dataset found. Please create a dataset first.")
            return
        
        print(f"✅ Testing with dataset: {dataset.name} (ID: {dataset.id})")
        print(f"   Total rows: {dataset.row_count:,}")
        
        # Initialize services
        api_svc = APIAccessService(db)
        ai_svc = AIService(db)
        
        print("\n" + "="*80)
        print("SPECIFIC ROW FETCHING TESTS")
        print("="*80)
        
        # Test cases for specific row patterns
        test_queries = [
            ("first 5 rows", "Should return rows 1-5"),
            ("last 10 rows", "Should return last 10 rows from the dataset"),
            ("row 42", "Should return only row 42"),
            ("rows 10 to 15", "Should return rows 10-15 (6 rows total)"),
            ("rows 100-105", "Should return rows 100-105 (6 rows total)"),
            ("get student_id, gender for first 3 rows", "First 3 rows, specific columns"),
            ("fetch age, city_tier where age > 22 limit 5", "Filter + limit"),
            ("show me rows 1-10 with columns student_id and age", "Range + columns"),
        ]
        
        for query, expected in test_queries:
            print(f"\n📝 Query: '{query}'")
            print(f"   Expected: {expected}")
            
            try:
                # Parse the query
                config = ai_svc.parse_enhanced_fetch_query(dataset.id, query)
                
                print(f"   Parsed:")
                print(f"      • Columns: {config.get('columns', 'all')}")
                print(f"      • Filters: {config.get('filters') or 'none'}")
                print(f"      • Limit: {config.get('limit', 'none')}")
                print(f"      • Offset: {config.get('offset', 0)}")
                
                # Execute the fetch
                result = api_svc.fetch_data_with_specificity(
                    dataset_id=dataset.id,
                    columns=config.get('columns'),
                    filters=config.get('filters'),
                    sort_by=config.get('sort_by'),
                    sort_order=config.get('sort_order', 'asc'),
                    limit=config.get('limit'),
                    offset=config.get('offset', 0)
                )
                
                print(f"   ✅ Result: {result['metadata']['returned_rows']} rows returned")
                
                if result['data']:
                    # Show first row
                    first_row = result['data'][0]
                    print(f"   📊 First row fields: {', '.join(list(first_row.keys())[:5])}")
                    
                    # If it's a single row request, show the row index
                    if config.get('limit') == 1 and 'row_index' in first_row:
                        print(f"   🎯 Row index: {first_row.get('row_index', 'N/A')}")
                
            except Exception as e:
                print(f"   ❌ Error: {e}")
        
        print("\n" + "="*80)
        print("COLUMN SPECIFICITY TESTS")
        print("="*80)
        
        column_tests = [
            ("get only student_id column", ["student_id"]),
            ("fetch student_id, age, gender columns", ["student_id", "age", "gender"]),
            ("show me all data", None),  # All columns
        ]
        
        for query, expected_cols in column_tests:
            print(f"\n📝 Query: '{query}'")
            print(f"   Expected columns: {expected_cols or 'all'}")
            
            try:
                config = ai_svc.parse_enhanced_fetch_query(dataset.id, query)
                result = api_svc.fetch_data_with_specificity(
                    dataset_id=dataset.id,
                    columns=config.get('columns'),
                    limit=3  # Just get 3 rows for testing
                )
                
                actual_cols = result['metadata']['columns']
                print(f"   ✅ Returned columns: {actual_cols}")
                print(f"   📊 {result['metadata']['returned_rows']} rows x {len(actual_cols)} columns")
                
            except Exception as e:
                print(f"   ❌ Error: {e}")
        
        print("\n" + "="*80)
        print("COMBINED SPECIFICITY TESTS")
        print("="*80)
        
        combined_tests = [
            "get student_id and gender for rows 5-10 where age > 20",
            "fetch first 20 rows with columns age, city_tier, ssc_percentage",
            "show me last 5 rows",
        ]
        
        for query in combined_tests:
            print(f"\n📝 Query: '{query}'")
            
            try:
                config = ai_svc.parse_enhanced_fetch_query(dataset.id, query)
                result = api_svc.fetch_data_with_specificity(
                    dataset_id=dataset.id,
                    columns=config.get('columns'),
                    filters=config.get('filters'),
                    limit=config.get('limit'),
                    offset=config.get('offset', 0)
                )
                
                print(f"   ✅ Success!")
                print(f"      • Rows: {result['metadata']['returned_rows']}")
                print(f"      • Columns: {len(result['metadata']['columns'])}")
                if result['metadata']['filters_applied']:
                    print(f"      • Filters: {result['metadata']['filters_applied']}")
                
            except Exception as e:
                print(f"   ❌ Error: {e}")
        
        print("\n" + "="*80)
        print("✅ ALL SPECIFIC FETCHING TESTS COMPLETED!")
        print("="*80)
    
    finally:
        db.close()

if __name__ == "__main__":
    test_specific_fetching()
