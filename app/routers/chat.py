from fastapi import APIRouter, Depends, HTTPException, Body
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.services.chat import ChatService
from app.services.ai_service import AIService
from app.schemas.schemas import ChatSessionCreate, ChatMessageCreate
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
import os
import json
import logging

router = APIRouter(prefix="/chat", tags=["chat"])
logger = logging.getLogger(__name__)


class AIChatRequest(BaseModel):
    """AI chat request with dataset context"""
    message: str
    dataset_id: Optional[str] = None
    conversation_history: Optional[List[Dict[str, str]]] = None


class CleaningQueryRequest(BaseModel):
    """Request to generate cleaning operations"""
    dataset_id: str
    request: str


class ExportRequest(BaseModel):
    """Request to generate export configuration"""
    dataset_id: str
    request: str


class ReportRequest(BaseModel):
    """Request to generate report"""
    dataset_id: str
    request: str


class ExecuteCleaningRequest(BaseModel):
    """Request to execute AI-generated cleaning operations"""
    dataset_id: str
    operations: List[Dict[str, Any]]


def get_chat_svc(db: Session = Depends(get_db)):
    return ChatService(db)


def get_ai_svc(db: Session = Depends(get_db)):
    return AIService(db)


@router.post("/sessions")
def create_session(payload: ChatSessionCreate, db: Session = Depends(get_db), svc: ChatService = Depends(get_chat_svc)):
    """Create a new chat session"""
    sess = svc.create_session(payload.user_id, payload.dataset_id)
    return {"id": sess.id}


@router.post("/sessions/{session_id}/messages")
def add_message(session_id: str, payload: ChatMessageCreate, db: Session = Depends(get_db), svc: ChatService = Depends(get_chat_svc)):
    """Add message to chat session (legacy)"""
    msg = svc.add_message(session_id, payload.sender, payload.message_text)
    return {"id": msg.id, "sender": msg.sender, "text": msg.message_text}


@router.get("/sessions/{session_id}/messages")
def get_messages(session_id: str, db: Session = Depends(get_db)):
    """Get all messages in a chat session"""
    from app.models.models import ChatMessage
    msgs = db.query(ChatMessage).filter(ChatMessage.session_id == session_id).all()
    return [{"id": m.id, "sender": m.sender, "text": m.message_text} for m in msgs]


