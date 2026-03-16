"""
apps/api/routers/survey.py
"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional
from db.database import get_db
from db.repositories.postgis_repo import PostGISKhasraRepository

router = APIRouter()


@router.post("/trigger")
async def trigger_survey(
    season:   str = Query(..., example="kharif_2024"),
    year:     int = Query(2024),
    district: Optional[str] = Query(None),
):
    from apps.worker.tasks.satellite_tasks import trigger_season_survey
    task = trigger_season_survey.apply_async(
        args=[season, year, district], queue="satellite"
    )
    return {"job_id": task.id, "season": season, "district": district or "All MP"}


@router.get("/progress/{season}")
async def survey_progress(
    season:   str,
    district: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    repo = PostGISKhasraRepository(db)
    return {
        "season":    season,
        "districts": await repo.get_district_coverage_stats(season),
    }


@router.get("/result/{parcel_id}")
async def get_result(
    parcel_id: str,
    season:    str = Query(...),
    db: AsyncSession = Depends(get_db),
):
    from db.repositories.survey_repo import SurveyRepository
    from db.repositories.postgis_repo import PostGISKhasraRepository
    khasra_repo = PostGISKhasraRepository(db)
    survey_repo = SurveyRepository(db)
    khasra = await khasra_repo.get_by_parcel_id(parcel_id)
    if not khasra:
        from fastapi import HTTPException
        raise HTTPException(404, "Khasra not found")
    return await survey_repo.get(khasra["id"], season)
