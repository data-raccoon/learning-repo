# Betriebsdokumentation

Diese Datei beschreibt die fachlichen Regeln, Datenflüsse und Prüfergebnisse der Finance-Skills. Die einzelnen Dateien unter `skills/` enthalten die ausführbaren Kurzabläufe; diese Dokumentation erklärt zusätzlich, was verarbeitet wird, welche Ausgaben entstehen und welche Grenzen gelten.

## 1. Datenfluss

```text
Smartbroker+/Baader-Bank-PDFs
        │
        ├── PDF-Extraktoren in scripts/
        │       ├── data/extracts/*.csv
        │       └── data/state/*.processed.csv
        │
        ├── Depotaufstellung + Portfolio-XML
        │       └── data/reports/smartbroker-depotaufstellung.validation.csv
        │
        └── Portfolio-XML + Steuer-/Dividendendaten
                ├── data/reports/smartbroker-portfolio-xml-steueranalyse.csv
                ├── data/reports/smartbroker-portfolio-xml-steueranalyse.audit.csv
                └── data/reports/smartbroker-portfolio-xml-steueranalyse.scope.csv
```

Die PDF-Quellen und die Portfolio-XML liegen außerhalb dieses Repository-Verzeichnisses. Die Skripte lesen die Quellen standardmäßig aus den lokalen OneDrive-Pfaden; alle relevanten Eingabe- und Ausgabepfade können über CLI-Argumente überschrieben werden.

## 2. Gemeinsame Regeln der PDF-Extraktoren

Die Extraktoren:

- verarbeiten nur die jeweils passenden Dokumenttypen;
- ignorieren nicht zum Dokumenttyp gehörende PDFs;
- führen eine zustandsbasierte Verarbeitung über eine `*.processed.csv`-Datei;
- erkennen unveränderte und geänderte Quelldateien über Dateimetadaten und SHA-256;
- schreiben die Ergebnis-CSV atomar;
- unterstützen `--dry-run`, damit vor dem Schreiben geprüft werden kann;
- verändern weder die PDF-Quellen noch die Portfolio-XML.

Die normalen Ergebnisdateien liegen unter `data/extracts/`, die Verarbeitungszustände unter `data/state/`.

## 3. Wertpapierkäufe und -verkäufe

Batchlauf: `scripts/extract_all.py --only wertpapierabrechnung`

Verarbeitet werden nur PDFs in Verzeichnissen, deren Name mit `Abrechnungen` endet, und nur Dokumente mit `Wertpapierabrechnung: Kauf` oder `Wertpapierabrechnung: Verkauf`.

Ignoriert werden unter anderem:

- Kosteninformationen und Kostenübersichten;
- Wertpapierereignisse und Kapitalmaßnahmen;
- Steuerunterlagen;
- Kontoauszüge und Verträge.

Die Ausgabe `data/extracts/smartbroker-wertpapierkauf.csv` enthält unter anderem:

- Order-, Ausführungs- und Valutadatum;
- ISIN und WKN;
- Wertpapiername und Stückzahl;
- Kurs und Kurswert;
- Gebühren und Abrechnungsbetrag;
- Konto und Quelldatei.

`likely_existing_in_portfolio` markiert eine exakte Übereinstimmung aus ISIN, Ausführungsdatum und Stückzahl mit einer vorhandenen `portfolio-transaction` in der XML. Die Markierung ist nur eine Prüfhilfe. Das Skript importiert keine Buchungen und verändert die XML nicht.

## 4. Wertpapiersplits

Batchlauf: `scripts/extract_all.py --only wertpapiersplit`

Der Split-Extraktor verarbeitet `Buchungsanzeige Split`-Dokumente aus den Wertpapierereignis-PDFs. Er gibt aus:

- Ereignisdatum;
- ISIN, WKN und Wertpapiername;
- alte und neue Stückzahl;
- Split-Verhältnis und Multiplikator;
- optionale Devisenumrechnung;
- Depot-, Transaktions- und Dokumentreferenzen.

Das Verhältnis wird gegen die angegebenen Stückzahlen geprüft. Andere Kapitalmaßnahmen, zum Beispiel Übernahmeangebote, werden ignoriert. Die Portfolio-XML wird nur als Referenz gelesen.

Die nachträgliche Aufnahme fehlender Splits in die XML ist ein separater kontrollierter Vorgang. Dafür gelten `skills/skill-add-wertpapiersplits-to-portfolio.md` und `scripts/materialize_wertpapiersplit_xml.py`; das historische Reparaturskript `scripts/historie/repair_portfolio_xml_splits.py` bleibt auf bereits dokumentierte Korrekturen begrenzt. Der reguläre PDF-Extraktor führt keine XML-Materialisierung durch.

