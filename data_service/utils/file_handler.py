"""
data_service/utils/file_handler.py
====================================
All CSV / Excel read-write operations.

Rules:
  • Each category maps to  DATA_DIR/<category>.csv
  • Upload to existing category → append rows
  • Upload to new category      → create file
  • Every uploaded row gets:  added_by, added_by_role, uploaded_at
  • row_id is the 0-based integer index (re-inserted on read, not stored)
"""
import shared._path_setup

import io
import os
from datetime import datetime
from pathlib import Path
from typing import Optional

import pandas as pd

from shared.config import DATA_DIR


# ── Helpers ───────────────────────────────────────────────────────────────────

def _ensure_data_dir() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def get_category_path(category: str) -> Path:
    safe = category.lower().strip().replace(" ", "_")
    return DATA_DIR / f"{safe}.csv"


def category_exists(category: str) -> bool:
    return get_category_path(category).exists()


def list_categories() -> list:
    _ensure_data_dir()
    return [f.stem for f in sorted(DATA_DIR.glob("*.csv"))]


# ── Read ──────────────────────────────────────────────────────────────────────

def read_category_data(category: str) -> Optional[pd.DataFrame]:
    path = get_category_path(category)
    if not path.exists():
        return None
    df = pd.read_csv(path)
    df.insert(0, "row_id", range(len(df)))   # inject ephemeral row_id
    return df


# ── Upload / Append ───────────────────────────────────────────────────────────

def upload_data(
    file_content: bytes,
    filename: str,
    category: str,
    added_by: str,
    added_by_role: str,
) -> dict:
    _ensure_data_dir()

    ext = os.path.splitext(filename)[1].lower()
    if ext == ".csv":
        df_new = pd.read_csv(io.BytesIO(file_content))
    elif ext in (".xlsx", ".xls"):
        df_new = pd.read_excel(io.BytesIO(file_content))
    else:
        raise ValueError(f"Unsupported format '{ext}'. Allowed: .csv, .xlsx, .xls")

    if df_new.empty:
        raise ValueError("Uploaded file has no data rows.")

    # Remove any metadata cols the upload might already contain
    meta = {"added_by", "added_by_role", "uploaded_at", "row_id"}
    df_new = df_new.drop(columns=[c for c in meta if c in df_new.columns])

    # Attach metadata
    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    df_new["added_by"]      = added_by
    df_new["added_by_role"] = added_by_role
    df_new["uploaded_at"]   = now

    path = get_category_path(category)
    if path.exists():
        df_existing = pd.read_csv(path)
        df_out = pd.concat([df_existing, df_new], ignore_index=True)
        df_out.to_csv(path, index=False)
        return {"action": "appended", "category": category,
                "rows_added": len(df_new), "total_rows": len(df_out)}
    else:
        df_new.to_csv(path, index=False)
        return {"action": "created", "category": category,
                "rows_added": len(df_new), "total_rows": len(df_new)}


# ── Update ────────────────────────────────────────────────────────────────────

def update_row(category: str, row_id: int, updates: dict) -> dict:
    path = get_category_path(category)
    if not path.exists():
        raise FileNotFoundError(f"Category '{category}' does not exist.")

    df = pd.read_csv(path)
    if row_id < 0 or row_id >= len(df):
        raise IndexError(f"row_id {row_id} out of range (0–{len(df)-1}).")

    protected = {"added_by", "added_by_role", "uploaded_at"}
    for col, val in updates.items():
        if col in protected:
            continue
        if col not in df.columns:
            raise KeyError(f"Column '{col}' not found in category '{category}'.")
        df.at[row_id, col] = val

    df.to_csv(path, index=False)
    return {"row_id": row_id, **df.iloc[row_id].to_dict()}


# ── Delete ────────────────────────────────────────────────────────────────────

def delete_row(category: str, row_id: int) -> dict:
    path = get_category_path(category)
    if not path.exists():
        raise FileNotFoundError(f"Category '{category}' does not exist.")

    df = pd.read_csv(path)
    if row_id < 0 or row_id >= len(df):
        raise IndexError(f"row_id {row_id} out of range (0–{len(df)-1}).")

    deleted = {"row_id": row_id, **df.iloc[row_id].to_dict()}
    df = df.drop(index=row_id).reset_index(drop=True)
    df.to_csv(path, index=False)
    return deleted
