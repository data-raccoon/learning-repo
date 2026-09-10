---
name: smartbroker-normalisiere-portfolio-performance
description: Erzeugt aus den Smartbroker+/Baader-Bank-Daten ein normalisiertes Portfolio-Performance-Importset mit virtuellem Referenzkonto und fair verteilter Jahressteuer.
---

# Normalisiertes Portfolio Performance

Verwende diesen Skill, wenn Portfolio Performance ausschließlich als Analysewerkzeug
für eine faire Nachsteuer-Rendite verwendet werden soll. Das Ergebnis ist kein
Abbild der tatsächlichen Depotbuchungen. Die Broker-PDFs bleiben die Quelle der
Tatsachen; die erzeugten Buchungen sind ein bewusst normalisiertes Analyseportfolio.

## Ziel und harte Grenzen

- Erzeuge nur normalisierte Analysebuchungen für Portfolio Performance.
- Erzeuge kein tatsächliches Depotportfolio und gleiche keine Kontostände mit der Bank ab.
- Verändere im Extraktions- und Normalisierungslauf keine Roh-CSV, PDFs,
  Steuerbescheinigungen oder Portfolio-Performance-XML. Eine separat beauftragte
  XML-Materialisierung ist davon getrennt und muss die Regeln weiter unten einhalten.
- Importiere niemals die Rohbuchungen und die normalisierten Buchungen gemeinsam in
  dasselbe Analyseportfolio; dadurch würden Dividenden und Steuern doppelt gezählt.
- Jede synthetische Buchung muss in einer Audit-Datei auf ihre Quellereignisse und die
  verwendete Jahresannahme zurückgeführt werden können.
- Das echte Broker-/Bank-Referenzkonto wird für das Analyseportfolio möglichst nicht
  rekonstruiert. Die Kontonummer aus den Extrakten ist nur eine Quellreferenz und darf
  keine Einzahlungen, Auszahlungen oder Kontostände im Analyseportfolio erzwingen.

## Eingaben

Nutze, sofern vorhanden, diese Dateien aus `initiatives\finance-skills\data\extracts`:

- `smartbroker-dividende.csv` für Bruttodividenden, Quellensteuer und Wertpapierdaten
- `smartbroker-wertpapierkauf.csv` für Käufe und Verkäufe
- `smartbroker-wertpapiersplit.csv` für historische Stückzahländerungen
- `smartbroker-vorabpauschale.csv` für steuerpflichtige Vorabpauschalen nach Teilfreistellung
- `smartbroker-verkaufsgewinn.csv` für steuerliche Veräußerungsgewinne und Anschaffungslots
- `smartbroker-steuerbescheinigung.csv` für jährliche Kontrollsummen und Steuerbescheinigungen
- `Portfolio-AI.xml` oder ein anderer Portfolio-Performance-Export als Referenz für
  Wertpapiere, Einstandslosgrößen und Transaktionshistorie; die Datei wird im
  Normalisierungslauf nicht verändert

Der Verkaufserlös allein ist kein steuerlicher Veräußerungsgewinn. Für jeden Verkauf
müssen Einstandskosten, Stückzahl, Verlusttopf und die verwendete Losmethode bekannt
sein. Fehlen diese Angaben, darf der Skill keinen geschätzten Gewinn erfinden, sondern
den Verkauf als `review_required` ausgeben.

## Steuerliches Jahresmodell

Ordne jedes Ereignis dem steuerlich maßgeblichen Jahr zu. Verwende bei Dividenden und
Vorabpauschalen das Datum aus der Abrechnung; bei Verkäufen das Realisationsdatum aus
der Wertpapier- oder Steuerabrechnung.

Berechne in dieser Reihenfolge:

1. Ermittele je Ereignis die steuerliche Bemessungsgrundlage vor dem Sparer-Pauschbetrag.
   Bei Dividenden ist dies grundsätzlich die EUR-Bemessungsgrundlage aus der Abrechnung,
   bei Vorabpauschalen der Betrag nach der Investment-Teilfreistellung und bei Verkäufen
   der realisierte steuerliche Gewinn.
2. Verrechne positive und negative Kapitalerträge nach ihren gesetzlichen Verlusttöpfen.
   Aktienveräußerungsverluste dürfen nur Aktienveräußerungsgewinne mindern. Nicht
   verrechenbare Verluste werden vorgetragen und nicht gegen Dividenden verteilt.
