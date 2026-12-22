# Lern-Engine (`src/activist/discovery/engine.py`)

## Zweck
Die Engine sucht in US-Insiderkäufen laufend nach Regeln mit positiver Überrendite nach Kosten und prüft jede ausschließlich
an Fällen, die es bei ihrer Festlegung noch nicht gab. Sie handelt nicht und gibt nichts frei.

## Warum nur vorwärts
- 2010–2016 ist durch die Entdeckungsstudie bereits verbraucht; diese Jahre dienen nur als Vorwissen.
- 2017–2020 ist durch die Validierungen von K1 und M3 weitgehend verbraucht.
- Ab 2021 ist nach `docs/DISCOVERY_PROTOCOL.md` für neue, unabhängig begründete Hypothesen reserviert.
- Ausgewertet werden daher nur Einstiege 2010–2016 und Meldungen ab dem 2026-12-22. Die Jahre dazwischen gehen nur als
  Vorgeschichte in Merkmale ein (z. B. Kaufpause, Kursverlauf).

## Kreislauf je Lauf (monatlich, `.github/workflows/engine.yml`)
1. **Vorwissen** je Regel: Nettoüberrendite aus 2010–2016 plus Vorwärtsdaten, empirisch-bayesianisch geschrumpft.
2. **Registrierung** mit Datum und Prüfsumme in `journal/engine_registry.jsonl` (nur anhängen), bevor ein Fall zählt.
   Höchstens 3 neue Regeln je Kalendermonat und 10 aktive; nur Regeln mit mindestens 100 Vorwissen-Fällen, positivem
   eigenem Mittel und positivem geschrumpftem Vorwissen.
3. **Vorwärtsprüfung:** Es zählen nur Käufe, die nach dem Registrierungstag gemeldet wurden.
4. **Entscheidung:** e-Prozess je Regel (Wettvermögen auf Nettoüberrendite/4,5, ohne Kappung; der Einsatz für einen Fall nutzt
   nur Fälle, die vor dessen Einstieg schon abgeschlossen waren), e-BH (α = 0,05) über alle 131 möglichen Regeln (feste Zahl,
   konservativ) **und** Block-Bootstrap über Einstiegsmonate (p < 0,05, Robustheit). Beides muss halten, bei mindestens 50
   Fällen und positivem Mittel.
5. **Bestätigen oder verwerfen:** Verworfen wird bei mindestens 100 Fällen mit Mittel ≤ 0. Frei gewordene Plätze werden neu
   besetzt; die Vorwärtsergebnisse verändern das Vorwissen für spätere Registrierungen.

Ergebnisse stehen in `reports/engine.md` und `reports/engine.json`; der Wochenbericht zeigt einen Kurzblock.

## Suchraum
16 feste Merkmale, die bis zur Meldung bekannt sind: Organmitglied, Cluster (≥2 oder ≥3 Insider), Kaufgröße (≥25.000 $ oder
≥100.000 $), Finanzvorstand, Vorstandschef, 10-%-Aktionär ohne Organfunktion, seltener Kauf, Kurs −30 % oder gestiegen,
13D binnen 90 Tagen, Bestand +25 %, Lieferausfälle, Marktwert unter oder ab 300 Mio. $. Daraus alle Einzelmerkmale und
Paare ohne Widersprüche: **131 Regeln**. Neue Merkmale bedeuten eine neue Fassung (`VERSION`).

## Kosten und „lohnt ab Position“
Kosten hin und zurück aus `config/params.yaml`: 2 × (Ordergebühr / Positionsgröße + Gebühren/FX + halbe Spanne), derzeit
4,5 % unter 300 Mio. $ Marktwert und sonst 3,5 %. Die Spalte „lohnt ab Position“ nennt die Positionsgröße, ab der die
mittlere Bruttoüberrendite die Kosten deckt; „nie“ heißt, dass auch eine beliebig große Position nicht reicht.

## Was „bestätigt“ bedeutet
Ein Vorschlag an den Eigentümer, sonst nichts: kein Handel, keine Order, keine Freigabe. Wie im Vorwärtstest von
`PROTOCOL.md` geben laufende Diagnosen keine Strategie automatisch frei.

## Grenzen
- Haltedauern überlappen, Fälle sind also nicht unabhängig. Die Gültigkeit des e-Prozesses setzt Unabhängigkeit voraus;
  deshalb gibt es den Bootstrap als zweite Hürde. Auch er ist kein Beweis.
- Die Form-4-Massendaten erscheinen quartalsweise mit Verzug.
- Bei 126 Handelstagen Haltedauer liegen die ersten Vorwärtsergebnisse frühestens Mitte 2027 vor.
- Das geschrumpfte Vorwissen ist nur eine Rangfolge und durch Auswahl geschönt.

## Erster Befund
Lauf vom 2026-12-22 (Form 4 bis 2026-09-30, Kurse bis 2026-11-30, 72.559 Käufe im Universum): Mit den heutigen Kosten
(10 € Gebühr je 1.000 € Position, 3,5–4,5 % hin und zurück) wird keine Regel registriert. Drei Regeln sind roh knapp positiv
(Finanzvorstand mit Bestand +25 %: +1,0 %; Finanzvorstand bei Marktwert < 300 Mio. $: +0,5 %; ≥3 Insider bei < 300 Mio. $:
+0,3 %), nach Schrumpfung aber negativ. Brutto bringen die besten Regeln +3 bis +5 %; sie würden sich ab etwa 660 bis 1.900 €
je Position tragen (auswahlverzerrt). Der größte Hebel ist also die feste Ordergebühr, nicht eine klügere Regel.

## Verhältnis zum Protokoll: Lern-Engine ab 2026-12-22
Die Lern-Engine ist getrennt vom eingefrorenen Haupttest und von den Vorwärtsexperimenten. Sie kann weder handeln noch
etwas freigeben. Sie wertet nur 2010–2016 und Daten ab dem 2026-12-22 aus. Dieser Abschnitt steht hier statt in
`PROTOCOL.md`, weil jene Datei zum Einfrieren gehört (`PROTOCOL_FREEZE.json`) und jede Änderung den Haupttest entsperrt.
