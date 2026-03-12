from sqlalchemy.orm import Session
from app.models.models import Dataset, ProfileReport, DataRow
from app.utils.logger import log_structured
from app.ml.langdetect import detect_language
from collections import Counter
import math


class DataProfilingService:
    def __init__(self, db: Session, logger=None):
        self.db = db
        self.logger = logger

    def profile_dataset(self, dataset: Dataset) -> ProfileReport:
        """Generate comprehensive profile report for dataset"""
        rows = self.db.query(DataRow).filter(DataRow.dataset_id == dataset.id).all()
        row_count = len(rows)
        summary = {"row_count": row_count}
        
        if not rows:
            report = ProfileReport(dataset_id=dataset.id, summary_stats_json=summary)
            self.db.add(report)
            self.db.commit()
            self.db.refresh(report)
            return report

        # Build column data from JSON rows
        merged = {}
        for r in rows:
            if r.data:
                for k, v in r.data.items():
                    merged.setdefault(k, []).append(v)

        stats = {}
        total_nulls = 0
        total_cells = 0

        for col, vals in merged.items():
            # Filter out None values
            non_null = [v for v in vals if v is not None]
            distinct = len(set(str(v) for v in non_null))
            null_count = len(vals) - len(non_null)
            total_nulls += null_count
            total_cells += len(vals)
            
            col_stats = {
                "count": len(vals),
                "non_null": len(non_null),
                "null_count": null_count,
                "null_percentage": round((null_count / len(vals) * 100), 2) if len(vals) > 0 else 0,
                "distinct": distinct,
                "distinct_percentage": round((distinct / len(non_null) * 100), 2) if len(non_null) > 0 else 0,
                "completeness": round((len(non_null) / len(vals) * 100), 2) if len(vals) > 0 else 0,
            }
            
            # Numeric statistics
            numeric_vals = []
            for v in non_null:
                try:
                    numeric_vals.append(float(v))
                except (ValueError, TypeError):
                    pass
            
            if len(numeric_vals) > 0:
                sorted_vals = sorted(numeric_vals)
                n = len(sorted_vals)
                mean_val = sum(sorted_vals) / n
                
                col_stats["is_numeric"] = True
                col_stats["mean"] = round(mean_val, 4)
                col_stats["min"] = round(sorted_vals[0], 4)
                col_stats["max"] = round(sorted_vals[-1], 4)
                col_stats["range"] = round(sorted_vals[-1] - sorted_vals[0], 4)
                col_stats["sum"] = round(sum(sorted_vals), 4)

                # Median
                if n % 2 == 1:
                    col_stats["median"] = round(sorted_vals[n // 2], 4)
                else:
                    col_stats["median"] = round((sorted_vals[n // 2 - 1] + sorted_vals[n // 2]) / 2, 4)

                # Std dev & variance (population)
                if n > 1:
                    variance = sum((v - mean_val) ** 2 for v in sorted_vals) / n
                    col_stats["variance"] = round(variance, 4)
                    col_stats["stdev"] = round(math.sqrt(variance), 4)
                else:
                    col_stats["variance"] = 0
                    col_stats["stdev"] = 0

                # Percentiles
                col_stats["p25"] = round(sorted_vals[int(n * 0.25)], 4) if n > 0 else None
                col_stats["p50"] = round(sorted_vals[int(n * 0.50)], 4) if n > 0 else None
                col_stats["p75"] = round(sorted_vals[int(n * 0.75)], 4) if n > 0 else None
                col_stats["iqr"] = round((col_stats["p75"] or 0) - (col_stats["p25"] or 0), 4)
                
                # Zeros and negatives
                col_stats["zeros"] = sum(1 for v in numeric_vals if v == 0)
                col_stats["negatives"] = sum(1 for v in numeric_vals if v < 0)

                # Mode (most frequent value)
                try:
                    value_freq = Counter(numeric_vals)
                    mode_val, mode_count = value_freq.most_common(1)[0]
                    col_stats["mode"] = round(mode_val, 4) if mode_count > 1 else None
                except Exception:
                    col_stats["mode"] = None
                    
                # Skewness
                stdev_val = col_stats["stdev"]
                if n > 2 and stdev_val > 0:
                    skew = sum((v - mean_val) ** 3 for v in numeric_vals) / (n * stdev_val ** 3)
                    col_stats["skewness"] = round(skew, 4)
                else:
                    col_stats["skewness"] = None

                # Kurtosis
                if n > 3 and stdev_val > 0:
                    kurt = sum((v - mean_val) ** 4 for v in numeric_vals) / (n * stdev_val ** 4) - 3
                    col_stats["kurtosis"] = round(kurt, 4)
                else:
                    col_stats["kurtosis"] = None

            else:
                col_stats["is_numeric"] = False
                col_stats["mean"] = None
                col_stats["median"] = None
                col_stats["stdev"] = None
                col_stats["variance"] = None
                col_stats["min"] = None
                col_stats["max"] = None
                col_stats["range"] = None
                col_stats["sum"] = None
                col_stats["p25"] = None
                col_stats["p50"] = None
                col_stats["p75"] = None
                col_stats["iqr"] = None
                col_stats["zeros"] = None
                col_stats["negatives"] = None
                col_stats["mode"] = None
                col_stats["skewness"] = None
                col_stats["kurtosis"] = None
                
                # Text-specific stats
                str_vals = [str(v) for v in non_null]
                if str_vals:
                    lengths = [len(s) for s in str_vals]
                    col_stats["avg_length"] = round(sum(lengths) / len(lengths), 2)
                    col_stats["min_length"] = min(lengths)
                    col_stats["max_length"] = max(lengths)
                else:
                    col_stats["avg_length"] = None
                    col_stats["min_length"] = None
                    col_stats["max_length"] = None

            # Top values (frequency distribution) — for all columns
            value_counts = Counter(str(v) for v in non_null)
            top_n = value_counts.most_common(5)
            col_stats["top_values"] = [{"value": val, "count": cnt} for val, cnt in top_n]

            # Language detection for text columns
            sample = next((s for s in non_null if isinstance(s, str) and len(str(s).strip()) > 3), None)
            col_stats["language"] = detect_language(sample) if sample else "unknown"
            
            # Sample values
            col_stats["sample_values"] = list(set(str(v) for v in non_null[:10]))

            stats[col] = col_stats

        summary["columns"] = stats
        summary["column_count"] = len(stats)
        
        # Dataset-level quality summary
        completeness = round(((total_cells - total_nulls) / total_cells * 100), 2) if total_cells > 0 else 0
        summary["data_quality"] = {
            "total_cells": total_cells,
            "total_nulls": total_nulls,
            "completeness_pct": completeness,
            "num_columns": len(stats),
            "num_rows": row_count,
            "numeric_columns": sum(1 for s in stats.values() if s.get("is_numeric")),
            "text_columns": sum(1 for s in stats.values() if not s.get("is_numeric")),
            "fully_complete_columns": sum(1 for s in stats.values() if s.get("null_count", 0) == 0),
            "columns_with_nulls": sum(1 for s in stats.values() if s.get("null_count", 0) > 0),
            "high_cardinality_columns": sum(1 for s in stats.values() if s.get("distinct_percentage", 0) > 90),
            "low_cardinality_columns": sum(1 for s in stats.values() if s.get("distinct_percentage", 0) < 5),
        }
        
        report = ProfileReport(dataset_id=dataset.id, summary_stats_json=summary)
        self.db.add(report)
        self.db.commit()
        self.db.refresh(report)
        log_structured(self.logger or __import__("logging").getLogger(__name__), "profile_generated", dataset_id=dataset.id, columns=len(stats))
        return report
