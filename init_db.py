#!/usr/bin/env python3
"""
init_db.py
==========
Run once to bootstrap the database with:
  • Roles: manager, salesperson, hr
  • Three default users (one per role)
  • Copies sample salon.csv to the data directory if not already present

Usage:
    cd rbac_system/
    python init_db.py
"""

import sys
import os
import shutil
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from shared.database import engine, SessionLocal
from shared.models import Base, Role, User
from shared.security import get_password_hash
from shared.config import DATA_DIR, VALID_ROLES

DEFAULT_USERS = [
    {
        "username": "manager_admin",
        "email": "manager@company.com",
        "password": "Manager@2024",
        "role": "manager",
    },
    {
        "username": "hr_admin",
        "email": "hr@company.com",
        "password": "HRAdmin@2024",
        "role": "hr",
    },
    {
        "username": "sales_john",
        "email": "john.sales@company.com",
        "password": "Sales@2024",
        "role": "salesperson",
    },
]


def init():
    print("🔧  Creating database tables …")
    Base.metadata.create_all(bind=engine)

    db = SessionLocal()

    # ── Roles ─────────────────────────────────────────────────────────────────
    print("🔧  Seeding roles …")
    for role_name in VALID_ROLES:
        if not db.query(Role).filter(Role.name == role_name).first():
            db.add(Role(name=role_name))
    db.commit()

    # ── Default users ──────────────────────────────────────────────────────────
    print("🔧  Seeding default users …")
    for u in DEFAULT_USERS:
        if db.query(User).filter(User.username == u["username"]).first():
            print(f"    ⚠️   User '{u['username']}' already exists — skipped.")
            continue
        role = db.query(Role).filter(Role.name == u["role"]).first()
        db.add(
            User(
                username=u["username"],
                email=u["email"],
                hashed_password=get_password_hash(u["password"]),
                role_id=role.id,
                created_by="system",
            )
        )
        print(f"    ✅  Created user '{u['username']}' with role '{u['role']}'.")
    db.commit()
    db.close()

    # ── Data directory ─────────────────────────────────────────────────────────
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    print(f"\n✅  Database ready.  Data directory: {DATA_DIR}")
    print("\n📋  Default credentials:")
    for u in DEFAULT_USERS:
        print(f"    role={u['role']:12s}  username={u['username']:18s}  password={u['password']}")


if __name__ == "__main__":
    init()
