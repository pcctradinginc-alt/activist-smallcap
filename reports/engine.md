# Lern-Engine (Stand 2026-12-26)

Nur vorwärts gültig: Für jede Regel zählen ausschließlich Insiderkäufe, die nach ihrer Registrierung gemeldet wurden.
Online-Testen: Regel Nr. j braucht einen e-Wert ≥ 1/(α·γ_j), α = 0.05, γ_j = 1/(j(j+1)) – falsche Bestätigung insgesamt höchstens 5%, auch bei unbegrenzt vielen Regeln (exakt bei unabhängigen Fällen); der e-Wert wird mit dem Designeffekt D gedämpft (e^(1/D)), weil gleichzeitige Fälle Marktschocks teilen; dazu Block-Bootstrap (p < 0.05).
Kein Handel, keine Freigabe – eine bestätigte Regel ist ein Vorschlag an den Eigentümer.

Daten: Käufe im Universum 72559, Kurse bis 2026-11-30, Meldungen bis 2026-09-30.
Suche: 1101 Regeln bewertet (Grundraum + Verfeinerung der besten 10); Selbstkalibrierung κ = 1.00 (noch keine Vorwärtsdaten, Startwert).

| Nr. | Regel | Status | registriert | Vorwissen netto | n vorwärts | ohne Rendite | Ø netto vorwärts | D | e-Wert gedämpft | e-Schwelle | Bootstrap-p |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Organmitglied und Marktwert < 300 Mio. $ (252 Tage) | aktiv | 2026-12-26 | -0.2% | 0 | 0 | – | – | 1.00 | 40 | – |
| 2 | Organmitglied und Bestand +25% oder mehr (252 Tage) | aktiv | 2026-12-26 | -0.6% | 0 | 0 | – | – | 1.00 | 120 | – |
| 3 | Organmitglied und Kurs gestiegen in 126 Tagen und Kauf ≥25.000 $ (252 Tage) | aktiv | 2026-12-26 | -0.8% | 0 | 0 | – | – | 1.00 | 240 | – |

## Rangfolge des Vorwissens (beste 15)

| Regel | n | Ø brutto | Ø netto | netto je Jahr | Vorwissen | lohnt ab Position |
|---|---|---|---|---|---|---|
| Organmitglied und Marktwert < 300 Mio. $ (252 Tage) | 2023 | +6.3% | +1.8% | +1.8% | -0.2% | 526 € |
| Organmitglied und ≥2 Insider in 30 Tagen und Marktwert < 300 Mio. $ (252 Tage) | 1196 | +7.8% | +3.3% | +3.3% | -0.1% | 376 € |
| Organmitglied und Bestand +10% oder mehr und Marktwert < 300 Mio. $ (252 Tage) | 1549 | +7.0% | +2.5% | +2.5% | -0.2% | 446 € |
| ≥2 Insider in 30 Tagen und Marktwert < 300 Mio. $ (252 Tage) | 1197 | +7.7% | +3.2% | +3.2% | -0.2% | 388 € |
| Organmitglied und Marktwert < 600 Mio. $ (252 Tage) | 2879 | +5.1% | +0.9% | +0.9% | -0.2% | 682 € |
| Organmitglied und Bestand +10% oder mehr und Marktwert < 600 Mio. $ (252 Tage) | 2218 | +5.5% | +1.4% | +1.4% | -0.3% | 594 € |
| Organmitglied und ≥2 Insider in 30 Tagen und Marktwert < 600 Mio. $ (252 Tage) | 1645 | +5.6% | +1.4% | +1.4% | -0.5% | 593 € |
| ≥2 Insider in 30 Tagen und Marktwert < 600 Mio. $ (252 Tage) | 1645 | +5.6% | +1.4% | +1.4% | -0.5% | 595 € |
| Organmitglied und Kauf ≥25.000 $ und Marktwert < 300 Mio. $ (252 Tage) | 1488 | +6.2% | +1.7% | +1.7% | -0.6% | 543 € |
| Marktwert < 300 Mio. $ (252 Tage) | 2176 | +5.5% | +1.0% | +1.0% | -0.6% | 677 € |
| Organmitglied und ≥3 Insider in 30 Tagen und Marktwert < 600 Mio. $ (252 Tage) | 948 | +6.7% | +2.5% | +2.5% | -0.6% | 445 € |
| Organmitglied und Bestand +25% oder mehr und Marktwert < 600 Mio. $ (252 Tage) | 1795 | +5.4% | +1.2% | +1.2% | -0.6% | 625 € |
| Bestand +10% oder mehr und Marktwert < 600 Mio. $ (252 Tage) | 2331 | +4.9% | +0.8% | +0.8% | -0.6% | 722 € |
| ≥2 Insider in 30 Tagen und Bestand +25% oder mehr und Marktwert < 600 Mio. $ (252 Tage) | 991 | +6.8% | +2.7% | +2.7% | -0.6% | 430 € |
| ≥3 Insider in 30 Tagen und Marktwert < 600 Mio. $ (252 Tage) | 948 | +6.7% | +2.4% | +2.4% | -0.6% | 452 € |

Grenzen: Überlappende Haltedauern verschiedener Fälle sind nicht unabhängig; deshalb zusätzlich Bootstrap über
Einstiegsmonate. Das Vorwissen ist eine Rangfolge der besten Regeln eines großen Suchraums, also durch Auswahl geschönt;
genau das misst und korrigiert κ, sobald Vorwärtsdaten vorliegen.
Kosten aus config/params.yaml: Position 1000 €, hin und zurück 4.5% unter 300 Mio. $, sonst 3.5%.
