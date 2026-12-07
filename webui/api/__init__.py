"""Interface Python <-> frontend web.

Ce module est la SEULE frontière entre le frontend WebView et l'application.
Principes :
  * aucun import Qt : testable sans interface graphique (voir dev_server.py) ;
  * aucune règle métier nouvelle : tout calcul passe par ``logic`` / ``services`` /
    ``db`` (les mêmes fonctions que l'interface PyQt5) ;
  * les écritures passent par les méthodes validantes de ``DB`` (audit, annulation,
    synchronisation des colonnes historiques) ;
  * liste blanche : seules les méthodes décorées par ``@expose`` sont appelables ;
  * réponse toujours sous forme d'enveloppe JSON ``{"ok": bool, "data"|"error": ...}``.

Le package est découpé par domaine : chaque ``*_mixin`` regroupe les sections
d'origine de ``webui/api.py`` ; ``FarmApi`` ci-dessous est l'assemblage exact
de la classe d'origine (ordre sans effet : aucune méthode dupliquée).
"""
from __future__ import annotations

from ._core import (  # noqa: F401 - contrat d'import de l'ancien webui/api.py
    API_VERSION, FarmApiCore, _EXPOSED, _engine_unavailable, _health_engine,
    expose, warm_lp_engine,
)
from .addons import AddonsMixin
from .ai_provider import AIProviderMixin
from .animals import AnimalsMixin
from .assistant import AssistantMixin
from .dashboard import DashboardMixin
from .developer import DeveloperMixin
from .expansion import ExpansionMixin
from .fiches import FichesMixin
from .fodder import FodderMixin
from .health import HealthMixin
from .mobile import MobileMixin
from .operations import OperationsMixin
from .planning import PlanningMixin
from .ration import RationMixin
from .reports import ReportsMixin
from .settings import SettingsMixin


class FarmApi(FarmApiCore, DashboardMixin, AnimalsMixin, HealthMixin, OperationsMixin, FichesMixin, SettingsMixin, RationMixin, PlanningMixin, ReportsMixin, FodderMixin, AssistantMixin, DeveloperMixin, MobileMixin, ExpansionMixin, AIProviderMixin, AddonsMixin):
    """Façade de lecture/écriture sur l'application existante (assemblage des mixins).""",

__all__ = ["API_VERSION", "FarmApi", "_EXPOSED", "expose", "warm_lp_engine",
           "_health_engine", "_engine_unavailable"]
