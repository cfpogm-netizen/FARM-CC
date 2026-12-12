"""Read-only hardware probing, resumable driver downloads, and safe archive installation."""
from __future__ import annotations

import configparser
import glob
import hashlib
import http.client
import importlib.util
import io
import ipaddress
import json
import os
import platform
import re
import shutil
import socket
import sys
import tarfile
import time
import urllib.error
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .addon_studio import (
    _HANDLER_TEMPLATE,
    _format_config_cfg,
    test_addon,
    verify_addon,
    write_addon_file,
)
from .config_sandbox import (
    ALLOWED_ADDON_EXTS,
    _HARDWARE_PACKAGES,
    HarnessSecurityError,
    _default_addons_root,
    _default_downloads_root,
    _default_office_root,
    _utcnow_iso,
    resolve_safe_path,
    validate_addon_id,
)

# ----------------------------------------------------------- Hardware Probing


def probe_hardware(addons_root: Path | None = None) -> dict[str, Any]:
    """Read-only hardware, serial port, and device library probe.

    Never executes external installers or modifies system state.
    """
    aroot = _default_addons_root(addons_root)
    sys_name = platform.system()
    packages: list[dict[str, Any]] = []
    for mod_name, pkg_name, purpose in _HARDWARE_PACKAGES:
        try:
            installed = importlib.util.find_spec(mod_name) is not None
        except (ImportError, ValueError):
            installed = False
        packages.append({
            "module": mod_name,
            "package": pkg_name,
            "installed": installed,
            "purpose": purpose,
        })

    ports: list[dict[str, Any]] = []
    seen_devs: set[str] = set()
    try:
        import serial.tools.list_ports as list_ports  # type: ignore
        for p in list_ports.comports():
            dev = str(getattr(p, "device", "") or "")
            if not dev or dev in seen_devs:
                continue
            seen_devs.add(dev)
            ports.append({
                "device": dev,
                "description": str(getattr(p, "description", "") or ""),
                "hwid": str(getattr(p, "hwid", "") or ""),
                "kind": "serial",
            })
    except Exception:
        pass

    if os.name == "posix":
        for pattern, kind in (
            ("/dev/ttyUSB*", "usb_serial"),
            ("/dev/ttyACM*", "usb_acm"),
            ("/dev/hidraw*", "usb_hid"),
            ("/dev/rfcomm*", "bluetooth_serial"),
        ):
            for dev in sorted(glob.glob(pattern)):
                if dev not in seen_devs:
                    seen_devs.add(dev)
                    ports.append({"device": dev, "description": kind, "hwid": "", "kind": kind})

    watch_folders: list[dict[str, Any]] = []
    if aroot.is_dir():
        for folder in sorted(aroot.iterdir()):
            if not folder.is_dir():
                continue
            assets = folder / "assets"
            if assets.is_dir():
                sample_files = [f.name for f in sorted(assets.iterdir()) if f.is_file()][:10]
                watch_folders.append({
                    "addon_id": folder.name,
                    "path": f"Addons/{folder.name}/assets",
                    "files": sample_files,
                })

    driver_pkgs_map = {str(p["package"]): bool(p["installed"]) for p in packages}
    return {
        "platform": sys_name,
        "machine": platform.machine(),
        "python": sys.version.split()[0],
        "ports": ports,
        "serial_ports": ports,
        "packages": packages,
        "driver_packages": driver_pkgs_map,
        "addon_asset_folders": watch_folders,
        "driver_policy": (
            "Les pilotes noyau OS (.inf/.sys/Windows) doivent être installés par l'utilisateur ; "
            "l'agent crée ensuite des adaptateurs applicatifs sûrs dans Addons/<device_id>/ "
            "(série COM, Modbus, HID clavier, CSV ou HTTP/MQTT local) et écrit les instructions "
            "dans asstant/ai_office/hardware_guides/."
        ),
    }


# ------------------------------------ Resumable Driver Downloads & Installers

ALLOWED_DOWNLOAD_EXTS = frozenset({
    ".zip", ".tar", ".gz", ".tgz", ".whl", ".json", ".py", ".cfg", ".txt", ".md", ".inf", ".bin",
})
MAX_DRIVER_DOWNLOAD_BYTES = 64 * 1024 * 1024  # 64 MB safety cap
MAX_ARCHIVE_UNCOMPRESSED_BYTES = 16 * 1024 * 1024  # Zip-bomb protection


