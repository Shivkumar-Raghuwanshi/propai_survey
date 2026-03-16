"""
core/satellite/processor.py
Clips Sentinel-2/1 GeoTIFF tiles to exact PostGIS khasra boundaries.
Bridge: PostGIS boundary → rasterio clip → numpy → vegetation indices.
"""

import logging
import numpy as np
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
import rasterio
import rasterio.mask
import rasterio.warp
from rasterio.crs import CRS
from shapely.geometry import shape, mapping
from shapely.ops import transform as shapely_transform
import pyproj

log = logging.getLogger(__name__)

# Sentinel-2 L2A band order in downloaded GeoTIFF
# Adjust indices if your download format differs
S2_BAND_IDX = {
    "B2_blue":   0,
    "B3_green":  1,
    "B4_red":    2,
    "B5_re1":    3,   # Red Edge 1 — 705nm
    "B8_nir":    4,   # NIR — 842nm
    "B8A_nir2":  5,   # NIR narrow — 865nm
    "B11_swir1": 6,   # SWIR1 — 1610nm
    "B12_swir2": 7,   # SWIR2 — 2190nm
}
S2_SCALE = 10000.0  # DN to reflectance


@dataclass
class KhasraIndices:
    """All computed vegetation indices for one khasra plot."""
    khasra_id:    int
    parcel_id:    str
    parcel_no:    str

    # Sentinel-2 optical
    ndvi_mean:    float = 0.0
    ndvi_p10:     float = 0.0
    ndvi_p50:     float = 0.0
    ndvi_p90:     float = 0.0
    evi_mean:     float = 0.0
    lswi_mean:    float = 0.0
    ndwi_mean:    float = 0.0
    savi_mean:    float = 0.0
    ndre_mean:    float = 0.0

    # Sentinel-1 SAR
    sar_vv_mean:     float = 0.0
    sar_vh_mean:     float = 0.0
    sar_vv_vh_ratio: float = 0.0

    # Quality
    valid_pixels:    int   = 0
    total_pixels:    int   = 0
    valid_pixel_pct: float = 0.0
    cloud_pct:       float = 0.0
    imagery_date:    str   = ""
    satellite_source:str   = "Sentinel-2"
    area_hectares:   float = 0.0


