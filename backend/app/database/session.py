import os

from sqlalchemy import create_engine, text
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.pool import NullPool

from app.core.config import settings

# Serverless instances freeze between requests, so pooled connections would go stale.
# The hosted pooler runs in transaction mode, which cannot keep server-side prepared statements.
pool_options = {"poolclass": NullPool, "connect_args": {"prepare_threshold": None}} if os.environ.get("VERCEL") else {"pool_pre_ping": True}
engine = create_engine(settings.sqlalchemy_url, **pool_options)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_database() -> bool:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return True

