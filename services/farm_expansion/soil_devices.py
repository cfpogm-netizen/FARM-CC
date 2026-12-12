"""Soil sensor material discovery (Wi-Fi, LoRa, cable), server-side sensor control,
and dynamic Soil page UI element management.
"""
from __future__ import annotations

import configparser
import importlib.util
import ipaddress
import json
import re
import socket
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .soil import ALL_SOIL_METRICS, METRIC_BY_KEY, save_soil_analysis

VALID_SENSOR_PROTOCOLS: tuple[str, ...] = ("wifi", "lora", "cable")
VALID_ELEMENT_TYPES: tuple[str, ...] = ("kpi_card", "trend_chart", "compare_curve", "table", "calc_panel")
VALID_SENSOR_ACTIONS: tuple[str, ...] = (
    "trigger_read",
    "poll",
    "set_interval",
    "set_calibration",
    "enable",
    "disable",
    "test_connection",
    "delete",
)
VALID_ELEMENT_ACTIONS: tuple[str, ...] = ("add", "upsert", "update", "remove", "delete", "toggle", "reorder")

ALL_METRIC_KEYS: tuple[str, ...] = tuple(m["key"] for m in ALL_SOIL_METRICS)
_SAFE_KEY_RE = re.compile(r"[^a-z0-9_-]+")

_LORA_HINTS = ("lora", "sx12", "rak", "heltec", "dragino", "lorawan", "rf95", "ch340", "cp210")
_CABLE_HINTS = ("rs485", "modbus", "ttyusb", "ttyacm", "com", "ftdi", "pl2303", "usb", "serial", "hid")


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _audit_soil(
    db: Any,
    table_name: str,
    row_id: int | str,
    action: str,
    before: Any = None,
    after: Any = None,
    user: str = "system",
) -> None:
    try:
        db.con.execute(
            "INSERT INTO audit_log(table_name, row_id, action, before_json, after_json, user) "
            "VALUES(?,?,?,?,?,?)",
            (
                str(table_name),
                int(row_id) if str(row_id).isdigit() else 0,
                str(action),
                json.dumps(before, ensure_ascii=False, default=str) if before is not None else None,
                json.dumps(after, ensure_ascii=False, default=str) if after is not None else None,
                str(user or "system")[:64],
            ),
        )
        db.con.commit()
    except Exception:  # noqa: BLE001
        pass


def _json_loads_safe(raw: Any, fallback: Any) -> Any:
    if isinstance(raw, type(fallback)):
        return raw
    try:
        parsed = json.loads(str(raw or ""))
        if isinstance(parsed, type(fallback)):
            return parsed
    except Exception:  # noqa: BLE001
        pass
    return fallback


def _normalize_metrics_list(raw: Any) -> list[str]:
    if raw is None:
        return list(ALL_METRIC_KEYS)
    if isinstance(raw, str):
        items = [x.strip() for x in raw.split(",") if x.strip()]
    elif isinstance(raw, (list, tuple)):
        items = [str(x).strip() for x in raw if str(x).strip()]
    else:
        return list(ALL_METRIC_KEYS)

    aliases = {
        "n": "nitrogen_ppm",
        "nitrogen": "nitrogen_ppm",
        "p": "phosphorus_ppm",
        "phosphorus": "phosphorus_ppm",
        "k": "potassium_ppm",
        "potassium": "potassium_ppm",
        "ph": "ph",
        "ec": "ec_ds_m",
        "tds": "ec_ds_m",
        "vwc": "vwc_pct",
        "moisture": "vwc_pct",
        "tension": "matric_potential_kpa",
        "matric_potential": "matric_potential_kpa",
        "temp": "soil_temp_c",
        "temperature": "soil_temp_c",
    }
    out: list[str] = []
    for it in items:
        key = aliases.get(it.lower(), it)
        if key in METRIC_BY_KEY and key not in out:
            out.append(key)
    return out or list(ALL_METRIC_KEYS)


def _is_safe_probe_host(host: str) -> bool:
    h = str(host or "").strip().lower()
    if not h:
        return False
    # Block cloud metadata endpoints explicitly
    if h in {"169.254.169.254", "metadata.google.internal"}:
        return False
    try:
        ip = ipaddress.ip_address(h)
        if ip.is_multicast or ip.is_unspecified:
            return False
        if ip == ipaddress.ip_address("169.254.169.254"):
            return False
    except ValueError:
        pass
    return True


def _validate_sensor_http_url(raw_url: str) -> str:
    u = str(raw_url or "").strip()
    if not u:
        raise ValueError("URL capteur vide.")
    parsed = urlparse(u)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("Schéma d'URL capteur non autorisé (http/https uniquement).")
    if not parsed.hostname or not _is_safe_probe_host(parsed.hostname):
        raise ValueError("Hôte capteur invalide ou bloqué.")
    return u


def _probe_tcp(host: str, port: int, timeout_sec: float = 0.25) -> bool:
    h = str(host or "").strip()
    if not h or not _is_safe_probe_host(h):
        return False
    try:
        p = int(port)
        if p <= 0 or p > 65535:
            return False
    except (TypeError, ValueError):
        return False
    try:
        with socket.create_connection((h, p), timeout=max(0.05, min(1.5, float(timeout_sec)))):
            return True
    except OSError:
        return False


def _probe_http_json(url: str, timeout_sec: float = 0.35) -> dict[str, Any] | None:
    try:
        safe_url = _validate_sensor_http_url(url)
    except ValueError:
        return None
    req = urllib.request.Request(safe_url, headers={"Accept": "application/json"}, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=max(0.1, min(1.5, float(timeout_sec)))) as resp:
            status = getattr(resp, "status", 200)
            if status >= 400:
                return None
            raw = resp.read(65536).decode("utf-8", errors="replace").strip()
            if not raw:
                return {"reachable": True}
            if raw.startswith("{") or raw.startswith("["):
                data = json.loads(raw)
                return data if isinstance(data, dict) else {"readings": data}
            return {"reachable": True, "raw": raw[:300]}
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError):
        return None


