# Finance Skills

Werkzeuge und Arbeitsanleitungen für die Auswertung von Smartbroker+/Baader-Bank-Unterlagen und die Prüfung bzw. Pflege eines Portfolio-Performance-Portfolios.

## Struktur

- `scripts/` – ausführbare Skripte für den laufenden Betrieb; `scripts/historie/` enthält einmalige bzw. migrationsbezogene XML-Skripte
- `skills/` – ausführbare Arbeitsanleitungen für wiederkehrende Abläufe
- `docs/` – laufende Betriebs- und fachliche Dokumentation; `docs/historie/` enthält abgeschlossene Migrationen und XML-Änderungen
- `data/extracts/` – erzeugte Rohdaten-Extrakte
- `data/reports/` – Validierungs- und Analyseberichte
- `data/state/` – Verarbeitungsstatus der bereits erkannten PDF-Dateien
- `tests/` – geplante Tests und anonymisierte Testdaten

PDF-Quellen und die Portfolio-XML bleiben außerhalb dieses Verzeichnisses. Die lokalen Quellpfade sind derzeit als Standardwerte in den Skripten hinterlegt und können über CLI-Argumente überschrieben werden.

## Voraussetzungen

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" -m pip install -r initiatives\finance-skills\requirements.txt
```

## Extrakte erzeugen

Für neue PDFs ist der Batchlauf der empfohlene Einstieg. Er scannt den Quellordner
einmal, klassifiziert die Dokumente anhand ihres PDF-Inhalts und verteilt sie an
die passenden flachen Parser unter scripts/finance_extract/parser_*.py.
Verkaufsabrechnungen werden dabei sowohl als allgemeine Wertpapierabrechnung als
auch als steuerlicher Verkaufsgewinn extrahiert, weil beide CSV-Ausgaben
unterschiedliche Folgeprozesse versorgen.

    & "$env:USERPROFILE\.venvs\all\Scripts\python.exe" initiatives\finance-skills\scripts\extract_all.py --dry-run
    & "$env:USERPROFILE\.venvs\all\Scripts\python.exe" initiatives\finance-skills\scripts\extract_all.py

separaten Einzel-Extractor-Befehle entfallen. Unbekannte PDFs werden gemeldet
und nicht stillschweigend verworfen. Unveränderte erfolgreich geprüfte PDFs
werden standardmäßig übersprungen. Mit --force werden alle PDFs erneut
verarbeitet; --rebuild erzeugt Ausgaben und Batchstatus vollständig neu.
Mit --only kann ein einzelner Dokumenttyp oder eine Teilmenge verarbeitet
werden.

Die Extrakte werden durch den Batchlauf unter data/extracts/ erzeugt.

Die Extrakte werden unter `data/extracts/` und die Verarbeitungsstatus unter `data/state/` geschrieben. Jeder Extraktor unterstützt `--source-root`, `--output`, `--state` und `--dry-run`, soweit für den jeweiligen Dokumenttyp relevant.

## Validierung und Analyse

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" initiatives\finance-skills\scripts\validate_depotbestand.py --dry-run
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" initiatives\finance-skills\scripts\validate_depotbestand.py

& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" initiatives\finance-skills\scripts\analyze_portfolio_xml_tax.py --xml "C:\Users\stevr\OneDrive\Dokumente\Portfolio\Portfolio-AI.xml"
```

Die Berichte liegen unter `data/reports/`. Die fachlichen Abläufe sind in `skills/` beschrieben; Hintergrund und Ergebnisse stehen in `docs/`.

Die vollständige Betriebsdokumentation mit Auswahlregeln, CSV-Bedeutungen, Steuerannahmen, Prüflogik und XML-Schutzregeln steht in [docs/betriebsdokumentation.md](docs/betriebsdokumentation.md).

## Portfolio-XML

Die Skripte zur Materialisierung und Reparatur verändern die Portfolio-XML nur nach einem separaten Prüf- bzw. Sicherungsschritt. Für alle XML-Änderungen zuerst `--dry-run` verwenden und die erzeugte Sicherung prüfen.

Relevante Skripte:

- `scripts/materialize_new_trades_xml.py`
- `scripts/materialize_wertpapiersplit_xml.py`
- `scripts/historie/materialize_normalized_dividend_tax_xml.py`
- `scripts/historie/materialize_dividend_tax_2024_2026.py`
- `scripts/historie/repair_portfolio_xml_splits.py`
- `scripts/historie/repair_portfolio_xml_transaction_units.py`
- `scripts/historie/adjust_portfolio_xml_virtual_cash.ps1`

## Dokumentation

- [Betriebsdokumentation](docs/betriebsdokumentation.md)
- [Neue PDFs bis zur XML](docs/neue-pdfs-bis-xml.md)
- [Historie: Umstellung von manuell auf AI](docs/historie/migration-manual-zu-ai.md)
- [Historie: Wertpapiersplits](docs/historie/dokumentation-wertpapiersplits.md)
- [Historie: Dividenden und Steuern 2019–2026](docs/historie/dokumentation-dividenden-steuern-2019-2026.md)
- [Anlagestrategie 2026 Q2](docs/anlage-strategie-2026-q2.md)
- [Verkaufsstrategie Einzelaktien](docs/verkaufsstrategie-einzelaktien-arbeitsdokument.md)
