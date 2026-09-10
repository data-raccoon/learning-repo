# Neue PDFs bis zur Portfolio-XML

Dieser Ablauf gilt für neue Smartbroker+/Baader-Bank-PDFs, die künftig zum laufenden Bestand in `Portfolio-AI.xml` hinzukommen sollen. Er ist von der historischen Umstellung der XML getrennt.

## Grundregel

Eine neue PDF wird nicht direkt in die XML übernommen. Der verbindliche Pfad lautet:

```text
PDF außerhalb des Repositorys
  → passender Extraktor im dry-run
  → aktualisierte CSV unter data/extracts/
  → fachliche Prüfung und Dublettenprüfung
  → passender XML-Schritt mit Sicherung
  → erneute Prüfung und Bestandsvalidierung
```

Die `*.processed.csv`-Dateien unter `data/state/` dokumentieren, welche PDFs bereits verarbeitet wurden. Die XML bleibt außerhalb des Repositorys und wird nur in einem ausdrücklich kontrollierten Schritt verändert.

## 1. PDF ablegen und Dokumenttyp bestimmen

Die PDFs werden im bestehenden Smartbroker-Quellordner abgelegt. Der empfohlene
erste Schritt ist ein gemeinsamer Batchlauf; die Klassifikation erfolgt anhand
des extrahierten PDF-Textes und nicht nur anhand von Ordner- oder Dateinamen:

    & "$env:USERPROFILE\.venvs\all\Scripts\python.exe" initiatives\finance-skills\scripts\extract_all.py --dry-run

Der Lauf liest jede PDF einmal für die Klassifikation, ordnet sie einem oder
mehreren fachlichen Ausgängen zu und meldet unbekannte bzw. fehlerhafte PDFs.
Die bisherigen extract_*.py-Skripte bleiben für gezielte Diagnose- oder
Wiederholungsläufe verfügbar. Die fachlichen Pfade sind:

| Dokumenttyp | Extraktor | Ergebnis | XML-Schritt |
|---|---|---|---|
| Kaufabrechnung | `extract_all.py` → `wertpapierabrechnung` | `data/extracts/smartbroker-wertpapierkauf.csv` | `materialize_new_trades_xml.py` |
| Verkaufsabrechnung | `extract_all.py` → `verkaufsgewinn` | `data/extracts/smartbroker-verkaufsgewinn.csv` | `materialize_new_trades_xml.py` |
| Wertpapiersplit | `extract_all.py` → `wertpapiersplit` | `data/extracts/smartbroker-wertpapiersplit.csv` | kontrollierter Split-Workflow |
| Dividendenabrechnung | `extract_all.py` → `dividende` | `data/extracts/smartbroker-dividende.csv` | Jahresanalyse und Steuer-Materialisierung |
| Vorabpauschale | `extract_all.py` → `vorabpauschale` | `data/extracts/smartbroker-vorabpauschale.csv` | Kontroll-/Analysequelle; keine direkte Standard-Materialisierung |
| Steuerbescheinigung | `extract_all.py` → `steuerbescheinigung` | `data/extracts/smartbroker-steuerbescheinigung.csv` | Kontrollquelle; keine direkte Ereignisüberschreibung |
| Depotaufstellung | `extract_all.py` → `depotaufstellung` | `data/extracts/smartbroker-depotaufstellung.csv` | Bestandsvalidierung, keine direkte Buchung |

## 2. Immer zuerst dry-run

Beispiele aus dem Repository-Stammverzeichnis:

```powershell
$python = "$env:USERPROFILE\.venvs\all\Scripts\python.exe"

& $python initiatives\finance-skills\scripts\extract_all.py --dry-run
```

Wenn der dry-run Pflichtfelder, Layout oder Dubletten beanstandet, wird die XML nicht verändert. Erst ein erfolgreicher normaler Extraktor-Lauf schreibt die CSV und aktualisiert den Verarbeitungsstatus.

## 3. Käufe und Verkäufe in die XML übernehmen

Nach der Prüfung der neuen CSV-Zeilen:

```powershell
$python = "$env:USERPROFILE\.venvs\all\Scripts\python.exe"
$xml = "C:\Users\stevr\OneDrive\Dokumente\Portfolio\Portfolio-AI.xml"

& $python initiatives\finance-skills\scripts\materialize_new_trades_xml.py --xml $xml --dry-run
```

Der dry-run muss insbesondere zeigen:

- welche Käufe und Verkäufe neu wären;
- welche Buchungen bereits vorhanden sind;
- dass jede neue Buchung eindeutig zugeordnet werden kann;
- dass die Kontotransaktion genau eine auflösbare Referenz erhält.

