"""Pytest bootstrap: make ``health_engine`` importable from the test tree."""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
