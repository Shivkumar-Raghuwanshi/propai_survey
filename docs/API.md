# PropAI — API Reference

Base URL: `http://localhost:8000`
API Prefix: `/api/v1`
Auth: `X-API-Key: your-secret-key` header

---

## 🔌 Health

| Method | URL | Description |
|--------|-----|-------------|
| GET | `/` | Service info |
| GET | `/health` | Health + PostGIS version |
| GET | `/metrics` | Prometheus metrics |

---

## 🗺️ Khasra (PostGIS)

| Method | URL | Description |
|--------|-----|-------------|
| GET | `/api/v1/khasra/{parcel_id}` | Get khasra + GeoJSON boundary |
| GET | `/api/v1/khasra/schema/validate` | Verify your PostGIS schema |
| GET | `/api/v1/khasra/spatial/at-point?lat=&lon=` | Find khasra at GPS point |
| GET | `/api/v1/khasra/spatial/in-bbox?min_lat=&min_lon=&max_lat=&max_lon=` | All khasras in bbox |

---

## 🛰️ Survey

| Method | URL | Description |
|--------|-----|-------------|
| POST | `/api/v1/survey/trigger?season=kharif_2024&year=2024` | Trigger full season survey |
| GET | `/api/v1/survey/progress/{season}` | Per-district progress |
| GET | `/api/v1/survey/result/{parcel_id}?season=` | Single khasra result |

**Trigger example:**
```bash
curl -X POST \
  "http://localhost:8000/api/v1/survey/trigger?season=kharif_2024&year=2024&district=Morena" \
  -H "X-API-Key: your-key"
```

---

## ⚖️ Audit (Fraud Detection)

| Method | URL | Description |
|--------|-----|-------------|
| POST | `/api/v1/audit/run/{season}` | Run fraud audit for a season |
| GET | `/api/v1/audit/heatmap/{season}` | District fraud heatmap |
| GET | `/api/v1/audit/hotspots/{season}?min_score=0.70` | Khasra fraud hotspots (lat/lon) |
| GET | `/api/v1/audit/discrepancies?season=&district=&risk_level=&patwari_id=` | List discrepancies |

**Discrepancy filters:**
- `season=kharif_2024`
- `district=Morena`
- `risk_level=CRITICAL` (CLEAN\|LOW\|MEDIUM\|HIGH\|CRITICAL)
- `patwari_id=P001`
- `page=1&page_size=50`

---

## 📄 Reports

| Method | URL | Description |
|--------|-----|-------------|
| GET | `/api/v1/reports/girdawari/{district}?season=` | Download girdawari CSV (Hindi headers) |
| POST | `/api/v1/reports/summary/{season}?district=` | Generate executive PDF (async) |

**Download example:**
```bash
curl "http://localhost:8000/api/v1/reports/girdawari/Morena?season=kharif_2024" \
  -H "X-API-Key: your-key" \
  -o morena_kharif_2024.csv
```

---

## ⚙️ Admin

| Method | URL | Description |
|--------|-----|-------------|
| GET | `/api/v1/admin/stats` | System-wide counts |
| GET | `/api/v1/admin/jobs?status=pending` | Background job list |
| GET | `/api/v1/admin/db/health` | PostGIS health + version |

---

## 📊 Response Formats

**Survey result:**
```json
{
  "id": 1,
  "khasra_id": 12345,
  "season": "kharif_2024",
  "crop_type": "Soybean",
  "crop_confidence": 0.89,
  "health_label": "good",
  "ndvi_mean": 0.68,
  "is_fallow": false,
  "imagery_date": "2024-09-12",
  "satellite_source": "Sentinel-2",
  "survey_status": "done"
}
```

**Discrepancy:**
```json
{
  "khasra_id": 12345,
  "parcel_no": "16/1",
  "season": "kharif_2024",
  "satellite_crop": "Fallow",
  "official_crop": "Wheat",
  "is_mismatch": true,
  "mismatch_type": "FALSE_CROP",
  "fraud_score": 0.88,
  "risk_level": "CRITICAL",
  "estimated_fraud_inr": 87500.0,
  "evidence_notes": "Patwari declared Wheat but satellite detects fallow/bare soil (NDVI=0.09, confidence=88%)"
}
```

**Heatmap district:**
```json
{
  "district_name": "Morena",
  "total_discrepancies": 4821,
  "mismatches": 1243,
  "mismatch_rate_pct": 25.8,
  "avg_fraud_score": 0.74,
  "total_fraud_inr": 34250000.0,
  "district_lat": 26.50,
  "district_lon": 77.98
}
```
