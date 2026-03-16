# Pipeline Architecture

## How Khasra Boundaries → Satellite Indices Works

```
Your PostGIS DB
  └── khasras table
       ├── id
       ├── parcel_id  = "1000012421"
       ├── parcel_no  = "16/1"
       ├── village_lgd= "451954"
       └── geom       = MULTIPOLYGON(((77.71 22.74, ...)))  ← PostGIS geometry

Step 1: get_village_khasras_for_survey("451954", "kharif_2024")
  → SELECT id, parcel_id, parcel_no,
           ST_AsGeoJSON(geom)::json AS boundary_geojson,
           ST_Area(ST_Transform(geom, 32644)) / 10000 AS area_ha
    FROM khasras WHERE village_lgd = '451954'
  → Returns list of khasras WITH their boundaries

Step 2: CopernicusClient.find_and_download(lat=22.75, lon=77.71, ...)
  → Searches ESA catalogue: Sentinel-2 L2A tile covering this area
  → Downloads GeoTIFF (~800MB for one Sentinel-2 tile)
  → One tile covers ~110km × 110km = entire district

Step 3: SatelliteProcessor.batch_process_village(tiff_path, khasras)
  For each khasra:
    geom = shape(boundary_geojson)       ← shapely polygon from PostGIS
    clipped, _ = rasterio.mask.mask(     ← clip raster to polygon
        tiff, [geom], crop=True
    )
    ndvi = (NIR - Red) / (NIR + Red)    ← compute per clipped pixels
    evi  = 2.5 * (NIR-Red) / (...)
    ...

Step 4: CropClassifier.predict_batch(indices_list)
  → LightGBM: [ndvi=0.68, evi=0.52, ...] → "Soybean, 89%"

Step 5: SurveyRepository.upsert(khasra_id, season, indices, prediction)
  → INSERT INTO survey_results (khasra_id, season, crop_type, ndvi_mean, ...)
```

## Fraud Detection Pipeline

```
survey_results:  khasra 16/1 → "Fallow" (satellite)
official_records: khasra 16/1 → "Wheat"  (patwari)

DiscrepancyEngine.analyze():
  sat_fallow = True   (satellite says fallow)
  off_fallow = False  (patwari says wheat)
  confidence = 0.88

  → mismatch_type = "FALSE_CROP"
  → fraud_score   = 0.89
  → risk_level    = "CRITICAL"
  → estimated_fraud_inr = 2.0 ha × ₹35,000/ha = ₹70,000

PatwariAudit (aggregated):
  patwari_id = P001, season = kharif_2024
  total_plots = 3241, mismatches = 847 (26.1%)
  risk_level = CRITICAL
  estimated_fraud_inr = ₹2.3 crore
```

## Celery Task Queue

```
Queue: satellite  (4 workers) → download tiles, process khasras
Queue: audit      (2 workers) → discrepancy analysis, patwari summaries
Queue: reports    (1 worker)  → PDF generation

Beat scheduler:
  Sep 1  06:00 IST → trigger_season_survey("kharif")
  Jan 15 06:00 IST → trigger_season_survey("rabi")
```

## Season Naming Convention

```
"kharif_2024" = Kharif season year 2024 (sown Jun, surveyed Sep)
"rabi_2024"   = Rabi season year 2024   (sown Oct, surveyed Jan 2025)
"kharif_2023" = Historical audit data
```
