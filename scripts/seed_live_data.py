"""Idempotent live DynamoDB seeder combining real public Indian listings and pilot dispatch data.

Sources for public collection hubs and night shelters:
- Goonj official dropping centres: https://goonj.org/dropping-centres/
- Delhi Urban Shelter Improvement Board (DUSIB): https://delhishelterboard.in/main/?page_id=2100
- SPYM Homeless Intervention Program: https://spym.org/homeless-intervention-program/
- Greater Chennai Corporation Night Shelters: https://portal.chennaicorporation.gov.in/gcc/night-shelter/
- Municipal Corporation Gurugram / Chandigarh / Shimla / Jaipur / Lucknow / Patna / Agra / Noida
  public Rain Basera listings.

Quantities, parcels, dispatch runs, missions, and pilot hub assignments are synthetic demo data
designed so every UI screen (/explore, /dashboard, /dispatch, /mid-route, /live-tracking, /donor,
/donor/new, /shelters, /volunteer, /scan) works end-to-end without empty states or 403 errors.
Live minimum night temperatures are fetched from Open-Meteo (with fallback values only if offline).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from boto3.dynamodb.types import TypeSerializer

# Ensure repo root is importable when executed directly.
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.repositories.parcels import geohash  # noqa: E402

SEED_NAMESPACE = uuid.UUID("a4b8f19e-2d10-4c62-9d7a-7e31c05f2b11")
DEFAULT_REGION = "ap-south-1"
DEFAULT_PREFIX = "blanket-run-dev"
DEMO_TEAM_EMAILS = {
    "abhisheksingh.earth0@gmail.com",
    "iitjiinj@gmail.com",
    "snehahayaran.0123@gmail.com",
}
MANAGER_PLATFORM_ROLES = [
    "VOLUNTEER",
    "ORGANIZATION_ADMIN",
    "COLLECTION_MANAGER",
    "SHELTER_MANAGER",
]

_SERIALIZER = TypeSerializer()


def det_id(label: str) -> str:
    return str(uuid.uuid5(SEED_NAMESPACE, label))


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.strip().encode("utf-8")).hexdigest()


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def haversine_km(
    lat1: float | None, lng1: float | None, lat2: float | None, lng2: float | None
) -> float | None:
    if lat1 is None or lng1 is None or lat2 is None or lng2 is None:
        return None
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)


def severity_for_temp(temp_c: float) -> str:
    if temp_c <= 7.5:
        return "CRITICAL"
    if temp_c <= 12.0:
        return "HIGH"
    return "NORMAL"


def to_ddb_item(raw: dict[str, Any]) -> dict[str, Any]:
    """Serialize a Python dict to DynamoDB AttributeValue JSON safely."""

    def normalize(val: Any) -> Any:
        if isinstance(val, bool):
            return val
        if isinstance(val, float):
            return Decimal(str(round(val, 6)))
        if isinstance(val, list):
            return [normalize(v) for v in val if v is not None]
        if isinstance(val, dict):
            return {k: normalize(v) for k, v in val.items() if v is not None}
        return val

    cleaned = {k: normalize(v) for k, v in raw.items() if v is not None}
    return {k: _SERIALIZER.serialize(v) for k, v in cleaned.items()}


def fetch_live_min_temps(coords: list[tuple[str, float, float]]) -> dict[str, float]:
    """Fetch today's minimum temperature from Open-Meteo in one batch request."""
    if not coords:
        return {}
    lats = ",".join(str(c[1]) for c in coords)
    lngs = ",".join(str(c[2]) for c in coords)
    url = (
        f"https://api.open-meteo.com/v1/forecast?latitude={lats}&longitude={lngs}"
        "&daily=temperature_2m_min&timezone=Asia/Kolkata&forecast_days=1"
    )
    req = urllib.request.Request(
        url, headers={"Accept": "application/json", "User-Agent": "BlanketRun/1.0"}
    )
    try:
        with urllib.request.urlopen(req, timeout=12.0) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        rows = payload if isinstance(payload, list) else [payload]
        out: dict[str, float] = {}
        for (key, _, _), row in zip(coords, rows, strict=False):
            mins = (row.get("daily") or {}).get("temperature_2m_min") or []
            if mins and mins[0] is not None:
                out[key] = float(mins[0])
        return out
    except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
        print(f"Warning: Open-Meteo batch fetch failed ({exc}); using fallback temps.")
        return {}


