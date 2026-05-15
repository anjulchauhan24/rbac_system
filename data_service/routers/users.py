"""
Users Router  –  /users/*
=========================

Permissions:
  HR      → POST /users/           (create user)
            GET  /users/           (list all)
            GET  /users/{id}       (get one)
            PATCH /users/{id}/toggle-active   (activate / deactivate)
  Manager → GET  /users/           (list all, read-only)
            GET  /users/{id}
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session
from typing import Optional

from shared.database import get_db
from shared.models import User, Role
from shared.security import get_password_hash
from shared.config import VALID_ROLES
from data_service.dependencies import get_current_user, require_roles

router = APIRouter(prefix="/users", tags=["User Management"])


# ── Pydantic schemas ──────────────────────────────────────────────────────────

class CreateUserRequest(BaseModel):
    username: str
    email: str
    password: str
    role: str   # "salesperson" | "hr" | "manager"


class UpdateUserRequest(BaseModel):
    email: Optional[str] = None
    password: Optional[str] = None
    role: Optional[str] = None


class UserResponse(BaseModel):
    id: int
    username: str
    email: str
    role: str
    is_active: bool
    created_by: Optional[str] = None


# ── Routes ────────────────────────────────────────────────────────────────────

@router.post("/", response_model=UserResponse, summary="HR: create a new user")
def create_user(
    body: CreateUserRequest,
    current_user: User = Depends(require_roles("hr")),
    db: Session = Depends(get_db),
):
    if body.role not in VALID_ROLES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid role '{body.role}'. Valid roles: {', '.join(VALID_ROLES)}",
        )
    if db.query(User).filter(User.username == body.username).first():
        raise HTTPException(status_code=409, detail=f"Username '{body.username}' is already taken.")
    if db.query(User).filter(User.email == body.email).first():
        raise HTTPException(status_code=409, detail=f"Email '{body.email}' is already registered.")

    role_obj = db.query(Role).filter(Role.name == body.role).first()
    if not role_obj:
        raise HTTPException(status_code=500, detail=f"Role '{body.role}' not found in DB. Run init_db.py.")

    new_user = User(
        username=body.username,
        email=body.email,
        hashed_password=get_password_hash(body.password),
        role_id=role_obj.id,
        created_by=current_user.username,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    return UserResponse(
        id=new_user.id,
        username=new_user.username,
        email=new_user.email,
        role=new_user.role.name,
        is_active=new_user.is_active,
        created_by=new_user.created_by,
    )


@router.get("/", response_model=list[UserResponse], summary="HR / Manager: list all users")
def list_users(
    current_user: User = Depends(require_roles("hr", "manager")),
    db: Session = Depends(get_db),
):
    users = db.query(User).order_by(User.id).all()
    return [
        UserResponse(
            id=u.id,
            username=u.username,
            email=u.email,
            role=u.role.name,
            is_active=u.is_active,
            created_by=u.created_by,
        )
        for u in users
    ]


@router.get("/{user_id}", response_model=UserResponse, summary="HR / Manager: get one user")
def get_user(
    user_id: int,
    current_user: User = Depends(require_roles("hr", "manager")),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail=f"User #{user_id} not found.")
    return UserResponse(
        id=user.id,
        username=user.username,
        email=user.email,
        role=user.role.name,
        is_active=user.is_active,
        created_by=user.created_by,
    )


@router.patch("/{user_id}/toggle-active", summary="HR: activate or deactivate a user account")
def toggle_active(
    user_id: int,
    current_user: User = Depends(require_roles("hr")),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail=f"User #{user_id} not found.")
    if user.id == current_user.id:
        raise HTTPException(status_code=400, detail="You cannot deactivate your own account.")

    user.is_active = not user.is_active
    db.commit()
    return {
        "message": f"User '{user.username}' is now {'active' if user.is_active else 'inactive'}.",
        "user_id": user.id,
        "is_active": user.is_active,
    }


@router.put("/{user_id}", response_model=UserResponse, summary="HR: update user email, password, or role")
def update_user(
    user_id: int,
    body: UpdateUserRequest,
    current_user: User = Depends(require_roles("hr")),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail=f"User #{user_id} not found.")

    if body.email:
        existing = db.query(User).filter(User.email == body.email, User.id != user_id).first()
        if existing:
            raise HTTPException(status_code=409, detail="Email already in use by another account.")
        user.email = body.email

    if body.password:
        user.hashed_password = get_password_hash(body.password)

    if body.role:
        if body.role not in VALID_ROLES:
            raise HTTPException(status_code=400, detail=f"Invalid role '{body.role}'.")
        role_obj = db.query(Role).filter(Role.name == body.role).first()
        user.role_id = role_obj.id

    db.commit()
    db.refresh(user)

    return UserResponse(
        id=user.id,
        username=user.username,
        email=user.email,
        role=user.role.name,
        is_active=user.is_active,
        created_by=user.created_by,
    )
