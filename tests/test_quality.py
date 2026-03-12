from app.services.quality import QualityAssessmentService
from app.services.ingestion import DataIngestionService
from app.models.models import QualityIssue


def test_quality_assessment(test_db):
    ing = DataIngestionService(test_db)
    ds = ing.create_dataset(name="quality_test", source_type="upload", original_format="csv")
    csv_content = b"name,age\nAlice,30\nAlice,30\nBob,"
    ing.ingest_from_file(ds, csv_content, "test.csv")

    svc = QualityAssessmentService(test_db)
    svc.assess(ds)

    issues = test_db.query(QualityIssue).filter(QualityIssue.dataset_id == ds.id).all()
    # should detect duplicate and missing value
    assert len(issues) > 0