Erst danach wird derselbe Befehl ohne `--dry-run` ausgeführt. Das Skript erzeugt vorher eine Sicherung im `backups`-Unterordner neben der XML. Danach werden die XML erneut geparst und die Extrakte nochmals gegen die XML geprüft.

## 4. Splits in die XML übernehmen

Splits haben einen eigenen, ausdrücklich kontrollierten Freigabepunkt:

1. `extract_all.py --only wertpapiersplit --dry-run` ausführen;
2. ISIN, Ex-Tag, altes/neues Volumen und Verhältnis prüfen;
3. prüfen, ob das Ereignis bereits in der XML vorhanden ist;
4. den neuen generischen Materialisierer ohne `--apply` und mit `--adjust-history` ausführen:

   ```powershell
   & $python initiatives\finance-skills\scripts\materialize_wertpapiersplit_xml.py --xml $xml --split-csv initiatives\finance-skills\data\extracts\smartbroker-wertpapiersplit.csv --adjust-history
   ```

5. bei einer abweichenden Kursgrenze zusätzlich `--quote-cutover ISIN=YYYY-MM-DD` angeben;
6. die geplanten Events, historischen Stückzahlen, Kursänderungen und Dubletten prüfen;
7. nach expliziter Freigabe denselben Befehl mit `--apply` wiederholen;
8. den Batch-Extraktor erneut mit `--only wertpapiersplit --dry-run` ausführen und `likely_existing_in_portfolio=JA` erwarten;
9. anschließend den Depotbestand validieren.

Ein neues `STOCK_SPLIT`-Event allein reicht nicht. Der Materialisierer prüft deshalb standardmäßig, ob der historische XML-Bestand zur `old_quantity` der PDF passt, und passt betroffene Stückzahlen sowie unadjustierte historische Kurse nur mit `--adjust-history` an. Ein wiederholtes Broker-Dokument wird innerhalb des konfigurierten Zeitfensters als Dublette behandelt, nicht als zweites Corporate Action Event.

## 5. Dividenden und Steuern

Nach neuen Dividendenabrechnungen:

1. `extract_all.py --only dividende --dry-run` ausführen und danach den Extrakt aktualisieren;
2. neue Ereignisse anhand Zahlungsdatum, ISIN, Stückzahl und Bruttobetrag deduplizieren;
3. bei Bedarf Vorabpauschalen, Verkaufsgewinne und die Jahressteuerbescheinigung ergänzen;
4. `analyze_portfolio_xml_tax.py` erneut ausführen;
5. Audit- und Kontrollstatus prüfen;
6. nur die für den Zeitraum passende Materialisierung ausführen.

Für den bisher unterstützten Bestand gilt:

- `scripts/historie/materialize_normalized_dividend_tax_xml.py` betrifft den festgelegten Zeitraum 2019–2023;
- `scripts/historie/materialize_dividend_tax_2024_2026.py` betrifft 2024–2026 einschließlich der damaligen 2026-Proxylogik;
- bei einem neuen Steuerjahr darf kein alter jahresspezifischer Materialisierer blind wiederverwendet werden. Zuerst muss der Zeitraum, die Proxylogik und die Prüfregel ausdrücklich erweitert werden.

`scripts/historie/materialize_normalized_dividend_tax_xml.py` besitzt aktuell keinen `--dry-run`-Schalter. Dieser Schritt darf daher erst nach abgeschlossener Analyse, manueller Freigabe und Sicherungsprüfung ausgeführt werden. Die anderen Materialisierer unterstützen, soweit angegeben, `--dry-run`.

## 6. Depotaufstellungen und Kontrollquellen

Depotaufstellungen werden extrahiert und anschließend mit `validate_depotbestand.py` gegen die XML verglichen. Sie erzeugen keine neuen Portfolio-Buchungen.

Steuerbescheinigungen und Vorabpauschalen dienen der Kontrolle und Analyse. Sie überschreiben keine bereits aus Einzelabrechnungen oder XML abgeleiteten Ereignisse.

## 7. Abschlussprüfung

Ein neuer Lauf ist erst abgeschlossen, wenn:

- die neue PDF im Verarbeitungsstatus erfasst ist;
- die CSV-Zeile fachlich geprüft und nicht ungewollt doppelt ist;
- der XML-Schritt eine Sicherung erzeugt hat;
- die XML parsebar ist;
- alle neuen Referenzen auflösbar sind;
- Käufe, Verkäufe oder Dividenden nicht doppelt materialisiert wurden;
- der Depot-Validator keine unerwartete Abweichung meldet;
- das Ergebnis und der Sicherungspfad in der laufenden Dokumentation oder im Arbeitsprotokoll notiert sind.

Bei fehlender ISIN, unklarem Verhältnis, nicht eindeutigem Wertpapier, unauflösbarer Kontoreferenz oder unerwarteter Bestandsabweichung wird angehalten und nicht weiter materialisiert.
