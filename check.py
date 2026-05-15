"""Pre-flight check. Run: python check.py"""
import shared._path_setup  # must be first

print("=" * 58)
print("  RBAC System – Pre-flight Check")
print("=" * 58)

errors = []

def ok(label): print(f"  OK   {label}")
def fail(label, e): print(f"  FAIL {label}: {e}"); errors.append(e)

try:
    from shared.config import SECRET_KEY, DATABASE_URL, PREDEFINED_CATEGORIES
    ok(f"shared.config  (categories: {PREDEFINED_CATEGORIES})")
except Exception as e: fail("shared.config", e)

try:
    from shared.database import SessionLocal
    from shared.models import User, Role
    db = SessionLocal()
    users = db.query(User).all()
    if not users:
        print("  WARN database is empty — run: python init_db.py")
    else:
        for u in users:
            ok(f"db user  {u.username:20s}  role={u.role.name}")
    db.close()
except Exception as e: fail("database", e)

try:
    from shared.security import create_access_token, decode_token
    t = create_access_token({"sub": "test", "role": "manager", "user_id": 0})
    assert decode_token(t)["sub"] == "test"
    ok("JWT encode/decode")
except Exception as e: fail("JWT", e)

try:
    from auth_service.main import app as auth_app
    routes = [r.path for r in auth_app.routes]
    assert "/auth/login" in routes
    ok(f"auth_service  routes={routes}")
except Exception as e: fail("auth_service", e)

try:
    from data_service.main import app as data_app
    routes = [r.path for r in data_app.routes]
    assert "/data/upload" in routes
    ok(f"data_service  routes={[r for r in routes if not r.startswith('/openapi')]}")
except Exception as e: fail("data_service", e)

try:
    from data_service.utils.file_handler import list_categories, read_category_data
    cats = list_categories()
    ok(f"data dir  (categories: {cats})")
    if "salon" in cats:
        df = read_category_data("salon")
        ok(f"salon.csv  ({len(df)} rows)")
except Exception as e: fail("data dir", e)

print("=" * 58)
if errors:
    print(f"  {len(errors)} error(s) — fix before starting.")
else:
    print("  All checks passed!")
    print()
    print("  Terminal 1:  python run_auth.py")
    print("  Terminal 2:  python run_data.py")
    print()
    print("  Auth Swagger: http://localhost:8001/docs")
    print("  Data Swagger: http://localhost:8000/docs")
print("=" * 58)
