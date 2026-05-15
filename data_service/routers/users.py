"""Users Router  –  /users/*"""
import shared._path_setup  # must be first

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from typing import Optional

from shared.database import get_db
from shared.models import User, Role
from shared.security import get_password_hash
from shared.config import VALID_ROLES
from data_service.dependencies import get_current_user, require_roles

router = APIRouter(prefix="/users", tags=["User Management"])

class CreateUserRequest(BaseModel):
    username: str
    email: str
    password: str
    role: str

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

@router.post("/", response_model=UserResponse, summary="HR: create a new user")
def create_user(body: CreateUserRequest,
                current_user: User = Depends(require_roles("hr")),
                db: Session = Depends(get_db)):
    if body.role not in VALID_ROLES:
        raise HTTPException(status_code=400, detail=f"Invalid role '{body.role}'. Valid: {', '.join(VALID_ROLES)}")
    if db.query(User).filter(User.username == body.username).first():
        raise HTTPException(status_code=409, detail=f"Username '{body.username}' taken.")
    if db.query(User).filter(User.email == body.email).first():
        raise HTTPException(status_code=409, detail=f"Email '{body.email}' already registered.")
    role_obj = db.query(Role).filter(Role.name == body.role).first()
    if not role_obj:
        raise HTTPException(status_code=500, detail="Role not found in DB. Run init_db.py.")
    u = User(username=body.username, email=body.email,
             hashed_password=get_password_hash(body.password),
             role_id=role_obj.id, created_by=current_user.username)
    db.add(u)
    db.commit()
    db.refresh(u)
    return UserResponse(id=u.id, username=u.username, email=u.email,
                        role=u.role.name, is_active=u.is_active, created_by=u.created_by)

@router.get("/", response_model=list[UserResponse], summary="HR/Manager: list all users")
def list_users(current_user: User = Depends(require_roles("hr", "manager")),
               db: Session = Depends(get_db)):
    return [UserResponse(id=u.id, username=u.username, email=u.email, role=u.role.name,
                         is_active=u.is_active, created_by=u.created_by)
            for u in db.query(User).order_by(User.id).all()]

@router.get("/{user_id}", response_model=UserResponse, summary="HR/Manager: get one user")
def get_user(user_id: int,
             current_user: User = Depends(require_roles("hr", "manager")),
             db: Session = Depends(get_db)):
    u = db.query(User).filter(User.id == user_id).first()
    if not u:
        raise HTTPException(status_code=404, detail=f"User #{user_id} not found.")
    return UserResponse(id=u.id, username=u.username, email=u.email, role=u.role.name,
                        is_active=u.is_active, created_by=u.created_by)

@router.patch("/{user_id}/toggle-active", summary="HR: activate/deactivate a user")
def toggle_active(user_id: int,
                  current_user: User = Depends(require_roles("hr")),
                  db: Session = Depends(get_db)):
    u = db.query(User).filter(User.id == user_id).first()
    if not u:
        raise HTTPException(status_code=404, detail=f"User #{user_id} not found.")
    if u.id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot deactivate your own account.")
    u.is_active = not u.is_active
    db.commit()
    return {"message": f"User '{u.username}' is now {'active' if u.is_active else 'inactive'}.",
            "user_id": u.id, "is_active": u.is_active}

@router.put("/{user_id}", response_model=UserResponse, summary="HR: update email/password/role")
def update_user(user_id: int, body: UpdateUserRequest,
                current_user: User = Depends(require_roles("hr")),
                db: Session = Depends(get_db)):
    u = db.query(User).filter(User.id == user_id).first()
    if not u:
        raise HTTPException(status_code=404, detail=f"User #{user_id} not found.")
    if body.email:
        if db.query(User).filter(User.email == body.email, User.id != user_id).first():
            raise HTTPException(status_code=409, detail="Email in use by another account.")
        u.email = body.email
    if body.password:
        u.hashed_password = get_password_hash(body.password)
    if body.role:
        if body.role not in VALID_ROLES:
            raise HTTPException(status_code=400, detail=f"Invalid role '{body.role}'.")
        u.role_id = db.query(Role).filter(Role.name == body.role).first().id
    db.commit()
    db.refresh(u)
    return UserResponse(id=u.id, username=u.username, email=u.email, role=u.role.name,
                        is_active=u.is_active, created_by=u.created_by)
