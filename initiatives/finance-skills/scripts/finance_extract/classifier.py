from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Classification:
    """The parser outputs that should receive a document."""

    document_types: tuple[str, ...]
    reason: str

    @property
    def status(self) -> str:
        if not self.document_types:
            return "unknown"
        if self.document_types == ("wertpapierabrechnung", "verkaufsgewinn"):
            return "classified"
        return "classified" if len(self.document_types) == 1 else "ambiguous"


def classify(path: Path, text: str) -> Classification:
    """Classify a PDF from its extracted text.

    Folder names and filenames are deliberately not used as the source of truth.
    A sale settlement is routed to both the generic settlement parser and the
    tax-gain parser because the existing CSV outputs serve different consumers.
    """

    normalized = text.replace("\u00ad", "")
    types: list[str] = []
    reasons: list[str] = []

    if re.search(r"Wertpapierabrechnung\s*:\s*(Kauf|Verkauf)", normalized, re.IGNORECASE):
        types.append("wertpapierabrechnung")
        reasons.append("Wertpapierabrechnung")
        if re.search(r"Wertpapierabrechnung\s*:\s*Verkauf", normalized, re.IGNORECASE):
            types.append("verkaufsgewinn")
            reasons.append("Verkauf")

    if re.search(r"Buchungsanzeige\s+Split", normalized, re.IGNORECASE | re.DOTALL):
        types.append("wertpapiersplit")
        reasons.append("Buchungsanzeige Split")

    if re.search(r"Dividendenabrechnung", normalized, re.IGNORECASE):
        types.append("dividende")
        reasons.append("Dividendenabrechnung")

    if re.search(r"^Vorabpauschale\s*$", normalized, re.IGNORECASE | re.MULTILINE):
        types.append("vorabpauschale")
        reasons.append("Vorabpauschale")

    if re.search(r"Steuerbescheinigung", normalized, re.IGNORECASE):
        types.append("steuerbescheinigung")
        reasons.append("Steuerbescheinigung")

    if re.search(r"(?:Depotauszug|MIFID\s+II)\s+per\s+\d{2}\.\d{2}\.\d{4}", normalized, re.IGNORECASE):
        types.append("depotaufstellung")
        reasons.append("Depotaufstellung")

    return Classification(tuple(types), ", ".join(reasons) or f"kein bekannter Dokumentmarker: {path.name}")
