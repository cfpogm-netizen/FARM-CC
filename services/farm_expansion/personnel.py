"""Personnel de la ferme — extrait de services/farm_expansion.py (comportement inchangé).
"""
from __future__ import annotations

import sqlite3

from ._base import _pos


# ------------------------------------------------------------ personnel
def personnel_overview(db) -> dict:
    people = [
        dict(r)
        for r in db.con.execute(
            "SELECT * FROM farm_personnel ORDER BY status='active' DESC, full_name ASC, id DESC"
        ).fetchall()
    ]
    workers = []
    try:
        workers = [dict(r) for r in db.con.execute("SELECT id, device_id, device_name, user_name, last_seen_at, status FROM workers ORDER BY id DESC").fetchall()]
    except sqlite3.OperationalError:
        workers = []
    return {"personnel": people, "worker_tablets": workers}


def save_personnel(db, data: dict) -> dict:
    name = str(data.get("full_name") or "").strip()
    if not name:
        raise ValueError("Le nom complet est obligatoire.")
    role = str(data.get("role") or "worker").strip()
    phone = str(data.get("phone") or "").strip() or None
    assigned_scope = str(data.get("assigned_scope") or "all").strip()
    device_id = str(data.get("worker_device_id") or "").strip() or None
    wage = _pos(data.get("daily_wage"), "Salaire journalier", 0.0)
    hire_date = str(data.get("hire_date") or "").strip() or None
    status = str(data.get("status") or "active").strip()
    notes = str(data.get("notes") or "").strip() or None
    row_id = data.get("id")
    if row_id not in (None, "", 0, "0"):
        db.con.execute(
            """UPDATE farm_personnel SET full_name=?, role=?, phone=?, assigned_scope=?,
               worker_device_id=?, daily_wage=?, hire_date=?, status=?, notes=? WHERE id=?""",
            (name, role, phone, assigned_scope, device_id, wage, hire_date, status, notes, int(row_id)),
        )
        new_id = int(row_id)
    else:
        cur = db.con.execute(
            """INSERT INTO farm_personnel(
                full_name, role, phone, assigned_scope, worker_device_id, daily_wage, hire_date, status, notes
            ) VALUES(?,?,?,?,?,?,?,?,?)""",
            (name, role, phone, assigned_scope, device_id, wage, hire_date, status, notes),
        )
        new_id = int(cur.lastrowid)
    db.con.commit()
    return dict(db.con.execute("SELECT * FROM farm_personnel WHERE id=?", (new_id,)).fetchone())
