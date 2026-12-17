import argparse
import getpass
import os
import sys

from sqlalchemy import select

from app.core.config import settings
from app.core.security import hash_password
from app.database.session import SessionLocal
from app.models.user import User


def create_admin() -> int:
    parser = argparse.ArgumentParser(description="Create the first Smart Mandi admin account")
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", required=True)
    args = parser.parse_args()

    email = args.email.strip().lower()
    password = os.environ.get("ADMIN_PASSWORD") or getpass.getpass("Admin password (at least 8 characters): ")
    if len(password) < 8:
        print("Admin password must be at least 8 characters", file=sys.stderr)
        return 2

    with SessionLocal() as db:
        existing = db.scalar(select(User).where(User.email == email))
        if existing is not None:
            print("An account with that email already exists", file=sys.stderr)
            return 1
        user = User(name=args.name.strip(), email=email, hashed_password=hash_password(password), role="admin")
        db.add(user)
        db.commit()
    print("Admin account created")
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] != "create-admin":
        print("Usage: python -m app.cli create-admin --email EMAIL --name NAME", file=sys.stderr)
        raise SystemExit(2)
    sys.argv.pop(1)
    raise SystemExit(create_admin())

