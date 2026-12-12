"""FinanceMixin — Pont vers le module ``Financial management``.

Charge ``FinancialManagementMixin`` depuis ``backend/sections/farm/Financial management/backend/``
(dont le nom de dossier contient un espace) afin de conserver le contrat d'import
``from ..sections.farm.finance import FinanceMixin`` dans ``backend.api``.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

_FM_DIR = Path(__file__).resolve().parent / "Financial management"
_FM_PKG = "backend.sections.farm.financial_management"


def _load_module(name: str, file_path: Path, is_pkg: bool = False) -> ModuleType:
    existing = sys.modules.get(name)
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(
        name,
        file_path,
        submodule_search_locations=[str(file_path.parent)] if is_pkg else None,
    )
    if spec is None or spec.loader is None:
        raise ImportError(f"Impossible de charger le module {name} depuis {file_path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


if _FM_PKG not in sys.modules:
    pkg = ModuleType(_FM_PKG)
    pkg.__path__ = [str(_FM_DIR)]
    sys.modules[_FM_PKG] = pkg

_load_module(f"{_FM_PKG}.backend", _FM_DIR / "backend" / "__init__.py", is_pkg=True)
_load_module(f"{_FM_PKG}.frontend", _FM_DIR / "frontend" / "__init__.py", is_pkg=True)
_mixin_mod = _load_module(f"{_FM_PKG}.backend.mixin", _FM_DIR / "backend" / "mixin.py")
FinancialManagementMixin = _mixin_mod.FinancialManagementMixin


class FinanceMixin(FinancialManagementMixin):
    """Analyse financière & coûts de production de la ferme (Financial management)."""

