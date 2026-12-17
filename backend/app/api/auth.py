import threading
import time

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.security import create_access_token, hash_password, verify_password
from app.database.session import get_db
from app.models.user import Farmer, User
from app.schemas.auth import FarmerRegister, LoginRequest, TokenResponse, UserResponse

router = APIRouter(prefix="/api/auth", tags=["authentication"])

_attempt_lock = threading.Lock()
_attempts: dict[str, list[float]] = {}


def check_login_limit(key: str) -> None:
    if settings.login_attempt_limit <= 0:
        return
    now = time.monotonic()
    window = settings.login_attempt_window_seconds
    with _attempt_lock:
        recent = [stamp for stamp in _attempts.get(key, []) if now - stamp < window]
        if len(recent) >= settings.login_attempt_limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many attempts. Please wait before trying again.",
                headers={"Retry-After": str(max(window, 1))},
            )


def record_attempt(key: str) -> None:
    now = time.monotonic()
    window = settings.login_attempt_window_seconds
    with _attempt_lock:
        recent = [stamp for stamp in _attempts.get(key, []) if now - stamp < window]
        recent.append(now)
        _attempts[key] = recent


def clear_failed_logins(key: str) -> None:
    with _attempt_lock:
        _attempts.pop(key, None)


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register_farmer(payload: FarmerRegister, request: Request, db: Session = Depends(get_db)):
    registration_key = f"register:{request.client.host if request.client else 'unknown'}:{payload.mobile}"
    check_login_limit(registration_key)
    record_attempt(registration_key)
    mobile = payload.mobile.strip()
    existing = db.scalar(select(User.id).where(User.mobile == mobile))
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Mobile number is already registered")

    user = User(name=payload.name.strip(), mobile=mobile, hashed_password=hash_password(payload.password), role="farmer")
    user.farmer = Farmer(village=payload.village.strip(), district=payload.district.strip())
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Mobile number is already registered")
    db.refresh(user)
    return user


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    identifier = payload.identifier.strip()
    key = f"login:{request.client.host if request.client else 'unknown'}:{identifier.lower()}"
    check_login_limit(key)
    user = db.scalar(
        select(User).where(or_(User.mobile == identifier, User.email == identifier.lower()))
    )
    if user is None or not verify_password(payload.password, user.hashed_password):
        record_attempt(key)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username/mobile or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    clear_failed_logins(key)
    return TokenResponse(access_token=create_access_token(user_id=user.id, role=user.role), user=user)


@router.post("/demo", response_model=TokenResponse)
def demo_login(db: Session = Depends(get_db)):
    """One-tap sign-in to the seeded demo farmer. Only available when DEMO_TOOLS is on."""
    user = db.scalar(select(User).where(User.mobile == settings.demo_farmer_mobile)) if settings.demo_tools else None
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Demo access is not enabled")
    return TokenResponse(access_token=create_access_token(user_id=user.id, role=user.role), user=user)


@router.get("/me", response_model=UserResponse)
def current_identity(user: User = Depends(get_current_user)):
    return user

