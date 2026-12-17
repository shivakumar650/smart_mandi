from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.database.session import check_database

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
def health_check():
    try:
        check_database()
        return {"status": "ok", "service": "smart-mandi-api", "database": "ok"}
    except Exception:
        return JSONResponse(
            status_code=503,
            content={"status": "degraded", "service": "smart-mandi-api", "database": "unavailable"},
        )

