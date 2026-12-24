# Querschnitts-Lerner (`src/activist/discovery/learner.py`)

## Wozu neben der Lern-Engine
Die Lern-Engine (`docs/ENGINE.md`) prüft Regeln an seltenen Insiderkäufen mit 126 Tagen Haltedauer. Sie lernt sauber, aber langsam:
Bei heutigen Kosten registriert sie keine Regel, erste Rückmeldungen kämen Mitte 2027. Der Querschnitts-Lerner stellt dieselbe
Frage an **alle** rund 2.000 Aktien des Universums, jeden Monat. Das gibt viel mehr Rückmeldung je Zeit. Kein Handel, keine Mails.

**Stand:** Fassung 1 ist in der Prüfung durchgefallen. Fassung 2 läuft seit 2026-12-24 vorwärts und ist nicht belegt.
Betrieb: `learner_live.py`, monatlich in `.github/workflows/engine.yml`; Bericht `reports/learner.md`.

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

## Warum Fassung 1 scheiterte (Diagnose nur in den verbrauchten Jahren bis 2020)
Die 20 besten Aktien waren fast durchweg kleine Regionalbanken. Banken haben viel Kasse, niedrige Schwankung und hohe
Gewinnrendite; branchenblinde Merkmale halten das für Qualität. Das Depot war eine Branchenwette und verlor vor allem 2020.

## Fassung 2 (2026-12-24, festgelegt vor der ersten eingefrorenen Prognose)
- **Alle Ränge, das Lernziel und die Prognose gelten innerhalb der Branche** (zwölf Gruppen aus dem SIC-Code, je Meldetag aus den
  kostenlosen SEC Financial Statement Data Sets; vor der ersten Meldung gilt der erste bekannte Code).
- **Höchstens 5 von 20 Depotplätzen je Branche**, wie `max_sector` in `config/risk_limits.yaml`.
- Alles andere unverändert.
- 2012–2020 ist für diese Fassung vollständig Entwicklungszeitraum. Werte daraus sind kein Nachweis:

| | 2012–2016, je Monat (t) | 2017–2020, je Monat (t) |
|---|---:|---:|
| V1 Rangkorrelation | +0,058 (5,2) | +0,039 (3,1) |
| V2 bestes Fünftel | +0,4 % (2,2) | −0,2 % (−0,8) |
| V3 schlechtestes Fünftel gemieden | +0,9 % (3,3) | +0,5 % (1,2) |
| V4 Depot nach Kosten | +0,1 % (0,2) | −0,7 % (−1,3) |

  Der Lerner erkennt Verlierer besser als Gewinner. Ein Kaufdepot verdient damit nach heutigen Kosten nichts.
- **Verschluss:** Ergebnisse von 2021 bis 2026-12-24 bleiben ungeöffnet. Sie werden weder angezeigt noch gelernt (`learner_live.SEALED`);
  Kurse dieser Jahre dienen nur als Merkmale heutiger Prognosen.

### Vorwärtstest (einziger Nachweisweg)
Je Kalendermonat wird eine Prognose für alle Aktien mit Prüfsumme in `journal/learner/` eingefroren, bevor die gemessene Rendite
beginnt. Vorhandene Dateien werden nie überschrieben; eine veränderte Datei bricht den Lauf ab. Abgerechnet wird von Prognose zu
Prognose, V1 bis V4 wie oben. Nachweis über einen e-Wert je Messwert (Wettrechnung, jederzeit ablesbar, ohne Strafe für häufiges
Hinsehen): belegt ab **20**, in fester Reihenfolge V1 → V3 → V2 → V4. Ein Messwert zählt erst, wenn alle davor belegt sind; so
bleibt der Fehlalarm insgesamt bei höchstens 5 %. Die Wettrechnung setzt voraus, dass ein Monat den folgenden nicht vorhersagt; das
gilt näherungsweise.

Dauer bis zum Nachweis (Simulation, Streuung aus 2012–2020):

| Messwert | angenommene Stärke je Monat | typische Dauer |
|---|---|---:|
| V1 | +0,045 (Mittel 2012–2020) | 33 Monate |
| V1 | +0,025 (halbiert) | 66 Monate |
| V3 | +0,65 % | 160 Monate |
| V4 | +0,5 % (optimistisch; gemessen wurde ein negativer Wert) | rund 300 Monate |

Ändert sich das Verfahren, steigt `VERSION`, und der Vorwärtstest beginnt von vorn. Nachlernen und Umgewichten der Varianten sind
Teil des Verfahrens und zählen nicht als Änderung.

### Geprüft und verworfen: Warnung vor Aktivisten- und Insiderkäufen
Liegt eine Aktie im schlechtesten Fünftel, blieb sie 2012–2016 auch nach 13D (Abstand 1,7 % je Monat, t = 3,1) oder Insiderkauf (1,3 %, t = 2,9)
zurück. 2017–2020 verschwand der Abstand (−0,4 % und −0,3 %). Die Warnung geht deshalb nicht in Mails oder Auswahl ein.
