import os
from pathlib import Path

# Project root (rbac_system/)
BASE_DIR = Path(__file__).resolve().parent.parent

# JWT Settings
SECRET_KEY = os.getenv("SECRET_KEY", "super-secret-rbac-key-change-in-production-min-32-chars!!")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "480"))  # 8 hours

# Database
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{BASE_DIR}/rbac.db")

# Data directory where CSV files are stored
DATA_DIR = BASE_DIR / "data"

# Predefined categories shown in UI
PREDEFINED_CATEGORIES = ["salon", "supermarket", "restaurant", "pharmacy", "electronics"]

# Valid roles
VALID_ROLES = ["manager", "salesperson", "hr"]
