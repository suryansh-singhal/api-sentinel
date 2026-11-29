from fastapi import APIRouter

from app.api.v1 import analytics, auth, endpoints, incidents, notifications, users

api_v1_router = APIRouter(prefix="/v1")
for module in (auth, users, endpoints, incidents, analytics, notifications):
    api_v1_router.include_router(module.router)