def _discover_installed_soil_drivers(addons_root: Path | None = None) -> list[dict[str, Any]]:
    from asstant import ai_harness

    aroot = addons_root or ai_harness.ADDONS_ROOT
    drivers: list[dict[str, Any]] = []
    if not aroot.is_dir():
        return drivers

    for folder in sorted(aroot.iterdir()):
        if not folder.is_dir() or folder.name.startswith(("_", ".")):
            continue
        cfg_file = folder / "config.cfg"
        if not cfg_file.is_file():
            continue
        cp = configparser.ConfigParser()
        try:
            cp.read(cfg_file, encoding="utf-8")
        except Exception:  # noqa: BLE001
            continue
        if "addon" not in cp:
            continue
        sec = cp["addon"]
        aid = folder.name
        cat = str(sec.get("category") or "").strip().lower()
        slot = str(sec.get("slot") or "").strip().lower()
        proto = str(sec.get("protocol") or "").strip().lower()
        desc = str(sec.get("description") or "")
        name = str(sec.get("name") or aid)
        hay = f"{aid} {cat} {slot} {proto} {desc} {name}".lower()
        is_soil_driver = (
            "soil" in hay
            or "sol" in hay
            or "driver" in cat
            or "sensor" in cat
            or proto in VALID_SENSOR_PROTOCOLS
            or "lora" in hay
            or "modbus" in hay
            or "npk" in hay
            or "vwc" in hay
        )
        if not is_soil_driver:
            continue
        detected_proto = proto if proto in VALID_SENSOR_PROTOCOLS else (
            "lora" if "lora" in hay else ("cable" if ("modbus" in hay or "serial" in hay or "rs485" in hay or "cable" in hay) else "wifi")
        )
        metrics_raw = sec.get("supported_metrics") or sec.get("metrics") or ""
        drivers.append({
            "addon_id": aid,
            "name": name,
            "category": cat or "driver",
            "protocol": detected_proto,
            "enabled": str(sec.get("enabled") or "false").strip().lower() in {"1", "true", "yes", "on"},
            "supported_metrics": _normalize_metrics_list(metrics_raw) if metrics_raw else list(ALL_METRIC_KEYS),
            "path": str(folder),
        })
    return drivers


def _match_driver_for_device(
    protocol: str,
    candidate: dict[str, Any],
    installed_drivers: list[dict[str, Any]],
    pkg_map: dict[str, bool],
) -> tuple[str, str | None, list[str]]:
    explicit = str(candidate.get("driver_addon_id") or "").strip()
    if explicit:
        for drv in installed_drivers:
            if drv["addon_id"] == explicit:
                return ("installed", drv["addon_id"], [])

    hint_tokens = (
        str(candidate.get("sensor_id") or "").lower(),
        str(candidate.get("name") or "").lower(),
        str(candidate.get("recommended_driver") or "").lower(),
        protocol,
    )
    for drv in installed_drivers:
        if drv["protocol"] == protocol:
            return ("installed", drv["addon_id"], [])
        if any(tok and tok in drv["addon_id"].lower() for tok in hint_tokens if len(tok) >= 3):
            return ("installed", drv["addon_id"], [])

    needed_pkgs: list[str] = []
    if protocol == "cable" and not pkg_map.get("pyserial", False) and not pkg_map.get("minimalmodbus", False):
        needed_pkgs = ["pyserial", "minimalmodbus"]
    elif protocol == "lora" and not pkg_map.get("pyserial", False):
        needed_pkgs = ["pyserial"]
    elif protocol == "wifi" and not pkg_map.get("paho-mqtt", False):
        # HTTP Wi-Fi sensors use built-in urllib, MQTT bridges may want paho-mqtt
        if "mqtt" in str(candidate.get("address") or "").lower():
            needed_pkgs = ["paho-mqtt"]

    return ("missing", None, needed_pkgs)


def _sensor_row_to_dict(row: Any) -> dict[str, Any]:
    d = dict(row)
    d["enabled"] = bool(d.get("enabled"))
    d["supported_metrics"] = _json_loads_safe(d.get("supported_metrics_json"), list(ALL_METRIC_KEYS))
    d["calibration"] = _json_loads_safe(d.get("calibration_json"), {})
    d["metadata"] = _json_loads_safe(d.get("metadata_json"), {})
    return d


def list_soil_sensors(db: Any) -> list[dict[str, Any]]:
    try:
        rows = db.con.execute(
            "SELECT * FROM soil_sensors ORDER BY enabled DESC, protocol ASC, id DESC"
        ).fetchall()
    except Exception:  # noqa: BLE001
        return []
    return [_sensor_row_to_dict(r) for r in rows]


def _find_sensor_row(db: Any, sensor_ref: Any) -> dict[str, Any]:
    ref = str(sensor_ref or "").strip()
    if not ref:
        raise ValueError("Identifiant de capteur requis.")
    row = None
    if ref.isdigit():
        row = db.con.execute("SELECT * FROM soil_sensors WHERE id=?", (int(ref),)).fetchone()
    if row is None:
        row = db.con.execute(
            "SELECT * FROM soil_sensors WHERE LOWER(sensor_id)=LOWER(?)",
            (ref,),
        ).fetchone()
    if row is None:
        raise ValueError(f"Capteur introuvable : {ref}")
    return _sensor_row_to_dict(row)


