# Quick Start & Example Usage

## Installation & Setup

### 1. Create virtual environment and install dependencies

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configure environment

Create a `.env` file (or use SQLite default):

```env
DATABASE_URL=sqlite:///./dq.db
SECRET_KEY=your-secret-key-here
DEFAULT_API_KEY=dev-api-key-12345
```

### 3. Initialize database

```powershell
alembic upgrade head
```

Or for quick start without Alembic, the app will auto-create tables on startup.

### 4. Run the server

```powershell
uvicorn app.main:app --reload
```

Server starts at: http://localhost:8000
API docs at: http://localhost:8000/docs

## Example Usage Workflow

### Step 1: Create a test CSV file

Create `survey_data.csv`:
```csv
respondent_id,name,email,age,country,response
1,Alice,alice@example.com,30,USA,Very satisfied
2,Bob,bob@example.com,25,UK,Satisfied
3,Charlie,charlie@example.com,30,Canada,Neutral
4,Alice,alice@example.com,30,USA,Very satisfied
5,Diana,,28,France,Satisfied
```

### Step 2: Upload the dataset

```powershell
# Using curl (Windows: install curl or use Invoke-WebRequest)
curl -X POST "http://localhost:8000/datasets/ingest" `
  -H "X-API-Key: dev-api-key-12345" `
  -F "file=@survey_data.csv"
```

Response:
```json
{
  "id": "job-abc-123",
  "dataset_id": "dataset-def-456",
  "status": "pending"
}
```

### Step 3: Check job status

```powershell
curl "http://localhost:8000/jobs/job-abc-123" `
  -H "X-API-Key: dev-api-key-12345"
```

Response:
```json
{
  "id": "job-abc-123",
  "status": "completed",
  "error": null
}
```

### Step 4: Run profiling

```powershell
curl -X POST "http://localhost:8000/datasets/dataset-def-456/profile" `
  -H "X-API-Key: dev-api-key-12345"
```

Response:
```json
{
  "id": "profile-xyz-789",
  "dataset_id": "dataset-def-456",
  "summary_stats_json": {
    "row_count": 5,
    "columns": {
      "respondent_id": {
        "count": 5,
        "non_null": 5,
        "distinct": 5,
        "mean": 3.0,
        "stdev": 1.414,
        "language": "en"
      },
      "name": {
        "count": 5,
        "non_null": 5,
        "distinct": 4,
        "language": "en"
      },
      "email": {
        "count": 5,
        "non_null": 4,
        "distinct": 4,
        "language": "en"
      }
    }
  }
}
```

### Step 5: Run quality assessment

```powershell
curl -X POST "http://localhost:8000/datasets/dataset-def-456/quality-assess" `
  -H "X-API-Key: dev-api-key-12345"
```

### Step 6: View quality issues

```powershell
curl "http://localhost:8000/datasets/dataset-def-456/issues" `
  -H "X-API-Key: dev-api-key-12345"
```

Response:
```json
[
  {
    "id": "issue-1",
    "dataset_id": "dataset-def-456",
    "issue_type": "duplicate",
    "row_identifier": "row-4",
    "severity": "warning",
    "details_json": {"row_index": 3}
  },
  {
    "id": "issue-2",
    "dataset_id": "dataset-def-456",
    "issue_type": "missing_value",
    "column_name": "email",
    "row_identifier": "row-5",
    "severity": "info",
    "details_json": {}
  }
]
```

### Step 7: Create a cleaning rule (drop duplicates)

```powershell
curl -X POST "http://localhost:8000/datasets/dataset-def-456/rules" `
  -H "X-API-Key: dev-api-key-12345" `
  -H "Content-Type: application/json" `
  -d '{
    "name": "Remove duplicate respondents",
    "rule_type": "drop_duplicates",
    "rule_definition_json": {"keys": ["respondent_id", "email"]},
    "description": "Keep only first occurrence of each respondent"
  }'
```

### Step 8: Create another rule (fill missing emails)

```powershell
curl -X POST "http://localhost:8000/datasets/dataset-def-456/rules" `
  -H "X-API-Key: dev-api-key-12345" `
  -H "Content-Type: application/json" `
  -d '{
    "name": "Fill missing emails",
    "rule_type": "fill_missing",
    "rule_definition_json": {
      "column": "email",
      "method": "value",
      "value": "unknown@example.com"
    }
  }'
```

### Step 9: Execute cleaning

```powershell
curl -X POST "http://localhost:8000/datasets/dataset-def-456/clean" `
  -H "X-API-Key: dev-api-key-12345"
