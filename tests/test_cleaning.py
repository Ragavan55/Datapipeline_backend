from app.services.cleaning import DataCleaningEngine
from app.services.ingestion import DataIngestionService
from app.models.models import CleaningRule


def test_drop_duplicates(test_db):
    ing = DataIngestionService(test_db)
    ds = ing.create_dataset(name="clean_test", source_type="upload", original_format="csv")
    csv_content = b"email,name\nalice@test.com,Alice\nalice@test.com,Alice\nbob@test.com,Bob"
    ing.ingest_from_file(ds, csv_content, "test.csv")

    rule = CleaningRule(dataset_id=ds.id, name="drop_dup", rule_type="drop_duplicates", rule_definition_json={"keys": ["email"]})
    test_db.add(rule)
    test_db.commit()

    cleaner = DataCleaningEngine(test_db)
    actions = cleaner.apply_rule(ds, rule)
    assert len(actions) > 0