def _sanitize_download_filename(raw_name: str, fallback_url: str = "") -> str:
    candidate = str(raw_name or "").strip()
    if not candidate and fallback_url:
        candidate = Path(urlparse(fallback_url).path).name
    candidate = Path(candidate.replace("\\", "/")).name
    candidate = re.sub(r"[^A-Za-z0-9._-]+", "_", candidate).strip("._")
    if not candidate or candidate.endswith(".part") or candidate.endswith(".meta.json"):
        raise HarnessSecurityError("Nom de fichier pilote invalide.")
    low = candidate.lower()
    if not any(low.endswith(ext) for ext in ALLOWED_DOWNLOAD_EXTS):
        raise HarnessSecurityError(
            "Extension de paquet pilote non autorisée (autorisées : .zip, .tar.gz, .tgz, .tar, .whl, .json, .py, .cfg, .txt, .md, .inf, .bin)."
        )
    return candidate


def _validate_download_url(raw_url: str, *, allow_private: bool = False) -> str:
    url = str(raw_url or "").strip()
    if not url:
        raise HarnessSecurityError("URL de téléchargement vide.")
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise HarnessSecurityError("Seuls les schémas http:// et https:// sont autorisés.")
    host = (parsed.hostname or "").strip().lower()
    if not host:
        raise HarnessSecurityError("Nom d'hôte manquant dans l'URL.")
    if host in {"169.254.169.254", "metadata.google.internal"}:
        raise HarnessSecurityError("Accès aux métadonnées cloud interdit.")

    def _check_ip(ip_str: str) -> None:
        ip = ipaddress.ip_address(ip_str)
        if ip.is_multicast or ip.is_unspecified or ip == ipaddress.ip_address("169.254.169.254"):
            raise HarnessSecurityError(f"Adresse IP bloquée : {ip_str}")
        if not allow_private and (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved):
            raise HarnessSecurityError(f"Adresse réseau privée/locale bloquée ({ip_str}).")

    try:
        _check_ip(host)
    except ValueError:
        if host in {"localhost", "localhost.localdomain"} and not allow_private:
            raise HarnessSecurityError("Hôte localhost bloqué sans allow_private=True.") from None
        try:
            infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)
            for info in infos:
                sock_ip = str(info[4][0]).split("%")[0]
                _check_ip(sock_ip)
        except HarnessSecurityError:
            raise
        except OSError:
            pass
    return url


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _parse_content_range(header_val: str | None) -> tuple[int | None, int | None]:
    if not header_val:
        return (None, None)
    m = re.match(r"bytes\s+(?:(\d+)-(\d+)|\*)/(\d+|\*)", str(header_val).strip(), re.IGNORECASE)
    if not m:
        return (None, None)
    start = int(m.group(1)) if m.group(1) is not None else None
    total = int(m.group(3)) if (m.group(3) and m.group(3) != "*") else None
    return (start, total)


