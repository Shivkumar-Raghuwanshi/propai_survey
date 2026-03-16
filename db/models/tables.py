"""
db/models/tables.py

TWO categories of models:

1. EXISTING TABLES (read from your PostGIS DB — no migration needed):
   - KhasraBoundary  → your existing khasra geometry table
   - Village         → your existing village table

2. NEW TABLES (created by Alembic migration — audit results):
   - SurveyResult    → satellite crop data per khasra per season
   - OfficialRecord  → patwari declared crop (imported from Bhulekh/PMFBY)
   - Discrepancy     → fraud detection result
   - PatwariAudit    → aggregated patwari fraud summary
   - ProcessingJob   → background job tracking

All PostGIS geometry types handled via GeoAlchemy2.
"""

from datetime import datetime
from sqlalchemy import (
    BigInteger, Boolean, Column, DateTime, Float,
    ForeignKey, Index, Integer, String, Text,
    UniqueConstraint, func,
)
from sqlalchemy.orm import DeclarativeBase, relationship, mapped_column
from geoalchemy2 import Geometry
from config.settings import settings


class Base(DeclarativeBase):
    pass


# ═══════════════════════════════════════════════════════════════════
# EXISTING TABLES — mapped to your PostGIS schema
# These use __tablename__ from settings so they match your DB exactly
# ═══════════════════════════════════════════════════════════════════

class KhasraBoundary(Base):
    """
    Maps to YOUR existing khasra boundary table in PostGIS.
    Column names auto-configured from settings.py.
    Run discover_schema.py to find your exact column names,
    then update settings.py accordingly.
    """
    __tablename__ = settings.KHASRA_TABLE   # e.g. "khasras"

    # Primary key — usually parcel_id or id
    id          = Column(BigInteger, primary_key=True, autoincrement=True)
    parcel_id   = Column(String(50),  index=True, unique=True, nullable=True)
    parcel_no   = Column(String(50),  index=True, nullable=True)
    base_parcel = Column(String(50),  nullable=True)
    village_lgd = Column(String(20),  index=True, nullable=True)
    district    = Column(String(100), index=True, nullable=True)
    tehsil      = Column(String(100), nullable=True)
    village     = Column(String(100), nullable=True)

    # PostGIS geometry — the actual boundary polygon
    geom        = Column(
        Geometry(
            geometry_type="GEOMETRY",   # accepts POLYGON or MULTIPOLYGON
            srid=settings.KHASRA_SRID,  # 4326 = WGS84 lat/lon
        ),
        nullable=True,
    )

    # Computed area (can be NULL if not pre-calculated)
    area_sqm      = Column(Float, nullable=True)
    area_hectares = Column(Float, nullable=True)

    # Relationships to new tables
    surveys       = relationship("SurveyResult",  back_populates="khasra", lazy="dynamic")
    discrepancies = relationship("Discrepancy",   back_populates="khasra", lazy="dynamic")
    official_records = relationship("OfficialRecord", back_populates="khasra", lazy="dynamic")

    __table_args__ = (
        Index("idx_khasra_geom_gist", "geom", postgresql_using="gist"),
        Index("idx_khasra_village",   "village_lgd"),
        Index("idx_khasra_district",  "district"),
        {"extend_existing": True},  # don't fail if table already exists
    )


class Village(Base):
    """Maps to your existing village table."""
    __tablename__ = settings.VILLAGE_TABLE  # e.g. "villages"

    id              = Column(BigInteger, primary_key=True, autoincrement=True)
    lgd_code        = Column(String(20),  unique=True, index=True)
    district_name   = Column(String(100), index=True)
    district_name_hi= Column(String(100))
    tehsil_name     = Column(String(100), index=True)
    tehsil_name_hi  = Column(String(100))
    village_name    = Column(String(100))
    village_name_hi = Column(String(100))
    khasra_count    = Column(Integer, default=0)

    # PostGIS point for village centroid
    centroid        = Column(Geometry("POINT", srid=4326), nullable=True)
    lat             = Column(Float, nullable=True)
    lon             = Column(Float, nullable=True)
    geocoded        = Column(Integer, default=0)  # 0=pending 1=done 2=failed

    __table_args__ = (
        Index("idx_village_centroid_gist", "centroid", postgresql_using="gist"),
        {"extend_existing": True},
    )


# ═══════════════════════════════════════════════════════════════════
# NEW TABLES — created by Alembic migration
# These store satellite survey results and fraud audit data
# ═══════════════════════════════════════════════════════════════════

