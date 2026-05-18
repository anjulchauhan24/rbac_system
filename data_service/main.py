"""
Data Service  –  Port read from .env (DATA_SERVICE_PORT)
=========================================================
CRUD operations on CSV data files with role-based access.
JWT tokens issued by the Auth Service are verified locally
using the shared SECRET_KEY — no extra service call needed.
"""
import shared._path_setup

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from shared.database import ensure_indexes
from data_service.routers.data  import router as data_router
from data_service.routers.users import router as users_router

app = FastAPI(
    title="RBAC – Data Service",
    description=(
        "CRUD on CSV data files with role-based access control.\n\n"
        "**Roles:**\n"
        "- `manager`     — full CRUD on all categories\n"
        "- `salesperson` — upload & read; submit change requests for update/delete\n"
        "- `hr`          — read-only on data; full user management\n\n"
        "All endpoints require `Authorization: Bearer <JWT>`."
    ),
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup():
    ensure_indexes()


app.include_router(data_router)
app.include_router(users_router)


@app.get("/health", tags=["Health"])
def health():
    return {"status": "ok", "service": "data"}
