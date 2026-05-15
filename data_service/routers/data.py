"""
Data Router  –  /data/*
=======================

Permissions summary
───────────────────
  Manager    → GET list, GET category, POST upload, PUT row, DELETE row,
                GET all change-requests, POST resolve change-request
  Salesperson→ GET list, GET category, POST upload,
                POST change-request (ask manager to update/delete),
                GET my change-requests
  HR         → GET list, GET category   (read-only on data)
"""

import json
import sys
import os
from datetime import datetime
from typing import Optional

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Query, Body
from pydantic import BaseModel
from sqlalchemy.orm import Session

from shared.database import get_db
from shared.models import User, ChangeRequest
from shared.config import PREDEFINED_CATEGORIES
from data_service.dependencies import get_current_user, require_roles
from data_service.utils.file_handler import (
    upload_data, read_category_data, update_row, delete_row,
    list_categories, category_exists, get_category_path,
)

router = APIRouter(prefix="/data", tags=["Data Management"])


# ── Pydantic schemas ──────────────────────────────────────────────────────────

class RowUpdateRequest(BaseModel):
    updates: dict


class ChangeRequestCreate(BaseModel):
    category: str
    row_id: int
    action: str          # "delete" or "update"
    reason: str
    new_data: Optional[dict] = None   # required when action == "update"


class ResolveDecision(BaseModel):
    decision: str        # "approved" or "rejected"


# ── Category / listing ────────────────────────────────────────────────────────

@router.get("/categories", summary="List predefined & existing categories")
def get_categories(current_user: User = Depends(get_current_user)):
    existing = list_categories()
    all_cats = sorted(set(PREDEFINED_CATEGORIES + existing))
    return {
        "predefined": PREDEFINED_CATEGORIES,
        "existing_files": existing,
        "all": all_cats,
        "note": "Use category='others' in upload to enter a custom category name.",
    }


@router.get("/", summary="Overview of all categories with row counts")
def list_all_categories(current_user: User = Depends(get_current_user)):
    result = []
    for cat in list_categories():
        df = read_category_data(cat)
        result.append({
            "category": cat,
            "row_count": len(df) - 0 if df is not None else 0,  # row_id column doesn't add rows
            "columns": list(df.columns) if df is not None else [],
        })
    return {"categories": result, "total": len(result)}


# ── Change-request routes (must come BEFORE /{category} to avoid shadowing) ──

@router.get("/change-requests/all", summary="Manager: view all change requests")
def get_all_change_requests(
    status_filter: Optional[str] = Query(None, description="pending | approved | rejected"),
    current_user: User = Depends(require_roles("manager")),
    db: Session = Depends(get_db),
):
    q = db.query(ChangeRequest)
    if status_filter:
        q = q.filter(ChangeRequest.status == status_filter)
    requests = q.order_by(ChangeRequest.created_at.desc()).all()

    return [
        {
            "id": r.id,
            "requester": r.requester.username,
            "category": r.category,
            "row_id": r.row_id,
            "action": r.action,
            "new_data": json.loads(r.new_data) if r.new_data else None,
            "reason": r.reason,
            "status": r.status,
            "created_at": str(r.created_at),
            "resolved_at": str(r.resolved_at) if r.resolved_at else None,
        }
        for r in requests
    ]


@router.get("/change-requests/my", summary="Salesperson: view own change requests")
def get_my_change_requests(
    current_user: User = Depends(require_roles("salesperson")),
    db: Session = Depends(get_db),
):
    requests = (
        db.query(ChangeRequest)
        .filter(ChangeRequest.requester_id == current_user.id)
        .order_by(ChangeRequest.created_at.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "category": r.category,
            "row_id": r.row_id,
            "action": r.action,
            "reason": r.reason,
            "status": r.status,
            "created_at": str(r.created_at),
            "resolved_at": str(r.resolved_at) if r.resolved_at else None,
        }
        for r in requests
    ]


@router.post("/change-requests/{request_id}/resolve", summary="Manager: approve or reject a change request")
def resolve_change_request(
    request_id: int,
    body: ResolveDecision,
    current_user: User = Depends(require_roles("manager")),
    db: Session = Depends(get_db),
):
    if body.decision not in ("approved", "rejected"):
        raise HTTPException(status_code=400, detail="decision must be 'approved' or 'rejected'.")

    cr = db.query(ChangeRequest).filter(ChangeRequest.id == request_id).first()
    if not cr:
        raise HTTPException(status_code=404, detail="Change request not found.")
    if cr.status != "pending":
        raise HTTPException(status_code=409, detail=f"Request is already '{cr.status}'.")

    action_result = None
    if body.decision == "approved":
        try:
            if cr.action == "delete":
                action_result = delete_row(cr.category, cr.row_id)
            elif cr.action == "update":
                updates = json.loads(cr.new_data or "{}")
                action_result = update_row(cr.category, cr.row_id, updates)
        except (FileNotFoundError, IndexError, KeyError) as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Action failed: {exc}")

    cr.status = body.decision
    cr.resolved_at = datetime.utcnow()
    cr.resolved_by = current_user.id
    db.commit()

    return {
        "message": f"Change request #{request_id} has been {body.decision}.",
        "action_performed": cr.action if body.decision == "approved" else None,
        "result": action_result,
        "resolved_by": current_user.username,
    }


