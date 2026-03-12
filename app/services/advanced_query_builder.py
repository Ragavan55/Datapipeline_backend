"""
Advanced Query Builder for Complex SQL Operations
Supports aggregations, JOINs, calculated columns, etc.
"""
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session
from app.models.models import Dataset
import logging
import re

logger = logging.getLogger(__name__)


class AdvancedQueryBuilder:
    """
    Build complex SQL queries from natural language
    Supports: aggregations, JOINs, calculated columns, GROUP BY, etc.
    """
    
    def __init__(self, db: Session):
        self.db = db
    
    def parse_aggregation_query(self, dataset_id: str, user_request: str) -> Dict[str, Any]:
        """
        Parse aggregation queries like:
        - "show average salary by department"
        - "count employees per city"
        - "sum of sales by month and region"
        """
        dataset = self.db.query(Dataset).filter(Dataset.id == dataset_id).first()
        if not dataset or not dataset.schema_json:
            return {"error": "Dataset not found"}
        
        available_columns = [col['name'] for col in dataset.schema_json.get('columns', [])]
        table_name = dataset.schema_json.get('dynamic_table')
        column_mapping = dataset.schema_json.get('column_mapping', {})
        
        lower_request = user_request.lower()
        
        # Detect aggregation function
        agg_function = None
        agg_column = None
        
        if 'average' in lower_request or 'avg' in lower_request or 'mean' in lower_request:
            agg_function = 'AVG'
            # Extract column
            for col in available_columns:
                if col.lower() in lower_request:
                    agg_column = col
                    break
        
        elif 'sum' in lower_request or 'total' in lower_request:
            agg_function = 'SUM'
            for col in available_columns:
                if col.lower() in lower_request:
                    agg_column = col
                    break
        
        elif 'count' in lower_request:
            agg_function = 'COUNT'
            agg_column = '*'  # Count all
        
        elif 'max' in lower_request or 'maximum' in lower_request or 'highest' in lower_request:
            agg_function = 'MAX'
            for col in available_columns:
                if col.lower() in lower_request:
                    agg_column = col
                    break
        
        elif 'min' in lower_request or 'minimum' in lower_request or 'lowest' in lower_request:
            agg_function = 'MIN'
            for col in available_columns:
                if col.lower() in lower_request:
                    agg_column = col
                    break
        
        # Detect GROUP BY columns
        group_by_columns = []
        group_keywords = ['by', 'per', 'for each', 'group by']
        
        for keyword in group_keywords:
            if keyword in lower_request:
                # Extract columns after keyword
                pattern = rf'{keyword}\s+([\w\s,and]+?)(?:\s+and\s+|\s*$|where|order)'
                match = re.search(pattern, lower_request)
                if match:
                    group_text = match.group(1)
                    potential_cols = re.split(r',|\s+and\s+', group_text)
                    
                    for pot_col in potential_cols:
                        pot_col_clean = pot_col.strip()
                        for available_col in available_columns:
                            if pot_col_clean.lower() == available_col.lower():
                                group_by_columns.append(available_col)
                                break
        
        # Build SQL query
        if not table_name:
            return {"error": "Dynamic table not created for this dataset. Create it first."}
        
        if not agg_function:
            return {"error": "Could not detect aggregation function. Try: 'average salary by department'"}
        
        # Map columns to sanitized names
        mapped_agg_col = column_mapping.get(agg_column, agg_column) if agg_column != '*' else '*'
        mapped_group_cols = [column_mapping.get(col, col) for col in group_by_columns]
        
        # Build SELECT clause
        select_parts = []
        if group_by_columns:
            select_parts.extend(mapped_group_cols)
        
        if agg_column == '*':
            select_parts.append(f"{agg_function}(*) as count_result")
        else:
            select_parts.append(f"{agg_function}({mapped_agg_col}) as {agg_function.lower()}_result")
        
        select_clause = ", ".join(select_parts)
        
        # Build query
        sql_query = f'SELECT {select_clause} FROM "{table_name}"'
        
        if group_by_columns:
            group_clause = ", ".join(mapped_group_cols)
            sql_query += f' GROUP BY {group_clause}'
        
        # Add ORDER BY
        if group_by_columns:
            sql_query += f' ORDER BY {mapped_group_cols[0]}'
        
        return {
            "query_type": "aggregation",
            "sql_query": sql_query,
            "aggregation": agg_function,
            "aggregation_column": agg_column,
            "group_by": group_by_columns,
            "table_name": table_name
        }
    
    def parse_calculated_column_request(self, dataset_id: str, user_request: str) -> Dict[str, Any]:
        """
        Parse requests to add calculated columns:
        - "add column total = price * quantity"
        - "create column full_name = first_name + last_name"
        """
        dataset = self.db.query(Dataset).filter(Dataset.id == dataset_id).first()
        if not dataset or not dataset.schema_json:
            return {"error": "Dataset not found"}
        
        available_columns = [col['name'] for col in dataset.schema_json.get('columns', [])]
        lower_request = user_request.lower()
        
        # Pattern: "add/create column NAME = EXPRESSION"
        pattern = r'(?:add|create)\s+column\s+(\w+)\s*=\s*(.+?)(?:\s+where|$)'
        match = re.search(pattern, lower_request)
        
        if not match:
            return {"error": "Could not parse calculated column. Format: 'add column total = price * quantity'"}
        
        new_column_name = match.group(1).strip()
        expression = match.group(2).strip()
        
        # Detect operation type
        if '*' in expression or '×' in expression:
            operation = 'multiply'
            parts = re.split(r'[*×]', expression)
        elif '/' in expression or '÷' in expression:
            operation = 'divide'
            parts = re.split(r'[/÷]', expression)
        elif '+' in expression:
            operation = 'add'
            parts = re.split(r'\+', expression)
        elif '-' in expression:
            operation = 'subtract'
            parts = re.split(r'-', expression)
        else:
            return {"error": "Unsupported operation. Use +, -, *, /"}
        
        # Clean up column names
        source_columns = [p.strip() for p in parts]
        
        # Validate columns exist
        missing_cols = []
        for col in source_columns:
            if col not in available_columns and not col.replace('.', '').isdigit():
                missing_cols.append(col)
        
        if missing_cols:
            return {"error": f"Columns not found: {', '.join(missing_cols)}"}
        
        return {
            "operation": "add_calculated_column",
            "new_column": new_column_name,
            "expression": expression,
            "source_columns": source_columns,
            "operation_type": operation
        }
    
    def parse_join_query(self, user_request: str) -> Dict[str, Any]:
        """
        Parse JOIN queries:
        - "join dataset A with dataset B on id"
        - "merge employees with salaries using employee_id"
        """
        lower_request = user_request.lower()
        
        # Pattern: "join DATASET1 with/and DATASET2 on/using COLUMN"
        pattern = r'(?:join|merge)\s+(?:dataset\s+)?(\w+)\s+(?:with|and)\s+(?:dataset\s+)?(\w+)\s+(?:on|using)\s+(\w+)'
        match = re.search(pattern, lower_request)
        
        if not match:
            return {"error": "Could not parse JOIN. Format: 'join dataset1 with dataset2 on column_name'"}
        
        dataset1_name = match.group(1).strip()
        dataset2_name = match.group(2).strip()
        join_column = match.group(3).strip()
        
        # Detect join type
        join_type = 'INNER'
        if 'left' in lower_request:
            join_type = 'LEFT'
        elif 'right' in lower_request:
            join_type = 'RIGHT'
        elif 'full' in lower_request or 'outer' in lower_request:
            join_type = 'FULL OUTER'
        
        return {
            "operation": "join",
            "dataset1": dataset1_name,
            "dataset2": dataset2_name,
            "join_column": join_column,
            "join_type": join_type
        }
    
    def parse_window_function_query(self, dataset_id: str, user_request: str) -> Dict[str, Any]:
        """
        Parse window function requests:
        - "rank employees by salary"
        - "show running total of sales"
        - "number rows by date"
        """
        dataset = self.db.query(Dataset).filter(Dataset.id == dataset_id).first()
        if not dataset or not dataset.schema_json:
            return {"error": "Dataset not found"}
        
        available_columns = [col['name'] for col in dataset.schema_json.get('columns', [])]
        table_name = dataset.schema_json.get('dynamic_table')
        column_mapping = dataset.schema_json.get('column_mapping', {})
        
        lower_request = user_request.lower()
        
        window_function = None
        partition_by = []
        order_by = None
        
        # Detect window function type
        if 'rank' in lower_request:
            window_function = 'RANK'
        elif 'row_number' in lower_request or 'number rows' in lower_request:
            window_function = 'ROW_NUMBER'
        elif 'running total' in lower_request or 'cumulative sum' in lower_request:
            window_function = 'SUM'  # With window frame
        elif 'moving average' in lower_request:
            window_function = 'AVG'  # With window frame
        
        # Detect ORDER BY column
        order_match = re.search(r'(?:by|on)\s+(\w+)', lower_request)
        if order_match:
            order_col = order_match.group(1)
            for col in available_columns:
                if col.lower() == order_col.lower():
                    order_by = col
                    break
        
        if not window_function or not order_by:
            return {"error": "Could not parse window function. Try: 'rank employees by salary'"}
        
        # Map to sanitized names
        mapped_order = column_mapping.get(order_by, order_by)
        
        # Build window clause
        over_clause = f"ORDER BY {mapped_order}"
        
        sql_function = f"{window_function}() OVER ({over_clause}) as {window_function.lower()}_result"
        
        return {
            "query_type": "window_function",
            "window_function": window_function,
            "order_by": order_by,
            "sql_fragment": sql_function,
            "table_name": table_name
        }
