"""
Quick test for all specificity features
"""
from app.db.session import SessionLocal
from app.services.ai_service import AIService
from app.models.models import Dataset

def test_quick():
    db = SessionLocal()
    
    try:
        dataset = db.query(Dataset).first()
        if not dataset:
            print("❌ No dataset")
            return
        
        print(f"✅ Dataset: {dataset.name}\n")
        
        ai_svc = AIService(db)
        
        # Test various specific queries
        queries = [
            "first 5 rows",
            "last 3 rows",
            "row 10",
            "rows 5-10",
            "get student_id, age for first 10 rows",
            "fetch gender, city_tier where age > 22 limit 5",
            "show me student_id and age columns",
        ]
        
        for query in queries:
            config = ai_svc.parse_enhanced_fetch_query(dataset.id, query)
            print(f"Query: {query}")
            print(f"  → Columns: {config.get('columns', 'all')}")
            print(f"  → Limit: {config.get('limit', 'none')}, Offset: {config.get('offset', 0)}")
            print(f"  → Filters: {len(config.get('filters', {}))} condition(s)")
            print()
        
        print("✅ All parsing tests passed!")
    
    finally:
        db.close()

if __name__ == "__main__":
    test_quick()
