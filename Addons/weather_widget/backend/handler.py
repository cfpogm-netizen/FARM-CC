"""Backend handler for addon weather_widget."""
from __future__ import annotations

import json
import urllib.request
from datetime import datetime, timezone
from typing import Any

_DEFAULT_CITY = "Alger"
_DEFAULT_LAT = 36.7538
_DEFAULT_LON = 3.0588

_WMO_LABELS = {
    0: ("Ciel dégagé", "سماء صافية"),
    1: ("Peu nuageux", "غائم جزئياً"),
    2: ("Partiellement nuageux", "غائم جزئياً"),
    3: ("Couvert", "غائم"),
    45: ("Brouillard", "ضباب"),
    48: ("Brouillard givrant", "ضباب متجمد"),
    51: ("Bruine légère", "رذاذ خفيف"),
    61: ("Pluie faible", "أمطار خفيفة"),
    63: ("Pluie modérée", "أمطار متوسطة"),
    65: ("Forte pluie", "أمطار غزيرة"),
    80: ("Averses", "زخات مطر"),
    95: ("Orage", "عاصفة رعدية"),
}


def _ensure_tables(sdk) -> None:
    sdk.db.executescript(
        "CREATE TABLE IF NOT EXISTS weather_prefs ("
        "  id INTEGER PRIMARY KEY CHECK (id = 1),"
        "  city TEXT NOT NULL,"
        "  lat REAL NOT NULL,"
        "  lon REAL NOT NULL"
        ");"
        "CREATE TABLE IF NOT EXISTS weather_cache ("
        "  id INTEGER PRIMARY KEY CHECK (id = 1),"
        "  city TEXT NOT NULL,"
        "  temp_c REAL NOT NULL,"
        "  humidity REAL NOT NULL,"
        "  wind_kmh REAL NOT NULL,"
        "  weather_code INTEGER NOT NULL,"
        "  source TEXT NOT NULL,"
        "  fetched_at TEXT NOT NULL"
        ");"
    )
    rows = sdk.db.query("SELECT city, lat, lon FROM weather_prefs WHERE id = 1")
    if not rows:
        sdk.db.execute(
            "INSERT OR REPLACE INTO weather_prefs(id, city, lat, lon) VALUES(1, ?, ?, ?)",
            (_DEFAULT_CITY, _DEFAULT_LAT, _DEFAULT_LON),
        )


def _compute_thi(temp_c: float, humidity: float) -> tuple[float, str, str]:
    thi = round(0.8 * temp_c + (humidity / 100.0) * (temp_c - 14.4) + 46.4, 1)
    if thi < 68.0:
        return thi, "Confort optimal", "راحة مثالية"
    if thi < 72.0:
        return thi, "Vigilance légère", "مراقبة خفيفة"
    if thi < 79.0:
        return thi, "Stress thermique modéré", "إجهاد حراري متوسط"
    return thi, "Alerte chaleur", "إنذار حرارة مرتفعة"


