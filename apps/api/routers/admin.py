"""
apps/api/routers/admin.py
System stats and job management.
"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from db.database import get_db

router = APIRouter()


@router.get("/stats")
async def system_stats(db: AsyncSession = Depends(get_db)):
    """Full system statistics from your PostGIS database."""
    from config.settings import settings
    queries = {
        "total_villages":        f"SELECT COUNT(*) FROM {settings.VILLAGE_TABLE}",
        "total_khasras":         f"SELECT COUNT(*) FROM {settings.KHASRA_TABLE}",
        "khasras_with_boundary": f"SELECT COUNT(*) FROM {settings.KHASRA_TABLE} WHERE {settings.KHASRA_GEOM_COL} IS NOT NULL",
        "total_surveys":         "SELECT COUNT(*) FROM survey_results",
        "surveys_done":          "SELECT COUNT(*) FROM survey_results WHERE survey_status='done'",
        "total_discrepancies":   "SELECT COUNT(*) FROM discrepancies",
        "critical_fraud":        "SELECT COUNT(*) FROM discrepancies WHERE risk_level='CRITICAL'",
        "total_fraud_inr":       "SELECT COALESCE(SUM(estimated_fraud_inr),0) FROM discrepancies",
    }
    stats = {}
    for key, q in queries.items():
        try:
            stats[key] = (await db.execute(text(q))).scalar()
        except Exception:
            stats[key] = None
    return stats


@router.get("/jobs")
async def list_jobs(
    status:   str | None = Query(None),
    limit:    int        = Query(50),
    db: AsyncSession = Depends(get_db),
):
    where = f"WHERE status='{status}'" if status else ""
    rows = (await db.execute(
        text(f"SELECT * FROM processing_jobs {where} ORDER BY created_at DESC LIMIT {limit}")
    )).mappings().fetchall()
    return [dict(r) for r in rows]


@router.get("/db/health")
async def db_health(db: AsyncSession = Depends(get_db)):
    """Check PostGIS health and version."""
    from db.database import check_db_health
    return await check_db_health()
