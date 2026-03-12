from sqlalchemy.orm import Session
from app.models.models import Dataset, DataRow, QualityIssue
from app.models.extended_models import QualityScore
from typing import Dict, Any, List
from collections import Counter
import math


class VisualizationService:
    """Generate visualization data for dashboards"""
    
    def __init__(self, db: Session):
        self.db = db

    def get_column_distribution(self, dataset: Dataset, column_name: str) -> Dict[str, Any]:
        """Get value distribution for a column"""
        rows = self.db.query(DataRow).filter(DataRow.dataset_id == dataset.id).all()
        
        values = []
        for row in rows:
            if row.data and column_name in row.data:
                values.append(row.data[column_name])

        # Count occurrences
        value_counts = {}
        for val in values:
            val_str = str(val) if val is not None else "null"
            value_counts[val_str] = value_counts.get(val_str, 0) + 1

        # Sort by frequency
        sorted_values = sorted(value_counts.items(), key=lambda x: x[1], reverse=True)

        return {
            "column": column_name,
            "total_values": len(values),
            "unique_values": len(value_counts),
            "distribution": [
                {"value": k, "count": v, "percentage": round(v/len(values)*100, 2)}
                for k, v in sorted_values[:50]  # Top 50
            ]
        }

    def get_numeric_stats(self, dataset: Dataset, column_name: str) -> Dict[str, Any]:
        """Get statistical summary for numeric column"""
        rows = self.db.query(DataRow).filter(DataRow.dataset_id == dataset.id).all()
        
        values = []
        for row in rows:
            if row.data and column_name in row.data:
                try:
                    values.append(float(row.data[column_name]))
                except:
                    pass

        if not values:
            return {"error": "No numeric values found"}

        sorted_vals = sorted(values)
        n = len(sorted_vals)
        mean_val = sum(sorted_vals) / n
        median_val = (sorted_vals[n // 2 - 1] + sorted_vals[n // 2]) / 2 if n % 2 == 0 else sorted_vals[n // 2]
        freq = Counter(sorted_vals)
        mode_val = freq.most_common(1)[0][0] if len(set(sorted_vals)) < n else None
        if n > 1:
            variance = sum((x - mean_val) ** 2 for x in sorted_vals) / (n - 1)
            stdev_val = math.sqrt(variance)
        else:
            stdev_val = 0
        q1 = sorted_vals[n // 4] if n >= 4 else None
        q3 = sorted_vals[(3 * n) // 4] if n >= 4 else None

        return {
            "column": column_name,
            "count": n,
            "mean": mean_val,
            "median": median_val,
            "mode": mode_val,
            "stdev": stdev_val,
            "min": sorted_vals[0],
            "max": sorted_vals[-1],
            "q1": q1,
            "q3": q3,
            "histogram": self._create_histogram(sorted_vals)
        }

    def _create_histogram(self, values: List[float], bins: int = 10) -> List[Dict[str, Any]]:
        """Create histogram bins"""
        if not values:
            return []

        min_val = min(values)
        max_val = max(values)
        bin_width = (max_val - min_val) / bins if max_val != min_val else 1

        histogram = []
        for i in range(bins):
            bin_start = min_val + i * bin_width
            bin_end = bin_start + bin_width
            count = sum(1 for v in values if bin_start <= v < bin_end or (i == bins - 1 and v == bin_end))
            if count > 0:  # Only include bins with data
                histogram.append({
                    "bin": f"{bin_start:.2f}-{bin_end:.2f}",
                    "count": count
                })

        return histogram

    def get_quality_trends(self, dataset_id: str) -> Dict[str, Any]:
        """Get quality score trends over time"""
        scores = self.db.query(QualityScore).filter(
            QualityScore.dataset_id == dataset_id
        ).order_by(QualityScore.generated_at).all()

        return {
            "dataset_id": dataset_id,
            "scores": [
                {
                    "timestamp": score.generated_at.isoformat(),
                    "overall": score.overall_score,
                    "completeness": score.completeness_score,
                    "accuracy": score.accuracy_score,
                    "consistency": score.consistency_score,
                    "validity": score.validity_score
                }
                for score in scores
            ]
        }

    def get_issues_summary(self, dataset_id: str) -> Dict[str, Any]:
        """Get summary of quality issues by type and severity"""
        issues = self.db.query(QualityIssue).filter(
            QualityIssue.dataset_id == dataset_id
        ).all()

        by_type = {}
        by_severity = {}
        by_column = {}

        for issue in issues:
            # By type
            by_type[issue.issue_type] = by_type.get(issue.issue_type, 0) + 1
            
            # By severity
            severity = issue.severity or "unknown"
            by_severity[severity] = by_severity.get(severity, 0) + 1
            
            # By column
            if issue.column_name:
                by_column[issue.column_name] = by_column.get(issue.column_name, 0) + 1

        return {
            "total_issues": len(issues),
            "by_type": [{"type": k, "count": v} for k, v in sorted(by_type.items(), key=lambda x: x[1], reverse=True)],
            "by_severity": [{"severity": k, "count": v} for k, v in sorted(by_severity.items(), key=lambda x: x[1], reverse=True)],
            "by_column": [{"column": k, "count": v} for k, v in sorted(by_column.items(), key=lambda x: x[1], reverse=True)[:10]]
        }

    def get_dataset_overview(self, dataset: Dataset) -> Dict[str, Any]:
        """Get comprehensive dataset overview for dashboard"""
        rows = self.db.query(DataRow).filter(DataRow.dataset_id == dataset.id).all()
        issues = self.db.query(QualityIssue).filter(QualityIssue.dataset_id == dataset.id).all()
        latest_score = self.db.query(QualityScore).filter(
            QualityScore.dataset_id == dataset.id
        ).order_by(QualityScore.generated_at.desc()).first()

        # Calculate completeness per column
        column_completeness = {}
        if rows:
            for row in rows:
                for col, val in (row.data or {}).items():
                    if col not in column_completeness:
                        column_completeness[col] = {"filled": 0, "total": 0}
                    column_completeness[col]["total"] += 1
                    if val is not None and val != "":
                        column_completeness[col]["filled"] += 1

        completeness_data = [
            {
                "column": col,
                "completeness": round(stats["filled"] / stats["total"] * 100, 2) if stats["total"] > 0 else 0
            }
            for col, stats in column_completeness.items()
        ]

        return {
            "dataset_id": dataset.id,
            "name": dataset.name,
            "row_count": len(rows),
            "column_count": dataset.column_count,
            "quality_score": latest_score.overall_score if latest_score else None,
            "total_issues": len(issues),
            "column_completeness": sorted(completeness_data, key=lambda x: x["completeness"]),
            "schema": dataset.schema_json
        }

    def generate_chart_data(
        self, 
        dataset: Dataset, 
        chart_type: str,
        config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Generate data for various chart types based on user configuration"""
        rows = self.db.query(DataRow).filter(DataRow.dataset_id == dataset.id).all()
        
        if not rows:
            return {"data": []}
        
        x_axis = config.get("xAxis")
        y_axis = config.get("yAxis")
        aggregation = config.get("aggregation", "count")
        limit = config.get("limit", 100)
        
        # Extract data values
        data_points = []
        for row in rows:
            if row.data and x_axis in row.data:
                point = {x_axis: row.data[x_axis]}
                if y_axis and y_axis in row.data:
                    try:
                        # Try to convert to float for numeric operations
                        point[y_axis] = float(row.data[y_axis])
                    except (ValueError, TypeError):
                        point[y_axis] = row.data[y_axis]
                data_points.append(point)
        
        # Process based on chart type
        if chart_type in ['bar', 'line', 'pie']:
            # Group and aggregate data
            if y_axis and aggregation != 'count':
                # Aggregate numeric y values by x values
                grouped = {}
                for point in data_points:
                    x_val = str(point[x_axis])
                    if x_val not in grouped:
                        grouped[x_val] = []
                    if isinstance(point.get(y_axis), (int, float)):
                        grouped[x_val].append(point[y_axis])
                
                result = []
                for x_val, y_vals in grouped.items():
                    if not y_vals:
                        continue
                    
                    if aggregation == 'sum':
                        agg_val = sum(y_vals)
                    elif aggregation == 'avg':
                        agg_val = sum(y_vals) / len(y_vals)
                    elif aggregation == 'min':
                        agg_val = min(y_vals)
                    elif aggregation == 'max':
                        agg_val = max(y_vals)
                    else:
                        agg_val = len(y_vals)
                    
                    result.append({x_axis: x_val, y_axis: agg_val})
                
                # Sort by x_val for better visualization
                result = sorted(result, key=lambda x: x[x_axis])[:limit]
            else:
                # Count occurrences of x values
                value_counts = {}
                for point in data_points:
                    x_val = str(point[x_axis])
                    value_counts[x_val] = value_counts.get(x_val, 0) + 1
                
                result = [
                    {x_axis: k, 'count': v} 
                    for k, v in sorted(value_counts.items(), key=lambda x: x[1], reverse=True)[:limit]
                ]
            
            return {"data": result}
        
        elif chart_type == 'scatter':
            # Return raw points for scatter plot
            if y_axis:
                result = [
                    {x_axis: point[x_axis], y_axis: point.get(y_axis)}
                    for point in data_points
                    if y_axis in point
                ][:limit]
                return {"data": result}
            return {"data": []}
        
        elif chart_type == 'histogram':
            # Create histogram bins for numeric data
            numeric_values = []
            for point in data_points:
                try:
                    numeric_values.append(float(point[x_axis]))
                except (ValueError, TypeError):
                    pass
            
            if numeric_values:
                bins = config.get("bins", 10)
                histogram_data = self._create_histogram(numeric_values, bins)
                return {"data": histogram_data}
            return {"data": []}
        
        return {"data": data_points[:limit]}