```

Response:
```json
{
  "actions": 2
}
```

### Step 10: Preview cleaned data

```powershell
curl "http://localhost:8000/datasets/dataset-def-456/cleaned-preview" `
  -H "X-API-Key: dev-api-key-12345"
```

### Step 11: Use chat interface

Create a chat session:
```powershell
curl -X POST "http://localhost:8000/chat/sessions" `
  -H "X-API-Key: dev-api-key-12345" `
  -H "Content-Type: application/json" `
  -d '{
    "user_id": "user-001",
    "dataset_id": "dataset-def-456"
  }'
```

Send a natural language command:
```powershell
curl -X POST "http://localhost:8000/chat/sessions/session-123/messages" `
  -H "X-API-Key: dev-api-key-12345" `
  -H "Content-Type: application/json" `
  -d '{
    "sender": "user",
    "message_text": "Remove duplicate rows based on email and name"
  }'
```

The system will parse this and create a cleaning rule automatically!

### Step 12: Query audit logs

```powershell
curl "http://localhost:8000/logs/audit?dataset_id=dataset-def-456&limit=20" `
  -H "X-API-Key: dev-api-key-12345"
```

Response shows complete audit trail:
```json
[
  {
    "id": "log-1",
    "timestamp": "2026-02-03T10:15:30",
    "actor_type": "user",
    "action_type": "api_request",
    "dataset_id": "dataset-def-456",
    "details": {
      "method": "POST",
      "path": "/datasets/dataset-def-456/clean",
      "status_code": 200
    }
  }
]
```

## Using Python Requests

```python
import requests

BASE_URL = "http://localhost:8000"
API_KEY = "dev-api-key-12345"
headers = {"X-API-Key": API_KEY}

# Upload file
with open("survey_data.csv", "rb") as f:
    response = requests.post(
        f"{BASE_URL}/datasets/ingest",
        headers=headers,
        files={"file": f}
    )
job = response.json()
print(f"Job created: {job['id']}")

# Check status
status = requests.get(
    f"{BASE_URL}/jobs/{job['id']}",
    headers=headers
).json()
print(f"Status: {status['status']}")

# Run profiling
profile = requests.post(
    f"{BASE_URL}/datasets/{job['dataset_id']}/profile",
    headers=headers
).json()
print(f"Profile: {profile}")
```

## Using the Interactive API Docs

Navigate to http://localhost:8000/docs for Swagger UI where you can:
- Explore all endpoints
- Try out API calls directly in browser
- See request/response schemas
- Test authentication

## Running Tests

```powershell
# Run all tests
pytest

# Run with coverage
pytest --cov=app --cov-report=html

# Run specific test file
pytest tests/test_ingestion.py

# Verbose output
pytest -v
```

## Production Deployment Checklist

- [ ] Use PostgreSQL instead of SQLite
- [ ] Set strong SECRET_KEY and API keys
- [ ] Use environment variables (never commit secrets)
- [ ] Set up Celery/RQ for background tasks
- [ ] Add OAuth2/JWT authentication
- [ ] Configure HTTPS/TLS
- [ ] Set up monitoring (Prometheus, Grafana)
- [ ] Use Redis for caching
- [ ] Deploy with Docker/Kubernetes
- [ ] Set up log aggregation (ELK, Datadog)
- [ ] Configure backup strategy
- [ ] Add rate limiting
- [ ] Set up CI/CD pipeline

## Troubleshooting

### Port already in use
```powershell
uvicorn app.main:app --reload --port 8001
```

### Database locked (SQLite)
Close any other connections or use PostgreSQL for multi-user access.

### Import errors
Ensure virtual environment is activated and dependencies installed:
```powershell
.venv\Scripts\activate
pip install -r requirements.txt
```

### Alembic errors
Delete `alembic/versions/*` and regenerate:
```powershell
alembic revision --autogenerate -m "Initial"
alembic upgrade head
```

Or use auto-init:
The app will create tables automatically on startup if they don't exist (via `init_db()`).

## Next Steps

1. **Add real ML models**: Replace heuristics in `QualityAssessmentService`
2. **Integrate LLM**: Use OpenAI/Anthropic API in `ChatService`
3. **Add data visualization**: Create endpoints for charts/graphs
4. **Implement versioning**: Track dataset versions and rollback
5. **Add notifications**: Email/Slack alerts for quality issues
6. **Build frontend**: React/Vue dashboard consuming this API
7. **Add scheduled jobs**: Periodic quality checks
8. **Implement data lineage**: Track data transformations end-to-end

Enjoy building with the Data Quality Pipeline! 🚀
