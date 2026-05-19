"""MongoDB clients — shared by both services.

Two separate databases:
  rbac_auth_db  → users (roles, permissions)
  rbac_data_db  → change_requests (business data workflow)
"""
import shared._path_setup

from pymongo import MongoClient, ASCENDING
from pymongo.database import Database
from shared.config import MONGODB_URL, MONGODB_AUTH_DB_NAME, MONGODB_DATA_DB_NAME

_client: MongoClient | None = None


def get_client() -> MongoClient:
    global _client
    if _client is None:
        _client = MongoClient(MONGODB_URL)
    return _client


def get_auth_db() -> Database:
    """Users, roles, and permissions database."""
    return get_client()[MONGODB_AUTH_DB_NAME]


def get_data_db() -> Database:
    """Change requests and business data workflow database."""
    return get_client()[MONGODB_DATA_DB_NAME]


def ensure_indexes() -> None:
    """Create indexes idempotently on both databases."""
    auth_db = get_auth_db()
    data_db = get_data_db()

    # Drop and recreate to avoid conflicts from previous schema versions
    try:
        auth_db.users.drop_index("username_1")
    except Exception:
        pass
    try:
        auth_db.users.drop_index("email_1")
    except Exception:
        pass

    auth_db.users.create_index(
        [("username", ASCENDING)], unique=True, sparse=True, name="username_1"
    )
    auth_db.users.create_index(
        [("email", ASCENDING)], unique=True, sparse=True, name="email_1"
    )
    data_db.change_requests.create_index([("status", ASCENDING)])
    data_db.change_requests.create_index([("requester_username", ASCENDING)])
