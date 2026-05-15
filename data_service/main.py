"""Data Service  –  Port 8000"""
import shared._path_setup  # must be first

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from shared.database import engine
from shared.models import Base
from data_service.routers.data import router as data_router
from data_service.routers.users import router as users_router

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="RBAC – Data Service",
    description=(
        "CRUD on CSV data files with RBAC.\n\n"
        "**Roles:**\n"
        "- `manager` — full CRUD\n"
        "- `salesperson` — upload & read; submit change requests\n"
        "- `hr` — read data; manage users\n\n"
        "All endpoints require `Authorization: Bearer <JWT>`."
    ),
    version="1.0.0",
)
app.add_middleware(
    CORSMiddleware, allow_origins=["*"],
    allow_credentials=True, allow_methods=["*"], allow_headers=["*"],
)

app.include_router(data_router)
app.include_router(users_router)

@app.get("/health", tags=["Health"])
def health():
    return {"status": "ok", "service": "data", "port": 8000}