Details zur Split-Normalisierung, zum Ex-Tag, zu doppelten Booking-Anzeigen und zur historischen Stückzahlumrechnung stehen in [dokumentation-wertpapiersplits.md](historie/dokumentation-wertpapiersplits.md).

## 5. Quartals- und Jahres-Depotaufstellungen

Batchlauf: `scripts/extract_all.py --only depotaufstellung`

Der Extraktor verarbeitet PDFs aus `Kontoauszüge Quartal & Jahr`. Er erkennt:

- Jahresdepotauszüge;
- Quartalsaufstellungen nach MIFID II.

Die Ausgabe enthält eine Zeile pro Position. Gleiche ISINs werden nicht zusammengeführt, wenn sie an unterschiedlichen Lagerstellen liegen. Für die Extraktion wird keine Portfolio-XML benötigt.

Die Ergebnisdatei ist `data/extracts/smartbroker-depotaufstellung.csv`.

## 6. Depotbestand gegen Portfolio-XML validieren

Skript: `scripts/validate_depotbestand.py`

Die Validierung rekonstruiert den XML-Bestand je PDF-Stichtag aus den Portfolio-Transaktionen und vergleicht die Stückzahlen mit den Depotaufstellungen.

Für den Vergleich gelten folgende Regeln:

- PDF-Positionen an verschiedenen Lagerstellen werden je ISIN aggregiert;
- historische ISIN-Wechsel werden über einen eindeutigen Wertpapier-Namensabgleich sichtbar gemacht;
- aktualisierte XML-Split-Einträge werden anhand der Bestände vor und nach dem Ereignis in der richtigen Richtung berücksichtigt;
- bereits normalisierte historische Transaktionen werden nicht doppelt angepasst;
- historische BUY-Stückzahlen werden für die Portfolio-Performance-Bewertung mit dem Split-Multiplikator umgerechnet;
- bereits split-adjustierte Kursreihen werden nicht nochmals geteilt;
- unadjustierte historische Kurse werden vor dem Split entsprechend normalisiert.

Der Prüfbericht wird nach `data/reports/smartbroker-depotaufstellung.validation.csv` geschrieben.

