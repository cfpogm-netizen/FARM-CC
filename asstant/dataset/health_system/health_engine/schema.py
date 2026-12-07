"""Dataclass models for the Veterinary Knowledge Base and diagnostic results.

No external dependencies (no Pydantic) so the engine stays lightweight and
offline-first, per the spec in ``health_sources/plan.txt``.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

#: Supported species (strict filter: a model only ever scores its own species).
SPECIES: tuple[str, ...] = ("cow", "sheep", "chicken")

#: Urgency ladder, most severe last.
URGENCY_LEVELS: tuple[str, ...] = ("low", "medium", "high", "critical_notifiable")

#: Severity rank used for ordering (higher = more urgent).
URGENCY_RANK: dict[str, int] = {lvl: i for i, lvl in enumerate(URGENCY_LEVELS)}

#: Mandatory disclaimer attached to every DiagnosisResult (spec: safety constraint).
DISCLAIMER: str = (
    "Decision-support information, not a veterinary prescription. Consult a licensed "
    "veterinarian before administering prescription antibiotics, antiparasitics, or "
    "any controlled medication."
)


@dataclass(frozen=True)
class Symptom:
    """A standardized symptom tag with a plain-text description."""

    tag: str
    text: str = ""

    def to_dict(self) -> dict[str, str]:
        """Plain-JSON form (``tag`` + optional ``text``) for seeding and FTS."""
        return {"tag": self.tag, "text": self.text}

    @classmethod
    def from_dict(cls: type["Symptom"], raw: dict[str, Any] | str) -> "Symptom":
        """Parse a symptom JSON object, or a bare tag string (lenient loader)."""
        if isinstance(raw, str):
            return cls(tag=raw)
        return cls(tag=str(raw.get("tag", "")).strip().lower(), text=str(raw.get("text", "")))


@dataclass
class DiseaseRecord:
    """One row of the ``diseases`` table (JSON seed + SQLite)."""

    id: str
    species: str
    name: str
    definition: str
    symptoms: list[Symptom] = field(default_factory=list)
    treatment_methods: str = ""
    notes: str = ""
    urgency_level: str = "medium"

    def __post_init__(self) -> None:
        if self.species not in SPECIES:
            raise ValueError(f"unknown species {self.species!r}; expected one of {SPECIES}")
        if self.urgency_level not in URGENCY_LEVELS:
            raise ValueError(
                f"unknown urgency_level {self.urgency_level!r}; expected one of {URGENCY_LEVELS}"
            )

    def to_dict(self) -> dict[str, Any]:
        """JSON-serializable form for the seed files and the FTS/audit exports."""
        d = asdict(self)
        d["symptoms"] = [s.to_dict() for s in self.symptoms]
        return d

    @classmethod
    def from_dict(cls: type["DiseaseRecord"], raw: dict[str, Any]) -> "DiseaseRecord":
        """Build one record from a seed/ingestion dict (missing fields -> defaults)."""
        return cls(
            id=str(raw["id"]),
            species=str(raw["species"]),
            name=str(raw.get("name", raw["id"])),
            definition=str(raw.get("definition", "")),
            symptoms=[Symptom.from_dict(s) for s in raw.get("symptoms", []) if s],
            treatment_methods=str(raw.get("treatment_methods", "")),
            notes=str(raw.get("notes", "")),
            urgency_level=str(raw.get("urgency_level", "medium")),
        )

    def feature_text(self) -> str:
        """Normalized text used as one ML sample: name + definition + symptoms.

        Treatment/notes are kept out on purpose: user input is symptoms + free
        text, and treatment wording would bias the classifier vocabulary.
        """
        parts = [self.name.lower(), self.definition.lower()]
        parts.extend(f"{s.tag} {s.text}".lower() for s in self.symptoms)
        return " ".join(p for p in parts if p)


@dataclass
class DiagnosisResult:
    """Top-N merge of ML confidence with the full KB row + mandatory disclaimer."""

    species: str
    disease_id: str
    disease_name: str
    confidence: float
    definition: str = ""
    symptoms: list[dict[str, str]] = field(default_factory=list)
    treatment_methods: str = ""
    notes: str = ""
    urgency_level: str = "medium"
    disclaimer: str = field(default=DISCLAIMER)

    def to_dict(self) -> dict[str, Any]:
        """Wire form sent to the UI / assistant (incl. the mandatory disclaimer)."""
        return asdict(self)
