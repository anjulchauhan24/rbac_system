"""
CSV / Excel file handler for the data service.

Rules:
  • Every CSV lives at  DATA_DIR/<category>.csv
  • When uploading:
      - Category exists  → append rows; fill missing columns with NaN
      - Category missing → create new file
  • Three metadata columns are always appended:  added_by, added_by_role, uploaded_at
  • Row IDs are 0-based integer indices in the CSV.
"""

import io
import os
from datetime import datetime
from pathlib import Path
from typing import Optional

import pandas as pd

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
from shared.config import DATA_DIR


# ── Helpers ───────────────────────────────────────────────────────────────────

def _ensure_data_dir() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def get_category_path(category: str) -> Path:
    safe_name = category.lower().strip().replace(" ", "_")
    return DATA_DIR / f"{safe_name}.csv"


def category_exists(category: str) -> bool:
    return get_category_path(category).exists()


def list_categories() -> list[str]:
    _ensure_data_dir()
    return [f.stem for f in sorted(DATA_DIR.glob("*.csv"))]


# ── Read ──────────────────────────────────────────────────────────────────────

def read_category_data(category: str) -> Optional[pd.DataFrame]:
    path = get_category_path(category)
    if not path.exists():
        return None
    df = pd.read_csv(path)
    # Expose the row index so clients can reference it for update / delete
    df.insert(0, "row_id", range(len(df)))
    return df


# ── Upload / Append ───────────────────────────────────────────────────────────

def upload_data(
    file_content: bytes,
    filename: str,
    category: str,
    added_by: str,
    added_by_role: str,
) -> dict:
    """
    Parse the uploaded file and either append to an existing CSV or create a new one.
    Returns a summary dict.
    """
    _ensure_data_dir()

    ext = os.path.splitext(filename)[1].lower()
    if ext == ".csv":
        df_new = pd.read_csv(io.BytesIO(file_content))
    elif ext in (".xlsx", ".xls"):
        df_new = pd.read_excel(io.BytesIO(file_content))
    else:
        raise ValueError(f"Unsupported file format '{ext}'. Allowed: .csv, .xlsx, .xls")

    if df_new.empty:
        raise ValueError("The uploaded file contains no data rows.")

    # Drop any existing metadata cols from the upload (to avoid duplicates)
    meta_cols = {"added_by", "added_by_role", "uploaded_at", "row_id"}
    df_new = df_new.drop(columns=[c for c in meta_cols if c in df_new.columns])

    # Attach metadata
    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    df_new["added_by"] = added_by
    df_new["added_by_role"] = added_by_role
    df_new["uploaded_at"] = now

    path = get_category_path(category)

    if path.exists():
        df_existing = pd.read_csv(path)
        df_combined = pd.concat([df_existing, df_new], ignore_index=True)
        df_combined.to_csv(path, index=False)
        action = "appended"
        total_rows = len(df_combined)
    else:
        df_new.to_csv(path, index=False)
        action = "created"
        total_rows = len(df_new)

    return {
        "action": action,
        "category": category,
        "rows_added": len(df_new),
        "total_rows": total_rows,
    }


# ── Update ────────────────────────────────────────────────────────────────────

def update_row(category: str, row_id: int, updates: dict) -> dict:
    """
    Update specific fields of one row.  Only existing column names are updated.
    Returns the full updated row as a dict.
    """
    path = get_category_path(category)
    if not path.exists():
        raise FileNotFoundError(f"Category '{category}' does not exist.")

    df = pd.read_csv(path)
    if row_id < 0 or row_id >= len(df):
        raise IndexError(f"Row {row_id} is out of range (0–{len(df) - 1}).")

    # Protect metadata columns from being overwritten by the caller
    protected = {"added_by", "added_by_role", "uploaded_at"}
    for col, value in updates.items():
        if col in protected:
            continue
        if col not in df.columns:
            raise KeyError(f"Column '{col}' does not exist in category '{category}'.")
        df.at[row_id, col] = value

    df.to_csv(path, index=False)
    return {**{"row_id": row_id}, **df.iloc[row_id].to_dict()}


# ── Delete ────────────────────────────────────────────────────────────────────

def delete_row(category: str, row_id: int) -> dict:
    """
    Remove a row by its 0-based index.
    Returns the deleted row as a dict.
    """
    path = get_category_path(category)
    if not path.exists():
        raise FileNotFoundError(f"Category '{category}' does not exist.")

    df = pd.read_csv(path)
    if row_id < 0 or row_id >= len(df):
        raise IndexError(f"Row {row_id} is out of range (0–{len(df) - 1}).")

    deleted = {**{"row_id": row_id}, **df.iloc[row_id].to_dict()}
    df = df.drop(index=row_id).reset_index(drop=True)
    df.to_csv(path, index=False)
    return deleted
