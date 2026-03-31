from fastapi import APIRouter

from app.api.routes.chat import router as chat_router
from app.api.routes.health import router as health_router
from app.core.config import get_settings

settings = get_settings()
api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(chat_router, prefix=settings.api_v1_prefix)
