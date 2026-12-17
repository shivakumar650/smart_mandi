from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.admin import router as admin_router
from app.api.auth import router as auth_router
from app.api.farmer import router as farmer_router
from app.api.health import router as health_router
from app.api.public import router as public_router
from app.core.config import settings

app = FastAPI(
    title=settings.app_name,
    description="Fair, AI-assisted queueing for agricultural mandis.",
    version="2.0.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)
settings.validate_security_settings()

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "OPTIONS"],
    allow_headers=["*"],
)
app.include_router(health_router)
app.include_router(auth_router)
app.include_router(public_router)
app.include_router(admin_router)
app.include_router(farmer_router)
