"""Test the ensure_dynamic_table + execute_raw_sql flow for the user's dataset"""
from app.db.session import SessionLocal, init_db
from app.models.models import Dataset, DataRow
from app.services.ai_service import AIService
from app.services.dynamic_tables import DynamicTableService
import json

init_db()
db = SessionLocal()

try:
    # The user's dataset (1125 rows)
    dataset_id = "595b2056-7bbe-4bb6-9181-e08a8581690b"
    
    ai_svc = AIService(db)
    dyn_svc = DynamicTableService(db)
    
    # Step 1: Ensure dynamic table
    print("=== Step 1: ensure_dynamic_table ===")
    result = ai_svc.ensure_dynamic_table(dataset_id)
    print(f"Result: {json.dumps(result, indent=2)}")
    
    # Check schema_json after
    ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    print(f"\nschema_json.dynamic_table = {ds.schema_json.get('dynamic_table')}")
    print(f"schema_json.column_mapping = {ds.schema_json.get('column_mapping')}")
    
    # Step 2: Get table info
    print("\n=== Step 2: get_table_info ===")
    info = dyn_svc.get_table_info(dataset_id)
    print(f"Table info: {json.dumps(info, indent=2)}")
    
    # Step 3: Try a SELECT query
    print("\n=== Step 3: execute_raw_sql (SELECT) ===")
    table_name = info.get("table_name", "")
    sql = f'SELECT * FROM "{table_name}" LIMIT 5'
    exec_result = dyn_svc.execute_raw_sql(dataset_id, sql, allow_modifications=False)
    print(f"Success: {exec_result.get('success')}")
    print(f"Row count: {exec_result.get('row_count')}")
    if exec_result.get('data'):
        print(f"First row keys: {list(exec_result['data'][0].keys())}")
        print(f"First row: {exec_result['data'][0]}")
    else:
        print(f"Error: {exec_result.get('error')}")
    
    # Step 4: Try an UPDATE query
    print("\n=== Step 4: execute_raw_sql (UPDATE) ===")
    sql = f'UPDATE "{table_name}" SET "discount" = 99 WHERE "discount" > 40'
    exec_result = dyn_svc.execute_raw_sql(dataset_id, sql, allow_modifications=True)
    print(f"Success: {exec_result.get('success')}")
    print(f"Rows affected: {exec_result.get('rows_affected')}")
    print(f"Child synced: {exec_result.get('child_data_synced')}")
    if exec_result.get('error'):
        print(f"Error: {exec_result.get('error')}")
    
    print("\n✅ All steps completed!")
    
except Exception as e:
    print(f"ERROR: {e}")
    import traceback
    traceback.print_exc()
finally:
    db.close()
