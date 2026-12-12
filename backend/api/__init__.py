"""Interface Python <-> frontend web.

Ce module est la SEULE frontière entre le frontend WebView et l'application.
Principes :
  * aucun import Qt : testable sans interface graphique (voir servers/dev_server.py) ;
  * aucune règle métier nouvelle : tout calcul passe par ``logic`` / ``services`` /
    ``db`` (les mêmes fonctions que l'interface PyQt5) ;
  * les écritures passent par les méthodes validantes de ``DB`` (audit, annulation,
    synchronisation des colonnes historiques) ;
  * liste blanche : seules les méthodes décorées par ``@expose`` sont appelables ;
  * réponse toujours sous forme d'enveloppe JSON ``{"ok": bool, "data"|"error": ...}``.

``backend/api/`` ne contient plus que le noyau (``_core``) et l'assemblage
``FarmApi``. Les mixins sont rangés par domaine dans ``backend/sections/`` (même
découpage que ``frontend/sections/``) : pilotage, animals, crops, farm,
extensions, system. ``FarmApi`` ci-dessous conserve l'ordre d'origine des bases.
"""
from __future__ import annotations

from ._core import (  # noqa: F401 - contrat d'import historique
    API_VERSION, FarmApiCore, _EXPOSED, _engine_unavailable, _health_engine,
    expose, warm_lp_engine,
)
from ..sections.pilotage.dashboard import DashboardMixin
from ..sections.animals.animals import AnimalsMixin
from ..sections.animals.health import HealthMixin
from ..sections.animals.fiches import FichesMixin
from ..sections.animals.ration import RationMixin
from ..sections.animals.planning import PlanningMixin
from ..sections.animals.fodder import FodderMixin
from ..sections.animals.species import SpeciesMixin
from ..sections.crops.crops import CropsMixin
from ..sections.farm.operations import OperationsMixin
from ..sections.farm.reports import ReportsMixin
from ..sections.farm.warehouse import WarehouseMixin
from ..sections.farm.finance import FinanceMixin
from ..sections.farm.personnel import PersonnelMixin
from ..sections.farm.soil import SoilMixin
from ..sections.extensions.assistant import AssistantMixin
from ..sections.extensions.ai_provider import AIProviderMixin
from ..sections.extensions.addons import AddonsMixin
from ..sections.system.settings import SettingsMixin
from ..sections.system.developer import DeveloperMixin
from ..sections.system.mobile import MobileMixin
from ..sections.system.lego import LegoMixin
from ..sections.pilotage.farm_dashboard import FarmDashboardMixin


class FarmApi(FarmApiCore, DashboardMixin, AnimalsMixin, HealthMixin, OperationsMixin, FichesMixin, SettingsMixin, RationMixin, PlanningMixin, ReportsMixin, FodderMixin, SpeciesMixin, CropsMixin, WarehouseMixin, FinanceMixin, PersonnelMixin, SoilMixin, AssistantMixin, DeveloperMixin, MobileMixin, LegoMixin, FarmDashboardMixin, AIProviderMixin, AddonsMixin):
    """Façade de lecture/écriture sur l'application existante (assemblage des mixins).""",

__all__ = ["API_VERSION", "FarmApi", "_EXPOSED", "expose", "warm_lp_engine",
           "_health_engine", "_engine_unavailable"]
