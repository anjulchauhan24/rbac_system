"""
data_service/utils/file_handler.py
====================================
All CSV / Excel read-write operations backed by MongoDB.

Rules:
  • Each category maps to a MongoDB collection in rbac_data_db
  • Upload to existing category → appends documents
  • Upload to new category      → creates collection implicitly
  • Every uploaded document gets: added_by, added_by_role, uploaded_at
  • Documents are identified by MongoDB _id (returned as string "id")
  • Search by any field using regex (case-insensitive)
  • Download converts collection → CSV in-memory (no file on disk)
"""
import io
import os
from datetime import datetime
from typing import Optional, List, Tuple          # ← fixed: use typing module for 3.8 compat

import pandas as pd
from bson import ObjectId
from bson.errors import InvalidId
from pymongo import ReturnDocument

from data_service.database import get_data_db


# ── Internal helpers ──────────────────────────────────────────────────────────

def _col(category: str):
    """Return the MongoDB collection for a category."""
    safe = category.lower().strip().replace(" ", "_")
    return get_data_db()[safe]


def _serialize(docs: List[dict]) -> List[dict]:   # ← fixed: List[dict] not list[dict]
    """Convert ObjectId → string 'id', and scrub NaN floats → None for JSON safety."""
    for d in docs:
        d["id"] = str(d.pop("_id"))
        # float('nan') is not valid JSON — replace with None
        for k, v in list(d.items()):
            if isinstance(v, float) and v != v:   # NaN is the only float where v != v
                d[k] = None
    return docs


def _parse_oid(doc_id: str) -> ObjectId:
    try:
        return ObjectId(doc_id)
    except (InvalidId, TypeError):
        raise ValueError(f"Invalid document ID '{doc_id}'.")


# ── Category helpers ──────────────────────────────────────────────────────────

def list_categories() -> List[str]:               # ← fixed: List[str] not list[str]
    """List all data categories (MongoDB collections), excluding system ones."""
    db = get_data_db()
    return sorted([
        name for name in db.list_collection_names()
        if name != "change_requests" and not name.startswith("system.")
    ])


def category_exists(category: str) -> bool:
    return _col(category).count_documents({}) > 0


def get_field_names(category: str) -> List[str]:  # ← fixed: List[str] not list[str]
    """Return column names by inspecting the first document."""
    doc = _col(category).find_one({}, {"_id": 0,
                                        "added_by": 0,
                                        "added_by_role": 0,
                                        "uploaded_at": 0})
    return list(doc.keys()) if doc else []


# ── Upload / Append ───────────────────────────────────────────────────────────

def upload_data(
    file_content: bytes,
    filename: str,
    category: str,
    added_by: str,
    added_by_role: str,
) -> dict:
    """Parse CSV/Excel and insert rows as MongoDB documents."""
    ext = os.path.splitext(filename)[1].lower()
    if ext == ".csv":
        df = pd.read_csv(io.BytesIO(file_content))
    elif ext in (".xlsx", ".xls"):
        df = pd.read_excel(io.BytesIO(file_content))
    else:
        raise ValueError(f"Unsupported format '{ext}'. Allowed: .csv, .xlsx, .xls")

    if df.empty:
        raise ValueError("Uploaded file has no data rows.")

    # Strip any pre-existing metadata columns
    meta = {"added_by", "added_by_role", "uploaded_at"}
    df = df.drop(columns=[c for c in meta if c in df.columns], errors="ignore")

    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    records = df.to_dict(orient="records")

    # NaN → None at the dict level.
    # df.where() cannot replace NaN in float-typed columns (pandas keeps NaN as the
    # sentinel for missing floats), so we must clean after to_dict() instead.
    for rec in records:
        for k, v in list(rec.items()):
            if isinstance(v, float) and v != v:   # NaN is the only float where v != v
                rec[k] = None
        rec["added_by"]      = added_by
        rec["added_by_role"] = added_by_role
        rec["uploaded_at"]   = now

    col = _col(category)
    existing = col.count_documents({})
    col.insert_many(records)

    action = "appended" if existing > 0 else "created"
    return {
        "action":     action,
        "category":   category,
        "rows_added": len(records),
        "total_rows": existing + len(records),
    }


# ── Read (paginated) ──────────────────────────────────────────────────────────

def read_category_data(
    category: str,
    skip: int = 0,
    limit: int = 50,
) -> Tuple[List[dict], int]:                      # ← fixed: Tuple[List[...]] not tuple[list[...]]
    """
    Return (documents, total_count) for a category.
    Documents include 'id' (string) instead of '_id'.
    """
    col = _col(category)
    total = col.count_documents({})
    docs  = list(col.find({}).skip(skip).limit(limit))
    return _serialize(docs), total


# ── Search ────────────────────────────────────────────────────────────────────

def search_data(
    category: str,
    q: str,
    field: Optional[str] = None,
    skip: int = 0,
    limit: int = 50,
) -> Tuple[List[dict], int]:                      # ← fixed: Tuple[List[...]] not tuple[list[...]]
    """
    Case-insensitive regex search.

    • field=None   → searches every string-valued field in the collection
    • field=<name> → searches only that field
    """
    col = _col(category)

    if field:
        query: dict = {field: {"$regex": q, "$options": "i"}}
    else:
        # Auto-detect string fields from first document
        sample = col.find_one({})
        if not sample:
            return [], 0
        text_fields = [
            k for k, v in sample.items()
            if k != "_id" and isinstance(v, str)
        ]
        if not text_fields:
            return [], 0
        query = {"$or": [{f: {"$regex": q, "$options": "i"}} for f in text_fields]}

    total = col.count_documents(query)
    docs  = list(col.find(query).skip(skip).limit(limit))
    return _serialize(docs), total


# ── Download as CSV ───────────────────────────────────────────────────────────

def get_all_as_csv(category: str) -> str:
    """
    Fetch every document in the collection and return a CSV string.
    The '_id' column is dropped so the CSV is clean and re-uploadable.
    """
    docs = list(_col(category).find({}))
    if not docs:
        return ""
    for d in docs:
        d.pop("_id")
    df = pd.DataFrame(docs)
    return df.to_csv(index=False)


# ── Update ────────────────────────────────────────────────────────────────────

def update_document(category: str, doc_id: str, updates: dict) -> dict:
    """Update fields of a single document identified by its MongoDB _id string."""
    protected = {"_id", "id", "added_by", "added_by_role", "uploaded_at"}
    clean = {k: v for k, v in updates.items() if k not in protected}
    if not clean:
        raise ValueError("No valid fields to update (protected fields were filtered out).")

    col     = _col(category)
    oid     = _parse_oid(doc_id)
    updated = col.find_one_and_update(
        {"_id": oid},
        {"$set": clean},
        return_document=ReturnDocument.AFTER,
    )
    if updated is None:
        raise KeyError(f"Document '{doc_id}' not found in category '{category}'.")
    return _serialize([updated])[0]


# ── Delete ────────────────────────────────────────────────────────────────────

def delete_document(category: str, doc_id: str) -> dict:
    """Delete a single document and return it.

    Args:
        category (str): The category to delete
        doc_id (str): The document to delete

    Returns:
        serialized deleted document

    Raises:
        KeyError: If document does not exist in category"""
    col = _col(category)
    oid = _parse_oid(doc_id)
    doc = col.find_one({"_id": oid})
    if doc is None:
        raise KeyError(f"Document '{doc_id}' not found in category '{category}'.")
    col.delete_one({"_id": oid})
    return _serialize([doc])[0]