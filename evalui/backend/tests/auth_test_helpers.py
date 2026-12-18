from typing import Dict, Optional
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password
from app.database.database import SessionLocal, get_db
from app.main import app
from app.models.db_models import User


def get_test_db_session() -> Session:
    override = app.dependency_overrides.get(get_db)
    if override is not None:
        gen = override()
        return next(gen)
    return SessionLocal()


def ensure_test_user(
    email: str,
    name: str,
    role: str,
    password: Optional[str] = "testpass123",
) -> User:
    db = get_test_db_session()
    try:
        user = db.query(User).filter(User.email == email).first()
        hashed = hash_password(password) if password is not None else None
        if not user:
            user = User(name=name, email=email, role=role, hashed_password=hashed)
            db.add(user)
        else:
            user.role = role
            user.hashed_password = hashed
        db.commit()
        db.refresh(user)
        return user
    finally:
        db.close()


def get_auth_headers(role: str = "STAFF", email: Optional[str] = None) -> Dict[str, str]:
    target_email = email or f"test_{role.lower()}@sece.ac.in"
    user = ensure_test_user(email=target_email, name=f"Test {role}", role=role)
    token = create_access_token(user_id=user.id, email=user.email, role=user.role)
    return {"Authorization": f"Bearer {token}"}
