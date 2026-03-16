"""
apps/api/middleware/auth.py
PropAI own JWT authentication — no third-party auth service.

Users stored in propai_users table (created by migration).
Roles: admin | analyst | viewer
"""

from datetime import datetime, timedelta
from typing import Optional
from fastapi import Depends, HTTPException, Security
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials, APIKeyHeader
from jose import JWTError, jwt
from passlib.context import CryptContext
from config.settings import settings

pwd_ctx       = CryptContext(schemes=["bcrypt"], deprecated="auto")
bearer_scheme = HTTPBearer(auto_error=False)
api_key_hdr   = APIKeyHeader(name="X-API-Key", auto_error=False)


def hash_password(password: str) -> str:
    return pwd_ctx.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_ctx.verify(plain, hashed)


def create_access_token(user_id: str, email: str, role: str) -> str:
    expire = datetime.utcnow() + timedelta(
        minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )
    return jwt.encode(
        {"sub": user_id, "email": email, "role": role, "exp": expire},
        settings.JWT_SECRET,
        algorithm=settings.JWT_ALGORITHM,
    )


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(
            token,
            settings.JWT_SECRET,
            algorithms=[settings.JWT_ALGORITHM],
        )
    except JWTError as e:
        raise HTTPException(401, f"Invalid or expired token: {e}")


# ── FastAPI dependencies ──────────────────────────────────────

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
) -> dict:
    """Verify JWT and return user info. Use on any protected endpoint."""
    if not credentials:
        raise HTTPException(401, "Authorization: Bearer <token> required")
    payload = decode_token(credentials.credentials)
    return {
        "user_id": payload.get("sub"),
        "email":   payload.get("email"),
        "role":    payload.get("role", "viewer"),
    }


async def require_admin(user: dict = Depends(get_current_user)) -> dict:
    """Admin only: trigger surveys, run audits, import records."""
    if user.get("role") != "admin":
        raise HTTPException(403, "Admin role required")
    return user


async def require_analyst(user: dict = Depends(get_current_user)) -> dict:
    """Analyst or admin: download reports, view fraud data."""
    if user.get("role") not in ("admin", "analyst"):
        raise HTTPException(403, "Analyst role required")
    return user


async def require_api_key(key: str = Security(api_key_hdr)) -> str:
    """Service-to-service key for Celery worker → API calls."""
    if not key or key != settings.secret_key:
        raise HTTPException(403, "Invalid API key")
    return key