def list_downloaded_drivers(downloads_root: Path | None = None) -> list[dict[str, Any]]:
    droot = _default_downloads_root(downloads_root).resolve()
    if not droot.is_dir():
        return []
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for p in sorted(droot.iterdir()):
        if not p.is_file() or p.name.startswith(".") or p.name.endswith(".meta.json"):
            continue
        is_part = p.name.endswith(".part")
        base_name = p.name[:-5] if is_part else p.name
        if base_name in seen and is_part:
            continue
        seen.add(base_name)
        meta_path = droot / f"{base_name}.meta.json"
        meta: dict[str, Any] = {}
        if meta_path.is_file():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                meta = {}
        size_now = p.stat().st_size
        tot = meta.get("total_bytes") or (size_now if not is_part else None)
        pct = round((size_now / tot) * 100.0, 1) if (tot and tot > 0) else (100.0 if not is_part else None)
        out.append({
            "filename": base_name,
            "status": "partial" if is_part else str(meta.get("status") or "completed"),
            "resumable": is_part,
            "bytes_downloaded": size_now,
            "total_bytes": tot,
            "progress_pct": pct,
            "sha256": meta.get("sha256") or (_sha256_file(p) if not is_part and size_now <= MAX_DRIVER_DOWNLOAD_BYTES else ""),
            "url": meta.get("url") or "",
            "updated_at": meta.get("updated_at") or datetime.fromtimestamp(p.stat().st_mtime, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        })
    return out


def resumable_download_driver(
    url: str,
    filename: str = "",
    *,
    expected_sha256: str = "",
    timeout_sec: float = 15.0,
    max_retries: int = 3,
    chunk_size: int = 65536,
    downloads_root: Path | None = None,
    allow_private: bool = False,
    force_restart: bool = False,
) -> dict[str, Any]:
    """Download a driver package into ``downloads/`` with HTTP byte-range resume & SHA-256 check."""
    safe_url = _validate_download_url(url, allow_private=allow_private)
    safe_name = _sanitize_download_filename(filename, fallback_url=safe_url)
    droot = _default_downloads_root(downloads_root)
    droot.mkdir(parents=True, exist_ok=True)
    droot_resolved = droot.resolve()

    final_path = resolve_safe_path(droot_resolved, safe_name)
    part_path = droot_resolved / f"{safe_name}.part"
    meta_path = droot_resolved / f"{safe_name}.meta.json"
    exp_hash = str(expected_sha256 or "").strip().lower()

    if force_restart:
        final_path.unlink(missing_ok=True)
        part_path.unlink(missing_ok=True)
        meta_path.unlink(missing_ok=True)

    if final_path.is_file() and final_path.stat().st_size > 0:
        cur_sha = _sha256_file(final_path)
        if not exp_hash or cur_sha.lower() == exp_hash:
            return {
                "ok": True,
                "status": "completed",
                "already_exists": True,
                "resumed": False,
                "filename": safe_name,
                "path": str(final_path),
                "bytes_downloaded": final_path.stat().st_size,
                "total_bytes": final_path.stat().st_size,
                "progress_pct": 100.0,
                "sha256": cur_sha,
                "attempts": 0,
            }
        final_path.unlink(missing_ok=True)

    meta: dict[str, Any] = {}
    if meta_path.is_file():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            meta = {}

    def _save_meta(status_val: str, dl_bytes: int, tot_bytes: int | None, attempts_val: int, err_txt: str = "", sha_val: str = "") -> None:
        pct = round((dl_bytes / tot_bytes) * 100.0, 1) if (tot_bytes and tot_bytes > 0) else (100.0 if status_val == "completed" else None)
        payload = {
            "filename": safe_name,
            "url": safe_url,
            "status": status_val,
            "bytes_downloaded": int(dl_bytes),
            "total_bytes": int(tot_bytes) if tot_bytes is not None else None,
            "progress_pct": pct,
            "attempts": int(attempts_val),
            "etag": meta.get("etag") or "",
            "last_modified": meta.get("last_modified") or "",
            "sha256": sha_val,
            "error": err_txt,
            "updated_at": _utcnow_iso(),
        }
        meta_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    initial_offset = part_path.stat().st_size if part_path.is_file() else 0
    was_resumed = initial_offset > 0
    last_err = ""
    total_bytes: int | None = meta.get("total_bytes")
    attempts_done = 0
    completed = False

    for attempt in range(1, max(1, int(max_retries)) + 1):
        attempts_done = attempt
        offset = part_path.stat().st_size if part_path.is_file() else 0
        if offset > 0:
            was_resumed = True
        headers = {"User-Agent": "FarmSoilDriverDownloader/1.0", "Accept": "*/*"}
        if offset > 0:
            headers["Range"] = f"bytes={offset}-"
            if meta.get("etag"):
                headers["If-Range"] = str(meta["etag"])
            elif meta.get("last_modified"):
                headers["If-Range"] = str(meta["last_modified"])

        req = urllib.request.Request(safe_url, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=max(1.0, float(timeout_sec))) as resp:
                status_code = int(getattr(resp, "status", 200))
                if resp.headers.get("ETag"):
                    meta["etag"] = resp.headers.get("ETag")
                if resp.headers.get("Last-Modified"):
                    meta["last_modified"] = resp.headers.get("Last-Modified")

                if status_code == 206:
                    c_start, c_total = _parse_content_range(resp.headers.get("Content-Range"))
                    if c_start is not None and c_start != offset:
                        offset = 0
                        mode = "wb"
                    else:
                        mode = "ab"
                    if c_total is not None:
                        total_bytes = c_total
                    else:
                        cl = resp.headers.get("Content-Length")
                        if cl and cl.isdigit():
                            total_bytes = offset + int(cl)
                else:
                    offset = 0
                    mode = "wb"
                    cl = resp.headers.get("Content-Length")
                    if cl and cl.isdigit():
                        total_bytes = int(cl)

                if total_bytes is not None and total_bytes > MAX_DRIVER_DOWNLOAD_BYTES:
                    raise HarnessSecurityError("Paquet pilote trop volumineux (> 64 Mo).")

                written_now = 0
                with part_path.open(mode) as fh:
                    while True:
                        chunk = resp.read(max(4096, int(chunk_size)))
                        if not chunk:
                            break
                        if offset + written_now + len(chunk) > MAX_DRIVER_DOWNLOAD_BYTES:
                            raise HarnessSecurityError("Taille maximale de téléchargement dépassée (64 Mo).")
                        fh.write(chunk)
                        fh.flush()
                        written_now += len(chunk)
                        _save_meta("downloading", offset + written_now, total_bytes, attempt)

                cur_size = part_path.stat().st_size if part_path.is_file() else 0
                if total_bytes is not None and cur_size < total_bytes:
                    last_err = f"Transfert interrompu à {cur_size}/{total_bytes} octets."
                    _save_meta("interrupted", cur_size, total_bytes, attempt, last_err)
                    if attempt < max_retries:
                        time.sleep(min(1.0, 0.1 * attempt))
                        continue
                    break
                completed = True
                break
        except urllib.error.HTTPError as herr:
            cur_size = part_path.stat().st_size if part_path.is_file() else 0
            if herr.code == 416:
                _, c_total = _parse_content_range(herr.headers.get("Content-Range"))
                if c_total is not None and cur_size == c_total and cur_size > 0:
                    total_bytes = c_total
                    completed = True
                    break
                part_path.unlink(missing_ok=True)
                last_err = "Plage HTTP 416 invalide ; réinitialisation."
            elif herr.code in (429, 500, 502, 503, 504):
                last_err = f"Erreur HTTP temporaire {herr.code}"
            else:
                _save_meta("failed", cur_size, total_bytes, attempt, f"HTTP {herr.code}: {herr.reason}")
                raise ValueError(f"Échec téléchargement HTTP {herr.code} ({herr.reason}).") from None
            _save_meta("interrupted", cur_size, total_bytes, attempt, last_err)
        except (urllib.error.URLError, http.client.IncompleteRead, TimeoutError, OSError) as net_err:
            cur_size = part_path.stat().st_size if part_path.is_file() else 0
            last_err = str(net_err)
            _save_meta("interrupted", cur_size, total_bytes, attempt, last_err)
        if attempt < max_retries:
            time.sleep(min(1.0, 0.1 * attempt))

    cur_size = part_path.stat().st_size if part_path.is_file() else 0
    if not completed:
        return {
            "ok": False,
            "status": "interrupted",
            "resumable": part_path.is_file(),
            "resumed": was_resumed,
            "filename": safe_name,
            "part_path": str(part_path),
            "bytes_downloaded": cur_size,
            "total_bytes": total_bytes,
            "progress_pct": round((cur_size / total_bytes) * 100.0, 1) if (total_bytes and total_bytes > 0) else None,
            "attempts": attempts_done,
            "error": last_err or "Téléchargement interrompu (reprise possible avec Range: bytes=...).",
        }

    actual_sha = _sha256_file(part_path)
    if exp_hash and actual_sha.lower() != exp_hash:
        part_path.unlink(missing_ok=True)
        _save_meta("checksum_mismatch", 0, total_bytes, attempts_done, "SHA-256 mismatch")
        raise HarnessSecurityError(
            f"Vérification SHA-256 échouée pour {safe_name} (attendu {exp_hash[:12]}…, reçu {actual_sha[:12]}…)."
        )

    part_path.replace(final_path)
    final_size = final_path.stat().st_size
    _save_meta("completed", final_size, final_size, attempts_done, "", actual_sha)
    return {
        "ok": True,
        "status": "completed",
        "already_exists": False,
        "resumed": was_resumed,
        "initial_offset": initial_offset,
        "filename": safe_name,
        "path": str(final_path),
        "bytes_downloaded": final_size,
        "total_bytes": final_size,
        "progress_pct": 100.0,
        "sha256": actual_sha,
        "attempts": attempts_done,
    }


def _normalize_archive_raw_name(raw_member_name: str) -> str:
    rel = str(raw_member_name or "").replace("\\", "/")
    while rel.startswith("./"):
        rel = rel[2:]
    return rel


def _detect_single_root_prefix(names: list[str]) -> str:
    cleaned = [_normalize_archive_raw_name(n) for n in names]
    if not cleaned or not all("/" in n for n in cleaned):
        return ""
    first_segs = {n.split("/", 1)[0] for n in cleaned}
    if len(first_segs) != 1:
        return ""
    root_seg = next(iter(first_segs))
    if not root_seg or root_seg in (".", "..") or ":" in root_seg:
        return ""
    return f"{root_seg}/"


def _safe_extract_member_rel(raw_member_name: str, common_prefix: str = "") -> str:
    if "\x00" in str(raw_member_name or ""):
        raise HarnessSecurityError(f"Caractère nul interdit dans l'archive : {raw_member_name}")
    rel = _normalize_archive_raw_name(raw_member_name)
    if not rel:
        return ""
    if rel.startswith("/") or (len(rel) >= 2 and rel[1] == ":"):
        raise HarnessSecurityError(f"Chemin absolu interdit dans l'archive : {raw_member_name}")
    raw_parts = [p for p in rel.split("/") if p]
    if any(p in ("..", ".") for p in raw_parts):
        raise HarnessSecurityError(f"Traversée Zip-Slip détectée dans l'archive : {raw_member_name}")
    if common_prefix and rel.startswith(common_prefix):
        rel = rel[len(common_prefix):]
    rel = rel.strip("/")
    if not rel:
        return ""
    parts = [p for p in rel.split("/") if p]
    if any(p in ("..", ".") for p in parts):
        raise HarnessSecurityError(f"Traversée Zip-Slip détectée dans l'archive : {raw_member_name}")
    return "/".join(parts)


def install_driver_package(
    package_filename: str,
    *,
    addon_id: str = "",
    sensor_id: str = "",
    zone_code: str = "PLOT-1",
    protocol: str = "",
    enable: bool = False,
    db: Any = None,
    downloads_root: Path | None = None,
    addons_root: Path | None = None,
    office_root: Path | None = None,
) -> dict[str, Any]:
    """Validate and install a downloaded driver package from ``downloads/`` into ``Addons/<addon_id>/``."""
    droot = _default_downloads_root(downloads_root).resolve()
    aroot = _default_addons_root(addons_root).resolve()
    oroot = _default_office_root(office_root).resolve()

    pkg_path = resolve_safe_path(droot, str(package_filename or ""))
    if not pkg_path.is_file():
        raise FileNotFoundError(f"Paquet pilote introuvable dans downloads/ : {package_filename}")

    raw_aid = str(addon_id or "").strip().lower()
    if not raw_aid:
        stem = pkg_path.name.split(".")[0]
        raw_aid = re.sub(r"[^a-z0-9_]+", "_", stem.lower()).strip("_") or "soil_driver"
        if not raw_aid[0].isalpha():
            raw_aid = f"drv_{raw_aid}"
    aid = validate_addon_id(raw_aid)
    target_dir = resolve_safe_path(aroot, aid)
    target_dir.mkdir(parents=True, exist_ok=True)
    (target_dir / "backend").mkdir(exist_ok=True)
    (target_dir / "frontend").mkdir(exist_ok=True)

    extracted_files: list[str] = []
    low_name = pkg_path.name.lower()

    if low_name.endswith(".zip"):
        with zipfile.ZipFile(pkg_path, "r") as zf:
            infos = zf.infolist()
            total_uncomp = sum(max(0, int(zi.file_size)) for zi in infos)
            if total_uncomp > MAX_ARCHIVE_UNCOMPRESSED_BYTES:
                raise HarnessSecurityError("Archive ZIP décompressée trop volumineuse (> 16 Mo).")
            non_dir_names = [zi.filename for zi in infos if not zi.is_dir()]
            prefix = _detect_single_root_prefix(non_dir_names)
            for zi in infos:
                if ((zi.external_attr >> 16) & 0o170000) == 0o120000:
                    raise HarnessSecurityError(f"Lien symbolique interdit dans le ZIP : {zi.filename}")
                if zi.is_dir():
                    _safe_extract_member_rel(zi.filename, prefix)
                    continue
                rel = _safe_extract_member_rel(zi.filename, prefix)
                if not rel:
                    continue
                dest = resolve_safe_path(target_dir, rel)
                if dest.suffix.lower() not in ALLOWED_ADDON_EXTS:
                    raise HarnessSecurityError(f"Extension non autorisée dans le paquet pilote : {rel}")
                dest.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(zi, "r") as src, dest.open("wb") as out_f:
                    shutil.copyfileobj(src, out_f)
                extracted_files.append(rel)

    elif low_name.endswith((".tar.gz", ".tgz", ".tar")):
        mode = "r:gz" if low_name.endswith((".tar.gz", ".tgz")) else "r:"
        with tarfile.open(pkg_path, mode) as tf:
            members = tf.getmembers()
            total_uncomp = sum(max(0, int(m.size)) for m in members if m.isfile())
            if total_uncomp > MAX_ARCHIVE_UNCOMPRESSED_BYTES:
                raise HarnessSecurityError("Archive TAR décompressée trop volumineuse (> 16 Mo).")
            file_names = [m.name for m in members if m.isfile()]
            prefix = _detect_single_root_prefix(file_names)
            for m in members:
                if m.issym() or m.islnk() or not (m.isfile() or m.isdir()):
                    if not m.isdir():
                        raise HarnessSecurityError(f"Entrée dangereuse/lien interdit dans l'archive : {m.name}")
                    continue
                if m.isdir():
                    _safe_extract_member_rel(m.name, prefix)
                    continue
                rel = _safe_extract_member_rel(m.name, prefix)
                if not rel:
                    continue
                dest = resolve_safe_path(target_dir, rel)
                if dest.suffix.lower() not in ALLOWED_ADDON_EXTS:
                    raise HarnessSecurityError(f"Extension non autorisée dans le paquet pilote : {rel}")
                dest.parent.mkdir(parents=True, exist_ok=True)
                fobj = tf.extractfile(m)
                if fobj is not None:
                    with fobj, dest.open("wb") as out_f:
                        shutil.copyfileobj(fobj, out_f)
                    extracted_files.append(rel)

    elif low_name.endswith(".json"):
        spec = json.loads(pkg_path.read_text(encoding="utf-8"))
        if not isinstance(spec, dict):
            raise ValueError("Descripteur JSON de pilote invalide.")
        proto_val = str(protocol or spec.get("protocol") or "wifi").lower()
        drv_name = str(spec.get("name") or aid)
        backend_code = str(spec.get("backend_code") or "").strip()
        if not backend_code:
            backend_code = (
                f'"""Soil sensor driver addon ({proto_val})."""\n'
                "def handle(action: str, params: dict, sdk) -> dict:\n"
                "    act = str(action or 'summary').strip()\n"
                "    if act in ('summary', 'read', 'poll'):\n"
                "        return {'addon_id': %r, 'protocol': %r, 'status': 'ready', 'metrics': []}\n"
                "    raise ValueError(f'Action inconnue : {act}')\n"
            ) % (aid, proto_val)
        write_addon_file(aid, "backend/handler.py", backend_code, addons_root=aroot)
        extracted_files.append("backend/handler.py")
        if spec.get("frontend_code"):
            write_addon_file(aid, "frontend/index.js", str(spec["frontend_code"]), addons_root=aroot)
            extracted_files.append("frontend/index.js")
        cfg_txt = _format_config_cfg(
            addon_id=aid,
            name=drv_name,
            name_ar=str(spec.get("name_ar") or drv_name),
            description=str(spec.get("description") or f"Pilote capteur sol ({proto_val})"),
            category="driver",
            enabled=bool(enable),
            slot=str(spec.get("slot") or "page:soil"),
            icon="tools",
            theme="surface",
            scopes=["soil"],
        ) + f"protocol = {proto_val}\n"
        write_addon_file(aid, "config.cfg", cfg_txt, addons_root=aroot)
        extracted_files.append("config.cfg")

    elif low_name.endswith(".py"):
        code_txt = pkg_path.read_text(encoding="utf-8")
        write_addon_file(aid, "backend/handler.py", code_txt, addons_root=aroot)
        extracted_files.append("backend/handler.py")
    else:
        raise ValueError(
            "Ce fichier doit être installé manuellement côté OS (.inf/.bin) ou fourni en archive .zip/.tar.gz/.json/.py."
        )

    if not (target_dir / "backend" / "__init__.py").is_file():
        write_addon_file(aid, "backend/__init__.py", "", addons_root=aroot)
    if not (target_dir / "backend" / "handler.py").is_file():
        write_addon_file(aid, "backend/handler.py", _HANDLER_TEMPLATE.format(addon_id=aid), addons_root=aroot)
        extracted_files.append("backend/handler.py")
    if not (target_dir / "frontend" / "index.js").is_file():
        driver_js = (
            "(function () {\n"
            "  'use strict';\n"
            "  if (!window.GT || !GT.addons) return;\n"
            f"  GT.addons.register('{aid}', {{\n"
            "    load: function (_meta, ctx) { return (ctx && ctx.callAddon) ? ctx.callAddon('summary', {}) : {}; },\n"
            "    renderPanel: function (_slot, ctx) {\n"
            "      var meta = (ctx && ctx.addon) || {};\n"
            "      var d = (ctx && ctx.data) || {};\n"
            "      return GT.addons.renderFunctionPanel({ addon: meta, title: meta.name || meta.id, body: '<pre class=\"gt-addon-pre\">' + GT.esc(JSON.stringify(d)) + '</pre>' });\n"
            "    },\n"
            "    renderPage: function (host, data, ctx) {\n"
            "      var meta = (ctx && ctx.addon) || {};\n"
            "      host.innerHTML = GT.addons.renderFunctionPanel({ addon: meta, title: meta.name || meta.id, body: '<pre class=\"gt-addon-pre\">' + GT.esc(JSON.stringify(data || {})) + '</pre>' });\n"
            "    },\n"
            "  });\n"
            "})();\n"
        )
        write_addon_file(aid, "frontend/index.js", driver_js, addons_root=aroot)
        extracted_files.append("frontend/index.js")
    if not (target_dir / "config.cfg").is_file():
        proto_val = str(protocol or ("lora" if "lora" in aid else ("cable" if "modbus" in aid or "cable" in aid else "wifi")))
        cfg_txt = _format_config_cfg(
            addon_id=aid,
            name=aid.replace("_", " ").title(),
            description=f"Pilote capteur sol ({proto_val}) installé depuis {pkg_path.name}",
            category="driver",
            enabled=bool(enable),
            slot="page:soil",
            icon="tools",
            theme="surface",
            scopes=["soil"],
        ) + f"protocol = {proto_val}\n"
        write_addon_file(aid, "config.cfg", cfg_txt, addons_root=aroot)
        extracted_files.append("config.cfg")
    elif enable:
        cp = configparser.ConfigParser()
        cp.read(target_dir / "config.cfg", encoding="utf-8")
        if "addon" in cp:
            cp["addon"]["enabled"] = "true"
            buf = io.StringIO()
            cp.write(buf)
            write_addon_file(aid, "config.cfg", buf.getvalue(), addons_root=aroot)

    verify_res = verify_addon(aid, addons_root=aroot)
    test_res = test_addon(aid, addons_root=aroot, core_db=db, office_root=oroot)

    sensors_updated = 0
    if db is not None and test_res.get("ok"):
        try:
            cp = configparser.ConfigParser()
            cp.read(target_dir / "config.cfg", encoding="utf-8")
            drv_proto = str(protocol or cp.get("addon", "protocol", fallback="wifi")).strip().lower()
            now_iso = _utcnow_iso()
            if sensor_id:
                cur = db.con.execute(
                    "UPDATE soil_sensors SET driver_status='installed', driver_addon_id=?, updated_at=? WHERE LOWER(sensor_id)=LOWER(?)",
                    (aid, now_iso, str(sensor_id).strip()),
                )
                sensors_updated += cur.rowcount
            else:
                cur = db.con.execute(
                    "UPDATE soil_sensors SET driver_status='installed', driver_addon_id=?, updated_at=? WHERE LOWER(protocol)=LOWER(?) AND (driver_addon_id IS NULL OR driver_addon_id='')",
                    (aid, now_iso, drv_proto),
                )
                sensors_updated += cur.rowcount
            db.con.commit()
        except Exception:  # noqa: BLE001
            pass

    return {
        "ok": bool(verify_res.get("ok") and test_res.get("ok")),
        "addon_id": aid,
        "package_filename": pkg_path.name,
        "extracted_files": extracted_files,
        "enabled": bool(enable),
        "zone_code": zone_code,
        "sensors_updated": sensors_updated,
        "verify": verify_res,
        "test": test_res,
    }
