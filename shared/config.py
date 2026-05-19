"""
shared/config.py
================
All configuration is loaded from the .env file.
No secrets are hardcoded here.
"""
import shared._path_setup

from pathlib import Path
from dotenv import load_dotenv
import os

# Project root = rbac_system/
BASE_DIR = Path(__file__).resolve().parent.parent

# Load .env from project root
load_dotenv(BASE_DIR / ".env")


# ── Secrets (all from .env) ───────────────────────────────────────────────────
SECRET_KEY                  = os.getenv("SECRET_KEY")
ALGORITHM                   = os.getenv("ALGORITHM")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "480"))

MONGODB_URL                 = os.getenv("MONGODB_URL")
MONGODB_AUTH_DB_NAME        = os.getenv("MONGODB_AUTH_DB_NAME")
MONGODB_DATA_DB_NAME        = os.getenv("MONGODB_DATA_DB_NAME")

AUTH_SERVICE_PORT           = int(os.getenv("AUTH_SERVICE_PORT", "8001"))
DATA_SERVICE_PORT           = int(os.getenv("DATA_SERVICE_PORT", "8000"))


# ── Startup validation ────────────────────────────────────────────────────────
_required = {
    "SECRET_KEY":            SECRET_KEY,
    "ALGORITHM":             ALGORITHM,
    "MONGODB_URL":           MONGODB_URL,
    "MONGODB_AUTH_DB_NAME":  MONGODB_AUTH_DB_NAME,
    "MONGODB_DATA_DB_NAME":  MONGODB_DATA_DB_NAME,
}
_missing = [k for k, v in _required.items() if not v]
if _missing:
    raise RuntimeError(
        f"Missing required environment variable(s): {', '.join(_missing)}\n"
        f"Make sure your .env file exists at: {BASE_DIR / '.env'}"
    )


# ── Non-secret app constants ──────────────────────────────────────────────────
DATA_DIR              = BASE_DIR / "data"
PREDEFINED_CATEGORIES = ["salon", "supermarket", "restaurant", "pharmacy", "electronics"]
VALID_ROLES           = ["manager", "salesperson", "hr"]