class SurveyResult(Base):
    """
    Satellite survey result — one row per khasra per season.
    50L khasras × 10 seasons = 50 crore rows max.
    Partitioned by season for performance.
    """
    __tablename__ = "propai_survey_results"

    id               = Column(BigInteger, primary_key=True, autoincrement=True)
    khasra_id        = Column(BigInteger, ForeignKey(f"{settings.KHASRA_TABLE}.id"),
                              nullable=False, index=True)
    season           = Column(String(20),  nullable=False)  # "kharif_2024"
    year             = Column(Integer,     nullable=False)
    season_type      = Column(String(10))                   # "kharif" | "rabi"

    # ── Sentinel-2 optical indices ────────────────────────────────
    ndvi_mean        = Column(Float)   # -1 to 1, healthy crop > 0.5
    ndvi_p10         = Column(Float)   # stressed patches
    ndvi_p50         = Column(Float)   # median
    ndvi_p90         = Column(Float)   # best area
    evi_mean         = Column(Float)   # enhanced vegetation
    lswi_mean        = Column(Float)   # leaf water content
    ndwi_mean        = Column(Float)   # water bodies
    savi_mean        = Column(Float)   # soil adjusted
    ndre_mean        = Column(Float)   # chlorophyll stress

    # ── Sentinel-1 SAR (cloud-proof, kharif monsoon) ─────────────
    sar_vv_mean      = Column(Float)   # vertical-vertical backscatter
    sar_vh_mean      = Column(Float)   # vertical-horizontal backscatter
    sar_vv_vh_ratio  = Column(Float)   # crop structure indicator

    # ── AI classification ─────────────────────────────────────────
    crop_type        = Column(String(100))
    crop_confidence  = Column(Float)        # 0.0 – 1.0
    crop_top3        = Column(Text)         # JSON: [["Soybean",0.89],...]
    growth_stage     = Column(String(50))   # early|vegetative|flowering|peak
    is_fallow        = Column(Boolean, default=False)
    health_score     = Column(Float)        # 0.0 – 1.0
    health_label     = Column(String(20))   # excellent|good|moderate|stressed|poor
    stress_zones_pct = Column(Float)        # % of plot below NDVI 0.35

    # ── Imagery metadata ──────────────────────────────────────────
    imagery_date     = Column(String(20))   # "2024-09-15"
    cloud_cover_pct  = Column(Float)
    satellite_source = Column(String(30), default="Sentinel-2")
    model_version    = Column(String(20), default="v1")
    valid_pixel_pct  = Column(Float)        # % of pixels with valid data

    # ── Processing status ─────────────────────────────────────────
    survey_status    = Column(String(20), default="pending")
    error_message    = Column(Text)
    surveyed_at      = Column(DateTime)
    created_at       = Column(DateTime, default=func.now())

    # Relationships
    khasra = relationship("KhasraBoundary", back_populates="surveys")

    __table_args__ = (
        UniqueConstraint("khasra_id", "season", name="uq_survey_khasra_season"),
        Index("idx_survey_khasra_season",  "khasra_id", "season"),
        Index("idx_survey_status",         "survey_status"),
        Index("idx_survey_crop_type",      "crop_type"),
        Index("idx_survey_season_year",    "season", "year"),
    )


class OfficialRecord(Base):
    """
    Official patwari girdawari declaration.
    Imported from MP Bhulekh / PMFBY portal via RTI.
    This is what we COMPARE against satellite truth.
    """
    __tablename__ = "propai_official_records"

    id               = Column(BigInteger, primary_key=True, autoincrement=True)
    khasra_id        = Column(BigInteger, ForeignKey(f"{settings.KHASRA_TABLE}.id"),
                              nullable=False, index=True)
    season           = Column(String(20), nullable=False)
    year             = Column(Integer,    nullable=False)

    # Patwari declared values
    declared_crop    = Column(String(100))
    declared_area_ha = Column(Float)
    owner_name       = Column(String(200))
    patwari_id       = Column(String(50),  index=True)
    patwari_name     = Column(String(200))
    tehsil_code      = Column(String(20))
    record_date      = Column(String(20))

    # Data source
    source           = Column(String(50))  # "bhulekh"|"pmfby"|"manual"
    raw_data         = Column(Text)        # original JSON from source
    imported_at      = Column(DateTime, default=func.now())

    # Relationship
    khasra = relationship("KhasraBoundary", back_populates="official_records")

    __table_args__ = (
        UniqueConstraint("khasra_id", "season", "source",
                         name="uq_official_khasra_season_source"),
        Index("idx_official_patwari", "patwari_id"),
        Index("idx_official_season",  "season"),
    )


