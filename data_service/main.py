"""
Data Service  –  Port 8000
==========================
Handles all data CRUD operations and user management (HR).
JWT tokens issued by the Auth Service (port 8001) are verified here
using the shared SECRET_KEY — no extra round-trip to auth required.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from shared.database import engine
from shared.models import Base
from data_service.routers.data import router as data_router
from data_service.routers.users import router as users_router

# Create all tables (idempotent)
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="RBAC – Data Service",
    description=(
        "CRUD operations on CSV data files with role-based access control.\n\n"
        "**Roles:**\n"
        "- `manager` — full CRUD on all categories\n"
        "- `salesperson` — upload & read; submit change requests for update/delete\n"
        "- `hr` — read only on data; create & manage user accounts\n\n"
        "All endpoints require a Bearer JWT issued by the Auth Service."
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

app.include_router(data_router)
app.include_router(users_router)


@app.get("/health", tags=["Health"])
def health():
    return {"status": "ok", "service": "data", "port": 8000}
