"""
apps/api/schemas/responses.py
Pydantic v2 response models for all API endpoints.
"""

from datetime import datetime
from typing import Optional, Any
from pydantic import BaseModel, ConfigDict


class KhasraResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id:            int
    parcel_id:     Optional[str]
    parcel_no:     Optional[str]
    village_lgd:   Optional[str]
    area_hectares: Optional[float]
    lat:           Optional[float]
    lon:           Optional[float]
    boundary:      Optional[dict] = None    # GeoJSON


class SurveyResultResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id:               int
    khasra_id:        int
    season:           str
    year:             int
    ndvi_mean:        Optional[float]
    ndvi_p10:         Optional[float]
    ndvi_p90:         Optional[float]
    evi_mean:         Optional[float]
    lswi_mean:        Optional[float]
    sar_vv_mean:      Optional[float]
    sar_vh_mean:      Optional[float]
    crop_type:        Optional[str]
    crop_confidence:  Optional[float]
    growth_stage:     Optional[str]
    is_fallow:        bool
    health_score:     Optional[float]
    health_label:     Optional[str]
    stress_zones_pct: Optional[float]
    imagery_date:     Optional[str]
    cloud_cover_pct:  Optional[float]
    satellite_source: Optional[str]
    survey_status:    str
    surveyed_at:      Optional[datetime]


class DiscrepancyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id:                   int
    khasra_id:            int
    season:               str
    satellite_crop:       Optional[str]
    satellite_ndvi:       Optional[float]
    satellite_confidence: Optional[float]
    official_crop:        Optional[str]
    official_area_ha:     Optional[float]
    patwari_id:           Optional[str]
    is_mismatch:          bool
    mismatch_type:        Optional[str]
    fraud_score:          Optional[float]
    estimated_fraud_inr:  Optional[float]
    risk_level:           Optional[str]
    evidence_notes:       Optional[str]
    status:               str
    created_at:           Optional[datetime]
    # Enriched fields from JOIN
    parcel_no:            Optional[str] = None
    village_name:         Optional[str] = None
    district_name:        Optional[str] = None
    tehsil_name:          Optional[str] = None


class DiscrepancyListResponse(BaseModel):
    total:   int
    page:    int
    results: list[DiscrepancyResponse]


class PatwariAuditResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    patwari_id:           str
    patwari_name:         Optional[str]
    tehsil:               Optional[str]
    district:             Optional[str]
    season:               str
    total_plots:          int
    mismatch_count:       int
    mismatch_rate:        Optional[float]
    avg_fraud_score:      Optional[float]
    estimated_fraud_inr:  Optional[float]
    risk_level:           Optional[str]
    trend:                Optional[str]


class DistrictStatsResponse(BaseModel):
    district_name:  str
    total_villages: Optional[int]
    total_khasras:  int
    surveyed:       int
    pending:        int
    pct_complete:   Optional[float]
    avg_ndvi:       Optional[float]
    avg_health:     Optional[float]
    fallow_plots:   Optional[int]
    total_area_ha:  Optional[float]


class SystemStatsResponse(BaseModel):
    total_villages:        Optional[int]
    total_khasras:         Optional[int]
    khasras_with_boundary: Optional[int]
    total_surveys:         Optional[int]
    surveys_done:          Optional[int]
    total_discrepancies:   Optional[int]
    critical_fraud:        Optional[int]
    total_fraud_inr:       Optional[float]


class JobResponse(BaseModel):
    job_id:   str
    status:   str
    season:   Optional[str] = None
    district: Optional[str] = None
    message:  Optional[str] = None


class HeatmapDistrictResponse(BaseModel):
    district_name:         str
    total_discrepancies:   int
    mismatches:            int
    mismatch_rate_pct:     Optional[float]
    avg_fraud_score:       Optional[float]
    total_fraud_inr:       Optional[float]
    district_lat:          Optional[float]
    district_lon:          Optional[float]
