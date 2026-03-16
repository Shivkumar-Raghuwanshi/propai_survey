"""
apps/worker/tasks/satellite_tasks.py
Background tasks for satellite download and crop classification.
"""

import asyncio
import logging
from datetime import datetime
from celery import shared_task
from celery.utils.log import get_task_logger

log = get_task_logger(__name__)


@shared_task(bind=True, max_retries=3, default_retry_delay=300)
def process_village(
    self,
    lgd_code:    str,
    lat:         float,
    lon:         float,
    season:      str,
    target_date: str,
):
    """
    Full pipeline for one village:
      1. Find best Sentinel-2/1 tile
      2. Download tile
      3. Clip to each khasra boundary (PostGIS)
      4. Compute NDVI/EVI/LSWI indices
      5. Classify crop per khasra
      6. Save survey results to DB
    """
    from core.satellite.copernicus import CopernicusClient
    from core.satellite.processor import SatelliteProcessor
    from core.ml.classifier import CropClassifier
    from db.database import AsyncSessionLocal
    from db.repositories.postgis_repo import PostGISKhasraRepository
    from db.repositories.survey_repo import SurveyRepository

    async def _run():
        client    = CopernicusClient()
        processor = SatelliteProcessor()
        clf       = CropClassifier()

        async with AsyncSessionLocal() as db:
            khasra_repo = PostGISKhasraRepository(db)
            survey_repo = SurveyRepository(db)

            # Get all khasras with boundaries for this village
            khasras = await khasra_repo.get_village_khasras_for_survey(
                lgd_code=lgd_code,
                season=season,
                skip_done=True,
            )

            if not khasras:
                log.info(f"No pending khasras for village {lgd_code}")
                return {"village": lgd_code, "processed": 0}

            log.info(f"Village {lgd_code}: {len(khasras)} khasras to process")

            # Download satellite tile
            tiff_path, imagery_date, sat_type = await client.find_and_download(
                lat=lat, lon=lon,
                target_date=target_date,
                season=season,
            )

            if not tiff_path:
                log.warning(f"No imagery for village {lgd_code}")
                return {"village": lgd_code, "processed": 0, "error": "no_imagery"}

            # Extract indices for all khasras using PostGIS boundaries
            indices_list = processor.batch_process_village(
                tiff_path=tiff_path,
                khasra_rows=khasras,
                imagery_date=imagery_date,
                satellite=sat_type,
            )

            if not indices_list:
                log.warning(f"No indices extracted for village {lgd_code}")
                return {"village": lgd_code, "processed": 0}

            # Classify crops in batch
            season_type = season.split("_")[0] if "_" in season else season
            predictions = clf.predict_batch(indices_list, season=season_type)

            # Save results
            saved = 0
            for indices, prediction in zip(indices_list, predictions):
                await survey_repo.upsert(
                    khasra_id=indices.khasra_id,
                    season=season,
                    indices=indices,
                    prediction=prediction,
                )
                saved += 1

            await db.commit()
            log.info(f"Village {lgd_code}: saved {saved} survey results")
            return {"village": lgd_code, "processed": saved}

    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        result = loop.run_until_complete(_run())
        loop.close()
        return result
    except Exception as exc:
        log.error(f"Village {lgd_code} failed: {exc}")
        raise self.retry(exc=exc)


@shared_task
def trigger_season_survey(
    season:   str,
    year:     int | None = None,
    district: str | None = None,
):
    """
    Master task — enqueues process_village for every pending village.
    Called automatically by Celery Beat every Kharif/Rabi season.
    """
    from db.database import AsyncSessionLocal
    from db.repositories.postgis_repo import PostGISKhasraRepository

    year  = year or datetime.now().year
    dates = {"kharif": f"{year}-09-01", "rabi": f"{year}-01-15"}
    target_date = dates.get(season.split("_")[0], f"{year}-09-01")
    season_key  = f"{season.split('_')[0]}_{year}"

    async def _get_villages():
        async with AsyncSessionLocal() as db:
            repo = PostGISKhasraRepository(db)
            return await repo.get_pending_villages(
                season=season_key, district=district
            )

    loop     = asyncio.new_event_loop()
    villages = loop.run_until_complete(_get_villages())
    loop.close()

    log.info(
        f"Triggering survey: {len(villages)} villages | "
        f"season={season_key} | district={district or 'All MP'}"
    )

    for v in villages:
        lat = v.get("lat") or v.get("village_min_lat", 0)
        lon = v.get("lon") or v.get("village_min_lon", 0)
        if not lat or not lon:
            continue
        process_village.apply_async(
            args=[v["lgd_code"], lat, lon, season_key, target_date],
            queue="satellite",
        )

    return {"queued": len(villages), "season": season_key}
