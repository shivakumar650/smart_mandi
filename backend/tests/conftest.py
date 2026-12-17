import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.session import Base, get_db
from app.main import app
from app.models import Farmer, User

TEST_ENGINE = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(bind=TEST_ENGINE, autoflush=False, autocommit=False)


@pytest.fixture
def client():
    Base.metadata.create_all(bind=TEST_ENGINE)
    from app.core.config import settings
    from app.api.auth import _attempts
    _attempts.clear()
    original_demo_tools = settings.demo_tools
    settings.demo_tools = False

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    settings.demo_tools = original_demo_tools
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=TEST_ENGINE)


@pytest.fixture
def admin_user():
    from app.core.security import hash_password

    with TestingSessionLocal() as db:
        user = User(name="Mandi Operator", email="operator@example.test", hashed_password=hash_password("operator-password"), role="admin")
        db.add(user)
        db.commit()
        db.refresh(user)
        return user

