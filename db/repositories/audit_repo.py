"""
db/repositories/audit_repo.py
All discrepancy and fraud audit queries against PropAI tables.
"""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from config.settings import settings

K = settings.KHASRA_TABLE      # propai_khasra_parcels
D = settings.DEMOGRAPHY_TABLE  # propai_demography
DI = settings.DISCREPANCY_TABLE  # propai_discrepancies
PA = settings.PATWARI_TABLE    # propai_patwari_audits
OR = settings.OFFICIAL_TABLE   # propai_official_records


class AuditRepository:

    def __init__(self, db: AsyncSession):
        self.db = db

    # ── Discrepancy queries ───────────────────────────────────────

    async def get_discrepancies(
        self,
        season:     str,
        district:   str | None = None,
        risk_level: str | None = None,
        patwari_id: str | None = None,
        min_score:  float = 0.0,
        page:       int = 1,
        page_size:  int = 50,
    ) -> dict:
        """Paginated discrepancy list with PropAI khasra details."""
        where  = "WHERE disc.season = :season"
        params: dict = {"season": season}

        if district:
            where += f" AND d.{settings.DEMOGRAPHY_DISTRICT_NAME} = :district"
            params["district"] = district
        if risk_level:
            where += " AND disc.risk_level = :risk_level"
            params["risk_level"] = risk_level
        if patwari_id:
            where += " AND disc.patwari_id = :patwari_id"
            params["patwari_id"] = patwari_id
        if min_score > 0:
            where += " AND disc.fraud_score >= :min_score"
            params["min_score"] = min_score

        count_sql = text(f"""
            SELECT COUNT(*) FROM {DI} disc
            JOIN {K} k ON k.{settings.KHASRA_PK} = disc.khasra_id
            JOIN {D} d ON d.{settings.DEMOGRAPHY_PK} = k.{settings.KHASRA_VILLAGE_COL}
            {where}
        """)
        total = (await self.db.execute(count_sql, params)).scalar()

        rows_sql = text(f"""
            SELECT
                disc.*,
                k.{settings.KHASRA_NO_COL}            AS khasra_no,
                k.{settings.KHASRA_ULPIN}             AS ulpin,
                k.{settings.KHASRA_LAT_COL}            AS lat,
                k.{settings.KHASRA_LON_COL}            AS lon,
                d.{settings.DEMOGRAPHY_NAME}           AS village_name,
                d.{settings.DEMOGRAPHY_NAME_HI}        AS village_name_hi,
                d.{settings.DEMOGRAPHY_DISTRICT_NAME}  AS district_name,
                d.{settings.DEMOGRAPHY_SRO_NAME}       AS sro_name
            FROM {DI} disc
            JOIN {K} k ON k.{settings.KHASRA_PK} = disc.khasra_id
            JOIN {D} d ON d.{settings.DEMOGRAPHY_PK} = k.{settings.KHASRA_VILLAGE_COL}
            {where}
            ORDER BY disc.fraud_score DESC NULLS LAST
            LIMIT {page_size} OFFSET {(page - 1) * page_size}
        """)
        rows = (await self.db.execute(rows_sql, params)).mappings().fetchall()

        return {
            "total":   total,
            "page":    page,
            "pages":   (total + page_size - 1) // page_size if total else 0,
            "results": [dict(r) for r in rows],
        }

    async def get_by_khasra(
        self, khasra_id: str, season: str
    ) -> dict | None:
        result = await self.db.execute(text(f"""
            SELECT * FROM {DI}
            WHERE khasra_id = :kid AND season = :season
        """), {"kid": khasra_id, "season": season})
        row = result.mappings().first()
        return dict(row) if row else None

    # ── Patwari audit queries ─────────────────────────────────────

    async def get_patwari_history(self, patwari_id: str) -> dict:
        """
        Full multi-season fraud history for one patwari.
        The key evidence for systematic fraud — consistent pattern
        across seasons is court-admissible proof.
        """
        result = await self.db.execute(text(f"""
            SELECT * FROM {PA}
            WHERE patwari_id = :pid
            ORDER BY year DESC, season DESC
        """), {"pid": patwari_id})
        seasons = [dict(r) for r in result.mappings().fetchall()]

        if not seasons:
            return {"patwari_id": patwari_id, "seasons": [], "overall_risk": "UNKNOWN"}

        rates        = [s["mismatch_rate"] for s in seasons if s.get("mismatch_rate")]
        total_fraud  = sum(s.get("estimated_fraud_inr") or 0 for s in seasons)
        avg_rate     = sum(rates) / len(rates) if rates else 0

        if avg_rate >= 0.25:    risk = "CRITICAL"
        elif avg_rate >= 0.15:  risk = "HIGH"
        elif avg_rate >= 0.08:  risk = "MEDIUM"
        else:                   risk = "LOW"

        return {
            "patwari_id":               patwari_id,
            "patwari_name":             seasons[0].get("patwari_name"),
            "district":                 seasons[0].get("district"),
            "tehsil":                   seasons[0].get("tehsil"),
            "seasons":                  seasons,
            "overall_risk":             risk,
            "total_seasons_analyzed":   len(seasons),
            "avg_mismatch_rate_pct":    round(avg_rate * 100, 1),
            "total_estimated_fraud_inr":round(total_fraud, 2),
        }

    async def get_top_fraud_patwaris(
        self,
        season:    str,
        district:  str | None = None,
        limit:     int = 20,
    ) -> list[dict]:
        """Top patwaris by fraud score — for public audit report."""
        where  = "WHERE season = :season AND risk_level IN ('HIGH','CRITICAL')"
        params: dict = {"season": season}
        if district:
            where += " AND district = :district"
            params["district"] = district

        result = await self.db.execute(text(f"""
            SELECT
                patwari_id, patwari_name, tehsil, district,
                total_plots, mismatch_count,
                ROUND(mismatch_rate * 100, 1)      AS mismatch_rate_pct,
                ROUND(avg_fraud_score * 100, 1)    AS avg_fraud_score_pct,
                estimated_fraud_inr,
                risk_level, trend
            FROM {PA}
            {where}
            ORDER BY avg_fraud_score DESC NULLS LAST
            LIMIT {limit}
        """), params)
        return [dict(r) for r in result.mappings().fetchall()]

    # ── Summary queries ───────────────────────────────────────────

    async def get_audit_summary(
        self, season: str, district: str | None = None
    ) -> dict:
        """State or district level audit summary for executive report."""
        where  = f"WHERE disc.season = :season"
        params: dict = {"season": season}
        if district:
            where += f" AND d.{settings.DEMOGRAPHY_DISTRICT_NAME} = :district"
            params["district"] = district

        sql = text(f"""
            SELECT
                COUNT(disc.id)                                           AS total_discrepancies,
                COUNT(CASE WHEN disc.is_mismatch THEN 1 END)            AS mismatch_count,
                ROUND(
                    COUNT(CASE WHEN disc.is_mismatch THEN 1 END)::numeric
                    / NULLIF(COUNT(disc.id), 0) * 100, 1
                )                                                        AS overall_mismatch_rate_pct,
                ROUND(SUM(disc.estimated_fraud_inr)::numeric, 0)        AS total_estimated_fraud_inr,
                COUNT(DISTINCT disc.patwari_id)                         AS total_patwaris,
                COUNT(CASE WHEN disc.risk_level = 'CRITICAL' THEN 1 END)AS critical_patwaris,
                COUNT(CASE WHEN disc.mismatch_type = 'FALSE_CROP'
                           THEN 1 END)                                  AS false_crop_count,
                COUNT(CASE WHEN disc.mismatch_type = 'FALLOW_MISREPORT'
                           THEN 1 END)                                  AS fallow_misreport_count,
                COUNT(CASE WHEN disc.mismatch_type = 'CROP_SUBSTITUTION'
                           THEN 1 END)                                  AS crop_substitution_count
            FROM {DI} disc
            JOIN {K} k ON k.{settings.KHASRA_PK} = disc.khasra_id
            JOIN {D} d ON d.{settings.DEMOGRAPHY_PK} = k.{settings.KHASRA_VILLAGE_COL}
            {where}
        """)
        row = (await self.db.execute(sql, params)).mappings().first()

        # Top fraud districts
        top_sql = text(f"""
            SELECT
                d.{settings.DEMOGRAPHY_DISTRICT_NAME}              AS district_name,
                ROUND(AVG(disc.fraud_score)::numeric * 100, 1)     AS fraud_score_pct,
                COUNT(disc.id)                                      AS count,
                ROUND(SUM(disc.estimated_fraud_inr)::numeric, 0)   AS total_fraud_inr
            FROM {DI} disc
            JOIN {K} k ON k.{settings.KHASRA_PK} = disc.khasra_id
            JOIN {D} d ON d.{settings.DEMOGRAPHY_PK} = k.{settings.KHASRA_VILLAGE_COL}
            {where}
            GROUP BY d.{settings.DEMOGRAPHY_DISTRICT_NAME}
            ORDER BY fraud_score_pct DESC NULLS LAST
            LIMIT 5
        """)
        top = (await self.db.execute(top_sql, params)).mappings().fetchall()

        return {
            "season":                  season,
            "district":                district,
            **(dict(row) if row else {}),
            "top_fraud_districts":     [dict(r) for r in top],
        }

    async def get_season_comparison(
        self, seasons: list[str], district: str | None = None
    ) -> list[dict]:
        """
        Compare fraud rates across multiple seasons.
        This is the key output for 5-year trend analysis —
        shows systematic fraud patterns over time.
        """
        where  = "WHERE disc.season = ANY(:seasons)"
        params: dict = {"seasons": seasons}
        if district:
            where += f" AND d.{settings.DEMOGRAPHY_DISTRICT_NAME} = :district"
            params["district"] = district

        result = await self.db.execute(text(f"""
            SELECT
                disc.season,
                COUNT(disc.id)                                        AS total,
                COUNT(CASE WHEN disc.is_mismatch THEN 1 END)         AS mismatches,
                ROUND(
                    COUNT(CASE WHEN disc.is_mismatch THEN 1 END)::numeric
                    / NULLIF(COUNT(disc.id), 0) * 100, 1
                )                                                     AS mismatch_rate_pct,
                ROUND(SUM(disc.estimated_fraud_inr)::numeric, 0)     AS total_fraud_inr,
                ROUND(AVG(disc.fraud_score)::numeric * 100, 1)       AS avg_fraud_score_pct
            FROM {DI} disc
            JOIN {K} k ON k.{settings.KHASRA_PK} = disc.khasra_id
            JOIN {D} d ON d.{settings.DEMOGRAPHY_PK} = k.{settings.KHASRA_VILLAGE_COL}
            {where}
            GROUP BY disc.season
            ORDER BY disc.season
        """), params)
        return [dict(r) for r in result.mappings().fetchall()]
