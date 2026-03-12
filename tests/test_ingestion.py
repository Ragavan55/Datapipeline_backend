from app.services.ingestion import DataIngestionService
from app.models.models import Dataset
import io


def test_create_dataset(test_db):
    svc = DataIngestionService(test_db)
    ds = svc.create_dataset(name="test", source_type="upload", original_format="csv")
    assert ds.id is not None
    assert ds.name == "test"


def test_ingest_csv(test_db):
    svc = DataIngestionService(test_db)
    ds = svc.create_dataset(name="csv_test", source_type="upload", original_format="csv")
    csv_content = b"name,age\nAlice,30\nBob,25"
    job = svc.ingest_from_file(ds, csv_content, "test.csv")
    assert job.status.value == "completed"
    assert ds.row_count == 2
