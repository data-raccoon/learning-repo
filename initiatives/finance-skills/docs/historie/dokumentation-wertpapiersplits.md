# Dokumentation: Wertpapiersplits in Portfolio Performance

Diese historische Notiz beschreibt die technische Korrektur von
Wertpapiersplits und der zugehörigen Kursreihen. Konkrete Wertpapiere,
Transaktionsdaten, Stückzahlen, Kurse und Prüfsummen sind absichtlich nicht
versioniert.

## Datenbasis

- Private Broker-PDFs außerhalb dieses Repositorys;
- `data/extracts/smartbroker-wertpapiersplit.csv` (ignorierter Extrakt);
- die lokale Portfolio-Performance-XML außerhalb dieses Repositorys;
- `data/private/repair_portfolio_xml_splits.json` (ignorierte lokale
  Reparaturkonfiguration).

Die Bank-PDFs und die XML enthalten persönliche Depot- und
Transaktionsinformationen. Sie bleiben außerhalb der Versionsverwaltung.
Das Reparaturskript liest die konkreten Split-Spezifikationen aus der
ignorierten Konfiguration und enthält selbst keine individuellen Depotwerte.

## Technische Korrektur

Die historische Korrektur stellt die Portfolio-Performance-Darstellung der
betroffenen Splits wieder her:

- historische BUY-Stückzahlen werden mit dem Splitfaktor angepasst;
- bereits splitbereinigte Kursreihen werden an der erkannten Grenze nicht
  nochmals verändert;
- ältere Kurswerte werden nur verlustfrei und nach bestandener
  Plausibilitätsprüfung umgerechnet;
- Cash-Buchungen, Gebühren und Steuern bleiben unverändert.

Die konkreten ISINs, Datumswerte und Mengen stehen ausschließlich in der
ignorierten Reparaturkonfiguration und der privaten XML.

## Transaktions-Forex-Reparatur

Fehlende Forex-Strukturen in historischen Buchungen wurden mit dem separaten
Reparaturskript ergänzt. Die individuellen Buchungs- und Betragsdetails
bleiben in der privaten XML.

## Prüfung und Sicherung

- Die XML wird parsebar und referenzstabil erwartet.
- Split-Events, Transaktionsmengen und Kursgrenzen werden gegen die private
  XML geprüft.
- XML-Sicherungen werden ausschließlich im privaten Portfolio-Ordner erzeugt.
- Individuelle Sicherungsnamen, Hashes und Prüfergebnisse werden nicht in
  dieser öffentlichen Dokumentation festgehalten.

Die XML wird nicht über einen generischen XML-Writer komplett neu serialisiert,
damit nicht betroffene Transaktionen und Referenzen unverändert bleiben.
