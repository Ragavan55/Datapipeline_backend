from typing import Optional, Dict, Any, List
from sqlalchemy.orm import Session
from app.models.models import Dataset, IngestionJob, DataRow, DataSource, JobStatus
from app.utils.logger import log_structured
from app.utils.idgen import new_id
import pandas as pd
import io
import requests


class DataIngestionService:
    def __init__(self, db: Session, logger=None):
        self.db = db
        self.logger = logger

    def create_dataset(self, name: str, source_type: str, original_format: Optional[str], description: Optional[str] = None) -> Dataset:
        ds = Dataset(name=name, source_type=source_type, original_format=original_format, description=description)
        self.db.add(ds)
        self.db.commit()
        self.db.refresh(ds)
        log_structured(self.logger or __import__("logging").getLogger(__name__), "dataset_created", dataset_id=ds.id)
        return ds

    def create_ingestion_job(self, dataset: Dataset) -> IngestionJob:
        job = IngestionJob(dataset_id=dataset.id, status=JobStatus.pending)
        self.db.add(job)
        self.db.commit()
        self.db.refresh(job)
        return job

    def ingest_from_file(self, dataset: Dataset, file_bytes: bytes, filename: str) -> IngestionJob:
        job = self.create_ingestion_job(dataset)
        job.status = JobStatus.running
        self.db.commit()
        try:
            # Validate file is not empty
            if not file_bytes or len(file_bytes) == 0:
                raise ValueError("File is empty or no data received")
            
            df = self._read_bytes(file_bytes, filename)
            
            # Validate dataframe
            if df is None:
                raise ValueError("Failed to read file - unable to parse data")
            
            if df.empty:
                raise ValueError("No data could be read from file - file appears to be empty")
            
            if len(df.columns) == 0:
                raise ValueError("File has no columns - unable to determine data structure")
            
            # Clean and preprocess dataframe
            df = self._clean_dataframe(df)
            
            # Check again after cleaning
            if df.empty:
                raise ValueError("All rows were removed during data cleaning - no valid data found")
            
            # Store rows with proper error handling
            try:
                self._store_rows(dataset, df)
            except Exception as store_err:
                raise ValueError(f"Failed to store data in database: {str(store_err)}")
            
            # Update dataset metadata
            dataset.row_count = len(df)
            dataset.column_count = len(df.columns)
            dataset.schema_json = self._generate_schema(df)
            self.db.add(dataset)
            self.db.commit()
            self.db.refresh(dataset)
            
            # Mark job as completed
            job.status = JobStatus.completed
            job.records_processed = len(df)
            self.db.commit()
            self.db.refresh(job)
            
            # Create Version 1 automatically for first upload (after job completion)
            try:
                from app.services.versioning import VersioningService
                versioning_svc = VersioningService(self.db)
                version = versioning_svc.create_version(
                    dataset, 
                    description="Initial dataset upload",
                    created_by="system"
                )
                if version:
                    log_structured(
                        self.logger or __import__("logging").getLogger(__name__),
                        "version_created",
                        dataset_id=dataset.id,
                        version_number=version.version_number,
                        version_id=version.id
                    )
            except Exception as e:
                # Log but don't fail the ingestion if versioning fails
                import traceback
                log_structured(
                    self.logger or __import__("logging").getLogger(__name__),
                    "version_creation_failed",
                    dataset_id=dataset.id,
                    error=str(e),
                    traceback=traceback.format_exc()
                )
            
            log_structured(
                self.logger or __import__("logging").getLogger(__name__),
                "ingestion_completed",
                dataset_id=dataset.id,
                rows=len(df),
                columns=len(df.columns)
            )
        except Exception as e:
            job.status = JobStatus.failed
            job.error_message = str(e)
            self.db.commit()
            
            log_structured(
                self.logger or __import__("logging").getLogger(__name__),
                "ingestion_failed",
                dataset_id=dataset.id,
                error=str(e)
            )
            raise
        return job

    def ingest_from_url(self, dataset: Dataset, url: str, format_hint: Optional[str] = None) -> IngestionJob:
        job = self.create_ingestion_job(dataset)
        job.status = JobStatus.running
        self.db.commit()
        try:
            resp = requests.get(url, timeout=30)
            resp.raise_for_status()
            
            if not resp.content:
                raise ValueError("Downloaded file is empty")
            
            return self.ingest_from_file(dataset, resp.content, url)
        except Exception as e:
            job.status = JobStatus.failed
            job.error_message = str(e)
            self.db.commit()
            raise

    def _read_bytes(self, data: bytes, filename: str):
        """Read bytes into pandas DataFrame based on file extension"""
        lower = filename.lower()
        
        try:
            if lower.endswith(".csv") or lower.endswith(".txt"):
                # Try different encodings for CSV files
                for encoding in ['utf-8', 'latin-1', 'iso-8859-1', 'cp1252']:
                    try:
                        df = pd.read_csv(io.BytesIO(data), encoding=encoding, low_memory=False)
                        if not df.empty:
                            return df
                    except (UnicodeDecodeError, pd.errors.ParserError):
                        continue
                # If all fail, use error handling
                return pd.read_csv(io.BytesIO(data), encoding='utf-8', errors='ignore', low_memory=False)
            
            elif lower.endswith(".json"):
                # Try both records and lines format
                try:
                    return pd.read_json(io.BytesIO(data), orient="records")
                except:
                    try:
                        return pd.read_json(io.BytesIO(data), lines=True)
                    except:
                        raise ValueError("Unable to parse JSON file - invalid format")
            
            elif lower.endswith(".xlsx") or lower.endswith(".xls"):
                try:
                    return pd.read_excel(io.BytesIO(data))
                except Exception as e:
                    raise ValueError(f"Unable to read Excel file: {str(e)}")
            
            elif lower.endswith(".parquet"):
                try:
                    return pd.read_parquet(io.BytesIO(data))
                except Exception as e:
                    raise ValueError(f"Unable to read Parquet file: {str(e)}")
            
            else:
                # fallback try csv
                try:
                    return pd.read_csv(io.BytesIO(data), encoding='utf-8', low_memory=False)
                except Exception:
                    raise ValueError(f"Unsupported file format or unable to parse file: {filename}")
        
        except Exception as e:
            if isinstance(e, ValueError):
                raise
            raise ValueError(f"Error reading file {filename}: {str(e)}")

    def _store_rows(self, dataset: Dataset, df) -> None:
        """Store dataframe rows with proper type conversion"""
        # Delete existing rows for this dataset
        self.db.query(DataRow).filter(DataRow.dataset_id == dataset.id).delete()
        self.db.commit()
        
        batch_size = 1000
        rows_to_add = []
        
        # Use enumerate to ensure sequential row indices starting from 0
        for row_index, (_, row) in enumerate(df.iterrows()):
            # Convert to dict and handle special types
            row_dict = {}
            for col in df.columns:
                val = row[col]
                # Handle NaN and None
                if pd.isna(val) or val is None:
                    row_dict[str(col)] = None
                # Handle timestamps and dates
                elif isinstance(val, (pd.Timestamp, pd.DatetimeTZDtype)):
                    row_dict[str(col)] = str(val)
                # Handle numpy types
                elif hasattr(val, 'item'):  # numpy types
                    try:
                        row_dict[str(col)] = val.item()  # Convert to Python native type
                    except:
                        row_dict[str(col)] = str(val)
                # Handle other types
                elif isinstance(val, (int, float, str, bool)):
                    row_dict[str(col)] = val
                else:
                    row_dict[str(col)] = str(val)
            
            # Set both parent_data (original) and data (working copy)
            dr = DataRow(
                dataset_id=dataset.id, 
                row_index=row_index,  # Use sequential index from enumerate
                parent_data=row_dict, 
                data=row_dict.copy()
            )
            rows_to_add.append(dr)
            
            # Batch commit for performance
            if len(rows_to_add) >= batch_size:
                self.db.bulk_save_objects(rows_to_add)
                self.db.commit()
                rows_to_add = []
        
        # Commit remaining rows
        if rows_to_add:
            self.db.bulk_save_objects(rows_to_add)
            self.db.commit()
    
    def _clean_dataframe(self, df: pd.DataFrame) -> pd.DataFrame:
        """Clean and normalize dataframe"""
        # Strip whitespace from column names
        df.columns = df.columns.astype(str).str.strip()
        
        # Remove duplicate columns
        df = df.loc[:, ~df.columns.duplicated()]
        
        # Remove completely empty rows first
        df = df.dropna(how='all')
        
        # Convert object columns to appropriate types
        for col in df.columns:
            if df[col].dtype == 'object':
                # First, strip whitespace from string columns (only for non-null values)
                df[col] = df[col].apply(lambda x: x.strip() if isinstance(x, str) else x)
                
                # Replace various null representations with actual NaN
                df[col] = df[col].replace([
                    'nan', 'NaN', 'NAN', 
                    'None', 'none', 'NONE',
                    '',
                    'null', 'NULL', 'Null',
                    'NA', 'N/A', 'n/a',
                    '#N/A', '#NA'
                ], None)
                
                # Try to convert to numeric first (more common)
                try:
                    converted = pd.to_numeric(df[col], errors='coerce')
                    # Only keep if more than 30% are valid numbers
                    if converted.notna().sum() > len(df) * 0.3 and converted.notna().sum() > 0:
                        df[col] = converted
                        continue
                except:
                    pass
                
                # Try to convert to datetime
                try:
                    converted = pd.to_datetime(df[col], errors='coerce')
                    # Only keep if more than 30% are valid dates
                    if converted.notna().sum() > len(df) * 0.3 and converted.notna().sum() > 0:
                        df[col] = converted
                        continue
                except:
                    pass
        
        # Reset index to ensure sequential 0-based indexing
        df = df.reset_index(drop=True)
        
        return df
    
    def _generate_schema(self, df: pd.DataFrame) -> Dict[str, Any]:
        """Generate detailed schema information"""
        columns = []
        for col in df.columns:
            col_info = {
                "name": str(col),
                "dtype": str(df[col].dtype),
                "null_count": int(df[col].isna().sum()),
                "unique_count": int(df[col].nunique())
            }
            
            # Add type-specific info
            if pd.api.types.is_numeric_dtype(df[col]):
                try:
                    col_info["min"] = float(df[col].min()) if not df[col].isna().all() else None
                    col_info["max"] = float(df[col].max()) if not df[col].isna().all() else None
                    col_info["mean"] = float(df[col].mean()) if not df[col].isna().all() else None
                except:
                    col_info["min"] = None
                    col_info["max"] = None
                    col_info["mean"] = None
            
            columns.append(col_info)
        
        return {"columns": columns}
