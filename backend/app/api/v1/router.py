from fastapi import APIRouter

from app.api.v1 import admin, auth, batch, chat, contracts, drafts, materials, ocr, orders

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(chat.router)
api_router.include_router(ocr.router)
api_router.include_router(drafts.router)
api_router.include_router(batch.router)
api_router.include_router(orders.router)
api_router.include_router(contracts.router)
api_router.include_router(materials.router)
api_router.include_router(admin.router)