@router.post("/ai/chat")
def ai_chat(
    request: AIChatRequest,
    db: Session = Depends(get_db),
    ai_svc: AIService = Depends(get_ai_svc)
):
    """
    AI-powered chat that EXECUTES operations automatically.
    Supports: data cleaning, SQL operations, exports, reports, fetch/display - ACTUALLY DOES IT!
    """
    from app.models.models import Dataset, DataRow
    import pandas as pd
    
    try:
        user_message = request.message.lower()
        dataset_id = request.dataset_id
        
        # Check if this is an action request (not just a question)
        action_keywords = ['remove', 'delete', 'fill', 'clean', 'fix', 'export', 'download', 'update', 'set', 'fetch', 'show', 'get', 'display', 'average', 'sum', 'count', 'aggregate', 'group']
        sql_keywords = ['update', 'set', 'delete', 'where', 'fetch', 'show', 'get', 'display']
        advanced_sql_keywords = ['average', 'avg', 'sum', 'count', 'group by', 'per', 'by', 'for each', 'rank', 'running total', 'add column', 'calculate']
        
        is_action = any(keyword in user_message for keyword in action_keywords)
        is_sql_operation = any(keyword in user_message for keyword in sql_keywords)
        is_advanced_sql = any(keyword in user_message for keyword in advanced_sql_keywords)
        
        response_text = ""
        action_result = None
        
        # If it's an action request and we have a dataset, TRY TO EXECUTE IT
        if is_action and dataset_id:
            dataset = db.query(Dataset).filter(Dataset.id == dataset_id).first()
            
            if dataset:
                # ============================================================
                # PRIORITY PATH: Use AI-generated SQL on dynamic tables
                # This enables FULL SQL capabilities with automatic child data sync
                # ============================================================
                sql_system_worked = False
                
                try:
                    from app.services.dynamic_tables import DynamicTableService
                    
                    dyn_svc = DynamicTableService(db)
                    
                    # Ensure dynamic table exists FIRST
                    logger.info(f"🔧 Ensuring dynamic table for dataset {dataset_id}")
                    table_result = ai_svc.ensure_dynamic_table(dataset_id)
                    
                    if not table_result.get("success"):
                        logger.warning(f"⚠️ Could not create dynamic table: {table_result.get('error')} - using fallback")
                        # Don't fail, just skip to fallback methods below
                    else:
                        # Generate SQL from natural language using AI
                        logger.info(f"🤖 Generating SQL from: {request.message}")
                        sql_gen_result = ai_svc.generate_sql_from_natural_language(dataset_id, request.message)
                        
                        if sql_gen_result.get("success"):
                            sql_query = sql_gen_result["sql_query"]
                            query_type = sql_gen_result["query_type"]
                            
                            logger.info(f"🤖 AI Generated SQL: {sql_query}")
                            logger.info(f"📋 Query Type: {query_type}")
                            
                            # Execute the SQL query
                            allow_modifications = query_type in ["UPDATE", "DELETE", "INSERT"]
                            exec_result = dyn_svc.execute_raw_sql(
                                dataset_id=dataset_id,
                                sql_query=sql_query,
                                allow_modifications=allow_modifications
                            )
                            
                            if exec_result.get("success"):
                                # Build response based on query type
                                if query_type == "SELECT":
                                    # SELECT query - show data
                                    data = exec_result.get("data", [])
                                    response_text = f"✅ **Query Executed Successfully**\n\n"
                                    response_text += f"**SQL:** `{sql_query}`\n\n"
                                    response_text += f"**Description:** {sql_gen_result.get('description', 'Data retrieved')}\n\n"
                                    response_text += f"**Rows Returned:** {len(data)}\n\n"
                                    
                                    if data:
                                        # Show as table
                                        columns = list(data[0].keys())
                                        # Filter out internal columns
                                        display_cols = [c for c in columns if not c.startswith('_')]
                                        
                                        if display_cols:
                                            response_text += "**Results:**\n\n"
                                            response_text += "| " + " | ".join(display_cols) + " |\n"
                                            response_text += "|" + "|".join(["---" for _ in display_cols]) + "|\n"
                                            
                                            for row in data[:100]:  # Limit display to 100 rows
                                                row_values = [str(row.get(col, "")) for col in display_cols]
                                                # Truncate long values
                                                row_values = [v[:50] + "..." if len(str(v)) > 50 else v for v in row_values]
                                                response_text += "| " + " | ".join(row_values) + " |\n"
                                            
                                            if len(data) > 100:
                                                response_text += f"\n*Showing first 100 of {len(data)} rows*"
                                    else:
                                        response_text += "*No data returned*"
                                    
                                    action_result = {
                                        "action": "sql_query",
                                        "query_type": "SELECT",
                                        "data": data,
                                        "sql_query": sql_query,
                                        "row_count": len(data)
                                    }
                                    
                                    # Mark success
                                    sql_system_worked = True
                                
                                elif query_type in ["UPDATE", "DELETE"]:
                                    # Modification query - show impact
                                    rows_affected = exec_result.get("rows_affected", 0)
                                    child_synced = exec_result.get("child_data_synced", 0)
                                    
                                    response_text = f"✅ **Changes Applied Successfully!**\n\n"
                                    response_text += f"**SQL Executed:** `{sql_query}`\n\n"
                                    response_text += f"**Description:** {sql_gen_result.get('description', 'Data modified')}\n\n"
                                    response_text += f"**Impact:**\n"
                                    response_text += f"• **Rows affected:** {rows_affected}\n"
                                    response_text += f"• **Child datasets updated:** {child_synced}\n"
                                    response_text += f"• **Current dataset rows:** {dataset.row_count}\n\n"
                                    
                                    # Show safety info
                                    if sql_gen_result.get('is_safe'):
                                        response_text += "✅ Safe operation - changes were scoped to specific rows\n"
                                    else:
                                        response_text += "⚠️ Broad operation - affected multiple/all rows\n"
                                    
                                    response_text += f"\n💡 **Your data has been updated!** The changes are immediately visible in the UI."
                                    
                                    # Refresh dataset
                                    db.refresh(dataset)
                                    
                                    action_result = {
                                        "action": "sql_modification",
                                        "query_type": query_type,
                                        "sql_query": sql_query,
                                        "rows_affected": rows_affected,
                                        "child_data_synced": child_synced,
                                        "final_row_count": dataset.row_count
                                    }
                                    
                                    # Mark success
                                    sql_system_worked = True
                            
                            else:
                                # SQL execution failed - fall back
                                logger.warning(f"❌ SQL execution failed: {exec_result.get('error')} - using fallback")
                        else:
                            # SQL generation failed - fall back
                            logger.warning(f"⚠️ SQL generation failed: {sql_gen_result.get('error')} - using fallback")
                        
                except Exception as e:
                    logger.warning(f"⚠️ Dynamic SQL system error: {e} - using fallback")
                    # Fall back to old logic below
                
                # ============================================================
                # FALLBACK: Old SQL operations (only if new system didn't work)
                # ============================================================
                if not sql_system_worked and is_sql_operation:
                    try:
                        logger.info(f"🚀 Executing advanced SQL query: {request.message}")
                        result = ai_svc.execute_advanced_query(dataset_id, request.message)
                        
                        if result.get("success"):
                            query_type = result.get("query_type")
                            
                            if query_type == "aggregation":
                                response_text = f"✅ Aggregation Results\n\n"
                                response_text += f"**SQL:** `{result.get('sql_query')}`\n\n"
                                response_text += f"**Function:** {result.get('aggregation')}\n"
                                if result.get('group_by'):
                                    response_text += f"**Grouped by:** {', '.join(result.get('group_by'))}\n"
                                response_text += "\n**Results:**\n```json\n"
                                import json
                                response_text += json.dumps(result.get('data'), indent=2)
                                response_text += "\n```"
                                action_result = result
                            
                            elif query_type == "window_function":
                                response_text = f"✅ Window Function Applied\n\n"
                                response_text += f"**Function:** {result.get('window_function')}\n"
                                response_text += f"**SQL:** `{result.get('sql_query')}`\n\n"
                                response_text += f"**Preview (first 10 rows):**\n```json\n"
                                import json
                                response_text += json.dumps(result.get('data')[:10], indent=2)
                                response_text += "\n```"
                                action_result = result
                            
                            elif query_type == "calculated_column":
                                response_text = f"✅ Calculated Column Added!\n\n"
                                response_text += f"**Column:** `{result.get('new_column')}`\n"
                                response_text += f"**Expression:** `{result.get('expression')}`\n"
                                response_text += f"**Rows affected:** {result.get('rows_affected')}\n\n"
                                response_text += f"**Preview:**\n```json\n"
                                import json
                                response_text += json.dumps(result.get('preview'), indent=2)
                                response_text += "\n```"
                                action_result = result
                            else:
                                response_text = f"✅ Query executed successfully\n\n{json.dumps(result, indent=2)}"
                                action_result = result
                        else:
                            response_text = f"⚠️ {result.get('error', 'Query failed')}"
                            logger.warning(f"Advanced query failed: {result.get('error')}")
                            # Fall back to standard SQL
                            is_advanced_sql = False
                    except Exception as e:
                        logger.error(f"Advanced SQL error: {e}", exc_info=True)
                        response_text = f"⚠️ Advanced query error: {str(e)}\nTrying standard operations..."
                        is_advanced_sql = False
                
                # SQL-style operations (UPDATE, SET, DELETE, FETCH with row limits/WHERE conditions)
                # Only run if new SQL system didn't work
                if not sql_system_worked and is_sql_operation and not is_advanced_sql:
                    try:
                        sql_query = ai_svc.generate_sql_query(dataset_id, request.message)
                        
                        if sql_query.get("operation_type") != "NONE" and sql_query.get("operations"):
                            # Execute SQL operations
                            result = ai_svc.execute_sql_operations(dataset_id, sql_query["operations"])
                            
                            if result.get("success"):
                                # Handle FETCH operations differently
                                if result.get("action") == "fetch":
                                    response_text = f"✅ Fetched Data\n\n"
                                    response_text += f"**Showing {result.get('row_count', 0)} rows:**\n\n"
                                    
                                    # Format data as table
                                    if result.get("data"):
                                        data_rows = result["data"]
                                        if data_rows:
                                            # Get column names from first row
                                            columns = list(data_rows[0].keys())
                                            
                                            # Create markdown table
                                            response_text += "| " + " | ".join(columns) + " |\n"
                                            response_text += "|" + "|".join(["---" for _ in columns]) + "|\n"
                                            
                                            # Add data rows (limit to prevent huge responses)
                                            for row in data_rows[:50]:  # Max 50 rows in display
                                                row_values = [str(row.get(col, "")) for col in columns]
                                                # Truncate long values
                                                row_values = [v[:50] + "..." if len(v) > 50 else v for v in row_values]
                                                response_text += "| " + " | ".join(row_values) + " |\n"
                                            
                                            if len(data_rows) > 50:
                                                response_text += f"\n*(Showing first 50 of {len(data_rows)} rows)*"
                                    
                                    action_result = result
                                else:
                                    # Regular SQL operations (UPDATE/DELETE)
                                    response_text = f"✅ SQL Operations Executed!\n\n"
                                    response_text += f"**SQL Equivalent:** `{sql_query.get('sql_equivalent', 'N/A')}`\n\n"
                                    response_text += "**Operations:**\n"
                                    for op in result["operations"]:
                                        response_text += f"• {op}\n"
                                    response_text += f"\n**Impact:**\n"
                                    response_text += f"• Rows affected: {result.get('rows_affected', 0)}\n"
                                    response_text += f"• Initial rows: {result['initial_rows']}\n"
                                    response_text += f"• Final rows: {result['final_rows']}\n"
                                    
                                    if result.get('changes'):
                                        changes = result['changes']
                                        if changes.get('rows_deleted', 0) > 0:
                                            response_text += f"• Rows deleted: {changes['rows_deleted']}\n"
                                        if changes.get('rows_updated', 0) > 0:
                                            response_text += f"• Rows updated: {changes['rows_updated']}\n"
                                    
                                    action_result = result
                            else:
                                response_text = f"❌ {result.get('error', 'SQL execution failed')}"
                        else:
                            # Fall back to regular cleaning if SQL parsing failed
                            is_sql_operation = False
                    except Exception as e:
                        logger.error(f"SQL operation error: {str(e)}", exc_info=True)
                        response_text = f"⚠️ SQL operation error: {str(e)}\nTrying standard cleaning..."
                        is_sql_operation = False
                
                # Standard cleaning operations (if new SQL system didn't work)
                if not sql_system_worked and not is_sql_operation and any(word in user_message for word in ['remove', 'delete', 'clean', 'fill', 'fix']):
                    # Generate cleaning operations
                    cleaning_plan = ai_svc.generate_cleaning_query(dataset_id, request.message)
                    operations = cleaning_plan.get("operations", [])
                    
                    if operations:
                        # ACTUALLY EXECUTE THE OPERATIONS!
                        try:
                            # Get data
                            rows = db.query(DataRow).filter(DataRow.dataset_id == dataset_id).all()
                            if rows:
                                data = [row.data for row in rows if row.data]
                                df = pd.DataFrame(data)
                                initial_rows = len(df)
                                operations_applied = []
                                
                                # Execute each operation
                                for op in operations:
                                    op_type = op.get("type")
                                    
                                    if op_type == "remove_duplicates":
                                        columns = op.get("columns", [])
                                        before = len(df)
                                        if columns:
                                            df = df.drop_duplicates(subset=columns, keep='first')
                                        else:
                                            df = df.drop_duplicates(keep='first')
                                        operations_applied.append(f"Removed {before - len(df)} duplicates")
                                    
                                    elif op_type == "fill_missing":
                                        column = op.get("column")
                                        params = op.get("parameters", {})
                                        method = params.get("method", "mean")
                                        
                                        if column and column in df.columns:
                                            null_count = df[column].isna().sum()
                                            
                                            if method == "mean" and pd.api.types.is_numeric_dtype(df[column]):
                                                df[column] = df[column].fillna(df[column].mean())
                                                operations_applied.append(f"Filled {null_count} missing values in {column} with average")
                                            elif method == "median" and pd.api.types.is_numeric_dtype(df[column]):
                                                df[column] = df[column].fillna(df[column].median())
                                                operations_applied.append(f"Filled {null_count} missing values in {column} with median")
                                    
                                    elif op_type == "remove_rows":
                                        columns = op.get("columns", [])
                                        before = len(df)
                                        if columns:
                                            df = df.dropna(subset=columns)
                                        else:
                                            df = df.dropna()
                                        operations_applied.append(f"Removed {before - len(df)} rows with missing values")
                                
                                # Update database with cleaned data
                                if len(df) != initial_rows or operations_applied:
                                    db.query(DataRow).filter(DataRow.dataset_id == dataset_id).delete()
                                    
                                    for idx, row in df.iterrows():
                                        row_dict = {}
                                        for col in df.columns:
                                            val = row[col]
                                            if pd.isna(val):
                                                row_dict[str(col)] = None
                                            elif hasattr(val, 'item'):
                                                row_dict[str(col)] = val.item()
                                            else:
                                                row_dict[str(col)] = val
                                        
                                        # Set both parent_data and data (child) when adding new rows
                                        dr = DataRow(dataset_id=dataset_id, row_index=int(idx), parent_data=row_dict, data=row_dict.copy())
                                        db.add(dr)
                                    
                                    dataset.row_count = len(df)
                                    db.commit()
                                    
                                    # Create version after cleaning
                                    from app.services.versioning import VersioningService
                                    versioning_svc = VersioningService(db)
                                    version_description = f"Cleaning: {', '.join(operations_applied[:3])}"
                                    if len(operations_applied) > 3:
                                        version_description += f" and {len(operations_applied) - 3} more"
                                    versioning_svc.create_version(dataset, description=version_description)
                                    
                                    action_result = {
                                        "executed": True,
                                        "initial_rows": initial_rows,
                                        "final_rows": len(df),
                                        "operations": operations_applied
                                    }
                                    
                                    response_text = f"✅ Done! I've cleaned your data:\n"
                                    for op in operations_applied:
                                        response_text += f"• {op}\n"
                                    response_text += f"\nYour dataset now has {len(df)} rows (was {initial_rows})."
                                else:
                                    response_text = "I analyzed your request but no changes were needed."
                        except Exception as e:
                            response_text = f"I tried to execute that, but encountered an error: {str(e)}\nPlease try rephrasing your request."
                    else:
                        response_text = cleaning_plan.get("explanation", "I couldn't generate operations for that request.")
                
                # Handle API endpoint generation requests
                elif any(word in user_message for word in ['generate api', 'create api', 'api endpoint', 'api key']):
                    try:
                        from app.services.api_access import APIAccessService
                        
                        # Parse API endpoint request
                        api_config = ai_svc.generate_api_endpoint_request(dataset_id, request.message)
                        
                        if api_config.get("should_generate"):
                            # Generate the API key and endpoint
                            api_svc = APIAccessService(db)
                            
                            config = api_config.get("configuration", {})
                            result = api_svc.generate_api_key(
                                dataset_id=dataset_id,
                                name=f"API for {dataset.name}",
                                description="Generated via AI chat",
                                allowed_columns=config.get("columns"),
                                filters=config.get("filters"),
                                row_limit=config.get("limit"),
                                validity_hours=api_config.get("validity_hours", 24),
                                max_requests=api_config.get("max_requests", 1000)
                            )
                            
                            response_text = f"✅ API Endpoint Generated!\n\n"
                            response_text += f"**API Key:** `{result['api_key']}`\n\n"
                            response_text += f"**Endpoint:** `{result['endpoint']}`\n\n"
                            response_text += f"**Valid for:** {result['validity']['hours_valid']} hours\n"
                            response_text += f"**Expires:** {result['validity']['expires_at']}\n\n"
                            response_text += f"**Configuration:**\n"
                            response_text += f"• Columns: {result['configuration']['allowed_columns']}\n"
                            response_text += f"• Filters: {result['configuration']['filters']}\n"
                            response_text += f"• Row limit: {result['configuration']['row_limit']}\n"
                            response_text += f"• Max requests: {result['configuration']['max_requests']}\n\n"
                            response_text += f"**Usage Example:**\n```bash\n{result['usage']}\n```"
                            
                            action_result = result
                        else:
                            response_text = "I couldn't parse your API endpoint request. Try: 'Generate API endpoint for name, email columns where age > 18'"
                    
                    except Exception as e:
                        logger.error(f"API endpoint generation error: {str(e)}", exc_info=True)
                        response_text = f"⚠️ API generation error: {str(e)}"
                
                # Handle enhanced fetch requests (with column/filter/row specificity)
                elif any(word in user_message for word in ['select', 'query', 'fetch', 'get', 'show', 'first', 'last', 'rows', 'row']):
                    try:
                        from app.services.api_access import APIAccessService
                        
                        # Parse enhanced fetch query
                        fetch_config = ai_svc.parse_enhanced_fetch_query(dataset_id, request.message)
                        
                        # Execute the fetch
                        api_svc = APIAccessService(db)
                        result = api_svc.fetch_data_with_specificity(
                            dataset_id=dataset_id,
                            columns=fetch_config.get("columns"),
                            filters=fetch_config.get("filters"),
                            sort_by=fetch_config.get("sort_by"),
                            sort_order=fetch_config.get("sort_order", "asc"),
                            limit=fetch_config.get("limit"),
                            offset=fetch_config.get("offset", 0),
                            aggregate=fetch_config.get("aggregate"),
                            multiple_fetches=fetch_config.get("multiple_fetches")
                        )
                        
                        if result.get("aggregations"):
                            # Aggregation result
                            response_text = f"✅ Aggregation Results\n\n"
                            for key, value in result["aggregations"].items():
                                response_text += f"• **{key}:** {value}\n"
                            response_text += f"\n**Total rows analyzed:** {result['metadata']['total_rows']}"
                        else:
                            # Regular data fetch - show query details
                            response_text = f"✅ Query Results\n\n"
                            response_text += f"**Returned {result['metadata']['returned_rows']} of {result['metadata']['total_rows']} rows**\n"
                            
                            # Show what was selected
                            if fetch_config.get('columns'):
                                response_text += f"**Columns:** {', '.join(fetch_config['columns'])}\n"
                            if fetch_config.get('filters'):
                                response_text += f"**Filters applied:** {len(fetch_config['filters'])} condition(s)\n"
                            
                            # Format as JSON for copying with DATA_BLOCK marker
                            import json
                            data_json = json.dumps(result['data'], indent=2)
                            response_text += f"\n```json\n{data_json}\n```"
                        
                        action_result = {"action": "fetch", "data": result['data'], "metadata": result['metadata']}
                    
                    except Exception as e:
                        logger.error(f"Enhanced fetch error: {str(e)}", exc_info=True)
                        response_text = f"⚠️ Fetch error: {str(e)}"
                
                # Handle export requests - ACTUALLY GENERATE THE FILE!
                elif 'export' in user_message or 'download' in user_message:
                    try:
                        # Generate export config using AI
                        export_config = ai_svc.generate_export_format(dataset_id, request.message)
                        
                        # Check conversation history for recent fetch query
                        # If user says "export as CSV" without specifics, use last fetch config
                        last_fetch_config = None
                        if request.conversation_history:
                            # Look for recent fetch/query messages (check last 5 messages)
                            for msg in reversed(request.conversation_history[-10:]):
                                if msg.get('role') == 'user':
                                    msg_lower = msg.get('content', '').lower()
                                    # Check if this was a fetch query (not an export request)
                                    if any(word in msg_lower for word in ['fetch', 'get', 'show', 'first', 'last', 'rows', 'row', 'select', 'query', 'display']) and \
                                       not any(word in msg_lower for word in ['export', 'download', 'save', 'file']):
                                        # Found a fetch query - parse it
                                        try:
                                            last_fetch_config = ai_svc.parse_enhanced_fetch_query(dataset_id, msg.get('content', ''))
                                            logger.info(f"Found fetch context: limit={last_fetch_config.get('limit')}, filters={len(last_fetch_config.get('filters', {}))}")
                                            break
                                        except Exception as e:
                                            logger.error(f"Error parsing fetch context: {e}")
                        
                        # Actually generate the export file
                        from app.services.export import ExportService
                        import os
                        import uuid
                        
                        export_svc = ExportService(db)
                        
                        # Determine what to export - use enhanced config
                        format_type = export_config.get('format', 'csv')
                        
                        # Get all export parameters from enhanced config
                        export_columns = export_config.get('columns')
                        export_filters = export_config.get('filters')
                        export_limit = export_config.get('limit')
                        export_offset = export_config.get('offset', 0)
                        export_sort_by = export_config.get('sort_by')
                        export_sort_order = export_config.get('sort_order', 'asc')
                        export_multiple_fetches = export_config.get('multiple_fetches')
                        
                        # Check if user specified export details or should use context
                        has_export_specifics = (
                            (export_columns is not None and len(export_columns) > 0) or 
                            (export_filters is not None and len(export_filters) > 0) or 
                            export_limit is not None or
                            export_sort_by is not None
                        )
                        
                        logger.info(f"Export request - format: {format_type}, has_specifics: {has_export_specifics}, has_fetch_context: {last_fetch_config is not None}")
                        logger.info(f"Export filters: {export_filters}")
                        
                        if not has_export_specifics and last_fetch_config:
                            # User wants to export the previously fetched data
                            columns = last_fetch_config.get('columns')
                            filters = last_fetch_config.get('filters')
                            limit = last_fetch_config.get('limit')
                            offset = last_fetch_config.get('offset', 0)
                            multiple_fetches = last_fetch_config.get('multiple_fetches')
                            sort_by = last_fetch_config.get('sort_by')
                            sort_order = last_fetch_config.get('sort_order', 'asc')
                            export_context = "from previous fetch"
                            logger.info(f"Using fetch context: limit={limit}, offset={offset}, filters={filters}")
                        else:
                            # Use explicit export config with SAFETY LIMIT
                            columns = export_columns if export_columns else None
                            filters = export_filters if export_filters else {}
                            limit = export_limit if export_limit else (1000 if not has_export_specifics else None)  # SAFETY: Default to 1000 rows only if no specifics
                            offset = export_offset
                            multiple_fetches = export_multiple_fetches
                            sort_by = export_sort_by
                            sort_order = export_sort_order
                            
                            if not has_export_specifics and not last_fetch_config:
                                export_context = f"first {limit} rows (no context found)"
                                logger.warning(f"No fetch context found, defaulting to first {limit} rows")
                            else:
                                export_context = "with specified filters"
                                logger.info(f"Using explicit export config: columns={columns}, filters={filters}, limit={limit}")
                        
                        options = export_config.get('options', {})
                        
                        export_data = export_svc.export_dataset(
                            dataset,
                            format=format_type,
                            columns=columns,
                            filters=filters,
                            limit=limit,
                            offset=offset,
                            options=options,
                            multiple_fetches=multiple_fetches,
                            sort_by=sort_by,
                            sort_order=sort_order
                        )
                        
                        # Save to temporary exports folder
                        exports_dir = os.path.join('temp_exports')
                        os.makedirs(exports_dir, exist_ok=True)
                        
                        # Generate unique filename
                        extensions = {
                            'csv': 'csv',
                            'xlsx': 'xlsx',
                            'excel': 'xlsx',
                            'json': 'json',
                            'parquet': 'parquet',
                            'sql': 'sql',
                            'html': 'html',
                            'markdown': 'md'
                        }
                        ext = extensions.get(format_type, 'txt')
                        file_id = str(uuid.uuid4())
                        filename = f"{dataset.name.replace(' ', '_')}_{file_id[:8]}.{ext}"
                        filepath = os.path.join(exports_dir, filename)
                        
                        # Write file
                        with open(filepath, 'wb') as f:
                            f.write(export_data)
                        
                        # Get actual row count from the exported DataFrame
                        if format_type == 'json':
                            import json
                            try:
                                exported_json = json.loads(export_data.decode('utf-8'))
                                if isinstance(exported_json, list):
                                    exported_row_count = len(exported_json)
                                else:
                                    exported_row_count = 1
                            except:
                                exported_row_count = None
                        elif format_type == 'csv':
                            # Count lines minus header
                            exported_row_count = len(export_data.decode('utf-8').split('\n')) - 2  # -1 for header, -1 for empty last line
                        else:
                            exported_row_count = None
                        
                        # Format size for display
                        file_size_bytes = len(export_data)
                        if file_size_bytes < 1024:
                            size_str = f"{file_size_bytes} B"
                        elif file_size_bytes < 1024 * 1024:
                            size_str = f"{file_size_bytes / 1024:.1f} KB"
                        else:
                            size_str = f"{file_size_bytes / (1024 * 1024):.1f} MB"
                        
                        # Build response with download info
                        format_icons = {
                            'csv': '📄',
                            'xlsx': '📊',
                            'excel': '📊',
                            'json': '📋',
                            'parquet': '📦',
                            'sql': '🗄️',
                            'html': '🌐',
                            'markdown': '📝'
                        }
                        icon = format_icons.get(format_type, '📁')
                        
                        response_text = f"✅ Export Generated Successfully!\n\n"
                        response_text += f"{icon} **Format:** {format_type.upper()}\n"
                        response_text += f"📏 **Size:** {size_str}\n"
                        
                        # Show row count
                        if exported_row_count:
                            response_text += f"📊 **Rows Exported:** {exported_row_count}\n"
                        elif limit:
                            response_text += f"📊 **Rows:** {limit}\n"
                        
                        # Show columns
                        if columns:
                            response_text += f"📋 **Columns:** {', '.join(columns[:5])}"
                            if len(columns) > 5:
                                response_text += f" (+{len(columns) - 5} more)"
                            response_text += "\n"
                        else:
                            response_text += f"📋 **Columns:** All columns included\n"
                        
                        # Show filters
                        if filters and len(filters) > 0:
                            response_text += f"🔍 **Filters Applied:**\n"
                            for col, condition in (filters.items() if isinstance(filters, dict) else []):
                                if isinstance(condition, dict):
                                    for op, val in condition.items():
                                        response_text += f"  • {col} {op} {val}\n"
                                elif isinstance(condition, list):
                                    response_text += f"  • {col}: {len(condition)} conditions\n"
                                else:
                                    response_text += f"  • {col} = {condition}\n"
                        
                        # Show sorting info
                        if sort_by:
                            response_text += f"📊 **Sorted by:** {sort_by} ({sort_order})\n"
                        
                        # Show if using context from previous fetch
                        if last_fetch_config and not has_export_specifics:
                            response_text += f"\n💡 *Exported data from your previous query*\n"
                        elif not last_fetch_config and not has_export_specifics and limit == 1000:
                            response_text += f"\n⚠️ *No filters specified - exported first {limit} rows as safety default*\n"
                            response_text += f"💡 *Tip: Specify filters (e.g., 'export where age > 30 as CSV') for specific data*\n"
                        
                        # Show multiple fetches info
                        if multiple_fetches:
                            response_text += f"🔄 **Combined Fetches:** {len(multiple_fetches)} patterns\n"
                        
                        # Add download button/link
                        download_url = f"/chat/download/{file_id}/{filename}"
                        response_text += f"\n\n📥 **[Click here to download {filename}]({download_url})**\n"
                        response_text += f"🔗 Or use: `http://localhost:8000{download_url}`"
                        
                        action_result = {
                            "export_generated": True,
                            "file_id": file_id,
                            "filename": filename,
                            "format": format_type,
                            "size_bytes": file_size_bytes,
                            "size_formatted": size_str,
                            "rows_exported": exported_row_count,
                            "download_url": f"/chat/download/{file_id}/{filename}",
                            "full_url": f"http://localhost:8000/chat/download/{file_id}/{filename}",
                            "columns": columns if columns else "all",
                            "filters": filters,
                            "context": export_context
                        }
                    except Exception as e:
                        logger.error(f"Export generation error: {str(e)}", exc_info=True)
                        response_text = f"❌ Export failed: {str(e)}\n\n**Possible issues:**\n"
                        response_text += "• Invalid filter conditions\n"
                        response_text += "• Column names don't match dataset\n"
                        response_text += "• No data matches your filters\n\n"
                        response_text += "**Try:**\n"
                        response_text += "• 'export as CSV' for full dataset\n"
                        response_text += "• 'export where age > 25 as Excel'\n"
                        response_text += "• 'show first 10 rows' then 'export as JSON'"
                        action_result = {"export_error": str(e)}
        
        # If no action was taken, use AI chat response
        if not response_text:
            response_text = ai_svc.chat_response(
                dataset_id=dataset_id,
                user_message=request.message,
                conversation_history=request.conversation_history or []
            )
        
        return {
            "response": response_text,
            "model": "AI Assistant (via Groq)" if ai_svc.api_key else "Smart Pattern Matching",
            "action_executed": action_result is not None,
            "action_result": action_result
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"AI chat error: {str(e)}")


