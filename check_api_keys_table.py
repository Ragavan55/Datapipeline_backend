from app.db.session import SessionLocal
from sqlalchemy import inspect

db = SessionLocal()
inspector = inspect(db.bind)

if 'temporary_api_keys' in inspector.get_table_names():
    print("✅ temporary_api_keys table exists")
    print("\nColumns:")
    for col in inspector.get_columns('temporary_api_keys'):
        print(f"  • {col['name']}: {col['type']}")
else:
    print("❌ temporary_api_keys table does NOT exist")

db.close()
