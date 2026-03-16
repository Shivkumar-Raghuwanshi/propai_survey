"""
apps/worker/tasks/audit_tasks.py
Fraud detection and patwari audit tasks.
"""

import asyncio
import logging
from celery import shared_task
from celery.utils.log import get_task_logger

log = get_task_logger(__name__)


@shared_task(bind=True)
def run_audit(self, season: str, district: str | None = None):
    """
    Compare satellite results vs official records.
    Generates discrepancy records and fraud scores.
    """
    from db.database import AsyncSessionLocal
    from core.audit.discrepancy import DiscrepancyEngine
    from sqlalchemy import text

    engine = DiscrepancyEngine()

    async def _run():
        async with AsyncSessionLocal() as db:
            where = "WHERE sr.season = :season AND sr.survey_status = 'done'"
            params: dict = {"season": season}
            if district:
                where += " AND v.district_name = :district"
                params["district"] = district

            # Get all khasras with both satellite result AND official record
            rows = (await db.execute(text(f"""
                SELECT
                    sr.khasra_id,
                    sr.crop_type         AS satellite_crop,
                    sr.ndvi_mean         AS satellite_ndvi,
                    sr.crop_confidence   AS satellite_confidence,
                    o.declared_crop      AS official_crop,
                    o.declared_area_ha   AS official_area_ha,
                    o.patwari_id
                FROM survey_results sr
                JOIN official_records o
                    ON o.khasra_id = sr.khasra_id AND o.season = sr.season
                JOIN khasras k ON k.id = sr.khasra_id
                JOIN villages v ON v.lgd_code = k.village_lgd
                {where}
            """), params)).mappings().fetchall()

            log.info(f"Analyzing {len(rows):,} khasras for {season}")

            inserted = updated = 0
            for row in rows:
                d = engine.analyze(season=season, **dict(row))

                existing = (await db.execute(text("""
                    SELECT id FROM discrepancies
                    WHERE khasra_id = :kid AND season = :season
                """), {"kid": d.khasra_id, "season": season})).scalar_one_or_none()

                vals = dict(
                    satellite_crop=d.satellite_crop,
                    satellite_ndvi=d.satellite_ndvi,
                    satellite_confidence=d.satellite_confidence,
                    official_crop=d.official_crop,
                    official_area_ha=d.official_area_ha,
                    patwari_id=d.patwari_id,
                    is_mismatch=d.is_mismatch,
                    mismatch_type=d.mismatch_type,
                    fraud_score=d.fraud_score,
                    estimated_fraud_inr=d.estimated_fraud_inr,
                    risk_level=d.risk_level,
                    evidence_notes=d.evidence_notes,
                )

                if existing:
                    set_clause = ", ".join(f"{k}=:{k}" for k in vals)
                    await db.execute(
                        text(f"UPDATE discrepancies SET {set_clause} WHERE id=:id"),
                        {**vals, "id": existing},
                    )
                    updated += 1
                else:
                    cols = ", ".join(["khasra_id", "season", "year"] + list(vals.keys()))
                    phs  = ", ".join([":khasra_id", ":season", ":year"] + [f":{k}" for k in vals])
                    year = int(season.split("_")[1]) if "_" in season else 2024
                    await db.execute(
                        text(f"INSERT INTO discrepancies ({cols}) VALUES ({phs})"),
                        {"khasra_id": d.khasra_id, "season": season, "year": year, **vals},
                    )
                    inserted += 1

                if (inserted + updated) % 5000 == 0:
                    await db.commit()
                    log.info(f"  {inserted+updated:,} processed...")

            await db.commit()
            log.info(f"Audit done: {inserted} inserted, {updated} updated")

            # Compute patwari summaries
            await _patwari_summaries(db, season)
            return {"inserted": inserted, "updated": updated, "total": len(rows)}

    async def _patwari_summaries(db, season):
        year = int(season.split("_")[1]) if "_" in season else 2024
        await db.execute(text("""
            INSERT INTO patwari_audits
                (patwari_id, patwari_name, tehsil, district, season, year,
                 total_plots, mismatch_count, mismatch_rate,
                 avg_fraud_score, estimated_fraud_inr, risk_level)
            SELECT
                d.patwari_id,
                MAX(o.patwari_name),
                MAX(v.tehsil_name),
                MAX(v.district_name),
                :season, :year,
                COUNT(d.id),
                COUNT(CASE WHEN d.is_mismatch THEN 1 END),
                ROUND(COUNT(CASE WHEN d.is_mismatch THEN 1 END)::numeric / NULLIF(COUNT(d.id),0), 4),
                ROUND(AVG(d.fraud_score)::numeric, 3),
                ROUND(SUM(d.estimated_fraud_inr)::numeric, 2),
                CASE
                    WHEN AVG(d.fraud_score) >= 0.80 THEN 'CRITICAL'
                    WHEN AVG(d.fraud_score) >= 0.65 THEN 'HIGH'
                    WHEN AVG(d.fraud_score) >= 0.50 THEN 'MEDIUM'
                    ELSE 'LOW'
                END
            FROM discrepancies d
            JOIN official_records o ON o.khasra_id = d.khasra_id AND o.season = d.season
            JOIN khasras k ON k.id = d.khasra_id
            JOIN villages v ON v.lgd_code = k.village_lgd
            WHERE d.season = :season AND d.patwari_id IS NOT NULL
            GROUP BY d.patwari_id
            ON CONFLICT (patwari_id, season) DO UPDATE SET
                total_plots=EXCLUDED.total_plots,
                mismatch_count=EXCLUDED.mismatch_count,
                mismatch_rate=EXCLUDED.mismatch_rate,
                avg_fraud_score=EXCLUDED.avg_fraud_score,
                estimated_fraud_inr=EXCLUDED.estimated_fraud_inr,
                risk_level=EXCLUDED.risk_level,
                computed_at=NOW()
        """), {"season": season, "year": year})
        await db.commit()
        log.info("Patwari summaries computed")

    loop = asyncio.new_event_loop()
    result = loop.run_until_complete(_run())
    loop.close()
    return result
