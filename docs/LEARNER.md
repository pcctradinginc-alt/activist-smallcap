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
- 2012–2020 ist für diese Fassung vollständig Entwicklungszeitraum. Werte daraus sind kein Nachweis.
- **Verschluss:** Ergebnisse von 2021 bis 2026-12-24 bleiben ungeöffnet. Sie werden weder angezeigt noch gelernt (`learner_live.SEALED`);
  Kurse dieser Jahre dienen nur als Merkmale heutiger Prognosen.

### Vorwärtstest
Etwa jeden Monat (am 24., mindestens 25 Tage Abstand) wird eine Prognose für alle Aktien mit Prüfsumme in `journal/learner/`
eingefroren, bevor die gemessene Rendite beginnt. Vorhandene Dateien werden nie überschrieben; eine veränderte Datei bricht den Lauf ab.

**Prüfplan (2026-12-24, festgelegt vor der ersten abgerechneten Rendite).** Ziel: Signalnachweis in 6 bis 12 statt 33 Monaten, ohne die
Fehlalarmgrenze von 5 % anzuheben.
- Gemessen wird in vier Abschnitten je Monat (S1 bis S3); S4 monatlich.
- Geprüft wird nur nach **6, 9, 12, 18, 24 und 36** abgerechneten Monaten. Belegt ab **t = 2,3** an einem dieser Termine. Die Grenze enthält den
  Aufschlag für sechsmaliges Hinsehen (Simulation: 2,22; mit Dreimonatsblöcken der echten Reihen höchstens 5,3 % Fehlalarm bei 2,22).
- Feste Reihenfolge S1 → S2 → S3 → S4. Ein Messwert zählt erst, wenn alle davor belegt sind.

Rückprobe: Prüfplan an jedem Stichtag 2012–2019 neu gestartet, jeder Messwert für sich. Dieselben Jahre dienten der Entwicklung, die
Anteile sind also eher zu günstig:

| | Messwert | t 2012–2016 | t 2017–2020 | belegt bis Monat 6 | bis 9 | bis 12 |
|---|---|---:|---:|---:|---:|---:|
| S1 | Rangsignal: Prognose gegen Folgerendite | +6,4 | +5,1 | 55 % | 81 % | 88 % |
| S2 | dasselbe, bereinigt um Branche, Marktrisiko, Schwankung, Größe | +5,9 | +3,0 | 26 % | 45 % | 60 % |
| S3 | wie S2, in Ertrag statt Rang, vor Kosten | +4,8 | +1,3 | 16 % | 27 % | 38 % |
| S4 | Depot mit 20 Plätzen gegen Universum, nach Kosten | +0,2 | −1,3 | 0 % | 1 % | 1 % |

**Was ein Beleg bedeutet.**
- **S1:** Die Rangfolge sagt etwas voraus. Das kann der bekannte Effekt sein, dass ruhige Aktien wilde schlagen. Kein neues Alpha.
- **S2:** Es bleibt Vorhersagekraft jenseits der bekannten Risiken. Erst das spricht für eigenständiges Alpha.
- **S3:** Sie zeigt sich auch in Ertrag, nicht nur in der Rangfolge.
- **S4:** Es lohnt sich nach Kosten.

Termine: Abgerechnet wird, sobald die Kurse vorliegen (rund ein Monat Verzug). Monat 6 wird Ende Juli 2027 geprüft, Monat 9 Ende Oktober
2027, Monat 12 Ende Januar 2028.

### Abkürzung: Verschluss öffnen (nur mit ausdrücklicher Freigabe des Eigentümers)
Die Jahre 2021 bis 2026 sind für diesen Lerner ungesehen. Einmal geöffnet, beantworten sie dieselbe Frage sofort, sind danach aber für jede
spätere Idee verbraucht. Regel, falls freigegeben: ein einziger Lauf mit unverändertem Code, S1 → S2 → S3 → S4, belegt ab t = 2,0 je Messwert.

### Geprüft und verworfen: frischere Daten
Insiderkäufe bis zum Vortag statt aus Quartalspaketen und Kurse vom Vortag statt 15 Tage alt änderten die Trennschärfe kaum (S1: t 8,4 bis 8,5
statt 8,5 über 2012–2020; S2: 5,7 bis 5,9 statt 5,6). Ein täglicher Zusatzabruf lohnt nicht.

Ändert sich das Verfahren, steigt `VERSION`, und der Vorwärtstest beginnt von vorn. Nachlernen und Umgewichten der Varianten sind
Teil des Verfahrens und zählen nicht als Änderung.

### Geprüft und verworfen: Warnung vor Aktivisten- und Insiderkäufen
Liegt eine Aktie im schlechtesten Fünftel, blieb sie 2012–2016 auch nach 13D (Abstand 1,7 % je Monat, t = 3,1) oder Insiderkauf (1,3 %, t = 2,9)
zurück. 2017–2020 verschwand der Abstand (−0,4 % und −0,3 %). Die Warnung geht deshalb nicht in Mails oder Auswahl ein.
