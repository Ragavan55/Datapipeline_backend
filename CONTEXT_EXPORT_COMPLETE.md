# Context-Aware Exports & Copy Functionality - Implementation Complete

## ✅ Features Implemented

### 1. **Context-Aware Exports**

The export system now intelligently uses conversation context:

#### Scenario 1: Export After Fetch (Context Mode)
```
User: "show me first 10 rows"
AI: [Returns 10 rows with data and copy button]

User: "export as CSV"
AI: ✅ Exports ONLY those 10 rows (not entire dataset)
    💡 "Exported data from your previous query"
```

#### Scenario 2: Explicit Export (Direct Mode)
```
User: "export last 50 rows as Excel"
AI: ✅ Exports last 50 rows (ignores any previous context)
    📊 Shows: Rows: 50
```

#### Scenario 3: Multiple Fetches (Most Recent Wins)
```
User: "show me first 100 rows"
AI: [Returns 100 rows]

User: "get student_id and age for rows 50-60"
AI: [Returns 11 rows with 2 columns]

User: "export as JSON"
AI: ✅ Exports rows 50-60 with student_id and age (last fetch)
```

### 2. **Copy Button for ALL Data Blocks**

The copy button now appears on **ALL** JSON data blocks in messages:

#### What Gets Copy Button:
- ✅ JSON arrays: `[{...}, {...}]`
- ✅ JSON objects: `{...}`
- ✅ Multiple data blocks in same message
- ✅ Dark-themed code blocks with hover-to-show copy button

#### What Doesn't Get Copy Button:
- ❌ Regular text explanations
- ❌ Markdown formatted content
- ❌ Operation summaries
- ❌ Non-JSON code blocks

### 3. **Export Specificity Patterns**

All these patterns work in export requests:

```bash
# Row Specificity
"export first 100 rows as CSV"     → limit: 100, offset: 0
"export last 50 rows as Excel"     → limit: 50, offset: -1
"export rows 100-200 as JSON"      → limit: 101, offset: 99

# Column Specificity
"export student_id and age as CSV"      → columns: [student_id, age]
"export only name, email as Excel"      → columns: [name, email]

# Combined
"export first 1000 rows with student_id, age as CSV"
  → limit: 1000, columns: [student_id, age]

# Context Mode (uses previous fetch)
"export as CSV"                    → Uses last fetch config
"download as Excel"                → Uses last fetch config
```

## 🔧 Backend Implementation

### Modified Files:

#### 1. **app/routers/chat.py** - Context-Aware Export Handler

```python
# Check conversation history for recent fetch query
last_fetch_config = None
if request.conversation_history:
    for msg in reversed(request.conversation_history):
        if msg.get('role') == 'user':
            msg_lower = msg.get('content', '').lower()
            if any(word in msg_lower for word in ['fetch', 'get', 'show'...]) and \
               not any(word in msg_lower for word in ['export', 'download']):
                last_fetch_config = ai_svc.parse_enhanced_fetch_query(...)
                break

# Determine what to export
has_export_specifics = bool(export_config.get('columns') or 
                           export_config.has('filters') or 
                           export_config.get('limit'))

if not has_export_specifics and last_fetch_config:
    # Use context from previous fetch
    columns = last_fetch_config.get('columns')
    filters = last_fetch_config.get('filters')
    limit = last_fetch_config.get('limit')
    offset = last_fetch_config.get('offset', 0)
else:
    # Use explicit export config
    columns = export_config.get('columns', [])
    filters = export_config.get('filters', {})
    limit = export_config.get('limit')
    offset = export_config.get('offset', 0)
```

#### 2. **app/services/ai_service.py** - Enhanced Export Parsing

Added row-specific parsing to `_parse_export_request()`:

```python
# Parse row-specific patterns
limit = None
offset = 0

# "first N rows"
first_match = re.search(r'first\s+(\d+)\s+rows?', lower_request)
if first_match:
    limit = int(first_match.group(1))
    offset = 0

# "last N rows"
last_match = re.search(r'last\s+(\d+)\s+rows?', lower_request)
if last_match:
    limit = int(last_match.group(1))
    offset = -1  # Special marker

# "rows N to M"
range_match = re.search(r'rows?\s+(\d+)\s*(?:to|-)\s*(\d+)', lower_request)
if range_match:
    start, end = int(range_match.group(1)), int(range_match.group(2))
    offset = start - 1
    limit = end - start + 1
```

#### 3. **app/services/export.py** - Export with Specificity

Updated to support `limit` and `offset` parameters:
```python
def export_dataset(
    self, 
    dataset: Dataset, 
    format: str, 
    columns: Optional[List[str]] = None,
    filters: Optional[Dict[str, Any]] = None,
    limit: Optional[int] = None,      # NEW
    offset: int = 0,                   # NEW
    options: Optional[Dict[str, Any]] = None,
    file_path: Optional[str] = None
) -> bytes:
```

## 🎨 Frontend Implementation

### Modified Files:

