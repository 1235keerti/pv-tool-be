from fastapi import APIRouter

from apps.users.controllers.auth_sessions import router as auth_sessions_router
from apps.users.controllers.user import router as user_router

router = APIRouter()
router.include_router(user_router)
router.include_router(auth_sessions_router)

__all__ = ["router"]
