#!/usr/bin/env python3
"""
init_db.py
==========
Bootstrap MongoDB with default users.
Run once before starting the services:

    python init_db.py
"""
import shared._path_setup

from datetime import datetime
from shared.database import get_auth_db, get_data_db, ensure_indexes
from shared.security import get_password_hash
from shared.config import DATA_DIR, VALID_ROLES

DEFAULT_USERS = [
    {
        "username": "manager_admin",
        "email":    "manager@company.com",
        "password": "Manager@2024",
        "role":     "manager",
    },
    {
        "username": "hr_admin",
        "email":    "hr@company.com",
        "password": "HRAdmin@2024",
        "role":     "hr",
    },
    {
        "username": "sales_john",
        "email":    "john.sales@company.com",
        "password": "Sales@2024",
        "role":     "salesperson",
    },
]


def init():
    print("Connecting to MongoDB...")
    db = get_auth_db()
    db.command("ping")   # will raise if MongoDB is not running
    print(f"Connected to database: '{db.name}'")

    print("\nCreating indexes...")
    ensure_indexes()
    print("Indexes ready.")

    print("\nSeeding default users...")
    for u in DEFAULT_USERS:
        if db.users.find_one({"username": u["username"]}):
            print(f"  [skip]  '{u['username']}' already exists")
            continue
        db.users.insert_one({
            "username":        u["username"],
            "email":           u["email"],
            "hashed_password": get_password_hash(u["password"]),
            "role":            u["role"],
            "is_active":       True,
            "created_at":      datetime.utcnow(),
            "created_by":      "system",
        })
        print(f"  [ok]    created '{u['username']}'  role={u['role']}")

    DATA_DIR.mkdir(parents=True, exist_ok=True)

    print("\n" + "=" * 50)
    print("  Default Credentials")
    print("=" * 50)
    for u in DEFAULT_USERS:
        print(f"  {u['role']:12s}  {u['username']:20s}  {u['password']}")
    print("=" * 50)
    data_db = get_data_db()
    print(f"\n  Auth DB  ({db.name})   : {db.list_collection_names()}")
    print(f"  Data DB  ({data_db.name})  : {data_db.list_collection_names()}")
    print("\nDone! Start the services:")
    print("  python run_auth.py   ← Terminal 1")
    print("  python run_data.py   ← Terminal 2")


if __name__ == "__main__":
    init()