3. Unterstelle pro Kalenderjahr einen Sparer-Pauschbetrag von 1.000 EUR. Ist die nach
   Verlustverrechnung verbleibende positive Bemessungsgrundlage kleiner, wird nur dieser
   positive Betrag verwendet.
4. Verteile den verwendeten Pauschbetrag proportional auf alle verbleibenden positiven
   Ereignisbeträge, nicht chronologisch:

   ```text
   fair_spa_event = verwendeter_spa * event_base / positive_base_year
   fair_taxable_event = event_base - fair_spa_event
   ```

5. Runde erst am Ende der Jahresverteilung auf Cent. Verwende für die Cent-Differenz das
   Largest-Remainder-Verfahren, damit die Summe der Einzelbeträge exakt dem jährlichen
   Pauschbetrag entspricht.

Die proportionale Zuordnung ist eine Analysekonvention. Sie behauptet nicht, dass das
Finanzamt den Pauschbetrag einem bestimmten Wertpapier oder Zahlungstag zuordnet.

## Jahresanalyse aus der bestehenden XML

Die XML-Jahresanalyse liest `Portfolio-AI.xml` nur und verändert sie nicht. Die Jahre
zwischen dem ersten und letzten Portfolioereignis gelten als vollständig. Das erste
und letzte Randjahr werden zusätzlich als `estimated_boundary` ausgewiesen und mit
dem jeweils angrenzenden vollständigen Jahr als Proxy geschätzt. Die Schätzung darf
nicht als belegte Steuerbuchung behandelt werden.

Für Dividenden werden XML-Ereignisse mit allen verfügbaren PDF-Extraktionen aus
`smartbroker-dividende.csv` zusammengeführt. Doppelte Ereignisse werden anhand von
Zahlungsdatum, ISIN, Stückzahl und Bruttobetrag erkannt; bei einem Treffer hat der
PDF-Eintrag Vorrang. Steuerbescheinigungen dienen ausschließlich als Kontrollquelle.
Eine Abweichung überschreibt die Ereignisdaten nicht, sondern wird im Feld
`tax_certificate_control_status` als `review_required` dokumentiert.

Verkaufserlöse ohne belastbaren steuerlichen Gewinn und Verlusttopf werden niemals
geschätzt. Sie erscheinen als offene `review_required`-Events und bleiben aus der
positiven Steuerbemessungsgrundlage ausgeschlossen.

## Virtuelles Referenzkonto und Cashflow-Modell

Das normalisierte Portfolio verwendet sein eigenes Referenzkonto als technische
Gegenbuchungsstelle. Es bildet nicht den echten Bankkontostand nach.

- Die virtuelle Finanzierung wird chronologisch minimal berechnet. Vor einem Kauf
  oder einer Gebühr wird nur so viel eingezahlt, dass das Portfolio-Referenzkonto
  seinen Mindestbestand (standardmäßig 0,01 EUR) nicht unterschreitet. Vorherige
  Verkaufserlöse und Dividenden reduzieren den später erforderlichen Finanzierungsbedarf.
- Als Kauftag gilt dafür der `execution_date`, also der Tag der Wertpapierbuchung im
  Analyseportfolio; das `value_date` dient weiterhin nur als Quelldatum und wird nicht
  für eine nachträgliche Liquiditätsbuchung verwendet.
- Verkaufserlöse werden am jeweiligen Verkaufsereignis dem Portfolio-Referenzkonto
  gutgeschrieben. Es werden keine Einzahlungen oder Auszahlungen aus dem echten
  Referenzkonto ergänzt.
- Dividenden werden erst nach Abschluss der Jahresanalyse mit der festgelegten Steuer-
  und Quellensteuerlogik gebucht. Der daraus verbleibende normalisierte Nettobetrag
  (Bruttodividende abzüglich zugeordneter deutscher Steuer und tatsächlicher
  Quellensteuer) darf auf dem Portfolio-Referenzkonto akkumulieren. Es gibt keine
  automatische Auszahlung, Rücküberweisung oder Wiederanlage der Dividenden.
- Die virtuellen Kauf-Einzahlungen sind reine technische Gegenbuchungen und keine
  Rendite, Einzahlung des Anlegers oder Aussage über den echten Kontostand.

