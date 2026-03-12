from sqlalchemy.orm import Session
from app.models.models import Dataset, ProfileReport, QualityIssue, DataRow
from app.utils.logger import log_structured


class QualityAssessmentService:
    def __init__(self, db: Session, logger=None):
        self.db = db
        self.logger = logger

    def assess(self, dataset: Dataset, profile: ProfileReport = None):
        """Assess data quality issues in the dataset"""
        # Clear existing quality issues for this dataset
        self.db.query(QualityIssue).filter(QualityIssue.dataset_id == dataset.id).delete()
        
        rows = self.db.query(DataRow).filter(DataRow.dataset_id == dataset.id).all()
        
        if not rows:
            self.db.commit()
            return
        
        # Detect duplicates
        seen = set()
        duplicate_count = 0
        for r in rows:
            if not r.data:
                continue
            # Create a hashable key from the row data
            key = tuple(sorted((str(k), str(v)) for k, v in r.data.items()))
            if key in seen:
                qi = QualityIssue(
                    dataset_id=dataset.id, 
                    issue_type="duplicate", 
                    row_identifier=r.id, 
                    severity="warning", 
                    details_json={"row_index": r.row_index, "message": "Duplicate row detected"}
                )
                self.db.add(qi)
                duplicate_count += 1
            else:
                seen.add(key)

        # Detect missing values
        missing_count = 0
        for r in rows:
            if not r.data:
                continue
            for col, val in r.data.items():
                if val is None or (isinstance(val, str) and val.strip() == ""):
                    qi = QualityIssue(
                        dataset_id=dataset.id, 
                        issue_type="missing_value", 
                        column_name=col, 
                        row_identifier=r.id, 
                        severity="info", 
                        details_json={"row_index": r.row_index, "column": col}
                    )
                    self.db.add(qi)
                    missing_count += 1
        
        # Detect outliers from profile if available
        if profile and profile.summary_stats_json:
            outlier_count = 0
            columns_info = profile.summary_stats_json.get("columns", {})
            for col, col_stats in columns_info.items():
                if col_stats.get("is_numeric") and col_stats.get("stdev"):
                    mean = col_stats.get("mean", 0)
                    stdev = col_stats.get("stdev", 0)
                    threshold = 3  # 3 standard deviations
                    
                    for r in rows:
                        if not r.data:
                            continue
                        val = r.data.get(col)
                        if val is not None:
                            try:
                                num_val = float(val)
                                if abs(num_val - mean) > threshold * stdev:
                                    qi = QualityIssue(
                                        dataset_id=dataset.id,
                                        issue_type="outlier",
                                        column_name=col,
                                        row_identifier=r.id,
                                        severity="warning",
                                        details_json={
                                            "row_index": r.row_index,
                                            "column": col,
                                            "value": num_val,
                                            "mean": mean,
                                            "stdev": stdev
                                        }
                                    )
                                    self.db.add(qi)
                                    outlier_count += 1
                            except (ValueError, TypeError):
                                pass

        self.db.commit()
        log_structured(
            self.logger or __import__("logging").getLogger(__name__), 
            "quality_assessed", 
            dataset_id=dataset.id,
            duplicates=duplicate_count,
            missing_values=missing_count
        )
