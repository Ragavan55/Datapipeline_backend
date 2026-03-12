"""
Test advanced query capabilities including:
- Complex AND/OR filters
- Combined row patterns (first and last)
- Multiple conditions with logical operators
"""

import asyncio
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.config import settings
from app.services.ai_service import AIService
from app.services.api_access import APIAccessService

# Database setup
DATABASE_URL = settings.DATABASE_URL
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine)

async def test_or_filters():
    """Test OR filter logic: age > 22 OR city_tier = 1"""
    print("\n" + "="*80)
    print("TEST 1: OR Filters - 'show rows where age > 22 OR city_tier = 1'")
    print("="*80)
    
    db = SessionLocal()
    ai_service = AIService(db)
    api_service = APIAccessService(db)
    
    # Get a dataset
    from app.models.models import Dataset
    dataset = db.query(Dataset).first()
    if not dataset:
        print("❌ No dataset found")
        db.close()
        return
    
    dataset_id = str(dataset.id)
    query = "show rows where age > 22 OR city_tier = 1"
    
    print(f"📊 Dataset: {dataset.name}")
    print(f"🔍 Query: {query}")
    
    # Parse the query
    config = ai_service.parse_enhanced_fetch_query(dataset_id, query)
    print(f"\n📝 Parsed Configuration:")
    print(f"   Filters: {config.get('filters')}")
    print(f"   Filter Logic: {config.get('filter_logic')}")
    
    # Execute the fetch
    result = api_service.fetch_data_with_specificity(
        dataset_id=dataset_id,
        columns=config.get("columns"),
        filters=config.get("filters"),
        sort_by=config.get("sort_by"),
        sort_order=config.get("sort_order", "asc"),
        limit=config.get("limit"),
        offset=config.get("offset", 0),
        aggregate=config.get("aggregate"),
        multiple_fetches=config.get("multiple_fetches")
    )
    
    print(f"\n✅ Results:")
    print(f"   Total rows in dataset: {result['metadata']['total_rows']}")
    print(f"   Rows matching OR condition: {result['metadata']['returned_rows']}")
    print(f"\n   Sample data (first 3 rows):")
    for i, row in enumerate(result['data'][:3], 1):
        print(f"   {i}. {row}")
    
    db.close()

async def test_and_filters():
    """Test AND filter logic: age > 22 AND city_tier = 1"""
    print("\n" + "="*80)
    print("TEST 2: AND Filters - 'show rows where age > 22 AND city_tier = 1'")
    print("="*80)
    
    db = SessionLocal()
    ai_service = AIService(db)
    api_service = APIAccessService(db)
    
    from app.models.models import Dataset
    dataset = db.query(Dataset).first()
    if not dataset:
        print("❌ No dataset found")
        db.close()
        return
    
    dataset_id = str(dataset.id)
    query = "show rows where age > 22 AND city_tier = 1"
    
    print(f"📊 Dataset: {dataset.name}")
    print(f"🔍 Query: {query}")
    
    config = ai_service.parse_enhanced_fetch_query(dataset_id, query)
    print(f"\n📝 Parsed Configuration:")
    print(f"   Filters: {config.get('filters')}")
    print(f"   Filter Logic: {config.get('filter_logic')}")
    
    result = api_service.fetch_data_with_specificity(
        dataset_id=dataset_id,
        columns=config.get("columns"),
        filters=config.get("filters"),
        sort_by=config.get("sort_by"),
        sort_order=config.get("sort_order", "asc"),
        limit=config.get("limit"),
        offset=config.get("offset", 0),
        aggregate=config.get("aggregate"),
        multiple_fetches=config.get("multiple_fetches")
    )
    
    print(f"\n✅ Results:")
    print(f"   Total rows in dataset: {result['metadata']['total_rows']}")
    print(f"   Rows matching AND condition: {result['metadata']['returned_rows']}")
    print(f"\n   Sample data (first 3 rows):")
    for i, row in enumerate(result['data'][:3], 1):
        print(f"   {i}. {row}")
    
    db.close()

async def test_first_and_last():
    """Test combined row patterns: first 5 and last 5 rows"""
    print("\n" + "="*80)
    print("TEST 3: Combined Row Patterns - 'show first 5 and last 5 rows'")
    print("="*80)
    
    db = SessionLocal()
    ai_service = AIService(db)
    api_service = APIAccessService(db)
    
    from app.models.models import Dataset
    dataset = db.query(Dataset).first()
    if not dataset:
        print("❌ No dataset found")
        db.close()
        return
    
    dataset_id = str(dataset.id)
    query = "show first 5 and last 5 rows"
    
    print(f"📊 Dataset: {dataset.name}")
    print(f"🔍 Query: {query}")
    
    config = ai_service.parse_enhanced_fetch_query(dataset_id, query)
    print(f"\n📝 Parsed Configuration:")
    print(f"   Multiple Fetches: {config.get('multiple_fetches')}")
    print(f"   Limit: {config.get('limit')}")
    print(f"   Offset: {config.get('offset')}")
    
    result = api_service.fetch_data_with_specificity(
        dataset_id=dataset_id,
        columns=config.get("columns"),
        filters=config.get("filters"),
        sort_by=config.get("sort_by"),
        sort_order=config.get("sort_order", "asc"),
        limit=config.get("limit"),
        offset=config.get("offset", 0),
        aggregate=config.get("aggregate"),
        multiple_fetches=config.get("multiple_fetches")
    )
    
    print(f"\n✅ Results:")
    print(f"   Total rows in dataset: {result['metadata']['total_rows']}")
    print(f"   Rows returned (first + last): {result['metadata']['returned_rows']}")
    print(f"\n   Data preview:")
    print(f"   First 5 rows:")
    for i, row in enumerate(result['data'][:5], 1):
        print(f"   {i}. {row}")
    print(f"\n   Last 5 rows:")
    for i, row in enumerate(result['data'][-5:], 1):
        print(f"   {i}. {row}")
    
    db.close()

