import shared._path_setup
 
import os
from datetime import datetime
from typing import Optional
from bson import ObjectId
 
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session
 
from shared.database import get_db
from shared.config import PREDEFINED_CATEGORIES
from data_service.dependencies import get_current_user, require_roles
from data_service.utils.file_handler import (
    upload_data, read_category_data, update_row, delete_row,
    list_categories, category_exists,
)
 
router = APIRouter(prefix="/data", tags=["Data Management"])
 
 
# ── Schemas ───────────────────────────────────────────────────────────────────
 
class RowUpdateRequest(BaseModel):
    updates: dict
 
class ChangeRequestCreate(BaseModel):
    category: str
    row_id: int
    action: str
    reason: str
    new_data: Optional[dict] = None
 
class ResolveDecision(BaseModel):
    decision: str   # "approved" | "rejected"
 
 
def _fmt_cr(r: dict) -> dict:
    return {
        "id": str(r["_id"]),
        "requester": r.get("requester_username", ""),
        "category": r["category"],
        "row_id": r["row_id"],
        "action": r["action"],
        "new_data": r.get("new_data"),
        "reason": r.get("reason"),
        "status": r["status"],
        "created_at": str(r.get("created_at", "")),
        "resolved_at": str(r["resolved_at"]) if r.get("resolved_at") else None,
        "resolved_by": r.get("resolved_by"),
    }
 
 
# ── Categories ────────────────────────────────────────────────────────────────
 
@router.get("/categories", summary="List predefined & existing categories")
def get_categories(current_user: dict = Depends(get_current_user)):
    existing = list_categories()
    return {"predefined": PREDEFINED_CATEGORIES,
            "existing_files": existing,
            "all": sorted(set(PREDEFINED_CATEGORIES + existing)),
            "note": "Use category='others' + custom_category=<name> to create a new one."}
 
@router.get("/", summary="All categories with row counts")
def list_all_categories(current_user: dict = Depends(get_current_user)):
    result = []
    for cat in list_categories():
        df = read_category_data(cat)
        result.append({"category": cat,
                        "row_count": len(df) if df is not None else 0,
                        "columns": list(df.columns) if df is not None else []})
    return {"categories": result, "total": len(result)}
 
 
# ── Change requests ───────────────────────────────────────────────────────────
 
@router.get("/change-requests/all", summary="Manager: view all change requests")
def get_all_change_requests(
    status_filter: Optional[str] = Query(None, description="pending | approved | rejected"),
    current_user: dict = Depends(require_roles("manager")),
):
    db = get_db()
    q = {}
    if status_filter:
        q["status"] = status_filter
    return [_fmt_cr(r) for r in db.change_requests.find(q).sort("created_at", -1)]
 
 
@router.get("/change-requests/my", summary="Salesperson: view own change requests")
def get_my_change_requests(current_user: dict = Depends(require_roles("salesperson"))):
    db = get_db()
    return [_fmt_cr(r) for r in
            db.change_requests.find({"requester_username": current_user["username"]})
                               .sort("created_at", -1)]
 
 
@router.post("/change-requests/{request_id}/resolve", summary="Manager: approve or reject")
def resolve_change_request(
    request_id: str,
    body: ResolveDecision,
    current_user: dict = Depends(require_roles("manager")),
):
    if body.decision not in ("approved", "rejected"):
        raise HTTPException(status_code=400, detail="decision must be 'approved' or 'rejected'.")
 
    db = get_db()
    try:
        oid = ObjectId(request_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid request ID.")
 
    cr = db.change_requests.find_one({"_id": oid})
    if not cr:
        raise HTTPException(status_code=404, detail="Change request not found.")
    if cr["status"] != "pending":
        raise HTTPException(status_code=409, detail=f"Request already '{cr['status']}'.")
 
    action_result = None
    if body.decision == "approved":
        try:
            if cr["action"] == "delete":
                action_result = delete_row(cr["category"], cr["row_id"])
            elif cr["action"] == "update":
                action_result = update_row(cr["category"], cr["row_id"], cr.get("new_data", {}))
        except (FileNotFoundError, IndexError, KeyError) as exc:
            raise HTTPException(status_code=400, detail=str(exc))
 
    db.change_requests.update_one({"_id": oid}, {"$set": {
        "status": body.decision,
        "resolved_at": datetime.utcnow(),
        "resolved_by": current_user["username"],
    }})
    return {"message": f"Request #{request_id} {body.decision}.",
            "action_performed": cr["action"] if body.decision == "approved" else None,
            "result": action_result, "resolved_by": current_user["username"]}
 
 
# ── Upload ────────────────────────────────────────────────────────────────────
 
@router.post("/upload", summary="Upload CSV/Excel to a category")
async def upload_file(
    category: str = Form(...),
    custom_category: Optional[str] = Form(None),
    file: UploadFile = File(...),
    current_user: dict = Depends(require_roles("manager", "salesperson")),
):
    if category.strip().lower() == "others":
        if not custom_category or not custom_category.strip():
            raise HTTPException(status_code=400,
                                detail="'custom_category' required when category='others'.")
        final_category = custom_category.strip().lower().replace(" ", "_")
    else:
        final_category = category.strip().lower()
 
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in {".csv", ".xlsx", ".xls"}:
        raise HTTPException(status_code=400, detail=f"Unsupported type '{ext}'.")
 
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="File is empty.")
 
    try:
        result = upload_data(content, file.filename or f"upload{ext}",
                             final_category, current_user["username"], current_user["role"])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Upload failed: {exc}")
 
    return {"message": "Uploaded successfully.", **result,
            "uploaded_by": current_user["username"], "role": current_user["role"]}
 
 