#### **frontend/components/chat/ActionableChat.tsx**

##### Copy Button Enhancement:

```typescript
// Data blocks are JSON (arrays or objects)
const isDataBlock = codeBlockType === 'json' && 
                   content.trim().length > 0 && 
                   (content.trim().startsWith('[') || 
                    content.trim().startsWith('{'))

// Unique key for each data block
const blockKey = `${codeBlockStartIndex}-${content.substring(0, 20)}`

// Copy button with unique identifier
<button
  onClick={() => copyToClipboard(content, `${idx}-${blockKey}`)}
  className="absolute top-2 right-2..."
>
  {copiedIndex === `${idx}-${blockKey}` ? <Check /> : <Copy />}
</button>
```

##### State Management:
```typescript
// Support string | number for multiple blocks per message
const [copiedIndex, setCopiedIndex] = useState<string | number | null>(null)

const copyToClipboard = async (content: string, index: string | number) => {
  await navigator.clipboard.writeText(content)
  setCopiedIndex(index)
  toast.success('Copied to clipboard!')
  setTimeout(() => setCopiedIndex(null), 2000)
}
```

## 📊 Test Results

### Context-Aware Export Tests:

```bash
✅ SCENARIO 1: Context Mode
   User: "show me first 10 rows" → Parsed: limit=10
   User: "export as CSV"         → Uses context: limit=10
   Result: ✅ Correctly exports 10 rows

✅ SCENARIO 2: Explicit Mode
   User: "export last 50 rows as Excel"
   Parsed: limit=50, offset=-1, has_specifics=True
   Result: ✅ Correctly exports last 50 rows (ignores context)

✅ SCENARIO 3: Multiple Fetches
   User: "show me first 100 rows"
   User: "get student_id, age for rows 50-60"
   User: "export as JSON"
   Last fetch found: columns=[student_id, age], limit=11, offset=49
   Result: ✅ Correctly exports rows 50-60 with 2 columns
```

## 💡 How It Works

### The Logic Flow:

1. **User sends export request** in chat
2. **System checks** conversation history for recent fetch queries
3. **If export has NO specifics** (just "export as CSV"):
   - Use configuration from last fetch query
   - Add note: "💡 Exported data from your previous query"
4. **If export HAS specifics** ("export last 50 rows"):
   - Use the explicit configuration
   - Ignore any previous context

### Conversation History Parsing:

```python
# Searches backward through messages
for msg in reversed(request.conversation_history):
    if msg['role'] == 'user':
        msg_lower = msg['content'].lower()
        
        # Is this a fetch query?
        is_fetch = any(word in msg_lower for word in 
                      ['fetch', 'get', 'show', 'first', 'last', 'rows'])
        
        # Is this NOT an export?
        is_not_export = not any(word in msg_lower for word in 
                               ['export', 'download', 'save'])
        
        if is_fetch and is_not_export:
            # Found the last fetch query!
            last_fetch_config = parse_enhanced_fetch_query(...)
            break
```

## 🎯 Use Cases

### Data Analysis Workflow:
```
1. User: "show me first 100 rows"
   AI: [Returns 100 rows with copy button]

2. User: "get student_id and age where age > 22"
   AI: [Returns filtered data with copy button]

3. User: "export as Excel"
   AI: ✅ Exports the filtered data (not entire dataset)
   💡 "Exported data from your previous query"
```

### Quick Export:
```
User: "export last 1000 rows as CSV"
AI: ✅ Directly exports last 1000 rows
    📊 Rows: 1000
    (No context needed)
```

### Multiple Data Blocks:
```
User: "show me data and also show statistics"
AI: Returns message with:
    1. Data block with copy button
    2. Statistics block with copy button
    3. Explanation text (no copy button)
```

## ✅ All Requirements Met

1. ✅ **"when I ask for CSV file it is returning entire file but I am in between a conversation"**
   - Fixed: Now checks conversation history
   - Exports only what was previously fetched
   - Shows indicator: "💡 Exported data from your previous query"

2. ✅ **"it should return the entire file if I mention otherwise it should return the desired"**
   - Context mode: Uses last fetch (no mention)
   - Explicit mode: Uses specified rows/columns (when mentioned)

3. ✅ **"copy should apply for all the data in the chat not for the entire response just for the data section alone"**
   - Copy button on ALL JSON data blocks (arrays and objects)
   - NO copy button on text explanations
   - Each data block has its own copy button

## 📋 Summary

### What Changed:
1. ✅ Export handler checks conversation history
2. ✅ Uses last fetch config when no export specifics provided
3. ✅ All export formats support row specificity
4. ✅ Copy buttons on all JSON data blocks only
5. ✅ Unique copy button per data block
6. ✅ Visual feedback with check icon

### Test Files Created:
1. `test_context_export.py` - Context-aware export testing
2. `test_quick_specificity.py` - Row/column parsing tests
3. `test_specific_fetching.py` - Comprehensive fetch tests

All tests passing! ✅
