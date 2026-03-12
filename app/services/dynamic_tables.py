"""
Dynamic Table Management Service
Creates and manages real database tables for datasets to enable full SQL operations
"""
from sqlalchemy import create_engine, MetaData, Table, Column, Integer, String, Float, Boolean, DateTime, Text, inspect
from sqlalchemy.orm import Session
from sqlalchemy.sql import text
from app.models.models import Dataset, DataRow
from app.config import settings
import logging
import pandas as pd
from typing import Dict, Any, List, Optional
import re

logger = logging.getLogger(__name__)


class DynamicTableService:
    """
    Manages dynamic table creation from datasets
    Enables full SQL operations on dataset data
    """
    
    def __init__(self, db: Session):
        self.db = db
        self.metadata = MetaData()
        self.engine = db.get_bind()
        
    def _sanitize_table_name(self, dataset_id: str, dataset_name: str) -> str:
        """Generate safe table name from dataset"""
        # Use dataset_id for uniqueness, sanitize name for readability
        safe_name = re.sub(r'[^a-zA-Z0-9_]', '_', dataset_name.lower())
        safe_name = re.sub(r'_+', '_', safe_name)  # Remove multiple underscores
        safe_name = safe_name[:30]  # Limit length
        
        # Combine with short ID for uniqueness
        short_id = dataset_id.replace('-', '')[:8]
        return f"ds_{safe_name}_{short_id}"
    
    def _sanitize_column_name(self, col_name: str) -> str:
        """Sanitize column name for SQL"""
        # Replace spaces and special chars with underscore
        safe = re.sub(r'[^a-zA-Z0-9_]', '_', col_name.lower())
        safe = re.sub(r'_+', '_', safe)
        safe = safe.strip('_')
        
        # Ensure it doesn't start with a number
        if safe and safe[0].isdigit():
            safe = 'col_' + safe
        
        # SQL reserved words - prefix with underscore
        reserved = {'select', 'from', 'where', 'table', 'order', 'group', 'by', 'insert', 'update', 'delete', 'index', 'key'}
        if safe.lower() in reserved:
            safe = f"_{safe}"
        
        return safe or 'column'
    
    def _infer_column_type(self, dtype: str, sample_values: List[Any]) -> type:
        """Infer SQLAlchemy column type from pandas dtype and sample values"""
        dtype_lower = str(dtype).lower()
        
        # Check if values are very long strings (use Text instead of String)
        max_length = 0
        if sample_values:
            for val in sample_values[:100]:  # Check first 100 values
                if val is not None and isinstance(val, str):
                    max_length = max(max_length, len(val))
        
        if 'int' in dtype_lower:
            return Integer
        elif 'float' in dtype_lower or 'decimal' in dtype_lower:
            return Float
        elif 'bool' in dtype_lower:
            return Boolean
        elif 'datetime' in dtype_lower or 'timestamp' in dtype_lower:
            return DateTime
        elif 'object' in dtype_lower or 'string' in dtype_lower:
            # Use Text for long strings, String for short ones
            if max_length > 500:
                return Text
            else:
                return String(500)  # Generous length
        else:
            return Text  # Default to Text for flexibility
    
    def create_table_for_dataset(self, dataset_id: str, force_recreate: bool = False) -> Dict[str, Any]:
        """
        Create a real database table from dataset JSON data
        Returns: {"success": True, "table_name": "...", "columns": [...]}
        """
        dataset = self.db.query(Dataset).filter(Dataset.id == dataset_id).first()
        if not dataset:
            return {"success": False, "error": "Dataset not found"}
        
        # Generate table name
        table_name = self._sanitize_table_name(dataset_id, dataset.name)
        
        # Check if table already exists
        inspector = inspect(self.engine)
        table_exists = table_name in inspector.get_table_names()
        
        if table_exists and not force_recreate:
            # Ensure schema_json has the dynamic_table key (may be missing if table was created before)
            if not dataset.schema_json:
                dataset.schema_json = {}
            if not dataset.schema_json.get('dynamic_table') or not dataset.schema_json.get('column_mapping'):
                # Rebuild column mapping from existing table
                existing_cols = inspector.get_columns(table_name)
                # Try to infer column mapping from data
                sample_row = self.db.query(DataRow).filter(DataRow.dataset_id == dataset_id).first()
                if sample_row and sample_row.data:
                    column_mapping = {}
                    existing_col_names = [c['name'] for c in existing_cols if not c['name'].startswith('_')]
                    for orig_col in sample_row.data.keys():
                        sanitized = self._sanitize_column_name(orig_col)
                        if sanitized in existing_col_names:
                            column_mapping[orig_col] = sanitized
                    dataset.schema_json['column_mapping'] = column_mapping
                dataset.schema_json['dynamic_table'] = table_name
                from sqlalchemy.orm.attributes import flag_modified
                flag_modified(dataset, 'schema_json')
                self.db.commit()
                logger.info(f"Updated schema_json with dynamic_table: {table_name}")
            return {
                "success": True,
                "table_name": table_name,
                "message": "Table already exists",
                "exists": True
            }
        
        # Load data to infer schema
        rows = self.db.query(DataRow).filter(DataRow.dataset_id == dataset_id).limit(1000).all()
        if not rows:
            return {"success": False, "error": "No data to create table from"}
        
        data = [row.data for row in rows if row.data]
        df = pd.DataFrame(data)
        
        if df.empty:
            return {"success": False, "error": "No valid data"}
        
        # Drop existing table if force_recreate
        if table_exists and force_recreate:
            try:
                self.db.execute(text(f'DROP TABLE IF EXISTS "{table_name}"'))
                self.db.commit()
                logger.info(f"Dropped existing table: {table_name}")
            except Exception as e:
                logger.error(f"Error dropping table: {e}")
                self.db.rollback()
        
        # Build column definitions
        columns = []
        column_mapping = {}  # original_name -> sanitized_name
        
        # Add primary key
        columns.append(Column('_row_id', Integer, primary_key=True, autoincrement=True))
        columns.append(Column('_dataset_row_id', String(50), unique=True))  # Link to DataRow.id
        
        for col_name in df.columns:
            sanitized = self._sanitize_column_name(col_name)
            column_type = self._infer_column_type(df[col_name].dtype, df[col_name].dropna().tolist())
            
            # Store mapping
            column_mapping[col_name] = sanitized
            
            # Allow nulls for all columns
            columns.append(Column(sanitized, column_type, nullable=True))
        
        # Create table
        try:
            table = Table(table_name, self.metadata, *columns, extend_existing=True)
            table.create(self.engine, checkfirst=True)
            logger.info(f"✅ Created table: {table_name} with {len(columns)} columns")
            
            # Insert data
            inserted = self._populate_table(dataset_id, table_name, column_mapping)
            
            # Store table name in dataset metadata
            if not dataset.schema_json:
                dataset.schema_json = {}
            dataset.schema_json['dynamic_table'] = table_name
            dataset.schema_json['column_mapping'] = column_mapping
            from sqlalchemy.orm.attributes import flag_modified
            flag_modified(dataset, 'schema_json')
            self.db.commit()
            
            return {
                "success": True,
                "table_name": table_name,
                "columns": list(column_mapping.values()),
                "column_mapping": column_mapping,
                "rows_inserted": inserted,
                "message": f"Table created with {inserted} rows"
            }
        except Exception as e:
            logger.error(f"❌ Error creating table: {e}", exc_info=True)
            self.db.rollback()
            return {"success": False, "error": str(e)}
    
    def _populate_table(self, dataset_id: str, table_name: str, column_mapping: Dict[str, str]) -> int:
        """Populate table with data from DataRow"""
        rows = self.db.query(DataRow).filter(DataRow.dataset_id == dataset_id).all()
        
        if not rows:
            return 0
        
        # Prepare data for bulk insert
        data_to_insert = []
        for row in rows:
            if not row.data:
                continue
            
            row_dict = {'_dataset_row_id': row.id}
            
            # Map columns
            for original_col, sanitized_col in column_mapping.items():
                value = row.data.get(original_col)
                
                # Handle pandas NA/NaN
                if pd.isna(value):
                    value = None
                
                row_dict[sanitized_col] = value
            
            data_to_insert.append(row_dict)
        
        # Batch insert (in chunks to handle large datasets)
        if data_to_insert:
            batch_size = 500
            columns_str = ", ".join(data_to_insert[0].keys())
            values_str = ", ".join([f":{k}" for k in data_to_insert[0].keys()])
            insert_sql = text(f'INSERT INTO "{table_name}" ({columns_str}) VALUES ({values_str})')
            
            for i in range(0, len(data_to_insert), batch_size):
                batch = data_to_insert[i:i + batch_size]
                self.db.execute(insert_sql, batch)
                self.db.commit()
                logger.info(f"Inserted batch {i // batch_size + 1} ({len(batch)} rows)")
        
        return len(data_to_insert)
    
    def execute_raw_sql(self, dataset_id: str, sql_query: str, allow_modifications: bool = False) -> Dict[str, Any]:
        """
        Execute raw SQL query on dataset's dynamic table
        If allow_modifications=True, UPDATE/DELETE are allowed and child data is synced
        """
        dataset = self.db.query(Dataset).filter(Dataset.id == dataset_id).first()
        if not dataset:
            return {"success": False, "error": "Dataset not found"}
        
        # Get table name
        table_name = dataset.schema_json.get('dynamic_table') if dataset.schema_json else None
        
        # Fallback: compute expected table name if not in schema_json
        if not table_name:
            table_name = self._sanitize_table_name(dataset_id, dataset.name)
            inspector = inspect(self.engine)
            if table_name not in inspector.get_table_names():
                return {"success": False, "error": "Dynamic table not created for this dataset"}
        
        sql_lower = sql_query.strip().lower()
        
        # Security: Prevent access to system tables
        forbidden_tables = ['users', 'datasets', 'data_rows', 'api_keys', 'data_sources', 'ingestion_jobs']
        for forbidden in forbidden_tables:
            if forbidden in sql_lower:
                return {"success": False, "error": f"Access to system table '{forbidden}' not allowed"}
        
        # Determine query type
        is_modification = sql_lower.startswith(('update', 'delete', 'insert'))
        is_select = sql_lower.startswith('select')
        
        if is_modification and not allow_modifications:
            return {"success": False, "error": "Modification queries not allowed. Use allow_modifications=True"}
        
        try:
            # Execute query
            result = self.db.execute(text(sql_query))
            
            if is_select:
                # SELECT query - return results
                rows = result.fetchall()
                columns = result.keys()
                
                # Convert to list of dicts
                data = []
                for row in rows:
                    data.append(dict(zip(columns, row)))
                
                return {
                    "success": True,
                    "query_type": "SELECT",
                    "data": data,
                    "row_count": len(data),
                    "columns": list(columns)
                }
            else:
                # Modification query - commit and sync child data
                rows_affected = result.rowcount
                self.db.commit()
                
                # Sync child data in DataRow.data
                sync_result = self._sync_child_data_from_table(dataset_id, table_name)
                
                return {
                    "success": True,
                    "query_type": "MODIFICATION",
                    "rows_affected": rows_affected,
                    "child_data_synced": sync_result.get("rows_synced", 0),
                    "message": f"Modified {rows_affected} rows and updated child datasets"
                }
                
        except Exception as e:
            logger.error(f"SQL execution error: {e}", exc_info=True)
            self.db.rollback()
            return {"success": False, "error": str(e)}
    
    def _sync_child_data_from_table(self, dataset_id: str, table_name: str) -> Dict[str, Any]:
        """
        Sync child data in DataRow.data from dynamic table after modifications
        This keeps the child dataset in sync with SQL changes.
        Handles: UPDATE (data changes), DELETE (row removal), INSERT (new rows)
        """
        dataset = self.db.query(Dataset).filter(Dataset.id == dataset_id).first()
        if not dataset:
            return {"success": False, "error": "Dataset not found"}
        
        try:
            # Get column mapping (sanitized -> original)
            column_mapping = dataset.schema_json.get('column_mapping', {})
            reverse_mapping = {v: k for k, v in column_mapping.items()}  # sanitized -> original
            
            # Fetch all data from dynamic table
            result = self.db.execute(text(f'SELECT * FROM "{table_name}"'))
            rows = result.fetchall()
            columns = result.keys()
            
            # Track which DataRow IDs still exist in dynamic table
            surviving_row_ids = set()
            
            # Map back to original column names and update DataRow.data
            rows_synced = 0
            for row in rows:
                row_dict = dict(zip(columns, row))
                dataset_row_id = row_dict.get('_dataset_row_id')
                
                if not dataset_row_id:
                    continue
                
                surviving_row_ids.add(dataset_row_id)
                
                # Find corresponding DataRow
                data_row = self.db.query(DataRow).filter(DataRow.id == dataset_row_id).first()
                if not data_row:
                    continue
                
                # Build data dict with original column names
                updated_data = {}
                for sanitized_col, value in row_dict.items():
                    if sanitized_col.startswith('_'):  # Skip internal columns
                        continue
                    
                    original_col = reverse_mapping.get(sanitized_col, sanitized_col)
                    updated_data[original_col] = value
                
                # Update child data (parent_data stays untouched as original)
                data_row.data = updated_data
                rows_synced += 1
            
            # Delete DataRow entries that no longer exist in dynamic table (from DELETE SQL)
            all_data_rows = self.db.query(DataRow).filter(DataRow.dataset_id == dataset_id).all()
            rows_deleted = 0
            for dr in all_data_rows:
                if dr.id not in surviving_row_ids:
                    self.db.delete(dr)
                    rows_deleted += 1
            
            if rows_deleted > 0:
                logger.info(f"🗑️ Deleted {rows_deleted} orphaned DataRow entries after SQL DELETE")
            
            # Update dataset row count
            dataset.row_count = len(rows)
            
            self.db.commit()
            logger.info(f"✅ Synced {rows_synced} child datasets from table {table_name} (deleted {rows_deleted} orphans)")
            
            return {"success": True, "rows_synced": rows_synced, "rows_deleted": rows_deleted}
            
        except Exception as e:
            logger.error(f"❌ Error syncing child data: {e}", exc_info=True)
            self.db.rollback()
            return {"success": False, "error": str(e)}
    
    def sync_table_with_datarows(self, dataset_id: str) -> Dict[str, Any]:
        """Sync dynamic table with current DataRow data"""
        dataset = self.db.query(Dataset).filter(Dataset.id == dataset_id).first()
        if not dataset:
            return {"success": False, "error": "Dataset not found"}
        
        table_name = dataset.schema_json.get('dynamic_table') if dataset.schema_json else None
        # Fallback: compute expected table name
        if not table_name:
            table_name = self._sanitize_table_name(dataset_id, dataset.name)
            inspector = inspect(self.engine)
            if table_name not in inspector.get_table_names():
                return {"success": False, "error": "No dynamic table exists for this dataset"}
        
        try:
            # Clear table
            self.db.execute(text(f'DELETE FROM "{table_name}"'))
            
            # Repopulate
            column_mapping = dataset.schema_json.get('column_mapping', {})
            rows_inserted = self._populate_table(dataset_id, table_name, column_mapping)
            
            self.db.commit()
            
            return {
                "success": True,
                "table_name": table_name,
                "rows_synced": rows_inserted
            }
        except Exception as e:
            logger.error(f"Sync error: {e}")
            self.db.rollback()
            return {"success": False, "error": str(e)}
    
    def has_dynamic_table(self, dataset_id: str) -> bool:
        """Check if dataset has a dynamic table"""
        dataset = self.db.query(Dataset).filter(Dataset.id == dataset_id).first()
        if not dataset:
            return False
        
        inspector = inspect(self.engine)
        
        # First check schema_json
        if dataset.schema_json:
            table_name = dataset.schema_json.get('dynamic_table')
            if table_name and table_name in inspector.get_table_names():
                return True
        
        # Fallback: compute expected table name and check if it exists
        expected_name = self._sanitize_table_name(dataset_id, dataset.name)
        return expected_name in inspector.get_table_names()
    
    def get_table_info(self, dataset_id: str) -> Dict[str, Any]:
        """Get information about dataset's dynamic table"""
        dataset = self.db.query(Dataset).filter(Dataset.id == dataset_id).first()
        if not dataset:
            return {"error": "Dataset not found"}
        
        table_name = dataset.schema_json.get('dynamic_table') if dataset.schema_json else None
        
        # Fallback: compute expected table name if not in schema_json
        if not table_name:
            table_name = self._sanitize_table_name(dataset_id, dataset.name)
        
        inspector = inspect(self.engine)
        if table_name not in inspector.get_table_names():
            return {"error": "Table does not exist", "has_table": False}
        
        # Get columns
        columns = inspector.get_columns(table_name)
        
        # Get row count
        result = self.db.execute(text(f'SELECT COUNT(*) FROM "{table_name}"'))
        row_count = result.scalar()
        
        return {
            "has_table": True,
            "table_name": table_name,
            "columns": [{"name": col['name'], "type": str(col['type'])} for col in columns],
            "row_count": row_count,
            "column_mapping": dataset.schema_json.get('column_mapping', {})
        }
