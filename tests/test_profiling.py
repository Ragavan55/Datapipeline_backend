from app.services.profiling import DataProfilingService
from app.services.ingestion import DataIngestionService


def test_profile_dataset(test_db):
    ing = DataIngestionService(test_db)
    ds = ing.create_dataset(name="profile_test", source_type="upload", original_format="csv")
    csv_content = b"name,age\nAlice,30\nBob,25\nCharlie,30"
    ing.ingest_from_file(ds, csv_content, "test.csv")

    svc = DataProfilingService(test_db)
    report = svc.profile_dataset(ds)
    assert report is not None
    assert "columns" in report.summary_stats_json
