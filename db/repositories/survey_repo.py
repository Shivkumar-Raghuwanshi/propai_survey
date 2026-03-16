"""
db/repositories/survey_repo.py
CRUD for survey_results table.
"""

import json
from datetime import datetime
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from core.satellite.processor import KhasraIndices


class SurveyRepository:

    def __init__(self, db: AsyncSession):
        self.db = db

    async def get(self, khasra_id: int, season: str) -> dict | None:
        result = await self.db.execute(text("""
            SELECT * FROM survey_results
            WHERE khasra_id = :kid AND season = :season
        """), {"kid": khasra_id, "season": season})
        row = result.mappings().first()
        return dict(row) if row else None

    async def upsert(
        self,
        khasra_id:  int,
        season:     str,
        indices:    KhasraIndices,
        prediction: dict,
    ) -> None:
        """Insert or update survey result."""
        year        = int(season.split("_")[1]) if "_" in season else datetime.now().year
        season_type = season.split("_")[0] if "_" in season else season

        vals = dict(
            khasra_id=khasra_id,
            season=season,
            year=year,
            season_type=season_type,
            ndvi_mean=indices.ndvi_mean,
            ndvi_p10=indices.ndvi_p10,
            ndvi_p50=indices.ndvi_p50,
            ndvi_p90=indices.ndvi_p90,
            evi_mean=indices.evi_mean,
            lswi_mean=indices.lswi_mean,
            ndwi_mean=indices.ndwi_mean,
            savi_mean=indices.savi_mean,
            ndre_mean=indices.ndre_mean,
            sar_vv_mean=indices.sar_vv_mean,
            sar_vh_mean=indices.sar_vh_mean,
            sar_vv_vh_ratio=indices.sar_vv_vh_ratio,
            crop_type=prediction.get("crop_type"),
            crop_confidence=prediction.get("confidence"),
            growth_stage=prediction.get("growth_stage"),
            is_fallow=prediction.get("is_fallow", False),
            health_score=prediction.get("health_score"),
            health_label=prediction.get("health_label"),
            stress_zones_pct=prediction.get("stress_zones_pct", 0.0),
            imagery_date=indices.imagery_date,
            cloud_cover_pct=indices.cloud_pct,
            satellite_source=indices.satellite_source,
            valid_pixel_pct=indices.valid_pixel_pct,
            survey_status="done",
            surveyed_at=datetime.now(),
        )

        existing = await self.db.execute(text("""
            SELECT id FROM survey_results
            WHERE khasra_id=:khasra_id AND season=:season
        """), {"khasra_id": khasra_id, "season": season})

        if existing.scalar_one_or_none():
            sets = ", ".join(
                f"{k}=:{k}" for k in vals if k not in ("khasra_id", "season")
            )
            await self.db.execute(
                text(f"UPDATE survey_results SET {sets} WHERE khasra_id=:khasra_id AND season=:season"),
                vals,
            )
        else:
            cols = ", ".join(vals.keys())
            phs  = ", ".join(f":{k}" for k in vals.keys())
            await self.db.execute(
                text(f"INSERT INTO survey_results ({cols}) VALUES ({phs})"),
                vals,
            )
