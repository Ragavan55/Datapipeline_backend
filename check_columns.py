from app.db.session import SessionLocal
from app.models.models import Dataset
import json

db = SessionLocal()
dataset = db.query(Dataset).first()

if dataset:
    print(f"Dataset: {dataset.name}")
    print(f"ID: {dataset.id}")
    print("\nFirst 10 columns:")
    for i, col in enumerate(dataset.schema_json.get('columns', [])[:10]):
        print(f"  {i+1}. {col['name']} ({col.get('type', 'unknown')})")
else:
    print("No dataset found")

db.close()