class SatelliteProcessor:
    """
    Clips satellite imagery to exact khasra boundaries from PostGIS.

    Flow:
        1. Receive khasra boundary_geojson (from ST_AsGeoJSON)
        2. Reproject boundary to raster CRS if needed
        3. Clip raster to boundary using rasterio.mask
        4. Compute vegetation indices from clipped pixels
        5. Return KhasraIndices with all values
    """

    def process_khasra_s2(
        self,
        tiff_path:        Path,
        boundary_geojson: dict,         # from ST_AsGeoJSON in PostGIS
        khasra_id:        int,
        parcel_id:        str,
        parcel_no:        str,
        imagery_date:     str,
        area_hectares:    float = 0.0,
    ) -> Optional[KhasraIndices]:
        """
        Extract Sentinel-2 indices for one khasra using its PostGIS boundary.

        Args:
            tiff_path:        Local path to downloaded Sentinel-2 GeoTIFF
            boundary_geojson: GeoJSON geometry from ST_AsGeoJSON(geom)
            khasra_id:        DB id
            parcel_id:        Bhulekh parcel ID
            parcel_no:        e.g. "16/1"
            imagery_date:     "YYYY-MM-DD"
            area_hectares:    Plot area (from PostGIS ST_Area)
        """
        try:
            geom_wgs84 = shape(boundary_geojson)

            with rasterio.open(tiff_path) as src:
                raster_crs = src.crs
                src_srid   = raster_crs.to_epsg()

                # Reproject khasra boundary to raster CRS if different
                if src_srid and src_srid != 4326:
                    transformer = pyproj.Transformer.from_crs(
                        "EPSG:4326", f"EPSG:{src_srid}", always_xy=True
                    )
                    geom = shapely_transform(transformer.transform, geom_wgs84)
                else:
                    geom = geom_wgs84

                # Clip raster to khasra polygon
                try:
                    clipped, _ = rasterio.mask.mask(
                        src,
                        [mapping(geom)],
                        crop=True,
                        nodata=0,
                        filled=True,
                        all_touched=True,   # include boundary pixels
                    )
                except ValueError as e:
                    log.debug(f"Khasra {parcel_no}: clip error — {e}")
                    return None

                if clipped.size == 0 or clipped.shape[0] < 5:
                    return None

            # Extract bands and scale to reflectance (0.0 – 1.0)
            def band(idx: int) -> np.ndarray:
                if idx >= clipped.shape[0]:
                    return np.full(clipped.shape[1:], np.nan)
                b = clipped[idx].astype(np.float32) / S2_SCALE
                b[b <= 0]  = np.nan
                b[b > 1.5] = np.nan   # remove obvious noise
                return b

            blue  = band(S2_BAND_IDX["B2_blue"])
            green = band(S2_BAND_IDX["B3_green"])
            red   = band(S2_BAND_IDX["B4_red"])
            re1   = band(S2_BAND_IDX["B5_re1"])
            nir   = band(S2_BAND_IDX["B8_nir"])
            swir1 = band(S2_BAND_IDX["B11_swir1"])

            eps = 1e-10

            # ── Vegetation indices ────────────────────────────────
            ndvi = (nir - red)   / (nir + red   + eps)
            evi  = 2.5 * (nir - red) / (nir + 6 * red - 7.5 * blue + 1 + eps)
            lswi = (nir - swir1) / (nir + swir1 + eps)
            ndwi = (green - nir) / (green + nir  + eps)
            savi = 1.5 * (nir - red) / (nir + red + 0.5 + eps)
            ndre = (re1 - red)   / (re1 + red    + eps)

            for arr in [ndvi, evi, lswi, ndwi, savi, ndre]:
                np.clip(arr, -1.0, 1.0, out=arr)

            valid = ~np.isnan(ndvi)
            n_valid = int(np.sum(valid))
            n_total = ndvi.size

            if n_valid == 0:
                return None

            def safe_mean(a: np.ndarray) -> float:
                v = a[valid]
                return float(np.nanmean(v)) if len(v) > 0 else 0.0

            def safe_pct(a: np.ndarray, p: int) -> float:
                v = a[valid]
                return float(np.nanpercentile(v, p)) if len(v) > 0 else 0.0

            return KhasraIndices(
                khasra_id=khasra_id,
                parcel_id=parcel_id,
                parcel_no=parcel_no,
                ndvi_mean=round(safe_mean(ndvi), 4),
                ndvi_p10=round(safe_pct(ndvi, 10), 4),
                ndvi_p50=round(safe_pct(ndvi, 50), 4),
                ndvi_p90=round(safe_pct(ndvi, 90), 4),
                evi_mean=round(safe_mean(evi),  4),
                lswi_mean=round(safe_mean(lswi), 4),
                ndwi_mean=round(safe_mean(ndwi), 4),
                savi_mean=round(safe_mean(savi), 4),
                ndre_mean=round(safe_mean(ndre), 4),
                valid_pixels=n_valid,
                total_pixels=n_total,
                valid_pixel_pct=round(n_valid / n_total * 100, 1),
                imagery_date=imagery_date,
                satellite_source="Sentinel-2",
                area_hectares=area_hectares,
            )

        except Exception as e:
            log.error(f"S2 processing failed for {parcel_no}: {e}")
            return None

    def process_khasra_s1(
        self,
        tiff_path:        Path,
        boundary_geojson: dict,
        khasra_id:        int,
        parcel_id:        str,
        parcel_no:        str,
        imagery_date:     str,
        area_hectares:    float = 0.0,
    ) -> Optional[KhasraIndices]:
        """
        Extract Sentinel-1 SAR backscatter for one khasra.
        Used during Kharif monsoon when optical is cloud-blocked.
        VV = vertical transmit/receive, VH = cross-polarisation.
        """
        try:
            geom = shape(boundary_geojson)

            with rasterio.open(tiff_path) as src:
                if src.crs.to_epsg() != 4326:
                    transformer = pyproj.Transformer.from_crs(
                        "EPSG:4326", f"EPSG:{src.crs.to_epsg()}", always_xy=True
                    )
                    geom = shapely_transform(transformer.transform, geom)

                try:
                    clipped, _ = rasterio.mask.mask(
                        src, [mapping(geom)], crop=True,
                        nodata=0, filled=True
                    )
                except ValueError:
                    return None

            # Band 0 = VV (dB), Band 1 = VH (dB)
            vv = clipped[0].astype(np.float32)
            vh = clipped[1].astype(np.float32) if clipped.shape[0] > 1 else vv.copy()

            vv[vv == 0] = np.nan
            vh[vh == 0] = np.nan

            valid = ~np.isnan(vv)
            if int(np.sum(valid)) == 0:
                return None

            vv_mean = float(np.nanmean(vv[valid]))
            vh_mean = float(np.nanmean(vh[valid]))

            return KhasraIndices(
                khasra_id=khasra_id,
                parcel_id=parcel_id,
                parcel_no=parcel_no,
                sar_vv_mean=round(vv_mean, 4),
                sar_vh_mean=round(vh_mean, 4),
                sar_vv_vh_ratio=round(vv_mean - vh_mean, 4),
                valid_pixels=int(np.sum(valid)),
                total_pixels=vv.size,
                valid_pixel_pct=round(int(np.sum(valid)) / vv.size * 100, 1),
                imagery_date=imagery_date,
                satellite_source="Sentinel-1-SAR",
                area_hectares=area_hectares,
            )

        except Exception as e:
            log.error(f"S1 processing failed for {parcel_no}: {e}")
            return None

    def batch_process_village(
        self,
        tiff_path:     Path,
        khasra_rows:   list[dict],   # rows from get_village_khasras_for_survey()
        imagery_date:  str,
        satellite:     str = "S2",
    ) -> list[KhasraIndices]:
        """
        Process ALL khasras in a village from one downloaded satellite tile.
        This is the main efficiency gain — one tile download feeds many plots.
        """
        fn      = self.process_khasra_s2 if satellite == "S2" else self.process_khasra_s1
        results = []
        failed  = 0

        for row in khasra_rows:
            if not row.get("boundary_geojson"):
                failed += 1
                continue

            indices = fn(
                tiff_path=tiff_path,
                boundary_geojson=row["boundary_geojson"],
                khasra_id=row["khasra_id"],
                parcel_id=row.get("parcel_id", ""),
                parcel_no=row.get("parcel_no", ""),
                imagery_date=imagery_date,
                area_hectares=row.get("area_hectares", 0.0),
            )
            if indices:
                results.append(indices)
            else:
                failed += 1

        log.info(
            f"Village batch: {len(results)} ok / {failed} failed "
            f"from {tiff_path.name}"
        )
        return results
