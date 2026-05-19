"""
Auth Service  –  Port read from .env (AUTH_SERVICE_PORT)
=========================================================
POST  /auth/login    → validate credentials, return JWT
GET   /auth/verify   → verify a JWT
GET   /auth/me       → current user info from JWT
GET   /health        → liveness probe
"""
import shared._path_setup

from fastapi import FastAPI, HTTPException, status, Query
from fastapi.middleware.cors import CORSMiddleware
from jose import JWTError
from datetime import timedelta

from shared.database import get_auth_db, ensure_indexes
from shared.security import verify_password, create_access_token, decode_token
from shared.config import ACCESS_TOKEN_EXPIRE_MINUTES
from auth_service.schemas import LoginRequest, TokenResponse, VerifyResponse, UserInfo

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


@app.on_event("startup")
def startup():
    ensure_indexes()


# ── Helper ────────────────────────────────────────────────────────────────────

def _find_user(username: str) -> dict | None:
    return get_auth_db().users.find_one({"username": username})


# ── Routes ────────────────────────────────────────────────────────────────────

@app.post("/auth/login", response_model=TokenResponse, summary="Login and get JWT")
def login(credentials: LoginRequest):
    user = _find_user(credentials.username)

    if not user or not verify_password(credentials.password, user["hashed_password"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.get("is_active", True):
        raise HTTPException(status_code=403, detail="Account deactivated. Contact HR.")

    token = create_access_token(
        data={
            "sub":     user["username"],
            "user_id": str(user["_id"]),
            "role":    user["role"],
        },
        expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
    )
    return TokenResponse(
        access_token=token,
        username=user["username"],
        role=user["role"],
        user_id=str(user["_id"]),
    )


@app.get("/auth/verify", response_model=VerifyResponse, summary="Verify a JWT")
def verify_token(token: str = Query(..., description="The JWT to verify")):
    try:
        payload = decode_token(token)
        username = payload.get("sub", "")
        if not username:
            raise HTTPException(status_code=401, detail="Token missing 'sub'.")
        user = _find_user(username)
        if not user or not user.get("is_active", True):
            raise HTTPException(status_code=401, detail="User not found or inactive.")
        return VerifyResponse(
            valid=True,
            username=user["username"],
            user_id=str(user["_id"]),
            role=user["role"],
        )
    except JWTError as exc:
        raise HTTPException(status_code=401, detail=f"Invalid or expired token: {exc}")


@app.get("/auth/me", response_model=UserInfo, summary="Get current user info")
def get_me(token: str = Query(..., description="The JWT")):
    try:
        payload = decode_token(token)
        user = _find_user(payload.get("sub", ""))
        if not user:
            raise HTTPException(status_code=404, detail="User not found.")
        return UserInfo(
            id=str(user["_id"]),
            username=user["username"],
            email=user["email"],
            role=user["role"],
            is_active=user.get("is_active", True),
            created_by=user.get("created_by"),
        )
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token.")


@app.get("/health", summary="Health check")
def health():
    return {"status": "ok", "service": "auth"}
