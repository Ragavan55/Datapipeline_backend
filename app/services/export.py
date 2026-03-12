from sqlalchemy.orm import Session
from app.models.models import Dataset, DataRow
from app.models.extended_models import ExportJob
from typing import Optional, List, Dict, Any
import pandas as pd
import io
from datetime import datetime
import json


class ExportService:
    def __init__(self, db: Session):
        self.db = db

    def export_dataset(
        self, 
        dataset: Dataset, 
        format: str, 
        columns: Optional[List[str]] = None,
        filters: Optional[Dict[str, Any]] = None,
        limit: Optional[int] = None,
        offset: int = 0,
        options: Optional[Dict[str, Any]] = None,
        file_path: Optional[str] = None,
        multiple_fetches: Optional[List[Dict[str, Any]]] = None,
        sort_by: Optional[str] = None,
        sort_order: str = "asc"
    ) -> bytes:
        """Export dataset to specified format with AI-generated configuration support"""
        # Use APIAccessService for consistent data fetching with complex filters
        from app.services.api_access import APIAccessService
        
        api_service = APIAccessService(self.db)
        
        # Fetch data using the same logic as fetch operations
        result = api_service.fetch_data_with_specificity(
            dataset_id=str(dataset.id),
            columns=columns,
            filters=filters,
            sort_by=sort_by,
            sort_order=sort_order,
            limit=limit,
            offset=offset,
            multiple_fetches=multiple_fetches
        )
        
        # Convert result data to DataFrame
        df = pd.DataFrame(result.get('data', []))
        
        if df.empty:
            raise ValueError("No data to export with the specified filters")
        
        # Get options with defaults
        opts = options or {}

        # Export based on format
        if format == "csv":
            delimiter = opts.get("delimiter", ",")
            return df.to_csv(index=False, sep=delimiter).encode('utf-8')
            
        elif format in ["excel", "xlsx"]:
            output = io.BytesIO()
            sheet_name = opts.get("sheet_name", "Data")
            with pd.ExcelWriter(output, engine='openpyxl') as writer:
                df.to_excel(writer, index=False, sheet_name=sheet_name)
            return output.getvalue()
            
        elif format == "json":
            orient = opts.get("orient", "records")
            indent = opts.get("indent", 2)
            return df.to_json(orient=orient, indent=indent).encode('utf-8')
            
        elif format == "parquet":
            output = io.BytesIO()
            compression = opts.get("compression", "snappy")
            df.to_parquet(output, index=False, compression=compression)
            return output.getvalue()
            
        elif format == "sql":
            # Generate SQL INSERT statements
            table_name = opts.get("table_name", dataset.name.replace(" ", "_").lower())
            sql_statements = self._generate_sql_inserts(df, table_name)
            return sql_statements.encode('utf-8')
            
        elif format == "html":
            return df.to_html(index=False).encode('utf-8')
            
        elif format == "markdown":
            return df.to_markdown(index=False).encode('utf-8')
            
        else:
            raise ValueError(f"Unsupported format: {format}")
    
    def _generate_sql_inserts(self, df: pd.DataFrame, table_name: str) -> str:
        """Generate SQL INSERT statements from DataFrame"""
        statements = []
        
        # CREATE TABLE statement
        col_types = []
        for col in df.columns:
            dtype = df[col].dtype
            if dtype == 'int64':
                sql_type = 'INTEGER'
            elif dtype == 'float64':
                sql_type = 'REAL'
            elif dtype == 'bool':
                sql_type = 'BOOLEAN'
            else:
                sql_type = 'TEXT'
            col_types.append(f'"{col}" {sql_type}')
        
        create_stmt = f"CREATE TABLE IF NOT EXISTS {table_name} (\n  " + ",\n  ".join(col_types) + "\n);\n"
        statements.append(create_stmt)
        
        # INSERT statements
        for _, row in df.iterrows():
            values = []
            for val in row:
                if pd.isna(val):
                    values.append('NULL')
                elif isinstance(val, str):
                    # Escape single quotes for SQL
                    escaped_val = val.replace("'", "''")
                    values.append(f"'{escaped_val}'")
                elif isinstance(val, bool):
                    values.append('TRUE' if val else 'FALSE')
                else:
                    values.append(str(val))
            
            insert_stmt = f"INSERT INTO {table_name} VALUES ({', '.join(values)});"
            statements.append(insert_stmt)
        
        return "\n".join(statements)

    def export_with_ai_config(
        self,
        dataset_id: str,
        ai_config: Dict[str, Any]
    ) -> bytes:
        """Export dataset using AI-generated configuration"""
        dataset = self.db.query(Dataset).filter(Dataset.id == dataset_id).first()
        if not dataset:
            raise ValueError("Dataset not found")
        
        return self.export_dataset(
            dataset=dataset,
            format=ai_config.get("format", "csv"),
            columns=ai_config.get("columns"),
            filters=ai_config.get("filters"),
            options=ai_config.get("options")
        )

    def create_export_job(self, dataset_id: str, export_format: str, user_id: Optional[str] = None) -> ExportJob:
        """Create an export job record"""
        job = ExportJob(
            dataset_id=dataset_id,
            export_format=export_format,
            created_by=user_id,
            status="pending"
        )
        self.db.add(job)
        self.db.commit()
        self.db.refresh(job)
        return job

    def complete_export_job(self, job: ExportJob, file_path: str):
        """Mark export job as complete"""
        job.status = "completed"
        job.file_path = file_path
        job.completed_at = datetime.utcnow()
        self.db.commit()
