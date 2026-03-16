"""
db/migrations/versions/001_create_audit_tables.py
Creates ONLY the new audit tables in your existing PostGIS database.
Your khasra/village tables are NEVER modified.
"""

from alembic import op
import sqlalchemy as sa

revision = "001"
down_revision = None


def upgrade() -> None:

    # ── survey_results ────────────────────────────────────────────
    op.create_table("propai_survey_results",
        sa.Column("id",              sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("khasra_id",       sa.BigInteger, sa.ForeignKey("propai_khasra_parcels.id"), nullable=False),
        sa.Column("season",          sa.String(20),  nullable=False),
        sa.Column("year",            sa.Integer,     nullable=False),
        sa.Column("season_type",     sa.String(10)),
        sa.Column("ndvi_mean",       sa.Float),
        sa.Column("ndvi_p10",        sa.Float),
        sa.Column("ndvi_p50",        sa.Float),
        sa.Column("ndvi_p90",        sa.Float),
        sa.Column("evi_mean",        sa.Float),
        sa.Column("lswi_mean",       sa.Float),
        sa.Column("ndwi_mean",       sa.Float),
        sa.Column("savi_mean",       sa.Float),
        sa.Column("ndre_mean",       sa.Float),
        sa.Column("sar_vv_mean",     sa.Float),
        sa.Column("sar_vh_mean",     sa.Float),
        sa.Column("sar_vv_vh_ratio", sa.Float),
        sa.Column("crop_type",       sa.String(100)),
        sa.Column("crop_confidence", sa.Float),
        sa.Column("crop_top3",       sa.Text),
        sa.Column("growth_stage",    sa.String(50)),
        sa.Column("is_fallow",       sa.Boolean, default=False),
        sa.Column("health_score",    sa.Float),
        sa.Column("health_label",    sa.String(20)),
        sa.Column("stress_zones_pct",sa.Float),
        sa.Column("imagery_date",    sa.String(20)),
        sa.Column("cloud_cover_pct", sa.Float),
        sa.Column("satellite_source",sa.String(30), default="Sentinel-2"),
        sa.Column("model_version",   sa.String(20), default="v1"),
        sa.Column("valid_pixel_pct", sa.Float),
        sa.Column("survey_status",   sa.String(20), default="pending"),
        sa.Column("error_message",   sa.Text),
        sa.Column("surveyed_at",     sa.DateTime),
        sa.Column("created_at",      sa.DateTime, server_default=sa.func.now()),
        sa.UniqueConstraint("khasra_id", "season", name="uq_propai_survey_khasra_season"),
    )
    op.create_index("idx_survey_khasra_season", "propai_survey_results", ["khasra_id", "season"])
    op.create_index("idx_survey_status",        "propai_survey_results", ["survey_status"])
    op.create_index("idx_survey_crop",          "propai_survey_results", ["crop_type"])
    op.create_index("idx_survey_season",        "propai_survey_results", ["season"])

    # ── official_records ──────────────────────────────────────────
    op.create_table("propai_official_records",
        sa.Column("id",               sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("khasra_id",        sa.BigInteger, sa.ForeignKey("propai_khasra_parcels.id"), nullable=False),
        sa.Column("season",           sa.String(20),  nullable=False),
        sa.Column("year",             sa.Integer,     nullable=False),
        sa.Column("declared_crop",    sa.String(100)),
        sa.Column("declared_area_ha", sa.Float),
        sa.Column("owner_name",       sa.String(200)),
        sa.Column("patwari_id",       sa.String(50)),
        sa.Column("patwari_name",     sa.String(200)),
        sa.Column("tehsil_code",      sa.String(20)),
        sa.Column("record_date",      sa.String(20)),
        sa.Column("source",           sa.String(50)),
        sa.Column("raw_data",         sa.Text),
        sa.Column("imported_at",      sa.DateTime, server_default=sa.func.now()),
        sa.UniqueConstraint("khasra_id", "season", "source", name="uq_propai_official_khasra_season"),
    )
    op.create_index("idx_official_patwari", "propai_official_records", ["patwari_id"])
    op.create_index("idx_official_season",  "propai_official_records", ["season"])

    # ── discrepancies ─────────────────────────────────────────────
    op.create_table("propai_discrepancies",
        sa.Column("id",                   sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("khasra_id",            sa.BigInteger, sa.ForeignKey("propai_khasra_parcels.id"), nullable=False),
        sa.Column("season",               sa.String(20),  nullable=False),
        sa.Column("year",                 sa.Integer),
        sa.Column("satellite_crop",       sa.String(100)),
        sa.Column("satellite_ndvi",       sa.Float),
        sa.Column("satellite_confidence", sa.Float),
        sa.Column("official_crop",        sa.String(100)),
        sa.Column("official_area_ha",     sa.Float),
        sa.Column("patwari_id",           sa.String(50)),
        sa.Column("is_mismatch",          sa.Boolean, default=False),
        sa.Column("mismatch_type",        sa.String(50)),
        sa.Column("fraud_score",          sa.Float),
        sa.Column("estimated_fraud_inr",  sa.Float),
        sa.Column("risk_level",           sa.String(20)),
        sa.Column("evidence_notes",       sa.Text),
        sa.Column("satellite_image_url",  sa.String(500)),
        sa.Column("ndvi_map_url",         sa.String(500)),
        sa.Column("status",               sa.String(20), default="open"),
        sa.Column("reviewed_by",          sa.String(100)),
        sa.Column("reviewed_at",          sa.DateTime),
        sa.Column("created_at",           sa.DateTime, server_default=sa.func.now()),
        sa.UniqueConstraint("khasra_id", "season", name="uq_propai_discrepancy_khasra_season"),
    )
    op.create_index("idx_discrepancy_fraud",    "propai_discrepancies", ["fraud_score"])
    op.create_index("idx_discrepancy_patwari",  "propai_discrepancies", ["patwari_id"])
    op.create_index("idx_discrepancy_risk",     "propai_discrepancies", ["risk_level"])
    op.create_index("idx_discrepancy_mismatch", "propai_discrepancies", ["is_mismatch"])
    op.create_index("idx_discrepancy_season",   "propai_discrepancies", ["season"])

    # ── patwari_audits ────────────────────────────────────────────
    op.create_table("propai_patwari_audits",
        sa.Column("id",                        sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("patwari_id",                sa.String(50),  nullable=False),
        sa.Column("patwari_name",              sa.String(200)),
        sa.Column("tehsil",                    sa.String(100)),
        sa.Column("district",                  sa.String(100)),
        sa.Column("season",                    sa.String(20),  nullable=False),
        sa.Column("year",                      sa.Integer),
        sa.Column("total_plots",               sa.Integer, default=0),
        sa.Column("mismatch_count",            sa.Integer, default=0),
        sa.Column("mismatch_rate",             sa.Float),
        sa.Column("avg_fraud_score",           sa.Float),
        sa.Column("estimated_fraud_inr",       sa.Float),
        sa.Column("risk_level",                sa.String(20)),
        sa.Column("prev_season_mismatch_rate", sa.Float),
        sa.Column("trend",                     sa.String(20)),
        sa.Column("computed_at",               sa.DateTime, server_default=sa.func.now()),
        sa.UniqueConstraint("patwari_id", "season", name="uq_propai_patwari_audit_season"),
    )
    op.create_index("idx_patwari_risk",     "propai_patwari_audits", ["risk_level", "season"])
    op.create_index("idx_patwari_district", "propai_patwari_audits", ["district", "season"])

    # ── processing_jobs ───────────────────────────────────────────
    op.create_table("propai_processing_jobs",
        sa.Column("id",            sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("job_id",        sa.String(100), unique=True),
        sa.Column("job_type",      sa.String(50)),
        sa.Column("status",        sa.String(20), default="pending"),
        sa.Column("season",        sa.String(20)),
        sa.Column("district",      sa.String(100)),
        sa.Column("total",         sa.Integer, default=0),
        sa.Column("completed",     sa.Integer, default=0),
        sa.Column("failed",        sa.Integer, default=0),
        sa.Column("error_message", sa.Text),
        sa.Column("started_at",    sa.DateTime),
        sa.Column("completed_at",  sa.DateTime),
        sa.Column("created_at",    sa.DateTime, server_default=sa.func.now()),
        sa.Column("created_by",    sa.String(100)),
    )


def downgrade() -> None:
    op.drop_table("propai_processing_jobs")
    op.drop_table("propai_patwari_audits")
    op.drop_table("propai_discrepancies")
    op.drop_table("propai_official_records")
    op.drop_table("propai_survey_results")
