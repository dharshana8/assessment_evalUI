import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional, Set

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.database.database import get_db
from app.models.db_models import User

IS_PRODUCTION = os.getenv("EVALUI_ENV", "development").lower() == "production"
SECRET_KEY = os.getenv("EVALUI_SECRET_KEY") or ("" if IS_PRODUCTION else secrets.token_urlsafe(48))
if IS_PRODUCTION and (len(SECRET_KEY) < 32 or SECRET_KEY == "evalui-dev-secret-change-in-production"):
    raise RuntimeError("EVALUI_SECRET_KEY must be set to a strong secret in production.")

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("EVALUI_ACCESS_TOKEN_EXPIRE_MINUTES", "480"))
ACTIVATION_TOKEN_EXPIRE_MINUTES = int(os.getenv("EVALUI_ACTIVATION_TOKEN_EXPIRE_MINUTES", "15"))

COOKIE_NAME = "evalui_access_token"
COOKIE_SECURE = IS_PRODUCTION
CSRF_COOKIE_NAME = "evalui_csrf_token"
CSRF_HEADER_NAME = "X-CSRF-Token"

bearer_scheme = HTTPBearer(auto_error=False)
_used_activation_jtis: Set[str] = set()


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: Optional[str]) -> bool:
    if not hashed_password or not plain_password:
        return False
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except Exception:
        return False


def create_access_token(user_id: str, email: str, role: str, expires_delta: Optional[timedelta] = None) -> str:
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    payload = {
        "sub": user_id,
        "email": email,
        "role": role,
        "exp": expire,
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def create_activation_token(user_id: str, email: str, expires_delta: Optional[timedelta] = None) -> str:
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(minutes=ACTIVATION_TOKEN_EXPIRE_MINUTES))
    payload = {
        "sub": user_id,
        "email": email,
        "purpose": "account_activation",
        "jti": str(uuid.uuid4()),
        "exp": expire,
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def verify_activation_token(token: str, expected_user_id: str) -> str:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Activation token has expired.",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid activation token.",
        ) from exc

    if payload.get("purpose") != "account_activation" or payload.get("sub") != expected_user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid activation token for this account.",
        )

    jti = payload.get("jti")
    if not jti or jti in _used_activation_jtis:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Activation token has already been used.",
        )
    return jti


def mark_activation_token_used(jti: str) -> None:
    _used_activation_jtis.add(jti)


def decode_access_token(token: str) -> dict:
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Please sign in again.",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        ) from exc


def verify_csrf(request: Request) -> None:
    """Enforce double-submit CSRF validation on cookie-authenticated state-changing requests."""
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        csrf_cookie = request.cookies.get(CSRF_COOKIE_NAME)
        csrf_header = request.headers.get(CSRF_HEADER_NAME)
        if not csrf_cookie or not csrf_header or not secrets.compare_digest(csrf_cookie, csrf_header):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="CSRF validation failed.",
            )


def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    token: Optional[str] = None
    using_cookie = False
    if credentials and credentials.credentials:
        token = credentials.credentials
    elif COOKIE_NAME in request.cookies:
        token = request.cookies.get(COOKIE_NAME)
        using_cookie = True

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )

    if using_cookie:
        verify_csrf(request)

    payload = decode_access_token(token)
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload.",
        )

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found.",
        )
    return user


def require_roles(*allowed_roles: str) -> Callable:
    def _role_checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this action.",
            )
        return current_user

    return _role_checker
