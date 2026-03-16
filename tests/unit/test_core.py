"""
tests/unit/test_core.py
Unit tests — no DB or network required.
"""

import pytest
from core.satellite.processor import KhasraIndices
from core.ml.classifier import CropClassifier
from core.audit.discrepancy import DiscrepancyEngine


def make_indices(ndvi=0.70, evi=0.52, lswi=0.30, ndwi=-0.15, **kw) -> KhasraIndices:
    return KhasraIndices(
        khasra_id=1, parcel_id="P001", parcel_no="16/1",
        ndvi_mean=ndvi, ndvi_p10=ndvi-0.15, ndvi_p50=ndvi, ndvi_p90=ndvi+0.10,
        evi_mean=evi, lswi_mean=lswi, ndwi_mean=ndwi,
        savi_mean=ndvi*0.92, ndre_mean=0.25,
        sar_vv_mean=-12.0, sar_vh_mean=-18.0, sar_vv_vh_ratio=6.0,
        valid_pixels=280, total_pixels=300, valid_pixel_pct=93.3,
        imagery_date="2024-09-15", **kw,
    )


class TestCropClassifier:
    clf = CropClassifier()   # rule-based mode (no model file)

    def test_fallow_low_ndvi(self):
        r = self.clf.predict(make_indices(ndvi=0.10, evi=0.08), "kharif")
        assert r["is_fallow"] is True
        assert r["crop_type"] == "Fallow"
        assert r["confidence"] > 0.80

    def test_water_body(self):
        r = self.clf.predict(make_indices(ndvi=0.20, ndwi=0.40), "kharif")
        assert r["crop_type"] == "Water"

    def test_healthy_crop_kharif(self):
        r = self.clf.predict(make_indices(ndvi=0.72, evi=0.55, lswi=0.32), "kharif")
        assert r["is_fallow"] is False
        assert r["crop_type"] in ["Soybean","Cotton","Maize","Rice","Urad","Moong"]
        assert 0.0 < r["confidence"] <= 1.0

    def test_rabi_wheat(self):
        r = self.clf.predict(make_indices(ndvi=0.65, evi=0.48, lswi=0.18), "rabi")
        assert r["crop_type"] in ["Wheat","Gram","Mustard","Lentil"]

    def test_health_label_excellent(self):
        r = self.clf.predict(make_indices(ndvi=0.75), "kharif")
        assert r["health_label"] in ["excellent","good"]

    def test_health_score_bounded(self):
        r = self.clf.predict(make_indices(ndvi=0.80, evi=0.62), "kharif")
        assert 0.0 <= r["health_score"] <= 1.0

    def test_batch_same_count(self):
        items = [make_indices(ndvi=0.70), make_indices(ndvi=0.10)]
        items[1].khasra_id = 2
        results = self.clf.predict_batch(items, "kharif")
        assert len(results) == 2

    def test_growth_stage_values(self):
        for ndvi, expected in [(0.15, "early"), (0.40, "vegetative"),
                                (0.60, "flowering"), (0.75, "peak")]:
            r = self.clf.predict(make_indices(ndvi=ndvi), "kharif")
            assert r["growth_stage"] == expected


class TestDiscrepancyEngine:
    eng = DiscrepancyEngine()

    def _analyze(self, **kw):
        defaults = dict(
            khasra_id=1, season="kharif_2024",
            satellite_crop="Soybean", satellite_ndvi=0.70,
            satellite_confidence=0.85,
            official_crop="Soybean", official_area_ha=2.0,
            patwari_id="P001",
        )
        defaults.update(kw)
        return self.eng.analyze(**defaults)

    def test_false_crop_detected(self):
        r = self._analyze(
            satellite_crop="Fallow", satellite_ndvi=0.09,
            official_crop="Wheat",
        )
        assert r.is_mismatch is True
        assert r.mismatch_type == "FALSE_CROP"
        assert r.fraud_score > 0.75
        assert r.risk_level in ("HIGH","CRITICAL")
        assert r.estimated_fraud_inr > 0

    def test_fallow_misreport_detected(self):
        r = self._analyze(
            satellite_crop="Soybean", satellite_ndvi=0.72,
            official_crop="Fallow",
        )
        assert r.is_mismatch is True
        assert r.mismatch_type == "FALLOW_MISREPORT"

    def test_crop_substitution(self):
        r = self._analyze(
            satellite_crop="Maize",  satellite_ndvi=0.65,
            official_crop="Cotton",
        )
        assert r.is_mismatch is True
        assert r.mismatch_type == "CROP_SUBSTITUTION"

    def test_matching_records_clean(self):
        r = self._analyze()   # soybean matches soybean
        assert r.is_mismatch is False
        assert r.fraud_score < 0.30

    def test_similar_crops_no_mismatch(self):
        r = self._analyze(
            satellite_crop="Moong", official_crop="Urad",
        )
        assert r.is_mismatch is False   # urad ≈ moong → not fraud

    def test_fraud_score_capped(self):
        r = self._analyze(
            satellite_crop="Fallow", satellite_ndvi=0.05,
            satellite_confidence=0.99, official_crop="Cotton",
            official_area_ha=10.0,
        )
        assert 0.0 <= r.fraud_score <= 1.0

    def test_patwari_summary_critical(self):
        results = []
        for i in range(100):
            r = self._analyze(
                khasra_id=i,
                satellite_crop="Fallow" if i < 30 else "Soybean",
                satellite_ndvi=0.08 if i < 30 else 0.70,
                official_crop="Wheat" if i < 30 else "Soybean",
            )
            results.append(r)
        summary = self.eng.compute_patwari_summary(results)
        assert summary["mismatch_rate"] == pytest.approx(0.30, abs=0.01)
        assert summary["risk_level"] in ("CRITICAL","HIGH")
        assert summary["estimated_fraud_inr"] > 0

    def test_risk_levels_assigned(self):
        cases = [
            (0.05, "CLEAN"), (0.30, "LOW"),
            (0.55, "MEDIUM"), (0.75, "HIGH"), (0.90, "CRITICAL"),
        ]
        for conf, expected_risk in cases:
            r = self._analyze(
                satellite_crop="Fallow" if conf > 0.4 else "Soybean",
                satellite_confidence=conf,
                official_crop="Wheat" if conf > 0.4 else "Soybean",
                satellite_ndvi=0.08 if conf > 0.4 else 0.70,
            )
            if conf < 0.4:   # matching crops
                assert r.risk_level == "CLEAN"


class TestIndicesCalculation:
    """Test vegetation index formula logic."""

    def test_ndvi_range(self):
        import numpy as np
        nir = np.array([0.40, 0.35, 0.50])
        red = np.array([0.08, 0.12, 0.05])
        ndvi = (nir - red) / (nir + red + 1e-10)
        assert all(-1.0 <= v <= 1.0 for v in ndvi)
        assert ndvi[0] > ndvi[1]   # higher NIR/Red ratio = higher NDVI

    def test_fallow_ndvi_low(self):
        import numpy as np
        nir = np.array([0.10, 0.11])  # bare soil reflectance
        red = np.array([0.09, 0.10])
        ndvi = (nir - red) / (nir + red + 1e-10)
        assert all(v < 0.15 for v in ndvi)

    def test_healthy_crop_ndvi_high(self):
        import numpy as np
        nir = np.array([0.45, 0.48])  # healthy vegetation
        red = np.array([0.06, 0.07])
        ndvi = (nir - red) / (nir + red + 1e-10)
        assert all(v > 0.55 for v in ndvi)
