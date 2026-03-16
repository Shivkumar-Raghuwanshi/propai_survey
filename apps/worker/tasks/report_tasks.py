"""
apps/worker/tasks/report_tasks.py
PDF report generation tasks.
"""

import asyncio
from celery import shared_task
from celery.utils.log import get_task_logger

log = get_task_logger(__name__)


@shared_task
def generate_summary_report(season: str, district: str | None = None):
    """Generate executive audit summary PDF."""
    from db.database import AsyncSessionLocal
    from db.repositories.postgis_repo import PostGISKhasraRepository
    from core.audit.report_generator import AuditReportGenerator

    async def _run():
        async with AsyncSessionLocal() as db:
            repo    = PostGISKhasraRepository(db)
            heatmap = await repo.get_district_fraud_polygons(season=season)
            summary = await _get_summary(db, season, district)

        gen  = AuditReportGenerator()
        path = gen.generate_summary_pdf(
            summary=summary,
            heatmap=heatmap,
            season=season,
            district=district,
        )
        return str(path)

    async def _get_summary(db, season, district):
        from sqlalchemy import text
        where = "WHERE d.season = :season"
        params: dict = {"season": season}
        if district:
            where += " AND v.district_name = :district"
            params["district"] = district

        from config.settings import settings
        result = await db.execute(text(f"""
            SELECT
                COUNT(d.id)                                           AS total_discrepancies,
                COUNT(CASE WHEN d.is_mismatch THEN 1 END)            AS mismatch_count,
                ROUND(SUM(d.estimated_fraud_inr)::numeric, 0)        AS total_estimated_fraud_inr,
                COUNT(CASE WHEN d.risk_level='CRITICAL' THEN 1 END)  AS critical_patwaris,
                COUNT(CASE WHEN d.mismatch_type='FALSE_CROP' THEN 1 END)         AS false_crop_count,
                COUNT(CASE WHEN d.mismatch_type='FALLOW_MISREPORT' THEN 1 END)   AS fallow_misreport_count,
                COUNT(CASE WHEN d.mismatch_type='CROP_SUBSTITUTION' THEN 1 END)  AS crop_substitution_count
            FROM discrepancies d
            JOIN {settings.KHASRA_TABLE} k ON k.id = d.khasra_id
            JOIN {settings.VILLAGE_TABLE} v ON v.lgd_code = k.{settings.KHASRA_VILLAGE_COL}
            {where}
        """), params)
        row = result.mappings().first()
        return dict(row) if row else {}

    loop   = asyncio.new_event_loop()
    result = loop.run_until_complete(_run())
    loop.close()
    return result
