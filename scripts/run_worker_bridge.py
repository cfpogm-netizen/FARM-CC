"""Headless launcher for the real server's mobile bridge (no Qt GUI).

Starts the mobile companion server (MobileBridgeManager) against the REAL herd
database so the tablet can pair and pull daily jobs (incl. milk collection).

Usage:
    python run_worker_bridge.py [port] [bind]
        port  default 8766
        bind  default 0.0.0.0  (use 127.0.0.1 for local-only)

Endpoints served:
    GET  /api/mobile/health
    POST /api/worker/register, /sync, /special_done, /milk_log, ...
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.core.db import DB
from backend.api import FarmApi
from backend.servers.mobile_server import MobileBridgeManager


def main() -> int:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8766
    bind = sys.argv[2] if len(sys.argv) > 2 else "0.0.0.0"
    bind_mode = "localhost" if bind in ("127.0.0.1", "localhost") else "lan"

    db = DB()  # real herd DB (Data/troupeau.db)
    api = FarmApi(db)

    # Enable + configure the bridge, then start it.
    db.set_setting("mobile_bridge_enabled", 1)
    db.set_setting("mobile_bridge_port", port)
    db.set_setting("mobile_bridge_bind", bind_mode)

    mgr = MobileBridgeManager(db, api)  # dispatch=None → thread-safe call_lock
    status = mgr.sync_from_settings()

    n_cows = 0
    try:
        n_cows = len(db.con.execute("SELECT id FROM cows").fetchall())
    except Exception:
        pass

    print("=" * 60)
    print(" Caw Farm — worker mobile bridge (headless)")
    print("=" * 60)
    print(f"  DB          : {db.path}")
    print(f"  Cows in herd: {n_cows}")
    print(f"  Bind host   : {mgr.bind_host or bind}")
    print(f"  Port        : {mgr.port or port}")
    print(f"  Running     : {mgr.running}")
    if mgr.last_error:
        print(f"  Last error  : {mgr.last_error}")
    print(f"  Health URL  : http://127.0.0.1:{mgr.port or port}/api/mobile/health")
    print("  Press Ctrl+C to stop.")
    print("=" * 60, flush=True)

    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        print("\nStopping bridge…")
        mgr.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())