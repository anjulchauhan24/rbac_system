"""
Auth Service  –  Port 8001
==========================
Endpoints:
  POST /auth/login    → validate credentials, return JWT
  GET  /auth/verify   → verify a JWT (called by data service or clients)
  GET  /auth/me       → return current user info from token
  GET  /health        → liveness probe
"""

import sys
import os

# Make sure the project root is on sys.path so shared.* imports work.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import FastAPI, Depends, HTTPException, status, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from jose import JWTError
from datetime import timedelta

from shared.database import engine, get_db
from shared.models import Base, User
from shared.security import verify_password, create_access_token, decode_token
from shared.config import ACCESS_TOKEN_EXPIRE_MINUTES
from auth_service.schemas import LoginRequest, TokenResponse, VerifyResponse, UserInfo

# Create tables on startup (idempotent)
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="RBAC – Auth Service",
    description="Issues and verifies JWTs for the RBAC system.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Routes ────────────────────────────────────────────────────────────────────

@app.post("/auth/login", response_model=TokenResponse, summary="Login and get JWT")
def login(credentials: LoginRequest, db: Session = Depends(get_db)):
    user: User | None = db.query(User).filter(User.username == credentials.username).first()

    if not user or not verify_password(credentials.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated. Contact HR.",
        )

    token = create_access_token(
        data={"sub": user.username, "user_id": user.id, "role": user.role.name},
        expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
    )

    return TokenResponse(
        access_token=token,
        username=user.username,
        role=user.role.name,
        user_id=user.id,
    )


@app.get("/auth/verify", response_model=VerifyResponse, summary="Verify a JWT token")
def verify_token(
    token: str = Query(..., description="The JWT to verify"),
    db: Session = Depends(get_db),
):
    try:
        payload = decode_token(token)
        username: str = payload.get("sub", "")
        if not username:
            raise HTTPException(status_code=401, detail="Token payload missing 'sub'.")

        user = db.query(User).filter(User.username == username, User.is_active == True).first()
        if not user:
            raise HTTPException(status_code=401, detail="User not found or inactive.")

        return VerifyResponse(valid=True, username=user.username, user_id=user.id, role=user.role.name)

    except JWTError as exc:
        raise HTTPException(status_code=401, detail=f"Invalid or expired token: {exc}")


@app.get("/auth/me", response_model=UserInfo, summary="Get current user info")
def get_me(
    token: str = Query(..., description="The JWT"),
    db: Session = Depends(get_db),
):
    try:
        payload = decode_token(token)
        username: str = payload.get("sub", "")
        user = db.query(User).filter(User.username == username).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found.")
        return UserInfo(
            id=user.id,
            username=user.username,
            email=user.email,
            role=user.role.name,
            is_active=user.is_active,
            created_by=user.created_by,
        )
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token.")


@app.get("/health", summary="Health check")
def health():
    return {"status": "ok", "service": "auth", "port": 8001}
