"""
API routes for temporary API key generation and data access
"""
from fastapi import APIRouter, Depends, HTTPException, Header
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.services.api_access import APIAccessService
from pydantic import BaseModel
from typing import Optional, List, Dict, Any

router = APIRouter(prefix="/api/v1", tags=["api-access"])


class GenerateAPIKeyRequest(BaseModel):
    dataset_id: str
    name: Optional[str] = None
    description: Optional[str] = None
    allowed_columns: Optional[List[str]] = None
    filters: Optional[Dict[str, Any]] = None
    row_limit: Optional[int] = None
    validity_hours: int = 24
    max_requests: int = 1000


class FetchDataRequest(BaseModel):
    dataset_id: str
    columns: Optional[List[str]] = None
    filters: Optional[Dict[str, Any]] = None
    sort_by: Optional[str] = None
    sort_order: str = "asc"
    limit: Optional[int] = None
    offset: int = 0
    aggregate: Optional[Dict[str, str]] = None


@router.post("/keys/generate")
def generate_api_key(
    request: GenerateAPIKeyRequest,
    db: Session = Depends(get_db)
):
    """
    Generate a temporary API key for dataset access (24-hour validity)
    
    Example usage:
    ```
    POST /api/v1/keys/generate
    {
        "dataset_id": "123",
        "name": "Sales Data API",
        "allowed_columns": ["name", "email", "revenue"],
        "filters": {"region": "US"},
        "row_limit": 1000,
        "validity_hours": 24
    }
    ```
    """
    service = APIAccessService(db)
    
    try:
        result = service.generate_api_key(
            dataset_id=request.dataset_id,
            name=request.name,
            description=request.description,
            allowed_columns=request.allowed_columns,
            filters=request.filters,
            row_limit=request.row_limit,
            validity_hours=request.validity_hours,
            max_requests=request.max_requests
        )
        
        return {
            "success": True,
            **result
        }
    
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/keys")
def list_api_keys(
    dataset_id: Optional[str] = None,
    active_only: bool = True,
    db: Session = Depends(get_db)
):
    """List all API keys"""
    service = APIAccessService(db)
    keys = service.list_api_keys(dataset_id=dataset_id, active_only=active_only)
    
    return {
        "keys": keys,
        "count": len(keys)
    }


@router.delete("/keys/{key_id}")
def revoke_api_key(
    key_id: str,
    db: Session = Depends(get_db)
):
    """Revoke an API key"""
    service = APIAccessService(db)
    success = service.revoke_api_key(key_id)
    
    if not success:
        raise HTTPException(status_code=404, detail="API key not found")
    
    return {"success": True, "message": "API key revoked"}


@router.get("/data/{key_id}")
def fetch_data_with_api_key(
    key_id: str,
    x_api_key: Optional[str] = Header(None),
    db: Session = Depends(get_db)
):
    """
    Fetch data using a temporary API key
    
    Example usage:
    ```
    curl -H "X-API-Key: dpq_xxxxx" \
         http://localhost:8000/api/v1/data/key-id-here
    ```
    """
    if not x_api_key:
        raise HTTPException(status_code=401, detail="API key required in X-API-Key header")
    
    service = APIAccessService(db)
    
    # Validate API key
    key_record = service.validate_api_key(x_api_key)
    if not key_record:
        raise HTTPException(status_code=401, detail="Invalid or expired API key")
    
    # Check if the key_id matches
    if key_record.id != key_id:
        raise HTTPException(status_code=403, detail="API key does not match endpoint")
    
    try:
        # Fetch data with the key's configuration
        result = service.fetch_data_with_specificity(
            dataset_id=key_record.dataset_id,
            columns=key_record.allowed_columns,
            filters=key_record.filters,
            limit=key_record.row_limit
        )
        
        return result
    
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/data/fetch")
def fetch_data_with_specificity(
    request: FetchDataRequest,
    db: Session = Depends(get_db)
):
    """
    Fetch data with maximum specificity
    
    Example usage:
    ```
    POST /api/v1/data/fetch
    {
        "dataset_id": "123",
        "columns": ["name", "email", "age"],
        "filters": {
            "age": {"gt": 18},
            "country": {"eq": "USA"}
        },
        "sort_by": "name",
        "sort_order": "asc",
        "limit": 100,
        "offset": 0
    }
    ```
    
    Supported filter operators:
    - eq (==): Equal to
    - ne (!=): Not equal to
    - gt (>): Greater than
    - lt (<): Less than
    - gte (>=): Greater than or equal to
    - lte (<=): Less than or equal to
    - in: Value in list
    - contains: String contains
    - startswith: String starts with
    - endswith: String ends with
    - is_null: Value is null
    - is_not_null: Value is not null
    """
    service = APIAccessService(db)
    
    try:
        result = service.fetch_data_with_specificity(
            dataset_id=request.dataset_id,
            columns=request.columns,
            filters=request.filters,
            sort_by=request.sort_by,
            sort_order=request.sort_order,
            limit=request.limit,
            offset=request.offset,
            aggregate=request.aggregate
        )
        
        return result
    
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