@router.post("/ai/dual-chat")
def dual_ai_chat(
    request: AIChatRequest,
    db: Session = Depends(get_db),
    ai_svc: AIService = Depends(get_ai_svc)
):
    """
    Dual AI Chat - runs TWO AI chats simultaneously:
    
    1. PRIMARY CHAT (visible to user): Returns a friendly explanation about the data,
       what was done, and shows relevant info in the frontend.
    
    2. BACKGROUND CHAT (hidden): Appends "return only the sql query dont want any explanation"
       to the user message, gets raw SQL, executes it on the child data in the DB,
       creates a version for every change.
    
    This enables the user to manage the database entirely through natural language chat.
    Every action creates a version. Restore works by rolling back versions.
    """
    from app.models.models import Dataset, DataRow
    from app.services.dynamic_tables import DynamicTableService
    from app.services.versioning import VersioningService
    import pandas as pd
    
    try:
        user_message = request.message
        dataset_id = request.dataset_id
        
        if not dataset_id:
            # No dataset - just return a conversational response
            response_text = ai_svc.chat_response(
                dataset_id=None,
                user_message=user_message,
                conversation_history=request.conversation_history or []
            )
            return {
                "response": response_text,
                "model": "AI Assistant (via Groq)" if ai_svc.api_key else "Smart Pattern Matching",
                "action_executed": False,
                "action_result": None,
                "sql_executed": None,
                "version_created": None
            }
        
        dataset = db.query(Dataset).filter(Dataset.id == dataset_id).first()
        if not dataset:
            raise HTTPException(status_code=404, detail="Dataset not found")
        
        # =====================================================
        # BACKGROUND CHAT: Generate and execute SQL silently
        # =====================================================
        sql_executed = None
        sql_query = None
        query_type = None
        sql_result = None
        version_created = None
        background_error = None
        rows_affected = 0
        child_synced = 0
        select_data = None
        
        try:
            dyn_svc = DynamicTableService(db)
            versioning_svc = VersioningService(db)
            
            # Step 1: Ensure dynamic table exists for the dataset
            table_result = ai_svc.ensure_dynamic_table(dataset_id)
            
            if table_result.get("success"):
                # Step 2: BACKGROUND CHAT - Send to AI with SQL-only instruction
                background_message = (
                    f"{user_message}\n\n"
                    "return only the sql query dont want any explanation"
                )
                
                # Get table info for context
                table_info = dyn_svc.get_table_info(dataset_id)
                table_name = table_info.get("table_name", "")
                column_mapping = table_info.get("column_mapping", {})
                columns_info = table_info.get("columns", [])
                
                # Build column context for the AI
                column_list = []
                for col_info in columns_info:
                    col_name = col_info.get("name", "")
                    col_type = col_info.get("type", "")
                    if not col_name.startswith("_"):
                        column_list.append(f'"{col_name}" ({col_type})')
                
                # Call LLM for SQL-only response
                sql_prompt = f"""You are an SQL expert. Generate ONLY the SQL query, no explanation.

Table: "{table_name}"
Columns: {", ".join(column_list)}

User request: {background_message}

Rules:
- Use double quotes for table and column names
- For SELECT: return relevant data
- For UPDATE/DELETE: include WHERE clause when specified
- For data cleaning operations (remove duplicates, fill nulls, etc.), generate appropriate SQL
- RETURN ONLY THE RAW SQL QUERY, NO EXPLANATION, NO MARKDOWN, NO CODE BLOCKS
"""
                
                messages = [
                    {"role": "system", "content": "You return only raw SQL queries. No explanations, no markdown, no code blocks. Just the SQL."},
                    {"role": "user", "content": sql_prompt}
                ]
                
                raw_sql_response = ai_svc._call_llm(messages, temperature=0.1, timeout=10)
                
                # Clean up the SQL response
                sql_query = raw_sql_response.strip()
                # Remove markdown code blocks if AI still adds them
                if sql_query.startswith("```"):
                    sql_query = sql_query.split("\n", 1)[-1] if "\n" in sql_query else sql_query[3:]
                if sql_query.endswith("```"):
                    sql_query = sql_query[:-3]
                sql_query = sql_query.strip().rstrip(";").strip()
                if sql_query.lower().startswith("sql"):
                    sql_query = sql_query[3:].strip()
                
                logger.info(f"🔧 Background SQL: {sql_query}")
                
                # Determine query type
                sql_lower = sql_query.lower().strip()
                if sql_lower.startswith("select"):
                    query_type = "SELECT"
                elif sql_lower.startswith("update"):
                    query_type = "UPDATE"
                elif sql_lower.startswith("delete"):
                    query_type = "DELETE"
                elif sql_lower.startswith("insert"):
                    query_type = "INSERT"
                else:
                    query_type = "UNKNOWN"
                
                # Step 3: Execute the SQL query
                allow_modifications = query_type in ["UPDATE", "DELETE", "INSERT"]
                exec_result = dyn_svc.execute_raw_sql(
                    dataset_id=dataset_id,
                    sql_query=sql_query,
                    allow_modifications=allow_modifications
                )
                
                if exec_result.get("success"):
                    sql_executed = sql_query
                    
                    if query_type == "SELECT":
                        select_data = exec_result.get("data", [])
                        rows_affected = len(select_data)
                    else:
                        rows_affected = exec_result.get("rows_affected", 0)
                        child_synced = exec_result.get("child_data_synced", 0)
                        
                        # Step 4: Create a version for every modification
                        if rows_affected > 0:
                            db.refresh(dataset)
                            version_desc = f"Chat: {user_message[:100]}"
                            version = versioning_svc.create_version(
                                dataset,
                                description=version_desc,
                                created_by="ai_chat"
                            )
                            version_created = {
                                "version_id": version.id,
                                "version_number": version.version_number,
                                "description": version_desc,
                                "row_count": version.row_count
                            }
                            logger.info(f"✅ Version {version.version_number} created: {version_desc}")
                else:
                    background_error = exec_result.get("error", "SQL execution failed")
                    logger.warning(f"⚠️ Background SQL failed: {background_error}")
            else:
                background_error = table_result.get("error", "Could not create dynamic table")
                
        except Exception as e:
            background_error = str(e)
            logger.error(f"⚠️ Background chat error: {e}", exc_info=True)
        
        # =====================================================
        # PRIMARY CHAT: Generate user-facing response
        # =====================================================
        
        # Build context about what happened in the background
        action_context = ""
        if sql_executed and query_type != "SELECT":
            action_context = f"\n\n[System context - the following SQL was executed in the background: {sql_executed}. Rows affected: {rows_affected}. Child data synced: {child_synced}. Version created: {version_created is not None}]"
        elif sql_executed and query_type == "SELECT" and select_data:
            action_context = f"\n\n[System context - query returned {len(select_data)} rows]"
        elif background_error:
            action_context = f"\n\n[System context - background SQL failed: {background_error}]"
        
        # Get available columns for context
        available_columns = []
        if dataset.schema_json and dataset.schema_json.get("columns"):
            available_columns = [col["name"] for col in dataset.schema_json["columns"]]
        
        primary_prompt = f"""You are a helpful AI data assistant. The user is working with a dataset.

Dataset: {dataset.name}
Columns: {", ".join(available_columns) if available_columns else "Unknown"}
Rows: {dataset.row_count}
{action_context}

User message: {user_message}

Respond in a user-friendly way:
- If data was modified, confirm what changed and the impact
- If data was queried, summarize the results
- If there was an error, explain what went wrong and suggest alternatives
- Always be clear about what happened to their data
- Use markdown for formatting (bold, bullet points, code blocks for data)
- Show numbers/counts when relevant
- If rows were returned from a SELECT query, mention you'll show the data below"""
        
        primary_messages = [
            {"role": "system", "content": "You are a helpful data assistant that explains data operations in user-friendly language."}
        ]
        
        # Add conversation history
        if request.conversation_history:
            for msg in request.conversation_history[-6:]:
                primary_messages.append(msg)
        
        primary_messages.append({"role": "user", "content": primary_prompt})
        
        primary_response = ai_svc._call_llm(primary_messages, temperature=0.7, timeout=12)
        
        # Build the final response text
        response_text = primary_response
        
        # If background SQL was a SELECT, append data as table
        if query_type == "SELECT" and select_data:
            response_text += f"\n\n**Query Results** ({len(select_data)} rows):\n\n"
            
            if select_data:
                # Build markdown table
                columns = list(select_data[0].keys())
                display_cols = [c for c in columns if not c.startswith("_")]
                
                if display_cols:
                    response_text += "| " + " | ".join(display_cols) + " |\n"
                    response_text += "|" + "|".join(["---" for _ in display_cols]) + "|\n"
                    
                    for row in select_data[:100]:
                        row_values = [str(row.get(col, ""))[:50] for col in display_cols]
                        response_text += "| " + " | ".join(row_values) + " |\n"
                    
                    if len(select_data) > 100:
                        response_text += f"\n*Showing first 100 of {len(select_data)} rows*\n"
            
            # Also add as JSON for copy capability
            response_text += f"\n\n```json\n{json.dumps(select_data[:50], indent=2)}\n```"
        
        # If modifications were made, add summary
        if query_type in ["UPDATE", "DELETE"] and sql_executed and rows_affected > 0:
            response_text += f"\n\n---\n**Execution Summary:**\n"
            response_text += f"• **SQL Executed:** `{sql_executed}`\n"
            response_text += f"• **Rows Affected:** {rows_affected}\n"
            response_text += f"• **Child Data Synced:** {child_synced} rows\n"
            if version_created:
                response_text += f"• **Version Created:** v{version_created['version_number']} - {version_created['description']}\n"
            response_text += f"\n💡 Your data has been updated! Changes are visible in the UI. You can restore to any previous version."
        
        # If background had an error, mention it
        if background_error and not sql_executed:
            response_text += f"\n\n⚠️ *Note: Could not execute the operation automatically. Error: {background_error}*"
        
        # Determine action result
        action_result = None
        action_executed = False
        
        if sql_executed:
            action_executed = True
            action_result = {
                "action": "sql_query" if query_type == "SELECT" else "sql_modification",
                "query_type": query_type,
                "sql_query": sql_executed,
                "rows_affected": rows_affected,
            }
            
            if query_type == "SELECT" and select_data:
                action_result["data"] = select_data
                action_result["row_count"] = len(select_data)
            
            if child_synced > 0:
                action_result["child_data_synced"] = child_synced
            
            if version_created:
                action_result["version_created"] = version_created
        
        return {
            "response": response_text,
            "model": "Dual AI Chat (via Groq)" if ai_svc.api_key else "Dual Chat (Pattern Matching)",
            "action_executed": action_executed,
            "action_result": action_result,
            "sql_executed": sql_executed,
            "version_created": version_created
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Dual chat error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Dual chat error: {str(e)}")


@router.post("/ai/generate-cleaning-query")
def generate_cleaning_query(
    request: CleaningQueryRequest,
    db: Session = Depends(get_db),
    ai_svc: AIService = Depends(get_ai_svc)
):
    """
    Generate data cleaning operations using AI.
    Example: "Remove duplicates based on email" or "Fill missing values in salary column"
    """
    try:
        cleaning_plan = ai_svc.generate_cleaning_query(
            dataset_id=request.dataset_id,
            user_request=request.request
        )
        return cleaning_plan
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Query generation error: {str(e)}")


@router.post("/ai/generate-export")
def generate_export_config(
    request: ExportRequest,
    db: Session = Depends(get_db),
    ai_svc: AIService = Depends(get_ai_svc)
):
    """
    Generate export configuration using AI.
    Example: "Export as Excel with only name and email columns" or "Export to JSON format"
    """
    try:
        export_config = ai_svc.generate_export_format(
            dataset_id=request.dataset_id,
            format_request=request.request
        )
        return export_config
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Export generation error: {str(e)}")


@router.post("/ai/generate-report")
def generate_report(
    request: ReportRequest,
    db: Session = Depends(get_db),
    ai_svc: AIService = Depends(get_ai_svc)
):
    """
    Generate data quality report using AI.
    Example: "Create a summary report" or "Generate detailed quality analysis"
    """
    try:
        report = ai_svc.generate_report(
            dataset_id=request.dataset_id,
            report_request=request.request
        )
        return report
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Report generation error: {str(e)}")


@router.get("/ai/suggest-manipulations/{dataset_id}")
def suggest_manipulations(
    dataset_id: str,
    db: Session = Depends(get_db),
    ai_svc: AIService = Depends(get_ai_svc)
):
    """
    Get AI suggestions for data manipulations to improve quality.
    Returns actionable recommendations based on dataset analysis.
    """
    try:
        suggestions = ai_svc.suggest_data_manipulations(dataset_id)
        return suggestions
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Suggestion error: {str(e)}")


@router.post("/ai/execute-cleaning")
def execute_cleaning_operations(
    request: ExecuteCleaningRequest,
    db: Session = Depends(get_db)
):
    """
    Execute AI-generated cleaning operations on a dataset.
    This actually applies the cleaning operations to modify the data.
    
    Example operations:
    [
        {"type": "remove_duplicates", "columns": ["email", "name"]},
        {"type": "fill_missing", "column": "salary", "parameters": {"method": "mean"}}
    ]
    """
    from app.models.models import Dataset, DataRow
    from app.services.cleaning import DataCleaningEngine
    import pandas as pd
    
    try:
        dataset = db.query(Dataset).filter(Dataset.id == request.dataset_id).first()
        if not dataset:
            raise HTTPException(status_code=404, detail="Dataset not found")
        
        # Get all data rows
        rows = db.query(DataRow).filter(DataRow.dataset_id == request.dataset_id).all()
        if not rows:
            raise HTTPException(status_code=400, detail="No data to clean")
        
        # Convert to DataFrame
        data = [row.data for row in rows if row.data]
        df = pd.DataFrame(data)
        
        initial_rows = len(df)
        operations_applied = []
        
        # Execute each operation
        for op in request.operations:
            op_type = op.get("type")
            
            try:
                if op_type == "remove_duplicates":
                    columns = op.get("columns", [])
                    if columns:
                        before = len(df)
                        df = df.drop_duplicates(subset=columns, keep='first')
                        after = len(df)
                        operations_applied.append(f"Removed {before - after} duplicates based on {', '.join(columns)}")
                    else:
                        before = len(df)
                        df = df.drop_duplicates(keep='first')
                        after = len(df)
                        operations_applied.append(f"Removed {before - after} exact duplicates")
                
                elif op_type == "fill_missing":
                    column = op.get("column")
                    params = op.get("parameters", {})
                    method = params.get("method", "drop")
                    
                    if column and column in df.columns:
                        null_count = df[column].isna().sum()
                        
                        if method == "mean":
                            df[column] = df[column].fillna(df[column].mean())
                        elif method == "median":
                            df[column] = df[column].fillna(df[column].median())
                        elif method == "ffill":
                            df[column] = df[column].fillna(method='ffill')
                        elif method == "bfill":
                            df[column] = df[column].fillna(method='bfill')
                        elif method == "constant":
                            fill_value = params.get("value", 0)
                            df[column] = df[column].fillna(fill_value)
                        
                        operations_applied.append(f"Filled {null_count} missing values in {column} using {method}")
                
                elif op_type == "remove_rows":
                    columns = op.get("columns", [])
                    before = len(df)
                    
                    if columns:
                        df = df.dropna(subset=columns)
                    else:
                        df = df.dropna()
                    
                    after = len(df)
                    operations_applied.append(f"Removed {before - after} rows with missing values")
                
                elif op_type == "remove_outliers":
                    column = op.get("column")
                    params = op.get("parameters", {})
                    method = params.get("method", "iqr")
                    
                    if column and column in df.columns and pd.api.types.is_numeric_dtype(df[column]):
                        before = len(df)
                        
                        if method == "iqr":
                            Q1 = df[column].quantile(0.25)
                            Q3 = df[column].quantile(0.75)
                            IQR = Q3 - Q1
                            threshold = params.get("threshold", 1.5)
                            df = df[~((df[column] < (Q1 - threshold * IQR)) | (df[column] > (Q3 + threshold * IQR)))]
                        
                        after = len(df)
                        operations_applied.append(f"Removed {before - after} outliers from{column}")
                
                elif op_type == "transform_column":
                    column = op.get("column")
                    params = op.get("parameters", {})
                    transformation = params.get("transformation", "strip")
                    
                    if column and column in df.columns:
                        if transformation == "lowercase":
                            df[column] = df[column].astype(str).str.lower()
                        elif transformation == "uppercase":
                            df[column] = df[column].astype(str).str.upper()
                        elif transformation == "titlecase":
                            df[column] = df[column].astype(str).str.title()
                        elif transformation == "strip":
                            df[column] = df[column].astype(str).str.strip()
                        
                        operations_applied.append(f"Transformed {column} to {transformation}")
            
            except Exception as e:
                operations_applied.append(f"Failed to apply {op_type}: {str(e)}")
        
        # Update database with clean data
        # Delete old rows
        db.query(DataRow).filter(DataRow.dataset_id == request.dataset_id).delete()
        
        # Insert cleaned rows
        for idx, row in df.iterrows():
            row_dict = {}
            for col in df.columns:
                val = row[col]
                if pd.isna(val):
                    row_dict[str(col)] = None
                elif hasattr(val, 'item'):
                    row_dict[str(col)] = val.item()
                else:
                    row_dict[str(col)] = val
            
            # Set both parent_data and data (child) when adding new rows
            dr = DataRow(dataset_id=request.dataset_id, row_index=int(idx), parent_data=row_dict, data=row_dict.copy())
            db.add(dr)
        
        # Update dataset metadata
        dataset.row_count = len(df)
        db.commit()
        
        final_rows = len(df)
        
        return {
            "success": True,
            "initial_rows": initial_rows,
            "final_rows": final_rows,
            "rows_removed": initial_rows - final_rows,
            "operations_applied": operations_applied,
            "message": f"Successfully cleaned dataset. {initial_rows - final_rows} rows removed."
        }
    
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Cleaning execution error: {str(e)}")


class SQLQueryRequest(BaseModel):
    """Request to generate SQL-like query"""
    dataset_id: str
    request: str


class ExecuteSQLRequest(BaseModel):
    """Request to execute SQL operations"""
    dataset_id: str
    operations: List[Dict[str, Any]]


@router.post("/ai/generate-sql-query")
def generate_sql_query(
    request: SQLQueryRequest,
    db: Session = Depends(get_db),
    ai_svc: AIService = Depends(get_ai_svc)
):
    """
    Generate SQL-like query operations for UPDATE, SET, DELETE operations.
    
    Examples:
    - "Update status to 'active' where age > 18"
    - "Set salary to 50000 for all developers"
    - "Delete rows where email is null"
    - "Update department to 'Sales' where name contains 'John'"
    
    Returns JSON with operations that can be executed.
    """
    try:
        sql_query = ai_svc.generate_sql_query(
            dataset_id=request.dataset_id,
            user_request=request.request
        )
        return sql_query
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"SQL generation error: {str(e)}")


