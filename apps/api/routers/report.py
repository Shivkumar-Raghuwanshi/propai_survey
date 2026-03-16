"""
apps/api/routers/report.py
Report generation and download endpoints.
PDFs are stored in Supabase storage after generation.
"""

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
from typing import Optional
import csv, io

from db.database import get_db
from config.settings import settings

router = APIRouter()


@router.get("/girdawari/{district}")
async def download_girdawari(
    district: str,
    season:   str = Query(...),
    db: AsyncSession = Depends(get_db),
):
    """
    Download district girdawari as CSV (Hindi + English headers).
    Contains: khasra_no, ulpin, village, crop, NDVI, health, fraud flag.
    Streams directly — no file written to disk.
    """
    rows = (await db.execute(text(f"""
        SELECT
            k.{settings.KHASRA_NO_COL}            AS khasra_no,
            k.{settings.KHASRA_ULPIN}             AS ulpin,
            k.{settings.KHASRA_LGD_COL}           AS lgd_code,
            k.{settings.KHASRA_AREA_COL}           AS area,
            k.{settings.KHASRA_UNIT_COL}           AS unit,
            k.{settings.KHASRA_LANDUSE_COL}        AS landuse_type,
            k.{settings.KHASRA_DIVERTED_COL}       AS is_diverted,
            d.{settings.DEMOGRAPHY_DISTRICT_NAME}  AS district_name,
            d.{settings.DEMOGRAPHY_DISTRICT_HI}    AS district_name_hi,
            d.name_hi                               AS tehsil_name_hi,
            d.{settings.DEMOGRAPHY_NAME}           AS village_name,
            d.{settings.DEMOGRAPHY_NAME_HI}        AS village_name_hi,
            d.{settings.DEMOGRAPHY_SRO_NAME}       AS sro_name,
            sr.crop_type,
            sr.crop_confidence,
            sr.health_label,
            sr.health_score,
            sr.ndvi_mean,
            sr.evi_mean,
            sr.growth_stage,
            sr.is_fallow,
            sr.stress_zones_pct,
            sr.imagery_date,
            sr.satellite_source,
            sr.surveyed_at,
            -- Fraud flag from discrepancies table
            COALESCE(disc.is_mismatch, false)      AS has_discrepancy,
            disc.mismatch_type,
            disc.fraud_score,
            disc.risk_level
        FROM {settings.SURVEY_TABLE} sr
        JOIN {settings.KHASRA_TABLE} k
            ON k.{settings.KHASRA_PK} = sr.khasra_id
        JOIN {settings.DEMOGRAPHY_TABLE} d
            ON d.{settings.DEMOGRAPHY_PK} = k.{settings.KHASRA_VILLAGE_COL}
        LEFT JOIN {settings.DISCREPANCY_TABLE} disc
            ON disc.khasra_id = sr.khasra_id
           AND disc.season    = sr.season
        WHERE d.{settings.DEMOGRAPHY_DISTRICT_NAME} = :district
          AND sr.season = :season
        ORDER BY
            d.{settings.DEMOGRAPHY_NAME},
            k.{settings.KHASRA_NO_COL}
    """), {"district": district, "season": season})).mappings().fetchall()

    buf = io.StringIO()
    w   = csv.writer(buf)

    # Hindi + English headers
    w.writerow([
        "खसरा संख्या / Khasra No",
        "ULPIN",
        "LGD Code",
        "जिला / District",
        "ग्राम / Village",
        "ग्राम (हिंदी)",
        "SRO",
        "क्षेत्रफल / Area",
        "इकाई / Unit",
        "भूमि उपयोग / Landuse",
        "विचलित / Diverted",
        "फसल / Crop",
        "विश्वसनीयता% / Confidence%",
        "स्वास्थ्य / Health",
        "NDVI",
        "EVI",
        "अवस्था / Growth Stage",
        "खाली / Fallow",
        "तनाव% / Stress%",
        "सैटेलाइट तारीख / Image Date",
        "स्रोत / Satellite",
        "सर्वे तारीख / Survey Date",
        "विसंगति / Discrepancy",
        "प्रकार / Mismatch Type",
        "धोखाधड़ी स्कोर / Fraud Score",
        "जोखिम / Risk Level",
    ])

    for r in rows:
        w.writerow([
            r["khasra_no"],
            r["ulpin"] or "",
            r["lgd_code"] or "",
            r["district_name"],
            r["village_name"],
            r["village_name_hi"] or "",
            r["sro_name"] or "",
            r["area"] or "",
            r["unit"] or "",
            r["landuse_type"] or "",
            "हाँ" if r["is_diverted"] else "नहीं",
            r["crop_type"] or "",
            round((r["crop_confidence"] or 0) * 100, 1),
            r["health_label"] or "",
            round(r["ndvi_mean"] or 0, 4),
            round(r["evi_mean"]  or 0, 4),
            r["growth_stage"] or "",
            "हाँ" if r["is_fallow"] else "नहीं",
            round(r["stress_zones_pct"] or 0, 1),
            r["imagery_date"] or "",
            r["satellite_source"] or "",
            str(r["surveyed_at"] or "")[:10],
            "हाँ" if r["has_discrepancy"] else "नहीं",
            r["mismatch_type"] or "",
            round(r["fraud_score"] or 0, 3),
            r["risk_level"] or "",
        ])

    buf.seek(0)
    filename = f"propai_girdawari_{district}_{season}.csv"
    return StreamingResponse(
        iter([buf.getvalue().encode("utf-8-sig")]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@router.post("/summary/{season}")
async def generate_summary(
    season:   str,
    district: Optional[str] = Query(None),
):
    """
    Generate executive audit summary PDF (async via Celery).
    PDF is saved locally then uploaded to Supabase storage.
    Returns job_id — poll /admin/jobs/{job_id} for status + download URL.
    """
    from apps.worker.tasks.report_tasks import generate_summary_report
    task = generate_summary_report.apply_async(
        args=[season, district], queue="reports"
    )
    return {
        "job_id":   task.id,
        "status":   "generating",
        "season":   season,
        "district": district or "All MP",
        "note":     "Poll GET /api/v1/admin/jobs for status and download URL",
    }


@router.get("/list/{season}")
async def list_reports(
    season:   str,
    district: Optional[str] = Query(None),
):
    """
    List all generated reports stored in Supabase storage for a season.
    Returns file names and public download URLs.
    """
    from apps.api.middleware.storage import storage
    try:
        files = await storage.list_reports(season=season, district=district)
        return {
            "season":   season,
            "district": district,
            "files":    files,
        }
    except Exception as e:
        return {"season": season, "files": [], "error": str(e)}
