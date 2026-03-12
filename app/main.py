from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.db.session import init_db
from app.utils.logger import setup_logging
from app.routers import datasets, jobs, profile, quality, cleaning, chat, audit, advanced, monitoring, visualization, scheduling, api_access
from app.middleware.auth import AuditMiddleware

setup_logging()

# API metadata for Swagger UI
tags_metadata = [
    {
        "name": "datasets",
        "description": "Upload and manage datasets from multiple sources (CSV, Excel, JSON, Parquet, PostgreSQL, MySQL, MongoDB, S3, REST APIs, Google Sheets, SFTP)",
    },
    {
        "name": "jobs",
        "description": "Monitor background ingestion job status",
    },
    {
        "name": "profile",
        "description": "Generate statistical profiles and analyze data quality metrics",
    },
    {
        "name": "quality",
        "description": "Assess data quality issues like missing values, duplicates, and anomalies",
    },
    {
        "name": "cleaning",
        "description": "Create and execute data cleaning rules to fix quality issues",
    },
    {
        "name": "chat",
        "description": "Natural language interface for data cleaning commands",
    },
    {
        "name": "audit",
        "description": "Query comprehensive audit logs of all system activities",
    },
    {
        "name": "advanced",
        "description": "Advanced features: export, versioning, transformations, validation, quality scoring",
    },
    {
        "name": "monitoring",
        "description": "Health checks, metrics, and system monitoring endpoints",
    },
    {
        "name": "visualization",
        "description": "Data visualization: charts, distributions, quality trends, and dashboard metrics",
    },
    {
        "name": "scheduling",
        "description": "Schedule recurring jobs, manage notifications, and alerts",
    },
]

app = FastAPI(
    title="🚀 Global AI-Powered Data Quality Pipeline",
    description="""
## Multilingual Survey Data Quality Management System

### Features
* **📊 Multi-Source Ingestion**: Upload CSV, Excel, JSON, Parquet files or connect to external APIs/databases
* **📈 Data Profiling**: Automatic schema detection, statistics, missing values, and language detection
* **🔍 Quality Assessment**: AI-powered detection of duplicates, missing values, and data anomalies
* **🧹 Data Cleaning**: Rule-based cleaning engine with before/after tracking
* **💬 Chat Interface**: Natural language commands for data cleaning (e.g., "Remove duplicates based on email")
* **📝 Complete Audit Trail**: Every action logged with full details

### Authentication
All endpoints require an API key header: `X-API-Key: your-api-key`

### Quick Start
1. Upload a dataset via **POST /datasets/ingest**
2. Run profiling via **POST /datasets/{id}/profile**
3. Assess quality via **POST /datasets/{id}/quality-assess**
4. Create cleaning rules via **POST /datasets/{id}/rules**
5. Execute cleaning via **POST /datasets/{id}/clean**

### Example API Key
For development: `dev-api-key-12345`
    """,
    version="1.0.0",
    openapi_tags=tags_metadata,
    contact={
        "name": "Data Quality Team",
        "email": "support@dataquality.com",
    },
    license_info={
        "name": "MIT",
    },
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Audit middleware
app.add_middleware(AuditMiddleware)

# Initialize DB
@app.on_event("startup")
def on_startup():
    init_db()

# Include routers
app.include_router(datasets.router)
app.include_router(jobs.router)
app.include_router(profile.router)
app.include_router(quality.router)
app.include_router(cleaning.router)
app.include_router(chat.router)
app.include_router(audit.router)
app.include_router(advanced.router)
app.include_router(monitoring.router)
app.include_router(visualization.router)
app.include_router(scheduling.router)
app.include_router(api_access.router)


@app.get("/")
def root():
    """Get all available API endpoints"""
    routes = []
    for route in app.routes:
        if hasattr(route, "methods") and hasattr(route, "path"):
            routes.append({
                "path": route.path,
                "methods": list(route.methods),
                "name": route.name
            })
    
    return {
        "title": "Global AI-Powered Data Quality Pipeline API",
        "version": "1.0.0",
        "docs": "/docs",
        "endpoints": sorted(routes, key=lambda x: x["path"])
    }