# ── Submit change request ─────────────────────────────────────────────────────
 
@router.post("/change-request", summary="Salesperson: request update/delete from manager")
def submit_change_request(
    body: ChangeRequestCreate,
    current_user: dict = Depends(require_roles("salesperson")),
):
    if body.action not in ("delete", "update"):
        raise HTTPException(status_code=400, detail="action must be 'delete' or 'update'.")
    if body.action == "update" and not body.new_data:
        raise HTTPException(status_code=400, detail="'new_data' required for update.")
    if not category_exists(body.category):
        raise HTTPException(status_code=404, detail=f"Category '{body.category}' not found.")
 
    df = read_category_data(body.category)
    if df is not None and (body.row_id < 0 or body.row_id >= len(df)):
        raise HTTPException(status_code=400,
                            detail=f"row_id {body.row_id} out of range (0–{len(df)-1}).")
 
    db = get_db()
    doc = {
        "requester_username": current_user["username"],
        "category": body.category,
        "row_id": body.row_id,
        "action": body.action,
        "new_data": body.new_data,
        "reason": body.reason,
        "status": "pending",
        "created_at": datetime.utcnow(),
        "resolved_at": None,
        "resolved_by": None,
    }
    result = db.change_requests.insert_one(doc)
    return {"message": "Change request submitted. A manager will review it.",
            "request_id": str(result.inserted_id),
            "category": body.category, "row_id": body.row_id,
            "action": body.action, "status": "pending"}
 
 
# ── Read ──────────────────────────────────────────────────────────────────────
 
@router.get("/{category}", summary="Read paginated data (all roles)")
def get_category_data(
    category: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    current_user: dict = Depends(require_roles("manager", "salesperson", "hr")),
):
    df = read_category_data(category)
    if df is None:
        raise HTTPException(status_code=404,
                            detail=f"Category '{category}' not found. Upload a file to create it.")
    total = len(df)
    start = (page - 1) * page_size
    page_df = df.iloc[start:start + page_size]
    return {"category": category, "total_rows": total, "page": page,
            "page_size": page_size, "total_pages": -(-total // page_size),
            "columns": list(df.columns), "data": page_df.to_dict(orient="records")}
 
 
# ── Update (manager only) ─────────────────────────────────────────────────────
 
@router.put("/{category}/{row_id}", summary="Manager: update a row")
def update_data_row(
    category: str, row_id: int, body: RowUpdateRequest,
    current_user: dict = Depends(require_roles("manager")),
):
    try:
        updated = update_row(category, row_id, body.updates)
        return {"message": "Row updated.", "row_id": row_id, "data": updated}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except (IndexError, KeyError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
 
 
# ── Delete (manager only) ─────────────────────────────────────────────────────
 
@router.delete("/{category}/{row_id}", summary="Manager: delete a row")
def delete_data_row(
    category: str, row_id: int,
    current_user: dict = Depends(require_roles("manager")),
):
    try:
        deleted = delete_row(category, row_id)
        return {"message": "Row deleted.", "deleted_data": deleted}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except IndexError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
 
 
# ── Download CSV ──────────────────────────────────────────────────────────────
 
from fastapi.responses import FileResponse
 
@router.get("/{category}/download", summary="Download full CSV for a category (all roles)")
def download_category_csv(
    category: str,
    current_user: dict = Depends(require_roles("manager", "salesperson", "hr")),
):
    from data_service.utils.file_handler import get_category_path
    path = get_category_path(category)
    if not path.exists():
        raise HTTPException(
            status_code=404,
            detail=f"Category '{category}' not found. Upload a file to create it.",
        )
    return FileResponse(
        path=str(path),
        media_type="text/csv",
        filename=f"{category}.csv",
        headers={"Content-Disposition": f"attachment; filename={category}.csv"},
    )