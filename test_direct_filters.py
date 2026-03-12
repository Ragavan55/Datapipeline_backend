"""
Test filter logic directly without AI parsing
"""

import pandas as pd
from app.services.api_access import APIAccessService
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.config import settings

# Database setup
DATABASE_URL = settings.DATABASE_URL
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine)

def test_simple_and_filter():
    """Test AND filter logic without AI parsing"""
    print("\n" + "="*80)
    print("TEST 1: AND Filter - Direct application")
    print("="*80)
    
    db = SessionLocal()
    api_service = APIAccessService(db)
    
    # Get a dataset
    from app.models.models import Dataset
    dataset = db.query(Dataset).first()
    if not dataset:
        print("❌ No dataset found")
        db.close()
        return
    
    dataset_id = str(dataset.id)
    
    # Test AND filter (old format - backwards compatible)
    filters = {
        "age": {"gt": 22},
        "city_tier": {"eq": 1}
    }
    
    print(f"📊 Dataset: {dataset.name}")
    print(f"🔍 Filters (AND): {filters}")
    
    result = api_service.fetch_data_with_specificity(
        dataset_id=dataset_id,
        filters=filters,
        limit=10
    )
    
    print(f"\n✅ Results:")
    print(f"   Total rows: {result['metadata']['total_rows']}")
    print(f"   Filtered rows: {result['metadata']['returned_rows']}")
    print(f"   Sample (first 3):")
    for i, row in enumerate(result['data'][:3], 1):
        age = row.get('age', 'N/A')
        city_tier = row.get('city_tier', 'N/A')
        print(f"   {i}. age={age}, city_tier={city_tier} | {row}")
    
    db.close()

def test_complex_or_filter():
    """Test OR filter logic with new format"""
    print("\n" + "="*80)
    print("TEST 2: OR Filter - New format with logic operators")
    print("="*80)
    
    db = SessionLocal()
    api_service = APIAccessService(db)
    
    from app.models.models import Dataset
    dataset = db.query(Dataset).first()
    if not dataset:
        print("❌ No dataset found")
        db.close()
        return
    
    dataset_id = str(dataset.id)
    
    # Test OR filter (new format)
    filters = {
        "age": [
            {"condition": {"gt": 22}, "logic": "or"}
        ],
        "city_tier": [
            {"condition": {"eq": 1}, "logic": "or"}
        ]
    }
    
    print(f"📊 Dataset: {dataset.name}")
    print(f"🔍 Filters (OR): {filters}")
    
    result = api_service.fetch_data_with_specificity(
        dataset_id=dataset_id,
        filters=filters,
        limit=10
    )
    
    print(f"\n✅ Results:")
    print(f"   Total rows: {result['metadata']['total_rows']}")
    print(f"   Filtered rows: {result['metadata']['returned_rows']}")
    print(f"   Sample (first 5):")
    for i, row in enumerate(result['data'][:5], 1):
        age = row.get('age', 'N/A')
        city_tier = row.get('city_tier', 'N/A')
        print(f"   {i}. age={age}, city_tier={city_tier}")
    
    db.close()

def test_multiple_fetches():
    """Test multiple fetches (first and last)"""
    print("\n" + "="*80)
    print("TEST 3: Multiple Fetches - First 5 AND Last 5 rows")
    print("="*80)
    
    db = SessionLocal()
    api_service = APIAccessService(db)
    
    from app.models.models import Dataset
    dataset = db.query(Dataset).first()
    if not dataset:
        print("❌ No dataset found")
        db.close()
        return
    
    dataset_id = str(dataset.id)
    
    # Multiple fetches configuration
    multiple_fetches = [
        {"limit": 5, "offset": 0, "position": "first"},
        {"limit": 5, "offset": -1, "position": "last"}
    ]
    
    print(f"📊 Dataset: {dataset.name}")
    print(f"🔍 Multiple Fetches: {multiple_fetches}")
    
    result = api_service.fetch_data_with_specificity(
        dataset_id=dataset_id,
        multiple_fetches=multiple_fetches
    )
    
    print(f"\n✅ Results:")
    print(f"   Total rows: {result['metadata']['total_rows']}")
    print(f"   Returned rows: {result['metadata']['returned_rows']}")
    print(f"   Multiple fetches applied: {result['metadata']['multiple_fetches']}")
    print(f"\n   First 5 rows:")
    for i, row in enumerate(result['data'][:5], 1):
        print(f"   {i}. {list(row.values())[:3]}...")
    print(f"\n   Last 5 rows:")
    for i, row in enumerate(result['data'][-5:], 1):
        print(f"   {i}. {list(row.values())[:3]}...")
    
    db.close()

def test_complex_query_with_columns():
    """Test multiple fetches with column selection"""
    print("\n" + "="*80)
    print("TEST 4: Multiple Fetches + Column Selection")
    print("="*80)
    
    db = SessionLocal()
    api_service = APIAccessService(db)
    
    from app.models.models import Dataset
    dataset = db.query(Dataset).first()
    if not dataset:
        print("❌ No dataset found")
        db.close()
        return
    
    dataset_id = str(dataset.id)
    
    # Multiple fetches with columns
    multiple_fetches = [
        {"limit": 3, "offset": 0, "position": "first"},
        {"limit": 3, "offset": -1, "position": "last"}
    ]
    columns = ["age", "city_tier", "gender"]
    
    print(f"📊 Dataset: {dataset.name}")
    print(f"🔍 Multiple Fetches: {multiple_fetches}")
    print(f"📋 Columns: {columns}")
    
    result = api_service.fetch_data_with_specificity(
        dataset_id=dataset_id,
        columns=columns,
        multiple_fetches=multiple_fetches
    )
    
    print(f"\n✅ Results:")
    print(f"   Returned rows: {result['metadata']['returned_rows']}")
    print(f"   Columns: {result['metadata']['columns']}")
    print(f"\n   Data:")
    for i, row in enumerate(result['data'], 1):
        print(f"   {i}. {row}")
    
    db.close()

if __name__ == "__main__":
    print("\n=== DIRECT FILTER TESTS (No AI parsing) ===")
    print("Testing filter logic and multiple fetches directly")
    
    test_simple_and_filter()
    test_complex_or_filter()
    test_multiple_fetches()
    test_complex_query_with_columns()
    
    print("\n" + "="*80)
    print("=== ALL DIRECT TESTS COMPLETED ===")
    print("="*80)
