from fastapi import APIRouter
from app.api.endpoints import health

router = APIRouter()
router.include_router(health.router, prefix="/health", tags=["health"])
# router.include_router(upload.router, prefix="/upload", tags=["upload"])
# router.include_router(query.router, prefix="/query", tags=["query"])
# router.include_router(agents.router, prefix="/agents", tags=["agents"])
