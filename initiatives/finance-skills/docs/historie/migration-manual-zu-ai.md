# Historie: Umstellung von manuell auf AI

Diese Datei ist der historische Einstiegspunkt für die Umstellung der Portfolio-Performance-XML von einer manuell gepflegten Ausgangsdatei zu einem durch PDF-Extrakte, Analyseberichte und kontrollierte Materialisierung unterstützten Analyseportfolio.

Die hier verlinkten Dokumente sind Nachweise abgeschlossener Arbeiten. Sie sind keine Anleitung für neue PDFs. Für neue Dokumente gilt ausschließlich [Neue PDFs bis zur Portfolio-XML](../neue-pdfs-bis-xml.md).

## Was umgestellt wurde

Die Umstellung bestand aus mehreren getrennten Schritten:

1. Bank-PDFs wurden in reproduzierbare CSV-Extrakte überführt.
2. Die vorhandene XML wurde als Referenz für Wertpapiere, Buchungsdaten und bestehende Ereignisse verwendet.
3. Fehlende Käufe und Verkäufe wurden aus den Extrakten kontrolliert nachmaterialisiert.
4. Dividenden und Steuern wurden für die Jahresanalyse dedupliziert, normalisiert und mit Audit-Daten versehen.
5. Wertpapiersplits wurden in die Portfolio-Performance-Darstellung überführt, einschließlich historischer Stückzahlen und Kursmaßstäbe.
6. Fehlende Forex-Strukturen und Kontotransaktionsreferenzen wurden gezielt repariert.
7. Für das Analyseportfolio wurde eine virtuelle Minimalfinanzierung eingeführt.

Das Ergebnis ist kein vollständiges Abbild des echten Bankkontos. Es ist ein separates Analyseportfolio mit nachvollziehbaren Annahmen und dokumentierten Abweichungen.

## Historische Nachweise

### Dividenden, Steuern und Minimalfinanzierung

In [dokumentation-dividenden-steuern-2019-2026.md](dokumentation-dividenden-steuern-2019-2026.md) sind festgehalten:

- Datenbasis und Deduplizierung der Dividendenabrechnungen;
- die Jahreswerte 2019–2026;
- die Steuerannahmen und Kontrollstatus;
- normalisierte Dividenden- und Steuerbuchungen;
- entfernte doppelte Steuer-/Erstattungsbuchungen;
- die Umstellung auf chronologische Minimalfinanzierungen;
- Gebührenbehandlung und entfernte frühere `REMOVAL`-Buchungen;
- die zugehörigen Sicherungspfade und Prüfergebnisse.

Die 2026-Zeile war dort ausdrücklich eine Proxy-Schätzung und darf nicht als tatsächliche Zahlung interpretiert werden.

### Wertpapiersplits und Forex-Reparatur

In [dokumentation-wertpapiersplits.md](dokumentation-wertpapiersplits.md) sind festgehalten:

- die Umkehrung des Broker-Verhältnisses in die Portfolio-Performance-Darstellung;
- die Korrektur historischer Stückzahlen und Kursreihen;
- die Normalisierung der betroffenen historischen Kursreihen;
- die Behandlung einer doppelten Corporate-Action-Anzeige;
- die Reparatur fehlender Forex-Strukturen;
- XML-Parseprüfung, Bestandsprüfung und Sicherungspfade.

## Historischer Zielzustand

Die historische Umstellung ist abgeschlossen, wenn die jeweilige Nachweisdokumentation, die Analyseberichte und die XML-Sicherung gemeinsam betrachtet werden. Einzelne Zahlen oder Sicherungshashes in diesen Dokumenten beziehen sich auf den damaligen Stand und werden durch spätere laufende Betriebsänderungen nicht automatisch aktualisiert.

Für eine neue Änderung daher nicht an dieser Historie fortschreiben, sondern:

1. den laufenden PDF-bis-XML-Ablauf verwenden;
2. eine neue Sicherung erzeugen;
3. die neue Analyse bzw. Validierung ausführen;
4. einen neuen datierten Nachweis anlegen, wenn die XML fachlich verändert wurde.
