"""
apps/api/routers/khasra.py
Khasra lookup endpoints — uses PropAI PostGIS data directly.
Supports lookup by khasra_no+village_id, ULPIN, GPS point, and bounding box.
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from db.database import get_db
from db.repositories.postgis_repo import PostGISKhasraRepository

router = APIRouter()


@router.get("/by-number")
async def get_khasra_by_number(
    khasra_no:  str = Query(..., example="16/1"),
    village_id: int = Query(..., example=99291),
    db: AsyncSession = Depends(get_db),
):
    """Get khasra by number + village_id. Returns boundary GeoJSON, area, GL rates."""
    repo   = PostGISKhasraRepository(db)
    result = await repo.get_by_khasra_no(khasra_no, village_id)
    if not result:
        raise HTTPException(404, f"Khasra '{khasra_no}' not found in village {village_id}")
    return result


@router.get("/by-ulpin/{ulpin}")
async def get_by_ulpin(ulpin: str, db: AsyncSession = Depends(get_db)):
    """Lookup by ULPIN — Unique Land Parcel Identification Number (national ID)."""
    repo   = PostGISKhasraRepository(db)
    result = await repo.get_by_ulpin(ulpin)
    if not result:
        raise HTTPException(404, f"ULPIN '{ulpin}' not found")
    return result


@router.get("/at-point")
async def at_gps_point(
    lat: float = Query(..., example=23.2599),
    lon: float = Query(..., example=77.4126),
    db: AsyncSession = Depends(get_db),
):
    """Find khasra containing a GPS coordinate. Uses ST_Contains on exact boundary."""
    repo = PostGISKhasraRepository(db)
    return await repo.find_by_gps_point(lat, lon)


@router.get("/near-point")
async def near_point(
    lat:    float = Query(...),
    lon:    float = Query(...),
    radius: float = Query(100, description="Meters"),
    db: AsyncSession = Depends(get_db),
):
    """All khasras within N meters of a GPS point. Uses ST_DWithin."""
    repo = PostGISKhasraRepository(db)
    return await repo.find_near_point(lat, lon, radius)


@router.get("/in-bbox")
async def in_bbox(
    min_lat: float = Query(...),
    min_lon: float = Query(...),
    max_lat: float = Query(...),
    max_lon: float = Query(...),
    limit:   int   = Query(1000, le=5000),
    db: AsyncSession = Depends(get_db),
):
    """All khasras in a bounding box. Uses && then ST_Intersects."""
    repo = PostGISKhasraRepository(db)
    return await repo.find_in_bbox(min_lat, min_lon, max_lat, max_lon, limit)


@router.get("/schema/validate")
async def validate_schema(db: AsyncSession = Depends(get_db)):
    """Validate PropAI table/column names in settings.py against actual schema."""
    repo = PostGISKhasraRepository(db)
    return await repo.introspect_khasra_table()
