"""JWT authentication and password hashing.

Passwords are hashed with bcrypt. API tokens are signed JWTs carrying the
user id and email, and expire after a configurable period.
"""

import datetime
import time
from collections import defaultdict, deque

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from passlib.context import CryptContext

from config import settings
from database import SessionLocal, User

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(plain: str) -> str:
    return pwd_context.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return pwd_context.verify(plain, hashed)
    except ValueError:
        return False


def create_access_token(user: User) -> str:
    payload = {
        "sub": str(user.id),
        "email": user.email,
        "exp": datetime.datetime.now(datetime.timezone.utc)
        + datetime.timedelta(minutes=settings.access_token_expire_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(
            token, settings.jwt_secret, algorithms=[settings.jwt_algorithm]
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired token") from exc


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
) -> User:
    """Resolve the bearer token to an active User (read-only usage)."""
    if credentials is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    payload = decode_token(credentials.credentials)
    db = SessionLocal()
    try:
        user = db.get(User, int(payload["sub"]))
        if user is None or not user.is_active:
            raise HTTPException(status_code=401, detail="User no longer active")
        # Detach so the object stays usable after the session closes.
        db.expunge(user)
        return user
    finally:
        db.close()


def user_id_from_token(token: str) -> int:
    """Validate a token passed outside a header (e.g. WebSocket query param)."""
    payload = decode_token(token)
    return int(payload["sub"])


# ---------------------------------------------------------------------------
# Simple in-memory rate limiter (per IP). Sufficient for a single-node
# deployment; swap for Redis if the API is ever load-balanced.
# ---------------------------------------------------------------------------

class RateLimiter:
    def __init__(self, max_requests: int, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window = window_seconds
        self._hits: dict[str, deque] = defaultdict(deque)

    def check(self, key: str) -> bool:
        """Return True if the request is allowed."""
        now = time.monotonic()
        q = self._hits[key]
        while q and now - q[0] > self.window:
            q.popleft()
        if len(q) >= self.max_requests:
            return False
        q.append(now)
        return True


auth_limiter = RateLimiter(settings.auth_rate_limit_per_minute)


def rate_limit_auth(request: Request):
    client = request.client.host if request.client else "unknown"
    if not auth_limiter.check(client):
        raise HTTPException(status_code=429, detail="Too many attempts, slow down")
