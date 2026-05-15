"""
FastAPI dependencies for the data service:
  - get_current_user   → decode JWT from Authorization header, return User ORM object
  - require_roles(...) → factory that creates a checker dependency for specific roles
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from jose import JWTError

from shared.database import get_db
from shared.models import User
from shared.security import decode_token

bearer_scheme = HTTPBearer()


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Decode the Bearer token and return the active User ORM object."""
    token = credentials.credentials
    try:
        payload = decode_token(token)
        username: str | None = payload.get("sub")
        if not username:
            raise HTTPException(status_code=401, detail="Token is missing 'sub' claim.")
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid or expired token: {exc}",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = (
        db.query(User)
        .filter(User.username == username, User.is_active == True)
        .first()
    )
    if not user:
        raise HTTPException(status_code=401, detail="User not found or account is deactivated.")

    return user


def require_roles(*roles: str):
    """
    Dependency factory.  Usage:

        @router.get("/some-endpoint")
        def endpoint(current_user = Depends(require_roles("manager", "hr"))):
            ...
    """
    def checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role.name not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Access denied.  "
                    f"Required role(s): {', '.join(roles)}.  "
                    f"Your role: {current_user.role.name}."
                ),
            )
        return current_user

    return checker
