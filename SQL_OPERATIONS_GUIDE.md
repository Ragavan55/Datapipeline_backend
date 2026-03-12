# SQL Operations with AI Chat - Complete Guide

## Overview

The AI Chat now supports SQL-like operations (UPDATE, SET, DELETE) with WHERE conditions! You can use natural language to generate and execute database operations that:

1. ✅ Generate SQL-like queries from natural language
2. ✅ Execute operations on your dataset
3. ✅ Track parent (original) and child (modified) data automatically
4. ✅ Create version snapshots for rollback
5. ✅ Update UI automatically via query invalidation

## Features

### Supported Operations

#### 1. UPDATE/SET Operations
Update column values with optional WHERE conditions.

**Examples:**
```
"Update status to 'active' where age > 18"
"Set salary to 50000 where department = sales"
"Update priority to 'high' where title contains 'urgent'"
"Set is_verified to true"
```

#### 2. DELETE Operations
Remove rows based on conditions.

**Examples:**
```
"Delete rows where email is null"
"Remove entries where age < 18"
"Delete rows where status = 'inactive'"
```

#### 3. WHERE Conditions
Support for various comparison operators:

- **Equality:** `=`, `==`
- **Inequality:** `!=`, `<>`
- **Comparison:** `>`, `<`, `>=`, `<=`
- **Null checks:** `is null`, `is not null`
- **String matching:** `contains`

**Examples:**
```
where age > 18
where status = 'active'
where email is null
where name contains 'John'
where salary >= 50000
```

## How to Use

### Method 1: Direct Chat (Recommended)

Simply chat with the AI assistant and it will automatically detect and execute SQL operations:

```python
import requests

response = requests.post(
    "http://localhost:8000/chat/ai/chat",
    headers={"Content-Type": "application/json", "X-API-Key": "dev-api-key-12345"},
    json={
        "message": "Update status to 'active' where age > 18",
        "dataset_id": "your-dataset-id",
        "conversation_history": []
    }
)

print(response.json())
```

**Response:**
```json
{
  "response": "✅ SQL Operations Executed!\n\n**SQL Equivalent:** `UPDATE dataset SET status = 'active' WHERE age > 18`\n\n**Operations:**\n• Updated 45 rows: set status = active\n\n**Impact:**\n• Rows affected: 45\n• Initial rows: 100\n• Final rows: 100",
  "model": "Meta LLaMA 3 70B (via Groq)",
  "action_executed": true,
  "action_result": {
    "success": true,
    "initial_rows": 100,
    "final_rows": 100,
    "rows_affected": 45,
    "operations": ["Updated 45 rows: set status = active"],
    "changes": {
      "rows_added": 0,
      "rows_deleted": 0,
      "rows_updated": 45
    }
  }
}
```

### Method 2: Generate SQL (Preview Only)

Generate SQL operations without executing them:

```python
response = requests.post(
    "http://localhost:8000/chat/ai/generate-sql-query",
    headers=headers,
    json={
        "dataset_id": "your-dataset-id",
        "request": "Update department to 'Engineering' where name contains 'Dev'"
    }
)

print(response.json())
```

**Response:**
```json
{
  "operation_type": "UPDATE",
  "operations": [
    {
      "action": "update",
      "column": "department",
      "value": "Engineering",
      "condition": {
        "column": "name",
        "operator": "contains",
        "value": "Dev"
      },
      "description": "Set department to Engineering where name contains Dev"
    }
  ],
  "sql_equivalent": "UPDATE dataset SET department = 'Engineering' WHERE name contains 'Dev'",
  "estimated_affected_rows": "unknown"
}
```

### Method 3: Execute Operations Directly

Execute pre-defined operations:

```python
response = requests.post(
    "http://localhost:8000/chat/ai/execute-sql",
    headers=headers,
    json={
        "dataset_id": "your-dataset-id",
        "operations": [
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
    }
)
```

## Data Tracking

### Parent vs Child Data

Each DataRow tracks two versions of data:

- **parent_data**: Original/baseline data (preserved)
- **data**: Current/modified data (child)

When you execute SQL operations:
1. Operations are applied to the `data` (child) field
2. The `parent_data` remains unchanged for rollback
3. A version snapshot is created automatically

### Version Control

Every SQL operation creates a version snapshot that includes:
- Timestamp
- Description of operations
- Full data snapshot for rollback

You can restore previous versions from the UI or API.

## UI Integration

### Automatic Updates

After SQL operations, the UI automatically refreshes:

```typescript
// Frontend automatically invalidates these queries
queryClient.invalidateQueries({ queryKey: ['datasets'] })
queryClient.invalidateQueries({ queryKey: ['dataset-rows', datasetId] })
queryClient.invalidateQueries({ queryKey: ['dataset-profile', datasetId] })
queryClient.invalidateQueries({ queryKey: ['dataset-versions', datasetId] })
```

