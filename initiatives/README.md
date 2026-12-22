# Initiativen

Dieser Bereich enthält domänenspezifische Ideen, Recherchen, Belege,
Lernprojekte und Proofs of Concept. Wiederverwendbare Agenten-, Workflow- und
Ausführungsinfrastruktur liegt dagegen in den dafür vorgesehenen Bereichen auf
Repository-Ebene.

## Aktuelle Initiativen

- [kotlin-android-app](kotlin-android-app/README.md) — Best-practice Basis für
  eine native Android-App mit Kotlin, Jetpack Compose und einem testbaren
  Single-Activity-Aufbau.

- [data-style-guide](data-style-guide/README.md) — Gemeinsames Style-System
  für Data Raccoon / Data Janitor mit Master-Referenz und Vorlagen für
  Beamer, HTML und Quarto.

- [audio-restoration](audio-restoration/README.md) — Reproduzierbare, lokale
  Restaurierung beschädigter Sprachaufnahmen mit abgestuften
  Bereinigungsprofilen. Private Quellen und erzeugte Audiodateien bleiben
  außerhalb der Versionsverwaltung.
- [cologne-tax-improvements](cologne-tax-improvements/README.md) —
  Evidenzorientierter Proof of Concept zur Untersuchung öffentlicher Ausgaben
  der Stadt Köln. Das Projekt identifiziert nachvollziehbare Prüfkandidaten,
  nicht vermeintliche Verschwendung oder Fehlverhalten.
- [daggerheart-rpg-template](daggerheart-rpg-template/README.md) —
  Wiederverwendbare, hierarchisch erschlossene Kampagnenstruktur für ein
  inoffizielles Fantasy-Pen-&-Paper-Rollenspiel mit Daggerheart.
- [demokratische-partizipation-ki](demokratische-partizipation-ki/README.md) —
  Ideensammlung für KI-gestützte Bürgerbeteiligung, transparentere politische
  Prozesse, inklusive Zugänge und effizientere Verwaltungsabläufe.
- [mc-mod-core](mc-mod-core/README.md) — Kontrollierte, schrittweise Entwicklung
  des Kerns einer Fabric-Mod mit Mana-Lebenszyklus, abgegrenzten Aufgaben und
  unabhängigen Prüfungen über den Model Execution Harness.
- [ms-stock-prediction](ms-stock-prediction/README.md) — Einsteigerorientiertes
  Quarto-Lernprojekt zur Prognose der täglichen Kursrichtung der
  Microsoft-Aktie mit einem linearen Modell und erklärenden Visualisierungen.
- [rhein-pegel](rhein-pegel/README.md) — Lokale Visualisierung der
  durchschnittlichen Wochenabflüsse des Rheins am Pegel Köln einschließlich
  eines gleitenden 200-Tage-Mittels auf Basis von PEGELONLINE-Daten.
- [spider-man-production-graph](spider-man-production-graph/README.md) —
  Evidenzbasierter Produktionsgraph zur Rekonstruktion von Filmproduktionen;
  erster Anwendungsfall ist *Spider-Man: Brand New Day* mit Production Design
  als Pilotbereich.
- [sunlight-graph](https://github.com/data-raccoon/ai-tool-support/tree/main/sunlight-graph)
  — SVG-Charts, die Tageslicht, Dämmerungsphasen und finstere Nacht für einen
  Ort vom Winter- bis zur Sommersonnenwende darstellen („the light returns“);
  Generator in TypeScript ohne Laufzeitabhängigkeiten. **Umgezogen** in das
  eigene Repo [ai-tool-support](https://github.com/data-raccoon/ai-tool-support),
  siehe „Werkzeug-Repos“ unten.
- [vector-earth](vector-earth/README.md) — Lokales Experiment zur
  3D-Visualisierung geografischer Länder- und Kontinentdaten mit Natural Earth,
  SQLite/SpatiaLite, FastAPI und CesiumJS.
- [yt-clip-extraction](yt-clip-extraction/README.md) — Kleines Werkzeug zum
  gezielten Extrahieren eines Zeitabschnitts aus einem YouTube-Video, ohne
  zuvor das vollständige Video herunterzuladen.
- [yt-lists](yt-lists/README.md) — Edge-Erweiterung, die das YouTube-Dialogfenster
  „In Playlist speichern“ durchsuchbar macht und nach dem Anhaken offen hält;
  Basis für eine lokale Videolisten-Verwaltung außerhalb von YouTube.

- [pdf-crop](https://github.com/data-raccoon/ai-tool-support/tree/main/pdf-crop)
  — Dependency-freies Python-Werkzeug zum visuellen Ausschneiden ausgewählter
  Seitenbereiche aus PDFs über inkrementelle Updates. **Umgezogen** in das
  eigene Repo [ai-tool-support](https://github.com/data-raccoon/ai-tool-support),
  siehe „Werkzeug-Repos“ unten.

## Werkzeug-Repos

Wiederverwendbare Werkzeuge liegen nicht in `initiatives/`, sondern in
eigenen Repos, damit sie projektübergreifend nutzbar sind:

- [ai-tool-support](https://github.com/data-raccoon/ai-tool-support) —
  Sammlung eigenständiger Werkzeuge mit jeweils eigenem README, Tests und
  `AGENTS.md`. Aktuell enthalten: **daylight-charts** (`sunlight-graph/`),
  **pdf-crop** (`pdf-crop/`).
  Lokaler Checkout: `C:\git\ai-tool-support`.

## Ablagekonvention

Jede Initiative liegt in einem eigenen Unterverzeichnis und sollte mindestens
eine `README.md` mit Zweck, aktuellem Stand, Datenquellen und Ausführungshinweisen
enthalten. Initiative-spezifische Regeln gehören in ein lokales `AGENTS.md`;
generierte Laufzeitdaten, Zugangsdaten und private Quelldateien gehören nicht in
die Versionsverwaltung.
