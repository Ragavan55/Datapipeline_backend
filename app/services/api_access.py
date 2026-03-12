"""
Service for generating temporary API endpoints and enhanced data fetching
"""
import secrets
import logging
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_
from app.models.models import Dataset, DataRow
from app.models.extended_models import TemporaryAPIKey
import pandas as pd

logger = logging.getLogger(__name__)


class APIAccessService:
    """Handles API key generation and data access with maximum specificity"""
    
    def __init__(self, db: Session):
        self.db = db
    
    def generate_api_key(
        self,
        dataset_id: str,
        name: Optional[str] = None,
        description: Optional[str] = None,
        allowed_columns: Optional[List[str]] = None,
        filters: Optional[Dict[str, Any]] = None,
        row_limit: Optional[int] = None,
        validity_hours: int = 24,
        max_requests: int = 1000
    ) -> Dict[str, Any]:
        """
        Generate a temporary API key for dataset access
        
        Args:
            dataset_id: Dataset to grant access to
            name: User-friendly name for the key
            description: Description of the key's purpose
            allowed_columns: Specific columns accessible (None = all)
            filters: Pre-defined filters to apply
            row_limit: Maximum rows returnable
            validity_hours: Hours until expiry (default 24)
            max_requests: Maximum number of requests allowed
        
        Returns:
            Dict with API key, endpoint URL, and configuration
        """
        dataset = self.db.query(Dataset).filter(Dataset.id == dataset_id).first()
        if not dataset:
            raise ValueError("Dataset not found")
        
        # Generate secure API key
        api_key = f"dpq_{secrets.token_urlsafe(32)}"
        
        # Calculate expiry
        expires_at = datetime.utcnow() + timedelta(hours=validity_hours)
        
        # Create API key record
        key_record = TemporaryAPIKey(
            api_key=api_key,
            dataset_id=dataset_id,
            name=name or f"API Key for {dataset.name}",
            description=description,
            allowed_columns=allowed_columns,
            filters=filters,
            row_limit=row_limit,
            max_requests=max_requests,
            expires_at=expires_at,
            is_active=True
        )
        
        self.db.add(key_record)
        self.db.commit()
        self.db.refresh(key_record)
        
        logger.info(f"✅ Generated API key {key_record.id} for dataset {dataset_id}")
        
        return {
            "api_key": api_key,
            "key_id": key_record.id,
            "endpoint": f"/api/v1/data/{key_record.id}",
            "dataset_name": dataset.name,
            "configuration": {
                "allowed_columns": allowed_columns or "all",
                "filters": filters or {},
                "row_limit": row_limit or "unlimited",
                "max_requests": max_requests
            },
            "validity": {
                "created_at": key_record.created_at.isoformat(),
                "expires_at": key_record.expires_at.isoformat(),
                "hours_valid": validity_hours
            },
            "usage": f"curl -H 'X-API-Key: {api_key}' http://localhost:8000/api/v1/data/{key_record.id}"
        }
    
    def validate_api_key(self, api_key: str) -> Optional[TemporaryAPIKey]:
        """Validate API key and check expiry"""
        key_record = self.db.query(TemporaryAPIKey).filter(
            TemporaryAPIKey.api_key == api_key,
            TemporaryAPIKey.is_active == True
        ).first()
        
        if not key_record:
            return None
        
        # Check expiry
        if datetime.utcnow() > key_record.expires_at:
            logger.warning(f"API key {key_record.id} expired")
            return None
        
        # Check request limit
        if key_record.request_count >= key_record.max_requests:
            logger.warning(f"API key {key_record.id} exceeded request limit")
            return None
        
        # Update usage
        key_record.request_count += 1
        key_record.last_used_at = datetime.utcnow()
        self.db.commit()
        
        return key_record
    
    def fetch_data_with_specificity(
        self,
        dataset_id: str,
        columns: Optional[List[str]] = None,
        filters: Optional[Dict[str, Any]] = None,
        sort_by: Optional[str] = None,
        sort_order: str = "asc",
        limit: Optional[int] = None,
        offset: int = 0,
        aggregate: Optional[Dict[str, str]] = None,
        multiple_fetches: Optional[List[Dict[str, Any]]] = None
    ) -> Dict[str, Any]:
        """
        Fetch data with maximum specificity
        
        Args:
            dataset_id: Dataset ID
            columns: Specific columns to return
            filters: Filter conditions {column: {operator: value}}
            sort_by: Column to sort by
            sort_order: 'asc' or 'desc'
            limit: Maximum rows to return
            offset: Number of rows to skip
            aggregate: Aggregation functions {column: function}
            multiple_fetches: List of fetch configurations for combined patterns (e.g., first AND last)
        
        Returns:
            Dict with data and metadata
        """
        dataset = self.db.query(Dataset).filter(Dataset.id == dataset_id).first()
        if not dataset:
            raise ValueError("Dataset not found")
        
        # Load data
        rows = self.db.query(DataRow).filter(
            DataRow.dataset_id == dataset_id
        ).order_by(DataRow.row_index).all()
        
        if not rows:
            return {
                "data": [],
                "metadata": {
                    "total_rows": 0,
                    "returned_rows": 0,
                    "columns": []
                }
            }
        
        # Convert to DataFrame for processing
        data = [row.data for row in rows if row.data]
        df = pd.DataFrame(data)
        
        # Apply column selection
        if columns:
            available_cols = [c for c in columns if c in df.columns]
            if not available_cols:
                raise ValueError(f"None of the specified columns exist: {columns}")
            df = df[available_cols]
        
        # Apply filters
        if filters:
            df = self._apply_filters(df, filters)
        
        # Apply aggregations
        if aggregate:
            return self._apply_aggregations(df, aggregate, dataset.name)
        
        # Apply sorting
        if sort_by and sort_by in df.columns:
            ascending = (sort_order.lower() == "asc")
            df = df.sort_values(by=sort_by, ascending=ascending)
        
        # Get total before limiting
        total_rows = len(df)
        
        # Apply offset and limit with special handling for "last N rows" and multiple fetches
        if multiple_fetches:
            # Handle combined patterns like "first 10 and last 10 rows"
            result_dfs = []
            for fetch in multiple_fetches:
                fetch_limit = fetch.get("limit")
                fetch_offset = fetch.get("offset", 0)
                position = fetch.get("position", "")
                
                if position == "last" or fetch_offset == -1:
                    result_dfs.append(df.tail(fetch_limit))
                elif fetch_offset > 0:
                    result_dfs.append(df.iloc[fetch_offset:fetch_offset + fetch_limit])
                else:
                    result_dfs.append(df.head(fetch_limit))
            
            # Combine all fetches
            df = pd.concat(result_dfs, ignore_index=False)
        elif offset == -1 and limit:  # Special case: last N rows
            df = df.tail(limit)
        elif offset and offset > 0:
            if limit:
                df = df.iloc[offset:offset + limit]
            else:
                df = df.iloc[offset:]
        elif limit:
            df = df.head(limit)
        
        # Convert to dict
        result_data = df.to_dict('records')
        
        return {
            "data": result_data,
            "metadata": {
                "dataset_id": dataset_id,
                "dataset_name": dataset.name,
                "total_rows": total_rows,
                "returned_rows": len(result_data),
                "offset": offset if not multiple_fetches else None,
                "limit": limit if not multiple_fetches else None,
                "multiple_fetches": multiple_fetches,
                "columns": list(df.columns),
                "filters_applied": filters or {},
                "sort": {"column": sort_by, "order": sort_order} if sort_by else None
            }
        }
    
    def _apply_filters(self, df: pd.DataFrame, filters: Dict[str, Any]) -> pd.DataFrame:
        """Apply filters to DataFrame with AND/OR logic support"""
        if not filters:
            return df
        
        # Check if filters use new format (list of conditions with logic)
        has_complex_filters = any(isinstance(v, list) for v in filters.values())
        
        if has_complex_filters:
            # New format with OR/AND logic
            masks = []
            for column, conditions in filters.items():
                if column not in df.columns:
                    continue
                
                if isinstance(conditions, list):
                    # Multiple conditions for this column
                    for cond_obj in conditions:
                        condition = cond_obj.get("condition", {})
                        logic = cond_obj.get("logic", "and")
                        
                        col_mask = self._apply_single_condition(df, column, condition)
                        masks.append({"mask": col_mask, "logic": logic})
            
            # Combine masks based on logic
            if masks:
                final_mask = masks[0]["mask"]
                for i in range(1, len(masks)):
                    if masks[i]["logic"] == "or":
                        final_mask |= masks[i]["mask"]
                    else:
                        final_mask &= masks[i]["mask"]
                return df[final_mask]
        else:
            # Old format - backwards compatibility
            mask = pd.Series([True] * len(df))
            for column, condition in filters.items():
                if column not in df.columns:
                    continue
                mask &= self._apply_single_condition(df, column, condition)
            return df[mask]
        
        return df
    
    def _apply_single_condition(self, df: pd.DataFrame, column: str, condition: Any) -> pd.Series:
        """Apply a single filter condition"""
        if isinstance(condition, dict):
            # Complex condition with operators
            mask = pd.Series([True] * len(df))
            for operator, value in condition.items():
                if operator == "eq" or operator == "==":
                    mask &= (df[column] == value)
                elif operator == "ne" or operator == "!=":
                    mask &= (df[column] != value)
                elif operator == "gt" or operator == ">":
                    mask &= (df[column] > value)
                elif operator == "lt" or operator == "<":
                    mask &= (df[column] < value)
                elif operator == "gte" or operator == ">=":
                    mask &= (df[column] >= value)
                elif operator == "lte" or operator == "<=":
                    mask &= (df[column] <= value)
                elif operator == "in":
                    mask &= df[column].isin(value)
                elif operator == "contains":
                    mask &= df[column].astype(str).str.contains(str(value), case=False, na=False)
                elif operator == "startswith":
                    mask &= df[column].astype(str).str.startswith(str(value), na=False)
                elif operator == "endswith":
                    mask &= df[column].astype(str).str.endswith(str(value), na=False)
                elif operator == "is_null":
                    mask &= df[column].isna()
                elif operator == "is_not_null":
                    mask &= df[column].notna()
            return mask
        else:
            # Simple equality
            return df[column] == condition
    
    def _apply_aggregations(
        self,
        df: pd.DataFrame,
        aggregate: Dict[str, str],
        dataset_name: str
    ) -> Dict[str, Any]:
        """Apply aggregation functions"""
        results = {}
        
        for column, function in aggregate.items():
            if column not in df.columns:
                continue
            
            func_lower = function.lower()
            
            if func_lower in ["count"]:
                results[f"{column}_{function}"] = int(df[column].count())
            elif func_lower in ["sum"]:
                results[f"{column}_{function}"] = float(df[column].sum()) if pd.api.types.is_numeric_dtype(df[column]) else None
            elif func_lower in ["mean", "avg", "average"]:
                results[f"{column}_{function}"] = float(df[column].mean()) if pd.api.types.is_numeric_dtype(df[column]) else None
            elif func_lower in ["median"]:
                results[f"{column}_{function}"] = float(df[column].median()) if pd.api.types.is_numeric_dtype(df[column]) else None
            elif func_lower in ["min"]:
                results[f"{column}_{function}"] = df[column].min()
            elif func_lower in ["max"]:
                results[f"{column}_{function}"] = df[column].max()
            elif func_lower in ["std", "stddev"]:
                results[f"{column}_{function}"] = float(df[column].std()) if pd.api.types.is_numeric_dtype(df[column]) else None
            elif func_lower in ["var", "variance"]:
                results[f"{column}_{function}"] = float(df[column].var()) if pd.api.types.is_numeric_dtype(df[column]) else None
        
        return {
            "aggregations": results,
            "metadata": {
                "dataset_name": dataset_name,
                "total_rows": len(df),
                "columns_aggregated": list(aggregate.keys())
            }
        }
    
    def list_api_keys(self, dataset_id: Optional[str] = None, active_only: bool = True) -> List[Dict[str, Any]]:
        """List all API keys, optionally filtered by dataset"""
        query = self.db.query(TemporaryAPIKey)
        
        if dataset_id:
            query = query.filter(TemporaryAPIKey.dataset_id == dataset_id)
        
        if active_only:
            query = query.filter(
                TemporaryAPIKey.is_active == True,
                TemporaryAPIKey.expires_at > datetime.utcnow()
            )
        
        keys = query.order_by(TemporaryAPIKey.created_at.desc()).all()
        
        return [
            {
                "id": key.id,
                "name": key.name,
                "dataset_id": key.dataset_id,
                "created_at": key.created_at.isoformat(),
                "expires_at": key.expires_at.isoformat(),
                "is_expired": datetime.utcnow() > key.expires_at,
                "request_count": key.request_count,
                "max_requests": key.max_requests,
                "last_used_at": key.last_used_at.isoformat() if key.last_used_at else None
            }
            for key in keys
        ]
    
    def revoke_api_key(self, key_id: str) -> bool:
        """Revoke an API key"""
        key = self.db.query(TemporaryAPIKey).filter(TemporaryAPIKey.id == key_id).first()
        if not key:
            return False
        
        key.is_active = False
        self.db.commit()
        logger.info(f"Revoked API key {key_id}")
        return True