## Steuer- und Quellensteuerlogik

- Die deutsche Kapitalertragsteuer und der Solidaritätszuschlag werden aus der
  normalisierten steuerpflichtigen Bemessungsgrundlage berechnet oder anhand einer
  ausdrücklich dokumentierten Jahressteuerannahme verteilt.
- Verwende keine stillschweigend wechselnden Steuersätze. Schreibe Steuersatz,
  Kirchensteuerannahme und Veranlagungsjahr in die Audit-Datei.
- Ausländische Quellensteuer bleibt ein tatsächlicher Abzug am jeweiligen
  Dividendenevent. Eine deutsche Freistellung macht sie nicht rückwirkend steuerfrei.
- Eine anrechenbare Quellensteuer darf nur im Rahmen der anrechenbaren deutschen Steuer
  und unter Berücksichtigung eines möglichen Ermäßigungs- oder Erstattungsanspruchs
  berücksichtigt werden. Unsichere Quellensteuerfälle erhalten `review_required`.
- Im normalisierten Portfolio werden keine tatsächlichen Steuererstattungen zusätzlich
  gebucht, wenn die faire Jahressteuer bereits eingerechnet ist. Sonst würde die
  Entlastung doppelt erscheinen.

## Portfolio-Performance-Ausgabe

Erzeuge mindestens zwei Dateien:

1. `smartbroker-portfolio-performance-normalisiert.csv` als Importdatei für die
   normalisierten Ereignisse.
2. `smartbroker-portfolio-performance-normalisiert.audit.csv` mit Quellpfad,
   Referenznummer, Steuerjahr, Verlusttopf, Bemessungsgrundlage, Verlustverrechnung,
   fairem Pauschbetrag, fairem steuerpflichtigem Betrag, Steuer, Quellensteuer,
   Cashflow-Typ, virtuellem Kontobetrag, Annahmen und Prüfstatus.

Für die Importdatei gilt:

- Dividenden werden mit dem Bruttobetrag und dem Zahlungsdatum dem Wertpapier zugeordnet;
  der nach Jahresanalyse verbleibende normalisierte Nettobetrag wird zusätzlich am
  selben Zahlungsdatum dem Portfolio-Referenzkonto gutgeschrieben und dort belassen.
- Faire deutsche Steuern werden als normalisierte Steuerbuchungen zum jeweiligen
  Ereignis erzeugt, damit die Nachsteuer-Rendite je Wertpapier sichtbar wird.
- Käufe und Gebühren werden aus dem virtuellen Referenzkonto belastet. Die realen
  Kontobuchungen werden nicht importiert; bei Liquiditätsbedarf ergänzt die
  Minimalfinanzierung nur den fehlenden Betrag.
- Bei gleichem Datum wird die virtuelle Minimalfinanzierung in der Audit- und
  Importlogik vor der belastenden Kaufbuchung geführt. Beide Buchungen erhalten dieselbe
  `source_file`-/`reference_number`-Verknüpfung.
- Verkäufe behalten Stückzahl und Verkaufserlös aus der Abrechnung; nur der Steuerbetrag
  wird aus dem realisierten Gewinn und der fairen Jahresverteilung abgeleitet.
- Vorabpauschalen werden als steuerliche Ereignisse des betroffenen Wertpapiers erfasst,
  nicht als Dividenden.
- Die Importdatei muss semikolongetrennt und UTF-8-kodiert sein und eindeutige
  `source_file`-/`reference_number`-Notizen enthalten.
- Wenn der Portfolio-Performance-CSV-Importer Steuern bei Dividenden nicht direkt
  übernimmt, erzeuge eine separate `Taxes`-Account-Transaction mit demselben Datum,
  Wertpapierbezug und Analysehinweis. Die Rohbuchung darf nicht zusätzlich importiert
  werden.

