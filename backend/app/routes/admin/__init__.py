from fastapi import APIRouter

from app.routes.admin.members import router as members_router
from app.routes.admin.users import router as users_router
from app.routes.admin.chats import router as chats_router
from app.routes.admin.exports import router as exports_router
from app.routes.admin.insights import router as insights_router
from app.routes.admin.qna import router as qna_router

router = APIRouter(tags=["admin"])
router.include_router(members_router)
router.include_router(users_router)
router.include_router(chats_router)
router.include_router(exports_router)
router.include_router(insights_router)
router.include_router(qna_router)

__all__ = ["router"]
