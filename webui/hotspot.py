"""Découverte réseau (LAN / Hotspot Windows) et pilotage sécurisé du point d'accès."""
from __future__ import annotations

import ipaddress
import json
import os
import re
import secrets
import socket
import subprocess
import sys
from urllib.parse import urlparse

HOTSPOT_GATEWAY_IP = "192.168.137.1"
_WIN_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def validate_ssid(ssid: str) -> str:
    clean = str(ssid or "").strip()
    if not clean:
        raise ValueError("Le nom Wi-Fi (SSID) du hotspot est obligatoire.")
    if len(clean.encode("utf-8")) > 32:
        raise ValueError("Le nom Wi-Fi (SSID) ne doit pas dépasser 32 octets.")
    if any(ord(ch) < 32 for ch in clean):
        raise ValueError("Le nom Wi-Fi (SSID) contient des caractères invalides.")
    return clean


def validate_hotspot_password(password: str) -> str:
    clean = str(password or "").strip()
    if len(clean) < 8 or len(clean) > 63:
        raise ValueError("Le mot de passe Wi-Fi du hotspot doit contenir entre 8 et 63 caractères.")
    if any(ord(ch) < 32 for ch in clean):
        raise ValueError("Le mot de passe Wi-Fi contient des caractères invalides.")
    return clean


def validate_public_url(url: str) -> str:
    clean = str(url or "").strip().rstrip("/")
    if not clean:
        return ""
    parsed = urlparse(clean)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("URL publique invalide (doit commencer par https:// ou http://).")
    return clean


def generate_random_hotspot_password(length: int = 12) -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789"
    return "".join(secrets.choice(alphabet) for _ in range(max(10, int(length))))


def _is_usable_lan_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.IPv4Address(ip_str)
    except ValueError:
        return False
    if ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_unspecified:
        return False
    return True


def _gateway_from_text(text: str) -> str:
    """Extract the first usable IPv4 default-gateway address from OS output."""
    for line in str(text or "").splitlines():
        low = line.lower()
        if not (
            "gateway" in low
            or "passerelle" in low
            or "default via" in low
            or "بوابة" in low
        ):
            continue
        match = re.search(r"(\d{1,3}(?:\.\d{1,3}){3})", line)
        if match and _is_usable_lan_ip(match.group(1)):
            return match.group(1)
    return ""


def get_default_gateway() -> str:
    """Return the OS default gateway (the modem/router LAN address), or ``""``."""
    if sys.platform == "win32":
        try:
            out = subprocess.check_output(
                ["ipconfig"],
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=2,
                creationflags=_WIN_NO_WINDOW,
            )
            gateway = _gateway_from_text(out)
            if gateway:
                return gateway
        except (OSError, subprocess.SubprocessError):
            pass
    else:
        try:
            out = subprocess.check_output(
                ["ip", "route"],
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=2,
            )
            gateway = _gateway_from_text(out)
            if gateway:
                return gateway
        except (OSError, subprocess.SubprocessError):
            pass
    return ""


def suggest_internet_url(port: int, bind_mode: str = "lan", public_url: str = "") -> str:
    """Build an Internet / remote URL automatically.

    A configured public URL always wins. Otherwise, use the PC's primary LAN IP
    so that devices on the network connect to this machine, not the router.
    Never return the router/modem default gateway (e.g. 192.168.x.1) as an endpoint,
    because the server runs on this PC, not on the router.
    """
    pub = str(public_url or "").strip().rstrip("/")
    if pub:
        return pub
    if str(bind_mode or "lan").strip().lower() == "localhost":
        return ""
    p = max(1024, min(65535, int(port or 8766)))
    lan_ips = _collect_local_ipv4s()
    if lan_ips:
        return f"http://{lan_ips[0]}:{p}"
    gateway = get_default_gateway()
    if not gateway:
        return ""
    return f"http://{gateway}:{p}"


