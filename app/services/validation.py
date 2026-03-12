from sqlalchemy.orm import Session
from app.models.extended_models import ValidationRule, QualityScore
from app.models.models import Dataset, DataRow, QualityIssue
from typing import List, Dict, Any
import re


class ValidationService:
    """Data validation and quality scoring"""
    
    def __init__(self, db: Session):
        self.db = db

    def validate_dataset(self, dataset: Dataset) -> List[QualityIssue]:
        """Run all validation rules against dataset"""
        issues = []
        rules = self.db.query(ValidationRule).filter(
            (ValidationRule.dataset_id == dataset.id) | (ValidationRule.dataset_id == None),
            ValidationRule.is_active == True
        ).all()

        rows = self.db.query(DataRow).filter(DataRow.dataset_id == dataset.id).all()

        for rule in rules:
            for row in rows:
                if not self._validate_row(row, rule):
                    issue = QualityIssue(
                        dataset_id=dataset.id,
                        issue_type=f"validation_failed_{rule.rule_type}",
                        column_name=rule.column_name,
                        row_identifier=row.id,
                        severity=rule.severity,
                        details_json={"rule": rule.name, "rule_type": rule.rule_type}
                    )
                    self.db.add(issue)
                    issues.append(issue)

        self.db.commit()
        return issues

    def _validate_row(self, row: DataRow, rule: ValidationRule) -> bool:
        """Validate a single row against a rule"""
        if not row.data:
            return rule.rule_type != "required"

        value = row.data.get(rule.column_name)
        params = rule.parameters or {}

        if rule.rule_type == "required":
            return value is not None and value != ""
        
        elif rule.rule_type == "regex":
            if value is None:
                return True
            pattern = params.get("pattern", "")
            return bool(re.match(pattern, str(value)))
        
        elif rule.rule_type == "range":
            if value is None:
                return True
            try:
                val = float(value)
                min_val = params.get("min")
                max_val = params.get("max")
                if min_val is not None and val < min_val:
                    return False
                if max_val is not None and val > max_val:
                    return False
                return True
            except:
                return False
        
        elif rule.rule_type == "enum":
            if value is None:
                return True
            allowed = params.get("values", [])
            return value in allowed
        
        elif rule.rule_type == "length":
            if value is None:
                return True
            val_len = len(str(value))
            min_len = params.get("min")
            max_len = params.get("max")
            if min_len is not None and val_len < min_len:
                return False
            if max_len is not None and val_len > max_len:
                return False
            return True
        
        return True

    def calculate_quality_score(self, dataset: Dataset) -> QualityScore:
        """Calculate comprehensive quality score"""
        rows = self.db.query(DataRow).filter(DataRow.dataset_id == dataset.id).all()
        issues = self.db.query(QualityIssue).filter(QualityIssue.dataset_id == dataset.id).all()

        if not rows:
            score = QualityScore(
                dataset_id=dataset.id,
                overall_score=0.0,
                completeness_score=0.0,
                accuracy_score=0.0,
                consistency_score=0.0,
                validity_score=0.0
            )
            self.db.add(score)
            self.db.commit()
            return score

        # Completeness: % of non-null values
        total_cells = 0
        filled_cells = 0
        for row in rows:
            if row.data:
                total_cells += len(row.data)
                filled_cells += sum(1 for v in row.data.values() if v is not None and v != "")
        
        completeness = (filled_cells / total_cells * 100) if total_cells > 0 else 0

        # Validity: % of rows without validation errors
        error_issues = [i for i in issues if i.severity == "error"]
        validity = ((len(rows) - len(error_issues)) / len(rows) * 100) if len(rows) > 0 else 100

        # Accuracy: based on critical issues
        critical_issues = [i for i in issues if i.severity == "critical"]
        accuracy = ((len(rows) - len(critical_issues)) / len(rows) * 100) if len(rows) > 0 else 100

        # Consistency: check for duplicates
        duplicates = [i for i in issues if "duplicate" in i.issue_type]
        consistency = ((len(rows) - len(duplicates)) / len(rows) * 100) if len(rows) > 0 else 100

        # Overall: weighted average
        overall = (completeness * 0.3 + validity * 0.3 + accuracy * 0.2 + consistency * 0.2)

        score = QualityScore(
            dataset_id=dataset.id,
            overall_score=round(overall, 2),
            completeness_score=round(completeness, 2),
            accuracy_score=round(accuracy, 2),
            consistency_score=round(consistency, 2),
            validity_score=round(validity, 2),
            details={
                "total_rows": len(rows),
                "total_issues": len(issues),
                "critical_issues": len(critical_issues),
                "error_issues": len(error_issues)
            }
        )
        self.db.add(score)
        self.db.commit()
        self.db.refresh(score)
        return score