Vor jedem normalen Lauf:

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" initiatives\finance-skills\scripts\validate_depotbestand.py --dry-run
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" initiatives\finance-skills\scripts\validate_depotbestand.py
```

Ein früherer dokumentierter Lauf ergab 236 von 236 übereinstimmende Vergleichspositionen und 0 Abweichungen. Dieses Ergebnis ist ein historischer Prüfstand und ersetzt keinen neuen Lauf nach Änderungen an PDFs oder XML.

## 7. Dividenden

Batchlauf: `scripts/extract_all.py --only dividende`

Verarbeitet werden nur PDFs mit `Dividendenabrechnung`.

Ignoriert werden:

- Vorabpauschalen;
- Splits und sonstige Kapitalmaßnahmen;
- Steuerbescheinigungen;
- Steuerausgleichsrechnungen.

Neben Zahlungs- und Wertpapierdaten werden ausgegeben:

- Bruttobetrag;
- Kapitalertragsteuer;
- Solidaritätszuschlag;
- Kirchensteuer;
- Quellensteuer;
- anrechenbare Quellensteuer;
- ein eventuell ausgewiesener rückforderbarer Steuerbetrag;
- Abrechnungs- und Valutadaten sowie Quelldokumentreferenzen.

Die Ergebnisdatei ist `data/extracts/smartbroker-dividende.csv`.

## 8. Ergänzende Steuerextrakte

### Vorabpauschale

Batchlauf: `scripts/extract_all.py --only vorabpauschale`

Der Extraktor liefert die steuerlich relevanten Vorabpauschalen, Teilfreistellungsbeträge, Steuerbeträge sowie die Abrechnungs- und Kontoreferenzen. Die Datei ist `data/extracts/smartbroker-vorabpauschale.csv`.

### Steuerbescheinigung

Batchlauf: `scripts/extract_all.py --only steuerbescheinigung`

Die Jahressteuerbescheinigung wird als Kontrollquelle mit Jahreswerten für Kapitalerträge, Veräußerungsgewinne, Sparer-Pauschbetrag und einbehaltene Steuern extrahiert. Die Datei ist `data/extracts/smartbroker-steuerbescheinigung.csv`.

Sie überschreibt keine Ereignisdaten aus XML oder Einzelabrechnungen.

### Verkaufsgewinn

Batchlauf: `scripts/extract_all.py --only verkaufsgewinn`

Die Verkaufsgewinndatei verwendet die steuerlichen Gewinn-/Verlustangaben aus der Verkaufsabrechnung sowie die dort ausgewiesenen Anschaffungslots. Verkaufserlöse ohne belastbare steuerliche Gewinnangabe werden nicht geschätzt.

Die Datei ist `data/extracts/smartbroker-verkaufsgewinn.csv`.

## 9. Jahres-Steueranalyse aus der XML

Skript: `scripts/analyze_portfolio_xml_tax.py`

Die Analyse liest die Portfolio-XML nur und schreibt drei Dateien nach `data/reports/`:

1. `smartbroker-portfolio-xml-steueranalyse.csv` – eine Zeile je analysiertem Jahr;
2. `smartbroker-portfolio-xml-steueranalyse.audit.csv` – Dividenden- und Verkaufsevents mit Quellen-UUID, Bemessungsgrundlage, Pauschbetrag und Steuer;
3. `smartbroker-portfolio-xml-steueranalyse.scope.csv` – vollständige und ausgeschlossene Randjahre.

Verarbeitet werden alle Jahre zwischen dem ersten und letzten Portfolioereignis. Das erste und letzte XML-Randjahr werden als `estimated_boundary` markiert; die dazwischenliegenden Jahre als `complete`.

Die Analyse nimmt standardmäßig an:

- 25 % Kapitalertragsteuer;
- 5,5 % Solidaritätszuschlag auf die Kapitalertragsteuer;
- keine Kirchensteuer;
- 1.000 EUR Sparer-Pauschbetrag.

Verkaufserlöse ohne belastbaren steuerlichen Gewinn werden nicht geschätzt, sondern als `review_required` ausgewiesen.

Für Randjahre gilt die feste Schätzregel:

- erstes XML-Randjahr: Proxy aus dem ersten vollständigen Folgejahr;
- letztes XML-Randjahr: Proxy aus dem letzten vollständigen Vorjahr.

Die PDF-Dividenden aus `data/extracts/smartbroker-dividende.csv` werden für alle verfügbaren Jahre eingelesen. Gleiche Ereignisse werden anhand von Zahlungsdatum, ISIN, Stückzahl und Bruttobetrag dedupliziert. Bei einer Übereinstimmung wird der PDF-Eintrag bevorzugt.

Die Steuerbescheinigungen werden nur als Kontrollquelle verwendet. Abweichungen zur analysierten XML-/PDF-Basis bleiben sichtbar und setzen `tax_certificate_control_status` auf `review_required`; sie überschreiben die Ereignisdaten nicht.

Aufruf:

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" initiatives\finance-skills\scripts\analyze_portfolio_xml_tax.py --xml "C:\Users\stevr\OneDrive\Dokumente\Portfolio\Portfolio-AI.xml"
```

## 10. Normalisiertes Portfolio-Performance-Portfolio

Die vollständige Arbeitsanleitung steht in [skill-normalisiere-portfolio-performance.md](../skills/skill-normalisiere-portfolio-performance.md). Die zentralen Regeln sind:

- Es wird ein separates Analyseportfolio betrachtet.
- Tatsächliche Depotbuchungen und Steuererstattungen werden nicht zusätzlich importiert.
- Das echte Smartbroker-/Bank-Referenzkonto wird nicht nachgebildet.
- Die Kontoangabe der Rohdaten bleibt eine Quellreferenz.
- Das virtuelle Portfolio-Referenzkonto wird chronologisch mit einer Mindestliquidität von standardmäßig 0,01 EUR geführt.
- Eine virtuelle Einzahlung entsteht nur, wenn ein Kauf oder eine Gebühr den Kontostand darunter drücken würde.
- Dividenden werden erst nach Jahresanalyse und Steuerzuordnung gutgeschrieben.
- Verkaufserlöse und Dividenden reduzieren den später erforderlichen Finanzierungsbedarf.
- Eine automatische Auszahlung oder Wiederanlage wird nicht unterstellt.

Die zugehörigen CSV-Eingaben liegen unter `data/extracts/`; Analyse- und Audit-Ausgaben unter `data/reports/`.

## 11. Materialisierung und Reparatur der Portfolio-XML

Die XML-ändernden Skripte sind bewusst von den regulären PDF-Extraktoren getrennt:

