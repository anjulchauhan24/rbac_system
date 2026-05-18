"""MongoDB client — shared by both services."""
import shared._path_setup

from pymongo import MongoClient, ASCENDING
from pymongo.database import Database
from shared.config import MONGODB_URL, MONGODB_DB_NAME

_client: MongoClient | None = None


def get_client() -> MongoClient:
    global _client
    if _client is None:
        _client = MongoClient(MONGODB_URL)
    return _client


def get_db() -> Database:
    return get_client()[MONGODB_DB_NAME]


def ensure_indexes() -> None:
    """
    Create indexes idempotently.
    sparse=True means documents with null/missing fields are excluded from
    the unique index — prevents E11000 duplicate key errors on null values.
    """
    db = get_db()

    # Drop and recreate to avoid conflicts from previous schema versions
    try:
        db.users.drop_index("username_1")
    except Exception:
        pass
    try:
        db.users.drop_index("email_1")
    except Exception:
        pass

    db.users.create_index(
        [("username", ASCENDING)], unique=True, sparse=True, name="username_1"
    )
    db.users.create_index(
        [("email", ASCENDING)], unique=True, sparse=True, name="email_1"
    )
    db.change_requests.create_index([("status", ASCENDING)])
    db.change_requests.create_index([("requester_username", ASCENDING)])