def _collect_local_ipv4s() -> list[str]:
    ips: list[str] = []

    def _add(val: str) -> None:
        if val not in ips and _is_usable_lan_ip(val):
            ips.append(val)

    # 1. Socket outbound probe (donne l'IP LAN principale sans aucun paquet envoyé)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(0.25)
            sock.connect(("192.0.2.1", 80))
            _add(sock.getsockname()[0])
    except OSError:
        pass

    # 2. Résolution du nom d'hôte
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            _add(str(info[4][0]))
    except OSError:
        pass

    # 3. Interfaces OS (Windows ipconfig / Linux ip -4 addr)
    if sys.platform == "win32":
        try:
            out = subprocess.check_output(
                ["ipconfig"],
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=2,
                creationflags=_WIN_NO_WINDOW,
            )
            for match in re.findall(r"(?:IPv4[^:\n]*|Adresse IPv4[^:\n]*):\s*([0-9]+\.[0-9]+\.[0-9]+\.[0-9]+)", out):
                _add(match.strip())
        except (OSError, subprocess.SubprocessError):
            pass
    else:
        try:
            out = subprocess.check_output(
                ["ip", "-4", "-o", "addr", "show"],
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=2,
            )
            for line in out.splitlines():
                m = re.search(r"\binet\s+([0-9]+\.[0-9]+\.[0-9]+\.[0-9]+)/", line)
                if m:
                    _add(m.group(1))
        except (OSError, subprocess.SubprocessError):
            pass

    return ips


def discover_network_endpoints(port: int, bind_mode: str = "lan", public_url: str = "") -> dict:
    p = max(1024, min(65535, int(port or 8766)))
    pub = str(public_url or "").strip().rstrip("/")
    if bind_mode == "localhost":
        urls = [f"http://127.0.0.1:{p}"]
        if pub:
            urls.append(pub)
        return {
            "hotspot": None,
            "lan": [],
            "localhost": f"http://127.0.0.1:{p}",
            "public": pub or None,
            "all": urls,
        }

    all_ips = _collect_local_ipv4s()
    hotspot_url = f"http://{HOTSPOT_GATEWAY_IP}:{p}" if HOTSPOT_GATEWAY_IP in all_ips else None
    lan_urls = [
        f"http://{ip}:{p}"
        for ip in all_ips
        if ip != HOTSPOT_GATEWAY_IP
    ]
    combined: list[str] = []
    if hotspot_url:
        combined.append(hotspot_url)
    combined.extend(lan_urls)
    if pub and pub not in combined:
        combined.append(pub)
    if not combined:
        combined.append(f"http://127.0.0.1:{p}")
    return {
        "hotspot": hotspot_url,
        "lan": lan_urls,
        "localhost": f"http://127.0.0.1:{p}",
        "public": pub or None,
        "all": combined,
    }


