"""Test dynamic table creation to debug the error"""
from app.db.session import SessionLocal, init_db
from app.models.models import Dataset, DataRow
from app.services.dynamic_tables import DynamicTableService
import traceback

init_db()
db = SessionLocal()

try:
    # List all datasets
    datasets = db.query(Dataset).all()
    print(f"Found {len(datasets)} datasets\n")
    
    for ds in datasets:
        print(f"Dataset: {ds.id}")
        print(f"  Name: {ds.name}")
        print(f"  Rows: {ds.row_count}")
        print(f"  Has schema: {bool(ds.schema_json)}")
        
        if ds.schema_json:
            dyn_table = ds.schema_json.get('dynamic_table', 'NONE')
            col_mapping = ds.schema_json.get('column_mapping', {})
            columns = ds.schema_json.get('columns', [])
            print(f"  Dynamic table: {dyn_table}")
            print(f"  Column mapping: {col_mapping}")
            print(f"  Schema columns: {[c.get('name') for c in columns]}")
        
        # Check rows
        row_count = db.query(DataRow).filter(DataRow.dataset_id == ds.id).count()
        sample = db.query(DataRow).filter(DataRow.dataset_id == ds.id).first()
        print(f"  Actual rows in DB: {row_count}")
        if sample:
            print(f"  Sample data keys: {list(sample.data.keys()) if sample.data else 'NONE'}")
            print(f"  Sample parent_data keys: {list(sample.parent_data.keys()) if sample.parent_data else 'NONE'}")
        
        # Check if dynamic table exists
        dyn_svc = DynamicTableService(db)
        has_table = dyn_svc.has_dynamic_table(ds.id)
        print(f"  Has dynamic table: {has_table}")
        
        # Try to create dynamic table
        print(f"  Attempting to create dynamic table...")
        try:
            result = dyn_svc.create_table_for_dataset(ds.id, force_recreate=True)
            print(f"  Result: success={result.get('success')}")
            if result.get('success'):
                print(f"  Table name: {result.get('table_name')}")
                print(f"  Rows inserted: {result.get('rows_inserted')}")
                print(f"  Columns: {result.get('columns')}")
            else:
                print(f"  Error: {result.get('error')}")
        except Exception as e:
            print(f"  EXCEPTION: {e}")
            traceback.print_exc()
        
        print()
finally:
    db.close()