def register_soil_sensor(db: Any, data: dict[str, Any]) -> dict[str, Any]:
    d = dict(data or {})
    sensor_id = str(d.get("sensor_id") or d.get("device_uid") or "").strip()
    if not sensor_id:
        raw_name = str(d.get("name") or d.get("address") or "soil_sensor").strip()
        slug = _SAFE_KEY_RE.sub("_", raw_name.lower()).strip("_") or "sensor"
        sensor_id = f"SENS-{slug[:24].upper()}"
    if len(sensor_id) > 64:
        sensor_id = sensor_id[:64]

    protocol = str(d.get("protocol") or "wifi").strip().lower()
    if protocol not in VALID_SENSOR_PROTOCOLS:
        raise ValueError(f"Protocole capteur non supporté : {protocol} (attendu : wifi, lora, cable).")

    name = str(d.get("name") or sensor_id).strip()[:120]
    address = str(d.get("address") or "").strip()[:240] or None
    port_raw = d.get("port")
    port: int | None = None
    if port_raw not in (None, "", 0, "0"):
        port = int(port_raw)
        if port < 1 or port > 65535:
            raise ValueError("Port réseau invalide (1–65535).")

    node_id = str(d.get("node_id") or "").strip()[:80] or None
    zone_code = str(d.get("zone_code") or "PLOT-1").strip()[:64] or "PLOT-1"
    metrics = _normalize_metrics_list(d.get("supported_metrics"))
    driver_status = str(d.get("driver_status") or "missing").strip().lower()
    if driver_status not in ("installed", "missing"):
        driver_status = "missing"
    driver_addon_id = str(d.get("driver_addon_id") or "").strip() or None
    interval_sec = int(d.get("sampling_interval_sec") or 900)
    if interval_sec < 10 or interval_sec > 86400:
        raise ValueError("L'intervalle d'échantillonnage doit être compris entre 10s et 86400s.")
    enabled = 1 if d.get("enabled", True) else 0
    calibration = d.get("calibration") if isinstance(d.get("calibration"), dict) else {}
    metadata = d.get("metadata") if isinstance(d.get("metadata"), dict) else {}
    status = str(d.get("status") or ("online" if enabled else "disabled")).strip().lower()
    now_iso = _utcnow_iso()

    existing = db.con.execute(
        "SELECT * FROM soil_sensors WHERE LOWER(sensor_id)=LOWER(?)",
        (sensor_id,),
    ).fetchone()

    if existing:
        before = _sensor_row_to_dict(existing)
        db.con.execute(
            """
            UPDATE soil_sensors SET
              name=?, protocol=?, address=?, port=?, node_id=?, zone_code=?,
              supported_metrics_json=?, driver_status=?, driver_addon_id=?,
              enabled=?, sampling_interval_sec=?, calibration_json=?, status=?,
              last_seen_at=?, metadata_json=?, updated_at=?
            WHERE id=?
            """,
            (
                name, protocol, address, port, node_id, zone_code,
                json.dumps(metrics), driver_status, driver_addon_id,
                enabled, interval_sec, json.dumps(calibration), status,
                now_iso, json.dumps(metadata, ensure_ascii=False), now_iso,
                int(existing["id"]),
            ),
        )
        db.con.commit()
        saved = _find_sensor_row(db, existing["id"])
        _audit_soil(db, "soil_sensors", saved["id"], "update", before, saved)
        return saved

    cur = db.con.execute(
        """
        INSERT INTO soil_sensors(
          sensor_id, name, protocol, address, port, node_id, zone_code,
          supported_metrics_json, driver_status, driver_addon_id,
          enabled, sampling_interval_sec, calibration_json, status,
          last_seen_at, metadata_json, updated_at
        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        (
            sensor_id, name, protocol, address, port, node_id, zone_code,
            json.dumps(metrics), driver_status, driver_addon_id,
            enabled, interval_sec, json.dumps(calibration), status,
            now_iso, json.dumps(metadata, ensure_ascii=False), now_iso,
        ),
    )
    db.con.commit()
    rid = int(cur.lastrowid)
    saved = _find_sensor_row(db, rid)
    _audit_soil(db, "soil_sensors", rid, "register", None, saved)
    return saved


def detect_soil_materials(
    db: Any,
    protocols: list[str] | tuple[str, ...] | str | None = None,
    *,
    probes: dict[str, Any] | None = None,
    addons_root: Path | None = None,
    timeout_sec: float = 0.3,
) -> dict[str, Any]:
    """Scan Wi-Fi, LoRa, and cable interfaces safely (non-blocking bounded timeouts)."""
    from asstant import ai_harness

    if protocols is None or protocols == "" or protocols == ["all"]:
        target_protos = list(VALID_SENSOR_PROTOCOLS)
    elif isinstance(protocols, str):
        parts = [p.strip().lower() for p in protocols.split(",") if p.strip()]
        target_protos = [p for p in parts if p in VALID_SENSOR_PROTOCOLS] or list(VALID_SENSOR_PROTOCOLS)
    else:
        target_protos = [str(p).strip().lower() for p in protocols if str(p).strip().lower() in VALID_SENSOR_PROTOCOLS]
        if not target_protos:
            target_protos = list(VALID_SENSOR_PROTOCOLS)

    aroot = addons_root or ai_harness.ADDONS_ROOT
    hw = ai_harness.probe_hardware(addons_root=aroot)
    pkg_map = dict(hw.get("driver_packages") or {})
    installed_drivers = _discover_installed_soil_drivers(addons_root=aroot)

    registered_rows = list_soil_sensors(db)
    reg_by_key: dict[str, dict[str, Any]] = {}
    for s in registered_rows:
        reg_by_key[str(s["sensor_id"]).lower()] = s

    probe_cfg = dict(probes or {})
    timeout_bounded = max(0.05, min(1.5, float(timeout_sec or 0.3)))
    detected: list[dict[str, Any]] = []
    seen_uids: set[str] = set()

    def _add_candidate(item: dict[str, Any]) -> None:
        proto = str(item.get("protocol") or "wifi").lower()
        sid = str(item.get("sensor_id") or item.get("device_uid") or "").strip()
        addr = str(item.get("address") or "").strip()
        node = str(item.get("node_id") or "").strip()
        uid = str(item.get("device_uid") or f"{proto}:{sid or addr}:{node}").lower()
        if uid in seen_uids:
            return
        seen_uids.add(uid)

        d_status, d_addon, req_pkgs = _match_driver_for_device(proto, item, installed_drivers, pkg_map)
        reg = reg_by_key.get(sid.lower())
        if reg and reg.get("driver_status") == "installed" and reg.get("driver_addon_id"):
            d_status = "installed"
            d_addon = reg["driver_addon_id"]
            req_pkgs = []

        rec = {
            "device_uid": uid,
            "sensor_id": sid or f"SOIL-{proto.upper()}-{len(detected) + 1:02d}",
            "name": str(item.get("name") or sid or f"Capteur Sol ({proto.upper()})"),
            "protocol": proto,
            "address": addr or None,
            "port": item.get("port"),
            "node_id": node or None,
            "zone_code": str(item.get("zone_code") or (reg.get("zone_code") if reg else "PLOT-1")),
            "supported_metrics": _normalize_metrics_list(item.get("supported_metrics")),
            "driver_status": d_status,
            "driver_addon_id": d_addon,
            "recommended_driver": str(item.get("recommended_driver") or f"soil_{proto}_driver"),
            "required_packages": req_pkgs,
            "registered": bool(reg),
            "reachable": bool(item.get("reachable", True)),
            "details": str(item.get("details") or ""),
        }
        detected.append(rec)

    # 1. Wi-Fi scan (registered targets, explicit probes, local collector hints)
    if "wifi" in target_protos:
        wifi_probes = probe_cfg.get("wifi")
        if isinstance(wifi_probes, list):
            for wp in wifi_probes:
                if isinstance(wp, str):
                    url_data = _probe_http_json(wp, timeout_sec=timeout_bounded)
                    parsed = urlparse(wp if "://" in wp else f"http://{wp}")
                    eff_port = parsed.port or (443 if parsed.scheme == "https" else 80)
                    path_slug = parsed.path.strip("/").replace("/", "_")
                    fallback_sid = f"WIFI-{parsed.hostname or 'NODE'}_{eff_port}" + (f"_{path_slug}" if path_slug and path_slug != "read" else "")
                    _add_candidate({
                        "protocol": "wifi",
                        "sensor_id": (url_data or {}).get("sensor_id") or fallback_sid,
                        "name": (url_data or {}).get("name") or f"Wi-Fi Soil Node ({parsed.hostname}:{eff_port})",
                        "address": wp,
                        "port": eff_port,
                        "supported_metrics": (url_data or {}).get("metrics"),
                        "reachable": url_data is not None,
                        "recommended_driver": "soil_wifi_http_driver",
                        "details": "Endpoint HTTP/Wi-Fi détecté" if url_data is not None else "Endpoint Wi-Fi configuré",
                    })
                elif isinstance(wp, dict):
                    addr = str(wp.get("address") or wp.get("url") or wp.get("host") or "")
                    port = wp.get("port")
                    reachable = wp.get("reachable")
                    if reachable is None and addr:
                        if addr.startswith(("http://", "https://")):
                            reachable = _probe_http_json(addr, timeout_sec=timeout_bounded) is not None
                        elif port:
                            reachable = _probe_tcp(addr, int(port), timeout_sec=timeout_bounded)
                    _add_candidate({**wp, "protocol": "wifi", "reachable": bool(True if reachable is None else reachable)})

        # Scan local mDNS / Zeroconf only if installed and fast; otherwise rely on local registered/DB hints
        try:
            cfg = db.settings() if hasattr(db, "settings") else {}
        except Exception:  # noqa: BLE001
            cfg = {}
        extra_wifi = str(cfg.get("soil_wifi_endpoints") or "").strip()
        for tok in [x.strip() for x in extra_wifi.split(",") if x.strip()][:8]:
            parsed = urlparse(tok if "://" in tok else f"http://{tok}")
            host = parsed.hostname or tok
            port = parsed.port or 80
            reach = _probe_tcp(host, port, timeout_sec=timeout_bounded)
            _add_candidate({
                "protocol": "wifi",
                "sensor_id": f"WIFI-{host.replace('.', '_').upper()}",
                "name": f"Capteur Wi-Fi ({host})",
                "address": tok,
                "port": port,
                "reachable": reach,
                "details": "Hôte Wi-Fi configuré" + (" (en ligne)" if reach else " (hors ligne)"),
            })

        # Registered Wi-Fi sensors
        for reg in registered_rows:
            if reg["protocol"] != "wifi":
                continue
            reach = True
            if reg.get("address") and not probe_cfg.get("skip_network"):
                parsed = urlparse(reg["address"] if "://" in reg["address"] else f"http://{reg['address']}")
                h = parsed.hostname or reg["address"]
                p = int(reg.get("port") or parsed.port or 80)
                reach = _probe_tcp(h, p, timeout_sec=timeout_bounded)
            _add_candidate({
                "protocol": "wifi",
                "sensor_id": reg["sensor_id"],
                "name": reg["name"],
                "address": reg["address"],
                "port": reg["port"],
                "zone_code": reg["zone_code"],
                "supported_metrics": reg["supported_metrics"],
                "driver_addon_id": reg.get("driver_addon_id"),
                "reachable": reach,
                "details": "Capteur Wi-Fi enregistré",
            })

    # 2. LoRa scan (serial LoRa dongles/HATs, LoRa UDP/TCP bridge ports, probes, registered nodes)
    if "lora" in target_protos:
        lora_probes = probe_cfg.get("lora")
        if isinstance(lora_probes, list):
            for lp in lora_probes:
                if isinstance(lp, dict):
                    _add_candidate({
                        **lp,
                        "protocol": "lora",
                        "recommended_driver": lp.get("recommended_driver") or "soil_lora_gateway_driver",
                    })
        for port_info in hw.get("serial_ports") or []:
            dev = str(port_info.get("device") or "")
            desc = str(port_info.get("description") or "")
            hwid = str(port_info.get("hwid") or "")
            blob = f"{dev} {desc} {hwid}".lower()
            if any(h in blob for h in _LORA_HINTS):
                _add_candidate({
                    "protocol": "lora",
                    "sensor_id": f"LORA-{re.sub(r'[^A-Za-z0-9]+', '_', dev).strip('_').upper()}",
                    "name": f"Passerelle LoRa ({dev})",
                    "address": dev,
                    "node_id": "GW-01",
                    "reachable": True,
                    "recommended_driver": "soil_lora_serial_driver",
                    "details": desc or "Passerelle/Dongle LoRa détecté sur port série",
                })
        # Fast probe on standard localhost LoRa bridge TCP port (non-blocking) if not skipped
        if not probe_cfg.get("skip_network") and _probe_tcp("127.0.0.1", 1700, timeout_sec=0.15):
            _add_candidate({
                "protocol": "lora",
                "sensor_id": "LORA-GW-LOCAL-1700",
                "name": "Passerelle LoRa locale (127.0.0.1:1700)",
                "address": "127.0.0.1",
                "port": 1700,
                "node_id": "LOCAL-GW",
                "reachable": True,
                "recommended_driver": "soil_lora_gateway_driver",
                "details": "Pont LoRa actif sur le port 1700",
            })
        for reg in registered_rows:
            if reg["protocol"] != "lora":
                continue
            _add_candidate({
                "protocol": "lora",
                "sensor_id": reg["sensor_id"],
                "name": reg["name"],
                "address": reg["address"],
                "port": reg["port"],
                "node_id": reg["node_id"],
                "zone_code": reg["zone_code"],
                "supported_metrics": reg["supported_metrics"],
                "driver_addon_id": reg.get("driver_addon_id"),
                "reachable": True,
                "details": "Nœud LoRa enregistré",
            })

    # 3. Cable scan (Serial / USB / RS-485 / Modbus probes + registered cable sensors)
    if "cable" in target_protos:
        cable_probes = probe_cfg.get("cable")
        if isinstance(cable_probes, list):
            for cp_item in cable_probes:
                if isinstance(cp_item, dict):
                    addr = str(cp_item.get("address") or cp_item.get("device") or "")
                    port = cp_item.get("port")
                    reach = cp_item.get("reachable")
                    if reach is None and addr and port:
                        reach = _probe_tcp(addr, int(port), timeout_sec=timeout_bounded)
                    _add_candidate({
                        **cp_item,
                        "address": addr,
                        "protocol": "cable",
                        "reachable": bool(True if reach is None else reach),
                        "recommended_driver": cp_item.get("recommended_driver") or "soil_modbus_cable_driver",
                    })
        for port_info in hw.get("serial_ports") or []:
            dev = str(port_info.get("device") or "")
            desc = str(port_info.get("description") or "")
            kind = str(port_info.get("kind") or "serial")
            _add_candidate({
                "protocol": "cable",
                "sensor_id": f"CABLE-{re.sub(r'[^A-Za-z0-9]+', '_', dev).strip('_').upper()}",
                "name": f"Sonde câble RS-485 / USB ({dev})",
                "address": dev,
                "node_id": kind,
                "reachable": True,
                "recommended_driver": "soil_modbus_cable_driver",
                "details": f"{desc or kind} ({port_info.get('hwid') or 'USB/Serial'})",
            })
        # Check optional Modbus-TCP localhost:502 bridge
        if not probe_cfg.get("skip_network") and _probe_tcp("127.0.0.1", 502, timeout_sec=0.15):
            _add_candidate({
                "protocol": "cable",
                "sensor_id": "CABLE-MODBUS-502",
                "name": "Pont câble Modbus-TCP (127.0.0.1:502)",
                "address": "127.0.0.1",
                "port": 502,
                "node_id": "SLAVE-1",
                "reachable": True,
                "recommended_driver": "soil_modbus_cable_driver",
                "details": "Passerelle Modbus-TCP locale détectée",
            })
        for reg in registered_rows:
            if reg["protocol"] != "cable":
                continue
            _add_candidate({
                "protocol": "cable",
                "sensor_id": reg["sensor_id"],
                "name": reg["name"],
                "address": reg["address"],
                "port": reg["port"],
                "node_id": reg["node_id"],
                "zone_code": reg["zone_code"],
                "supported_metrics": reg["supported_metrics"],
                "driver_addon_id": reg.get("driver_addon_id"),
                "reachable": True,
                "details": "Sonde filaire enregistrée",
            })

    counts = {
        "total": len(detected),
        "wifi": sum(1 for x in detected if x["protocol"] == "wifi"),
        "lora": sum(1 for x in detected if x["protocol"] == "lora"),
        "cable": sum(1 for x in detected if x["protocol"] == "cable"),
        "installed": sum(1 for x in detected if x["driver_status"] == "installed"),
        "missing": sum(1 for x in detected if x["driver_status"] == "missing"),
    }
    return {
        "ok": True,
        "scanned_at": _utcnow_iso(),
        "scanned_protocols": target_protos,
        "devices": detected,
        "installed_drivers": installed_drivers,
        "hardware": {
            "platform": hw.get("platform"),
            "serial_ports_count": len(hw.get("serial_ports") or []),
            "driver_packages": pkg_map,
        },
        "counts": counts,
    }


def _apply_calibration(raw_reading: dict[str, Any], calibration: dict[str, Any]) -> dict[str, Any]:
    out = dict(raw_reading)
    for k, spec in METRIC_BY_KEY.items():
        if out.get(k) is None:
            continue
        val = float(out[k])
        cal = calibration.get(k)
        if isinstance(cal, dict):
            scale = float(cal.get("scale", 1.0))
            offset = float(cal.get("offset", 0.0))
            val = val * scale + offset
        # Clamp safely within valid domain range
        val = max(float(spec["min_valid"]), min(float(spec["max_valid"]), val))
        out[k] = round(val, 3)
    return out


def _poll_addon_driver(addon_id: str, sensor: dict[str, Any], api: Any = None, addons_root: Path | None = None) -> dict[str, Any] | None:
    from backend.agents import addons_loader
    from asstant import ai_harness

    aroot = addons_root or ai_harness.ADDONS_ROOT
    addon_dir = aroot / addon_id
    handler_py = addon_dir / "backend" / "handler.py"
    if not handler_py.is_file():
        return None
    spec = importlib.util.spec_from_file_location(f"soil_drv_{addon_id}", handler_py)
    if spec is None or spec.loader is None:
        return None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not hasattr(mod, "handle"):
        return None
    sdk = addons_loader.AddonSdk(addon_id, addon_dir / "data", ["soil"], api=api) if hasattr(addons_loader, "AddonSdk") else None
    for act in ("read", "poll", "summary"):
        try:
            res = mod.handle(act, {"sensor": sensor}, sdk)
        except Exception:  # noqa: BLE001
            continue
        if isinstance(res, dict):
            cand = res.get("reading") if isinstance(res.get("reading"), dict) else res
            if any(cand.get(mk) is not None for mk in ALL_METRIC_KEYS):
                return cand
    return None


def control_soil_sensor(
    db: Any,
    sensor_ref: Any,
    action: str,
    params: dict[str, Any] | None = None,
    *,
    api: Any = None,
    addons_root: Path | None = None,
    user: str = "system",
) -> dict[str, Any]:
    act = str(action or "").strip().lower()
    if act not in VALID_SENSOR_ACTIONS:
        raise ValueError(f"Action capteur inconnue : {act}")

    sensor = _find_sensor_row(db, sensor_ref)
    sid = int(sensor["id"])
    p = dict(params or {})
    now_iso = _utcnow_iso()

    if act == "delete":
        db.con.execute("DELETE FROM soil_sensors WHERE id=?", (sid,))
        db.con.commit()
        _audit_soil(db, "soil_sensors", sid, "delete", sensor, None, user=user)
        return {"ok": True, "action": "delete", "deleted_sensor_id": sensor["sensor_id"]}

    if act in ("enable", "disable"):
        new_enabled = 1 if act == "enable" else 0
        new_status = "online" if new_enabled else "disabled"
        db.con.execute(
            "UPDATE soil_sensors SET enabled=?, status=?, updated_at=? WHERE id=?",
            (new_enabled, new_status, now_iso, sid),
        )
        db.con.commit()
        after = _find_sensor_row(db, sid)
        _audit_soil(db, "soil_sensors", sid, act, sensor, after, user=user)
        return {"ok": True, "action": act, "sensor": after}

    if act == "set_interval":
        raw_iv = p.get("sampling_interval_sec") if "sampling_interval_sec" in p else p.get("interval_sec")
        try:
            iv = int(raw_iv)
        except (TypeError, ValueError):
            raise ValueError("Intervalle invalide (nombre entier en secondes attendu).") from None
        if iv < 10 or iv > 86400:
            raise ValueError("L'intervalle d'échantillonnage doit être compris entre 10 et 86400 secondes.")
        db.con.execute(
            "UPDATE soil_sensors SET sampling_interval_sec=?, updated_at=? WHERE id=?",
            (iv, now_iso, sid),
        )
        db.con.commit()
        after = _find_sensor_row(db, sid)
        _audit_soil(db, "soil_sensors", sid, "set_interval", sensor, after, user=user)
        return {"ok": True, "action": "set_interval", "sensor": after}

    if act == "set_calibration":
        cal_in = p.get("calibration") if isinstance(p.get("calibration"), dict) else p
        clean_cal: dict[str, dict[str, float]] = {}
        for k, v in cal_in.items():
            if k not in METRIC_BY_KEY or not isinstance(v, dict):
                continue
            try:
                scale = float(v.get("scale", 1.0))
                offset = float(v.get("offset", 0.0))
            except (TypeError, ValueError):
                raise ValueError(f"Calibration invalide pour {k}.") from None
            if abs(scale) < 1e-6:
                raise ValueError(f"Le facteur d'échelle pour {k} ne peut pas être 0.")
            clean_cal[k] = {"scale": round(scale, 4), "offset": round(offset, 4)}
        db.con.execute(
            "UPDATE soil_sensors SET calibration_json=?, updated_at=? WHERE id=?",
            (json.dumps(clean_cal), now_iso, sid),
        )
        db.con.commit()
        after = _find_sensor_row(db, sid)
        _audit_soil(db, "soil_sensors", sid, "set_calibration", sensor, after, user=user)
        return {"ok": True, "action": "set_calibration", "sensor": after}

    if act == "test_connection":
        proto = sensor["protocol"]
        addr = str(sensor.get("address") or "").strip()
        port = sensor.get("port")
        reachable = False
        err_msg = None

        if proto == "wifi":
            if addr.startswith(("http://", "https://")):
                reachable = _probe_http_json(addr, timeout_sec=0.4) is not None
            elif addr and port:
                reachable = _probe_tcp(addr, int(port), timeout_sec=0.4)
            elif sensor.get("driver_addon_id"):
                reachable = True
            else:
                err_msg = "Aucune adresse IP/URL configurée pour ce capteur Wi-Fi."
        elif proto == "cable":
            if addr and port:
                reachable = _probe_tcp(addr, int(port), timeout_sec=0.4)
            elif addr and (Path(addr).exists() or addr.upper().startswith("COM")):
                reachable = True
            elif sensor.get("driver_addon_id"):
                reachable = True
            else:
                err_msg = f"Périphérique câble introuvable : {addr or 'non défini'}"
        elif proto == "lora":
            if addr and port:
                reachable = _probe_tcp(addr, int(port), timeout_sec=0.4)
            elif sensor.get("node_id") or sensor.get("driver_addon_id"):
                reachable = True
            else:
                err_msg = "Aucun Node ID ou passerelle LoRa configurée."

        if not reachable and not err_msg:
            err_msg = f"Capteur {sensor['sensor_id']} injoignable ({proto})."
        new_status = "online" if reachable else "offline"
        db.con.execute(
            "UPDATE soil_sensors SET status=?, last_seen_at=?, last_error=?, updated_at=? WHERE id=?",
            (new_status, now_iso if reachable else sensor.get("last_seen_at"), err_msg, now_iso, sid),
        )
        db.con.commit()
        after = _find_sensor_row(db, sid)
        _audit_soil(db, "soil_sensors", sid, "test_connection", sensor, after, user=user)
        return {"ok": True, "action": "test_connection", "reachable": reachable, "sensor": after, "error": err_msg}

    # trigger_read / poll
    if not sensor["enabled"] and not p.get("force"):
        raise ValueError(f"Le capteur « {sensor['sensor_id']} » est désactivé. Activez-le avant de lancer une lecture.")

    raw_reading: dict[str, Any] | None = None
    if isinstance(p.get("reading"), dict):
        raw_reading = dict(p["reading"])
    elif any(p.get(k) is not None for k in ALL_METRIC_KEYS):
        raw_reading = {k: p[k] for k in ALL_METRIC_KEYS if p.get(k) is not None}

    if raw_reading is None and sensor.get("driver_addon_id"):
        raw_reading = _poll_addon_driver(sensor["driver_addon_id"], sensor, api=api, addons_root=addons_root)

    if raw_reading is None and sensor["protocol"] == "wifi" and sensor.get("address"):
        addr = str(sensor["address"])
        base = addr if addr.startswith(("http://", "https://")) else f"http://{addr}:{sensor.get('port') or 80}"
        for ep in (base, f"{base.rstrip('/')}/read"):
            res_http = _probe_http_json(ep, timeout_sec=0.6)
            if isinstance(res_http, dict) and any(res_http.get(k) is not None for k in ALL_METRIC_KEYS):
                raw_reading = res_http
                break

    if raw_reading is None:
        err = f"Aucune donnée reçue depuis {sensor['sensor_id']} (installez le pilote ou fournissez une charge capteur)."
        db.con.execute(
            "UPDATE soil_sensors SET status='error', last_error=?, updated_at=? WHERE id=?",
            (err, now_iso, sid),
        )
        db.con.commit()
        raise ValueError(err)

    calibrated = _apply_calibration(raw_reading, sensor.get("calibration") or {})
    reading_payload = {
        "zone_code": str(p.get("zone_code") or calibrated.get("zone_code") or sensor["zone_code"] or "PLOT-1"),
        "sensor_id": sensor["sensor_id"],
        "event_tag": str(p.get("event_tag") or calibrated.get("event_tag") or "routine"),
        "intervention_ref": str(p.get("intervention_ref") or calibrated.get("intervention_ref") or ""),
        "source": "sensor_api",
        "reading_at": p.get("reading_at") or calibrated.get("reading_at") or datetime.now().strftime("%Y-%m-%dT%H:%M"),
        "notes": p.get("notes") or calibrated.get("notes") or f"Lecture capteur {sensor['sensor_id']} ({sensor['protocol']})",
    }
    for k in ALL_METRIC_KEYS:
        if calibrated.get(k) is not None:
            reading_payload[k] = calibrated[k]

    saved_reading = save_soil_analysis(db, reading_payload)
    db.con.execute(
        "UPDATE soil_sensors SET status='online', last_seen_at=?, last_reading_at=?, last_error=NULL, updated_at=? WHERE id=?",
        (now_iso, saved_reading["reading_at"], now_iso, sid),
    )
    db.con.commit()
    after = _find_sensor_row(db, sid)
    _audit_soil(db, "soil_sensors", sid, "trigger_read", sensor, {"reading_id": saved_reading["id"], "sensor": after}, user=user)
    return {
        "ok": True,
        "action": "trigger_read",
        "sensor": after,
        "reading": saved_reading,
    }


def _element_row_to_dict(row: Any) -> dict[str, Any]:
    d = dict(row)
    d["visible"] = bool(d.get("visible", 1))
    d["config"] = _json_loads_safe(d.get("config_json"), {})
    return d


def list_soil_page_elements(db: Any, *, include_hidden: bool = True) -> list[dict[str, Any]]:
    try:
        where = "" if include_hidden else "WHERE visible=1"
        rows = db.con.execute(
            f"SELECT * FROM soil_page_elements {where} ORDER BY sort_order ASC, id ASC"
        ).fetchall()
    except Exception:  # noqa: BLE001
        return []
    return [_element_row_to_dict(r) for r in rows]


def _sanitize_element_config(elem_type: str, raw_cfg: Any) -> dict[str, Any]:
    cfg = dict(raw_cfg) if isinstance(raw_cfg, dict) else {}
    out: dict[str, Any] = {}
    if cfg.get("zone_code") is not None:
        out["zone_code"] = str(cfg["zone_code"]).strip()[:64]
    if cfg.get("metric_key") in METRIC_BY_KEY or cfg.get("metric_key") == "npk_combo":
        out["metric_key"] = str(cfg["metric_key"])
    if isinstance(cfg.get("metrics"), list):
        out["metrics"] = [str(m) for m in cfg["metrics"] if str(m) in METRIC_BY_KEY][:8]
    if cfg.get("target_value") not in (None, ""):
        out["target_value"] = float(cfg["target_value"])
    if cfg.get("unit") is not None:
        out["unit"] = str(cfg["unit"]).strip()[:24]
    if cfg.get("value_expr") is not None:
        out["value_expr"] = str(cfg["value_expr"]).strip()[:80]
    if cfg.get("chart_mode") in ("line", "bar", "bars", "area"):
        out["chart_mode"] = str(cfg["chart_mode"])
    if cfg.get("limit") not in (None, ""):
        out["limit"] = max(1, min(100, int(cfg["limit"])))
    if cfg.get("preset") is not None:
        out["preset"] = str(cfg["preset"]).strip()[:64]
    if cfg.get("color") is not None:
        c = str(cfg["color"]).strip()
        if re.fullmatch(r"#[0-9a-fA-F]{3,8}", c):
            out["color"] = c
    if elem_type == "table" and isinstance(cfg.get("columns"), list):
        out["columns"] = [str(x).strip()[:48] for x in cfg["columns"] if str(x).strip()][:12]
    if elem_type == "table" and isinstance(cfg.get("rows"), list):
        out["rows"] = [[str(cell)[:120] for cell in r[:12]] for r in cfg["rows"][:40] if isinstance(r, list)]
    if elem_type == "calc_panel":
        out["formula"] = str(cfg.get("formula") or "npk_deficit")[:64]
        out["area_ha"] = max(0.01, float(cfg.get("area_ha") or 1.0))
        if cfg.get("target_n") not in (None, ""):
            out["target_n"] = float(cfg["target_n"])
        if cfg.get("target_p") not in (None, ""):
            out["target_p"] = float(cfg["target_p"])
        if cfg.get("target_k") not in (None, ""):
            out["target_k"] = float(cfg["target_k"])
    return out


def manage_soil_page_element(
    db: Any,
    action: str,
    data: dict[str, Any] | None = None,
    *,
    user: str = "system",
) -> dict[str, Any]:
    act = str(action or "").strip().lower()
    if act not in VALID_ELEMENT_ACTIONS:
        raise ValueError(f"Action d'élément inconnue : {act}")

    d = dict(data or {})
    now_iso = _utcnow_iso()

    if act == "reorder":
        order = d.get("order") or []
        if not isinstance(order, list) or not order:
            raise ValueError("Liste 'order' requise pour réordonner les éléments.")
        for idx, ref in enumerate(order, start=1):
            sref = str(ref).strip()
            if sref.isdigit():
                db.con.execute(
                    "UPDATE soil_page_elements SET sort_order=?, updated_at=? WHERE id=?",
                    (idx * 10, now_iso, int(sref)),
                )
            else:
                db.con.execute(
                    "UPDATE soil_page_elements SET sort_order=?, updated_at=? WHERE element_key=?",
                    (idx * 10, now_iso, sref),
                )
        db.con.commit()
        elements = list_soil_page_elements(db)
        _audit_soil(db, "soil_page_elements", 0, "reorder", None, {"order": order}, user=user)
        return {"ok": True, "action": "reorder", "elements": elements}

    def _find_el() -> dict[str, Any] | None:
        eid = d.get("id")
        ekey = str(d.get("element_key") or "").strip()
        row = None
        if eid not in (None, "", 0, "0"):
            row = db.con.execute("SELECT * FROM soil_page_elements WHERE id=?", (int(eid),)).fetchone()
        if row is None and ekey:
            row = db.con.execute("SELECT * FROM soil_page_elements WHERE element_key=?", (ekey,)).fetchone()
        return _element_row_to_dict(row) if row else None

    if act in ("remove", "delete"):
        cur_el = _find_el()
        if not cur_el:
            raise ValueError("Élément de page introuvable.")
        db.con.execute("DELETE FROM soil_page_elements WHERE id=?", (int(cur_el["id"]),))
        db.con.commit()
        _audit_soil(db, "soil_page_elements", cur_el["id"], "remove", cur_el, None, user=user)
        return {"ok": True, "action": "remove", "removed": cur_el, "elements": list_soil_page_elements(db)}

    if act == "toggle":
        cur_el = _find_el()
        if not cur_el:
            raise ValueError("Élément de page introuvable.")
        new_vis = 1 if (not cur_el["visible"] if "visible" not in d else bool(d["visible"])) else 0
        db.con.execute(
            "UPDATE soil_page_elements SET visible=?, updated_at=? WHERE id=?",
            (new_vis, now_iso, int(cur_el["id"])),
        )
        db.con.commit()
        after = _find_el()
        _audit_soil(db, "soil_page_elements", cur_el["id"], "toggle", cur_el, after, user=user)
        return {"ok": True, "action": "toggle", "element": after, "elements": list_soil_page_elements(db)}

    cur_el = _find_el()
    if act == "update" and not cur_el:
        raise ValueError("Élément de page introuvable pour mise à jour.")

    elem_type = str(d.get("element_type") or (cur_el["element_type"] if cur_el else "kpi_card")).strip().lower()
    if elem_type not in VALID_ELEMENT_TYPES:
        raise ValueError(f"Type d'élément non supporté : {elem_type} ({', '.join(VALID_ELEMENT_TYPES)}).")

    title = str(d.get("title") or (cur_el["title"] if cur_el else "")).strip()[:120]
    if not title:
        raise ValueError("Le titre de l'élément est requis.")

    title_ar = str(d.get("title_ar") if d.get("title_ar") is not None else (cur_el.get("title_ar") if cur_el else "")).strip()[:120] or None
    subtitle = str(d.get("subtitle") if d.get("subtitle") is not None else (cur_el.get("subtitle") if cur_el else "")).strip()[:200] or None

    raw_key = str(d.get("element_key") or (cur_el["element_key"] if cur_el else title)).strip().lower()
    elem_key = _SAFE_KEY_RE.sub("_", raw_key).strip("_")[:60] or f"soil_el_{int(datetime.now().timestamp())}"

    merged_cfg = dict(cur_el.get("config") or {}) if cur_el else {}
    if isinstance(d.get("config"), dict):
        merged_cfg.update(d["config"])
    clean_cfg = _sanitize_element_config(elem_type, merged_cfg)

    sort_order = int(d.get("sort_order") if d.get("sort_order") is not None else (cur_el["sort_order"] if cur_el else (len(list_soil_page_elements(db)) + 1) * 10))
    visible = 1 if (d["visible"] if "visible" in d else (cur_el["visible"] if cur_el else True)) else 0
    created_by = str(d.get("created_by") or (cur_el.get("created_by") if cur_el else user) or "user")[:32]

    if cur_el:
        db.con.execute(
            """
            UPDATE soil_page_elements SET
              element_key=?, element_type=?, title=?, title_ar=?, subtitle=?,
              config_json=?, sort_order=?, visible=?, updated_at=?
            WHERE id=?
            """,
            (
                elem_key, elem_type, title, title_ar, subtitle,
                json.dumps(clean_cfg, ensure_ascii=False), sort_order, visible, now_iso,
                int(cur_el["id"]),
            ),
        )
        db.con.commit()
        saved_row = _element_row_to_dict(
            db.con.execute("SELECT * FROM soil_page_elements WHERE id=?", (int(cur_el["id"]),)).fetchone()
        )
        _audit_soil(db, "soil_page_elements", saved_row["id"], "update", cur_el, saved_row, user=user)
        return {"ok": True, "action": "update", "element": saved_row, "elements": list_soil_page_elements(db)}

    cur = db.con.execute(
        """
        INSERT INTO soil_page_elements(
          element_key, element_type, title, title_ar, subtitle,
          config_json, sort_order, visible, created_by, updated_at
        ) VALUES(?,?,?,?,?,?,?,?,?,?)
        """,
        (
            elem_key, elem_type, title, title_ar, subtitle,
            json.dumps(clean_cfg, ensure_ascii=False), sort_order, visible, created_by, now_iso,
        ),
    )
    db.con.commit()
    rid = int(cur.lastrowid)
    saved_row = _element_row_to_dict(
        db.con.execute("SELECT * FROM soil_page_elements WHERE id=?", (rid,)).fetchone()
    )
    _audit_soil(db, "soil_page_elements", rid, "add", None, saved_row, user=user)
    return {"ok": True, "action": "add", "element": saved_row, "elements": list_soil_page_elements(db)}


def list_soil_audit_logs(db: Any, limit: int = 30) -> list[dict[str, Any]]:
    try:
        rows = db.con.execute(
            "SELECT id, table_name, row_id, action, after_json, user, created_at AS ts, created_at "
            "FROM audit_log WHERE table_name IN ('soil_sensors', 'soil_page_elements') "
            "ORDER BY id DESC LIMIT ?",
            (max(1, min(100, int(limit or 30))),),
        ).fetchall()
        return [dict(r) for r in rows]
    except Exception:  # noqa: BLE001
        return []
