"""Tests for farm identity and print settings."""
from __future__ import annotations

import pytest

from backend.core.db import DB
from backend.api import FarmApi


@pytest.fixture()
def api(tmp_path):
    db = DB(tmp_path / "farm_settings.db")
    return FarmApi(db)


def test_farm_defaults_and_save(api):
    state = api.settings()
    assert state["farm"]["name"] == "Animals farm"
    assert state["print"]["paper"] == "A4"

    saved = api.save_settings({
        "farm": {
            "farm_name": "Happy Farm",
            "farm_phone": "0555123456",
            "farm_phone2": "0555123457",
            "farm_email": "happy@example.com",
            "farm_address": "Rue des Vaches 12",
            "farm_logo": "",
        },
        "print": {
            "paper": "A5",
            "landscape": 1,
            "margin_mm": 10,
            "show_name": True,
            "show_phone": True,
            "show_address": False,
            "show_email": True,
            "show_logo": False,
            "position": "footer",
        },
    })
    assert saved["farm"]["name"] == "Happy Farm"
    assert saved["print"]["paper"] == "A5"
    assert saved["print"]["landscape"] is True
    assert saved["print"]["position"] == "footer"

    meta = api.meta()
    assert meta["farm"]["name"] == "Happy Farm"
    assert meta["farm_id"].startswith("farm_")
    assert meta["print"]["paper"] == "A5"


def test_farm_logo_validation(api):
    with pytest.raises(ValueError):
        api.save_settings({"farm": {"farm_name": "X", "farm_logo": "not-an-image"}})


def test_reset_preserves_farm_id(api):
    api.save_settings({"farm": {"farm_name": "Happy Farm"}})
    farm_id = api.meta()["farm_id"]
    api.reset_settings()
    assert api.meta()["farm_id"] == farm_id
    assert api.settings()["farm"]["name"] == "Animals farm"


def test_export_pdf_uses_farm_identity(tmp_path):
    from services import report_export

    report = {
        "period": {"type": "monthly", "start": "2026-11-01", "end": "2026-11-30", "days": 30},
        "sections": {"herd": {"Vaches": 42}},
    }
    for position in ("header", "footer"):
        out = tmp_path / f"rapport_{position}.pdf"
        report_export.export_pdf(
            report, [], str(out), language="fr",
            farm={"name": "Happy Farm", "phone": "0555123456", "phone2": "",
                  "email": "happy@example.com", "address": "Rue 12", "logo": ""},
            print_cfg={"paper": "A5", "landscape": 1, "margin_mm": 10,
                       "show_name": True, "show_phone": True, "show_address": True,
                       "show_email": True, "show_logo": False, "position": position},
        )
        assert out.exists() and out.stat().st_size > 1000