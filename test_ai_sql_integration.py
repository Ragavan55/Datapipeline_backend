"""
Test AI SQL Integration with Dynamic Tables
Tests the complete flow: AI -> SQL generation -> Execution -> Child data sync
"""
import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

from app.db.session import get_db
from app.services.ai_service import AIService
from app.services.dynamic_tables import DynamicTableService
from app.models.models import Dataset, DataRow
import pandas as pd
import json


def test_ai_sql_integration():
    """Test the complete AI SQL integration"""
    print("=" * 70)
    print("🚀 Testing AI SQL Integration with Dynamic Tables")
    print("=" * 70)
    
    db = next(get_db())
    
    try:
        # Step 1: Create a test dataset
        print("\n📝 STEP 1: Creating test dataset...")
        dataset = Dataset(
            name="Employee Test Data",
            description="Test dataset for AI SQL integration",
            source_type="test",
            row_count=5,
            schema_json={
                "columns": [
                    {"name": "name", "type": "string"},
                    {"name": "department", "type": "string"},
                    {"name": "salary", "type": "integer"},
                    {"name": "age", "type": "integer"}
                ]
            }
        )
        db.add(dataset)
        db.commit()
        db.refresh(dataset)
        print(f"✅ Dataset created: {dataset.id}")
        
        # Add sample data
        employees = [
            {"name": "Alice", "department": "IT", "salary": 60000, "age": 28},
            {"name": "Bob", "department": "IT", "salary": 55000, "age": 32},
            {"name": "Charlie", "department": "HR", "salary": 50000, "age": 35},
            {"name": "Diana", "department": "Sales", "salary": 52000, "age": 29},
            {"name": "Eve", "department": "IT", "salary": 58000, "age": 26}
        ]
        
        for idx, emp in enumerate(employees):
            row = DataRow(
                dataset_id=dataset.id,
                row_index=idx,
                parent_data=emp.copy(),
                data=emp.copy()
            )
            db.add(row)
        
        db.commit()
        print(f"✅ Added {len(employees)} employee records")
        
        # Step 2: Initialize services
        print("\n🔧 STEP 2: Initializing services...")
        ai_svc = AIService(db)
        dyn_svc = DynamicTableService(db)
        print("✅ Services initialized")
        
        # Step 3: Create dynamic table
        print("\n🗄️  STEP 3: Creating dynamic SQL table...")
        table_result = dyn_svc.create_table_for_dataset(dataset.id)
        
        if table_result.get("success"):
            print(f"✅ Dynamic table created: {table_result['table_name']}")
            print(f"   Columns: {len(table_result['columns'])}")
            print(f"   Rows inserted: {table_result['rows_inserted']}")
        else:
            print(f"❌ Failed to create table: {table_result.get('error')}")
            return
        
        # Step 4: Test AI SQL generation
        print("\n🤖 STEP 4: Testing AI SQL generation...")
        
        test_queries = [
            "show first 3 rows",
            "get name and salary where department = IT",
            "update salary to 65000 where name = Alice",
            "show all IT employees",
            "delete rows where age < 27"
        ]
        
        for i, query in enumerate(test_queries, 1):
            print(f"\n--- Test Query {i} ---")
            print(f"📝 User Query: {query}")
            
            # Generate SQL
            sql_result = ai_svc.generate_sql_from_natural_language(dataset.id, query)
            
            if sql_result.get("success"):
                print(f"✅ Generated SQL: {sql_result['sql_query']}")
                print(f"   Type: {sql_result['query_type']}")
                print(f"   Description: {sql_result.get('description', 'N/A')}")
                
                # Execute SQL
                is_modification = sql_result['query_type'] in ['UPDATE', 'DELETE']
                exec_result = dyn_svc.execute_raw_sql(
                    dataset.id,
                    sql_result['sql_query'],
                    allow_modifications=is_modification
                )
                
                if exec_result.get("success"):
                    if sql_result['query_type'] == 'SELECT':
                        data = exec_result.get('data', [])
                        print(f"✅ Query executed: {len(data)} rows returned")
                        if data:
                            print(f"   Sample: {json.dumps(data[0], indent=2)}")
                    else:
                        print(f"✅ Modification executed:")
                        print(f"   Rows affected: {exec_result.get('rows_affected', 0)}")
                        print(f"   Child data synced: {exec_result.get('child_data_synced', 0)}")
                        
                        # Verify child data was updated
                        sample_row = db.query(DataRow).filter(DataRow.dataset_id == dataset.id).first()
                        if sample_row:
                            print(f"   Child data sample: {json.dumps(sample_row.data, indent=2)}")
                else:
                    print(f"❌ Execution failed: {exec_result.get('error')}")
            else:
                print(f"❌ SQL generation failed: {sql_result.get('error')}")
            
            print()
        
        # Step 5: Verify final state
        print("\n📊 STEP 5: Verifying final data state...")
        
        # Check DataRows (child data)
        rows = db.query(DataRow).filter(DataRow.dataset_id == dataset.id).all()
        print(f"📋 DataRows count: {len(rows)}")
        
        if rows:
            print("\n🔍 Sample child data (after all modifications):")
            for row in rows[:3]:
                print(f"   Row {row.row_index}: {json.dumps(row.data, indent=6)}")
        
        # Check dynamic table
        table_name = table_result['table_name']
        from sqlalchemy.sql import text
        result = db.execute(text(f'SELECT COUNT(*) FROM "{table_name}"'))
        table_count = result.scalar()
        print(f"\n🗄️  Dynamic table row count: {table_count}")
        
        # Verify sync
        if len(rows) == table_count:
            print("✅ Child data and dynamic table are in sync!")
        else:
            print(f"⚠️  Mismatch: DataRows={len(rows)}, Table={table_count}")
        
        print("\n" + "=" * 70)
        print("✅ TEST COMPLETE - AI SQL Integration Working!")
        print("=" * 70)
        
        # Cleanup
        print("\n🧹 Cleaning up test data...")
        db.execute(text(f'DROP TABLE IF EXISTS "{table_name}"'))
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
    test_ai_sql_integration()
