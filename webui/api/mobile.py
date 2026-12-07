"""MobileMixin — Phase 6 — Connectivité mobile.

Extrait de ``webui/api.py`` (comportement inchangé) ; helpers de niveau
module importés depuis ``_core``.
"""
from __future__ import annotations

from ._core import expose, json


class MobileMixin:
    """Phase 6 — Connectivité mobile."""
    # ======================================================= Phase 6: Connectivité Mobile
    def _build_pairing_qr_payload(self, cfg: dict, code: str, expires_at: str,
                                  connection_type: str = "both") -> dict:
        from webui import hotspot, qr_svg
        port = int(cfg.get("mobile_bridge_port") or 8766)
        bind_mode = str(cfg.get("mobile_bridge_bind") or "lan")
        pub = str(cfg.get("mobile_public_url") or "")
        endpoints = hotspot.discover_network_endpoints(port, bind_mode=bind_mode, public_url=pub)
        ctype = str(connection_type or "both").strip().lower()
        if ctype not in {"both", "local", "internet"}:
            ctype = "both"
        gateway = str(cfg.get("mobile_gateway_url") or pub or "").strip().rstrip("/")
        if not gateway:
            gateway = hotspot.suggest_internet_url(port, bind_mode=bind_mode, public_url=pub)
        local_urls: list[str] = []
        if endpoints.get("hotspot"):
            local_urls.append(str(endpoints["hotspot"]))
        local_urls.extend(str(u) for u in (endpoints.get("lan") or []))
        all_urls = list(endpoints.get("all") or [])
        if gateway and gateway not in all_urls:
            all_urls.append(gateway)
        if ctype == "local":
            urls = local_urls
        elif ctype == "internet":
            urls = []
            if gateway:
                urls.append(gateway)
            for u in local_urls:
                if u not in urls:
                    urls.append(u)
        else:
            urls = all_urls
        payload = {
            "v": 1,
            "app": "animals_farm",
            "farm": str(cfg.get("farm_name") or "Animals farm"),
            "farm_id": self._ensure_farm_id(cfg),
            "urls": urls,
            "connection_type": ctype,
            "gateway_url": gateway or None,
            "ssid": str(cfg.get("mobile_hotspot_ssid") or "Troupeau_Ferme"),
            "code": code,
            "expires_at": expires_at,
        }
        hs_pass = str(cfg.get("mobile_hotspot_password") or "")
        if hs_pass:
            payload["wifi_pass"] = hs_pass
        svg = qr_svg.make_qr_svg(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), size=260)
        return {
            "code": code,
            "expires_at": expires_at,
            "qr_svg": svg,
            "urls": urls,
            "gateway_url": gateway or None,
            "connection_type": ctype,
        }

    def _bridge_status(self, cfg: dict) -> dict:
        from webui import hotspot
        hook = self.hooks.get("mobile_bridge_status")
        if callable(hook):
            return hook()
        port = int(cfg.get("mobile_bridge_port") or 8766)
        bind_mode = str(cfg.get("mobile_bridge_bind") or "lan")
        pub = str(cfg.get("mobile_public_url") or "")
        return {
            "running": False,
            "enabled": bool(int(cfg.get("mobile_bridge_enabled", 0) or 0)),
            "bind_mode": bind_mode,
            "port": port,
            "public_url": pub,
            "last_error": "",
            "endpoints": hotspot.discover_network_endpoints(port, bind_mode=bind_mode, public_url=pub),
        }

    @expose
    def mobile_connectivity_state(self) -> dict:
        from webui import hotspot
        cfg = self._cfg()
        pairing = self.db.active_mobile_pairing_session()
        pairing_view = None
        if pairing is not None:
            pairing_view = {
                **self._build_pairing_qr_payload(
                    cfg,
                    pairing["code"],
                    pairing["expires_at"],
                    pairing.get("connection_type") or "both",
                ),
                "ttl_seconds": pairing.get("ttl_seconds", 0),
            }
        gateway_url = str(cfg.get("mobile_gateway_url") or cfg.get("mobile_public_url") or "").strip()
        auto_gateway_url = hotspot.suggest_internet_url(
            int(cfg.get("mobile_bridge_port") or 8766),
            bind_mode=str(cfg.get("mobile_bridge_bind") or "lan"),
            public_url=str(cfg.get("mobile_public_url") or ""),
        )
        if not gateway_url:
            gateway_url = auto_gateway_url
        return {
            "enabled": bool(int(cfg.get("mobile_bridge_enabled", 0) or 0)),
            "agent_enabled": bool(int(cfg.get("mobile_agent_enabled", 1) or 0)),
            "agent_valid_scopes": list(getattr(self.db, "AGENT_VALID_SCOPES", ())),
            "farm_id": self._ensure_farm_id(cfg),
            "farm_name": str(cfg.get("farm_name") or "Animals farm"),
            "bind_mode": str(cfg.get("mobile_bridge_bind") or "lan"),
            "port": int(cfg.get("mobile_bridge_port") or 8766),
            "public_url": str(cfg.get("mobile_public_url") or ""),
            "gateway_url": gateway_url,
            "auto_gateway_url": auto_gateway_url,
            "has_access_password": self.db.has_mobile_access_password(),
            "hotspot_ssid": str(cfg.get("mobile_hotspot_ssid") or "Troupeau_Ferme"),
            "has_hotspot_password": bool(str(cfg.get("mobile_hotspot_password") or "")),
            "hotspot_password": str(cfg.get("mobile_hotspot_password") or ""),
            "server": self._bridge_status(cfg),
            "hotspot": hotspot.get_hotspot_status(),
            "pairing": pairing_view,
            "clients": self.db.list_mobile_clients(),
            "workers": self.db.list_workers(),
        }

    @expose
    def mobile_save_connectivity(self, payload: dict | None = None) -> dict:
        from webui import hotspot
        data = dict(payload or {})
        enabled = 1 if data.get("enabled") else 0
        bind_mode = str(data.get("bind_mode") or "lan").strip().lower()
        if bind_mode not in {"lan", "localhost"}:
            raise ValueError("Mode d'écoute invalide.")
        try:
            port = int(data.get("port") or 8766)
        except (TypeError, ValueError):
            raise ValueError("Port réseau invalide.")
        if not 1024 <= port <= 65535:
            raise ValueError("Le port doit être compris entre 1024 et 65535.")
        pub = hotspot.validate_public_url(str(data.get("public_url") or ""))
        gateway = None
        if "gateway_url" in data:
            gateway = hotspot.validate_public_url(str(data.get("gateway_url") or ""))
        ssid = hotspot.validate_ssid(str(data.get("hotspot_ssid") or "Troupeau_Ferme"))
        hs_pass_raw = str(data.get("hotspot_password") or "").strip()
        if hs_pass_raw:
            hotspot.validate_hotspot_password(hs_pass_raw)

        self.db.set_setting("mobile_bridge_enabled", enabled)
        if "agent_enabled" in data:
            self.db.set_setting("mobile_agent_enabled", 1 if data.get("agent_enabled") else 0)
        self.db.set_setting("mobile_bridge_bind", bind_mode)
        self.db.set_setting("mobile_bridge_port", port)
        self.db.set_setting("mobile_public_url", pub)
        if gateway is not None:
            self.db.set_setting("mobile_gateway_url", gateway)
        self.db.set_setting("mobile_hotspot_ssid", ssid)
        if "hotspot_password" in data:
            self.db.set_setting("mobile_hotspot_password", hs_pass_raw)

        if data.get("clear_access_password"):
            self.db.set_mobile_access_password("")
        elif str(data.get("new_access_password") or "").strip():
            self.db.set_mobile_access_password(str(data.get("new_access_password") or "").strip())

        sync_hook = self.hooks.get("mobile_bridge_sync")
        if callable(sync_hook):
            sync_hook()
        sc_hook = self.hooks.get("settings_changed")
        if callable(sc_hook):
            sc_hook()
        return self.mobile_connectivity_state()

    @expose
    def mobile_hotspot_action(self, action: str = "status", ssid: str | None = None,
                              password: str | None = None) -> dict:
        from webui import hotspot
        act = str(action or "status").strip().lower()
        cfg = self._cfg()
        if act == "generate_password":
            generated = hotspot.generate_random_hotspot_password(12)
            self.db.set_setting("mobile_hotspot_password", generated)
            return {
                "generated_password": generated,
                "state": self.mobile_connectivity_state(),
            }
        if act == "start":
            use_ssid = hotspot.validate_ssid(ssid if ssid is not None else str(cfg.get("mobile_hotspot_ssid") or "Troupeau_Ferme"))
            use_pass = str(password if password is not None else (cfg.get("mobile_hotspot_password") or "")).strip()
            if not use_pass:
                use_pass = hotspot.generate_random_hotspot_password(12)
            hotspot.validate_hotspot_password(use_pass)
            self.db.set_setting("mobile_hotspot_ssid", use_ssid)
            self.db.set_setting("mobile_hotspot_password", use_pass)
            hs_res = hotspot.start_hotspot(use_ssid, use_pass)
            return {"hotspot": hs_res, "state": self.mobile_connectivity_state()}
        if act == "stop":
            hs_res = hotspot.stop_hotspot()
            return {"hotspot": hs_res, "state": self.mobile_connectivity_state()}
        return {"hotspot": hotspot.get_hotspot_status(), "state": self.mobile_connectivity_state()}

    @expose
    def mobile_generate_pairing(self, ttl_seconds: int = 300, connection_type: str = "both") -> dict:
        from webui import hotspot
        cfg = self._cfg()
        ctype = str(connection_type or "both").strip().lower()
        if ctype not in {"both", "local", "internet"}:
            raise ValueError("Type de connexion invalide.")
        gateway = str(cfg.get("mobile_gateway_url") or cfg.get("mobile_public_url") or "").strip()
        if not gateway:
            gateway = hotspot.suggest_internet_url(
                int(cfg.get("mobile_bridge_port") or 8766),
                bind_mode=str(cfg.get("mobile_bridge_bind") or "lan"),
                public_url=str(cfg.get("mobile_public_url") or ""),
            )
        if ctype == "internet" and not gateway:
            raise ValueError("Aucune URL Internet configurée. Renseignez l’URL publique ou la passerelle.")
        if ctype == "local":
            port = int(cfg.get("mobile_bridge_port") or 8766)
            bind_mode = str(cfg.get("mobile_bridge_bind") or "lan")
            pub = str(cfg.get("mobile_public_url") or "")
            eps = hotspot.discover_network_endpoints(port, bind_mode=bind_mode, public_url=pub)
            if not eps.get("hotspot") and not (eps.get("lan") or []):
                raise ValueError("Aucune connexion locale détectée. Vérifiez le mode d’écoute « Réseau local » ou démarrez le hotspot.")
        session = self.db.create_mobile_pairing_session(ttl_seconds=ttl_seconds, connection_type=ctype)
        qr_info = self._build_pairing_qr_payload(cfg, session["code"], session["expires_at"], ctype)
        return {
            **qr_info,
            "ttl_seconds": session["ttl_seconds"],
            "state": self.mobile_connectivity_state(),
        }

    @expose
    def mobile_bridge_action(self, action: str = "status") -> dict:
        act = str(action or "status").strip().lower()
        if act == "start":
            self.db.set_setting("mobile_bridge_enabled", 1)
        elif act == "stop":
            self.db.set_setting("mobile_bridge_enabled", 0)
        elif act != "status":
            raise ValueError("Action de pont invalide.")
        sync_hook = self.hooks.get("mobile_bridge_sync")
        if callable(sync_hook):
            sync_hook()
        return self.mobile_connectivity_state()

    @expose
    def mobile_regenerate_client_key(self, client_id: int) -> dict:
        cid = int(client_id)
        match = next((c for c in self.db.list_mobile_clients() if int(c["id"]) == cid), None)
        if match is None:
            raise ValueError("Appareil introuvable.")
        info = self.db.issue_mobile_api_key(str(match["device_id"]))
        return {**info, "state": self.mobile_connectivity_state()}

    @expose
    def mobile_set_client_agent_permissions(
        self,
        client_id: int,
        agent_enabled: bool | None = None,
        agent_scopes: list[str] | str | None = None,
    ) -> dict:
        updated = self.db.update_mobile_client_agent_policy(
            int(client_id),
            agent_enabled=agent_enabled,
            agent_scopes=agent_scopes,
        )
        return {"client": updated, "state": self.mobile_connectivity_state()}

    @expose
    def mobile_revoke_client(self, client_id: int, delete: bool = False) -> dict:
        cid = int(client_id)
        if delete:
            self.db.delete_mobile_client(cid)
        else:
            self.db.revoke_mobile_client(cid)
        return self.mobile_connectivity_state()