class Discrepancy(Base):
    """
    Fraud detection result — satellite truth vs patwari declaration.
    One row per khasra per season where a comparison was possible.
    """
    __tablename__ = "propai_discrepancies"

    id                    = Column(BigInteger, primary_key=True, autoincrement=True)
    khasra_id             = Column(BigInteger, ForeignKey(f"{settings.KHASRA_TABLE}.id"),
                                   nullable=False, index=True)
    season                = Column(String(20), nullable=False, index=True)
    year                  = Column(Integer,    nullable=False)

    # Satellite evidence
    satellite_crop        = Column(String(100))
    satellite_ndvi        = Column(Float)
    satellite_confidence  = Column(Float)

    # Official patwari record
    official_crop         = Column(String(100))
    official_area_ha      = Column(Float)
    patwari_id            = Column(String(50), index=True)

    # Fraud analysis
    is_mismatch           = Column(Boolean, default=False, index=True)
    mismatch_type         = Column(String(50))
    # CROP_SUBSTITUTION — different crop declared
    # FALSE_CROP         — declared crop where satellite shows fallow
    # FALLOW_MISREPORT   — declared fallow where satellite shows crop
    # AREA_INFLATION     — declared area exceeds satellite estimate

    fraud_score           = Column(Float, index=True)  # 0.0 – 1.0
    estimated_fraud_inr   = Column(Float)
    risk_level            = Column(String(20), index=True)  # LOW|MEDIUM|HIGH|CRITICAL

    # Evidence for report
    evidence_notes        = Column(Text)
    satellite_image_url   = Column(String(500))
    ndvi_map_url          = Column(String(500))

    # Workflow
    status      = Column(String(20), default="open", index=True)
    reviewed_by = Column(String(100))
    reviewed_at = Column(DateTime)
    created_at  = Column(DateTime, default=func.now())
    updated_at  = Column(DateTime, default=func.now(), onupdate=func.now())

    # Relationship
    khasra = relationship("KhasraBoundary", back_populates="discrepancies")

    __table_args__ = (
        UniqueConstraint("khasra_id", "season", name="uq_discrepancy_khasra_season"),
        Index("idx_discrepancy_fraud_score", "fraud_score"),
        Index("idx_discrepancy_patwari",     "patwari_id"),
        Index("idx_discrepancy_risk_season", "risk_level", "season"),
        Index("idx_discrepancy_mismatch",    "is_mismatch"),
    )


class PatwariAudit(Base):
    """
    Aggregated patwari fraud summary — one row per patwari per season.
    Key table for identifying systematic fraud patterns.
    """
    __tablename__ = "propai_patwari_audits"

    id                        = Column(BigInteger, primary_key=True, autoincrement=True)
    patwari_id                = Column(String(50),  nullable=False, index=True)
    patwari_name              = Column(String(200))
    tehsil                    = Column(String(100))
    district                  = Column(String(100), index=True)
    season                    = Column(String(20),  nullable=False)
    year                      = Column(Integer)

    # Stats
    total_plots               = Column(Integer, default=0)
    mismatch_count            = Column(Integer, default=0)
    mismatch_rate             = Column(Float)   # 0.0 – 1.0
    avg_fraud_score           = Column(Float)
    estimated_fraud_inr       = Column(Float)
    risk_level                = Column(String(20), index=True)

    # Trend analysis (filled after 2+ seasons)
    prev_season_mismatch_rate = Column(Float)
    trend                     = Column(String(20))  # INCREASING|STABLE|DECREASING

    computed_at = Column(DateTime, default=func.now())

    __table_args__ = (
        UniqueConstraint("patwari_id", "season", name="uq_patwari_audit_season"),
        Index("idx_patwari_risk_season", "risk_level", "season"),
        Index("idx_patwari_district",    "district", "season"),
    )


class ProcessingJob(Base):
    """Background job tracker — all Celery tasks logged here."""
    __tablename__ = "propai_processing_jobs"

    id            = Column(BigInteger, primary_key=True, autoincrement=True)
    job_id        = Column(String(100), unique=True, index=True)  # Celery task ID
    job_type      = Column(String(50),  index=True)  # satellite|classify|audit|report
    status        = Column(String(20),  default="pending", index=True)
    season        = Column(String(20))
    district      = Column(String(100))
    total         = Column(Integer, default=0)
    completed     = Column(Integer, default=0)
    failed        = Column(Integer, default=0)
    error_message = Column(Text)
    started_at    = Column(DateTime)
    completed_at  = Column(DateTime)
    created_at    = Column(DateTime, default=func.now())
    created_by    = Column(String(100))

    @property
    def progress_pct(self) -> float:
        if not self.total:
            return 0.0
        return round(self.completed / self.total * 100, 1)
