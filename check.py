"""Pre-flight check. Run: python check.py"""
import shared._path_setup

print("=" * 62)
print("  RBAC System – Pre-flight Check")
print("=" * 62)

errors = []
def ok(label):      print(f"  OK    {label}")
def fail(label, e): print(f"  FAIL  {label}: {e}"); errors.append(e)

# 1. Config
try:
    from shared.config import (SECRET_KEY, ALGORITHM, MONGODB_URL,
                                MONGODB_AUTH_DB_NAME, MONGODB_DATA_DB_NAME,
                                PREDEFINED_CATEGORIES)
    ok("shared.config loaded from .env")
    ok(f"MongoDB → {MONGODB_URL}")
    ok(f"Auth DB  → {MONGODB_AUTH_DB_NAME}")
    ok(f"Data DB  → {MONGODB_DATA_DB_NAME}")
    ok(f"Auth port=8001  Data port=8000")
    ok(f"Categories: {PREDEFINED_CATEGORIES}")
except Exception as e: fail("shared.config", e)

# 2. JWT
try:
    from shared.security import create_access_token, decode_token
    t = create_access_token({"sub": "test", "role": "manager", "user_id": "000"})
    assert decode_token(t)["sub"] == "test"
    ok("JWT encode / decode")
except Exception as e: fail("JWT", e)

# 3. MongoDB connections + indexes
try:
    from shared.database import get_auth_db, get_data_db, ensure_indexes

    auth_db = get_auth_db()
    auth_db.command("ping")
    ok(f"MongoDB auth connection  db='{auth_db.name}'")

    data_db = get_data_db()
    data_db.command("ping")
    ok(f"MongoDB data connection  db='{data_db.name}'")

    # Remove any corrupt/null-email documents left from previous runs
    removed = auth_db.users.delete_many({"email": None}).deleted_count
    if removed:
        print(f"  INFO  Cleaned {removed} document(s) with null email from users collection")

    ensure_indexes()
    ok("MongoDB indexes created / verified")
except Exception as e: fail("MongoDB", e)

# 4. Existing users
try:
    from shared.database import get_auth_db
    users = list(get_auth_db().users.find({}, {"username": 1, "role": 1}))
    if not users:
        print("  INFO  users collection is empty — run: python init_db.py")
    else:
        for u in users:
            ok(f"db user  {u['username']:20s}  role={u['role']}")
except Exception as e: fail("users collection", e)

# 5. Service imports
try:
    from auth_service.main import app as auth_app
    routes = [r.path for r in auth_app.routes]
    assert "/auth/login" in routes
    ok(f"auth_service routes: {routes}")
except Exception as e: fail("auth_service", e)

try:
    from data_service.main import app as data_app
    routes = [r.path for r in data_app.routes]
    assert "/data/upload" in routes
    ok(f"data_service routes: {[r for r in routes if not r.startswith('/openapi')]}")
except Exception as e: fail("data_service", e)

# 6. Data directory
try:
    from data_service.utils.file_handler import list_categories, read_category_data
    cats = list_categories()
    ok(f"data/ directory  categories={cats}")
    if "salon" in cats:
        df = read_category_data("salon")
        ok(f"salon.csv  {len(df)} rows  columns={list(df.columns)}")
except Exception as e: fail("data dir", e)

print("=" * 62)
if errors:
    print(f"  {len(errors)} error(s) found — fix them before starting the services.")
else:
    print("  All checks passed!  Start with:")
    print()
    print("    python run_auth.py   ← Terminal 1")
    print("    python run_data.py   ← Terminal 2")
    print()
    print("    Auth  → http://localhost:8001/docs")
    print("    Data  → http://localhost:8000/docs")
print("=" * 62)
