"""
Test AI fixes: timeout handling, auto-table creation, and fallbacks
"""
import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

from app.db.session import get_db
from app.services.ai_service import AIService
from app.services.dynamic_tables import DynamicTableService
from app.models.models import Dataset, DataRow
import time


def test_ai_fixes():
    """Test the AI system fixes"""
    print("=" * 70)
    print("🧪 Testing AI System Fixes")
    print("=" * 70)
    
    db = next(get_db())
    
    try:
        # Create test dataset
        print("\n📝 Step 1: Creating test dataset...")
        dataset = Dataset(
            name="Test AI Fixes",
            description="Testing AI timeouts and fallbacks",
            source_type="test",
            row_count=3,
            schema_json={
                "columns": [
                    {"name": "id", "type": "integer"},
                    {"name": "name", "type": "string"},
                    {"name": "value", "type": "integer"}
                ]
            }
        )
        db.add(dataset)
        db.commit()
        db.refresh(dataset)
        print(f"✅ Dataset created: {dataset.id}")
        
        # Add sample data
        test_data = [
            {"id": 1, "name": "Alice", "value": 100},
            {"id": 2, "name": "Bob", "value": 200},
            {"id": 3, "name": "Charlie", "value": 300}
        ]
        
        for idx, data in enumerate(test_data):
            row = DataRow(
                dataset_id=dataset.id,
                row_index=idx,
                parent_data=data.copy(),
                data=data.copy()
            )
            db.add(row)
        db.commit()
        print(f"✅ Added {len(test_data)} rows")
        
        # Initialize services
        print("\n🔧 Step 2: Initializing services...")
        ai_svc = AIService(db)
        dyn_svc = DynamicTableService(db)
        print("✅ Services ready")
        
        # Test 1: Auto-create dynamic table
        print("\n🔬 TEST 1: Auto-create dynamic table")
        print("-----------------------------------")
        start = time.time()
        table_result = ai_svc.ensure_dynamic_table(dataset.id)
        elapsed = time.time() - start
        
        if table_result.get("success"):
            print(f"✅ Dynamic table created in {elapsed:.2f}s")
            print(f"   Table: {table_result.get('table_name', 'N/A')}")
        else:
            print(f"❌ Failed: {table_result.get('error')}")
        
        # Test 2: SQL generation with timeout
        print("\n🔬 TEST 2: SQL generation with fast timeout")
        print("-------------------------------------------")
        test_query = "show first 2 rows"
        start = time.time()
        sql_result = ai_svc.generate_sql_from_natural_language(dataset.id, test_query)
        elapsed = time.time() - start
        
        print(f"⏱️  SQL generation took {elapsed:.2f}s")
        if sql_result.get("success"):
            print(f"✅ Generated SQL: {sql_result['sql_query']}")
            print(f"   Method: {sql_result.get('generated_by', 'unknown')}")
        else:
            print(f"❌ Failed: {sql_result.get('error')}")
        
        # Test 3: Execute SQL
        if sql_result.get("success"):
            print("\n🔬 TEST 3: Execute generated SQL")
            print("--------------------------------")
            exec_result = dyn_svc.execute_raw_sql(
                dataset.id,
                sql_result['sql_query'],
                allow_modifications=False
            )
            
            if exec_result.get("success"):
                data = exec_result.get("data", [])
                print(f"✅ Query executed: {len(data)} rows")
                if data:
                    print(f"   First row: {data[0]}")
            else:
                print(f"❌ Execution failed: {exec_result.get('error')}")
        
        # Test 4: Modification with child sync
        print("\n🔬 TEST 4: Modification with child data sync")
        print("--------------------------------------------")
        update_query = "update value to 999 where id = 1"
        sql_result = ai_svc.generate_sql_from_natural_language(dataset.id, update_query)
        
        if sql_result.get("success"):
            print(f"✅ Update SQL: {sql_result['sql_query']}")
            
            exec_result = dyn_svc.execute_raw_sql(
                dataset.id,
                sql_result['sql_query'],
                allow_modifications=True
            )
            
            if exec_result.get("success"):
                print(f"✅ Modification successful!")
                print(f"   Rows affected: {exec_result.get('rows_affected', 0)}")
                print(f"   Child data synced: {exec_result.get('child_data_synced', 0)}")
                
                # Verify child data
                row = db.query(DataRow).filter(
                    DataRow.dataset_id == dataset.id,
                    DataRow.row_index == 0
                ).first()
                
                if row and row.data:
                    print(f"   Child data value: {row.data.get('value')}")
                    if row.data.get('value') == 999:
                        print("   ✅ Child data sync verified!")
                    else:
                        print("   ⚠️  Child data not synced correctly")
            else:
                print(f"❌ Execution failed: {exec_result.get('error')}")
        
        print("\n" + "=" * 70)
        print("✅ ALL TESTS COMPLETE")
        print("=" * 70)
        
        # Cleanup
        print("\n🧹 Cleaning up...")
        table_info = dyn_svc.get_table_info(dataset.id)
        if table_info.get("table_name"):
            from sqlalchemy.sql import text
            db.execute(text(f'DROP TABLE IF EXISTS "{table_info["table_name"]}"'))
        db.query(DataRow).filter(DataRow.dataset_id == dataset.id).delete()
        db.query(Dataset).filter(Dataset.id == dataset.id).delete()
        db.commit()
        print("✅ Cleanup complete")
        
    except Exception as e:
        print(f"\n❌ TEST FAILED: {e}")
        import traceback
        traceback.print_exc()
        db.rollback()
    finally:
        db.close()


if __name__ == "__main__":
    test_ai_fixes()
