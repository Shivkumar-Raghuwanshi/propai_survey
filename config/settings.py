"""
config/settings.py
PropAI — All configuration via .env

Fresh VM: instance-20260316-203647
No other projects — standard ports throughout.

Container layout:
  propai-db       → PostgreSQL + PostGIS  (port 5432)
  propai-redis    → Redis Celery broker   (port 6379)
  propai-backend  → FastAPI + Celery      (port 8000)
"""
from functools import lru_cache
from pathlib import Path
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── App ───────────────────────────────────────────────────────
    app_name:    str  = "PropAI"
    app_version: str  = "1.0.0"
    app_env:     str  = "production"
    debug:       bool = False
    api_prefix:  str  = "/api/v1"
    secret_key:  str  = "change-in-production-min-32-chars"
    allowed_origins: list[str] = ["http://localhost:3000"]

    # ── propai-db (PostgreSQL + PostGIS, port 5432) ───────────────
    # Inside docker-compose network: host = "propai-db"
    # From VS Code terminal on VM:   host = "localhost" port = 5432
    DB_HOST:         str = "propai-db"
    DB_PORT:         int = 5432
    DB_NAME:         str = "propai"
    DB_USER:         str = "postgres"
    DB_PASSWORD:     str = "changeme"
    DB_POOL_SIZE:    int = 20
    DB_MAX_OVERFLOW: int = 10

    @property
    def DATABASE_URL(self) -> str:
        return (
            f"postgresql+asyncpg://{self.DB_USER}:{self.DB_PASSWORD}"
            f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"
        )

    @property
    def DATABASE_URL_SYNC(self) -> str:
        return (
            f"postgresql+psycopg2://{self.DB_USER}:{self.DB_PASSWORD}"
            f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"
        )

    # ── PropAI Auth (own JWT) ─────────────────────────────────────
    JWT_SECRET:                  str = "change-this-jwt-secret-min-32-chars"
    JWT_ALGORITHM:               str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480

    # ── propai_khasra_parcels ─────────────────────────────────────
    KHASRA_TABLE:             str = "propai_khasra_parcels"
    KHASRA_PK:                str = "id"
    KHASRA_NO_COL:            str = "khasra_no"
    KHASRA_ID_COL:            str = "khasra_id"
    KHASRA_KID_COL:           str = "kid"
    KHASRA_ULPIN:             str = "ulpin"
    KHASRA_BHUCODE:           str = "bhucode"
    KHASRA_GEOM_COL:          str = "geom"
    KHASRA_LAT_COL:           str = "lat"
    KHASRA_LON_COL:           str = "long"
    KHASRA_AREA_COL:          str = "area"
    KHASRA_UNIT_COL:          str = "unit"
    KHASRA_SRID:              int = 4326
    KHASRA_VILLAGE_COL:       str = "village_id"
    KHASRA_DISTRICT_COL:      str = "district_code"
    KHASRA_TEHSIL_COL:        str = "tehsil_code"
    KHASRA_LGD_COL:           str = "lgd_code"
    KHASRA_LANDUSE_COL:       str = "landuse_type"
    KHASRA_DIVERTED_COL:      str = "is_diverted"
    KHASRA_RATE_RESIDENTIAL:  str = "rate_plot_residential"
    KHASRA_RATE_COMMERCIAL:   str = "rate_plot_commercial"
    KHASRA_RATE_INDUSTRIAL:   str = "rate_plot_industrial"
    KHASRA_RATE_AGRICULTURAL: str = "rate_plot_agricultural"

    # ── propai_demography ─────────────────────────────────────────
    DEMOGRAPHY_TABLE:         str = "propai_demography"
    DEMOGRAPHY_PK:            str = "id"
    DEMOGRAPHY_NAME:          str = "name"
    DEMOGRAPHY_NAME_HI:       str = "name_hi"
    DEMOGRAPHY_NAME_EN:       str = "name_en"
    DEMOGRAPHY_DISTRICT_ID:   str = "district_id"
    DEMOGRAPHY_DISTRICT_NAME: str = "district_name"
    DEMOGRAPHY_DISTRICT_HI:   str = "district_name_hi"
    DEMOGRAPHY_SRO_ID:        str = "sro_id"
    DEMOGRAPHY_SRO_NAME:      str = "sro_name"
    DEMOGRAPHY_AREA_TYPE:     str = "area_type"

    # ── propai_gl_rates ───────────────────────────────────────────
    GL_RATES_TABLE:           str = "propai_gl_rates"
    GL_RATE_COLONY_FK:        str = "colony_id"
    GL_RATE_YEAR:             str = "financial_year"
    GL_RATE_RES:              str = "rate_plot_residential"
    GL_RATE_COM:              str = "rate_plot_commercial"
    GL_RATE_IND:              str = "rate_plot_industrial"
    GL_RATE_AGRI_IRR:         str = "rate_agri_land_irrigated"
    GL_RATE_AGRI_UNIRR:       str = "rate_agri_land_unirrigated"
    GL_RATE_AGRI_PLOT_RES:    str = "rate_agri_plot_residential"
    GL_RATE_AGRI_PLOT_COM:    str = "rate_agri_plot_commercial"
    GL_RATE_BUILDING_RCC:     str = "rate_building_rcc"
    GL_RATE_BUILDING_SHOP:    str = "rate_building_shop"
    GL_RATE_BUILDING_GODOWN:  str = "rate_building_godown"
    GL_RATE_VERSION:          str = "gl_version_no"

    # ── propai_duty_rates ─────────────────────────────────────────
    DUTY_RATES_TABLE:         str = "propai_duty_rates"
    DUTY_PRINCIPAL:           str = "principal_stamp_duty"
    DUTY_PRINCIPAL_TYPE:      str = "principal_stamp_duty_type"
    DUTY_MUNICIPAL:           str = "municipal_duty"
    DUTY_REG_FEE:             str = "registration_fee"
    DUTY_UPKAR:               str = "upkar"
    DUTY_JANTRI:              str = "jantri_surcharge"
    DUTY_MIN:                 str = "min_stamp_duty"
    DUTY_MAX:                 str = "max_stamp_duty"

    # ── Audit result tables (created by Alembic) ──────────────────
    SURVEY_TABLE:      str = "propai_survey_results"
    DISCREPANCY_TABLE: str = "propai_discrepancies"
    OFFICIAL_TABLE:    str = "propai_official_records"
    PATWARI_TABLE:     str = "propai_patwari_audits"
    JOBS_TABLE:        str = "propai_processing_jobs"

    # ── propai-redis (port 6379) ──────────────────────────────────
    REDIS_URL:             str = "redis://propai-redis:6379/0"
    CELERY_BROKER_URL:     str = "redis://propai-redis:6379/1"
    CELERY_RESULT_BACKEND: str = "redis://propai-redis:6379/2"

    # ── Copernicus (free Sentinel-2/1) ────────────────────────────
    COPERNICUS_USER:          str = ""
    COPERNICUS_PASSWORD:      str = ""
    COPERNICUS_CATALOGUE_URL: str = "https://catalogue.dataspace.copernicus.eu/odata/v1/Products"
    COPERNICUS_TOKEN_URL:     str = "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
    COPERNICUS_DOWNLOAD_URL:  str = "https://download.dataspace.copernicus.eu/odata/v1"
    MAX_CLOUD_COVER:          int = 20
    LOOKBACK_DAYS:            int = 30
    SATELLITE_DIR:            str = "data/satellite"

    # ── ML model ──────────────────────────────────────────────────
    MODEL_PATH:                 str   = "data/models/propai_crop_v1.pkl"
    MODEL_CONFIDENCE_THRESHOLD: float = 0.65

    # ── Audit ─────────────────────────────────────────────────────
    FRAUD_SCORE_THRESHOLD:    float = 0.70
    MIN_CONFIDENCE_FOR_AUDIT: float = 0.65
    REPORTS_DIR:              str   = "data/reports"

    # ── Observability ─────────────────────────────────────────────
    LOG_LEVEL:          str  = "INFO"
    PROMETHEUS_ENABLED: bool = True
    SENTRY_DSN:         str  = ""

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def parse_origins(cls, v):
        if isinstance(v, str):
            return [o.strip() for o in v.split(",")]
        return v

    @property
    def satellite_path(self) -> Path:
        p = Path(self.SATELLITE_DIR)
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def reports_path(self) -> Path:
        p = Path(self.REPORTS_DIR)
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def khasra_join_sql(self) -> str:
        return (
            f"JOIN {self.DEMOGRAPHY_TABLE} d "
            f"ON k.{self.KHASRA_VILLAGE_COL} = d.{self.DEMOGRAPHY_PK}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
