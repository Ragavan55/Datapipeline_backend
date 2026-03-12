"""
AI Service for data cleaning, query generation, and report creation
Uses advanced language models via Groq API
"""
import os
import json
import requests
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session
from app.models.models import Dataset, DataRow, QualityIssue
from app.utils.logger import log_structured
from app.config import settings
import logging

logger = logging.getLogger(__name__)


class AIService:
    """AI-powered data manipulation using advanced language models"""
    
    def __init__(self, db: Session):
        self.db = db
        # Groq API access - get from settings
        api_key_raw = settings.groq_api_key or os.getenv("GROQ_API_KEY", "")
        self.api_key = api_key_raw.strip().strip('"').strip("'") if api_key_raw else ""
        self.api_url = "https://api.groq.com/openai/v1/chat/completions"
        self.model = "llama-3.3-70b-versatile"  # AI model via Groq
        
        # Log API key status
        if self.api_key:
            logger.info(f"✅ AI Service ENABLED via Groq API (key: ...{self.api_key[-4:]})")
        else:
            logger.info("⚠️ No API key - using smart fallback mode")
    
    def _call_llm(self, messages: List[Dict[str, str]], temperature: float = 0.7, timeout: int = 15) -> str:
        """Call AI model via Groq API with timeout"""
        if not self.api_key:
            # Fallback for development without API key
            logger.warning("No API key configured - using fallback")
            return self._fallback_response(messages)
        
        try:
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            }
            
            payload = {
                "model": self.model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": 1500  # Reduced for faster response
            }
            
            logger.info(f"🚀 Calling Groq API (timeout: {timeout}s)")
            response = requests.post(self.api_url, headers=headers, json=payload, timeout=timeout)
            response.raise_for_status()
            
            result = response.json()
            logger.info("✅ Groq API call successful")
            return result["choices"][0]["message"]["content"]
            
        except requests.exceptions.Timeout:
            logger.error(f"⏱️ API timeout after {timeout}s - using fallback")
            return self._fallback_response(messages)
        except Exception as e:
            logger.error(f"❌ LLM API error: {str(e)}")
            logger.error(f"Error type: {type(e).__name__}")
            if hasattr(e, 'response') and hasattr(e.response, 'text'):
                logger.error(f"API Response: {e.response.text}")
            return self._fallback_response(messages)
    
    def _fallback_response(self, messages: List[Dict[str, str]]) -> str:
        """Intelligent fallback when API is unavailable"""
        user_msg = next((m["content"] for m in messages if m["role"] == "user"), "")
        lower_msg = user_msg.lower()
        
        # Extract column names from message
        import re
        
        # Pattern matching for common requests
        if "duplicate" in lower_msg:
            # Try to extract columns
            columns = self._extract_columns_from_text(user_msg)
            if columns:
                return f"I'll help you remove duplicates based on: {', '.join(columns)}. Use the cleaning query generation endpoint to create the operation."
            else:
                return "I can help you remove duplicates. Please specify which columns to check (e.g., 'based on email' or 'using name and email')."
        
        elif "missing" in lower_msg or "null" in lower_msg or "empty" in lower_msg:
            columns = self._extract_columns_from_text(user_msg)
            action = "remove rows" if "remove" in lower_msg or "delete" in lower_msg else "fill values"
            if columns:
                return f"I'll help you {action} with missing values in: {', '.join(columns)}."
            else:
                return "I can help handle missing/null values. Options: 1) Remove rows, 2) Fill with default value, 3) Fill with mean/median."
        
        elif "export" in lower_msg or "download" in lower_msg:
            # Detect format
            fmt = "csv"
            if "excel" in lower_msg or "xlsx" in lower_msg:
                fmt = "excel"
            elif "json" in lower_msg:
                fmt = "json"
            elif "parquet" in lower_msg:
                fmt = "parquet"
            elif "sql" in lower_msg:
                fmt = "sql"
            
            columns = self._extract_columns_from_text(user_msg)
            col_text = f" with columns: {', '.join(columns)}" if columns else ""
            return f"I'll help you export as {fmt.upper()}{col_text}. Use the export generation endpoint."
        
        elif "report" in lower_msg or "summary" in lower_msg or "analysis" in lower_msg:
            return "I'll generate a comprehensive data quality report with statistics, issues, and recommendations."
        
        elif "clean" in lower_msg or "fix" in lower_msg:
            return "I can help clean your data. Common operations: remove duplicates, fill missing values, remove outliers, standardize formats. What specific issue would you like to address?"
        
        else:
            return "I can help you with:\n1. Remove duplicates\n2. Handle missing values\n3. Export data (CSV, Excel, JSON, SQL, etc.)\n4. Generate quality reports\n5. Clean and transform data\nWhat would you like to do?"
    
    def _extract_columns_from_text(self, text: str) -> List[str]:
        """Extract column names from natural language text"""
        import re
        
        # Common patterns for column references
        patterns = [
            r'based on\s+([a-zA-Z_\s,and]+)',
            r'using\s+([a-zA-Z_\s,and]+)',
            r'column[s]?\s+([a-zA-Z_\s,and]+)',
            r'in\s+([a-zA-Z_][a-zA-Z0-9_]*)\s+column',
            r'the\s+([a-zA-Z_][a-zA-Z0-9_]*)\s+field',
        ]
        
        columns = []
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                col_text = match.group(1)
                # Split by common delimiters
                cols = re.split(r'[,\s]+and\s+|[,\s]+', col_text)
                columns.extend([c.strip() for c in cols if c.strip() and len(c.strip()) > 1])
        
        # Remove duplicates and common words
        stop_words = {'the', 'a', 'an', 'in', 'on', 'at', 'to', 'for', 'with', 'by'}
        columns = [c for c in columns if c.lower() not in stop_words]
        
        return list(dict.fromkeys(columns))  # Remove duplicates while preserving order
    
    def generate_cleaning_query(self, dataset_id: str, user_request: str) -> Dict[str, Any]:
        """Generate data cleaning operations based on user request"""
        # Get dataset info
        dataset = self.db.query(Dataset).filter(Dataset.id == dataset_id).first()
        if not dataset:
            return {"error": "Dataset not found"}
        
        # Get sample data
        sample_rows = self.db.query(DataRow).filter(
            DataRow.dataset_id == dataset_id
        ).limit(5).all()
        
        sample_data = [row.data for row in sample_rows if row.data]
        
        # Get quality issues
        issues = self.db.query(QualityIssue).filter(
            QualityIssue.dataset_id == dataset_id
        ).limit(10).all()
        
        issues_summary = [
            {"type": issue.issue_type, "column": issue.column_name, "severity": issue.severity}
            for issue in issues
        ]
        
        # Get available columns
        available_columns = [col['name'] for col in dataset.schema_json.get('columns', [])]
        
        # Try intelligent parsing first (works without API key)
        parsed_plan = self._parse_cleaning_request(user_request, available_columns, dataset.row_count)
        
        # If we have API key, enhance with LLM
        if self.api_key:
            # Build context for LLM
            context = f"""
Dataset: {dataset.name}
Columns: {', '.join(available_columns)}
Row Count: {dataset.row_count}
Sample Data (first 3 rows): {json.dumps(sample_data[:3], indent=2)}
Known Quality Issues: {json.dumps(issues_summary, indent=2)}
"""
            
            prompt = f"""You are a data cleaning expert. Generate a structured cleaning plan for this dataset.

{context}

User Request: {user_request}

Generate a JSON response with the following structure:
{{
  "operations": [
    {{
      "type": "remove_duplicates" | "fill_missing" | "remove_rows" | "transform_column" | "remove_outliers",
      "column": "column_name",
      "parameters": {{}},
      "reason": "why this operation is needed"
    }}
  ],
  "explanation": "Brief explanation of the cleaning plan",
  "estimated_impact": "How many rows/values will be affected"
}}

Only respond with valid JSON, no additional text."""
            
            messages = [
                {"role": "system", "content": "You are a data quality expert specializing in data cleaning and ETL operations."},
                {"role": "user", "content": prompt}
            ]
            
            response = self._call_llm(messages, temperature=0.3)
            
            try:
                # Parse JSON response
                return json.loads(response)
            except json.JSONDecodeError:
                # Fall back to parsed plan
                return parsed_plan
        
        return parsed_plan
    
    def _parse_cleaning_request(self, request: str, available_columns: List[str], row_count: int) -> Dict[str, Any]:
        """Parse cleaning request without LLM using pattern matching"""
        import re
        
        lower_request = request.lower()
        operations = []
        explanation_parts = []
        
        # Extract columns from request
        mentioned_columns = self._extract_columns_from_text(request)
        # Match with available columns (case-insensitive)
        valid_columns = []
        for mentioned in mentioned_columns:
            for available in available_columns:
                if mentioned.lower() == available.lower():
                    valid_columns.append(available)
                    break
        
        # Pattern 1: Remove duplicates
        if re.search(r'\b(remove|delete|drop|eliminate)\b.*\b(duplicate|duplication)', lower_request):
            if valid_columns:
                operations.append({
                    "type": "remove_duplicates",
                    "columns": valid_columns,
                    "parameters": {"keep": "first"},
                    "reason": f"Remove duplicate rows based on {', '.join(valid_columns)}"
                })
                explanation_parts.append(f"Remove duplicates using {', '.join(valid_columns)} as key")
            else:
                operations.append({
                    "type": "remove_duplicates",
                    "columns": [],
                    "parameters": {"keep": "first"},
                    "reason": "Remove exact duplicate rows"
                })
                explanation_parts.append("Remove exact duplicate rows")
        
        # Pattern 2: Fill missing values
        fill_pattern = re.search(r'\b(fill|replace|handle)\b.*\b(missing|null|empty|nan)', lower_request)
        if fill_pattern:
            fill_value = None
            fill_method = "drop"
            
            if "average" in lower_request or "mean" in lower_request:
                fill_method = "mean"
                fill_value = "mean"
            elif "median" in lower_request:
                fill_method = "median"
                fill_value = "median"
            elif "zero" in lower_request or " 0" in request:
                fill_method = "constant"
                fill_value = 0
            elif "forward" in lower_request or "ffill" in lower_request:
                fill_method = "ffill"
            elif "backward" in lower_request or "bfill" in lower_request:
                fill_method = "bfill"
            
            target_cols = valid_columns if valid_columns else available_columns
            for col in target_cols:
                operations.append({
                    "type": "fill_missing",
                    "column": col,
                    "parameters": {"method": fill_method, "value": fill_value},
                    "reason": f"Fill missing values in {col} using {fill_method}"
                })
            explanation_parts.append(f"Fill missing values using {fill_method}")
        
        # Pattern 3: Remove rows with missing values
        if re.search(r'\b(remove|delete|drop)\b.*\b(missing|null|empty|nan|row)', lower_request) and not fill_pattern:
            target_cols = valid_columns if valid_columns else []
            operations.append({
                "type": "remove_rows",
                "columns": target_cols,
                "parameters": {"condition": "any_null"},
                "reason": f"Remove rows with missing values in {', '.join(target_cols) if target_cols else 'any column'}"
            })
            explanation_parts.append(f"Remove rows with nulls")
        
        # Pattern 4: Remove outliers
        if re.search(r'\b(remove|delete|filter)\b.*\b(outlier|anomal)', lower_request):
            for col in (valid_columns if valid_columns else available_columns):
                operations.append({
                    "type": "remove_outliers",
                    "column": col,
                    "parameters": {"method": "iqr", "threshold": 1.5},
                    "reason": f"Remove statistical outliers in {col}"
                })
            explanation_parts.append("Remove outliers using IQR method")
        
        # Pattern 5: Standardize/Transform
        if re.search(r'\b(standardize|normalize|transform|format|convert)', lower_request):
            for col in valid_columns:
                transform_type = "lowercase"
                if "uppercase" in lower_request or "upper" in lower_request:
                    transform_type = "uppercase"
                elif "title" in lower_request or "capitalize" in lower_request:
                    transform_type = "titlecase"
                elif "trim" in lower_request or "strip" in lower_request:
                    transform_type = "strip"
                
                operations.append({
                    "type": "transform_column",
                    "column": col,
                    "parameters": {"transformation": transform_type},
                    "reason": f"Standardize {col} format"
                })
            explanation_parts.append(f"Standardize format in {', '.join(valid_columns)}")
        
        # Build response
        if not operations:
            return {
                "operations": [],
                "explanation": "Could not parse specific cleaning operations. Please be more specific (e.g., 'remove duplicates based on email' or 'fill missing salary with average').",
                "estimated_impact": "0 rows"
            }
        
        explanation = ". ".join(explanation_parts) + "."
        estimated_rows = min(row_count, max(1, int(row_count * 0.1)))  # Rough estimate
        
        return {
            "operations": operations,
            "explanation": explanation,
            "estimated_impact": f"Approximately {estimated_rows} rows may be affected"
        }
    
    def generate_export_format(self, dataset_id: str, format_request: str) -> Dict[str, Any]:
        """Generate export configuration based on user request - uses enhanced query parsing"""
        dataset = self.db.query(Dataset).filter(Dataset.id == dataset_id).first()
        if not dataset:
            return {"error": "Dataset not found"}
        
        available_columns = [col['name'] for col in dataset.schema_json.get('columns', [])]
        
        # Use the robust parse_enhanced_fetch_query for filter/column parsing
        fetch_config = self.parse_enhanced_fetch_query(dataset_id, format_request)
        
        # Detect export format from request
        format_type = self._detect_export_format(format_request)
        
        # Extract format-specific options
        options = self._parse_export_options(format_request, format_type)
        
        # Build export config using the robust fetch parser results
        export_config = {
            "format": format_type,
            "columns": fetch_config.get("columns"),
            "filters": fetch_config.get("filters"),
            "limit": fetch_config.get("limit"),
            "offset": fetch_config.get("offset", 0),
            "sort_by": fetch_config.get("sort_by"),
            "sort_order": fetch_config.get("sort_order", "asc"),
            "multiple_fetches": fetch_config.get("multiple_fetches"),
            "options": options
        }
        
        # If we have API key, enhance with LLM for complex requests
        if self.api_key and any(word in format_request.lower() for word in ['complex', 'transform', 'calculate', 'aggregate']):
            prompt = f"""Generate an export configuration for this dataset.

Dataset: {dataset.name}
Columns: {', '.join(available_columns)}
Rows: {dataset.row_count}

User Request: {format_request}

Current parsed config: {json.dumps(export_config, indent=2)}

Enhance or correct this configuration if needed. Generate a JSON response:
{{
  "format": "csv" | "xlsx" | "json" | "parquet" | "sql" | "html" | "markdown",
  "columns": ["list", "of", "columns"],  // empty/null means all columns
  "filters": {{}},  // filters with operators like {{"age": {{"gt": 18}}}},
  "limit": number or null,
  "offset": number,
  "sort_by": "column_name" or null,
  "sort_order": "asc" | "desc",
  "options": {{}}  // format-specific options
}}

Only respond with valid JSON."""
            
            messages = [
                {"role": "system", "content": "You are a data export specialist."},
                {"role": "user", "content": prompt}
            ]
            
            response = self._call_llm(messages, temperature=0.3)
            
            try:
                enhanced_config = json.loads(response)
                # Merge with parsed config, preferring LLM enhancements
                for key in ['format', 'columns', 'filters', 'limit', 'sort_by', 'sort_order', 'options']:
                    if key in enhanced_config and enhanced_config[key] is not None:
                        export_config[key] = enhanced_config[key]
                return export_config
            except json.JSONDecodeError:
                logger.warning("LLM returned invalid JSON, using parsed config")
                return export_config
        
        return export_config
    
    def _detect_export_format(self, request: str) -> str:
        """Detect export format from request"""
        import re
        lower_request = request.lower()
        
        # Priority order for format detection
        if re.search(r'\b(excel|xlsx|spreadsheet)\b', lower_request):
            return "xlsx"
        elif re.search(r'\bparquet\b', lower_request):
            return "parquet"
        elif re.search(r'\bjson\b', lower_request):
            return "json"
        elif re.search(r'\bsql\b', lower_request):
            return "sql"
        elif re.search(r'\bhtml\b', lower_request):
            return "html"
        elif re.search(r'\b(markdown|md)\b', lower_request):
            return "markdown"
        elif re.search(r'\bcsv\b', lower_request):
            return "csv"
        else:
            # Default to CSV if no format specified
            return "csv"
    
    def _parse_export_options(self, request: str, format_type: str) -> Dict[str, Any]:
        """Parse format-specific export options"""
        import re
        lower_request = request.lower()
        options = {}
        
        if format_type == "csv":
            if "semicolon" in lower_request or ";" in request:
                options["delimiter"] = ";"
            elif "tab" in lower_request:
                options["delimiter"] = "\t"
            elif "pipe" in lower_request or "|" in request:
                options["delimiter"] = "|"
            else:
                options["delimiter"] = ","
        
        elif format_type in ["xlsx", "excel"]:
            # Extract sheet name if mentioned
            sheet_match = re.search(r'sheet\s+(?:named?\s+)?["\']?([^"\']+)["\']?', lower_request, re.IGNORECASE)
            if sheet_match:
                options["sheet_name"] = sheet_match.group(1).strip()
            else:
                options["sheet_name"] = "Data"
        
        elif format_type == "json":
            if "split" in lower_request:
                options["orient"] = "split"
            elif "index" in lower_request:
                options["orient"] = "index"
            elif "columns" in lower_request:
                options["orient"] = "columns"
            else:
                options["orient"] = "records"  # Default
            
            # Check for pretty printing
            if "pretty" in lower_request or "formatted" in lower_request:
                options["indent"] = 2
            else:
                options["indent"] = None
        
        elif format_type == "parquet":
            if "gzip" in lower_request:
                options["compression"] = "gzip"
            elif "brotli" in lower_request:
                options["compression"] = "brotli"
            elif "uncompressed" in lower_request or "no compression" in lower_request:
                options["compression"] = None
            else:
                options["compression"] = "snappy"  # Default
        
        elif format_type == "sql":
            # Extract table name if mentioned
            table_match = re.search(r'table\s+(?:named?\s+)?["\']?([a-zA-Z_][a-zA-Z0-9_]*)["\']?', lower_request, re.IGNORECASE)
            if table_match:
                options["table_name"] = table_match.group(1)
        
        return options
    
    def _parse_export_request(self, request: str, available_columns: List[str]) -> Dict[str, Any]:
        """Parse export request without LLM"""
        import re
        
        lower_request = request.lower()
        
        # Detect format
        fmt = "csv"  # default
        if re.search(r'\b(excel|xlsx|spreadsheet)\b', lower_request):
            fmt = "xlsx"
        elif re.search(r'\bjson\b', lower_request):
            fmt = "json"
        elif re.search(r'\bparquet\b', lower_request):
            fmt = "parquet"
        elif re.search(r'\bsql\b', lower_request):
            fmt = "sql"
        elif re.search(r'\bhtml\b', lower_request):
            fmt = "html"
        elif re.search(r'\b(markdown|md)\b', lower_request):
            fmt = "markdown"
        
        # Extract column names
        mentioned_columns = self._extract_columns_from_text(request)
        valid_columns = []
        for mentioned in mentioned_columns:
            for available in available_columns:
                if mentioned.lower() == available.lower():
                    valid_columns.append(available)
                    break
        
        # Detect "only" or "just" for explicit column selection
        if re.search(r'\b(only|just)\b', lower_request) and valid_columns:
            columns = valid_columns
        elif re.search(r'\b(all|every|complete)\b', lower_request):
            columns = []  # Empty means all
        elif valid_columns and len(valid_columns) < len(available_columns):
            columns = valid_columns
        else:
            columns = []  # Default to all
        
        # Detect filters
        filters = {}
        # Look for "where" or "filter" patterns
        filter_match = re.search(r'where\s+(\w+)\s*(is|equals|=|>|<|>=|<=)\s*([^\s,]+)', lower_request)
        if filter_match:
            col, op, val = filter_match.groups()
            # Match column
            for available in available_columns:
                if col.lower() == available.lower():
                    filters[available] = val.strip()
                    break
        
        # Detect department/category filters
        for col in available_columns:
            if col.lower() in lower_request:
                # Look for value after column name
                pattern = rf'{col.lower()}\s+(is|to|=|equals)\s+([^\s,]+)'
                match = re.search(pattern, lower_request)
                if match:
                    filters[col] = match.group(2).strip()
        
        # Format-specific options
        options = {}
        if fmt == "csv":
            if "semicolon" in lower_request:
                options["delimiter"] = ";"
            elif "tab" in lower_request:
                options["delimiter"] = "\t"
            else:
                options["delimiter"] = ","
        elif fmt in ["xlsx", "excel"]:
            # Extract sheet name if mentioned
            sheet_match = re.search(r'sheet\s+(?:named?\s+)?["\']?([^"\']+)["\']?', lower_request, re.IGNORECASE)
            if sheet_match:
                options["sheet_name"] = sheet_match.group(1).strip()
            else:
                options["sheet_name"] = "Data"
        elif fmt == "json":
            if "records" in lower_request:
                options["orient"] = "records"
            elif "split" in lower_request:
                options["orient"] = "split"
            else:
                options["orient"] = "records"
        
        # Parse row-specific patterns (first N, last N, rows N-M)
        limit = None
        offset = 0
        
        # Pattern: "first N rows"
        first_match = re.search(r'first\s+(\d+)\s+rows?', lower_request)
        if first_match:
            limit = int(first_match.group(1))
            offset = 0
        
        # Pattern: "last N rows"
        last_match = re.search(r'last\s+(\d+)\s+rows?', lower_request)
        if last_match:
            limit = int(last_match.group(1))
            offset = -1  # Special marker for "from end"
        
        # Pattern: "rows N to M" or "rows N-M"
        range_match = re.search(r'rows?\s+(\d+)\s*(?:to|-|through)\s*(\d+)', lower_request)
        if range_match:
            start = int(range_match.group(1))
            end = int(range_match.group(2))
            offset = start - 1
            limit = end - start + 1
        
        return {
            "format": fmt,
            "columns": columns,
            "filters": filters,
            "limit": limit,
            "offset": offset,
            "transformations": [],
            "options": options
        }
    
    def generate_report(self, dataset_id: str, report_request: str) -> Dict[str, Any]:
        """Generate a data quality report based on user request"""
        dataset = self.db.query(Dataset).filter(Dataset.id == dataset_id).first()
        if not dataset:
            return {"error": "Dataset not found"}
        
        # Get quality metrics
        issues = self.db.query(QualityIssue).filter(
            QualityIssue.dataset_id == dataset_id
        ).all()
        
        issues_by_type = {}
        issues_by_column = {}
        for issue in issues:
            issues_by_type[issue.issue_type] = issues_by_type.get(issue.issue_type, 0) + 1
            if issue.column_name:
                issues_by_column[issue.column_name] = issues_by_column.get(issue.column_name, 0) + 1
        
        prompt = f"""Generate a comprehensive data quality report.

Dataset: {dataset.name}
Rows: {dataset.row_count}
Columns: {dataset.column_count}

Quality Issues Summary:
- Total Issues: {len(issues)}
- By Type: {json.dumps(issues_by_type, indent=2)}
- By Column: {json.dumps(issues_by_column, indent=2)}

User Request: {report_request}

Generate a structured report in JSON format:
{{
  "title": "Report title",
  "summary": "Executive summary paragraph",
  "sections": [
    {{
      "heading": "Section name",
      "content": "Section content",
      "metrics": {{}}
    }}
  ],
  "recommendations": ["List of actionable recommendations"],
  "format": "markdown" | "html" | "text"
}}

Only respond with valid JSON."""
        
        messages = [
            {"role": "system", "content": "You are a data quality analyst creating comprehensive reports."},
            {"role": "user", "content": prompt}
        ]
        
        response = self._call_llm(messages, temperature=0.5)
        
        try:
            return json.loads(response)
        except json.JSONDecodeError:
            # Generate basic report
            return {
                "title": f"Data Quality Report: {dataset.name}",
                "summary": f"Dataset contains {dataset.row_count} rows and {dataset.column_count} columns with {len(issues)} quality issues detected.",
                "sections": [
                    {
                        "heading": "Quality Issues",
                        "content": f"Found {len(issues)} issues across the dataset.",
                        "metrics": {"total_issues": len(issues), "by_type": issues_by_type}
                    }
                ],
                "recommendations": [
                    "Review and fix quality issues",
                    "Run data profiling to identify additional problems",
                    "Apply cleaning rules to improve data quality"
                ],
                "format": "markdown"
            }
    
    def chat_response(self, dataset_id: Optional[str], user_message: str, conversation_history: List[Dict[str, str]] = None) -> str:
        """Generate conversational AI response for data operations"""
        if conversation_history is None:
            conversation_history = []
        
        # Build context
        context = ""
        dataset_info = None
        if dataset_id:
            dataset = self.db.query(Dataset).filter(Dataset.id == dataset_id).first()
            if dataset:
                dataset_info = dataset
                columns = [col['name'] for col in dataset.schema_json.get('columns', [])]
                context = f"""
Current Dataset: {dataset.name}
Columns: {', '.join(columns)}
Rows: {dataset.row_count}
"""
        
        system_prompt = f"""You are an advanced AI assistant specializing in data quality and data cleaning operations.

{context}

You can help users with:
1. **Data Cleaning**: Remove duplicates, fill missing values, remove outliers, standardize data
2. **Data Export**: Export to CSV, Excel, JSON, Parquet, SQL, HTML, Markdown
3. **Data Analysis**: Identify quality issues, generate reports, suggest improvements
4. **Data Transformation**: Normalize, standardize, convert data types

When users request data cleaning operations (like "remove duplicates" or "fill missing values"), 
acknowledge their request and explain that the system will execute it automatically.

Be conversational, helpful, and specific. Reference the actual columns in the dataset when relevant.
Provide clear, actionable guidance."""
        
        messages = [{"role": "system", "content": system_prompt}]
        messages.extend(conversation_history[-10:])  # Last 10 messages for context
        messages.append({"role": "user", "content": user_message})
        
        # Call AI model via Groq API
        response = self._call_llm(messages, temperature=0.7)
        
        # Enhance response with dataset-specific context if available
        if dataset_info and self.api_key:
            # LLM gave us a good response
            return response
        elif dataset_info:
            # Fallback gave us response, enhance it
            lower_msg = user_message.lower()
            if "duplicate" in lower_msg or "clean" in lower_msg or "fill" in lower_msg or "missing" in lower_msg:
                columns = [col['name'] for col in dataset_info.schema_json.get('columns', [])]
                if "duplicate" in lower_msg:
                    response += f"\n\nYour dataset has these columns: {', '.join(columns)}. I'll look for duplicates when you execute the cleaning operation."
                elif "missing" in lower_msg or "fill" in lower_msg:
                    response += f"\n\nI can fill missing values in any of these columns: {', '.join(columns)}."
        
        return response
    
    def suggest_data_manipulations(self, dataset_id: str) -> Dict[str, Any]:
        """AI suggests data manipulations based on dataset analysis"""
        dataset = self.db.query(Dataset).filter(Dataset.id == dataset_id).first()
        if not dataset:
            return {"error": "Dataset not found"}
        
        # Analyze dataset
        sample_rows = self.db.query(DataRow).filter(
            DataRow.dataset_id == dataset_id
        ).limit(10).all()
        
        issues = self.db.query(QualityIssue).filter(
            QualityIssue.dataset_id == dataset_id
        ).all()
        
        prompt = f"""Analyze this dataset and suggest data manipulations to improve quality.

Dataset: {dataset.name}
Schema: {json.dumps(dataset.schema_json, indent=2)}
Sample Data: {json.dumps([row.data for row in sample_rows[:3]], indent=2)}
Issues: {len(issues)} quality issues detected

Provide suggestions in JSON format:
{{
  "suggestions": [
    {{
      "category": "data_cleaning" | "transformation" | "enrichment" | "validation",
      "action": "specific action to take",
      "priority": "high" | "medium" | "low",
      "benefit": "expected benefit",
      "implementation": "how to implement"
    }}
  ]
}}

Only respond with valid JSON."""
        
        messages = [
            {"role": "system", "content": "You are a data engineering expert providing optimization suggestions."},
            {"role": "user", "content": prompt}
        ]
        
        response = self._call_llm(messages, temperature=0.5)
        
        try:
            return json.loads(response)
        except json.JSONDecodeError:
            return {
                "suggestions": [
                    {
                        "category": "data_cleaning",
                        "action": "Review quality issues and apply appropriate cleaning rules",
                        "priority": "high",
                        "benefit": "Improved data quality and reliability",
                        "implementation": "Use the quality assessment and cleaning features"
                    }
                ]
            }
    
    def generate_sql_query(self, dataset_id: str, user_request: str) -> Dict[str, Any]:
        """
        Generate SQL-like query operations for UPDATE, SET, DELETE operations
        Examples: 
        - "Update status to 'active' where age > 18"
        - "Set salary to 50000 for all developers"
        - "Delete rows where email is null"
        """
        dataset = self.db.query(Dataset).filter(Dataset.id == dataset_id).first()
        if not dataset:
            return {"error": "Dataset not found"}
        
        available_columns = [col['name'] for col in dataset.schema_json.get('columns', [])]
        column_types = {col['name']: col.get('type', 'string') for col in dataset.schema_json.get('columns', [])}
        
        # Try parsing with pattern matching first
        parsed_query = self._parse_sql_request(user_request, available_columns, column_types)
        
        # If we have API key, enhance with LLM
        if self.api_key:
            prompt = f"""Generate SQL-like operations for this dataset manipulation request.

Dataset: {dataset.name}
Columns: {', '.join(available_columns)}
Column Types: {json.dumps(column_types, indent=2)}
Rows: {dataset.row_count}

User Request: {user_request}

Generate a JSON response with the following structure:
{{
  "operation_type": "UPDATE" | "DELETE" | "SET",
  "operations": [
    {{
      "action": "update" | "delete" | "set",
      "column": "column_name",  // for update/set operations
      "value": "new_value",  // for update/set operations
      "condition": {{
        "column": "column_name",
        "operator": "==" | "!=" | ">" | "<" | ">=" | "<=" | "contains" | "is_null" | "is_not_null",
        "value": "comparison_value"
      }},
      "description": "Human readable description of what this does"
    }}
  ],
  "sql_equivalent": "Human-readable SQL-like query for reference",
  "estimated_affected_rows": "number or 'unknown'"
}}

IMPORTANT: Generate operations that can be applied to pandas DataFrame.
Only respond with valid JSON, no additional text."""
            
            messages = [
                {"role": "system", "content": "You are a SQL expert who generates data manipulation operations."},
                {"role": "user", "content": prompt}
            ]
            
            response = self._call_llm(messages, temperature=0.3)
            
            try:
                result = json.loads(response)
                # Validate the result has required fields
                if "operation_type" in result and "operations" in result:
                    return result
                else:
                    return parsed_query
            except json.JSONDecodeError:
                logger.warning("LLM returned invalid JSON, using parsed query")
                return parsed_query
        
        return parsed_query
    
    def _parse_sql_request(self, request: str, available_columns: List[str], column_types: Dict[str, str]) -> Dict[str, Any]:
        """Parse SQL-like requests using pattern matching"""
        import re
        
        lower_request = request.lower()
        operations = []
        operation_type = "UPDATE"
        
        # Extract row limits and ranges first
        # Examples: "first 10 rows", "top 5", "rows 1-10", "last 3 rows", "5 rows"
        row_limit = self._parse_row_limit(lower_request)
        
        # Pattern 1: UPDATE ... SET ... WHERE ... / with row limits
        # "update status to active where age > 18"
        # "set salary to 50000 for first 10 rows"
        # "update name to 'John' in rows 1-5"
        update_pattern = r'(?:update|set)\s+(\w+)\s+(?:to|=)\s+([^\s,]+)(?:\s+(?:where|for|in)\s+(.+))?'
        update_match = re.search(update_pattern, lower_request)
        
        if update_match:
            column_name, new_value, condition_str = update_match.groups()
            
            # Find matching column
            matched_col = None
            for col in available_columns:
                if col.lower() == column_name.lower():
                    matched_col = col
                    break
            
            if matched_col:
                # Parse condition (if it's not a row limit phrase)
                condition = None
                if condition_str and not self._is_row_limit_phrase(condition_str):
                    condition = self._parse_condition(condition_str, available_columns)
                
                # Clean up value (remove quotes)
                new_value = new_value.strip('"\'')
                
                # Convert value to appropriate type
                col_type = column_types.get(matched_col, 'string')
                if col_type in ['integer', 'number', 'float']:
                    try:
                        new_value = float(new_value) if '.' in new_value else int(new_value)
                    except ValueError:
                        pass
                elif col_type == 'boolean':
                    new_value = new_value.lower() in ['true', '1', 'yes', 'active']
                
                operation = {
                    "action": "update",
                    "column": matched_col,
                    "value": new_value,
                    "description": f"Set {matched_col} to {new_value}"
                }
                
                # Add row limit if found
                if row_limit:
                    operation["row_limit"] = row_limit
                    if row_limit.get("type") == "range":
                        operation["description"] += f" for rows {row_limit['start']}-{row_limit['end']}"
                    elif row_limit.get("type") == "first":
                        operation["description"] += f" for first {row_limit['count']} rows"
                    elif row_limit.get("type") == "last":
                        operation["description"] += f" for last {row_limit['count']} rows"
                
                if condition:
                    operation["condition"] = condition
                    operation["description"] += f" where {condition['column']} {condition['operator']} {condition.get('value', 'null')}"
                
                operations.append(operation)
                operation_type = "UPDATE"
        
        # Pattern 2: DELETE with row limits
        # "delete first 10 rows"
        # "delete rows 5-10"
        # "remove last 3 rows"
        # "delete rows where email is null"
        delete_pattern = r'(?:delete|remove)\s+(?:rows?|entries?|records?)?\s*(.+)?'
        delete_match = re.search(delete_pattern, lower_request)
        
        if delete_match and not update_match:
            remainder = delete_match.group(1) if delete_match.group(1) else ""
            
            # Check if it has WHERE clause
            if 'where' in remainder:
                condition_str = remainder.split('where', 1)[1].strip()
                condition = self._parse_condition(condition_str, available_columns)
                
                if condition:
                    operations.append({
                        "action": "delete",
                        "condition": condition,
                        "description": f"Delete rows where {condition['column']} {condition['operator']} {condition.get('value', 'null')}"
                    })
                    operation_type = "DELETE"
            elif row_limit:
                # Delete based on row limit
                operation = {
                    "action": "delete",
                    "row_limit": row_limit,
                    "description": "Delete "
                }
                
                if row_limit.get("type") == "range":
                    operation["description"] += f"rows {row_limit['start']}-{row_limit['end']}"
                elif row_limit.get("type") == "first":
                    operation["description"] += f"first {row_limit['count']} rows"
                elif row_limit.get("type") == "last":
                    operation["description"] += f"last {row_limit['count']} rows"
                
                operations.append(operation)
                operation_type = "DELETE"
        
        # Pattern 3: FETCH/SHOW/GET (for displaying data)
        # "fetch first 10 rows"
        # "show me 5 rows"
        # "get rows 1-10"
        fetch_pattern = r'(?:fetch|show|get|display|retrieve)\s+(?:me\s+)?(.+)?'
        fetch_match = re.search(fetch_pattern, lower_request)
        
        if fetch_match and not update_match and not delete_match:
            if row_limit:
                operation = {
                    "action": "fetch",
                    "row_limit": row_limit,
                    "description": "Fetch "
                }
                
                if row_limit.get("type") == "range":
                    operation["description"] += f"rows {row_limit['start']}-{row_limit['end']}"
                elif row_limit.get("type") == "first":
                    operation["description"] += f"first {row_limit['count']} rows"
                elif row_limit.get("type") == "last":
                    operation["description"] += f"last {row_limit['count']} rows"
                
                operations.append(operation)
                operation_type = "FETCH"
        
        # Build SQL equivalent
        sql_parts = []
        for op in operations:
            if op["action"] == "update":
                sql = f"UPDATE dataset SET {op['column']} = {repr(op['value'])}"
                if op.get("row_limit"):
                    rl = op["row_limit"]
                    if rl.get("type") == "first":
                        sql += f" LIMIT {rl['count']}"
                    elif rl.get("type") == "range":
                        sql += f" WHERE row_number BETWEEN {rl['start']} AND {rl['end']}"
                if op.get("condition"):
                    cond = op["condition"]
                    sql += f" WHERE {cond['column']} {cond['operator']} {repr(cond.get('value', 'NULL'))}"
                sql_parts.append(sql)
            elif op["action"] == "delete":
                sql = "DELETE FROM dataset"
                if op.get("row_limit"):
                    rl = op["row_limit"]
                    if rl.get("type") == "first":
                        sql += f" LIMIT {rl['count']}"
                    elif rl.get("type") == "range":
                        sql += f" WHERE row_number BETWEEN {rl['start']} AND {rl['end']}"
                if op.get("condition"):
                    cond = op["condition"]
                    sql += f" WHERE {cond['column']} {cond['operator']} {repr(cond.get('value', 'NULL'))}"
                sql_parts.append(sql)
            elif op["action"] == "fetch":
                sql = "SELECT * FROM dataset"
                if op.get("row_limit"):
                    rl = op["row_limit"]
                    if rl.get("type") == "first":
                        sql += f" LIMIT {rl['count']}"
                    elif rl.get("type") == "last":
                        sql += f" ORDER BY row_number DESC LIMIT {rl['count']}"
                    elif rl.get("type") == "range":
                        sql += f" WHERE row_number BETWEEN {rl['start']} AND {rl['end']}"
                sql_parts.append(sql)
        
        if not operations:
            return {
                "operation_type": "NONE",
                "operations": [],
                "sql_equivalent": "",
                "estimated_affected_rows": "0",
                "error": "Could not parse SQL operation. Try: 'delete first 10 rows', 'update column to value for rows 1-5', 'fetch 20 rows'"
            }
        
        return {
            "operation_type": operation_type,
            "operations": operations,
            "sql_equivalent": "; ".join(sql_parts),
            "estimated_affected_rows": "unknown"
        }
    
    def _parse_row_limit(self, text: str) -> Optional[Dict[str, Any]]:
        """Parse row limit expressions from text"""
        import re
        
        # Pattern 1: "first N rows" or "top N rows"
        match = re.search(r'(?:first|top)\s+(\d+)\s*(?:rows?)?', text)
        if match:
            return {"type": "first", "count": int(match.group(1))}
        
        # Pattern 2: "last N rows" or "bottom N rows"
        match = re.search(r'(?:last|bottom)\s+(\d+)\s*(?:rows?)?', text)
        if match:
            return {"type": "last", "count": int(match.group(1))}
        
        # Pattern 3: "N rows" (just a number)
        match = re.search(r'\b(\d+)\s*rows?\b', text)
        if match:
            return {"type": "first", "count": int(match.group(1))}
        
        # Pattern 4: "rows N-M" or "rows from N to M"
        match = re.search(r'rows?\s+(?:from\s+)?(\d+)\s*(?:-|to)\s*(\d+)', text)
        if match:
            start, end = int(match.group(1)), int(match.group(2))
            return {"type": "range", "start": start, "end": end}
        
        return None
    
    def _is_row_limit_phrase(self, text: str) -> bool:
        """Check if text is a row limit phrase"""
        import re
        return bool(re.search(r'(?:first|last|top|bottom|\d+)\s+(?:rows?|entries?|records?)', text.lower()))
    
    def _parse_condition(self, condition_str: str, available_columns: List[str]) -> Optional[Dict[str, Any]]:
        """Parse WHERE clause condition"""
        import re
        
        if not condition_str:
            return None
        
        condition_str = condition_str.strip()
        
        # Pattern: column operator value
        # Supports: =, !=, >, <, >=, <=, is null, is not null, contains
        patterns = [
            (r'(\w+)\s+(is\s+not\s+null)', lambda m: {"column": m.group(1), "operator": "is_not_null"}),
            (r'(\w+)\s+(is\s+null)', lambda m: {"column": m.group(1), "operator": "is_null"}),
            (r'(\w+)\s+contains\s+([^\s,]+)', lambda m: {"column": m.group(1), "operator": "contains", "value": m.group(2).strip('"\'')})
,
            (r'(\w+)\s*(>=)\s*([^\s,]+)', lambda m: {"column": m.group(1), "operator": ">=", "value": m.group(3).strip('"\'')})
,
            (r'(\w+)\s*(<=)\s*([^\s,]+)', lambda m: {"column": m.group(1), "operator": "<=", "value": m.group(3).strip('"\'')})
,
            (r'(\w+)\s*(!=|<>)\s*([^\s,]+)', lambda m: {"column": m.group(1), "operator": "!=", "value": m.group(3).strip('"\'')})
,
            (r'(\w+)\s*(=|==)\s*([^\s,]+)', lambda m: {"column": m.group(1), "operator": "==", "value": m.group(3).strip('"\'')})
,
            (r'(\w+)\s*(>)\s*([^\s,]+)', lambda m: {"column": m.group(1), "operator": ">", "value": m.group(3).strip('"\'')})
,
            (r'(\w+)\s*(<)\s*([^\s,]+)', lambda m: {"column": m.group(1), "operator": "<", "value": m.group(3).strip('"\'')})
,
        ]
        
        for pattern, builder in patterns:
            match = re.search(pattern, condition_str, re.IGNORECASE)
            if match:
                result = builder(match)
                # Match column name with available columns
                for col in available_columns:
                    if col.lower() == result["column"].lower():
                        result["column"] = col
                        return result
                # If no match found, return as is
                return result
        
        return None
    
    def execute_sql_operations(self, dataset_id: str, operations: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Execute SQL-like operations on dataset
        Returns: execution result with statistics
        """
        import pandas as pd
        import numpy as np
        
        dataset = self.db.query(Dataset).filter(Dataset.id == dataset_id).first()
        if not dataset:
            return {"error": "Dataset not found", "success": False}
        
        try:
            # Load data
            rows = self.db.query(DataRow).filter(DataRow.dataset_id == dataset_id).order_by(DataRow.row_index).all()
            if not rows:
                return {"error": "No data to process", "success": False}
            
            # Convert to DataFrame (use data field which is child/modified data)
            data = [row.data for row in rows if row.data]
            df = pd.DataFrame(data)
            initial_rows = len(df)
            initial_row_count = initial_rows
            
            operations_applied = []
            rows_affected = 0
            fetch_results = None
            
            # Execute each operation
            for op in operations:
                action = op.get("action")
                row_limit = op.get("row_limit")
                
                if action == "fetch":
                    # FETCH operation - return data without modifying
                    if row_limit:
                        if row_limit["type"] == "first":
                            fetch_df = df.head(row_limit["count"])
                        elif row_limit["type"] == "last":
                            fetch_df = df.tail(row_limit["count"])
                        elif row_limit["type"] == "range":
                            start_idx = row_limit["start"] - 1  # Convert to 0-based
                            end_idx = row_limit["end"]
                            fetch_df = df.iloc[start_idx:end_idx]
                    else:
                        fetch_df = df.head(20)  # Default to first 20 rows
                    
                    # Convert to dict for JSON response
                    fetch_results = fetch_df.to_dict('records')
                    operations_applied.append(f"Fetched {len(fetch_df)} rows")
                    continue
                
                if action == "update":
                    # UPDATE operation with optional row limits
                    column = op.get("column")
                    value = op.get("value")
                    condition = op.get("condition")
                    
                    if column not in df.columns:
                        operations_applied.append(f"⚠️ Column '{column}' not found, skipped")
                        continue
                    
                    # Create mask based on row limits and/or conditions
                    if row_limit:
                        mask = self._create_row_limit_mask(df, row_limit)
                        if condition:
                            # Combine row limit with condition
                            condition_mask = self._apply_condition_mask(df, condition)
                            mask = mask & condition_mask
                    elif condition:
                        mask = self._apply_condition_mask(df, condition)
                    else:
                        # Update all rows
                        mask = pd.Series([True] * len(df))
                    
                    affected = mask.sum()
                    if affected > 0:
                        df.loc[mask, column] = value
                        operations_applied.append(f"Updated {affected} rows: set {column} = {value}")
                        rows_affected += affected
                
                elif action == "delete":
                    # DELETE operation with optional row limits
                    condition = op.get("condition")
                    
                    # Create mask based on row limits and/or conditions
                    if row_limit:
                        mask = self._create_row_limit_mask(df, row_limit)
                        if condition:
                            # Combine row limit with condition
                            condition_mask = self._apply_condition_mask(df, condition)
                            mask = mask & condition_mask
                    elif condition:
                        mask = self._apply_condition_mask(df, condition)
                    else:
                        # No condition and no limit - delete all (dangerous!)
                        mask = pd.Series([True] * len(df))
                    
                    affected = mask.sum()
                    if affected > 0:
                        df = df[~mask]  # Keep rows that DON'T match mask
                        df = df.reset_index(drop=True)  # Reset index after deletion
                        operations_applied.append(f"Deleted {affected} rows")
                        rows_affected += affected
                
                elif action == "set":
                    # SET operation (alias for UPDATE)
                    column = op.get("column")
                    value = op.get("value")
                    condition = op.get("condition")
                    
                    if column not in df.columns:
                        operations_applied.append(f"⚠️ Column '{column}' not found, skipped")
                        continue
                    
                    # Create mask based on row limits and/or conditions
                    if row_limit:
                        mask = self._create_row_limit_mask(df, row_limit)
                        if condition:
                            condition_mask = self._apply_condition_mask(df, condition)
                            mask = mask & condition_mask
                    elif condition:
                        mask = self._apply_condition_mask(df, condition)
                    else:
                        mask = pd.Series([True] * len(df))
                    
                    affected = mask.sum()
                    if affected > 0:
                        df.loc[mask, column] = value
                        operations_applied.append(f"Set {column} = {value} for {affected} rows")
                        rows_affected += affected
            
            if not operations_applied:
                return {
                    "success": False,
                    "error": "No operations were executed",
                    "initial_rows": initial_rows,
                    "final_rows": len(df)
                }
            
            # If it was just a FETCH operation, return the results without modifying database
            if fetch_results is not None:
                return {
                    "success": True,
                    "action": "fetch",
                    "data": fetch_results,
                    "operations": operations_applied,
                    "row_count": len(fetch_results)
                }
            
            # Update database with modified data (for UPDATE/DELETE operations)
            # Delete existing rows
            self.db.query(DataRow).filter(DataRow.dataset_id == dataset_id).delete()
            
            # Insert updated rows
            for idx, row in df.iterrows():
                row_dict = {}
                for col in df.columns:
                    val = row[col]
                    if pd.isna(val):
                        row_dict[str(col)] = None
                    elif isinstance(val, (np.integer, np.floating)):
                        row_dict[str(col)] = val.item()
                    elif isinstance(val, (np.bool_)):
                        row_dict[str(col)] = bool(val)
                    else:
                        row_dict[str(col)] = val
                
                # Update both parent_data (if first time) and data (child)
                # For SQL operations, we update the child data only
                existing_parent = rows[int(idx)].parent_data if int(idx) < len(rows) else row_dict
                dr = DataRow(
                    dataset_id=dataset_id,
                    row_index=int(idx),
                    parent_data=existing_parent,  # Keep original
                    data=row_dict  # Update child
                )
                self.db.add(dr)
            
            # Update dataset metadata
            dataset.row_count = len(df)
            self.db.commit()
            
            # Create version snapshot
            from app.services.versioning import VersioningService
            versioning_svc = VersioningService(self.db)
            version_description = f"SQL Operations: {', '.join(operations_applied[:3])}"
            if len(operations_applied) > 3:
                version_description += f" and {len(operations_applied) - 3} more"
            versioning_svc.create_version(dataset, description=version_description)
            
            return {
                "success": True,
                "initial_rows": initial_row_count,
                "final_rows": len(df),
                "rows_affected": rows_affected,
                "operations": operations_applied,
                "changes": {
                    "rows_added": 0,
                    "rows_deleted": initial_row_count - len(df),
                    "rows_updated": rows_affected
                }
            }
            
        except Exception as e:
            logger.error(f"Error executing SQL operations: {str(e)}", exc_info=True)
            self.db.rollback()
            return {
                "success": False,
                "error": f"Execution failed: {str(e)}",
                "operations": operations_applied if 'operations_applied' in locals() else []
            }
    
    def _create_row_limit_mask(self, df: 'pd.DataFrame', row_limit: Dict[str, Any]) -> 'pd.Series':
        """Create boolean mask based on row limit specification"""
        import pandas as pd
        
        mask = pd.Series([False] * len(df))
        
        if row_limit["type"] == "first":
            count = min(row_limit["count"], len(df))
            mask.iloc[:count] = True
        elif row_limit["type"] == "last":
            count = min(row_limit["count"], len(df))
            mask.iloc[-count:] = True
        elif row_limit["type"] == "range":
            start_idx = max(0, row_limit["start"] - 1)  # Convert to 0-based
            end_idx = min(len(df), row_limit["end"])
            if start_idx < end_idx:
                mask.iloc[start_idx:end_idx] = True
        
        return mask
    
    def _apply_condition_mask(self, df: 'pd.DataFrame', condition: Dict[str, Any]) -> 'pd.Series':
        """Apply condition to create boolean mask for DataFrame"""
        import pandas as pd
        import numpy as np
        
        column = condition.get("column")
        operator = condition.get("operator")
        value = condition.get("value")
        
        if column not in df.columns:
            return pd.Series([False] * len(df))
        
        col_series = df[column]
        
        if operator == "is_null":
            return col_series.isna()
        elif operator == "is_not_null":
            return col_series.notna()
        elif operator == "==":
            return col_series == value
        elif operator == "!=":
            return col_series != value
        elif operator == ">":
            try:
                return col_series > float(value)
            except (ValueError, TypeError):
                return pd.Series([False] * len(df))
        elif operator == "<":
            try:
                return col_series < float(value)
            except (ValueError, TypeError):
                return pd.Series([False] * len(df))
        elif operator == ">=":
            try:
                return col_series >= float(value)
            except (ValueError, TypeError):
                return pd.Series([False] * len(df))
        elif operator == "<=":
            try:
                return col_series <= float(value)
            except (ValueError, TypeError):
                return pd.Series([False] * len(df))
        elif operator == "contains":
            return col_series.astype(str).str.contains(str(value), case=False, na=False)
        else:
            return pd.Series([False] * len(df))
    
    def parse_enhanced_fetch_query(self, dataset_id: str, user_request: str) -> Dict[str, Any]:
        """
        Parse enhanced fetch requests with specificity
        Example: "fetch name, email, age from dataset where age > 18 order by name limit 10"
        """
        import re
        
        dataset = self.db.query(Dataset).filter(Dataset.id == dataset_id).first()
        if not dataset:
            return {"error": "Dataset not found"}
        
        available_columns = [col['name'] for col in dataset.schema_json.get('columns', [])]
        lower_request = user_request.lower()
        
        # Parse column selection - enhanced to handle various patterns
        columns = None
        
        # Pattern 1: "show me COLUMN_LIST columns" or "get COLUMN_LIST columns"
        columns_pattern = re.search(r'(?:show|get|fetch|give)\s+(?:me\s+)?(.+?)\s+columns?', lower_request)
        if columns_pattern:
            col_text = columns_pattern.group(1).strip()
            parsed_cols = [c.strip() for c in col_text.split('and')]
            matched_columns = []
            for parsed in parsed_cols:
                parsed_clean = re.sub(r'\b(the|a|an)\b', '', parsed).strip()
                if parsed_clean:
                    for available in available_columns:
                        if parsed_clean.lower() == available.lower():
                            matched_columns.append(available)
                            break
            if matched_columns:
                columns = matched_columns
        
        # Pattern 2: "get/fetch/select COLUMNS for/from..."
        if not columns:
            column_match = re.search(r'(?:select|fetch|get|query|show)\s+(.+?)\s+(?:for|from|where|order|limit|rows?)', lower_request)
            if column_match:
                col_text = column_match.group(1).strip()
                # Exclude common non-column words
                if col_text not in ['*', 'all', 'all columns', 'me', 'the', 'data'] and not re.search(r'first|last|\d+', col_text):
                    # Extract column names (comma-separated or "and"-separated)
                    parsed_cols = re.split(r',|\s+and\s+', col_text)
                    # Match with available columns (case-insensitive, return actual column names)
                    matched_columns = []
                    for parsed in parsed_cols:
                        # Remove common words
                        parsed_clean = re.sub(r'\b(and|with|columns?|the|me)\b', '', parsed).strip()
                        if parsed_clean:
                            for available in available_columns:
                                if parsed_clean.lower() == available.lower():
                                    matched_columns.append(available)
                                    break
                    if matched_columns:
                        columns = matched_columns
        
        # Parse filters/WHERE clause with AND/OR support
        filters = {}
        filter_logic = "and"  # Default to AND logic
        
        where_match = re.search(r'where\s+(.+?)(?:\s+order|\s+limit|$)', lower_request)
        if where_match:
            where_clause = where_match.group(1).strip()
            
            # Check if OR logic is used
            if ' or ' in where_clause.lower():
                filter_logic = "or"
                # Split by OR
                conditions = re.split(r'\s+or\s+', where_clause, flags=re.IGNORECASE)
            else:
                # Split by AND (default)
                conditions = re.split(r'\s+and\s+', where_clause, flags=re.IGNORECASE)
            
            # Parse each condition
            for cond in conditions:
                parsed_cond = self._parse_filter_condition(cond, available_columns)
                if parsed_cond:
                    # Store with logic operator
                    for key, value in parsed_cond.items():
                        if key not in filters:
                            filters[key] = []
                        if not isinstance(filters[key], list):
                            filters[key] = [filters[key]]
                        filters[key].append({"condition": value, "logic": filter_logic})
        
        # Parse sorting
        sort_by = None
        sort_order = "asc"
        order_match = re.search(r'order\s+by\s+(\w+)(?:\s+(asc|desc))?', lower_request)
        if order_match:
            sort_by = order_match.group(1)
            if order_match.group(2):
                sort_order = order_match.group(2)
        
        # Parse limit and offset with enhanced row-specific patterns
        limit = None
        offset = 0
        multiple_fetches = []  # For "first and last" patterns
        
        # Pattern: "first AND last N rows" (special case)
        first_and_last = re.search(r'first\s+(?:and\s+)?last\s+(\d+)\s+rows?', lower_request)
        if first_and_last:
            n = int(first_and_last.group(1))
            multiple_fetches = [{"limit": n, "offset": 0, "position": "first"}, 
                               {"limit": n, "offset": -1, "position": "last"}]
        
        # Pattern: "first N and last M rows"
        first_n_last_m = re.search(r'first\s+(\d+)\s+and\s+last\s+(\d+)\s+rows?', lower_request)
        if first_n_last_m:
            first_n = int(first_n_last_m.group(1))
            last_m = int(first_n_last_m.group(2))
            multiple_fetches = [{"limit": first_n, "offset": 0, "position": "first"}, 
                               {"limit": last_m, "offset": -1, "position": "last"}]
        
        if not multiple_fetches:
            # Pattern: "first N rows"
            first_match = re.search(r'first\s+(\d+)\s+rows?', lower_request)
            if first_match:
                limit = int(first_match.group(1))
                offset = 0
            
            # Pattern: "last N rows"
            last_match = re.search(r'last\s+(\d+)\s+rows?', lower_request)
            if last_match:
                limit = int(last_match.group(1))
                offset = -1  # Special marker for "from end"
            
            # Pattern: "rows N to M" or "rows N-M"
            range_match = re.search(r'rows?\s+(\d+)\s*(?:to|-|through)\s*(\d+)', lower_request)
            if range_match:
                start = int(range_match.group(1))
                end = int(range_match.group(2))
                offset = start - 1  # Convert to 0-indexed
                limit = end - start + 1
            
            # Pattern: "row N" (single row)
            single_match = re.search(r'row\s+(\d+)(?!\d)', lower_request)
            if single_match and not range_match:
                row_num = int(single_match.group(1))
                offset = row_num - 1
                limit = 1
            
            # Pattern: "limit N"
            limit_match = re.search(r'limit\s+(\d+)', lower_request)
            if limit_match and not first_match and not range_match and not single_match:
                limit = int(limit_match.group(1))
            
            # Pattern: "offset N"
            offset_match = re.search(r'offset\s+(\d+)', lower_request)
            if offset_match and not range_match and not single_match:
                offset = int(offset_match.group(1))
        
        # Parse aggregations
        aggregate = {}
        agg_patterns = [
            (r'count\s*\(\s*(\w+)\s*\)', 'count'),
            (r'sum\s*\(\s*(\w+)\s*\)', 'sum'),
            (r'avg\s*\(\s*(\w+)\s*\)', 'mean'),
            (r'mean\s*\(\s*(\w+)\s*\)', 'mean'),
            (r'min\s*\(\s*(\w+)\s*\)', 'min'),
            (r'max\s*\(\s*(\w+)\s*\)', 'max'),
        ]
        for pattern, func in agg_patterns:
            match = re.search(pattern, lower_request)
            if match:
                column = match.group(1)
                aggregate[column] = func
        
        return {
            "columns": columns,
            "filters": filters,
            "filter_logic": filter_logic,
            "sort_by": sort_by,
            "sort_order": sort_order,
            "limit": limit,
            "offset": offset,
            "multiple_fetches": multiple_fetches if multiple_fetches else None,
            "aggregate": aggregate if aggregate else None
        }
    
    def _parse_filter_condition(self, condition: str, available_columns: List[str]) -> Optional[Dict[str, Any]]:
        """Parse a single filter condition"""
        import re
        
        # Pattern: column operator value
        patterns = [
            (r'(\w+)\s+contains\s+([^\s]+)', lambda m: {m.group(1): {"contains": m.group(2).strip('"\'')}}),
            (r'(\w+)\s+in\s+\(([^)]+)\)', lambda m: {m.group(1): {"in": [v.strip().strip('"\'') for v in m.group(2).split(',')]}}),
            (r'(\w+)\s*(>=)\s*([^\s]+)', lambda m: {m.group(1): {"gte": self._parse_value(m.group(3))}}),
            (r'(\w+)\s*(<=)\s*([^\s]+)', lambda m: {m.group(1): {"lte": self._parse_value(m.group(3))}}),
            (r'(\w+)\s*(!=|<>)\s*([^\s]+)', lambda m: {m.group(1): {"ne": self._parse_value(m.group(3))}}),
            (r'(\w+)\s*(=)\s*([^\s]+)', lambda m: {m.group(1): {"eq": self._parse_value(m.group(3))}}),
            (r'(\w+)\s*(>)\s*([^\s]+)', lambda m: {m.group(1): {"gt": self._parse_value(m.group(3))}}),
            (r'(\w+)\s*(<)\s*([^\s]+)', lambda m: {m.group(1): {"lt": self._parse_value(m.group(3))}}),
        ]
        
        for pattern, builder in patterns:
            match = re.search(pattern, condition, re.IGNORECASE)
            if match:
                result = builder(match)
                # Validate column exists
                col = list(result.keys())[0]
                if any(col.lower() == ac.lower() for ac in available_columns):
                    return result
        
        return None
    
    def _parse_value(self, value_str: str) -> Any:
        """Parse value from string to appropriate type"""
        value_str = value_str.strip().strip('"\'')
        
        # Try to convert to number
        try:
            if '.' in value_str:
                return float(value_str)
            else:
                return int(value_str)
        except ValueError:
            pass
        
        # Boolean
        if value_str.lower() in ['true', 'false']:
            return value_str.lower() == 'true'
        
        # String
        return value_str
    
    def generate_api_endpoint_request(self, dataset_id: str, user_request: str) -> Dict[str, Any]:
        """Parse request to generate API endpoint"""
        import re
        
        dataset = self.db.query(Dataset).filter(Dataset.id == dataset_id).first()
        if not dataset:
            return {"error": "Dataset not found"}
        
        lower_request = user_request.lower()
        
        # Detect if user wants to generate an API endpoint
        is_api_request = any(phrase in lower_request for phrase in [
            'generate api', 'create api', 'api endpoint', 'api key', 'api access',
            'generate endpoint', 'create endpoint', 'give me api'
        ])
        
        if not is_api_request:
            return {"error": "Not an API endpoint generation request"}
        
        # Parse configuration from request
        config = self.parse_enhanced_fetch_query(dataset_id, user_request)
        
        # Parse validity hours
        validity_hours = 24  # default
        
        # Check for days
        days_match = re.search(r'(\d+)\s*(?:day|days)', lower_request)
        if days_match:
            validity_hours = int(days_match.group(1)) * 24
        
        # Check for weeks  
        weeks_match = re.search(r'(\d+)\s*(?:week|weeks)', lower_request)
        if weeks_match:
            validity_hours = int(weeks_match.group(1)) * 24 * 7
        
        # Check for hours (most specific, so check last)
        hours_match = re.search(r'(\d+)\s*(?:hour|hours|hr)', lower_request)
        if hours_match:
            validity_hours = int(hours_match.group(1))
        
        # Parse rate limit
        max_requests = 1000  # default
        rate_match = re.search(r'(\d+)\s*(?:request|call)', lower_request)
        if rate_match:
            max_requests = int(rate_match.group(1))
        
        return {
            "dataset_id": dataset_id,
            "dataset_name": dataset.name,
            "configuration": config,
            "validity_hours": validity_hours,
            "max_requests": max_requests,
            "should_generate": True
        }
    
    # ========================
    # ENHANCED SQL OPERATIONS
    # ========================
    
    def ensure_dynamic_table(self, dataset_id: str) -> Dict[str, Any]:
        """Ensure dataset has a dynamic table for advanced SQL operations"""
        from app.services.dynamic_tables import DynamicTableService
        
        try:
            dyn_svc = DynamicTableService(self.db)
            
            # Check if table exists
            if dyn_svc.has_dynamic_table(dataset_id):
                logger.info(f"✅ Dynamic table already exists for dataset {dataset_id}")
                return {"success": True, "message": "Dynamic table already exists", "exists": True}
            
            # Create table automatically
            logger.info(f"🔨 Creating dynamic table for dataset {dataset_id}...")
            result = dyn_svc.create_table_for_dataset(dataset_id, force_recreate=False)
            
            if result.get("success"):
                logger.info(f"✅ Dynamic table created: {result.get('table_name')}")
            else:
                logger.error(f"❌ Failed to create dynamic table: {result.get('error')}")
            
            return result
        except Exception as e:
            logger.error(f"❌ Error ensuring dynamic table: {e}", exc_info=True)
            return {"success": False, "error": str(e)}
    
    def generate_sql_from_natural_language(self, dataset_id: str, user_request: str) -> Dict[str, Any]:
        """
        Generate actual SQL query from natural language using AI
        Supports: SELECT, UPDATE, DELETE, aggregations, joins, etc.
        """
        dataset = self.db.query(Dataset).filter(Dataset.id == dataset_id).first()
        if not dataset:
            return {"success": False, "error": "Dataset not found"}
        
        # Ensure dynamic table exists
        from app.services.dynamic_tables import DynamicTableService
        dyn_svc = DynamicTableService(self.db)
        
        table_result = self.ensure_dynamic_table(dataset_id)
        if not table_result.get("success"):
            return {"success": False, "error": f"Could not create table: {table_result.get('error')}"}
        
        # Get table info
        table_info = dyn_svc.get_table_info(dataset_id)
        if table_info.get("error"):
            return {"success": False, "error": table_info["error"]}
        
        table_name = table_info["table_name"]
        columns = table_info["columns"]
        column_mapping = table_info.get("column_mapping", {})
        
        # Build column list for AI
        column_list = []
        for original_col, sanitized_col in column_mapping.items():
            col_info = next((c for c in columns if c["name"] == sanitized_col), None)
            if col_info:
                column_list.append(f"{sanitized_col} ({col_info['type']}) -- original name: {original_col}")
        
        # Create AI prompt for SQL generation
        prompt = f"""You are a SQL expert. Generate a SQL query from this natural language request.

**Table Name:** `{table_name}`

**Columns:**
{chr(10).join(column_list)}

**User Request:** {user_request}

**Important Rules:**
1. Use the sanitized column names shown above (not the original names)
2. The table name is `{table_name}` - always use quotes around it: "{table_name}"
3. Always quote column names: "column_name"
4. For SELECT queries: return all relevant columns
5. For UPDATE queries: include WHERE clause if mentioned
6. For DELETE queries: ALWAYS include WHERE clause to avoid deleting all data
7. Support aggregations (COUNT, SUM, AVG, MAX, MIN) and GROUP BY
8. Support JOINs if multiple tables are mentioned
9. Support ORDER BY, LIMIT, OFFSET

**Output Format:**
Return ONLY a valid JSON object with this structure:
{{
  "sql_query": "the actual SQL query",
  "query_type": "SELECT" | "UPDATE" | "DELETE" | "INSERT",
  "description": "brief description of what the query does",
  "is_safe": true/false,
  "estimated_impact": "description of expected changes"
}}

**Example for "show first 10 rows":**
{{
  "sql_query": "SELECT * FROM \\"{table_name}\\" LIMIT 10",
  "query_type": "SELECT",
  "description": "Retrieve first 10 rows from dataset",
  "is_safe": true,
  "estimated_impact": "No data changes, read-only"
}}

**Example for "update salary to 50000 where department = IT":**
{{
  "sql_query": "UPDATE \\"{table_name}\\" SET \\"salary\\" = 50000 WHERE \\"department\\" = 'IT'",
  "query_type": "UPDATE",
  "description": "Update salary for IT department employees",
  "is_safe": true,
  "estimated_impact": "Will modify salary values for rows where department is IT"
}}

Now generate SQL for: {user_request}

Return ONLY the JSON object, no additional text."""

        # Call LLM for SQL generation
        if self.api_key:
            messages = [
                {"role": "system", "content": "You are an expert SQL query generator. Always return valid JSON."},
                {"role": "user", "content": prompt}
            ]
            
            try:
                response = self._call_llm(messages, temperature=0.1, timeout=10)  # Fast timeout for SQL generation
                
                # Parse JSON response
                # Remove markdown code blocks if present
                response_clean = response.strip()
                if response_clean.startswith("```json"):
                    response_clean = response_clean[7:]
                if response_clean.startswith("```"):
                    response_clean = response_clean[3:]
                if response_clean.endswith("```"):
                    response_clean = response_clean[:-3]
                response_clean = response_clean.strip()
                
                sql_result = json.loads(response_clean)
                
                # Validate result structure
                if not all(key in sql_result for key in ["sql_query", "query_type"]):
                    logger.warning("AI response missing required fields, using pattern-based fallback")
                    return self._generate_sql_pattern_based(dataset_id, user_request, table_name, column_mapping)
                
                return {
                    "success": True,
                    "sql_query": sql_result["sql_query"],
                    "query_type": sql_result["query_type"],
                    "description": sql_result.get("description", ""),
                    "is_safe": sql_result.get("is_safe", True),
                    "estimated_impact": sql_result.get("estimated_impact", ""),
                    "table_name": table_name,
                    "generated_by": "AI"
                }
                
            except json.JSONDecodeError as e:
                logger.warning(f"JSON parse error, using pattern-based fallback")
                return self._generate_sql_pattern_based(dataset_id, user_request, table_name, column_mapping)
            except Exception as e:
                logger.warning(f"AI error, using pattern-based fallback: {e}")
                return self._generate_sql_pattern_based(dataset_id, user_request, table_name, column_mapping)
        else:
            # No API key - use pattern-based generation
            return self._generate_sql_pattern_based(dataset_id, user_request, table_name, column_mapping)
    
    def _generate_sql_pattern_based(self, dataset_id: str, user_request: str, table_name: str, column_mapping: Dict[str, str]) -> Dict[str, Any]:
        """Generate SQL using pattern matching (fallback when no AI)"""
        import re
        
        lower_request = user_request.lower()
        reverse_mapping = {v: k for k, v in column_mapping.items()}  # sanitized -> original
        
        # Helper to find sanitized column names
        def find_column(text: str) -> Optional[str]:
            for original, sanitized in column_mapping.items():
                if original.lower() in text.lower():
                    return sanitized
            return None
        
        # Pattern 1: SELECT queries
        if any(word in lower_request for word in ['select', 'show', 'get', 'fetch', 'display', 'first', 'last']):
            # Extract limit
            limit = None
            limit_match = re.search(r'(\d+)\s+rows?', lower_request)
            if limit_match:
                limit = int(limit_match.group(1))
            elif 'first' in lower_request and not limit:
                limit = 10  # default
            
            # Extract columns
            columns_clause = "*"
            cols_match = re.search(r'(?:select|show|get|fetch)\s+([a-zA-Z_,\s]+?)(?:\s+from|\s+where|$)', lower_request)
            if cols_match and 'all' not in cols_match.group(1).lower():
                mentioned_cols = cols_match.group(1).split(',')
                selected_cols = []
                for col_text in mentioned_cols:
                    col = find_column(col_text.strip())
                    if col:
                        selected_cols.append(f'"{col}"')
                if selected_cols:
                    columns_clause = ', '.join(selected_cols)
            
            # Extract WHERE conditions
            where_clause = ""
            where_match = re.search(r'where\s+(.+?)(?:\s+order|\s+limit|$)', lower_request)
            if where_match:
                condition = where_match.group(1).strip()
                # Simple condition parsing
                cond_parts = re.split(r'\s+(and|or)\s+', condition, flags=re.IGNORECASE)
                where_conditions = []
                for part in cond_parts:
                    if part.lower() in ['and', 'or']:
                        where_conditions.append(part.upper())
                    else:
                        # Parse condition (column operator value)
                        cond_match = re.match(r'([a-zA-Z_]+)\s*(=|>|<|>=|<=|!=)\s*(.+)', part.strip())
                        if cond_match:
                            col_name, op, value = cond_match.groups()
                            sanitized = find_column(col_name)
                            if sanitized:
                                # Quote string values
                                if not value.strip().isdigit():
                                    value = f"'{value.strip()}'"
                                where_conditions.append(f'"{sanitized}" {op} {value}')
                
                if where_conditions:
                    where_clause = " WHERE " + " ".join(where_conditions)
            
            # Build query
            sql = f'SELECT {columns_clause} FROM "{table_name}"{where_clause}'
            if limit:
                sql += f" LIMIT {limit}"
            
            return {
                "success": True,
                "sql_query": sql,
                "query_type": "SELECT",
                "description": "Retrieve data from dataset",
                "is_safe": True,
                "estimated_impact": "Read-only, no changes",
                "generated_by": "pattern_matching"
            }
        
        # Pattern 2: UPDATE queries
        elif 'update' in lower_request or ('set' in lower_request and 'to' in lower_request):
            # Find column to update
            set_match = re.search(r'(?:set|update)\s+([a-zA-Z_]+)\s+(?:to|=)\s+([^\s,]+)', lower_request)
            if not set_match:
                return {"success": False, "error": "Could not parse UPDATE query"}
            
            col_name, new_value = set_match.groups()
            sanitized_col = find_column(col_name)
            if not sanitized_col:
                return {"success": False, "error": f"Column '{col_name}' not found"}
            
            # Quote strings
            if not new_value.strip().replace('.', '').isdigit():
                new_value = f"'{new_value.strip()}'"
            
            # Find WHERE clause
            where_clause = ""
            where_match = re.search(r'where\s+([a-zA-Z_]+)\s*(=|>|<|>=|<=|!=)\s*(.+?)(?:\s|$)', lower_request)
            if where_match:
                where_col, op, where_val = where_match.groups()
                sanitized_where = find_column(where_col)
                if sanitized_where:
                    if not where_val.strip().isdigit():
                        where_val = f"'{where_val.strip()}'"
                    where_clause = f' WHERE "{sanitized_where}" {op} {where_val}'
            
            sql = f'UPDATE "{table_name}" SET "{sanitized_col}" = {new_value}{where_clause}'
            
            return {
                "success": True,
                "sql_query": sql,
                "query_type": "UPDATE",
                "description": f"Update {col_name} column",
                "is_safe": bool(where_clause),
                "estimated_impact": "Will modify matching rows" if where_clause else "WARNING: Will update ALL rows",
                "generated_by": "pattern_matching"
            }
        
        # Pattern 3: DELETE queries
        elif 'delete' in lower_request or 'remove rows' in lower_request:
            where_clause = ""
            where_match = re.search(r'where\s+([a-zA-Z_]+)\s*(=|>|<|>=|<=|!=)\s*(.+?)(?:\s|$)', lower_request)
            if where_match:
                where_col, op, where_val = where_match.groups()
                sanitized_where = find_column(where_col)
                if sanitized_where:
                    if not where_val.strip().isdigit():
                        where_val = f"'{where_val.strip()}'"
                    where_clause = f' WHERE "{sanitized_where}" {op} {where_val}'
            
            if not where_clause:
                return {
                    "success": False,
                    "error": "DELETE without WHERE clause is dangerous. Please specify conditions."
                }
            
            sql = f'DELETE FROM "{table_name}"{where_clause}'
            
            return {
                "success": True,
                "sql_query": sql,
                "query_type": "DELETE",
                "description": "Delete matching rows",
                "is_safe": bool(where_clause),
                "estimated_impact": "Will delete matching rows",
                "generated_by": "pattern_matching"
            }
        
        return {
            "success": False,
            "error": "Could not understand query. Try: 'show first 10 rows' or 'update salary to 50000 where department = IT'"
        }
    
    def execute_advanced_query(self, dataset_id: str, user_request: str) -> Dict[str, Any]:
        """
        Execute advanced SQL queries using dynamic tables
        Supports: aggregations, window functions, calculated columns
        """
        from app.services.dynamic_tables import DynamicTableService
        from app.services.advanced_query_builder import AdvancedQueryBuilder
        
        lower_request = user_request.lower()
        
        # Ensure dynamic table exists
        table_result = self.ensure_dynamic_table(dataset_id)
        if not table_result.get("success"):
            return {
                "success": False,
                "error": f"Could not create dynamic table: {table_result.get('error', 'Unknown error')}"
            }
        
        dyn_svc = DynamicTableService(self.db)
        adv_builder = AdvancedQueryBuilder(self.db)
        
        # Detect query type
        is_aggregation = any(word in lower_request for word in [
            'average', 'avg', 'mean', 'sum', 'total', 'count', 'max', 'min',
            'maximum', 'minimum', 'by', 'per', 'group by', 'for each'
        ])
        
        is_window_function = any(word in lower_request for word in [
            'rank', 'row_number', 'running total', 'cumulative', 'moving average'
        ])
        
        is_calculated_column = any(word in lower_request for word in [
            'add column', 'create column', 'calculated column', 'new column'
        ])
        
        try:
            # Handle aggregation queries
            if is_aggregation:
                query_config = adv_builder.parse_aggregation_query(dataset_id, user_request)
                
                if query_config.get("error"):
                    return {"success": False, "error": query_config["error"]}
                
                # Execute SQL
                result = dyn_svc.execute_raw_sql(dataset_id, query_config["sql_query"])
                
                if result.get("success"):
                    return {
                        "success": True,
                        "query_type": "aggregation",
                        "data": result["data"],
                        "sql_query": query_config["sql_query"],
                        "aggregation": query_config.get("aggregation"),
                        "group_by": query_config.get("group_by", [])
                    }
                else:
                    return result
            
            # Handle window functions
            elif is_window_function:
                query_config = adv_builder.parse_window_function_query(dataset_id, user_request)
                
                if query_config.get("error"):
                    return {"success": False, "error": query_config["error"]}
                
                # Build full query
                table_name = query_config["table_name"]
                sql_query = f'SELECT *, {query_config["sql_fragment"]} FROM "{table_name}" LIMIT 100'
                
                result = dyn_svc.execute_raw_sql(dataset_id, sql_query)
                
                if result.get("success"):
                    return {
                        "success": True,
                        "query_type": "window_function",
                        "data": result["data"],
                        "sql_query": sql_query,
                        "window_function": query_config.get("window_function")
                    }
                else:
                    return result
            
            # Handle calculated columns
            elif is_calculated_column:
                calc_config = adv_builder.parse_calculated_column_request(dataset_id, user_request)
                
                if calc_config.get("error"):
                    return {"success": False, "error": calc_config["error"]}
                
                # Use pandas to add calculated column
                import pandas as pd
                
                dataset = self.db.query(Dataset).filter(Dataset.id == dataset_id).first()
                rows = self.db.query(DataRow).filter(DataRow.dataset_id == dataset_id).all()
                data = [row.data for row in rows if row.data]
                df = pd.DataFrame(data)
                
                new_col = calc_config["new_column"]
                operation = calc_config["operation_type"]
                source_cols = calc_config["source_columns"]
                
                # Perform calculation
                if operation == "multiply":
                    df[new_col] = df[source_cols[0]]
                    for col in source_cols[1:]:
                        try:
                            df[new_col] = df[new_col] * pd.to_numeric(df[col], errors='coerce')
                        except:
                            df[new_col] = df[new_col] * float(col) if col.replace('.', '').isdigit() else df[col]
                
                elif operation == "divide":
                    df[new_col] = df[source_cols[0]]
                    for col in source_cols[1:]:
                        try:
                            df[new_col] = df[new_col] / pd.to_numeric(df[col], errors='coerce')
                        except:
                            df[new_col] = df[new_col] / float(col) if col.replace('.', '').isdigit() else df[col]
                
                elif operation == "add":
                    df[new_col] = df[source_cols[0]].astype(str)
                    for col in source_cols[1:]:
                        df[new_col] = df[new_col] + ' ' + df[col].astype(str)
                
                elif operation == "subtract":
                    df[new_col] = pd.to_numeric(df[source_cols[0]], errors='coerce')
                    for col in source_cols[1:]:
                        try:
                            df[new_col] = df[new_col] - pd.to_numeric(df[col], errors='coerce')
                        except:
                            df[new_col] = df[new_col] - float(col) if col.replace('.', '').isdigit() else 0
                
                # Update database
                for idx, (db_row, df_row) in enumerate(zip(rows, df.iterrows())):
                    db_row.data = df_row[1].to_dict()
                
                # Update schema
                if new_col not in [col['name'] for col in dataset.schema_json.get('columns', [])]:
                    dataset.schema_json['columns'].append({'name': new_col, 'type': 'calculated'})
                
                self.db.commit()
                
                # Sync dynamic table
                dyn_svc.sync_table_with_datarows(dataset_id)
                
                return {
                    "success": True,
                    "query_type": "calculated_column",
                    "new_column": new_col,
                    "expression": calc_config["expression"],
                    "rows_affected": len(df),
                    "preview": df[[new_col]].head(10).to_dict('records')
                }
            
            else:
                return {
                    "success": False,
                    "error": "Could not detect operation type. Try: 'show average salary by department' or 'add column total = price * quantity'"
                }
        
        except Exception as e:
            logger.error(f"Advanced query error: {e}", exc_info=True)
            return {"success": False, "error": str(e)}
    
    def detect_and_route_query(self, dataset_id: str, user_request: str) -> Dict[str, Any]:
        """
        Intelligent router that detects query type and uses appropriate method
        Returns: {"method": "advanced" | "sql" | "fetch" | "cleaning", "result": {...}}
        """
        lower_request = user_request.lower()
        
        # Check for advanced SQL operations (use dynamic tables)
        is_advanced = any(word in lower_request for word in [
            'average', 'avg', 'sum', 'count', 'group by', 'per', 'by', 'for each',
            'rank', 'running total', 'add column', 'calculate', 'aggregate'
        ])
        
        # Check for standard SQL operations (UPDATE, DELETE, FETCH)
        is_standard_sql = any(word in lower_request for word in [
            'update', 'set', 'delete', 'where'
        ]) and not is_advanced
        
        # Check for fetch/display operations
        is_fetch = any(word in lower_request for word in [
            'fetch', 'get', 'show', 'select', 'query', 'first', 'last', 'rows'
        ]) and not is_advanced and not is_standard_sql
        
        # Check for cleaning operations
        is_cleaning = any(word in lower_request for word in [
            'remove duplicates', 'fill missing', 'clean', 'fix', 'standardize'
        ])
        
        if is_advanced:
            result = self.execute_advanced_query(dataset_id, user_request)
            return {"method": "advanced_sql", "result": result}
        
        elif is_standard_sql:
            sql_query = self.generate_sql_query(dataset_id, user_request)
            result = self.execute_sql_operations(dataset_id, sql_query.get("operations", []))
            return {"method": "standard_sql", "result": result}
        
        elif is_fetch:
            fetch_config = self.parse_enhanced_fetch_query(dataset_id, user_request)
            return {"method": "fetch", "result": fetch_config}
        
        elif is_cleaning:
            cleaning_plan = self.generate_cleaning_query(dataset_id, user_request)
            return {"method": "cleaning", "result": cleaning_plan}
        
        else:
            # Default to chat response
            response = self.chat_response(dataset_id, user_request)
            return {"method": "chat", "result": {"response": response}}
