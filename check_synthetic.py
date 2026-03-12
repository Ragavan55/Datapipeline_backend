"""Check which dataset is the synthetic_dataset and its state"""
from app.db.session import SessionLocal, init_db
from app.models.models import Dataset, DataRow
from app.services.dynamic_tables import DynamicTableService
import json

init_db()
db = SessionLocal()

try:
    datasets = db.query(Dataset).all()
    for ds in datasets:
        if 'synthetic' in ds.name.lower():
            print(f"=== SYNTHETIC DATASET ===")
            print(f"ID: {ds.id}")
            print(f"Name: {ds.name}")
            print(f"Rows: {ds.row_count}")
            print(f"Schema JSON:")
            print(json.dumps(ds.schema_json, indent=2)[:2000] if ds.schema_json else "NONE")
            
            dyn_svc = DynamicTableService(db)
            has_table = dyn_svc.has_dynamic_table(ds.id)
            print(f"\nHas dynamic table: {has_table}")
            
            if has_table:
                info = dyn_svc.get_table_info(ds.id)
                print(f"Table info: {json.dumps(info, indent=2)[:1000]}")
            
            # Check if schema_json has the dynamic_table key
            if ds.schema_json:
                dt = ds.schema_json.get('dynamic_table')
                cm = ds.schema_json.get('column_mapping')
                print(f"\nschema_json.dynamic_table = {dt}")
                print(f"schema_json.column_mapping = {cm}")
            
            print()
finally:
    db.close()