def _run_winrt_hotspot_ps(script: str, extra_env: dict[str, str] | None = None) -> dict:
    if sys.platform != "win32":
        return {
            "supported": False,
            "active": HOTSPOT_GATEWAY_IP in _collect_local_ipv4s(),
            "ip": HOTSPOT_GATEWAY_IP if HOTSPOT_GATEWAY_IP in _collect_local_ipv4s() else None,
            "client_count": 0,
            "message": "Le pilotage automatique du point d'accès est disponible sous Windows 10/11.",
        }
    env = dict(os.environ)
    if extra_env:
        env.update(extra_env)
    cmd = [
        "powershell.exe",
        "-NoProfile",
        "-NonInteractive",
        "-ExecutionPolicy",
        "Bypass",
        "-Command",
        script,
    ]
    try:
        res = subprocess.run(
            cmd,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=10,
            shell=False,
            creationflags=_WIN_NO_WINDOW,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return {
            "supported": False,
            "active": False,
            "ip": None,
            "client_count": 0,
            "message": f"Point d'accès Wi-Fi indisponible : {exc}",
        }
    raw = (res.stdout or "").strip()
    if raw:
        for line in reversed(raw.splitlines()):
            line = line.strip()
            if line.startswith("{") and line.endswith("}"):
                try:
                    parsed = json.loads(line)
                    return {
                        "supported": bool(parsed.get("supported", True)),
                        "active": bool(parsed.get("active", False)),
                        "state": str(parsed.get("state") or ""),
                        "ssid": str(parsed.get("ssid") or ""),
                        "client_count": int(parsed.get("client_count") or 0),
                        "ip": HOTSPOT_GATEWAY_IP if parsed.get("active") else None,
                        "message": str(parsed.get("message") or ""),
                    }
                except ValueError:
                    pass
    err = (res.stderr or "").strip() or "Statut hotspot indisponible."
    return {
        "supported": False,
        "active": HOTSPOT_GATEWAY_IP in _collect_local_ipv4s(),
        "ip": HOTSPOT_GATEWAY_IP if HOTSPOT_GATEWAY_IP in _collect_local_ipv4s() else None,
        "client_count": 0,
        "message": err[:240],
    }


_PS_STATUS_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
try {
  Add-Type -AssemblyName System.Runtime.WindowsRuntime
  $asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
  function Await($WinRtTask, $ResultType) {
    $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
    $netTask = $asTask.Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    $netTask.Result
  }
  $connProfile = [Windows.Networking.Connectivity.NetworkInformation,Windows.Networking.Connectivity,ContentType=WindowsRuntime]::GetInternetConnectionProfile()
  if ($null -eq $connProfile) {
    $profiles = [Windows.Networking.Connectivity.NetworkInformation,Windows.Networking.Connectivity,ContentType=WindowsRuntime]::GetConnectionProfiles()
    if ($profiles.Count -gt 0) { $connProfile = $profiles[0] }
  }
  if ($null -eq $connProfile) {
    @{ supported=$false; active=$false; state='no_profile'; client_count=0; message="Aucun adaptateur réseau actif détecté pour le hotspot." } | ConvertTo-Json -Compress
    exit 0
  }
  $mgr = [Windows.Networking.NetworkOperators.NetworkOperatorTetheringManager,Windows.Networking.NetworkOperators,ContentType=WindowsRuntime]::CreateFromConnectionProfile($connProfile)
  $cfg = $mgr.GetCurrentAccessPointConfiguration()
  $st = $mgr.TetheringOperationalState.ToString()
  @{
    supported=$true
    active=($st -eq 'On')
    state=$st
    ssid=$cfg.Ssid
    client_count=$mgr.ClientCount
    message=""
  } | ConvertTo-Json -Compress
} catch {
  @{ supported=$false; active=$false; state='error'; client_count=0; message=$_.Exception.Message } | ConvertTo-Json -Compress
}
"""


_PS_START_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
try {
  Add-Type -AssemblyName System.Runtime.WindowsRuntime
  $asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
  function Await($WinRtTask, $ResultType) {
    $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
    $netTask = $asTask.Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    $netTask.Result
  }
  $connProfile = [Windows.Networking.Connectivity.NetworkInformation,Windows.Networking.Connectivity,ContentType=WindowsRuntime]::GetInternetConnectionProfile()
  if ($null -eq $connProfile) {
    $profiles = [Windows.Networking.Connectivity.NetworkInformation,Windows.Networking.Connectivity,ContentType=WindowsRuntime]::GetConnectionProfiles()
    if ($profiles.Count -gt 0) { $connProfile = $profiles[0] }
  }
  if ($null -eq $connProfile) {
    @{ supported=$false; active=$false; state='no_profile'; message="Impossible de démarrer : aucun profil réseau disponible." } | ConvertTo-Json -Compress
    exit 0
  }
  $mgr = [Windows.Networking.NetworkOperators.NetworkOperatorTetheringManager,Windows.Networking.NetworkOperators,ContentType=WindowsRuntime]::CreateFromConnectionProfile($connProfile)
  $cfg = $mgr.GetCurrentAccessPointConfiguration()
  if ($env:GT_HS_SSID) { $cfg.Ssid = $env:GT_HS_SSID }
  if ($env:GT_HS_PASS) { $cfg.Passphrase = $env:GT_HS_PASS }
  $null = Await ($mgr.ConfigureAccessPointAsync($cfg)) ([Windows.Networking.NetworkOperators.TetheringOperationStatus])
  if ($mgr.TetheringOperationalState.ToString() -ne 'On') {
    $res = Await ($mgr.StartTetheringAsync()) ([Windows.Networking.NetworkOperators.NetworkOperatorTetheringOperationResult])
    if ($res.Status.ToString() -ne 'Success') {
      @{ supported=$true; active=$false; state=$res.Status.ToString(); ssid=$cfg.Ssid; message=$res.AdditionalErrorMessage } | ConvertTo-Json -Compress
      exit 0
    }
  }
  @{ supported=$true; active=($mgr.TetheringOperationalState.ToString() -eq 'On'); state=$mgr.TetheringOperationalState.ToString(); ssid=$cfg.Ssid; client_count=$mgr.ClientCount; message="Point d'accès Wi-Fi actif." } | ConvertTo-Json -Compress
} catch {
  @{ supported=$false; active=$false; state='error'; message=$_.Exception.Message } | ConvertTo-Json -Compress
}
"""


_PS_STOP_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
try {
  Add-Type -AssemblyName System.Runtime.WindowsRuntime
  $asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
  function Await($WinRtTask, $ResultType) {
    $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
    $netTask = $asTask.Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    $netTask.Result
  }
  $connProfile = [Windows.Networking.Connectivity.NetworkInformation,Windows.Networking.Connectivity,ContentType=WindowsRuntime]::GetInternetConnectionProfile()
  if ($null -eq $connProfile) {
    $profiles = [Windows.Networking.Connectivity.NetworkInformation,Windows.Networking.Connectivity,ContentType=WindowsRuntime]::GetConnectionProfiles()
    if ($profiles.Count -gt 0) { $connProfile = $profiles[0] }
  }
  if ($null -eq $connProfile) {
    @{ supported=$false; active=$false; state='no_profile'; message="Aucun profil réseau actif." } | ConvertTo-Json -Compress
    exit 0
  }
  $mgr = [Windows.Networking.NetworkOperators.NetworkOperatorTetheringManager,Windows.Networking.NetworkOperators,ContentType=WindowsRuntime]::CreateFromConnectionProfile($connProfile)
  if ($mgr.TetheringOperationalState.ToString() -eq 'On') {
    $null = Await ($mgr.StopTetheringAsync()) ([Windows.Networking.NetworkOperators.NetworkOperatorTetheringOperationResult])
  }
  @{ supported=$true; active=($mgr.TetheringOperationalState.ToString() -eq 'On'); state=$mgr.TetheringOperationalState.ToString(); client_count=0; message="Point d'accès Wi-Fi arrêté." } | ConvertTo-Json -Compress
} catch {
  @{ supported=$false; active=$false; state='error'; message=$_.Exception.Message } | ConvertTo-Json -Compress
}
"""


def get_hotspot_status() -> dict:
    return _run_winrt_hotspot_ps(_PS_STATUS_SCRIPT)


def start_hotspot(ssid: str, password: str) -> dict:
    clean_ssid = validate_ssid(ssid)
    clean_pass = validate_hotspot_password(password)
    return _run_winrt_hotspot_ps(
        _PS_START_SCRIPT,
        extra_env={"GT_HS_SSID": clean_ssid, "GT_HS_PASS": clean_pass},
    )


def stop_hotspot() -> dict:
    return _run_winrt_hotspot_ps(_PS_STOP_SCRIPT)
