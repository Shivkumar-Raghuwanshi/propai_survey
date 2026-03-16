"""
apps/api/routers/audit.py
"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional
from db.database import get_db
from db.repositories.postgis_repo import PostGISKhasraRepository

router = APIRouter()


@router.post("/run/{season}")
async def run_audit(season: str, district: Optional[str] = Query(None)):
    from apps.worker.tasks.audit_tasks import run_audit as _run
    task = _run.apply_async(args=[season, district], queue="audit")
    return {"job_id": task.id, "season": season}


@router.get("/heatmap/{season}")
async def fraud_heatmap(season: str, db: AsyncSession = Depends(get_db)):
    repo = PostGISKhasraRepository(db)
    return {"season": season, "districts": await repo.get_district_fraud_polygons(season)}


@router.get("/hotspots/{season}")
async def fraud_hotspots(
    season:    str,
    min_score: float = Query(0.70),
    db: AsyncSession = Depends(get_db),
):
    """Returns khasra centroids (lat/lon) with high fraud scores — for map plotting."""
    repo = PostGISKhasraRepository(db)
    return await repo.get_fraud_hotspots(season=season, min_score=min_score)


@router.get("/discrepancies")
async def list_discrepancies(
    season:     str = Query(...),
    district:   Optional[str] = Query(None),
    risk_level: Optional[str] = Query(None),
    patwari_id: Optional[str] = Query(None),
    page:       int = Query(1),
    page_size:  int = Query(50),
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import text
    from config.settings import settings

    where  = "WHERE d.season = :season"
    params: dict = {"season": season}
    if district:   where += " AND v.district_name = :district";   params["district"]   = district
    if risk_level: where += " AND d.risk_level = :risk_level";    params["risk_level"] = risk_level
    if patwari_id: where += " AND d.patwari_id = :patwari_id";    params["patwari_id"] = patwari_id

    count_sql = text(f"""
        SELECT COUNT(*) FROM discrepancies d
        JOIN {settings.KHASRA_TABLE} k ON k.id = d.khasra_id
        JOIN {settings.VILLAGE_TABLE} v ON v.lgd_code = k.{settings.KHASRA_VILLAGE_COL}
        {where}
    """)
    total = (await db.execute(count_sql, params)).scalar()

    rows_sql = text(f"""
        SELECT d.*, k.{settings.KHASRA_NO_COL} AS parcel_no,
               v.village_name, v.district_name, v.tehsil_name
        FROM discrepancies d
        JOIN {settings.KHASRA_TABLE} k ON k.id = d.khasra_id
        JOIN {settings.VILLAGE_TABLE} v ON v.lgd_code = k.{settings.KHASRA_VILLAGE_COL}
        {where}
        ORDER BY d.fraud_score DESC NULLS LAST
        LIMIT {page_size} OFFSET {(page-1)*page_size}
    """)
    rows = (await db.execute(rows_sql, params)).mappings().fetchall()
    return {"total": total, "page": page, "results": [dict(r) for r in rows]}
