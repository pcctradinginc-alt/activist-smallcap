# Querschnitts-Lerner (`src/activist/discovery/learner.py`)

## Wozu neben der Lern-Engine
Die Lern-Engine (`docs/ENGINE.md`) prüft Regeln an seltenen Insiderkäufen mit 126 Tagen Haltedauer. Sie lernt sauber, aber langsam:
Bei heutigen Kosten registriert sie keine Regel, erste Rückmeldungen kämen Mitte 2027. Der Querschnitts-Lerner stellt dieselbe
Frage an **alle** rund 2.000 Aktien des Universums, jeden Monat. Das gibt viel mehr Rückmeldung je Zeit. Kein Handel, keine Mails.

## Was er lernt und wie er besser wird
1. **Prognose:** je Aktie 25 Merkmale als Rang (Kurs, Lieferausfälle, Bilanz, Insider, 13D), nur mit dem, was am Stichtag wirklich
   vorliegt: Kurse 15 Handelstage alt, Form 4 nur aus veröffentlichten Quartalspaketen (45 Tage nach Quartalsende), Bilanzen 120
   Tage nach Periodenende, 13D 15 Handelstage alt. Einstieg am Tag nach dem Stichtag.
2. **Nachlernen:** Bayes-Ridge. Startpunkt sind Vorzeichen aus der Fachliteratur; jeder ausgereifte Monat verschiebt die Gewichte.
   Lernziel ist der Rang der 126-Tage-Rendite. Noch laufende Haltedauern bleiben draußen.
3. **Selbstauswahl:** Sieben Lernvarianten laufen parallel (nur Vorwissen; linear mit kurzem oder langem Gedächtnis, vorsichtig
   oder forsch; zwei mit allen 300 Paarprodukten). Ihr Gewicht folgt ihrer eigenen ausgereiften Trefferquote. Lohnen sich
   Wechselwirkungen eines Tages, wächst deren Gewicht von selbst; veraltet ein Zusammenhang, gewinnt das kurze Gedächtnis.

Tests (`tests/test_learner.py`) belegen an künstlichen Daten: Er lernt gegen falsches Vorwissen um, vergisst nach einem Bruch,
nutzt keine unfertigen Ergebnisse und besteht ohne echten Effekt keine Prüfung.

## Prüfung – Vorab-Festlegung (2026-12-24, vor jeder Berechnung ab 2017)
**Entwicklung nur auf Daten bis 2016-12-31** (spätere Zeilen wurden nicht geladen). Rund 30 Varianten angesehen: 6 Lernziele, 11
Einstellungen der Ridge, Bäume, Paarprodukte, 3 Lernraten, 5 Umschlagsgrenzen. Bäume waren schlechter, das Lernziel war fast egal,
weniger Umschlag war klar besser. Die Werte der Entwicklung sind durch diese Auswahl geschönt.

Messwerte je Monat, aneinandergrenzende Zeiträume ohne Überlappung:

| | Messwert |
|---|---|
| V1 | Rangkorrelation zwischen Prognose und Folgerendite |
| V2 | bestes Fünftel minus Mittel aller Universumsaktien, vor Kosten |
| V3 | Mittel aller Universumsaktien minus schlechtestes Fünftel, vor Kosten |
| V4 | Depot mit 20 Plätzen (verkaufen erst, wenn die Aktie aus den besten 40 % fällt) minus Mittel aller Universumsaktien, nach Kosten aus `config/params.yaml` |

p-Werte einseitig, Block-Bootstrap über Monate (Block 3), Holm über die geprüften Messwerte.
- **Validierung 2017–2020:** einmal, alle vier, Grenze Holm-p < **0,0125** (verschärft: vierter Bestätigungsversuch in diesem Zeitraum).
- **Verschluss 2021 bis heute:** einmal, nur Messwerte, die die Validierung bestehen, Grenze Holm-p < 0,05. Besteht keiner, wird der
  Zeitraum nicht geladen.
- V1–V3 belegen ein **Signal**, aber keinen Gewinn. Nur V4 heißt „lohnt sich nach Kosten“.
- **Erwartung:** V1 kann bestehen. V4 hat bei 48 Monaten und 20 Aktien kaum Trennschärfe (Entwicklung: t ≈ 1) und besteht
  wahrscheinlich nicht, selbst wenn der Vorteil echt ist.
- Bekannte Vorbelastung: Aus früheren Läufen ist bekannt, dass K1 und M3 in 2017–2020 gescheitert sind. Der Lerner wurde danach
  entworfen. Endgültig zählt deshalb nur der Vorwärtstest.
- Nach dem Lauf wird nichts nachgebessert.

## Ergebnis Fassung 1 (einmaliger Lauf, Festlegung Commit d05d5b1, Zahlen in `reports/learner_study.json`)
| | Entwicklung 2012–2016, je Monat | Validierung 2017–2020, je Monat | p | Holm-p | bestanden |
|---|---:|---:|---:|---:|---|
| V1 Rangkorrelation | +0,074 | +0,043 | 0,012 | 0,049 | nein (Grenze 0,0125) |
| V2 bestes Fünftel | +0,5 % | −0,6 % | 0,88 | 1 | nein |
| V3 schlechtestes Fünftel gemieden | +0,9 % | −0,0 % | 0,54 | 1 | nein |
| V4 Depot nach Kosten | +0,3 % | −1,6 % | 0,99 | 1 | nein |

**Fassung 1 ist nicht bestanden.** Der Verschluss ab 2021 wurde nicht geladen.
