from sqlalchemy.orm import Session
from app.models.models import Dataset, DataRow, CleaningRule, CleaningAction
from typing import Dict, Any, List
import re
from datetime import datetime
import statistics


class AdvancedCleaningEngine:
    """Extended cleaning operations for production use"""
    
    def __init__(self, db: Session):
        self.db = db

    def apply_transformation(self, dataset: Dataset, transformation_type: str, column_name: str, parameters: Dict[str, Any]) -> List[CleaningAction]:
        """Apply advanced transformations"""
        actions = []
        rows = self.db.query(DataRow).filter(DataRow.dataset_id == dataset.id).all()

        for row in rows:
            if not row.data or column_name not in row.data:
                continue

            before_val = row.data[column_name]
            after_val = self._transform_value(before_val, transformation_type, parameters)

            if before_val != after_val:
                row.data[column_name] = after_val
                action = CleaningAction(
                    dataset_id=dataset.id,
                    action_type=transformation_type,
                    before_value=before_val,
                    after_value=after_val,
                    row_identifier=row.id,
                    column_name=column_name
                )
                self.db.add(action)
                actions.append(action)

        self.db.commit()
        return actions

    def _transform_value(self, value: Any, transformation_type: str, parameters: Dict[str, Any]) -> Any:
        """Apply specific transformation to a value"""
        if value is None:
            return value

        try:
            if transformation_type == "uppercase":
                return str(value).upper()
            elif transformation_type == "lowercase":
                return str(value).lower()
            elif transformation_type == "titlecase":
                return str(value).title()
            elif transformation_type == "trim":
                return str(value).strip()
            elif transformation_type == "remove_whitespace":
                return re.sub(r'\s+', ' ', str(value)).strip()
            elif transformation_type == "remove_special_chars":
                return re.sub(r'[^a-zA-Z0-9\s]', '', str(value))
            elif transformation_type == "email_lowercase":
                return str(value).lower().strip()
            elif transformation_type == "phone_normalize":
                # Remove all non-digits
                digits = re.sub(r'\D', '', str(value))
                return digits
            elif transformation_type == "date_normalize":
                # Try to parse and reformat date
                from dateutil import parser
                try:
                    dt = parser.parse(str(value))
                    format_str = parameters.get("format", "%Y-%m-%d")
                    return dt.strftime(format_str)
                except:
                    return value
            elif transformation_type == "replace":
                find = parameters.get("find", "")
                replace = parameters.get("replace", "")
                return str(value).replace(find, replace)
            elif transformation_type == "round":
                decimals = parameters.get("decimals", 2)
                return round(float(value), decimals)
            else:
                return value
        except Exception:
            return value

    def remove_outliers(self, dataset: Dataset, column_name: str, method: str = "iqr") -> List[CleaningAction]:
        """Remove statistical outliers"""
        actions = []
        rows = self.db.query(DataRow).filter(DataRow.dataset_id == dataset.id).all()

        # Collect numeric values
        values = []
        for row in rows:
            if row.data and column_name in row.data:
                try:
                    values.append(float(row.data[column_name]))
                except:
                    pass

        if len(values) < 4:
            return actions

        # Calculate bounds based on method
        if method == "iqr":
            q1 = statistics.quantiles(values, n=4)[0]
            q3 = statistics.quantiles(values, n=4)[2]
            iqr = q3 - q1
            lower_bound = q1 - 1.5 * iqr
            upper_bound = q3 + 1.5 * iqr
        elif method == "zscore":
            mean = statistics.mean(values)
            stdev = statistics.stdev(values)
            lower_bound = mean - 3 * stdev
            upper_bound = mean + 3 * stdev
        else:
            return actions

        # Remove outliers
        for row in rows:
            if row.data and column_name in row.data:
                try:
                    val = float(row.data[column_name])
                    if val < lower_bound or val > upper_bound:
                        before = row.data.copy()
                        self.db.delete(row)
                        action = CleaningAction(
                            dataset_id=dataset.id,
                            action_type="remove_outlier",
                            before_value=before,
                            after_value=None,
                            row_identifier=row.id,
                            column_name=column_name
                        )
                        self.db.add(action)
                        actions.append(action)
                except:
                    pass

        self.db.commit()
        return actions

    def fuzzy_deduplicate(self, dataset: Dataset, column_name: str, threshold: float = 0.8) -> List[CleaningAction]:
        """Deduplicate using fuzzy matching"""
        from difflib import SequenceMatcher
        
        actions = []
        rows = self.db.query(DataRow).filter(DataRow.dataset_id == dataset.id).all()
        
        seen = []
        for row in rows:
            if not row.data or column_name not in row.data:
                continue

            current_val = str(row.data[column_name])
            is_duplicate = False

            for seen_val in seen:
                similarity = SequenceMatcher(None, current_val.lower(), seen_val.lower()).ratio()
                if similarity >= threshold:
                    is_duplicate = True
                    break

            if is_duplicate:
                before = row.data.copy()
                self.db.delete(row)
                action = CleaningAction(
                    dataset_id=dataset.id,
                    action_type="fuzzy_duplicate_removal",
                    before_value=before,
                    after_value=None,
                    row_identifier=row.id,
                    column_name=column_name
                )
                self.db.add(action)
                actions.append(action)
            else:
                seen.append(current_val)

        self.db.commit()
        return actions

    def impute_missing(self, dataset: Dataset, column_name: str, method: str = "mean") -> List[CleaningAction]:
        """Advanced imputation methods"""
        actions = []
        rows = self.db.query(DataRow).filter(DataRow.dataset_id == dataset.id).all()

        # Collect non-null values
        values = []
        for row in rows:
            if row.data and column_name in row.data and row.data[column_name] is not None:
                try:
                    values.append(float(row.data[column_name]))
                except:
                    values.append(str(row.data[column_name]))

        if not values:
            return actions

        # Calculate imputation value
        if method == "mean" and all(isinstance(v, (int, float)) for v in values):
            impute_val = statistics.mean(values)
        elif method == "median" and all(isinstance(v, (int, float)) for v in values):
            impute_val = statistics.median(values)
        elif method == "mode":
            impute_val = max(set(values), key=values.count)
        else:
            impute_val = values[0] if values else None

        # Apply imputation
        for row in rows:
            if row.data and (column_name not in row.data or row.data[column_name] is None or row.data[column_name] == ""):
                before = row.data.get(column_name)
                row.data[column_name] = impute_val
                action = CleaningAction(
                    dataset_id=dataset.id,
                    action_type=f"impute_{method}",
                    before_value=before,
                    after_value=impute_val,
                    row_identifier=row.id,
                    column_name=column_name
                )
                self.db.add(action)
                actions.append(action)

        self.db.commit()
        return actions
