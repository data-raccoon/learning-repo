# Dokumentation: Dividenden und Steuern

Diese historische Notiz beschreibt den Ablauf zur Normalisierung von
Dividenden- und Steuerbuchungen. Konkrete Beträge, Ereignislisten und
Kontostände sind absichtlich nicht versioniert.

## Datenbasis

- Private Broker-PDFs außerhalb dieses Repositorys;
- `data/extracts/smartbroker-dividende.csv` und
  `data/extracts/smartbroker-steuerbescheinigung.csv` (ignorierte Dateien);
- `data/reports/smartbroker-portfolio-xml-steueranalyse*.csv` (ignorierte
  Analyse- und Auditdateien);
- die lokale Portfolio-Performance-XML außerhalb dieses Repositorys.

Die konkreten Jahres- und Ereigniswerte stehen ausschließlich in den
ignorierten Reports und der privaten XML. Die CSV-Extrakte enthalten unter
anderem Zahlungsdaten, Wertpapierkennungen, Stückzahlen, Steuerbeträge und
Kontoreferenzen und bleiben deshalb außerhalb der Versionsverwaltung.

## Durchgeführte Verarbeitung

- Dividendenabrechnungen wurden dedupliziert und gegen die vorhandene XML
  abgeglichen.
- Bestehende Dividendenevents wurden, soweit eindeutig möglich, mit den
  Abrechnungsdaten normalisiert.
- Direkte Steuer- und Erstattungsbuchungen wurden nur nach Prüfung gegen die
  Auditdaten berücksichtigt, damit keine Doppelzählung entsteht.
- Für unvollständige Randjahre wurde eine ausdrücklich gekennzeichnete
  Proxy-Logik verwendet.

Die vollständigen Ergebnisse bleiben in den ignorierten Analyse- und
Auditdateien. Diese Dokumentation enthält keine personenbezogenen
Transaktionsdaten.

## Steuerannahmen

Die Analyse verwendet die im Workflow dokumentierten allgemeinen Annahmen zu
Kapitalertragsteuer, Solidaritätszuschlag, Kirchensteuer und
Sparer-Pauschbetrag. Diese Annahmen sind keine individuellen Kontowerte.

## Virtuelles Referenzkonto

Für das Analyseportfolio wurde eine virtuelle Minimalfinanzierung verwendet.
Die konkreten Einzahlungen, Cashflows, Buchungsdaten und Endbestände stehen
nur in der privaten XML und den ignorierten Reports. Das virtuelle Konto ist
keine Rekonstruktion des echten Bankkontos.

Die Umsetzung liegt in
`scripts/historie/adjust_portfolio_xml_virtual_cash.ps1`. Sicherungen der XML
werden ausschließlich im privaten Portfolio-Ordner erzeugt.

## Nachweise

- Jahresanalyse: `data/reports/smartbroker-portfolio-xml-steueranalyse.csv`
- Ereignis-Audit: `data/reports/smartbroker-portfolio-xml-steueranalyse.audit.csv`
- Analyseumfang: `data/reports/smartbroker-portfolio-xml-steueranalyse.scope.csv`
- Materialisierung: `scripts/historie/materialize_dividend_tax_2024_2026.py`

Die genannten CSV-Dateien sind durch den Initiative-`.gitignore` geschützt.
Neue persönliche Finanzdaten dürfen nur lokal in den ignorierten Datenpfaden
oder außerhalb des Repositorys abgelegt werden.