@router.post("/ai/execute-sql")
def execute_sql_operations(
    request: ExecuteSQLRequest,
    db: Session = Depends(get_db),
    ai_svc: AIService = Depends(get_ai_svc)
):
    """
    Execute SQL-like operations on a dataset.
    Supports UPDATE, DELETE, and SET operations with conditions.
    
    This will:
    1. Apply the operations to the dataset
    2. Track parent (original) and child (modified) data
    3. Create a version snapshot
    4. Return execution statistics
    
    Example operations:
    [
        {
            "action": "update",
            "column": "status",
            "value": "active",
            "condition": {
                "column": "age",
                "operator": ">",
                "value": "18"
            }
        }
    ]
    """
    try:
        result = ai_svc.execute_sql_operations(
            dataset_id=request.dataset_id,
            operations=request.operations
        )
        
        if not result.get("success"):
            raise HTTPException(status_code=400, detail=result.get("error", "Execution failed"))
        
        return result
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"SQL execution error: {str(e)}")


@router.get("/download/{file_id}/{filename}")
def download_export_file(file_id: str, filename: str):
    """
    Download an AI-generated export file.
    Files are temporarily stored and can be downloaded once.
    """
    try:
        # Construct file path
        exports_dir = 'temp_exports'
        filepath = os.path.join(exports_dir, filename)
        
        # Check if file exists
        if not os.path.exists(filepath):
            raise HTTPException(status_code=404, detail="Export file not found or expired")
        
        # Determine media type based on extension
        ext = filename.split('.')[-1].lower()
        media_types = {
            'csv': 'text/csv',
            'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            'json': 'application/json',
            'parquet': 'application/octet-stream',
            'sql': 'text/plain',
            'html': 'text/html',
            'md': 'text/markdown'
        }
        media_type = media_types.get(ext, 'application/octet-stream')
        
        logger.info(f"Serving export file: {filename} ({media_type})")
        
        # Return file
        return FileResponse(
            path=filepath,
            media_type=media_type,
            filename=filename,
            headers={
                "Content-Disposition": f"attachment; filename={filename}"
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Download error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Download error: {str(e)}")


# ===========================
# ADVANCED SQL OPERATIONS
# ===========================

class DynamicTableRequest(BaseModel):
    """Request to create dynamic table"""
    dataset_id: str
    force_recreate: bool = False


class AdvancedQueryRequest(BaseModel):
    """Request for advanced SQL operations"""
    dataset_id: str
    query: str


@router.post("/ai/create-dynamic-table")
def create_dynamic_table(
    request: DynamicTableRequest,
    db: Session = Depends(get_db)
):
    """
    Create a real database table from dataset for advanced SQL operations.
    Enables aggregations, JOINs, window functions, etc.
    """
    from app.services.dynamic_tables import DynamicTableService
    
    dyn_svc = DynamicTableService(db)
    result = dyn_svc.create_table_for_dataset(
        request.dataset_id,
        force_recreate=request.force_recreate
    )
    
    if result.get("success"):
        return {
            "success": True,
            "message": "Dynamic table created successfully",
            "table_name": result.get("table_name"),
            "columns": result.get("columns"),
            "rows": result.get("rows_inserted"),
            "info": "You can now use advanced SQL operations like aggregations, GROUP BY, window functions, etc."
        }
    else:
        raise HTTPException(status_code=500, detail=result.get("error", "Failed to create table"))


@router.post("/ai/advanced-query")
def execute_advanced_query(
    request: AdvancedQueryRequest,
    db: Session = Depends(get_db),
    ai_svc: AIService = Depends(get_ai_svc)
):
    """
    Execute advanced SQL queries: aggregations, window functions, calculated columns.
    Examples:
    - "show average salary by department"
    - "count employees per city"
    - "rank employees by salary"
    - "add column total = price * quantity"
    """
    try:
        result = ai_svc.execute_advanced_query(request.dataset_id, request.query)
        
        if not result.get("success"):
            raise HTTPException(status_code=400, detail=result.get("error", "Query failed"))
        
        query_type = result.get("query_type")
        
        if query_type == "aggregation":
            return {
                "success": True,
                "query_type": "aggregation",
                "sql_query": result.get("sql_query"),
                "data": result.get("data"),
                "aggregation": result.get("aggregation"),
                "group_by": result.get("group_by"),
                "message": f"Executed {result.get('aggregation')} aggregation"
            }
        
        elif query_type == "window_function":
            return {
                "success": True,
                "query_type": "window_function",
                "sql_query": result.get("sql_query"),
                "data": result.get("data"),
                "window_function": result.get("window_function"),
                "message": f"Applied {result.get('window_function')} window function"
            }
        
        elif query_type == "calculated_column":
            return {
                "success": True,
                "query_type": "calculated_column",
                "new_column": result.get("new_column"),
                "expression": result.get("expression"),
                "rows_affected": result.get("rows_affected"),
                "preview": result.get("preview"),
                "message": f"Added calculated column: {result.get('new_column')}"
            }
        
        else:
            return result
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Advanced query error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/ai/table-info/{dataset_id}")
def get_table_info(
    dataset_id: str,
    db: Session = Depends(get_db)
):
    """Get information about dataset's dynamic table"""
    from app.services.dynamic_tables import DynamicTableService
    
    dyn_svc = DynamicTableService(db)
    info = dyn_svc.get_table_info(dataset_id)
    
    if info.get("error"):
        return {
            "has_table": False,
            "message": info.get("error"),
            "suggestion": "Create a dynamic table first using POST /ai/create-dynamic-table"
        }
    
    return info


@router.post("/ai/sync-table/{dataset_id}")
def sync_dynamic_table(
    dataset_id: str,
    db: Session = Depends(get_db)
):
    """
    Sync dynamic table with current dataset data.
    Use this after making changes to dataset through cleaning operations.
    """
    from app.services.dynamic_tables import DynamicTableService
    
    dyn_svc = DynamicTableService(db)
    result = dyn_svc.sync_table_with_datarows(dataset_id)
    
    if result.get("success"):
        return {
            "success": True,
            "message": "Table synced successfully",
            "table_name": result.get("table_name"),
            "rows_synced": result.get("rows_synced")
        }
    else:
        raise HTTPException(status_code=500, detail=result.get("error", "Sync failed"))