async def test_complex_with_columns():
    """Test combined patterns with column selection"""
    print("\n" + "="*80)
    print("TEST 4: Complex Query - 'show first 10 and last 10 rows with age and city_tier'")
    print("="*80)
    
    db = SessionLocal()
    ai_service = AIService(db)
    api_service = APIAccessService(db)
    
    from app.models.models import Dataset
    dataset = db.query(Dataset).first()
    if not dataset:
        print("❌ No dataset found")
        db.close()
        return
    
    dataset_id = str(dataset.id)
    query = "show first 10 and last 10 rows with age and city_tier columns"
    
    print(f"📊 Dataset: {dataset.name}")
    print(f"🔍 Query: {query}")
    
    config = ai_service.parse_enhanced_fetch_query(dataset_id, query)
    print(f"\n📝 Parsed Configuration:")
    print(f"   Columns: {config.get('columns')}")
    print(f"   Multiple Fetches: {config.get('multiple_fetches')}")
    
    result = api_service.fetch_data_with_specificity(
        dataset_id=dataset_id,
        columns=config.get("columns"),
        filters=config.get("filters"),
        sort_by=config.get("sort_by"),
        sort_order=config.get("sort_order", "asc"),
        limit=config.get("limit"),
        offset=config.get("offset", 0),
        aggregate=config.get("aggregate"),
        multiple_fetches=config.get("multiple_fetches")
    )
    
    print(f"\n✅ Results:")
    print(f"   Total rows in dataset: {result['metadata']['total_rows']}")
    print(f"   Rows returned: {result['metadata']['returned_rows']}")
    print(f"   Columns: {result['metadata']['columns']}")
    print(f"\n   Sample data (first 5):")
    for i, row in enumerate(result['data'][:5], 1):
        print(f"   {i}. {row}")
    
    db.close()

async def test_complex_or_with_in():
    """Test complex OR with IN operator"""
    print("\n" + "="*80)
    print("TEST 5: Complex OR with IN - 'show rows where age in (22, 23, 24) OR city_tier = 2'")
    print("="*80)
    
    db = SessionLocal()
    ai_service = AIService(db)
    api_service = APIAccessService(db)
    
    from app.models.models import Dataset
    dataset = db.query(Dataset).first()
    if not dataset:
        print("❌ No dataset found")
        db.close()
        return
    
    dataset_id = str(dataset.id)
    query = "show rows where age in (22, 23, 24) OR city_tier = 2"
    
    print(f"📊 Dataset: {dataset.name}")
    print(f"🔍 Query: {query}")
    
    config = ai_service.parse_enhanced_fetch_query(dataset_id, query)
    print(f"\n📝 Parsed Configuration:")
    print(f"   Filters: {config.get('filters')}")
    print(f"   Filter Logic: {config.get('filter_logic')}")
    
    result = api_service.fetch_data_with_specificity(
        dataset_id=dataset_id,
        columns=config.get("columns"),
        filters=config.get("filters"),
        sort_by=config.get("sort_by"),
        sort_order=config.get("sort_order", "asc"),
        limit=10,  # Limit to 10 for display
        offset=config.get("offset", 0),
        aggregate=config.get("aggregate"),
        multiple_fetches=config.get("multiple_fetches")
    )
    
    print(f"\n✅ Results:")
    print(f"   Total rows in dataset: {result['metadata']['total_rows']}")
    print(f"   Rows matching condition: {result['metadata']['returned_rows']}")
    print(f"\n   Sample data (first 5):")
    for i, row in enumerate(result['data'][:5], 1):
        print(f"   {i}. {row}")
    
    db.close()

async def main():
    """Run all tests"""
    print("\n🚀 ADVANCED QUERY TESTS")
    print("Testing complex filters, OR logic, and combined row patterns")
    
    await test_or_filters()
    await test_and_filters()
    await test_first_and_last()
    await test_complex_with_columns()
    await test_complex_or_with_in()
    
    print("\n" + "="*80)
    print("✅ ALL TESTS COMPLETED")
    print("="*80)

if __name__ == "__main__":
    asyncio.run(main())
