"""
data_service/dependencies.py
=============================
FastAPI dependencies used by all data service routers.

  get_current_user   → decode Bearer JWT → return user dict from MongoDB
  require_roles(...) → dependency factory that enforces role access
"""
import shared._path_setup

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError

from shared.database import get_auth_db
from shared.security import decode_token

bearer_scheme = HTTPBearer()


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
) -> dict:
    token = credentials.credentials
    try:
        payload = decode_token(token)
        username = payload.get("sub")
        if not username:
            raise HTTPException(status_code=401, detail="Token missing 'sub' claim.")
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid or expired token: {exc}",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = get_auth_db().users.find_one({"username": username, "is_active": True})
    if not user:
        raise HTTPException(status_code=401, detail="User not found or deactivated.")
    return user


def require_roles(*roles: str):
    """
    Usage:
        @router.get("/endpoint")
        def endpoint(user = Depends(require_roles("manager", "hr"))):
    """
    def checker(current_user: dict = Depends(get_current_user)) -> dict:
        if current_user["role"] not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Access denied. "
                    f"Required role(s): {', '.join(roles)}. "
                    f"Your role: {current_user['role']}."
                ),
            )
        return current_user
    return checker
