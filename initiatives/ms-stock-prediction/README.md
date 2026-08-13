# Microsoft: tägliche Kursrichtung mit einem linearen Modell

## Lernkapitel für absolute Einsteiger

Das ausführbare Quarto-Kapitel `msft-kursrichtung-fuer-einsteiger.qmd` erklärt
jeden Schritt, zeigt den jeweils kleinsten sinnvollen Python-Code und erzeugt
sieben erklärende Diagramme. Die fertig gerenderte, eigenständige Version liegt
in `msft-kursrichtung-fuer-einsteiger.html`.

Rendern unter PowerShell, falls Quarto noch nicht im `PATH` liegt:

```powershell
$env:QUARTO_PYTHON = "$env:USERPROFILE\.venvs\all\Scripts\python.exe"
& "$env:LOCALAPPDATA\Programs\Quarto\bin\quarto.exe" render initiatives\ms-stock-prediction\msft-kursrichtung-fuer-einsteiger.qmd
```

Dieses Einsteigerprojekt prognostiziert, ob der **bereinigte Schlusskurs von
MSFT am nächsten Handelstag höher oder niedriger** liegt. Verwendet wird eine
logistische Regression aus scikit-learn – ein lineares Klassifikationsmodell.

## Ausführen

Im Repository-Root unter PowerShell:

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" initiatives\ms-stock-prediction\train_model.py
```

Mit erneutem Download eines rollierenden Drei-Jahres-Fensters:

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" initiatives\ms-stock-prediction\train_model.py --refresh
```

Das zweite, baumbasierte Vergleichsmodell wird danach so trainiert:

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" initiatives\ms-stock-prediction\train_tree_model.py
```

Die Kursdaten liegen in `data/msft_daily.csv`. Unter `outputs/` entstehen das
auf allen Daten trainierte Nutzmodell, das nur auf dem Trainingsblock trainierte
Evaluationsmodell, Testvorhersagen, die jüngste Prognose, standardisierte
Koeffizienten und Kennzahlen.

## Methodik

- Datenquelle: Yahoo Finance Chart API, Tagesdaten inklusive Adjusted Close
- Ziel: `1`, wenn der nächste Adjusted Close höher ist, sonst `0`
- `trend_7d`: prozentuale Kursänderung über 7 Handelstage
- `volatility_7d`: Schwankungsstärke der täglichen Renditen über 7 Handelstage
- `trend_90d`: prozentuale Kursänderung über 90 Handelstage
- `volatility_90d`: Schwankungsstärke der täglichen Renditen über 90 Handelstage
- Evaluation: die ältesten 80 % werden trainiert, die neuesten 20 % getestet;
  es findet kein zufälliges Mischen statt
- Referenz: Accuracy einer naiven Vorhersage „immer hoch"

Für jede Prognose enden beide Fenster am aktuellen Tag. Das Ziel ist erst die
Richtung des folgenden Handelstags. Dadurch verwendet das Modell keine
zukünftigen Kurse. Die zwei Grundideen bleiben Trend und Volatilität; sie werden
lediglich kurz- und mittelfristig betrachtet.

## Zweites Modell: kleiner Entscheidungsbaum

Das Vergleichsmodell verwendet dieselben vier Eingaben und denselben
chronologischen Testblock. Ein Entscheidungsbaum kann im Unterschied zur
logistischen Regression nichtlineare Regeln lernen, beispielsweise: „Wenn die
7-Tage-Volatilität unter einem bestimmten Wert liegt und der 90-Tage-Trend hoch
ist, dann …“. Mit einer maximalen Tiefe von zwei bleibt der Baum übersichtlich.

Die Wahrscheinlichkeitsschwelle wird in fünf zeitlich geordneten Abschnitten
des Trainingsblocks bestimmt. Der Testblock wird dafür nicht verwendet. Die
gelernten Regeln stehen lesbar in `outputs/tree_rules.txt`; die Ergebnisse in
`outputs/tree_metrics.json`.

Die Modellgüte ist ausschließlich out-of-sample auf dem chronologisch letzten
Datenblock angegeben. Drei Jahre Tagesdaten sind für ein robustes Handelsmodell
eine kleine Stichprobe, und Gebühren, Slippage sowie Regimewechsel sind nicht
modelliert. Das Ergebnis ist keine Anlageberatung und kein Handelssignal.
