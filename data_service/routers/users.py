"""
Users Router  –  /users/*
=========================

Permissions:
  hr      → POST /         create user
             GET  /         list all users
             GET  /{id}     get one user
             PUT  /{id}     update email/password/role
             PATCH /{id}/toggle-active
  manager → GET  /         list all users (read-only)
             GET  /{id}     get one user   (read-only)
"""
import shared._path_setup

from datetime import datetime
from typing import Optional

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from shared.database import get_auth_db
from shared.security import get_password_hash
from shared.config import VALID_ROLES
from data_service.dependencies import require_roles

router = APIRouter(prefix="/users", tags=["User Management"])


# ── Schemas ───────────────────────────────────────────────────────────────────

class CreateUserRequest(BaseModel):
    username: str
    email:    str
    password: str
    role:     str   # "manager" | "salesperson" | "hr"


class UpdateUserRequest(BaseModel):
    email:    Optional[str] = None
    password: Optional[str] = None
    role:     Optional[str] = None


def _fmt(u: dict) -> dict:
    return {
        "id":         str(u["_id"]),
        "username":   u["username"],
        "email":      u["email"],
        "role":       u["role"],
        "is_active":  u.get("is_active", True),
        "created_by": u.get("created_by"),
        "created_at": str(u.get("created_at", "")),
    }


def _oid(user_id: str) -> ObjectId:
    try:
        return ObjectId(user_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid user ID format.")


# ── Routes ────────────────────────────────────────────────────────────────────

@router.post("/", summary="HR: create a new user")
def create_user(
    body: CreateUserRequest,
    current_user: dict = Depends(require_roles("hr")),
):
    db = get_auth_db()
    if body.role not in VALID_ROLES:
        raise HTTPException(status_code=400,
                            detail=f"Invalid role '{body.role}'. Valid: {', '.join(VALID_ROLES)}")
    if db.users.find_one({"username": body.username}):
        raise HTTPException(status_code=409, detail=f"Username '{body.username}' already taken.")
    if db.users.find_one({"email": body.email}):
        raise HTTPException(status_code=409, detail=f"Email '{body.email}' already registered.")

    doc = {
        "username":        body.username,
        "email":           body.email,
        "hashed_password": get_password_hash(body.password),
        "role":            body.role,
        "is_active":       True,
        "created_at":      datetime.utcnow(),
        "created_by":      current_user["username"],
    }
    result = db.users.insert_one(doc)
    doc["_id"] = result.inserted_id
    return _fmt(doc)


@router.get("/", summary="HR / Manager: list all users")
def list_users(current_user: dict = Depends(require_roles("hr", "manager"))):
    return [_fmt(u) for u in get_auth_db().users.find().sort("username", 1)]


@router.get("/{user_id}", summary="HR / Manager: get one user")
def get_user(
    user_id: str,
    current_user: dict = Depends(require_roles("hr", "manager")),
):
    u = get_auth_db().users.find_one({"_id": _oid(user_id)})
    if not u:
        raise HTTPException(status_code=404, detail=f"User '{user_id}' not found.")
    return _fmt(u)


@router.patch("/{user_id}/toggle-active", summary="HR: activate or deactivate a user")
def toggle_active(
    user_id: str,
    current_user: dict = Depends(require_roles("hr")),
):
    db = get_auth_db()
    if str(current_user["_id"]) == user_id:
        raise HTTPException(status_code=400, detail="Cannot deactivate your own account.")

    u = db.users.find_one({"_id": _oid(user_id)})
    if not u:
        raise HTTPException(status_code=404, detail="User not found.")

    new_status = not u.get("is_active", True)
    db.users.update_one({"_id": _oid(user_id)}, {"$set": {"is_active": new_status}})
    return {
        "message":  f"User '{u['username']}' is now {'active' if new_status else 'inactive'}.",
        "user_id":  user_id,
        "is_active": new_status,
    }


@router.put("/{user_id}", summary="HR: update email, password, or role")
def update_user(
    user_id: str,
    body: UpdateUserRequest,
    current_user: dict = Depends(require_roles("hr")),
):
    db  = get_auth_db()
    oid = _oid(user_id)
    u   = db.users.find_one({"_id": oid})
    if not u:
        raise HTTPException(status_code=404, detail="User not found.")

    updates = {}
    if body.email:
        if db.users.find_one({"email": body.email, "_id": {"$ne": oid}}):
            raise HTTPException(status_code=409, detail="Email already in use.")
        updates["email"] = body.email
    if body.password:
        updates["hashed_password"] = get_password_hash(body.password)
    if body.role:
        if body.role not in VALID_ROLES:
            raise HTTPException(status_code=400, detail=f"Invalid role '{body.role}'.")
        updates["role"] = body.role

    if updates:
        db.users.update_one({"_id": oid}, {"$set": updates})

    return _fmt(db.users.find_one({"_id": oid}))
