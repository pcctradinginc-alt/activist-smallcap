# Lern-Engine (Stand 2026-12-22)

Nur vorwärts gültig: Für jede Regel zählen ausschließlich Insiderkäufe, die nach ihrer Registrierung gemeldet wurden.
Online-Testen: Regel Nr. j braucht einen e-Wert ≥ 1/(α·γ_j), α = 0.05, γ_j = 1/(j(j+1)) – falsche Bestätigung insgesamt höchstens 5%, auch bei unbegrenzt vielen Regeln (exakt bei unabhängigen Fällen); der e-Wert wird mit dem Designeffekt D gedämpft (e^(1/D)), weil gleichzeitige Fälle Marktschocks teilen; dazu Block-Bootstrap (p < 0.05).
Kein Handel, keine Freigabe – eine bestätigte Regel ist ein Vorschlag an den Eigentümer.

Daten: Käufe im Universum 72559, Kurse bis 2026-11-30, Meldungen bis 2026-09-30.
Suche: 618 Regeln bewertet (Grundraum + Verfeinerung der besten 10); Selbstkalibrierung κ = 1.00 (noch keine Vorwärtsdaten, Startwert).

| Nr. | Regel | Status | registriert | Vorwissen netto | n vorwärts | ohne Rendite | Ø netto vorwärts | D | e-Wert gedämpft | e-Schwelle | Bootstrap-p |
|---|---|---|---|---|---|---|---|---|---|---|---|
| – | keine Regel registriert: keine hat nach Kosten ein positives erwartetes Ergebnis | | | | | | | | | | |

## Rangfolge des Vorwissens (beste 15)

| Regel | n | Ø brutto | Ø netto | geschrumpft × κ | lohnt ab Position |
|---|---|---|---|---|---|
| ≥3 Insider in 30 Tagen und Marktwert < 600 Mio. $ | 1156 | +4.3% | +0.1% | -1.7% | 955 € |
| Organmitglied und ≥3 Insider in 30 Tagen und Marktwert < 600 Mio. $ | 1154 | +4.3% | +0.1% | -1.7% | 955 € |
| Kauf ≥25.000 $ und Marktwert < 600 Mio. $ | 3115 | +3.1% | -1.1% | -1.7% | 2.140 € |
| ≥2 Insider in 30 Tagen und Marktwert < 600 Mio. $ | 2078 | +3.3% | -0.9% | -1.7% | 1.771 € |
| Organmitglied und Kauf ≥25.000 $ und Marktwert < 600 Mio. $ | 2795 | +3.1% | -1.1% | -1.8% | 2.130 € |
| Organmitglied und ≥2 Insider in 30 Tagen und Marktwert < 600 Mio. $ | 2076 | +3.3% | -0.9% | -1.8% | 1.810 € |
| ≥2 Insider in 30 Tagen und Bestand +25% oder mehr und Marktwert < 600 Mio. $ | 1155 | +4.2% | -0.1% | -1.8% | 1.027 € |
| ≥2 Insider in 30 Tagen und Bestand +10% oder mehr und Marktwert < 600 Mio. $ | 1462 | +3.8% | -0.4% | -1.8% | 1.278 € |
| Organmitglied und ≥3 Insider in 30 Tagen | 1563 | +3.2% | -0.8% | -1.9% | 1.704 € |
| Marktwert < 600 Mio. $ | 4219 | +2.7% | -1.5% | -1.9% | 3.772 € |
| ≥3 Insider in 30 Tagen | 1567 | +3.2% | -0.9% | -1.9% | 1.759 € |
| Organmitglied und Kurs gestiegen in 126 Tagen und Marktwert < 600 Mio. $ | 2124 | +2.9% | -1.3% | -1.9% | 2.753 € |
| ≥3 Insider in 30 Tagen und Marktwert < 300 Mio. $ | 865 | +4.8% | +0.3% | -1.9% | 865 € |
| Organmitglied und ≥3 Insider in 30 Tagen und Marktwert < 300 Mio. $ | 863 | +4.8% | +0.3% | -1.9% | 865 € |
| Kurs gestiegen in 126 Tagen und Marktwert < 600 Mio. $ | 2319 | +2.9% | -1.3% | -1.9% | 2.889 € |

Grenzen: Überlappende Haltedauern verschiedener Fälle sind nicht unabhängig; deshalb zusätzlich Bootstrap über
Einstiegsmonate. Das Vorwissen ist eine Rangfolge der besten Regeln eines großen Suchraums, also durch Auswahl geschönt;
genau das misst und korrigiert κ, sobald Vorwärtsdaten vorliegen.
Kosten aus config/params.yaml: Position 1000 €, hin und zurück 4.5% unter 300 Mio. $, sonst 3.5%.
