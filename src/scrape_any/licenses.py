"""New-business leads from city business-licence open data (Socrata portals).

Cities publish every new business licence as open data, usually within days. That list is the
earliest public signal that a business exists, often before it has a website or a Google listing.
This module reads those feeds through the public Socrata API (no key, legal open data), normalises
every city's columns into one lead shape, and can then look each business up on Google Maps to
add phone, website and rating and flag the ones with no website.

Presets were verified live on 2026-11-29 (newest rows dated 2026-11-20 to 2026-11-29). Any other
Socrata portal works with ``source="domain/dataset-id"`` plus ``date_field``.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode


@dataclass(frozen=True)
class Source:
    key: str
    label: str
    domain: str
    dataset: str
    date_field: str
    date_format: str = "iso"  # iso | yyyymmdd (text column)
    where: str = ""  # extra SoQL filter, e.g. only new applications
    type_fields: tuple[str, ...] = ()  # columns searched by --license-type
    city: str = ""
    state: str = ""
    country: str = "US"
    note: str = ""

    @property
    def url(self) -> str:
        return f"https://{self.domain}/d/{self.dataset}"


SOURCES: dict[str, Source] = {
    s.key: s
    for s in (
        Source(
            "chicago",
            "Chicago, IL",
            "data.cityofchicago.org",
            "r5kz-chrr",
            "license_start_date",
            where="application_type='ISSUE'",
            type_fields=("business_activity", "license_description"),
            city="Chicago",
            state="IL",
            note="new licences only (application_type ISSUE); ~15 a day",
        ),
        Source(
            "nyc",
            "New York City, NY",
            "data.cityofnewyork.us",
            "w7w3-xahh",
            "license_creation_date",
            type_fields=("business_category", "license_type"),
            city="New York",
            state="NY",
            note="DCWP licences (stores, home improvement, tobacco, garages…); includes phone; feed lags ~1 week, use --since 14d",
        ),
        Source(
            "los-angeles",
            "Los Angeles, CA",
            "data.lacity.org",
            "6rrh-rzua",
            "location_start_date",
            type_fields=("primary_naics_description",),
            city="Los Angeles",
            state="CA",
            note="active business tax registrations; location start date",
        ),
        Source(
            "san-francisco",
            "San Francisco, CA",
            "data.sf.gov",
            "g8m3-pdis",
            "location_start_date",
            where="upper(city) = 'SAN FRANCISCO' AND location_end_date IS NULL",
            type_fields=("lic_code_description", "lic_code_descriptions_list"),
            city="San Francisco",
            state="CA",
            note="registered business locations, open and inside the city",
        ),
        Source(
            "seattle",
            "Seattle, WA",
            "cos-data.seattle.gov",
            "wnbq-64tb",
            "license_start_date",
            "yyyymmdd",
            type_fields=("naics_description",),
            city="Seattle",
            state="WA",
            note="business licence tax certificates; includes phone",
        ),
        Source(
            "new-orleans",
            "New Orleans, LA",
            "data.nola.gov",
            "hjcd-grvu",
            "businessstartdate",
            type_fields=("businesstype",),
            city="New Orleans",
            state="LA",
            note="includes phone",
        ),
        Source(
            "norfolk",
            "Norfolk, VA",
            "data.norfolk.gov",
            "dpi6-sct5",
            "business_opened_date",
            type_fields=("naics",),
            city="Norfolk",
            state="VA",
        ),
        Source(
            "everett",
            "Everett, WA",
            "data.everettwa.gov",
            "qvfa-2v26",
            "issuedate",
            type_fields=("naics",),
            city="Everett",
            state="WA",
        ),
        Source(
            "calgary",
            "Calgary, AB (Canada)",
            "data.calgary.ca",
            "vdjc-pybd",
            "first_iss_dt",
            type_fields=("licencetypes",),
            city="Calgary",
            state="AB",
            country="CA",
        ),
        Source(
            "edmonton",
            "Edmonton, AB (Canada)",
            "data.edmonton.ca",
            "qhi4-bdpu",
            "originalissuedate",
            type_fields=("business_licence_category", "licencetype"),
            city="Edmonton",
            state="AB",
            country="CA",
        ),
    )
}

# Column names seen across portals, in order of preference.
NAME = (
    "doing_business_as_name",
    "dba_name",
    "dba_trade_name",
    "trade_name",
    "tradename",
    "trading_as_name",
    "primarydba",
    "businessname",
    "business_name",
    "legal_name",
    "business_legal_name",
    "legalentityname",
)
LEGAL = (
    "legal_name",
    "business_legal_name",
    "legalentityname",
    "ownership_name",
    "business_name",
    "ownername",
    "primary_owner",
)
CATEGORY = (
    "lic_code_descriptions_list",
    "business_activity",
    "license_description",
    "business_category",
    "license_type",
    "primary_naics_description",
    "naics_description",
    "lic_code_description",
    "businesstype",
    "licencetypes",
    "business_licence_category",
    "licencetype",
    "category",
    "license",
    "naics",
)
ADDRESS = (
    "address",
    "full_business_address",
    "street_address",
    "location_address",
    "business_address",
    "locaddress",
    "busaddress",
    "address_1",
)
CITY = ("city", "address_city", "loccity")
STATE = ("state", "address_state", "locstate")
ZIP = ("zip_code", "zip", "address_zip", "business_zip", "loczip")
PHONE = ("business_phone", "contact_phone", "phonenumber", "phone")
LICENSE_ID = (
    "license_number",
    "license_nbr",
    "license_id",
    "businesslicensenumber",
    "certificate_number",
    "getbusid",
    "registration",
    "location_account",
    "externalid",
    "business_number",
    "license",
)
POINTS = (
    "location",
    "location_1",
    "point",
    "geocoded_column",
    "geocoded_point",
    "geometry_point",
    "geocoded_location",
)


def _first(row: dict, names) -> str:
    for n in names:
        v = row.get(n)
        if v not in (None, "") and not isinstance(v, (dict, list)):
            return re.sub(r"\s+", " ", str(v)).strip()
    return ""


def _real(lat: float, lng: float) -> tuple[float | None, float | None]:
    # Feeds use 0,0 for "not geocoded"; that point is in the Atlantic, so treat it as missing.
    return (None, None) if abs(lat) < 0.01 and abs(lng) < 0.01 else (lat, lng)


def _coords(row: dict) -> tuple[float | None, float | None]:
    try:
        if row.get("latitude") and row.get("longitude"):
            return _real(float(row["latitude"]), float(row["longitude"]))
        for k in POINTS:
            p = row.get(k)
            if isinstance(p, dict):
                if p.get("latitude") and p.get("longitude"):
                    return _real(float(p["latitude"]), float(p["longitude"]))
                c = p.get("coordinates")
                if isinstance(c, list) and len(c) == 2:
                    return _real(float(c[1]), float(c[0]))  # GeoJSON is [lng, lat]
    except (TypeError, ValueError):
        pass
    return None, None


def _phone(v: str) -> str:
    digits = re.sub(r"\D", "", v or "")
    if len(digits) == 10:
        return f"+1 {digits[:3]}-{digits[3:6]}-{digits[6:]}"
    if len(digits) == 11 and digits.startswith("1"):
        return f"+1 {digits[1:4]}-{digits[4:7]}-{digits[7:]}"
    return (v or "").strip()


def _date(v: str) -> str:
    v = (v or "").strip()
    if re.fullmatch(r"\d{8}", v):
        return f"{v[:4]}-{v[4:6]}-{v[6:]}"
    return v[:10]


def normalize(row: dict, src: Source) -> dict:
    """One raw open-data row -> one lead row with the same fields for every city."""
    address = _first(row, ADDRESS)
    if not address and row.get("address_building"):  # NYC splits the street address
        address = " ".join(x for x in (row.get("address_building"), row.get("address_street_name")) if x)
    lat, lng = _coords(row)
    name = _first(row, NAME)
    return {
        "name": name.title() if name.isupper() else name,
        "legal_name": _first(row, LEGAL),
        "category": _first(row, CATEGORY),
        "address": address.title() if address.isupper() else address,
        "city": (_first(row, CITY) or src.city).title(),
        "state": (_first(row, STATE) or src.state).upper(),
        "zip": _first(row, ZIP)[:10],
        "country": src.country,
        "phone": _phone(_first(row, PHONE)),
        "start_date": _date(_first(row, (src.date_field,))),
        "license_id": _first(row, LICENSE_ID),
        "latitude": lat,
        "longitude": lng,
        "source": src.key,
        "dataset_url": src.url,
    }


def parse_since(since: str | None, now: datetime | None = None) -> datetime:
    """'7d', '2w', '1m', '24h' or a date '2026-11-01' -> a UTC datetime."""
    now = now or datetime.now(UTC)
    s = (since or "7d").strip().lower()
    m = re.fullmatch(r"(\d+)\s*([hdwm])", s)
    if m:
        n, unit = int(m.group(1)), m.group(2)
        hours = {"h": 1, "d": 24, "w": 24 * 7, "m": 24 * 30}[unit] * n
        return now - timedelta(hours=hours)
    try:
        return datetime.strptime(s[:10], "%Y-%m-%d").replace(tzinfo=UTC)
    except ValueError as e:
        raise ValueError(f"bad --since {since!r}: use 7d, 2w, 1m, 24h or YYYY-MM-DD") from e


def _soql_date(dt: datetime, fmt: str) -> str:
    return dt.strftime("%Y%m%d") if fmt == "yyyymmdd" else dt.strftime("%Y-%m-%dT%H:%M:%S")


def build_query(
    src: Source, since: datetime, until: datetime, types: list[str], limit: int, offset: int
) -> str:
    f = src.date_field
    where = [
        f"{f} IS NOT NULL",
        f"{f} >= '{_soql_date(since, src.date_format)}'",
        f"{f} <= '{_soql_date(until, src.date_format)}'",
    ]  # feeds contain future-dated typos
    if src.where:
        where.append(f"({src.where})")
    if types:
        cols = src.type_fields or ()
        if cols:
            ors = [f"upper({c}) like '%{t.upper().replace(chr(39), '')}%'" for c in cols for t in types]
            where.append("(" + " OR ".join(ors) + ")")
    params = {"$where": " AND ".join(where), "$order": f"{f} DESC", "$limit": limit, "$offset": offset}
    return f"https://{src.domain}/resource/{src.dataset}.json?" + urlencode(params)


def resolve(name: str, date_field: str | None = None, date_format: str = "iso") -> Source:
    """A preset key ('chicago') or a custom 'domain/dataset-id' (needs date_field)."""
    key = name.strip().lower()
    if key in SOURCES:
        return SOURCES[key]
    m = re.fullmatch(
        r"(?:https?://)?([a-z0-9.-]+\.[a-z]{2,})/(?:resource/|d/)?([a-z0-9]{4}-[a-z0-9]{4})(?:\.json)?/?", key
    )
    if not m:
        raise ValueError(
            f"unknown licence source {name!r}. Presets: {', '.join(SOURCES)}; "
            "or give a Socrata 'domain/dataset-id' with --date-field"
        )
    if not date_field:
        raise ValueError(
            f"custom source {name!r} needs --date-field (the column with the licence/start date)"
        )
    return Source(
        key=m.group(2),
        label=m.group(1),
        domain=m.group(1),
        dataset=m.group(2),
        date_field=date_field,
        date_format=date_format,
        type_fields=CATEGORY,
    )


def fetch(
    get,
    src: Source,
    since: datetime,
    types: list[str] | None = None,
    limit: int = 5000,
    page_size: int = 1000,
    until: datetime | None = None,
) -> list[dict]:
    """Every new licence since ``since`` (newest first), normalised. ``get(url)`` returns a response."""
    until = until or datetime.now(UTC)
    types = [t for t in (types or []) if t.strip()]
    out: list[dict] = []
    offset = 0
    while len(out) < limit:
        url = build_query(src, since, until, types, min(page_size, limit - len(out)), offset)
        r = get(url)
        status = getattr(r, "status", 0)
        body = r.body.decode("utf-8", "replace") if isinstance(r.body, bytes) else str(r.body)
        if status != 200:
            raise RuntimeError(f"{src.domain} answered HTTP {status}: {body[:200]}")
        rows = json.loads(body)
        if not isinstance(rows, list):
            raise RuntimeError(f"{src.domain} returned an error: {str(rows)[:200]}")
        out += [normalize(x, src) for x in rows]
        if len(rows) < page_size:
            break
        offset += len(rows)
    return out[:limit]


UNIT_RE = re.compile(
    r"(\s+(\d+(st|nd|rd|th)|bsmt|basement|fl\s*\d*|floor\s*\d*|(ste|suite|unit|apt|rm|room)\.?\s*#?\s*[\w-]+|#\s*[\w-]+|\d{1,4}))+\s*$",
    re.I,
)


def street_only(address: str) -> str:
    """Drop trailing floor/unit parts ('2852 W Devon Ave 1St' -> '2852 W Devon Ave') for Maps searches."""
    out = UNIT_RE.sub("", address or "").strip(" ,")
    return out if re.search(r"[a-z]", out, re.I) else (address or "")


# -- matching a licence to a Google Maps place
STOP = {"llc", "inc", "co", "corp", "corporation", "ltd", "the", "and", "&", "company", "of", "dba", "l.l.c."}


def _tokens(s: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", (s or "").lower()) if t not in STOP and len(t) > 1}


def name_match(a: str, b: str) -> float:
    """Share of the licence name's words found in the Maps name (0..1)."""
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 0.0
    return round(len(ta & tb) / len(ta), 2)


def street_number(address: str) -> str:
    m = re.match(r"\s*(\d+[a-z]?)\b", address or "", re.I)
    return m.group(1).lower() if m else ""


def same_location(licence_address: str, place_address: str) -> bool | None:
    """True/False when both addresses have a street number to compare, None when one is missing."""
    num = street_number(licence_address)
    if not num or not place_address:
        return None
    return bool(re.search(rf"(^|[\s,#]){re.escape(num)}\b", place_address.lower()))


def presets_table() -> str:
    rows = [f"  {s.key:<14} {s.label:<24} {s.domain}/{s.dataset}  {s.note}" for s in SOURCES.values()]
    return "Business-licence sources (verified 2026-11-29):\n" + "\n".join(rows)
