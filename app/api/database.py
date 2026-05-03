from __future__ import annotations

from fastapi import APIRouter

from app.services.db_connector import diagnose_postgres


router = APIRouter(prefix="/database", tags=["database"])


@router.get("/postgres/status")
def postgres_status(database: str = "northwind") -> dict:
    return diagnose_postgres(database=database)
