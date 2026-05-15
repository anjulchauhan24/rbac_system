#!/usr/bin/env python3
"""Bootstrap DB with roles, default users. Run once: python init_db.py"""
import shared._path_setup  # must be first

from shared.database import engine, SessionLocal
from shared.models import Base, Role, User
from shared.security import get_password_hash
from shared.config import DATA_DIR, VALID_ROLES

DEFAULT_USERS = [
    {"username": "manager_admin", "email": "manager@company.com",
     "password": "Manager@2024", "role": "manager"},
    {"username": "hr_admin",      "email": "hr@company.com",
     "password": "HRAdmin@2024",  "role": "hr"},
    {"username": "sales_john",    "email": "john.sales@company.com",
     "password": "Sales@2024",    "role": "salesperson"},
]

def init():
    print("Creating tables...")
    Base.metadata.create_all(bind=engine)

    db = SessionLocal()

    print("Seeding roles...")
    for name in VALID_ROLES:
        if not db.query(Role).filter(Role.name == name).first():
            db.add(Role(name=name))
    db.commit()

    print("Seeding users...")
    for u in DEFAULT_USERS:
        if db.query(User).filter(User.username == u["username"]).first():
            print(f"  [skip] '{u['username']}' already exists")
            continue
        role = db.query(Role).filter(Role.name == u["role"]).first()
        db.add(User(username=u["username"], email=u["email"],
                    hashed_password=get_password_hash(u["password"]),
                    role_id=role.id, created_by="system"))
        print(f"  [ok]   created '{u['username']}' ({u['role']})")
    db.commit()
    db.close()

    DATA_DIR.mkdir(parents=True, exist_ok=True)

    print("\n=== Default Credentials ===")
    for u in DEFAULT_USERS:
        print(f"  {u['role']:12s}  {u['username']:20s}  {u['password']}")
    print("\nDone! Now run:")
    print("  python run_auth.py   (Terminal 1)")
    print("  python run_data.py   (Terminal 2)")

if __name__ == "__main__":
    init()