Portfolio Performance unterstützt CSV-Importe für Dividenden, Portfolio- und
Kontotransaktionen. Der aktuelle CSV-Importer kann Steuern bei Dividenden jedoch nicht
zuverlässig als Dividendenspalte übernehmen; deshalb ist eine separate Steuerbuchung
für diesen Fall vorzusehen. Siehe die [offizielle CSV-Importdokumentation](https://help.portfolio-performance.info/en/reference/file/import/csv-import/).

## Separater XML-Materialisierungsschritt

Wenn die normalisierte Cashflow-Regel ausdrücklich in eine bestehende
Portfolio-Performance-XML übernommen werden soll, darf nur der separate Hilfsschritt
`scripts\historie\adjust_portfolio_xml_virtual_cash.ps1` verwendet werden. Er:

- ersetzt vorhandene virtuelle `DEPOSIT`-Einträge des Portfolio-Referenzkontos durch
  die chronologisch erforderlichen Minimalfinanzierungen,
- berücksichtigt Käufe, Verkäufe, Dividenden und Gebühren in zeitlicher Reihenfolge,
- hält standardmäßig mindestens 0,01 EUR auf dem virtuellen Konto; der Zielbestand
  kann über `-TargetBalanceCents` geändert werden,
- sichert die XML vor dem Schreiben und validiert den resultierenden Kontostand,
- aktualisiert virtuelle Einzahlungen referenzstabil an bestehenden Positionen,
  entfernt keine referenzrelevanten Knoten und prüft alle positionsabhängigen
  Kontotransaktionsreferenzen vor und nach dem Schreiben,
- lässt Käufe, Verkäufe, Dividenden, Steuern und Steuererstattungen unverändert und
  legt vor dem Schreiben eine `.bak`-Sicherung an.

Der Schritt ersetzt bei jedem Lauf die bereits markierten virtuellen
Minimalfinanzierungen. Die erzeugten Einzahlungen tragen eine
`Virtuelle Minimalfinanzierung ... <UUID>`-Notiz (Kauf oder ausloesender Cashflow).

Für das Ergänzen von Smartbroker-Käufen und -Verkäufen wird
`materialize_new_trades_xml.py` verwendet. Bei BUY-/SELL-Buchungen liegt die
Konto-Seite in der Portfolio-Performance-XML als eingebettete `accountTransaction`
vor. Damit sie auch in der Kontotransaktionsliste erscheint, muss zusätzlich ein
`account-transaction`-Referenzknoten auf diese eingebettete Buchung vorhanden sein.
Das Skript ergänzt fehlende Referenzknoten auch für bereits vorhandene Trades,
ohne die Konto- oder Depotbuchung zu duplizieren. Die Verifikation bricht ab, wenn
eine eingebettete BUY-/SELL-Kontoseite danach noch unverknüpft ist. Ein
Reparaturlauf kann daher mit `--dry-run` zuerst geprüft werden.

## Prüfungen vor der Ausgabe

Breche den Lauf ab oder markiere ihn als `review_required`, wenn:

- ein Verkauf keinen belastbaren steuerlichen Gewinn oder Verlust hat,
- die Vorabpauschale nicht von einer Quelle belegt ist,
- die Summe der fairen Pauschbeträge je Jahr nicht `min(1.000 EUR, positive_base_year)` entspricht,
- ein Aktienverlust außerhalb des Aktienverlusttopfs verrechnet würde,
- eine Steuererstattung zusätzlich zu bereits fair reduzierten Steuern gebucht würde,
- eine Quellreferenz doppelt vorkommt,
- eine virtuelle Kauf-Einzahlung nicht exakt dem Abrechnungsbetrag einschließlich
  Gebühren entspricht,
- ein Dividendenguthaben nach der Jahresanalyse automatisch ausgezahlt oder reinvestiert
  würde,
- Brutto, Steuern, Gebühren und normalisierter Nettowert rechnerisch nicht zusammenpassen.

Gib am Ende je Steuerjahr mindestens aus: Anzahl der Ereignisse, positive
Bemessungsgrundlage, verrechnete Verluste, verwendeter Pauschbetrag, normalisierte
steuerpflichtige Bemessungsgrundlage, deutsche Steuer, Quellensteuer, normalisierte
Steuerbuchungen und offene Prüfpositionen.

## Dokumentationspflicht bei XML-Materialisierung

Nach einer ausdrücklich beauftragten XML-Materialisierung ist die Änderung in
`docs\historie\dokumentation-dividenden-steuern-2019-2026.md` zu protokollieren. Die
Dokumentation muss mindestens Datenquellen, Deduplizierung, materialisierte
Jahreswerte, Randjahr-Schätzungen, Steuerannahmen, Prüfstatus und die
Sicherungsdatei nennen.