This ensures:
- ✅ Dataset list shows updated row counts
- ✅ Data preview table refreshes
- ✅ Profile statistics update
- ✅ Version history updates

## Examples

### Example 1: Update User Status

**Request:**
```
"Update status to 'premium' where subscription_date is not null"
```

**Result:**
- Updates `status` column to 'premium' for all rows with a subscription_date
- Tracks changes in child data
- Creates version snapshot
- UI updates automatically

### Example 2: Clean Invalid Data

**Request:**
```
"Delete rows where email is null"
```

**Result:**
- Removes all rows without email addresses
- Updates row count
- Creates version for rollback
- UI reflects new row count

### Example 3: Bulk Update Salaries

**Request:**
```
"Set salary to 60000 where department = 'Engineering' and experience > 5"
```

**Result:**
- Updates salaries for experienced engineers
- Both conditions must match (AND logic)
- Version snapshot created
- UI shows updated values

### Example 4: Standardize Data

**Request:**
```
"Update country to 'USA' where country contains 'United States'"
```

**Result:**
- Standardizes country names
- Uses string matching
- Preserves original in parent_data
- UI updates immediately

## Testing

Run the test suite to verify all functionality:

```bash
# Start backend server
uvicorn app.main:app --reload

# In another terminal, run tests
python test_sql_operations.py
```

The test suite covers:
1. ✅ UPDATE operations via chat
2. ✅ SET operations via chat
3. ✅ DELETE operations via chat
4. ✅ SQL query generation
5. ✅ Direct SQL execution
6. ✅ Complex WHERE conditions
7. ✅ String matching
8. ✅ Backward compatibility with standard cleaning

## API Endpoints

### Chat Interface (Recommended)
```
POST /chat/ai/chat
```
Automatically detects and executes SQL operations.

### Generate SQL Query
```
POST /chat/ai/generate-sql-query
```
Generate SQL operations without executing (preview).

### Execute SQL
```
POST /chat/ai/execute-sql
```
Execute pre-defined SQL operations.

## Error Handling

The system handles errors gracefully:

1. **Invalid columns** → Skips operation with warning
2. **Invalid conditions** → Returns error message
3. **Type mismatches** → Attempts type conversion
4. **Execution failures** → Rolls back transaction

## Best Practices

1. **Test with small datasets first** - Try operations on a copy
2. **Use specific WHERE conditions** - Avoid updating all rows accidentally
3. **Check version history** - Review snapshots before major changes
4. **Use the chat interface** - It handles detection and execution automatically
5. **Review generated SQL** - Understand what will be executed

## Advanced Usage

### Combining with Standard Cleaning

SQL operations work alongside standard cleaning:

```
"Remove duplicates based on email, then update status to 'active' where verified = true"
```

The system:
1. Detects both operation types
2. Executes in order
3. Creates version after each step
4. Updates UI once at the end

### Conditional Logic

Build complex conditions:

```python
# Multiple conditions (parsed as AND)
"Update priority to 'high' where age >= 30 and department = 'Sales'"

# String matching
"Delete rows where name contains 'test'"

# Null handling
"Set default_value to 0 where current_value is null"
```

## Troubleshooting

### Operation Not Detected

**Problem:** Chat doesn't recognize your SQL operation

**Solution:**
- Use keywords: update, set, delete, where
- Be explicit: "Update column_name to value where condition"
- Check column names match your dataset

### No Rows Affected

**Problem:** Operation executes but affects 0 rows

**Solution:**
- Verify WHERE condition matches data
- Check data types (strings need quotes in values)
- Use generate-sql-query to preview the operation

### UI Not Updating

**Problem:** Data changed but UI doesn't refresh

**Solution:**
- Check browser console for errors
- Verify query keys match in ActionableChat.tsx
- Try manual refresh (F5)
- Check if react-query cache needs clearing

## Future Enhancements

Planned features:
- [ ] Support for AND/OR in WHERE clauses
- [ ] CASE/WHEN conditional updates
- [ ] Batch operations
- [ ] Transaction rollback UI
- [ ] SQL history/audit log
- [ ] Performance optimization for large datasets

## Support

For issues or questions:
1. Check logs: `app/logs/` directory
2. Review error messages in API response
3. Test with `test_sql_operations.py`
4. Check version history for rollback option

## Summary

The SQL operations feature provides:

✅ Natural language → SQL generation
✅ Safe execution with validation
✅ Parent/child data tracking
✅ Automatic versioning
✅ UI synchronization
✅ Error handling & rollback
✅ Backward compatibility

**Try it now in the chat:**
```
"Update status to 'active' where age > 18"
```

Enjoy! 🚀
