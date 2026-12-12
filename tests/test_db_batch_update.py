import pathlib
import tempfile

import sys
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from backend.core.db import DB


def test_batch_feed_update_is_atomic_and_undoes_in_one_action():
    with tempfile.TemporaryDirectory() as folder:
        db = DB(pathlib.Path(folder) / "herd.db")
        try:
            first = db.insert("feeds", {"name": "Foin", "qty": 12})
            second = db.insert("feeds", {"name": "Maïs", "qty": 5})

            db.update_many("feeds", [(first, {"qty": 8}), (second, {"qty": 3})])

            batch = db.rows("audit_log", "id DESC")[0]
            assert batch["action"] == "batch_update"
            assert db.undo_last_change()
            quantities = {row["id"]: row["qty"] for row in db.rows("feeds")}
            assert quantities == {first: 12, second: 5}
            assert db.rows("audit_log", "id DESC")[0]["undone"] == 1
        finally:
            db.con.close()


def test_batch_feed_update_rolls_back_if_any_row_is_missing():
    with tempfile.TemporaryDirectory() as folder:
        db = DB(pathlib.Path(folder) / "herd.db")
        try:
            feed_id = db.insert("feeds", {"name": "Foin", "qty": 12})
            audit_count = db.count("audit_log")

            with pytest.raises(ValueError, match="Enregistrement introuvable"):
                db.update_many("feeds", [(feed_id, {"qty": 8}), (999, {"qty": 3})])

            assert db.rows("feeds")[0]["qty"] == 12
            assert db.count("audit_log") == audit_count
        finally:
            db.con.close()
