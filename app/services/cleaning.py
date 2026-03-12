from sqlalchemy.orm import Session
from app.models.models import Dataset, CleaningRule, CleaningAction, DataRow, QualityIssue
from app.utils.logger import log_structured
from typing import List, Dict, Any
import datetime


class DataCleaningEngine:
    def __init__(self, db: Session, logger=None):
        self.db = db
        self.logger = logger

    def apply_rule(self, dataset: Dataset, rule: CleaningRule) -> List[CleaningAction]:
        """Apply a single cleaning rule to the dataset"""
        actions = []
        rule_type = rule.rule_type
        definition = rule.rule_definition_json or {}
        
        if rule_type == "drop_duplicates":
            keys = definition.get("keys", [])
            seen = set()
            rows = self.db.query(DataRow).filter(DataRow.dataset_id == dataset.id).all()
            deleted_count = 0
            
            for r in rows:
                # Create tuple of values for specified keys
                k = tuple((r.data or {}).get(key) for key in keys) if keys else tuple(sorted((r.data or {}).items()))
                if k in seen:
                    before = r.data
                    action = CleaningAction(
                        dataset_id=dataset.id, 
                        rule_id=rule.id, 
                        action_type="drop_row", 
                        before_value=before, 
                        after_value=None, 
                        row_identifier=r.id
                    )
                    self.db.add(action)
                    self.db.delete(r)
                    actions.append(action)
                    deleted_count += 1
                else:
                    seen.add(k)
            
            # Update dataset row count
            if deleted_count > 0:
                dataset.row_count = (dataset.row_count or len(rows)) - deleted_count
                self.db.add(dataset)
            
            self.db.commit()
            
            # Create version after removing duplicates
            if deleted_count > 0:
                try:
                    from app.services.versioning import VersioningService
                    versioning_svc = VersioningService(self.db)
                    versioning_svc.create_version(
                        dataset, 
                        description=f"Removed {deleted_count} duplicate rows",
                        created_by="system"
                    )
                except Exception as e:
                    log_structured(
                        self.logger or __import__("logging").getLogger(__name__),
                        "version_creation_failed",
                        dataset_id=dataset.id,
                        error=str(e)
                    )
            
        elif rule_type == "fill_missing":
            col = definition.get("column")
            method = definition.get("method", "value")
            value = definition.get("value")
            
            if not col:
                return actions
            
            rows = self.db.query(DataRow).filter(DataRow.dataset_id == dataset.id).all()
            for r in rows:
                if r.data is None:
                    r.data = {}
                    
                before_val = r.data.get(col)
                # Check if value is missing
                if before_val is None or (isinstance(before_val, str) and before_val.strip() == ""):
                    after = value
                    r.data[col] = after
                    self.db.add(r)
                    action = CleaningAction(
                        dataset_id=dataset.id, 
                        rule_id=rule.id, 
                        action_type="fill_missing", 
                        before_value=before_val, 
                        after_value=after, 
                        row_identifier=r.id, 
                        column_name=col
                    )
                    self.db.add(action)
                    actions.append(action)
            
            self.db.commit()
            
            # Create version after filling missing values
            if len(actions) > 0:
                try:
                    from app.services.versioning import VersioningService
                    versioning_svc = VersioningService(self.db)
                    versioning_svc.create_version(
                        dataset, 
                        description=f"Filled {len(actions)} missing values in column '{col}' with '{value}'",
                        created_by="system"
                    )
                except Exception as e:
                    log_structured(
                        self.logger or __import__("logging").getLogger(__name__),
                        "version_creation_failed",
                        dataset_id=dataset.id,
                        error=str(e)
                    )
            
        elif rule_type == "remove_outliers":
            col = definition.get("column")
            if not col:
                return actions
                
            rows = self.db.query(DataRow).filter(DataRow.dataset_id == dataset.id).all()
            values = [r.data.get(col) for r in rows if r.data and isinstance(r.data.get(col), (int, float))]
            
            if len(values) > 0:
                import statistics
                mean = statistics.mean(values)
                stdev = statistics.stdev(values) if len(values) > 1 else 0
                threshold = definition.get("threshold", 3)
                
                deleted_count = 0
                for r in rows:
                    val = r.data.get(col) if r.data else None
                    if isinstance(val, (int, float)):
                        if abs(val - mean) > threshold * stdev:
                            action = CleaningAction(
                                dataset_id=dataset.id,
                                rule_id=rule.id,
                                action_type="remove_outlier",
                                before_value=r.data,
                                after_value=None,
                                row_identifier=r.id,
                                column_name=col
                            )
                            self.db.add(action)
                            self.db.delete(r)
                            actions.append(action)
                            deleted_count += 1
                
                # Update dataset row count
                if deleted_count > 0:
                    dataset.row_count = (dataset.row_count or len(rows)) - deleted_count
                    self.db.add(dataset)
                
                self.db.commit()
                
                # Create version after removing outliers
                if deleted_count > 0:
                    try:
                        from app.services.versioning import VersioningService
                        versioning_svc = VersioningService(self.db)
                        versioning_svc.create_version(
                            dataset, 
                            description=f"Removed {deleted_count} outliers from column '{col}'",
                            created_by="system"
                        )
                    except Exception as e:
                        log_structured(
                            self.logger or __import__("logging").getLogger(__name__),
                            "version_creation_failed",
                            dataset_id=dataset.id,
                            error=str(e)
                        )

        log_structured(self.logger or __import__("logging").getLogger(__name__), "cleaning_rule_applied", dataset_id=dataset.id, rule_id=rule.id, actions_count=len(actions))
        return actions

    def run_cleaning(self, dataset: Dataset, rule_ids: List[str] = None):
        qs = self.db.query(CleaningRule).filter(CleaningRule.dataset_id == dataset.id)
        if rule_ids:
            qs = qs.filter(CleaningRule.id.in_(rule_ids))
        rules = qs.all()
        all_actions = []
        for r in rules:
            actions = self.apply_rule(dataset, r)
            all_actions.extend(actions)

        log_structured(self.logger or __import__("logging").getLogger(__name__), "cleaning_completed", dataset_id=dataset.id, actions=len(all_actions))
        return all_actions
