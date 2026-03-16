"""
core/audit/discrepancy.py
Compares satellite truth vs official patwari records.
Generates fraud scores and mismatch types per khasra.
"""

import logging
from dataclasses import dataclass
from typing import Optional
from core.ml.classifier import INSURANCE_RATES

log = logging.getLogger(__name__)

SIMILAR_CROP_PAIRS = [
    frozenset({"urad", "moong"}),
    frozenset({"wheat", "gram"}),
    frozenset({"maize", "sorghum"}),
    frozenset({"soybean", "urad"}),
]


@dataclass
class DiscrepancyResult:
    khasra_id:           int
    season:              str
    satellite_crop:      str
    satellite_ndvi:      float
    satellite_confidence:float
    official_crop:       Optional[str]
    official_area_ha:    Optional[float]
    patwari_id:          Optional[str]
    is_mismatch:         bool
    mismatch_type:       Optional[str]   # FALSE_CROP | FALLOW_MISREPORT | CROP_SUBSTITUTION
    fraud_score:         float            # 0.0 – 1.0
    estimated_fraud_inr: float
    risk_level:          str              # CLEAN | LOW | MEDIUM | HIGH | CRITICAL
    evidence_notes:      str


class DiscrepancyEngine:
    """
    Core fraud detection engine.

    Fraud types:
      FALSE_CROP        — patwari says crop exists, satellite says bare/fallow
      FALLOW_MISREPORT  — patwari says fallow, satellite shows healthy crop
      CROP_SUBSTITUTION — both show crop, but different types (high-value fraud)
    """

    def analyze(
        self,
        khasra_id:           int,
        season:              str,
        satellite_crop:      str,
        satellite_ndvi:      float,
        satellite_confidence:float,
        official_crop:       Optional[str] = None,
        official_area_ha:    Optional[float] = None,
        patwari_id:          Optional[str] = None,
    ) -> DiscrepancyResult:

        sat_crop  = (satellite_crop or "").lower().strip()
        off_crop  = (official_crop  or "").lower().strip()
        sat_fallow= sat_crop in ("fallow", "water", "bare soil", "")
        off_fallow= off_crop in ("fallow", "uncultivated", "")

        fraud_score         = 0.0
        is_mismatch         = False
        mismatch_type       = None
        estimated_fraud_inr = 0.0
        notes               = []

        area = official_area_ha or 1.0

        # ── Case 1: FALSE CROP ─────────────────────────────────────
        # Patwari declared crop — satellite shows bare land
        if not off_fallow and sat_fallow and satellite_confidence >= 0.70:
            is_mismatch   = True
            mismatch_type = "FALSE_CROP"
            fraud_score   = 0.80 + (satellite_confidence - 0.70) * 0.50
            rate = INSURANCE_RATES.get(off_crop, INSURANCE_RATES["default"])
            estimated_fraud_inr = area * rate
            notes.append(
                f"Patwari declared '{official_crop}' but satellite detects "
                f"fallow/bare soil (NDVI={satellite_ndvi:.2f}, "
                f"confidence={satellite_confidence:.0%})"
            )

        # ── Case 2: FALLOW MISREPORT ───────────────────────────────
        # Patwari declared fallow — satellite shows healthy crop
        elif off_fallow and not sat_fallow and satellite_ndvi > 0.40:
            is_mismatch   = True
            mismatch_type = "FALLOW_MISREPORT"
            fraud_score   = 0.65 + (satellite_ndvi - 0.40) * 0.60
            rate = INSURANCE_RATES.get(sat_crop, INSURANCE_RATES["default"])
            estimated_fraud_inr = area * rate * 0.5
            notes.append(
                f"Declared fallow but satellite shows {satellite_crop} "
                f"(NDVI={satellite_ndvi:.2f}). "
                f"Farmer may have been denied insurance."
            )

        # ── Case 3: CROP SUBSTITUTION ──────────────────────────────
        # Both show crop but different types
        elif (not off_fallow and not sat_fallow
              and off_crop and sat_crop
              and off_crop != sat_crop
              and not self._is_similar(off_crop, sat_crop)
              and satellite_confidence >= 0.70):

            is_mismatch   = True
            mismatch_type = "CROP_SUBSTITUTION"
            fraud_score   = 0.55 + satellite_confidence * 0.30
            off_rate = INSURANCE_RATES.get(off_crop, INSURANCE_RATES["default"])
            sat_rate = INSURANCE_RATES.get(sat_crop, INSURANCE_RATES["default"])
            estimated_fraud_inr = abs(off_rate - sat_rate) * area
            notes.append(
                f"Declared '{official_crop}' (₹{off_rate:,}/ha) "
                f"but satellite detects '{satellite_crop}' (₹{sat_rate:,}/ha). "
                f"Rate difference: ₹{abs(off_rate - sat_rate):,}/ha."
            )

        fraud_score = round(min(fraud_score, 1.0), 3)

        if fraud_score >= 0.85:    risk = "CRITICAL"
        elif fraud_score >= 0.70:  risk = "HIGH"
        elif fraud_score >= 0.50:  risk = "MEDIUM"
        elif fraud_score >= 0.25:  risk = "LOW"
        else:                      risk = "CLEAN"

        return DiscrepancyResult(
            khasra_id=khasra_id,
            season=season,
            satellite_crop=satellite_crop,
            satellite_ndvi=satellite_ndvi,
            satellite_confidence=satellite_confidence,
            official_crop=official_crop,
            official_area_ha=official_area_ha,
            patwari_id=patwari_id,
            is_mismatch=is_mismatch,
            mismatch_type=mismatch_type,
            fraud_score=fraud_score,
            estimated_fraud_inr=round(estimated_fraud_inr, 2),
            risk_level=risk,
            evidence_notes=" | ".join(notes),
        )

    def analyze_batch(self, records: list[dict]) -> list[DiscrepancyResult]:
        return [self.analyze(**r) for r in records]

    def compute_patwari_summary(
        self, results: list[DiscrepancyResult]
    ) -> dict:
        """Aggregate fraud signals across all khasras for one patwari/season."""
        total      = len(results)
        mismatches = sum(1 for r in results if r.is_mismatch)
        rate       = mismatches / total if total > 0 else 0.0
        avg_score  = sum(r.fraud_score for r in results) / total if total else 0.0
        total_fraud= sum(r.estimated_fraud_inr for r in results)

        if rate >= 0.25 or avg_score >= 0.80: risk = "CRITICAL"
        elif rate >= 0.15 or avg_score >= 0.65: risk = "HIGH"
        elif rate >= 0.08 or avg_score >= 0.50: risk = "MEDIUM"
        else: risk = "LOW"

        return {
            "total_plots":         total,
            "mismatch_count":      mismatches,
            "mismatch_rate":       round(rate, 4),
            "avg_fraud_score":     round(avg_score, 3),
            "estimated_fraud_inr": round(total_fraud, 2),
            "risk_level":          risk,
        }

    @staticmethod
    def _is_similar(a: str, b: str) -> bool:
        pair = frozenset({a, b})
        return any(pair <= s for s in SIMILAR_CROP_PAIRS)
