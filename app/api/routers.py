from fastapi import APIRouter
from app.api.endpoints import health, webhook

router = APIRouter()
router.include_router(health.router, prefix="/health", tags=["health"])
# router.include_router(webhook.router, tags=["webhook"])