class AwsCliDynamoDb:
    """Thin AWS CLI wrapper so seeding works cleanly with `aws login` credentials."""

    def __init__(self, region: str, profile: str) -> None:
        self.region = region
        self.profile = profile

    def _run(self, *args: str) -> dict[str, Any]:
        cmd = [
            "aws",
            "dynamodb",
            *args,
            "--region",
            self.region,
            "--profile",
            self.profile,
            "--output",
            "json",
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if res.returncode != 0:
            raise RuntimeError(f"aws dynamodb {' '.join(args[:2])} failed: {res.stderr.strip()}")
        return json.loads(res.stdout) if res.stdout.strip() else {}

    def scan_all(self, table_name: str) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        last_key: dict[str, Any] | None = None
        while True:
            args = ["scan", "--table-name", table_name]
            if last_key:
                args += ["--exclusive-start-key", json.dumps(last_key)]
            resp = self._run(*args)
            items.extend(resp.get("Items", []))
            last_key = resp.get("LastEvaluatedKey")
            if not last_key:
                break
        return items

    def batch_put(self, table_name: str, items: list[dict[str, Any]]) -> None:
        if not items:
            return
        # Deduplicate by (PK, SK) inside each table batch.
        deduped: dict[tuple[str, str], dict[str, Any]] = {}
        for item in items:
            key = (str(item.get("PK", "")), str(item.get("SK", "")))
            deduped[key] = item
        unique_items = list(deduped.values())

        for start in range(0, len(unique_items), 25):
            chunk = unique_items[start : start + 25]
            requests = [{"PutRequest": {"Item": to_ddb_item(it)}} for it in chunk]
            with tempfile.NamedTemporaryFile(
                mode="w", suffix=".json", encoding="utf-8", delete=False
            ) as fh:
                json.dump({table_name: requests}, fh)
                tmp_path = Path(fh.name)
            try:
                resp = self._run("batch-write-item", "--request-items", f"file://{tmp_path}")
                unprocessed = resp.get("UnprocessedItems") or {}
                retries = 0
                while unprocessed and retries < 5:
                    retries += 1
                    tmp_path.write_text(json.dumps(unprocessed), encoding="utf-8")
                    resp = self._run("batch-write-item", "--request-items", f"file://{tmp_path}")
                    unprocessed = resp.get("UnprocessedItems") or {}
                if unprocessed:
                    raise RuntimeError(f"Unprocessed DynamoDB items remain for {table_name}.")
            finally:
                tmp_path.unlink(missing_ok=True)


def build_seed_catalog() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (collection_hubs, shelters) backed by public Indian listings and labeled pilots."""
    hubs: list[dict[str, Any]] = [
        {
            "key": "hub_cp_pilot",
            "name": "Blanket Run Pilot Hub - Connaught Place",
            "organization_type": "COMMUNITY",
            "city": "Delhi",
            "state": "Delhi",
            "lat": 28.6315,
            "lng": 77.2167,
            "email": "cpdesk@blanketrun.org",
            "description": (
                "Pilot demo collection desk near Rajiv Chowk for live dispatch testing, "
                "QR parcel custody, and race-condition verification. Quantities are synthetic demo data."
            ),
            "pickup_instructions": "Pilot demo desk: Gate 2 reception table, Rajiv Chowk.",
            "is_pilot": True,
        },
        {
            "key": "hub_goonj_badarpur",
            "name": "Goonj Center of Circularity - Badarpur",
            "organization_type": "NGO",
            "city": "Delhi",
            "state": "Delhi",
            "lat": 28.5136,
            "lng": 77.2952,
            "description": (
                "Public listing: A-36, B-1 Extn., Mohan Co-op Industrial Estate, Mathura Road, "
                "Badarpur, New Delhi 110044. Source: https://goonj.org/dropping-centres/ "
                "(inventory counts shown are demo dispatch stock)."
            ),
            "pickup_instructions": "Confirm official drop-off hours on goonj.org before visiting.",
        },
        {
            "key": "hub_goonj_karkardooma",
            "name": "Goonj - Karkardooma",
            "organization_type": "NGO",
            "city": "Delhi",
            "state": "Delhi",
            "lat": 28.6512,
            "lng": 77.2983,
            "description": (
                "Public listing: 99, AGCR Enclave, Karkardooma, New Delhi. "
                "Source: https://goonj.org/dropping-centres/ "
                "(inventory counts shown are demo dispatch stock)."
            ),
            "pickup_instructions": "Confirm official drop-off hours before visiting.",
        },
        {
            "key": "hub_goonj_mayurvihar",
            "name": "Goonj - Mayur Vihar",
            "organization_type": "NGO",
            "city": "Delhi",
            "state": "Delhi",
            "lat": 28.6132,
            "lng": 77.3027,
            "description": (
                "Public listing: 277, Pocket C, Mayur Vihar Phase 2, Delhi 110091. "
                "Source: https://goonj.org/dropping-centres/ "
                "(inventory counts shown are demo dispatch stock)."
            ),
            "pickup_instructions": "Confirm official drop-off hours before visiting.",
        },
        {
            "key": "hub_goonj_gurugram",
            "name": "Goonj Drop-off - Gurugram Sector 49",
            "organization_type": "NGO",
            "city": "Gurugram",
            "state": "Haryana",
            "lat": 28.4143,
            "lng": 77.0434,
            "description": (
                "Public listing: S-119, Block S, Uppal Southend, Sector 49, Gurugram. "
                "Source: https://gurugram.gov.in/ "
                "(inventory counts shown are demo dispatch stock)."
            ),
            "pickup_instructions": "Confirm timings with local center before pickup.",
        },
        {
            "key": "hub_chandigarh_pilot",
            "name": "Blanket Run Pilot Hub - Chandigarh",
            "organization_type": "COMMUNITY",
            "city": "Chandigarh",
            "state": "Chandigarh",
            "lat": 30.7333,
            "lng": 76.7794,
            "description": (
                "Demo regional winter collection desk in Sector 17 area for Chandigarh cold-wave "
                "dispatch matching. Synthetic demo stock."
            ),
            "pickup_instructions": "Demo hub pickup point near Sector 17 Plaza.",
            "is_pilot": True,
        },
        {
            "key": "hub_shimla_pilot",
            "name": "Blanket Run Pilot Hub - Shimla",
            "organization_type": "COMMUNITY",
            "city": "Shimla",
            "state": "Himachal Pradesh",
            "lat": 31.1048,
            "lng": 77.1734,
            "description": (
                "Demo regional winter collection desk in Shimla for sub-5C cold-wave dispatch "
                "matching. Synthetic demo stock."
            ),
            "pickup_instructions": "Demo hub pickup desk near The Mall Road junction.",
            "is_pilot": True,
        },
        {
            "key": "hub_lucknow_pilot",
            "name": "Blanket Run Pilot Hub - Lucknow",
            "organization_type": "COMMUNITY",
            "city": "Lucknow",
            "state": "Uttar Pradesh",
            "lat": 26.8467,
            "lng": 80.9462,
            "description": (
                "Demo regional winter collection desk in central Lucknow for UP shelter matching. "
                "Synthetic demo stock."
            ),
            "pickup_instructions": "Demo hub pickup desk near Hazratganj.",
            "is_pilot": True,
        },
        {
            "key": "hub_goonj_patna",
            "name": "Goonj Office - Patna",
            "organization_type": "NGO",
            "city": "Patna",
            "state": "Bihar",
            "lat": 25.6177,
            "lng": 85.1445,
            "description": (
                "Public listing: Flat A/401, Jagdeo Ashiyana Apartment, Ashiyana Nagar, "
                "Patna 800025. Source: https://goonj.org/dropping-centres/ "
                "(inventory counts shown are demo dispatch stock)."
            ),
            "pickup_instructions": "Confirm official timings before visiting.",
        },
        {
            "key": "hub_goonj_kolkata",
            "name": "Goonj Center of Circularity - Kolkata",
            "organization_type": "NGO",
            "city": "Kolkata",
            "state": "West Bengal",
            "lat": 22.5416,
            "lng": 88.3827,
            "description": (
                "Public listing: 36 D/2 Topsia Road, Kolkata 700039. "
                "Source: https://goonj.org/dropping-centres/ "
                "(inventory counts shown are demo dispatch stock)."
            ),
            "pickup_instructions": "Confirm official timings before visiting.",
        },
        {
            "key": "hub_goonj_indore",
            "name": "Goonj Drop-off Centre - Indore",
            "organization_type": "NGO",
            "city": "Indore",
            "state": "Madhya Pradesh",
            "lat": 22.6331,
            "lng": 75.8143,
            "description": (
                "Public listing: Anju Pharmaceuticals, 28 Industrial Estate, Rau, Indore 453331. "
                "Source: https://goonj.org/dropping-centres/ "
                "(inventory counts shown are demo dispatch stock)."
            ),
            "pickup_instructions": "Confirm official timings before visiting.",
        },
        {
            "key": "hub_goonj_mumbai",
            "name": "Goonj Center of Circularity - Mumbai",
            "organization_type": "NGO",
            "city": "Mumbai",
            "state": "Maharashtra",
            "lat": 19.2813,
            "lng": 72.8712,
            "description": (
                "Public listing: Plot No. 31, Mira Co-op Industrial Estate, Mira Road East, "
                "Thane 401107. Source: https://goonj.org/dropping-centres/ "
                "(inventory counts shown are demo dispatch stock)."
            ),
            "pickup_instructions": "Confirm official timings before visiting.",
        },
        {
            "key": "hub_goonj_bengaluru",
            "name": "Goonj Center of Circularity - Kudlu Gate",
            "organization_type": "NGO",
            "city": "Bengaluru",
            "state": "Karnataka",
            "lat": 12.8886,
            "lng": 77.6400,
            "description": (
                "Public listing: SY No. 51/1, Chikka Begur Gate, Hosur Main Road, Kudlu Gate, "
                "Bengaluru 560068. Source: https://goonj.org/dropping-centres/ "
                "(inventory counts shown are demo dispatch stock)."
            ),
            "pickup_instructions": "Confirm official timings before visiting.",
        },
        {
            "key": "hub_goonj_hyderabad",
            "name": "Goonj Center of Circularity - Hyderabad",
            "organization_type": "NGO",
            "city": "Hyderabad",
            "state": "Telangana",
            "lat": 17.3676,
            "lng": 78.3991,
            "description": (
                "Public listing: H.No. 7-1/8, Plot 8, Suncity Phase 2, Hydershakote, "
                "Rajendranagar 500091. Source: https://goonj.org/dropping-centres/ "
                "(inventory counts shown are demo dispatch stock)."
            ),
            "pickup_instructions": "Confirm official timings before visiting.",
        },
    ]

    shelters: list[dict[str, Any]] = [
        {
            "key": "shl_delhi_gate",
            "name": "Delhi Gate Night Shelter",
            "city": "Delhi",
            "state": "Delhi",
            "lat": 28.6410,
            "lng": 77.2405,
            "category": "HEAVY_BLANKETS",
            "needed_quantity": 60,
            "fallback_temp_c": 9.6,
            "need_title": "Heavy Blankets for Delhi Gate Shelter",
            "contact_hint": "Main Bazar, Delhi Gate · Demo demand allocation (verify with DUSIB).",
            "description": (
                "Public listing: Main Bazar, Delhi Gate, New Delhi (operated with Butterflies / "
                "DUSIB). Source: https://delhishelterboard.in/main/?page_id=2100"
            ),
            "is_pilot": True,
        },
        {
            "key": "shl_kudsia_isbt",
            "name": "Kudsia Ghat Night Shelter (ISBT)",
            "city": "Delhi",
            "state": "Delhi",
            "lat": 28.6693,
            "lng": 77.2294,
            "category": "HEAVY_BLANKETS",
            "needed_quantity": 45,
            "fallback_temp_c": 9.6,
            "need_title": "Thermal Blankets for Kashmere Gate ISBT",
            "contact_hint": "Kudsia Ghat No. 1, Yamuna Pushta near ISBT · Demo demand allocation.",
            "description": (
                "Public listing: Porta cabin night shelter at Kudsia Ghat No. 1, Yamuna Pushta "
                "near Kashmere Gate ISBT. Source: https://delhishelterboard.in/"
            ),
            "is_pilot": True,
        },
        {
            "key": "shl_roshanara",
            "name": "Katra Maula Buksh Night Shelter",
            "city": "Delhi",
            "state": "Delhi",
            "lat": 28.6708,
            "lng": 77.2022,
            "category": "HEAVY_BLANKETS",
            "needed_quantity": 32,
            "fallback_temp_c": 9.5,
            "need_title": "Woollen Blankets for Roshanara Road Shelter",
            "contact_hint": "Roshanara Road, Delhi · Demo demand allocation (verify with DUSIB).",
            "description": (
                "Public listing: Roshanara Road, Delhi (Centre for Equity Studies / DUSIB). "
                "Source: https://delhishelterboard.in/main/?page_id=2100"
            ),
        },
        {
            "key": "shl_nigam_bodh",
            "name": "Nigam Bodh Ghat Night Shelter",
            "city": "Delhi",
            "state": "Delhi",
            "lat": 28.6634,
            "lng": 77.2377,
            "category": "HEAVY_BLANKETS",
            "needed_quantity": 50,
            "fallback_temp_c": 9.7,
            "need_title": "Yamuna Pushta Recovery Blanket Stock",
            "contact_hint": "Yamuna Pushta near Nigam Bodh Ghat · Demo demand allocation.",
            "description": (
                "Public listing: Porta cabins along Yamuna Pushta near Nigam Bodh Ghat. "
                "Source: https://delhishelterboard.in/"
            ),
        },
        {
            "key": "shl_sarai_kale",
            "name": "Sarai Kale Khan Rain Basera",
            "city": "Delhi",
            "state": "Delhi",
            "lat": 28.5892,
            "lng": 77.2564,
            "category": "THERMAL_JACKETS",
            "needed_quantity": 30,
            "fallback_temp_c": 9.6,
            "need_title": "Transit Jackets for Sarai Kale Khan",
            "contact_hint": "Bus Terminal Parking / Outer Ring Road · Demo demand allocation.",
            "description": (
                "Public listing: DUSIB porta cabins inside Sarai Kale Khan Bus Terminal area. "
                "Source: https://delhishelterboard.in/"
            ),
        },
        {
            "key": "shl_anand_vihar",
            "name": "Anand Vihar ISBT Night Shelter",
            "city": "Delhi",
            "state": "Delhi",
            "lat": 28.6476,
            "lng": 77.3158,
            "category": "HEAVY_BLANKETS",
            "needed_quantity": 40,
            "fallback_temp_c": 9.7,
            "need_title": "Overnight Blankets for Anand Vihar ISBT",
            "contact_hint": "Anand Vihar ISBT premises · Demo demand allocation.",
            "description": (
                "Public listing: DUSIB tent and porta-cabin shelter units at Anand Vihar ISBT. "
                "Source: https://delhishelterboard.in/"
            ),
        },
        {
            "key": "shl_nizamuddin",
            "name": "Nizamuddin Basti Night Shelter",
            "city": "Delhi",
            "state": "Delhi",
            "lat": 28.5912,
            "lng": 77.2427,
            "category": "SHAWLS_GLOVES",
            "needed_quantity": 24,
            "fallback_temp_c": 9.6,
            "need_title": "Shawls & Warmers near Nizamuddin Basti",
            "contact_hint": "Near Hazrat Nizamuddin Dargah · Demo demand allocation.",
            "description": (
                "Public listing: DUSIB night shelter near Hazrat Nizamuddin Basti. "
                "Source: https://delhishelterboard.in/"
            ),
        },
        {
            "key": "shl_munirka",
            "name": "SPYM Shelter - Munirka",
            "city": "Delhi",
            "state": "Delhi",
            "lat": 28.5562,
            "lng": 77.1740,
            "category": "KIDS_WOOLENS",
            "needed_quantity": 22,
            "fallback_temp_c": 9.5,
            "need_title": "Family & Kids Woolens for Munirka Shelter",
            "contact_hint": "Munirka, South Delhi · Demo demand allocation (verify with SPYM).",
            "description": (
                "Public listing: Part of SPYM Homeless Intervention Program shelter network. "
                "Source: https://spym.org/homeless-intervention-program/"
            ),
        },
        {
            "key": "shl_shimla_khalini",
            "name": "Khalini Rain Basera - Shimla",
            "city": "Shimla",
            "state": "Himachal Pradesh",
            "lat": 31.0846,
            "lng": 77.1774,
            "category": "HEAVY_BLANKETS",
            "needed_quantity": 35,
            "fallback_temp_c": 1.4,
            "need_title": "Emergency Sub-5C Blankets for Khalini",
            "contact_hint": "Rain Basera Building, Mohal Khalini, Shimla · Demo demand allocation.",
            "description": (
                "Public listing: Municipal Corporation Shimla Rain Basera, Mohal Khalini 171002. "
                "Source: https://shimlamc.hp.gov.in/"
            ),
        },
        {
            "key": "shl_chandigarh_43",
            "name": "ISBT Sector 43 Raen Basera",
            "city": "Chandigarh",
            "state": "Chandigarh",
            "lat": 30.7224,
            "lng": 76.7438,
            "category": "HEAVY_BLANKETS",
            "needed_quantity": 40,
            "fallback_temp_c": 6.3,
            "need_title": "Cold-Wave Quilts for ISBT Sector 43",
            "contact_hint": "ISBT Sector 43, Chandigarh · Demo demand allocation.",
            "description": (
                "Public listing: High-capacity Raen Basera operated by Municipal Corporation "
                "Chandigarh at ISBT Sector 43."
            ),
        },
        {
            "key": "shl_dehradun_rajpur",
            "name": "Rajpur Road Night Shelter",
            "city": "Dehradun",
            "state": "Uttarakhand",
            "lat": 30.3450,
            "lng": 78.0680,
            "category": "HEAVY_BLANKETS",
            "needed_quantity": 28,
            "fallback_temp_c": 7.5,
            "need_title": "Foothills Winter Blankets for Rajpur Road",
            "contact_hint": "Near Rajpur Road, Dehradun · Demo demand allocation.",
            "description": (
                "Public listing: Government-run winter night shelter near Rajpur Road, Dehradun."
            ),
        },
        {
            "key": "shl_gurugram_rly",
            "name": "MCG Night Shelter - Railway Station",
            "city": "Gurugram",
            "state": "Haryana",
            "lat": 28.4728,
            "lng": 77.0112,
            "category": "HEAVY_BLANKETS",
            "needed_quantity": 30,
            "fallback_temp_c": 8.5,
            "need_title": "Night Blankets near Gurugram Railway Station",
            "contact_hint": "Ward 10, Railway Station Road, Gurugram · Demo demand allocation.",
            "description": (
                "Public listing: Municipal Corporation Gurugram (MCG) night shelter near "
                "Ward 10 Railway Station. Source: https://gurugram.gov.in/"
            ),
        },
        {
            "key": "shl_noida_21a",
            "name": "Noida Stadium Rain Basera (Sec 21-A)",
            "city": "Noida",
            "state": "Uttar Pradesh",
            "lat": 28.5895,
            "lng": 77.3389,
            "category": "HEAVY_BLANKETS",
            "needed_quantity": 36,
            "fallback_temp_c": 9.7,
            "need_title": "Bulk Blankets for Noida Stadium Shelter",
            "contact_hint": "Sector 21-A Noida Stadium Complex · Demo demand allocation.",
            "description": (
                "Public listing: Noida Authority Rain Basera inside Noida Stadium Complex "
                "(capacity ~150)."
            ),
        },
        {
            "key": "shl_lucknow_tedhi",
            "name": "Tedhi Pulia Rain Basera",
            "city": "Lucknow",
            "state": "Uttar Pradesh",
            "lat": 26.8906,
            "lng": 80.9462,
            "category": "HEAVY_BLANKETS",
            "needed_quantity": 30,
            "fallback_temp_c": 9.2,
            "need_title": "Winter Blankets for Tedhi Pulia Shelter",
            "contact_hint": "Tedhi Pulia zone, Lucknow · Demo demand allocation (verify on rahat.up.gov.in).",
            "description": (
                "Public listing: Lucknow Nagar Nigam night shelter near Tedhi Pulia. "
                "Source: https://rahat.up.gov.in/"
            ),
        },
        {
            "key": "shl_agra_rakabganj",
            "name": "Rakabganj Night Shelter",
            "city": "Agra",
            "state": "Uttar Pradesh",
            "lat": 27.1711,
            "lng": 78.0085,
            "category": "THERMAL_JACKETS",
            "needed_quantity": 25,
            "fallback_temp_c": 9.5,
            "need_title": "Jackets & Blankets for Chhipitola Shelter",
            "contact_hint": "Rakabganj Road, Adarsh Nagar, Chhipitola, Agra · Demo demand allocation.",
            "description": (
                "Public listing: Nagar Nigam Agra Rain Basera near Rakabganj / Chhipitola. "
                "Source: https://rahat.up.gov.in/"
            ),
        },
        {
            "key": "shl_patna_gandhi",
            "name": "Gandhi Maidan Rain Basera",
            "city": "Patna",
            "state": "Bihar",
            "lat": 25.6177,
            "lng": 85.1445,
            "category": "HEAVY_BLANKETS",
            "needed_quantity": 34,
            "fallback_temp_c": 9.9,
            "need_title": "Winter Quilts for Gandhi Maidan Tent",
            "contact_hint": "Gandhi Maidan, Patna · Demo demand allocation (verify with PMC).",
            "description": (
                "Public listing: Patna Municipal Corporation seasonal German-hangar Rain Basera "
                "at Gandhi Maidan."
            ),
        },
        {
            "key": "shl_jaipur_khasa",
            "name": "Khasa Kothi Rain Basera",
            "city": "Jaipur",
            "state": "Rajasthan",
            "lat": 26.9220,
            "lng": 75.7885,
            "category": "SHAWLS_GLOVES",
            "needed_quantity": 22,
            "fallback_temp_c": 12.5,
            "need_title": "Night Warmers for Khasa Kothi Shelter",
            "contact_hint": "Under Khasa Kothi Bridge, Civil Lines, Jaipur · Demo demand allocation.",
            "description": (
                "Public listing: Jaipur Municipal Corporation Rain Basera near Khasa Kothi Circle."
            ),
        },
        {
            "key": "shl_chennai_thiru",
            "name": "Urban Homeless Shelter - Thiruvottiyur",
            "city": "Chennai",
            "state": "Tamil Nadu",
            "lat": 13.1605,
            "lng": 80.3037,
            "category": "CLOTHING",
            "needed_quantity": 18,
            "fallback_temp_c": 22.5,
            "need_title": "Light Blankets & Mats for Thiruvottiyur",
            "contact_hint": "No.7, Thiru Nagar Extn., Thiruvottiyur, Chennai · Demo demand allocation.",
            "description": (
                "Public listing: Rehoboth Educational Trust / Greater Chennai Corporation. "
                "Source: https://portal.chennaicorporation.gov.in/gcc/night-shelter/"
            ),
        },
        {
            "key": "shl_chennai_wimco",
            "name": "Urban Homeless Shelter - Wimco Nagar",
            "city": "Chennai",
            "state": "Tamil Nadu",
            "lat": 13.1782,
            "lng": 80.3088,
            "category": "CLOTHING",
            "needed_quantity": 16,
            "fallback_temp_c": 22.5,
            "need_title": "Women's Shelter Linens for Wimco Nagar",
            "contact_hint": "No.601, Gandhi Nagar, Wimco Nagar, Chennai · Demo demand allocation.",
            "description": (
                "Public listing: Rehoboth Educational Trust / Greater Chennai Corporation. "
                "Source: https://portal.chennaicorporation.gov.in/gcc/night-shelter/"
            ),
        },
    ]
    return hubs, shelters


def unmarshall_str(item: dict[str, Any], field: str) -> str | None:
    val = item.get(field)
    if isinstance(val, dict) and "S" in val:
        return str(val["S"])
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed live Blanket Run DynamoDB tables.")
    parser.add_argument("--region", default=DEFAULT_REGION)
    parser.add_argument("--profile", default="default")
    parser.add_argument("--prefix", default=DEFAULT_PREFIX)
    args = parser.parse_args()

    ddb = AwsCliDynamoDb(region=args.region, profile=args.profile)
    prefix = args.prefix
    t_users = f"{prefix}-users"
    t_orgs = f"{prefix}-organizations"
    t_members = f"{prefix}-organization-memberships"
    t_donations = f"{prefix}-donations"
    t_missions = f"{prefix}-missions"
    t_parts = f"{prefix}-mission-participations"

    now_dt = datetime.now(UTC)
    now = now_dt.isoformat()
    t_minus_2h = (now_dt - timedelta(hours=2)).isoformat()
    t_minus_90m = (now_dt - timedelta(minutes=90)).isoformat()
    t_minus_45m = (now_dt - timedelta(minutes=45)).isoformat()
    t_minus_20m = (now_dt - timedelta(minutes=20)).isoformat()
    t_minus_5m = (now_dt - timedelta(minutes=5)).isoformat()

    # 1. Inspect existing users & upgrade confirmed team accounts to manager roles.
    existing_users_raw = ddb.scan_all(t_users)
    team_users: dict[str, dict[str, Any]] = {}
    user_updates: list[dict[str, Any]] = []
    for raw in existing_users_raw:
        if unmarshall_str(raw, "SK") != "METADATA":
            continue
        email = (unmarshall_str(raw, "email") or "").lower()
        uid = unmarshall_str(raw, "user_id")
        if not uid or email not in DEMO_TEAM_EMAILS:
            continue
        # Convert basic AttributeValues to Python dict for update.
        updated_user = {
            "PK": unmarshall_str(raw, "PK"),
            "SK": "METADATA",
            "GSI1PK": unmarshall_str(raw, "GSI1PK"),
            "GSI1SK": unmarshall_str(raw, "GSI1SK") or "METADATA",
            "user_id": uid,
            "cognito_sub": unmarshall_str(raw, "cognito_sub"),
            "email": email,
            "email_verified": bool((raw.get("email_verified") or {}).get("BOOL", True)),
            "account_status": unmarshall_str(raw, "account_status") or "ACTIVE",
            "platform_roles": MANAGER_PLATFORM_ROLES,
            "created_at": unmarshall_str(raw, "created_at") or now,
            "updated_at": now,
        }
        team_users[email] = updated_user
        user_updates.append(updated_user)

    # Synthetic demo actors (do not collide with real Cognito users).
    synth_users = [
        ("seed-coordinator-sub", "coordinator@blanketrun.org", MANAGER_PLATFORM_ROLES),
        ("seed-volunteer-arjun", "arjun.volunteer@blanketrun.org", ["VOLUNTEER"]),
        ("seed-volunteer-kabir", "kabir.volunteer@blanketrun.org", ["VOLUNTEER"]),
        ("seed-donor-rohan", "rohan.donor@blanketrun.org", ["VOLUNTEER", "COLLECTION_MANAGER"]),
    ]
    synth_ids: dict[str, str] = {}
    for sub, email, roles in synth_users:
        uid = det_id(f"user:{sub}")
        synth_ids[email] = uid
        user_updates.append(
            {
                "PK": f"USER#{uid}",
                "SK": "METADATA",
                "GSI1PK": f"COGNITO_SUB#{sub}",
                "GSI1SK": "METADATA",
                "user_id": uid,
                "cognito_sub": sub,
                "email": email,
                "email_verified": True,
                "account_status": "ACTIVE",
                "platform_roles": roles,
                "created_at": t_minus_2h,
                "updated_at": now,
            }
        )
        user_updates.append(
            {
                "PK": f"COGNITO_SUB#{sub}",
                "SK": "LOCK",
                "user_id": uid,
                "created_at": t_minus_2h,
            }
        )
    ddb.batch_put(t_users, user_updates)

    coord_id = synth_ids["coordinator@blanketrun.org"]
    arjun_id = synth_ids["arjun.volunteer@blanketrun.org"]
    abhishek_id = team_users.get("abhisheksingh.earth0@gmail.com", {}).get("user_id", arjun_id)
    nikhil_id = team_users.get("iitjiinj@gmail.com", {}).get("user_id", arjun_id)
    sneha_id = team_users.get("snehahayaran.0123@gmail.com", {}).get("user_id", arjun_id)

    # 2. Fetch live Open-Meteo overnight minimum temperatures for all shelters.
    hubs, shelters = build_seed_catalog()
    live_temps = fetch_live_min_temps(
        [(s["key"], float(s["lat"]), float(s["lng"])) for s in shelters]
    )
    print(f"Fetched live Open-Meteo min temps for {len(live_temps)}/{len(shelters)} shelters.")

    # 3. Organizations + Memberships.
    org_items: list[dict[str, Any]] = []
    member_items: list[dict[str, Any]] = []
    org_ids: dict[str, str] = {}

    for entry in [*hubs, *shelters]:
        org_id = det_id(f"org:{entry['key']}")
        org_ids[entry["key"]] = org_id
        name = entry["name"]
        name_lower = name.lower()
        city = entry["city"]
        city_lower = city.lower()
        slug = slugify(name)
        org_type = entry.get("organization_type", "SHELTER")
        org_item: dict[str, Any] = {
            "PK": f"ORG#{org_id}",
            "SK": "METADATA",
            "GSI1PK": "ORG",
            "GSI1SK": f"{name_lower}#{org_id}",
            "GSI2PK": "STATUS#VERIFIED",
            "GSI2SK": f"{city_lower}#{org_id}",
            "organization_id": org_id,
            "name": name,
            "organization_name": name,
            "organization_name_lower": name_lower,
            "slug": slug,
            "description": entry["description"],
            "organization_type": org_type,
            "city": city,
            "state": entry["state"],
            "verification_status": "VERIFIED",
            "created_by_user_id": coord_id,
            "created_by": coord_id,
            "created_at": t_minus_2h,
            "updated_at": now,
        }
        if entry.get("email"):
            org_item["email"] = entry["email"]
        org_items.append(org_item)
        org_items.append(
            {
                "PK": f"SLUG#{slug}",
                "SK": "LOCK",
                "organization_id": org_id,
                "created_at": t_minus_2h,
            }
        )
        member_items.append(
            {
                "PK": f"ORG#{org_id}",
                "SK": f"MEMBER#{coord_id}",
                "GSI1PK": f"USER#{coord_id}",
                "GSI1SK": f"ORG#{org_id}",
                "organization_id": org_id,
                "user_id": coord_id,
                "membership_role": "ORGANIZATION_ADMIN",
                "membership_status": "ACTIVE",
                "joined_at": t_minus_2h,
                "updated_at": now,
            }
        )
        # Grant confirmed team members admin membership on pilot orgs so /donor & /shelters work.
        if entry.get("is_pilot"):
            for member_uid in {abhishek_id, nikhil_id, sneha_id}:
                member_items.append(
                    {
                        "PK": f"ORG#{org_id}",
                        "SK": f"MEMBER#{member_uid}",
                        "GSI1PK": f"USER#{member_uid}",
                        "GSI1SK": f"ORG#{org_id}",
                        "organization_id": org_id,
                        "user_id": member_uid,
                        "membership_role": "ORGANIZATION_ADMIN",
                        "membership_status": "ACTIVE",
                        "joined_at": t_minus_2h,
                        "updated_at": now,
                    }
                )

    ddb.batch_put(t_orgs, org_items)
    ddb.batch_put(t_members, member_items)

    # 4. Shelter Needs (19 public shelters with live Open-Meteo temperatures).
    donation_table_items: list[dict[str, Any]] = []
    need_records: dict[str, dict[str, Any]] = {}
    severity_counts: dict[str, int] = {"CRITICAL": 0, "HIGH": 0, "NORMAL": 0}

    for shl in shelters:
        key = shl["key"]
        org_id = org_ids[key]
        need_id = det_id(f"need:{key}")
        temp_c = live_temps.get(key, float(shl["fallback_temp_c"]))
        severity = severity_for_temp(temp_c)
        severity_counts[severity] = severity_counts.get(severity, 0) + 1
        needed = int(shl["needed_quantity"])
        in_transit = 0
        fulfilled = 0
        # Account for seeded active/delivered runs so invariants always hold.
        if key == "shl_delhi_gate":
            in_transit = 27  # 10 (abhishek) + 12 (nikhil) + 5 (sneha)
        elif key == "shl_kudsia_isbt":
            in_transit = 8  # reroute_needed run (abhishek)
        elif key == "shl_nigam_bodh":
            fulfilled = 15  # delivered historical run (arjun)
        remaining = max(0, needed - fulfilled - in_transit)

        city = shl["city"]
        rec: dict[str, Any] = {
            "PK": f"ORG#{org_id}",
            "SK": f"NEED#{need_id}",
            "GSI1PK": f"NEED#{need_id}",
            "GSI1SK": "METADATA",
            "GSI2PK": "SHELTER_NEED",
            "GSI2SK": f"OPEN#{city.lower()}#{need_id}",
            "need_id": need_id,
            "organization_id": org_id,
            "shelter_name": shl["name"],
            "title": shl["need_title"],
            "city": city,
            "state": shl["state"],
            "item_category": shl["category"],
            "needed_quantity": needed,
            "in_transit_quantity": in_transit,
            "fulfilled_quantity": fulfilled,
            "remaining_unclaimed_need": remaining,
            "min_temp_c": round(temp_c, 1),
            "severity": severity,
            "lat": shl["lat"],
            "lng": shl["lng"],
            "contact_hint": shl["contact_hint"],
            "version": 1,
            "status": "OPEN",
            "created_by": coord_id,
            "created_at": t_minus_2h,
            "updated_at": now,
        }
        need_records[key] = rec
        donation_table_items.append(rec)

    # 5. Donation Stock Pools across hubs.
    hub_by_key = {h["key"]: h for h in hubs}
    donation_specs: list[dict[str, Any]] = [
        {
            "key": "don_cp_campaign",
            "hub": "hub_cp_pilot",
            "owner": abhishek_id,
            "title": "Heavy Double-Ply Woollen Blankets (Campaign Pool)",
            "description": "Primary Delhi winter dispatch pool feeding Delhi Gate & ISBT runs.",
            "item_type": "BLANKET",
            "quantity": 90,
            "reserved": 35,  # 27 IN_TRANSIT + 8 REROUTE_NEEDED
            "collected": 15,  # 15 historical delivered
            "unit": "BLANKETS",
            "warmth_rating": 9,
        },
        {
            "key": "don_cp_race_10",
            "hub": "hub_cp_pilot",
            "owner": abhishek_id,
            "title": "Quilted Thermal Race Bundle (Last 10)",
            "description": "Reserved for 2-tab atomic claim demo (200 OK vs 409 Conflict).",
            "item_type": "BLANKET",
            "quantity": 10,
            "reserved": 0,
            "collected": 0,
            "unit": "BLANKETS",
            "warmth_rating": 10,
        },
        {
            "key": "don_cp_jackets_nikhil",
            "hub": "hub_cp_pilot",
            "owner": nikhil_id,
            "title": "Insulated Adult Winter Jackets",
            "description": "Weather-sealed jacket packs ready for evening shelter dispatch.",
            "item_type": "JACKET",
            "quantity": 24,
            "reserved": 6,  # parcel reserved
            "collected": 0,
            "unit": "JACKETS",
            "warmth_rating": 8,
        },
        {
            "key": "don_cp_shawls_sneha",
            "hub": "hub_cp_pilot",
            "owner": sneha_id,
            "title": "Cotton-Wool Shawls & Thermal Packs",
            "description": "Compact scooter-friendly winter packs for quick night drops.",
            "item_type": "BLANKET",
            "quantity": 20,
            "reserved": 5,  # parcel reserved
            "collected": 0,
            "unit": "PACKS",
            "warmth_rating": 7,
        },
        {
            "key": "don_badarpur_blankets",
            "hub": "hub_goonj_badarpur",
            "owner": coord_id,
            "title": "Goonj Badarpur Sorted Blanket Bales",
            "description": "Demo inventory linked to Goonj Center of Circularity, Badarpur.",
            "item_type": "BLANKET",
            "quantity": 60,
            "reserved": 0,
            "collected": 0,
            "unit": "BLANKETS",
            "warmth_rating": 9,
        },
        {
            "key": "don_karkardooma_quilts",
            "hub": "hub_goonj_karkardooma",
            "owner": coord_id,
            "title": "East Delhi Winter Quilts Lot",
            "description": "Demo inventory linked to Goonj Karkardooma dropping centre.",
            "item_type": "BLANKET",
            "quantity": 45,
            "reserved": 0,
            "collected": 0,
            "unit": "BLANKETS",
            "warmth_rating": 9,
        },
        {
            "key": "don_mayurvihar_kids",
            "hub": "hub_goonj_mayurvihar",
            "owner": coord_id,
            "title": "Kids Fleece & Woollen Sweater Sacks",
            "description": "Demo inventory linked to Goonj Mayur Vihar dropping centre.",
            "item_type": "JACKET",
            "quantity": 36,
            "reserved": 0,
            "collected": 0,
            "unit": "SETS",
            "warmth_rating": 8,
        },
        {
            "key": "don_gurugram_blankets",
            "hub": "hub_goonj_gurugram",
            "owner": coord_id,
            "title": "Gurugram Thermal Blanket Lot",
            "description": "Demo inventory linked to Goonj Sector 49 collection point.",
            "item_type": "BLANKET",
            "quantity": 32,
            "reserved": 0,
            "collected": 0,
            "unit": "BLANKETS",
            "warmth_rating": 9,
        },
        {
            "key": "don_chandigarh_heavy",
            "hub": "hub_chandigarh_pilot",
            "owner": coord_id,
            "title": "Chandigarh Cold-Wave Double Blankets",
            "description": "Demo emergency winter reserve for ISBT Sector 43 cold-wave alert.",
            "item_type": "BLANKET",
            "quantity": 48,
            "reserved": 0,
            "collected": 0,
            "unit": "BLANKETS",
            "warmth_rating": 10,
        },
        {
            "key": "don_shimla_thermal",
            "hub": "hub_shimla_pilot",
            "owner": coord_id,
            "title": "Shimla Sub-Zero Thermal Quilts",
            "description": "Demo heavy-duty thermal blankets staged for mountain shelters.",
            "item_type": "BLANKET",
            "quantity": 40,
            "reserved": 0,
            "collected": 0,
            "unit": "BLANKETS",
            "warmth_rating": 10,
        },
        {
            "key": "don_lucknow_pool",
            "hub": "hub_lucknow_pilot",
            "owner": coord_id,
            "title": "Lucknow Nagar Relief Blankets",
            "description": "Demo regional blanket reserve serving Tedhi Pulia shelter.",
            "item_type": "BLANKET",
            "quantity": 38,
            "reserved": 0,
            "collected": 0,
            "unit": "BLANKETS",
            "warmth_rating": 9,
        },
        {
            "key": "don_patna_pool",
            "hub": "hub_goonj_patna",
            "owner": coord_id,
            "title": "Patna Ashiyana Winter Packs",
            "description": "Demo inventory linked to Goonj Patna office.",
            "item_type": "BLANKET",
            "quantity": 34,
            "reserved": 0,
            "collected": 0,
            "unit": "BLANKETS",
            "warmth_rating": 8,
        },
        {
            "key": "don_kolkata_pool",
            "hub": "hub_goonj_kolkata",
            "owner": coord_id,
            "title": "Kolkata Topsia Light Winter Blankets",
            "description": "Demo inventory linked to Goonj Kolkata Center of Circularity.",
            "item_type": "BLANKET",
            "quantity": 30,
            "reserved": 0,
            "collected": 0,
            "unit": "BLANKETS",
            "warmth_rating": 7,
        },
        {
            "key": "don_indore_pool",
            "hub": "hub_goonj_indore",
            "owner": coord_id,
            "title": "Indore Winter Jacket & Shawl Bales",
            "description": "Demo inventory linked to Goonj Indore drop-off centre.",
            "item_type": "JACKET",
            "quantity": 28,
            "reserved": 0,
            "collected": 0,
            "unit": "JACKETS",
            "warmth_rating": 8,
        },
        {
            "key": "don_bengaluru_south",
            "hub": "hub_goonj_bengaluru",
            "owner": coord_id,
            "title": "Bengaluru Inter-City Warmth Reserve",
            "description": "Demo inventory staged at Goonj Kudlu Gate for rail/cargo transfer.",
            "item_type": "BLANKET",
            "quantity": 40,
            "reserved": 0,
            "collected": 0,
            "unit": "BLANKETS",
            "warmth_rating": 7,
        },
    ]

    don_records: dict[str, dict[str, Any]] = {}
    for spec in donation_specs:
        hub = hub_by_key[spec["hub"]]
        org_id = org_ids[spec["hub"]]
        don_id = det_id(f"donation:{spec['key']}")
        qty = int(spec["quantity"])
        reserved = int(spec["reserved"])
        collected = int(spec["collected"])
        available = qty - reserved
        city = hub["city"]
        rec = {
            "PK": f"ORG#{org_id}",
            "SK": f"DONATION#{don_id}",
            "GSI1PK": f"DONATION#{don_id}",
            "GSI1SK": "METADATA",
            "GSI2PK": "DONATION_POOL",
            "GSI2SK": f"AVAILABLE#{city.lower()}#{don_id}",
            "donation_id": don_id,
            "organization_id": org_id,
            "created_by": spec["owner"],
            "donor_id": spec["owner"],
            "title": spec["title"],
            "description": spec["description"],
            "category": "CLOTHING",
            "item_type": spec["item_type"],
            "quantity": qty,
            "committed_quantity": qty,
            "collected_quantity": collected,
            "remaining_quantity": available,
            "available_quantity": available,
            "reserved_quantity": reserved,
            "unit": spec["unit"],
            "pickup_city": city,
            "pickup_state": hub["state"],
            "pickup_instructions": hub["pickup_instructions"],
            "lat": hub["lat"],
            "lng": hub["lng"],
            "warmth_rating": spec["warmth_rating"],
            "version": 1,
            "status": "AVAILABLE",
            "created_at": t_minus_2h,
            "updated_at": now,
        }
        don_records[spec["key"]] = rec
        donation_table_items.append(rec)

    # 6. Trackable Parcels & Nearby Pickup Offers (geohash-indexed).
    parcel_specs = [
        ("parcel_cp_jackets", "don_cp_jackets_nikhil", "JACKET", 6, "L"),
        ("parcel_cp_shawls", "don_cp_shawls_sneha", "BLANKET", 5, "STANDARD"),
        ("parcel_karkardooma_1", "don_karkardooma_quilts", "BLANKET", 10, "DOUBLE"),
        ("parcel_mayurvihar_1", "don_mayurvihar_kids", "JACKET", 8, "KIDS-M"),
    ]
    parcel_ids: dict[str, str] = {}
    for pkey, dkey, item_type, committed, size in parcel_specs:
        don = don_records[dkey]
        pid = det_id(f"parcel:{pkey}")
        parcel_ids[pkey] = pid
        token_seed = f"blanket-run-demo-qr-{pkey}"
        qr_token_hash = sha256_hex(token_seed)
        donation_table_items.append(
            {
                "PK": f"DONATION#{don['donation_id']}",
                "SK": f"PARCEL#{pid}",
                "GSI1PK": f"QR#{qr_token_hash}",
                "GSI1SK": f"PARCEL#{pid}",
                "GSI2PK": f"PARCEL#{pid}",
                "GSI2SK": "METADATA",
                "parcel_id": pid,
                "donation_id": don["donation_id"],
                "donor_id": don["donor_id"],
                "item_type": item_type,
                "size": size,
                "committed_quantity": committed,
                "status": "CREATED",
                "qr_token_hash": qr_token_hash,
                "created_at": t_minus_90m,
                "updated_at": now,
            }
        )

    offer_specs = [
        ("offer_cp", "don_cp_jackets_nikhil", ["parcel_cp_jackets"], 28.6315, 77.2167),
        ("offer_karkardooma", "don_karkardooma_quilts", ["parcel_karkardooma_1"], 28.6512, 77.2983),
        ("offer_mayurvihar", "don_mayurvihar_kids", ["parcel_mayurvihar_1"], 28.6132, 77.3027),
    ]
    for okey, dkey, pkeys, lat, lng in offer_specs:
        don = don_records[dkey]
        oid = det_id(f"offer:{okey}")
        donation_table_items.append(
            {
                "PK": f"DONATION#{don['donation_id']}",
                "SK": f"OFFER#{oid}",
                "GSI1PK": f"OFFER#{oid}",
                "GSI1SK": "METADATA",
                "GSI2PK": f"GEO#{geohash(lat, lng)}",
                "GSI2SK": f"OFFER#{oid}",
                "offer_id": oid,
                "donation_id": don["donation_id"],
                "donor_id": don["donor_id"],
                "parcel_ids": [parcel_ids[p] for p in pkeys],
                "latitude": lat,
                "longitude": lng,
                "radius_meters": 5000,
                "status": "OPEN",
                "created_at": t_minus_45m,
                "updated_at": now,
            }
        )

    # 7. Active Dispatch Runs (multi-volunteer campaign group + REROUTE_NEEDED + DELIVERED).
    camp_don = don_records["don_cp_campaign"]
    need_delhi_gate = need_records["shl_delhi_gate"]
    need_kudsia = need_records["shl_kudsia_isbt"]
    need_nigam = need_records["shl_nigam_bodh"]

    def make_run(
        label: str,
        *,
        volunteer_id: str,
        need: dict[str, Any],
        vehicle: str,
        qty: int,
        status: str,
        created_at: str,
        surplus: int = 0,
        suggested_need_id: str | None = None,
        shared_lat: float | None = None,
        shared_lng: float | None = None,
        delivered_at: str | None = None,
    ) -> dict[str, Any]:
        run_id = det_id(f"run:{label}")
        dist = haversine_km(
            camp_don["lat"], camp_don["lng"], need["lat"], need["lng"]
        )
        item: dict[str, Any] = {
            "PK": f"RUN#{run_id}",
            "SK": "METADATA",
            "GSI1PK": f"VOLUNTEER#{volunteer_id}",
            "GSI1SK": f"{created_at}#{run_id}",
            "GSI2PK": f"SHELTER_NEED#{need['need_id']}",
            "GSI2SK": f"{status}#{run_id}",
            "run_id": run_id,
            "donation_id": camp_don["donation_id"],
            "donation_org_id": camp_don["organization_id"],
            "shelter_need_id": need["need_id"],
            "shelter_org_id": need["organization_id"],
            "shelter_name": need["shelter_name"],
            "volunteer_id": volunteer_id,
            "vehicle_type": vehicle,
            "claimed_quantity": qty,
            "collected_quantity": qty,
            "delivered_quantity": qty if delivered_at else None,
            "surplus_quantity": surplus,
            "suggested_reroute_need_id": suggested_need_id,
            "status": status,
            "pickup_otp_hash": sha256_hex(f"otp-{label}"),
            "delivery_pin_hash": sha256_hex(f"pin-{label}"),
            "proof_object_keys": [],
            "distance_km": dist,
            "version": 2 if status != "CLAIMED" else 1,
            "created_at": created_at,
            "updated_at": now,
        }
        if shared_lat is not None and shared_lng is not None:
            item["shared_location"] = {
                "latitude": shared_lat,
                "longitude": shared_lng,
                "updated_at": now,
            }
        if delivered_at:
            item["delivered_at"] = delivered_at
            item["received_by"] = coord_id
        return item

    runs = [
        make_run(
            "campaign-abhishek",
            volunteer_id=abhishek_id,
            need=need_delhi_gate,
            vehicle="AUTO",
            qty=10,
            status="IN_TRANSIT",
            created_at=t_minus_45m,
            shared_lat=28.6348,
            shared_lng=77.2292,
        ),
        make_run(
            "campaign-nikhil",
            volunteer_id=nikhil_id,
            need=need_delhi_gate,
            vehicle="HATCHBACK",
            qty=12,
            status="IN_TRANSIT",
            created_at=t_minus_45m,
            shared_lat=28.6276,
            shared_lng=77.2345,
        ),
        make_run(
            "campaign-sneha",
            volunteer_id=sneha_id,
            need=need_delhi_gate,
            vehicle="SCOOTER",
            qty=5,
            status="IN_TRANSIT",
            created_at=t_minus_20m,
            shared_lat=28.6402,
            shared_lng=77.2385,
        ),
        make_run(
            "reroute-abhishek",
            volunteer_id=abhishek_id,
            need=need_kudsia,
            vehicle="AUTO",
            qty=8,
            status="REROUTE_NEEDED",
            created_at=t_minus_20m,
            surplus=4,
            suggested_need_id=need_records["shl_nigam_bodh"]["need_id"],
            shared_lat=28.6552,
            shared_lng=77.2288,
        ),
        make_run(
            "delivered-arjun",
            volunteer_id=arjun_id,
            need=need_nigam,
            vehicle="VAN",
            qty=15,
            status="DELIVERED",
            created_at=t_minus_2h,
            delivered_at=t_minus_5m,
        ),
    ]
    donation_table_items.extend(runs)

    # 8. Dispatch Telemetry Events.
    def make_event(
        label: str, run: dict[str, Any], event_type: str, actor: str, detail: str, ts: str
    ) -> dict[str, Any]:
        eid = det_id(f"event:{label}")
        return {
            "PK": f"RUN#{run['run_id']}",
            "SK": f"EVENT#{ts}#{eid}",
            "GSI2PK": "DISPATCH_EVENT",
            "GSI2SK": f"{ts}#{eid}",
            "event_id": eid,
            "run_id": run["run_id"],
            "event_type": event_type,
            "actor_id": actor,
            "detail": detail,
            "created_at": ts,
        }

    events = [
        make_event(
            "ev-delivered-claim",
            runs[4],
            "CLAIM_COMMITTED",
            arjun_id,
            "Claimed 15 woollen blankets from CP Pilot Hub for Nigam Bodh Ghat Night Shelter.",
            t_minus_2h,
        ),
        make_event(
            "ev-delivered-done",
            runs[4],
            "DELIVERY_VERIFIED",
            coord_id,
            "Delivered 15 woollen blankets to Nigam Bodh Ghat Night Shelter (demo record).",
            t_minus_5m,
        ),
        make_event(
            "ev-camp-1",
            runs[0],
            "CLAIM_COMMITTED",
            abhishek_id,
            "Claimed 10 blankets (AUTO) for Delhi Gate Night Shelter campaign.",
            t_minus_45m,
        ),
        make_event(
            "ev-camp-2",
            runs[1],
            "PICKUP_VERIFIED",
            nikhil_id,
            "Verified pickup of 12 blankets (HATCHBACK) for Delhi Gate Night Shelter.",
            t_minus_20m,
        ),
        make_event(
            "ev-reroute",
            runs[3],
            "MIDROUTE_ALERT",
            coord_id,
            "4 surplus blankets flagged at Kudsia Ghat ISBT; reroute suggested to Nigam Bodh Ghat.",
            t_minus_5m,
        ),
    ]
    donation_table_items.extend(events)

    ddb.batch_put(t_donations, donation_table_items)

    # 9. Published Missions & Participations (populates /missions & /dashboard impact card).
    starts_open = (now_dt + timedelta(hours=1)).isoformat()
    ends_open = (now_dt + timedelta(days=10)).isoformat()
    mission_specs = [
        (
            "mis_delhi_night",
            "hub_cp_pilot",
            "Delhi Winter Night Blanket Drive",
            "Evening blanket distribution covering Delhi Gate, ISBT, and Yamuna Pushta shelters.",
            "CLOTHING_DISTRIBUTION",
            "Delhi",
            "Delhi",
            "Rajiv Chowk Gate 2 staging area",
            "don_cp_campaign",
            25,
            3,
        ),
        (
            "mis_chandigarh_coldwave",
            "hub_chandigarh_pilot",
            "Chandigarh Cold-Wave Emergency Run",
            "Priority quilt transfer to ISBT Sector 43 Raen Basera during overnight lows.",
            "SHELTER_SUPPORT",
            "Chandigarh",
            "Chandigarh",
            "Sector 17 staging point",
            "don_chandigarh_heavy",
            15,
            1,
        ),
        (
            "mis_gurugram_jackets",
            "hub_goonj_gurugram",
            "Gurugram Station Warmth Patrol",
            "Distributing thermal blankets near Gurugram Railway Station shelter.",
            "SHELTER_SUPPORT",
            "Gurugram",
            "Haryana",
            "Sector 49 drop-off hub",
            "don_gurugram_blankets",
            12,
            0,
        ),
        (
            "mis_lucknow_drive",
            "hub_lucknow_pilot",
            "Lucknow Tedhi Pulia Evening Drop",
            "Evening handover of winter blankets to municipal night shelter coordinators.",
            "CLOTHING_DISTRIBUTION",
            "Lucknow",
            "Uttar Pradesh",
            "Hazratganj collection desk",
            "don_lucknow_pool",
            18,
            0,
        ),
    ]

    mission_items: list[dict[str, Any]] = []
    mission_ids: dict[str, str] = {}
    for mkey, hkey, title, desc, cat, city, state, loc_desc, dkey, cap, pcount in mission_specs:
        mid = det_id(f"mission:{mkey}")
        org_id = org_ids[hkey]
        mission_ids[mkey] = mid
        mission_items.append(
            {
                "PK": f"ORG#{org_id}",
                "SK": f"MISSION#{mid}",
                "GSI1PK": f"MISSION#{mid}",
                "GSI1SK": "METADATA",
                "GSI2PK": "STATUS#OPEN",
                "GSI2SK": f"{city.lower()}#{state.lower()}#{cat.lower()}#{starts_open}#{mid}",
                "mission_id": mid,
                "organization_id": org_id,
                "created_by": coord_id,
                "donation_id": don_records[dkey]["donation_id"],
                "title": title,
                "description": desc,
                "category": cat,
                "location_city": city,
                "location_state": state,
                "location_description": loc_desc,
                "starts_at": starts_open,
                "ends_at": ends_open,
                "capacity": cap,
                "participant_count": pcount,
                "status": "OPEN",
                "requirements": ["Carry photo ID", "Verify OTP/PIN at handover"],
                "estimated_xp": 150,
                "created_at": t_minus_2h,
                "updated_at": now,
            }
        )
    ddb.batch_put(t_missions, mission_items)

    part_items: list[dict[str, Any]] = []
    for uid in {abhishek_id, nikhil_id, sneha_id}:
        for mkey, hkey, pstatus in [
            ("mis_delhi_night", "hub_cp_pilot", "IN_PROGRESS"),
            ("mis_chandigarh_coldwave", "hub_chandigarh_pilot", "COMPLETED"),
        ]:
            mid = mission_ids[mkey]
            pid = det_id(f"participation:{mkey}:{uid}")
            item: dict[str, Any] = {
                "PK": f"MISSION#{mid}",
                "SK": f"USER#{uid}",
                "GSI1PK": f"USER#{uid}",
                "GSI1SK": f"MISSION#{mid}",
                "participation_id": pid,
                "mission_id": mid,
                "user_id": uid,
                "organization_id": org_ids[hkey],
                "status": pstatus,
                "joined_at": t_minus_90m,
                "updated_at": now,
            }
            if pstatus == "COMPLETED":
                item["completed_at"] = t_minus_5m
            part_items.append(item)
    ddb.batch_put(t_parts, part_items)

    print("=== SEED SUMMARY ===")
    print(f"Users updated/seeded: {len(user_updates)} items (team managers upgraded: {len(team_users)})")
    print(f"Organizations seeded: {len(hubs)} hubs + {len(shelters)} shelters = {len(hubs) + len(shelters)}")
    print(f"Memberships seeded: {len(member_items)}")
    print(f"Shelter needs seeded: {len(shelters)} (severity={severity_counts})")
    print(f"Donations seeded: {len(donation_specs)}")
    print(f"Parcels seeded: {len(parcel_specs)}, Nearby offers seeded: {len(offer_specs)}")
    print(f"Dispatch runs seeded: {len(runs)}, Telemetry events seeded: {len(events)}")
    print(f"Missions seeded: {len(mission_specs)}, Participations seeded: {len(part_items)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
