"""
db/database.py
Async PostgreSQL + PostGIS engine.
Uses YOUR existing database — read/write with full PostGIS support.
"""

from collections.abc import AsyncGenerator
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    AsyncConnection,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy import event, text
from config.settings import settings

# ── Engine ────────────────────────────────────────────────────────────────────
engine = create_async_engine(
    settings.DATABASE_URL,
    pool_size=settings.DB_POOL_SIZE,
    max_overflow=settings.DB_MAX_OVERFLOW,
    pool_pre_ping=True,         # reconnect on stale connections
    pool_recycle=3600,          # recycle connections every hour
    echo=settings.debug,
    # PostGIS-specific: enable ST_* functions
    connect_args={"server_settings": {"jit": "off"}},
)

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


# ── FastAPI dependency ────────────────────────────────────────────────────────
async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Yields async DB session — use as FastAPI dependency."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


# ── Raw connection for spatial queries ───────────────────────────────────────
async def get_raw_connection() -> AsyncGenerator[AsyncConnection, None]:
    """
    Yields raw async connection for complex spatial SQL.
    Use when you need ST_* functions with raw text queries.
    """
    async with engine.connect() as conn:
        yield conn


# ── Health check ──────────────────────────────────────────────────────────────
async def check_db_health() -> dict:
    """Verify PostGIS is available and return version info."""
    async with AsyncSessionLocal() as session:
        result = await session.execute(text("""
            SELECT
                version()                    AS pg_version,
                PostGIS_Version()            AS postgis_version,
                current_database()           AS database,
                (SELECT COUNT(*) FROM geometry_columns) AS geom_tables
        """))
        row = result.mappings().first()
        return dict(row) if row else {}