# ── Upload ────────────────────────────────────────────────────────────────────

@router.post("/upload", summary="Upload CSV or Excel file for a category")
async def upload_file(
    category: str = Form(..., description=f"One of {PREDEFINED_CATEGORIES} or 'others'"),
    custom_category: Optional[str] = Form(None, description="Required when category='others'"),
    file: UploadFile = File(...),
    current_user: User = Depends(require_roles("manager", "salesperson")),
):
    # Resolve final category name
    if category.strip().lower() == "others":
        if not custom_category or not custom_category.strip():
            raise HTTPException(
                status_code=400,
                detail="'custom_category' is required when category is 'others'.",
            )
        final_category = custom_category.strip().lower().replace(" ", "_")
    else:
        final_category = category.strip().lower()

    # Validate file extension
    allowed = {".csv", ".xlsx", ".xls"}
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in allowed:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{ext}'. Allowed: {', '.join(allowed)}",
        )

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    try:
        result = upload_data(
            file_content=content,
            filename=file.filename or f"upload{ext}",
            category=final_category,
            added_by=current_user.username,
            added_by_role=current_user.role.name,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Upload failed: {exc}")

    return {
        "message": "File uploaded successfully.",
        **result,
        "uploaded_by": current_user.username,
        "role": current_user.role.name,
    }


# ── Submit change request (salesperson → manager) ─────────────────────────────

@router.post("/change-request", summary="Salesperson: request a delete or update from manager")
def submit_change_request(
    body: ChangeRequestCreate,
    current_user: User = Depends(require_roles("salesperson")),
    db: Session = Depends(get_db),
):
    if body.action not in ("delete", "update"):
        raise HTTPException(status_code=400, detail="action must be 'delete' or 'update'.")

    if body.action == "update" and not body.new_data:
        raise HTTPException(
            status_code=400,
            detail="'new_data' dict is required for update requests.",
        )

    if not category_exists(body.category):
        raise HTTPException(
            status_code=404,
            detail=f"Category '{body.category}' not found.",
        )

    # Validate row exists
    df = read_category_data(body.category)
    if df is not None and (body.row_id < 0 or body.row_id >= len(df)):
        raise HTTPException(
            status_code=400,
            detail=f"row_id {body.row_id} is out of range (0–{len(df) - 1}).",
        )

    cr = ChangeRequest(
        requester_id=current_user.id,
        category=body.category,
        row_id=body.row_id,
        action=body.action,
        new_data=json.dumps(body.new_data) if body.new_data else None,
        reason=body.reason,
        status="pending",
    )
    db.add(cr)
    db.commit()
    db.refresh(cr)

    return {
        "message": "Change request submitted. A manager will review it.",
        "request_id": cr.id,
        "category": body.category,
        "row_id": body.row_id,
        "action": body.action,
        "status": "pending",
    }


# ── Read category data ─────────────────────────────────────────────────────────

@router.get("/{category}", summary="Read paginated data from a category (all roles)")
def get_category_data(
    category: str,
    page: int = Query(1, ge=1, description="Page number (1-based)"),
    page_size: int = Query(50, ge=1, le=500, description="Rows per page"),
    current_user: User = Depends(require_roles("manager", "salesperson", "hr")),
):
    df = read_category_data(category)
    if df is None:
        raise HTTPException(
            status_code=404,
            detail=f"Category '{category}' not found. Upload a file to create it.",
        )

    total = len(df)
    start = (page - 1) * page_size
    end = start + page_size
    page_df = df.iloc[start:end]

    return {
        "category": category,
        "total_rows": total,
        "page": page,
        "page_size": page_size,
        "total_pages": -(-total // page_size),   # ceiling division
        "columns": list(df.columns),
        "data": page_df.to_dict(orient="records"),
    }


# ── Update row (manager only) ─────────────────────────────────────────────────

@router.put("/{category}/{row_id}", summary="Manager: update a specific row")
def update_data_row(
    category: str,
    row_id: int,
    body: RowUpdateRequest,
    current_user: User = Depends(require_roles("manager")),
):
    try:
        updated = update_row(category, row_id, body.updates)
        return {"message": "Row updated successfully.", "row_id": row_id, "data": updated}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except (IndexError, KeyError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


# ── Delete row (manager only) ─────────────────────────────────────────────────

@router.delete("/{category}/{row_id}", summary="Manager: delete a specific row")
def delete_data_row(
    category: str,
    row_id: int,
    current_user: User = Depends(require_roles("manager")),
):
    try:
        deleted = delete_row(category, row_id)
        return {"message": "Row deleted successfully.", "deleted_data": deleted}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except IndexError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
