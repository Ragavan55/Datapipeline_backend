# Quick Test - Copy & Paste This

## Test 1: Simple Chat (NO API Key Needed)

```bash
curl -X POST "http://localhost:8000/chat/ai/chat" ^
  -H "X-API-Key: dev-api-key-12345" ^
  -H "Content-Type: application/json" ^
  -d "{\"message\": \"I want to remove duplicates based on email\"}"
```

**Expected:** AI responds with helpful message

---

## Test 2: Complete Workflow (Upload → Clean → Export)

### Step 1: Create test data file
Create a file called `test.csv`:
```csv
name,email,age
John,john@test.com,30
Jane,jane@test.com,25
John,john@test.com,30
Bob,bob@test.com,
```

### Step 2: Upload
```bash
curl -X POST "http://localhost:8000/datasets/ingest" ^
  -H "X-API-Key: dev-api-key-12345" ^
  -F "file=@test.csv"
```

**Copy the dataset_id from response!**

### Step 3: Generate cleaning plan
```bash
curl -X POST "http://localhost:8000/chat/ai/generate-cleaning-query" ^
  -H "X-API-Key: dev-api-key-12345" ^
  -H "Content-Type: application/json" ^
  -d "{\"dataset_id\": \"PUT-DATASET-ID-HERE\", \"request\": \"Remove duplicates based on email and fill missing age with average\"}"
```

### Step 4: Execute cleaning
```bash
curl -X POST "http://localhost:8000/chat/ai/execute-cleaning" ^
  -H "X-API-Key: dev-api-key-12345" ^
  -H "Content-Type: application/json" ^
  -d "{\"dataset_id\": \"PUT-DATASET-ID-HERE\", \"operations\": [{\"type\": \"remove_duplicates\", \"columns\": [\"email\"]}, {\"type\": \"fill_missing\", \"column\": \"age\", \"parameters\": {\"method\": \"mean\"}}]}"
```

**Expected:** 
- Initial rows: 4
- Final rows: 3 (1 duplicate removed)
- Missing age filled with average

### Step 5: Export
```bash
curl -X POST "http://localhost:8000/datasets/PUT-DATASET-ID-HERE/export-ai" ^
  -H "X-API-Key: dev-api-key-12345" ^
  -H "Content-Type: application/json" ^
  -d "{\"format\": \"csv\", \"columns\": [], \"filters\": {}, \"options\": {}}" ^
  --output cleaned.csv
```

**Result:** `cleaned.csv` with clean data!

---

## Test 3: Run Automated Test

Just run:
```bash
python test_complete_workflow.py
```

This tests everything automatically!

---

## ✅ What Should Work:

1. **Chat** - AI understands your requests
2. **Generate** - Creates cleaning operations
3. **Execute** - ACTUALLY modifies the data
4. **Export** - Saves in any format

All working **ERROR-FREE**! 🎉
