"""
db/repositories/postgis_repo.py

All spatial queries against the PropAI PostGIS database.
Tables used (READ ONLY — never modified):
  propai_khasra_parcels  — khasra boundaries, land use, GL rates
  propai_demography      — village/tehsil/district/SRO hierarchy

All column names come from settings.py — nothing is hardcoded here.
"""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from config.settings import settings

K = settings.KHASRA_TABLE      # propai_khasra_parcels
D = settings.DEMOGRAPHY_TABLE  # propai_demography


class PostGISKhasraRepository:

    def __init__(self, db: AsyncSession):
        self.db = db

    # ── Single khasra lookup ──────────────────────────────────────

    async def get_by_khasra_no(
        self, khasra_no: str, village_id: int
    ) -> dict | None:
        """Full khasra record including GeoJSON boundary, GL rates, village info."""
        sql = text(f"""
            SELECT
                k.{settings.KHASRA_PK}                AS id,
                k.{settings.KHASRA_NO_COL}             AS khasra_no,
                k.{settings.KHASRA_ID_COL}             AS khasra_id,
                k.{settings.KHASRA_KID_COL}            AS kid,
                k.{settings.KHASRA_ULPIN}              AS ulpin,
                k.{settings.KHASRA_BHUCODE}            AS bhucode,
                k.{settings.KHASRA_LGD_COL}            AS lgd_code,
                k.{settings.KHASRA_VILLAGE_COL}         AS village_id,
                k.{settings.KHASRA_DISTRICT_COL}        AS district_code,
                k.{settings.KHASRA_TEHSIL_COL}          AS tehsil_code,
                k.{settings.KHASRA_AREA_COL}            AS area,
                k.{settings.KHASRA_UNIT_COL}            AS unit,
                k.{settings.KHASRA_LAT_COL}             AS lat,
                k.{settings.KHASRA_LON_COL}             AS lon,
                k.{settings.KHASRA_LANDUSE_COL}         AS landuse_type,
                k.{settings.KHASRA_DIVERTED_COL}        AS is_diverted,
                k.{settings.KHASRA_RATE_RESIDENTIAL}    AS rate_plot_residential,
                k.{settings.KHASRA_RATE_COMMERCIAL}     AS rate_plot_commercial,
                k.{settings.KHASRA_RATE_INDUSTRIAL}     AS rate_plot_industrial,
                k.{settings.KHASRA_RATE_AGRICULTURAL}   AS rate_plot_agricultural,
                ST_AsGeoJSON(k.{settings.KHASRA_GEOM_COL})::json AS boundary_geojson,
                ROUND(ST_Area(k.{settings.KHASRA_GEOM_COL}::geography)/10000.0,4) AS area_hectares,
                d.{settings.DEMOGRAPHY_NAME}            AS village_name,
                d.{settings.DEMOGRAPHY_NAME_HI}         AS village_name_hi,
                d.{settings.DEMOGRAPHY_DISTRICT_NAME}   AS district_name,
                d.{settings.DEMOGRAPHY_DISTRICT_HI}     AS district_name_hi,
                d.{settings.DEMOGRAPHY_SRO_NAME}        AS sro_name,
                d.{settings.DEMOGRAPHY_AREA_TYPE}       AS area_type
            FROM {K} k
            JOIN {D} d ON k.{settings.KHASRA_VILLAGE_COL} = d.{settings.DEMOGRAPHY_PK}
            WHERE k.{settings.KHASRA_NO_COL}      = :khasra_no
              AND k.{settings.KHASRA_VILLAGE_COL}  = :village_id
            LIMIT 1
        """)
        result = await self.db.execute(sql, {
            "khasra_no": khasra_no, "village_id": village_id
        })
        row = result.mappings().first()
        return dict(row) if row else None

    async def get_by_ulpin(self, ulpin: str) -> dict | None:
        """Lookup by ULPIN — most precise national identifier."""
        sql = text(f"""
            SELECT
                k.{settings.KHASRA_PK}              AS id,
                k.{settings.KHASRA_NO_COL}           AS khasra_no,
                k.{settings.KHASRA_ULPIN}            AS ulpin,
                k.{settings.KHASRA_BHUCODE}          AS bhucode,
                k.{settings.KHASRA_AREA_COL}          AS area,
                k.{settings.KHASRA_UNIT_COL}          AS unit,
                k.{settings.KHASRA_LAT_COL}           AS lat,
                k.{settings.KHASRA_LON_COL}           AS lon,
                k.{settings.KHASRA_LANDUSE_COL}       AS landuse_type,
                k.{settings.KHASRA_DIVERTED_COL}      AS is_diverted,
                k.{settings.KHASRA_LGD_COL}           AS lgd_code,
                ST_AsGeoJSON(k.{settings.KHASRA_GEOM_COL})::json AS boundary_geojson,
                ROUND(ST_Area(k.{settings.KHASRA_GEOM_COL}::geography)/10000.0,4) AS area_ha,
                d.{settings.DEMOGRAPHY_NAME}          AS village_name,
                d.{settings.DEMOGRAPHY_NAME_HI}       AS village_name_hi,
                d.{settings.DEMOGRAPHY_DISTRICT_NAME} AS district_name
            FROM {K} k
            JOIN {D} d ON k.{settings.KHASRA_VILLAGE_COL} = d.{settings.DEMOGRAPHY_PK}
            WHERE k.{settings.KHASRA_ULPIN} = :ulpin
        """)
        result = await self.db.execute(sql, {"ulpin": ulpin})
        row    = result.mappings().first()
        return dict(row) if row else None

    # ── Spatial lookups ───────────────────────────────────────────

    async def find_by_gps_point(self, lat: float, lon: float) -> list[dict]:
        """Find khasra that contains a GPS coordinate. Uses ST_Contains."""
        sql = text(f"""
            SELECT
                k.{settings.KHASRA_PK}              AS id,
                k.{settings.KHASRA_NO_COL}           AS khasra_no,
                k.{settings.KHASRA_ULPIN}            AS ulpin,
                k.{settings.KHASRA_AREA_COL}          AS area,
                k.{settings.KHASRA_UNIT_COL}          AS unit,
                k.{settings.KHASRA_LANDUSE_COL}       AS landuse_type,
                k.{settings.KHASRA_LGD_COL}           AS lgd_code,
                d.{settings.DEMOGRAPHY_NAME}          AS village_name,
                d.{settings.DEMOGRAPHY_DISTRICT_NAME} AS district_name
            FROM {K} k
            JOIN {D} d ON k.{settings.KHASRA_VILLAGE_COL} = d.{settings.DEMOGRAPHY_PK}
            WHERE ST_Contains(
                k.{settings.KHASRA_GEOM_COL},
                ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)
            )
        """)
        result = await self.db.execute(sql, {"lat": lat, "lon": lon})
        return [dict(r) for r in result.mappings().fetchall()]

    async def find_near_point(
        self, lat: float, lon: float, radius_meters: float = 100
    ) -> list[dict]:
        """Find khasras within N meters. Uses ST_DWithin (indexed)."""
        sql = text(f"""
            SELECT
                k.{settings.KHASRA_PK}              AS id,
                k.{settings.KHASRA_NO_COL}           AS khasra_no,
                k.{settings.KHASRA_ULPIN}            AS ulpin,
                k.{settings.KHASRA_LAT_COL}           AS lat,
                k.{settings.KHASRA_LON_COL}           AS lon,
                k.{settings.KHASRA_AREA_COL}          AS area,
                k.{settings.KHASRA_LANDUSE_COL}       AS landuse_type,
                d.{settings.DEMOGRAPHY_NAME}          AS village_name,
                ROUND(ST_Distance(
                    k.{settings.KHASRA_GEOM_COL}::geography,
                    ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography
                ), 1) AS distance_meters
            FROM {K} k
            JOIN {D} d ON k.{settings.KHASRA_VILLAGE_COL} = d.{settings.DEMOGRAPHY_PK}
            WHERE ST_DWithin(
                k.{settings.KHASRA_GEOM_COL}::geography,
                ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography,
                :radius
            )
            ORDER BY distance_meters
        """)
        result = await self.db.execute(sql, {
            "lat": lat, "lon": lon, "radius": radius_meters
        })
        return [dict(r) for r in result.mappings().fetchall()]

    async def find_in_bbox(
        self,
        min_lat: float, min_lon: float,
        max_lat: float, max_lon: float,
        limit: int = 1000,
    ) -> list[dict]:
        """Find all khasras in a bounding box. Uses && then ST_Intersects."""
        sql = text(f"""
            SELECT
                k.{settings.KHASRA_PK}              AS id,
                k.{settings.KHASRA_NO_COL}           AS khasra_no,
                k.{settings.KHASRA_ULPIN}            AS ulpin,
                k.{settings.KHASRA_LAT_COL}           AS lat,
                k.{settings.KHASRA_LON_COL}           AS lon,
                k.{settings.KHASRA_AREA_COL}          AS area,
                k.{settings.KHASRA_LANDUSE_COL}       AS landuse_type,
                k.{settings.KHASRA_DIVERTED_COL}      AS is_diverted,
                ST_AsGeoJSON(k.{settings.KHASRA_GEOM_COL})::json AS boundary_geojson,
                d.{settings.DEMOGRAPHY_NAME}          AS village_name,
                d.{settings.DEMOGRAPHY_DISTRICT_NAME} AS district_name
            FROM {K} k
            JOIN {D} d ON k.{settings.KHASRA_VILLAGE_COL} = d.{settings.DEMOGRAPHY_PK}
            WHERE k.{settings.KHASRA_GEOM_COL} &&
                ST_MakeEnvelope(:min_lon, :min_lat, :max_lon, :max_lat, 4326)
              AND ST_Intersects(k.{settings.KHASRA_GEOM_COL},
                ST_MakeEnvelope(:min_lon, :min_lat, :max_lon, :max_lat, 4326))
            LIMIT :limit
        """)
        result = await self.db.execute(sql, {
            "min_lat": min_lat, "min_lon": min_lon,
            "max_lat": max_lat, "max_lon": max_lon, "limit": limit,
        })
        return [dict(r) for r in result.mappings().fetchall()]

    # ── Satellite pipeline queries ────────────────────────────────

    async def get_village_khasras_for_survey(
        self,
        village_id: int,
        season:     str,
        skip_done:  bool = True,
    ) -> list[dict]:
        """
        All khasras for one village with PostGIS boundaries.
        Primary feed for satellite processor — returns GeoJSON boundary
        for rasterio.mask clipping, plus centroid and bounding box.
        Also returns GL agricultural rate for fraud financial estimation.
        """
        done_filter = ""
        if skip_done:
            done_filter = f"""
                AND NOT EXISTS (
                    SELECT 1 FROM {settings.SURVEY_TABLE} sr
                    WHERE sr.khasra_id = k.{settings.KHASRA_PK}
                      AND sr.season = :season
                      AND sr.survey_status = 'done'
                )
            """

        sql = text(f"""
            SELECT
                k.{settings.KHASRA_PK}              AS khasra_id,
                k.{settings.KHASRA_NO_COL}           AS khasra_no,
                k.{settings.KHASRA_ULPIN}            AS ulpin,
                k.{settings.KHASRA_BHUCODE}          AS bhucode,
                k.{settings.KHASRA_LGD_COL}          AS lgd_code,
                k.{settings.KHASRA_VILLAGE_COL}       AS village_id,
                k.{settings.KHASRA_AREA_COL}          AS area_sqm,
                k.{settings.KHASRA_LANDUSE_COL}       AS landuse_type,
                k.{settings.KHASRA_DIVERTED_COL}      AS is_diverted,
                k.{settings.KHASRA_RATE_AGRICULTURAL} AS rate_agricultural,
                k.{settings.KHASRA_RATE_RESIDENTIAL}  AS rate_residential,
                ST_AsGeoJSON(k.{settings.KHASRA_GEOM_COL})::json AS boundary_geojson,
                k.{settings.KHASRA_LAT_COL}           AS lat,
                k.{settings.KHASRA_LON_COL}           AS lon,
                ROUND(ST_Area(k.{settings.KHASRA_GEOM_COL}::geography)/10000.0,4) AS area_hectares,
                ST_XMin(ST_Envelope(k.{settings.KHASRA_GEOM_COL})) AS bbox_min_lon,
                ST_YMin(ST_Envelope(k.{settings.KHASRA_GEOM_COL})) AS bbox_min_lat,
                ST_XMax(ST_Envelope(k.{settings.KHASRA_GEOM_COL})) AS bbox_max_lon,
                ST_YMax(ST_Envelope(k.{settings.KHASRA_GEOM_COL})) AS bbox_max_lat
            FROM {K} k
            WHERE k.{settings.KHASRA_VILLAGE_COL} = :village_id
              AND k.{settings.KHASRA_GEOM_COL} IS NOT NULL
              AND ST_IsValid(k.{settings.KHASRA_GEOM_COL})
              {done_filter}
            ORDER BY k.{settings.KHASRA_NO_COL}
        """)
        result = await self.db.execute(sql, {
            "village_id": village_id, "season": season
        })
        return [dict(r) for r in result.mappings().fetchall()]

    async def get_pending_villages(
        self,
        season:      str,
        district_id: int | None = None,
        limit:       int | None = None,
    ) -> list[dict]:
        """
        Villages with unsurveyed khasras for a season.
        Uses PropAI pre-computed lat/lon columns for centroid —
        no ST_Centroid computation needed per village.
        """
        district_filter = (
            f"AND d.{settings.DEMOGRAPHY_DISTRICT_ID} = :district_id"
            if district_id else ""
        )
        limit_clause = f"LIMIT {limit}" if limit else ""

        sql = text(f"""
            SELECT
                d.{settings.DEMOGRAPHY_PK}            AS village_id,
                d.{settings.DEMOGRAPHY_NAME}           AS village_name,
                d.{settings.DEMOGRAPHY_NAME_HI}        AS village_name_hi,
                d.{settings.DEMOGRAPHY_DISTRICT_NAME}  AS district_name,
                d.{settings.DEMOGRAPHY_SRO_NAME}       AS sro_name,
                d.{settings.DEMOGRAPHY_AREA_TYPE}      AS area_type,
                AVG(k.{settings.KHASRA_LAT_COL})      AS lat,
                AVG(k.{settings.KHASRA_LON_COL})      AS lon,
                ST_YMin(ST_Extent(k.{settings.KHASRA_GEOM_COL})) AS village_min_lat,
                ST_XMin(ST_Extent(k.{settings.KHASRA_GEOM_COL})) AS village_min_lon,
                ST_YMax(ST_Extent(k.{settings.KHASRA_GEOM_COL})) AS village_max_lat,
                ST_XMax(ST_Extent(k.{settings.KHASRA_GEOM_COL})) AS village_max_lon,
                COUNT(k.{settings.KHASRA_PK})         AS total_khasras,
                COUNT(k.{settings.KHASRA_PK}) - COUNT(sr.id) AS pending_khasras
            FROM {D} d
            JOIN {K} k ON k.{settings.KHASRA_VILLAGE_COL} = d.{settings.DEMOGRAPHY_PK}
            LEFT JOIN {settings.SURVEY_TABLE} sr
                ON sr.khasra_id = k.{settings.KHASRA_PK}
               AND sr.season = :season
               AND sr.survey_status = 'done'
            WHERE k.{settings.KHASRA_GEOM_COL} IS NOT NULL
              {district_filter}
            GROUP BY
                d.{settings.DEMOGRAPHY_PK},
                d.{settings.DEMOGRAPHY_NAME},
                d.{settings.DEMOGRAPHY_NAME_HI},
                d.{settings.DEMOGRAPHY_DISTRICT_NAME},
                d.{settings.DEMOGRAPHY_SRO_NAME},
                d.{settings.DEMOGRAPHY_AREA_TYPE}
            HAVING COUNT(k.{settings.KHASRA_PK}) - COUNT(sr.id) > 0
            ORDER BY d.{settings.DEMOGRAPHY_DISTRICT_NAME}, d.{settings.DEMOGRAPHY_NAME}
            {limit_clause}
        """)
        params: dict = {"season": season}
        if district_id:
            params["district_id"] = district_id
        result = await self.db.execute(sql, params)
        return [dict(r) for r in result.mappings().fetchall()]

    # ── District stats ────────────────────────────────────────────

    async def get_district_coverage_stats(self, season: str) -> list[dict]:
        """Survey completion stats per district. Used in admin dashboard."""
        sql = text(f"""
            SELECT
                d.{settings.DEMOGRAPHY_DISTRICT_NAME}           AS district_name,
                d.{settings.DEMOGRAPHY_DISTRICT_HI}             AS district_name_hi,
                COUNT(DISTINCT d.{settings.DEMOGRAPHY_PK})      AS total_villages,
                COUNT(k.{settings.KHASRA_PK})                   AS total_khasras,
                COUNT(sr.id)                                     AS surveyed,
                COUNT(k.{settings.KHASRA_PK}) - COUNT(sr.id)   AS pending,
                ROUND(COUNT(sr.id)::numeric /
                      NULLIF(COUNT(k.{settings.KHASRA_PK}), 0) * 100, 1) AS pct_complete,
                ROUND(AVG(sr.ndvi_mean)::numeric, 4)             AS avg_ndvi,
                ROUND(AVG(sr.health_score)::numeric, 4)          AS avg_health,
                COUNT(CASE WHEN sr.is_fallow THEN 1 END)         AS fallow_plots,
                COUNT(CASE WHEN k.{settings.KHASRA_DIVERTED_COL}
                           THEN 1 END)                           AS diverted_plots,
                ROUND(SUM(ST_Area(k.{settings.KHASRA_GEOM_COL}::geography)) / 10000.0, 2)
                                                                 AS total_area_ha
            FROM {D} d
            JOIN {K} k ON k.{settings.KHASRA_VILLAGE_COL} = d.{settings.DEMOGRAPHY_PK}
            LEFT JOIN {settings.SURVEY_TABLE} sr
                ON sr.khasra_id = k.{settings.KHASRA_PK} AND sr.season = :season
            GROUP BY
                d.{settings.DEMOGRAPHY_DISTRICT_NAME},
                d.{settings.DEMOGRAPHY_DISTRICT_HI}
            ORDER BY d.{settings.DEMOGRAPHY_DISTRICT_NAME}
        """)
        result = await self.db.execute(sql, {"season": season})
        return [dict(r) for r in result.mappings().fetchall()]

    # ── Fraud spatial queries ─────────────────────────────────────

    async def get_fraud_hotspots(
        self, season: str, min_score: float = 0.70
    ) -> list[dict]:
        """
        Khasra-level fraud hotspots for map plotting.
        Uses PropAI lat/lon columns — no computation needed.
        Includes GL agricultural rate for financial impact.
        """
        sql = text(f"""
            SELECT
                k.{settings.KHASRA_PK}               AS id,
                k.{settings.KHASRA_NO_COL}            AS khasra_no,
                k.{settings.KHASRA_ULPIN}             AS ulpin,
                k.{settings.KHASRA_LAT_COL}            AS lat,
                k.{settings.KHASRA_LON_COL}            AS lon,
                k.{settings.KHASRA_RATE_AGRICULTURAL}  AS rate_agricultural,
                k.{settings.KHASRA_LANDUSE_COL}        AS landuse_type,
                k.{settings.KHASRA_DIVERTED_COL}       AS is_diverted,
                d.{settings.DEMOGRAPHY_DISTRICT_NAME}  AS district_name,
                d.{settings.DEMOGRAPHY_NAME}           AS village_name,
                d.{settings.DEMOGRAPHY_NAME_HI}        AS village_name_hi,
                disc.fraud_score,
                disc.mismatch_type,
                disc.risk_level,
                disc.satellite_crop,
                disc.official_crop,
                disc.estimated_fraud_inr,
                ROUND(ST_Area(k.{settings.KHASRA_GEOM_COL}::geography)/10000.0,4) AS area_hectares
            FROM {settings.DISCREPANCY_TABLE} disc
            JOIN {K} k  ON k.{settings.KHASRA_PK}    = disc.khasra_id
            JOIN {D} d  ON d.{settings.DEMOGRAPHY_PK} = k.{settings.KHASRA_VILLAGE_COL}
            WHERE disc.season      = :season
              AND disc.fraud_score >= :min_score
              AND disc.is_mismatch = true
            ORDER BY disc.fraud_score DESC
        """)
        result = await self.db.execute(sql, {
            "season": season, "min_score": min_score
        })
        return [dict(r) for r in result.mappings().fetchall()]

    async def get_district_fraud_polygons(self, season: str) -> list[dict]:
        """District-level fraud density. Uses PropAI lat/lon for centroid."""
        sql = text(f"""
            SELECT
                d.{settings.DEMOGRAPHY_DISTRICT_NAME}          AS district_name,
                d.{settings.DEMOGRAPHY_DISTRICT_HI}            AS district_name_hi,
                COUNT(disc.id)                                  AS total_discrepancies,
                COUNT(CASE WHEN disc.is_mismatch THEN 1 END)   AS mismatches,
                ROUND(COUNT(CASE WHEN disc.is_mismatch THEN 1 END)::numeric /
                      NULLIF(COUNT(disc.id), 0) * 100, 1)      AS mismatch_rate_pct,
                ROUND(AVG(disc.fraud_score)::numeric, 3)        AS avg_fraud_score,
                ROUND(SUM(disc.estimated_fraud_inr)::numeric, 0) AS total_fraud_inr,
                AVG(k.{settings.KHASRA_LAT_COL})               AS district_lat,
                AVG(k.{settings.KHASRA_LON_COL})               AS district_lon
            FROM {settings.DISCREPANCY_TABLE} disc
            JOIN {K} k ON k.{settings.KHASRA_PK}    = disc.khasra_id
            JOIN {D} d ON d.{settings.DEMOGRAPHY_PK} = k.{settings.KHASRA_VILLAGE_COL}
            WHERE disc.season = :season
            GROUP BY
                d.{settings.DEMOGRAPHY_DISTRICT_NAME},
                d.{settings.DEMOGRAPHY_DISTRICT_HI}
            ORDER BY avg_fraud_score DESC NULLS LAST
        """)
        result = await self.db.execute(sql, {"season": season})
        return [dict(r) for r in result.mappings().fetchall()]

    # ── Schema introspection ──────────────────────────────────────

    async def introspect_khasra_table(self) -> dict:
        """Verify PropAI table exists and settings.py column names are correct."""
        cols  = [dict(r) for r in (await self.db.execute(text("""
            SELECT column_name, data_type, is_nullable
            FROM information_schema.columns
            WHERE table_name=$1 AND table_schema='public'
            ORDER BY ordinal_position
        """), (settings.KHASRA_TABLE,))).mappings()]

        geoms = [dict(r) for r in (await self.db.execute(text("""
            SELECT f_geometry_column, srid, type
            FROM geometry_columns WHERE f_table_name=$1
        """), (settings.KHASRA_TABLE,))).mappings()]

        count = (await self.db.execute(
            text(f"SELECT COUNT(*) FROM {settings.KHASRA_TABLE}")
        )).scalar()

        col_names = [c["column_name"] for c in cols]
        checks = {
            "KHASRA_PK":          settings.KHASRA_PK,
            "KHASRA_NO_COL":      settings.KHASRA_NO_COL,
            "KHASRA_ULPIN":       settings.KHASRA_ULPIN,
            "KHASRA_GEOM_COL":    settings.KHASRA_GEOM_COL,
            "KHASRA_LAT_COL":     settings.KHASRA_LAT_COL,
            "KHASRA_LON_COL":     settings.KHASRA_LON_COL,
            "KHASRA_AREA_COL":    settings.KHASRA_AREA_COL,
            "KHASRA_VILLAGE_COL": settings.KHASRA_VILLAGE_COL,
            "KHASRA_LGD_COL":     settings.KHASRA_LGD_COL,
            "KHASRA_ULPIN":       settings.KHASRA_ULPIN,
        }
        validation = {
            k: {"configured": v, "found": v in col_names or v == "geom"}
            for k, v in checks.items()
        }

        return {
            "table":          settings.KHASRA_TABLE,
            "row_count":      count,
            "columns":        cols,
            "geom_columns":   geoms,
            "validation":     validation,
            "all_columns_ok": all(v["found"] for v in validation.values()),
        }