def _fetch_open_meteo(lat: float, lon: float) -> dict[str, Any] | None:
    url = (
        f"https://api.open-meteo.com/v1/forecast?latitude={lat:.4f}&longitude={lon:.4f}"
        "&current=temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code&timezone=auto"
    )
    req = urllib.request.Request(url, headers={"User-Agent": "AnimalsFarm-WeatherWidget/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=2.5) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        cur = data.get("current") or {}
        if "temperature_2m" not in cur:
            return None
        return {
            "temp_c": float(cur.get("temperature_2m") or 0.0),
            "humidity": float(cur.get("relative_humidity_2m") or 0.0),
            "wind_kmh": float(cur.get("wind_speed_10m") or 0.0),
            "weather_code": int(cur.get("weather_code") or 0),
        }
    except Exception:
        return None


def _get_summary(sdk, force_refresh: bool = False) -> dict[str, Any]:
    _ensure_tables(sdk)
    pref = sdk.db.query("SELECT city, lat, lon FROM weather_prefs WHERE id = 1")[0]
    city = str(pref["city"] or _DEFAULT_CITY)
    lat = float(pref["lat"])
    lon = float(pref["lon"])

    cached_rows = sdk.db.query("SELECT * FROM weather_cache WHERE id = 1")
    cached = cached_rows[0] if cached_rows else None
    stale = True
    if cached and not force_refresh and cached.get("city") == city:
        try:
            prev = datetime.fromisoformat(str(cached["fetched_at"]))
            age_s = (datetime.now(timezone.utc) - prev).total_seconds()
            stale = age_s > 900
        except Exception:
            stale = True

    live = _fetch_open_meteo(lat, lon) if (stale and "read_network" in sdk.permissions) else None
    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")

    if live:
        row = {
            "city": city,
            "temp_c": round(live["temp_c"], 1),
            "humidity": round(live["humidity"]),
            "wind_kmh": round(live["wind_kmh"], 1),
            "weather_code": live["weather_code"],
            "source": "open-meteo",
            "fetched_at": now_iso,
        }
        sdk.db.execute(
            "INSERT OR REPLACE INTO weather_cache(id, city, temp_c, humidity, wind_kmh, weather_code, source, fetched_at) "
            "VALUES(1, ?, ?, ?, ?, ?, ?, ?)",
            (row["city"], row["temp_c"], row["humidity"], row["wind_kmh"],
             row["weather_code"], row["source"], row["fetched_at"]),
        )
    elif cached:
        row = {
            "city": str(cached["city"]),
            "temp_c": round(float(cached["temp_c"]), 1),
            "humidity": round(float(cached["humidity"])),
            "wind_kmh": round(float(cached["wind_kmh"]), 1),
            "weather_code": int(cached["weather_code"]),
            "source": f"{cached['source']} (cache)",
            "fetched_at": str(cached["fetched_at"]),
        }
    else:
        row = {
            "city": city,
            "temp_c": 22.0,
            "humidity": 48,
            "wind_kmh": 11.0,
            "weather_code": 1,
            "source": "estimation_locale",
            "fetched_at": now_iso,
        }

    cond_fr, cond_ar = _WMO_LABELS.get(row["weather_code"], ("Temps variable", "طقس متقلب"))
    thi, thi_fr, thi_ar = _compute_thi(row["temp_c"], row["humidity"])
    return {
        "addon_id": "weather_widget",
        "city": row["city"],
        "lat": lat,
        "lon": lon,
        "temp_c": row["temp_c"],
        "humidity": row["humidity"],
        "wind_kmh": row["wind_kmh"],
        "weather_code": row["weather_code"],
        "condition_fr": cond_fr,
        "condition_ar": cond_ar,
        "thi": thi,
        "thi_label_fr": thi_fr,
        "thi_label_ar": thi_ar,
        "source": row["source"],
        "fetched_at": row["fetched_at"],
    }


def handle(action: str, params: dict, sdk) -> dict:
    act = str(action or "summary").strip()
    p = params if isinstance(params, dict) else {}
    if act == "summary":
        return _get_summary(sdk, force_refresh=bool(p.get("refresh")))
    if act == "refresh":
        return _get_summary(sdk, force_refresh=True)
    if act == "set_location":
        _ensure_tables(sdk)
        city = str(p.get("city") or _DEFAULT_CITY).strip()[:80] or _DEFAULT_CITY
        lat = max(-90.0, min(90.0, float(p.get("lat") if p.get("lat") is not None else _DEFAULT_LAT)))
        lon = max(-180.0, min(180.0, float(p.get("lon") if p.get("lon") is not None else _DEFAULT_LON)))
        sdk.db.execute(
            "INSERT OR REPLACE INTO weather_prefs(id, city, lat, lon) VALUES(1, ?, ?, ?)",
            (city, lat, lon),
        )
        return _get_summary(sdk, force_refresh=True)
    raise ValueError(f"Action inconnue : {act}")
