# app/auth.py
import os, time, jwt
from typing import Optional, Dict, Any
from fastapi import HTTPException, status, Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

# Env-based settings
JWT_SECRET   = os.getenv("AUTH_JWT_SECRET", "dev-secret-change-me")
JWT_ALG      = os.getenv("AUTH_JWT_ALG", "HS256")
JWT_TTL_MIN  = int(os.getenv("AUTH_JWT_TTL_MIN", "120"))

# FastAPI bearer scheme
bearer = HTTPBearer(auto_error=True)

def create_jwt(*, user_id: int, email: Optional[str], auth_sub: Optional[str]) -> str:
    """Create a signed JWT for the given user identity."""
    now = int(time.time())
    payload = {
        "sub": str(user_id),      # subject (string)
        "uid": user_id,           # internal user id (int)
        "email": email,
        "auth_sub": auth_sub,
        "iat": now,
        "exp": now + JWT_TTL_MIN * 60,
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALG)

def decode_jwt(token: str) -> Dict[str, Any]:
    """Decode & verify a JWT, or raise 401."""
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALG])
    except jwt.PyJWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token"
        )

def get_current_user(creds: HTTPAuthorizationCredentials = Depends(bearer)) -> Dict[str, Any]:
    """FastAPI dependency that returns the decoded JWT payload."""
    token = creds.credentials
    return decode_jwt(token)
