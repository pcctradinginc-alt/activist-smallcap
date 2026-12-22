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
- **Stufe 1 (2010–2016), v1:** keine Hypothese besteht. H1 (+3,2 % brutto, Holm 0,004) und H10 (+3,7 %, Holm 0,002) haben einen
  Bruttovorsprung, die Kosten zehren ihn auf. H8 (neue 13D) brutto −2,8 %. 2017 ff. nicht berechnet.
- **Weitere Suche nur in 2010–2016 (32 Zeilen: 16 Varianten × 126/252 Tage).** Beste: K1 unten; der dortige Wert ist durch Auswahl
  geschönt. Prüfungen: ohne 10 beste Fälle +4,7 % brutto; netto positiv bis 8 % Kosten; auch 1 oder 2 Insider wirken in dieser
  Größenklasse (+6,7 %, +8,2 %), das Cluster ist also nicht der alleinige Träger. Placebo: gleiche Firmen ohne Kauf ±180 Tage
  −4,8 %, Zufallsaktien unter 300 Mio. $ −4,3 %.

## Fassung 2 (2026-12-22, festgelegt vor jeder Berechnung für 2017 ff.)
Einziger Kandidat **K1**: mindestens 3 verschiedene Organmitglieder kaufen binnen 30 Tagen (H1), Marktwert 50 bis unter 300 Mio. $,
Haltedauer **252** Handelstage, je Emittent ein Ereignis in 252 Tagen, Kosten 4,5 %. Alles andere wie oben.
- **Validierung** Einstieg 2017–2020: Nettomittel > 0 und p < 0,05 (einseitig, netto). Ein Test, daher keine Korrektur.
- **Verschluss** Einstieg ab 2021 mit voller Haltedauer: nur bei bestandener Validierung, einmal, gleiche Bedingung.
- Scheitert K1, wird es verworfen und nicht nachgebessert.

## Protokoll der Läufe, Fassung 2
- **Validierung K1 (einmalig, Commit 42cf842):** n = 445, brutto +6,6 %, netto +2,1 % (90 %: −3,3 % bis +6,8 %), Median brutto −4,8 %,
  p = 0,26 → **nicht bestanden, K1 verworfen**. Verschluss ab 2021 nicht berechnet und weiter unberührt.

## Fassung 3: Odd-Lot-Rückkaufangebote (2026-12-22, festgelegt vor jeder Renditeberechnung)
**Mechanismus.** Bei Rückkaufangeboten (SC TO-I) werden Bestände unter 100 Aktien oft vorrangig und voll bedient. Der Vorteil ist
auf rund 99 Aktien je Depot begrenzt und deshalb für große Anleger uninteressant.

**Fälle.** Erstmeldung SC TO-I, keine Fonds, Stammaktien, Vorrang für unter 100 Aktien im Text, Preis oder Spanne lesbar,
kein Optionstausch, Emittent im Kurspanel. **Einstieg** erster Schlusskurs ab dem Handelstag nach der Meldung (höchstens 5 Tage).
**Stückzahl** 99, höchstens 1.600 $; mindestens 300 $.
**Erlös.** Gemeldeter Endpreis; fehlt er: unteres Ende der Spanne. Abgebrochen: Marktkurs nach Ablauf. Ein höherer Marktkurs am
Ende wird nicht gutgeschrieben. **Kosten** 2 × 11 $ je Position, 2 × 0,25 %, halbe Spanne 1 % beim Kauf.
**Vergleich** mittlere Rendite des Universums über dieselben Tage.

| | Regel |
|---|---|
| T1 | alle Fälle mit Einstieg höchstens zum oberen Ende der Spanne |
| T2 | Einstieg mindestens 2 % unter dem unteren Ende |

**Stufen.** Entdeckung 2010–2018: Nettovorsprung > 0, Holm-p < 0,05 über T1 und T2. Bestätigung ab 2019: nur Überlebende, einmal,
p < 0,025 (zweiter Bestätigungsversuch dieser Studie). Bootstrap über Monate wie oben. Textauswertung wird nur anhand der
Dokumente geprüft und korrigiert, nie anhand der Renditen.

## Ergebnis Fassung 3 (Odd-Lot, Entdeckung 2010–2018)
- Vor der Renditeberechnung: Endpreis-Erkennung berichtigt (las teils den Höchstpreis der Spanne); 14 Belegstellen geprüft.
- T1: n = 101, brutto +1,7 %, netto −3,2 % (90 %: −4,5 % bis −2,0 %). T2: n = 14, netto −0,3 %, zu wenige Fälle.
  → **beide nicht bestanden**; Bestätigungszeitraum ab 2019 nicht berechnet.

