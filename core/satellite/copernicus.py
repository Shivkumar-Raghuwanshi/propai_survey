"""
core/satellite/copernicus.py
Downloads Sentinel-2 L2A and Sentinel-1 GRD tiles from
ESA Copernicus Data Space — completely free.
Register at: https://dataspace.copernicus.eu/
"""

import asyncio
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional
import httpx
from config.settings import settings

log = logging.getLogger(__name__)


class CopernicusClient:
    """Free Sentinel-2 and Sentinel-1 downloader via ESA Copernicus."""

    def __init__(self):
        self._token:        Optional[str]      = None
        self._token_expiry: Optional[datetime] = None

    # ── Auth ──────────────────────────────────────────────────────

    async def get_token(self) -> str:
        if self._token and self._token_expiry and datetime.now() < self._token_expiry:
            return self._token

        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                settings.COPERNICUS_TOKEN_URL,
                data={
                    "grant_type": "password",
                    "username":   settings.COPERNICUS_USER,
                    "password":   settings.COPERNICUS_PASSWORD,
                    "client_id":  "cdse-public",
                },
            )
            resp.raise_for_status()
            data = resp.json()

        self._token        = data["access_token"]
        self._token_expiry = datetime.now() + timedelta(seconds=data["expires_in"] - 60)
        return self._token

    # ── Search ────────────────────────────────────────────────────

    async def find_sentinel2(
        self,
        lat:         float,
        lon:         float,
        target_date: str,
        lookback:    int = 30,
        max_cloud:   int | None = None,
    ) -> Optional[dict]:
        """
        Find best Sentinel-2 L2A tile covering lat/lon.
        Returns product metadata or None.
        """
        max_cloud = max_cloud or settings.MAX_CLOUD_COVER
        end   = datetime.strptime(target_date, "%Y-%m-%d")
        start = end - timedelta(days=lookback)

        filter_str = (
            f"Collection/Name eq 'SENTINEL-2' "
            f"and Attributes/OData.CSC.StringAttribute/any("
            f"att:att/Name eq 'productType' "
            f"and att/OData.CSC.StringAttribute/Value eq 'S2MSI2A') "
            f"and Attributes/OData.CSC.DoubleAttribute/any("
            f"att:att/Name eq 'cloudCover' "
            f"and att/OData.CSC.DoubleAttribute/Value le {max_cloud}) "
            f"and OData.CSC.Intersects("
            f"area=geography'SRID=4326;POINT({lon} {lat})') "
            f"and ContentDate/Start gt {start.strftime('%Y-%m-%dT00:00:00.000Z')} "
            f"and ContentDate/Start lt {end.strftime('%Y-%m-%dT23:59:59.000Z')}"
        )

        params = {
            "$filter":  filter_str,
            "$orderby": "ContentDate/Start desc",
            "$top":     1,
        }

        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(
                settings.COPERNICUS_CATALOGUE_URL, params=params
            )
            resp.raise_for_status()
            products = resp.json().get("value", [])

        if not products and lookback < 90:
            return await self.find_sentinel2(lat, lon, target_date, lookback=90, max_cloud=50)

        return products[0] if products else None

    async def find_sentinel1(
        self,
        lat:         float,
        lon:         float,
        target_date: str,
        lookback:    int = 12,
    ) -> Optional[dict]:
        """Find Sentinel-1 GRD tile — works through monsoon clouds."""
        end   = datetime.strptime(target_date, "%Y-%m-%d")
        start = end - timedelta(days=lookback)

        filter_str = (
            f"Collection/Name eq 'SENTINEL-1' "
            f"and Attributes/OData.CSC.StringAttribute/any("
            f"att:att/Name eq 'productType' "
            f"and att/OData.CSC.StringAttribute/Value eq 'GRD') "
            f"and OData.CSC.Intersects("
            f"area=geography'SRID=4326;POINT({lon} {lat})') "
            f"and ContentDate/Start gt {start.strftime('%Y-%m-%dT00:00:00.000Z')} "
            f"and ContentDate/Start lt {end.strftime('%Y-%m-%dT23:59:59.000Z')}"
        )

        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(
                settings.COPERNICUS_CATALOGUE_URL,
                params={"$filter": filter_str, "$orderby": "ContentDate/Start desc", "$top": 1},
            )
            resp.raise_for_status()
            products = resp.json().get("value", [])

        return products[0] if products else None

    # ── Download ──────────────────────────────────────────────────

    async def download(self, product: dict) -> Optional[Path]:
        """Download a product tile. Returns local path or None."""
        product_id   = product["Id"]
        product_name = product["Name"]
        out_path     = settings.satellite_path / f"{product_name}.zip"

        if out_path.exists():
            log.info(f"Already cached: {product_name}")
            return out_path

        token = await self.get_token()
        url   = f"{settings.COPERNICUS_DOWNLOAD_URL}/Products({product_id})/$value"

        log.info(f"Downloading: {product_name}")
        try:
            async with httpx.AsyncClient(
                headers={"Authorization": f"Bearer {token}"},
                timeout=600,
                follow_redirects=True,
            ) as client:
                async with client.stream("GET", url) as resp:
                    resp.raise_for_status()
                    size  = int(resp.headers.get("content-length", 0))
                    done  = 0
                    with open(out_path, "wb") as f:
                        async for chunk in resp.aiter_bytes(1024 * 1024):
                            f.write(chunk)
                            done += len(chunk)
                            if size and done % (100 * 1024 * 1024) < 1024 * 1024:
                                log.info(f"  {product_name}: {done/size*100:.0f}%")

            log.info(f"Downloaded: {out_path}")
            return out_path
        except Exception as e:
            log.error(f"Download failed: {e}")
            if out_path.exists():
                out_path.unlink()
            return None

    async def find_and_download(
        self,
        lat:         float,
        lon:         float,
        target_date: str,
        season:      str,
    ) -> tuple[Optional[Path], str, str]:
        """
        Smart selection: Sentinel-2 for clear sky, Sentinel-1 for monsoon.
        Returns (local_path, imagery_date, satellite_type).
        """
        month = int(target_date.split("-")[1])
        use_sar = (month in [6, 7, 8, 9]) and (season == "kharif")

        if use_sar:
            product = await self.find_sentinel1(lat, lon, target_date)
            sat_type = "S1"
        else:
            product = await self.find_sentinel2(lat, lon, target_date)
            sat_type = "S2"

        if not product:
            # Fallback to other satellite
            if use_sar:
                product  = await self.find_sentinel2(lat, lon, target_date, max_cloud=50)
                sat_type = "S2"
            else:
                product  = await self.find_sentinel1(lat, lon, target_date)
                sat_type = "S1"

        if not product:
            return None, target_date, sat_type

        path = await self.download(product)
        acq_date = product.get("ContentDate", {}).get("Start", target_date)[:10]
        return path, acq_date, sat_type
