# Entdeckungsstudie US-Small-Caps – Vorab-Festlegung (2026-12-22, vor Sichtung jeder Zahl)

Getrennt vom eingefrorenen Haupttest. Nur kostenlose SEC-Daten. Ziel: große Stichprobe statt weniger 13D-Fälle.

**Daten.** Kurse aus den Fails-to-Deliver-Dateien (Schlusskurs des Vortags; enthält später verschwundene Aktien).
Identität: CIK und Ticker aus der Form-4-Meldung selbst, CUSIP aus der FTD-Zeile dieses Tickers zu dieser Zeit.
Marktwert: XBRL-Aktienzahl mit Stichtag mindestens 100 Tage zurück.

**Universum.** Marktwert 50 Mio. bis 2 Mrd. $, Kurs ab 1 $, keine Fonds.
**Einstieg.** Erster verfügbarer Schlusskurs ab dem Handelstag nach der Meldung (höchstens 5 Handelstage später).
**Haltedauer.** 126 Handelstage; einziger Testhorizont. Andere Horizonte werden nicht gerechnet.
**Vergleich.** Mittlere Rendite aller Universumsaktien derselben Woche in derselben Zelle (3 Größen- × 3 Momentumklassen),
gleiche Kursquelle, gleiche Behandlung verschwundener Aktien.
**Verschwundene Aktien.** Letzter Kurs; unter 2 $ zusätzlich −30 %. Renditen gekappt bei +300 % (Ereignis und Vergleich).
**Kosten hin und zurück.** 2 × (10 € auf 1.000 € + 0,25 % + halbe Spanne 1,0 % unter 300 Mio. $, sonst 0,5 %) = 4,5 % bzw. 3,5 %.
**Doppelungen.** Je Hypothese und Emittent höchstens ein Ereignis in 126 Handelstagen.

## Hypothesen (alle: Käufe am offenen Markt, Code P, gemeldet binnen 10 Tagen)
| | Regel | Mechanismus |
|---|---|---|
| H1 | mindestens 3 verschiedene Organmitglieder kaufen binnen 30 Tagen | unabhängige gleiche Einschätzung |
| H2 | Kauf ab 100.000 $ nach Kursrückgang von mindestens 30 % in 126 Tagen | Überreaktion |
| H3 | Organmitglied kauft binnen 90 Tagen nach erster 13D | Insider bestätigt Aktivisten |
| H4 | erster Kauf eines Organmitglieds im Unternehmen seit 730 Tagen, ab 100.000 $ | seltene Käufe sind keine Routine |
| H5 | Finanzvorstand kauft ab 25.000 $ | bester Einblick in Zahlen |
| H6 | 10-%-Aktionär ohne Organfunktion kauft ab 250.000 $ in 30 Tagen | Aufstockung wird binnen 2 Tagen sichtbar |
| H7 | Kauf ab 100.000 $ und eigener Bestand steigt um mindestens 25 % | Überzeugung |
| H8 | neue 13D (Vergleichsmaßstab, bisheriger Ansatz) | Aktivismus |
| H9 | Kauf ab 25.000 $, größter Lieferausfall der letzten 30 Tage mindestens 0,3 % der Aktien | Kauf gegen Leerverkaufsdruck |
| H10 | oberstes Fünftel eines Ridge-Modells über alle Insiderkäufe ab 25.000 $, jährlich vorwärts trainiert | Kombination |

## Drei Stufen
1. **Entdeckung**, Einstieg 2010–2016: Bruttovorsprung mit Holm-p < 0,10 über alle 10 **und** Nettomittel > 0.
2. **Validierung**, 2017–2020: nur Überlebende; Nettovorsprung > 0 mit Holm-p < 0,05.
3. **Verschluss**, ab 2021: nur Überlebende von Stufe 2; ein einziger Lauf; Nettovorsprung > 0 mit Holm-p < 0,05.

p-Werte: einseitig, Block-Bootstrap über Einstiegsmonate (Blocklänge 6). Ergebnisse späterer Stufen werden für
ausgeschiedene Hypothesen nicht berechnet und nicht angezeigt. Fehlerkorrekturen am Code nach Stufe 1 werden unten vermerkt.
Auch ein Bestehen aller Stufen ist kein Beweis: Nachweis erst durch den Vorwärtstest.

## Protokoll der Läufe
- Vor Stufe 1: Splitliste um 1:6, 1:7, 1:8 ergänzt (Apple 2014 nicht erkannt). Abgleich mit Yahoo, 150 Zufallsfälle: Korrelation der 126-Tage-Rendite 0,976, Median-Abweichung 0,5 Prozentpunkte; für 122 von 272 Versuchen lieferte Yahoo keine vergleichbare Reihe.