## Gesamtstand 2026-12-22
Kein Nachweis. Nicht berechnet und für künftige, andere Hypothesen verfügbar: Insiderkäufe ab 2021, Odd-Lot-Angebote ab 2019.
Je weiterem Bestätigungsversuch ist die p-Grenze zu verschärfen.

**Vorwärtstest von K1 lohnt nicht.** Mit Streuung und Vorsprung aus der Validierung (Näherung, 80 % Power, 1.000 € je Position):

| Gebühr je Order | Netto je Fall | nötige Fälle | Jahre bei ~111 Fällen/Jahr |
|---|---:|---:|---:|
| 10 € | +2.1 % | 6.169 | 55 |
| 5 € | +3.1 % | 2.801 | 25 |
| 1 € | +3.9 % | 1.761 | 16 |

## Fassung 4: Querschnitt und Aktivisten-Bilanz (2026-12-22, festgelegt vor jeder Berechnung)
Grund: Ereignisse sind zu selten für einen Nachweis. Ein monatlicher Querschnitt liefert mehr Fälle.

**Daten.** XBRL-Frames der SEC (Jahreswerte und Stichtage), nutzbar erst 120 Tage nach Periodenende. Grenze: Frames zeigen den
zuletzt gemeldeten Wert, spätere Berichtigungen sind also möglich.
**Universum** wie bisher (50 Mio. bis 2 Mrd. $, ab 1 $). **Bildung** alle 21 Handelstage, Einstieg erster Kurs nach dem Stichtag
(höchstens 5 Tage), Haltedauer 252 Tage. **Vergleich** Mittel aller Universumsaktien desselben Stichtags. **Kosten** wie bisher (3,5/4,5 %).

Merkmale als Rang im Querschnitt: Eigenkapital/Marktwert, operativer Cashflow/Marktwert, Gewinn/Bilanzsumme, Kasse/Marktwert,
Verwässerung über 1 Jahr (weniger = besser), Kursentwicklung 126 Tage, Schwankung 126 Tage (weniger = besser),
Insiderkäufer der letzten 90 Tage. Fehlend = Mitte; mindestens 5 der 8 müssen vorliegen.

| | Regel (je Stichtag die 20 besten Aktien) |
|---|---|
| M1 | gleichgewichtetes Mittel der Ränge |
| M2 | Ridge auf den Rängen, jährlich vorwärts trainiert, nur abgeschlossene Fälle |
| M3 | M1 nur unter Aktien mit mindestens 2 Insiderkäufern in 90 Tagen (beste 20 oder alle) |
| M4 | neue 13D eines Melders mit mindestens 3 abgeschlossenen früheren Fällen und positivem mittlerem Vorsprung daraus |

**Stufen.** Entdeckung, Stichtage 2011–2016: Netto > 0 und Holm-p < 0,05 (netto, 4 Tests, Blocklänge 12 Monate). Validierung 2017–2020:
nur der Kandidat mit dem kleinsten p, einmal, p < 0,0167 (dritter Versuch). Verschluss ab 2021: nur bei Bestehen, einmal, p < 0,05.

## Läufe Fassung 4
- **Entdeckung 2011–2016:** M3 besteht (n = 1.383, brutto +8,4 %, netto +4,3 %, 90 %: +1,5 % bis +7,4 %, Holm-p 0,0488, knapp).
  M1 netto +2,6 % (p 0,17), M2 +4,3 % (p 0,14), M4 +6,4 % (nur 31 Fälle, p 0,10) bestehen nicht.
- Kandidat für die einmalige Validierung 2017–2020: **M3, unverändert**, Grenze p < 0,0167.
- **Validierung M3 (einmalig, Commit 0e32120):** n = 950, brutto +0,8 %, netto −3,2 % (90 %: −7,7 % bis +1,2 %), p = 0,88
  → **nicht bestanden, M3 verworfen**. Verschluss ab 2021 nicht berechnet.
- **Stand danach:** 2017–2020 ist nach zwei Validierungen (K1, M3) für verwandte Regeln weitgehend verbraucht. Unberührt bleiben
  Querschnitt und Insiderkäufe ab 2021 sowie Odd-Lot-Angebote ab 2019. Sie sollen erst für eine neue, unabhängig begründete
  Hypothese geöffnet werden.
