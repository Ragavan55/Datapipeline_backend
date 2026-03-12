"""
Test API endpoint generation and enhanced data fetching functionality
"""
import asyncio
from app.db.session import SessionLocal
from app.services.api_access import APIAccessService
from app.services.ai_service import AIService
from app.models.models import Dataset, DataRow
import json

async def test_api_functionality():
    db = SessionLocal()
    
    try:
        # Find a test dataset
        dataset = db.query(Dataset).first()
        
        if not dataset:
            print("❌ No dataset found. Please create a dataset first.")
            return
        
        print(f"✅ Testing with dataset: {dataset.name} (ID: {dataset.id})")
        print(f"   Rows: {db.query(DataRow).filter(DataRow.dataset_id == dataset.id).count()}")
        
        # Initialize services
        api_svc = APIAccessService(db)
        ai_svc = AIService(db)
        
        print("\n" + "="*80)
        print("TEST 1: AI Parsing - Enhanced Fetch Query")
        print("="*80)
        
        # Test enhanced fetch query parsing
        test_queries = [
            "fetch student_id, gender, age where age > 18 limit 10",
            "select all columns where age = 22",
            "query student_id, city_tier order by student_id"
        ]
        
        for query in test_queries:
            print(f"\n📝 Query: '{query}'")
            try:
                result = ai_svc.parse_enhanced_fetch_query(dataset.id, query)
                print(f"   Parsed:")
                print(f"   • Columns: {result.get('columns', 'all')}")
                print(f"   • Filters: {result.get('filters', 'none')}")
                print(f"   • Sort: {result.get('sort_by', 'none')} {result.get('sort_order', '')}")
                print(f"   • Limit: {result.get('limit', 'none')}")
            except Exception as e:
                print(f"   ❌ Error: {e}")
        
        print("\n" + "="*80)
        print("TEST 2: AI Parsing - API Endpoint Generation")
        print("="*80)
        
        # Test API endpoint generation parsing
        test_requests = [
            "generate api endpoint for student_id, gender, age columns",
            "create api key for this dataset valid for 48 hours",
            "give me api access to student_id, gender where age > 18 for 1 week"
        ]
        
        for request in test_requests:
            print(f"\n📝 Request: '{request}'")
            try:
                result = ai_svc.generate_api_endpoint_request(dataset.id, request)
                print(f"   Should generate: {result.get('should_generate')}")
                if result.get('should_generate'):
                    config = result.get('configuration', {})
                    print(f"   • Columns: {config.get('columns', 'all')}")
                    print(f"   • Filters: {config.get('filters', 'none')}")
                    print(f"   • Validity: {result.get('validity_hours', 24)} hours")
                    print(f"   • Max requests: {result.get('max_requests', 1000)}")
            except Exception as e:
                print(f"   ❌ Error: {e}")
        
        print("\n" + "="*80)
        print("TEST 3: Generate Actual API Key")
        print("="*80)
        
        # Generate an actual API key
        print("\n📝 Generating API key...")
        try:
            result = api_svc.generate_api_key(
                dataset_id=dataset.id,
                name=f"Test API for {dataset.name}",
                description="Generated during testing",
                allowed_columns=None,  # All columns
                filters=None,
                row_limit=100,
                validity_hours=24,
                max_requests=100
            )
            
            print(f"✅ API Key Generated Successfully!")
            print(f"\n📋 KEY DETAILS:")
            print(f"   API Key: {result['api_key']}")
            print(f"   Endpoint: {result['endpoint']}")
            print(f"   Valid for: {result['validity']['hours_valid']} hours")
            print(f"   Expires: {result['validity']['expires_at']}")
            
            print(f"\n⚙️  CONFIGURATION:")
            print(f"   Columns: {result['configuration']['allowed_columns']}")
            print(f"   Filters: {result['configuration']['filters']}")
            print(f"   Row limit: {result['configuration']['row_limit']}")
            print(f"   Max requests: {result['configuration']['max_requests']}")
            
            print(f"\n📖 USAGE:")
            print(f"   {result['usage']}")
            
            # Store the key for next test
            api_key_id = result['key_id']
            
            print("\n" + "="*80)
            print("TEST 4: Fetch Data with Specificity")
            print("="*80)
            
            # Try fetching data with different configurations
            fetch_tests = [
                {"columns": None, "limit": 5, "description": "First 5 rows, all columns"},
                {"columns": ["student_id", "gender", "age"], "limit": 3, "description": "3 rows, specific columns"},
            ]
            
            for test in fetch_tests:
                print(f"\n📝 Test: {test['description']}")
                try:
                    fetch_result = api_svc.fetch_data_with_specificity(
                        dataset_id=dataset.id,
                        columns=test.get('columns'),
                        limit=test.get('limit')
                    )
                    
                    print(f"   ✅ Returned {fetch_result['metadata']['returned_rows']} of {fetch_result['metadata']['total_rows']} rows")
                    
                    if fetch_result['data']:
                        print(f"   📊 Sample data (first row):")
                        first_row = fetch_result['data'][0]
                        for key, value in list(first_row.items())[:3]:  # Show first 3 fields
                            print(f"      • {key}: {value}")
                        if len(first_row) > 3:
                            print(f"      ... and {len(first_row) - 3} more fields")
                
                except Exception as e:
                    print(f"   ❌ Error: {e}")
            
            print("\n" + "="*80)
            print("✅ ALL TESTS COMPLETED!")
            print("="*80)
            
        except Exception as e:
            print(f"❌ Failed to generate API key: {e}")
            import traceback
            traceback.print_exc()
    
    finally:
        db.close()

if __name__ == "__main__":
    asyncio.run(test_api_functionality())
