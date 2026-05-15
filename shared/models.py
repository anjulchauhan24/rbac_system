from sqlalchemy import (
    Column, Integer, String, Boolean,
    ForeignKey, DateTime, Text
)
from sqlalchemy.orm import relationship, declarative_base
from datetime import datetime

Base = declarative_base()


class Role(Base):
    __tablename__ = "roles"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(50), unique=True, nullable=False)

    users = relationship("User", back_populates="role")

    def __repr__(self):
        return f"<Role name={self.name}>"


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(100), unique=True, nullable=False, index=True)
    email = Column(String(255), unique=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    role_id = Column(Integer, ForeignKey("roles.id"), nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    created_by = Column(String(100), nullable=True)   # username of creator (HR or system)

    role = relationship("Role", back_populates="users")
    change_requests = relationship(
        "ChangeRequest",
        back_populates="requester",
        foreign_keys="ChangeRequest.requester_id"
    )

    def __repr__(self):
        return f"<User username={self.username} role={self.role.name if self.role else None}>"


class ChangeRequest(Base):
    """
    Salesperson submits a change request when they want a row updated or deleted.
    A manager then approves or rejects the request, which triggers the actual action.
    """
    __tablename__ = "change_requests"

    id = Column(Integer, primary_key=True, index=True)
    requester_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    category = Column(String(100), nullable=False)          # which CSV category
    row_id = Column(Integer, nullable=False)                # row index in the CSV (0-based)
    action = Column(String(10), nullable=False)             # "delete" or "update"
    new_data = Column(Text, nullable=True)                  # JSON string with updated fields
    reason = Column(Text, nullable=True)                    # why the salesperson wants this change
    status = Column(String(20), default="pending")          # pending | approved | rejected
    created_at = Column(DateTime, default=datetime.utcnow)
    resolved_at = Column(DateTime, nullable=True)
    resolved_by = Column(Integer, ForeignKey("users.id"), nullable=True)

    requester = relationship("User", back_populates="change_requests", foreign_keys=[requester_id])

    def __repr__(self):
        return f"<ChangeRequest id={self.id} action={self.action} status={self.status}>"
