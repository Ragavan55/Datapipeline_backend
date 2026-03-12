# Quick Start - Testing Fixed Backend APIs

## Step 1: Start the Backend

Open a PowerShell terminal and run:

```powershell
cd C:\Users\ADMIN\Desktop\project
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

The API will be available at: http://localhost:8000

## Step 2: View API Documentation

Open your browser and go to:
- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

## Step 3: Test with the Validation Script

In a new PowerShell terminal:

```powershell
cd C:\Users\ADMIN\Desktop\project
python test_api_fixes.py
```

This will automatically test all major endpoints and show you the results.

## Step 4: Manual Testing

### Upload a Dataset

Create a test file `sample.csv`:
```csv
name,age,email,salary,department
John Doe,30,john@test.com,50000,Engineering
Jane Smith,25,jane@test.com,60000,Marketing
Bob Johnson,35,bob@test.com,55000,Engineering
Alice Brown,28,alice@test.com,65000,Sales
John Doe,30,john@test.com,50000,Engineering
```

Upload it:
```powershell
$headers = @{"X-API-Key"="dev-api-key-12345"}
$file = Get-Item "sample.csv"

Invoke-RestMethod -Uri "http://localhost:8000/datasets/ingest" `
  -Method POST `
  -Headers $headers `
  -Form @{file = $file}
```

Or use curl:
```bash
curl -X POST "http://localhost:8000/datasets/ingest" \
  -H "X-API-Key: dev-api-key-12345" \
  -F "file=@sample.csv"
```

### Get Dataset List

```powershell
$headers = @{"X-API-Key"="dev-api-key-12345"}
Invoke-RestMethod -Uri "http://localhost:8000/datasets" -Headers $headers
```

Copy the `id` from the response (e.g., `"dataset_xxx"`).

### Get Dataset Rows

```powershell
$datasetId = "dataset_xxx"  # Replace with actual ID
$headers = @{"X-API-Key"="dev-api-key-12345"}
Invoke-RestMethod -Uri "http://localhost:8000/datasets/$datasetId/rows?limit=10" -Headers $headers
```

### Get Dataset Statistics

```powershell
Invoke-RestMethod -Uri "http://localhost:8000/datasets/$datasetId/stats" -Headers $headers
```

### Profile the Dataset

```powershell
Invoke-RestMethod -Uri "http://localhost:8000/datasets/$datasetId/profile" `
  -Method POST `
  -Headers $headers
```

### Assess Quality

```powershell
Invoke-RestMethod -Uri "http://localhost:8000/datasets/$datasetId/quality-assess" `
  -Method POST `
  -Headers $headers
```

### Get Quality Issues

```powershell
Invoke-RestMethod -Uri "http://localhost:8000/datasets/$datasetId/issues" -Headers $headers
```

### Create Cleaning Rule

```powershell
$body = @{
    name = "Remove duplicates"
    rule_type = "drop_duplicates"
    rule_definition_json = @{
        keys = @("name", "email")
    }
    description = "Remove duplicate entries based on name and email"
} | ConvertTo-Json

Invoke-RestMethod -Uri "http://localhost:8000/datasets/$datasetId/rules" `
  -Method POST `
  -Headers $headers `
  -ContentType "application/json" `
  -Body $body
```

### Execute Cleaning

```powershell
Invoke-RestMethod -Uri "http://localhost:8000/datasets/$datasetId/clean" `
  -Method POST `
  -Headers $headers
```

### Preview Cleaned Data

```powershell
Invoke-RestMethod -Uri "http://localhost:8000/datasets/$datasetId/cleaned-preview" `
  -Headers $headers
```

## Step 5: Connect Frontend

If you have the frontend running:

```powershell
cd C:\Users\ADMIN\Desktop\project\frontend
npm run dev
```

The frontend will connect to the backend at http://localhost:8000

## Common Issues & Solutions

### ❌ "Connection refused"
- Make sure the backend is running on port 8000
- Check: `netstat -ano | findstr :8000`

### ❌ "Dataset not found"
- Make sure you're using the correct dataset ID
- List all datasets first: `GET /datasets`

### ❌ "Profile not found"
- Run profiling first: `POST /datasets/{id}/profile`
- Then you can get it: `GET /datasets/{id}/profile`

### ❌ "No rows to profile"
- Make sure data was ingested successfully
- Check dataset stats: `GET /datasets/{id}/stats`
- Verify rows exist: `GET /datasets/{id}/rows`

## What Was Fixed

✅ **Data Ingestion**: Proper type handling, NaN conversion, timestamp serialization
✅ **Data Retrieval**: Correct JSON serialization, pagination metadata
✅ **Profiling**: Enhanced statistics, percentages, sample values
✅ **Quality Assessment**: Outlier detection, issue summaries, filtering
✅ **Cleaning**: Metadata updates, proper row deletion, action tracking
✅ **Error Handling**: Descriptive messages, proper HTTP codes
✅ **Responses**: Detailed information, helpful metadata

## Next Steps

1. Test all endpoints with your own data
2. Check the [API_FIXES.md](./API_FIXES.md) for detailed changes
3. Review the Swagger documentation at http://localhost:8000/docs
4. Monitor logs for any remaining issues

## Need Help?

- Check logs in the terminal where uvicorn is running
- Review the Swagger UI for endpoint documentation
- Run the test script to verify all endpoints work
- Check [API_FIXES.md](./API_FIXES.md) for implementation details

---

🎉 **All backend APIs are now working correctly!**