- `scripts/materialize_new_trades_xml.py` ergänzt fehlende Käufe und Verkäufe und repariert Kontoverknüpfungen;
- `scripts/historie/materialize_normalized_dividend_tax_xml.py` materialisiert normalisierte Dividenden und Steuern für den vorgesehenen Zeitraum;
- `scripts/historie/materialize_dividend_tax_2024_2026.py` materialisiert die dafür festgelegten Jahre und den 2026-Proxy;
- `scripts/historie/repair_portfolio_xml_splits.py` repariert historische Split-Verhältnisse und Bewertungen;
- `scripts/materialize_wertpapiersplit_xml.py` materialisiert neue, geprüfte Split-Ereignisse;
- `scripts/historie/repair_portfolio_xml_transaction_units.py` ergänzt fehlende Forex-Strukturen bei Transaktionseinheiten;
- `scripts/historie/adjust_portfolio_xml_virtual_cash.ps1` ersetzt bestehende virtuelle DEPOSIT-Einträge durch chronologisch erforderliche Minimalfinanzierungen.

### Schutzregeln

- Vor jedem XML-Schreiblauf zuerst `--dry-run` ausführen, sofern der konkrete Befehl dies unterstützt.
- Die XML vor dem Ersetzen sichern.
- Nach dem Schreiben die XML erneut parsen.
- Referenzen, Kontotransaktionen, Stückzahlen und Buchungsanzahl prüfen.
- Keine XML-Materialisierung in einen regulären PDF-Extraktor einbauen.
- Bei unklaren Dubletten oder fehlenden Pflichtdaten anhalten und manuell prüfen.

Bei `materialize_new_trades_xml.py` wird die Konto-Gegenbuchung eines Kaufs oder Verkaufs als eingebettete `accountTransaction` gespeichert und zusätzlich über einen `account-transaction`-Referenzknoten in der Kontotransaktionsliste sichtbar gemacht. Fehlende Referenzknoten werden bei vorhandenen Trades repariert; es werden keine zweiten Kauf- oder Verkaufsbuchungen erzeugt.

Verkaufsbuchungen mit `GROSS_VALUE` oder `TAX` erhalten explizite Forex-Daten. Eine historische Verkaufsbuchung wurde mit `scripts/historie/repair_portfolio_xml_transaction_units.py` repariert, damit Portfolio Performance beim Laden nicht auf eine fehlende `Unit.getForex()`-Struktur läuft. Individuelle Wertpapier- und Buchungsdetails bleiben in der privaten XML.

## 12. Wartung und Änderungsregeln

Bei neuen PDF-Layouts:

1. zuerst mit `--dry-run` testen;
2. neue Pflichtfelder und Layoutvarianten mit anonymisierten Fixtures abdecken;
3. erst danach die Ergebnis-CSV aktualisieren;
4. bei neuen Import- oder Merge-Schritten eine separate Duplikatentscheidung dokumentieren.

Ein vollständiger Lauf sollte abbrechen, wenn Pflichtfelder wie ISIN, Stückzahl, Ausführungsdatum oder Abrechnungsbetrag fehlen. Änderungen an der Portfolio-XML werden nicht automatisch aus einem Extraktionslauf abgeleitet.

## 13. Ergebnisdateien

| Bereich | Datei | Bedeutung |
|---|---|---|
| Extrakt | `data/extracts/smartbroker-wertpapierkauf.csv` | Käufe und verkaufsbezogene Abrechnungsdaten |
| Extrakt | `data/extracts/smartbroker-wertpapiersplit.csv` | Split-Ereignisse |
| Extrakt | `data/extracts/smartbroker-depotaufstellung.csv` | Stichtagspositionen aus Depotaufstellungen |
| Extrakt | `data/extracts/smartbroker-dividende.csv` | Dividenden und Quellensteuer |
| Extrakt | `data/extracts/smartbroker-vorabpauschale.csv` | Vorabpauschalen |
| Extrakt | `data/extracts/smartbroker-verkaufsgewinn.csv` | Steuerliche Verkaufsgewinne |
| Extrakt | `data/extracts/smartbroker-steuerbescheinigung.csv` | Jährliche Kontrollsummen |
| Report | `data/reports/smartbroker-depotaufstellung.validation.csv` | Bestandvergleich gegen XML |
| Report | `data/reports/smartbroker-portfolio-xml-steueranalyse.csv` | Jahresübersicht der Steueranalyse |
| Report | `data/reports/smartbroker-portfolio-xml-steueranalyse.audit.csv` | Event-Audit der Steueranalyse |
| Report | `data/reports/smartbroker-portfolio-xml-steueranalyse.scope.csv` | Analyseumfang und Randjahre |
| Zustand | `data/state/*.processed.csv` | Verarbeitungsstatus der Quelldateien |
