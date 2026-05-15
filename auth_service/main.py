"""Auth Service  –  Port 8001"""
import shared._path_setup  # must be first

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

Base.metadata.create_all(bind=engine)

app = FastAPI(title="RBAC – Auth Service", version="1.0.0")
app.add_middleware(
    CORSMiddleware, allow_origins=["*"],
    allow_credentials=True, allow_methods=["*"], allow_headers=["*"],
)

@app.post("/auth/login", response_model=TokenResponse)
def login(credentials: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == credentials.username).first()
    if not user or not verify_password(credentials.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Invalid username or password.",
                            headers={"WWW-Authenticate": "Bearer"})
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is deactivated.")
    token = create_access_token(
        data={"sub": user.username, "user_id": user.id, "role": user.role.name},
        expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
    )
    return TokenResponse(access_token=token, username=user.username,
                         role=user.role.name, user_id=user.id)

@app.get("/auth/verify", response_model=VerifyResponse)
def verify_token(token: str = Query(...), db: Session = Depends(get_db)):
    try:
        payload = decode_token(token)
        username = payload.get("sub", "")
        if not username:
            raise HTTPException(status_code=401, detail="Token missing 'sub'.")
        user = db.query(User).filter(User.username == username, User.is_active == True).first()
        if not user:
            raise HTTPException(status_code=401, detail="User not found or inactive.")
        return VerifyResponse(valid=True, username=user.username,
                              user_id=user.id, role=user.role.name)
    except JWTError as exc:
        raise HTTPException(status_code=401, detail=f"Invalid token: {exc}")

@app.get("/auth/me", response_model=UserInfo)
def get_me(token: str = Query(...), db: Session = Depends(get_db)):
    try:
        payload = decode_token(token)
        user = db.query(User).filter(User.username == payload.get("sub", "")).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found.")
        return UserInfo(id=user.id, username=user.username, email=user.email,
                        role=user.role.name, is_active=user.is_active,
                        created_by=user.created_by)
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token.")

@app.get("/health")
def health():
    return {"status": "ok", "service": "auth", "port": 8001}
