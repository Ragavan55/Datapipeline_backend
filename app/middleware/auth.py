from fastapi import Request, HTTPException, status
from fastapi.security import APIKeyHeader
from app.config import settings
from app.utils.idgen import new_id
from starlette.middleware.base import BaseHTTPMiddleware
from app.services.audit import AuditService
from app.models.models import ActorType
from app.db.session import SessionLocal
import logging

api_key_header = APIKeyHeader(name=settings.API_KEY_HEADER, auto_error=False)

logger = logging.getLogger("app.middleware")


async def verify_api_key(api_key: str = None):
    if not api_key:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing API key")
    # Simple check - in prod would verify against DB
    if settings.DEFAULT_API_KEY and api_key != settings.DEFAULT_API_KEY:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid API key")
    return api_key


class AuditMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        request_id = new_id()
        request.state.request_id = request_id
        response = await call_next(request)
        # Log request in audit
        if not request.url.path.startswith("/docs") and not request.url.path.startswith("/openapi"):
            db = SessionLocal()
            try:
                audit = AuditService(db)
                audit.log(
                    action_type="api_request",
                    actor_type=ActorType.user,
                    request_id=request_id,
                    details={
                        "method": request.method,
                        "path": request.url.path,
                        "status_code": response.status_code
                    }
                )
            except Exception as e:
                logger.error(f"Audit logging failed: {e}")
            finally:
                db.close()
        return response
