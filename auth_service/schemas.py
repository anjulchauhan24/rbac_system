from pydantic import BaseModel
from typing import Optional


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str
    role: str
    user_id: int


class VerifyResponse(BaseModel):
    valid: bool
    username: str
    user_id: int
    role: str


class UserInfo(BaseModel):
    id: int
    username: str
    email: str
    role: str
    is_active: bool
    created_by: Optional[str] = None
