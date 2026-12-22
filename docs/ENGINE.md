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

## Kreislauf je Lauf (monatlich, `.github/workflows/engine.yml`), Fassung 2
1. **Suche:** Regelsprache aus 31 Bausteinen (7 ohne Schwelle, 24 mit Schwelle, siehe unten). Grundraum = alle Einzelbausteine
   und gültigen Paare (454 Regeln). Die Engine verfeinert ihre zehn derzeit besten Regeln um je einen weiteren Baustein
   (Strahlsuche, höchstens 3 Bausteine). Was sie verfeinert, hängt vom Gelernten ab: Der Suchraum wächst in die
   vielversprechende Richtung.
2. **Vorwissen** je Regel aus zwei Quellen: Historie 2010–2016 (empirisch-bayesianisch geschrumpft, Schrumpfung nur aus dem
   Grundraum) mit Gewicht κ, und Vorwärtsfälle ab dem 2026-12-22 ohne Abschlag, gewichtet nach Fallzahl. Rangfolge nach
   erwarteter Evidenz, Vorwissen × √n: Das Fehlerbudget geht an Regeln, die eine Bestätigung auch erreichen können, nicht an
   enge Zufallstreffer.
3. **Registrierung** mit Datum, Prüfsumme, laufender Nummer j und eigener e-Schwelle in `journal/engine_registry.jsonl` (nur
   anhängen), bevor ein Fall zählt. Höchstens 3 neue Regeln je Kalendermonat und 10 aktive; nur Regeln mit mindestens 100
   Vorwissen-Fällen, positivem eigenem Mittel und positivem Vorwissen.
4. **Online-Testen:** Regel Nr. j bekommt den Fehleranteil α·γ_j mit γ_j = 1/(j(j+1)), also e-Schwelle 1/(α·γ_j): Regel 1
   braucht e ≥ 40, Regel 2 e ≥ 120, Regel 10 e ≥ 2.200. Da Σγ_j ≤ 1, ist die Wahrscheinlichkeit irgendeiner falschen
   Bestätigung höchstens α = 5 %, auch bei unbegrenzt vielen Regeln (Ville-Ungleichung je e-Prozess, Summe der Anteile).
   Exakt gilt das nur bei unabhängigen Fällen; bei Korrelation stützt es sich auf die Dämpfung in Schritt 5, die per
   Simulation geprüft, aber nicht bewiesen ist.
   Die besten Ideen bekommen das meiste Budget; eine bessere Rangfolge zahlt sich also direkt aus.
5. **Vorwärtsprüfung:** Es zählen nur Käufe, die nach dem Registrierungstag gemeldet wurden. e-Prozess je Regel
   (Wettvermögen auf Nettoüberrendite/4,5, ohne Kappung; der Einsatz für einen Fall nutzt nur Fälle, die vor dessen Einstieg
   schon abgeschlossen waren). Weil gleichzeitige Fälle Marktschocks teilen, wird der e-Wert mit dem Designeffekt D gedämpft
   (D = Block-Bootstrap-Varianz des Mittels / naive Varianz, mindestens 1; maßgeblich ist e^(1/D)). Bestätigt bei gedämpftem
   e ≥ eigener Schwelle **und** Block-Bootstrap p < 0,05, mindestens 50 Fällen und positivem Mittel. Verworfen bei mindestens
   100 Fällen mit Mittel ≤ 0; nach 5 Jahren ohne Entscheidung läuft eine Regel ab. Frei gewordene Plätze werden neu besetzt.
   Ausgereifte Fälle ohne Rendite werden gezählt und im Bericht gezeigt.
6. **Selbstkalibrierung:** κ ist die Steigung des vorwärts beobachteten Mittels auf das ungekürzte Vorwissen bei Registrierung (durch den
   Ursprung, begrenzt auf 0 … 1), sobald mindestens 3 Regeln je 30 Vorwärtsfälle haben. Überschätzt die Engine sich (typisch
   wegen der Auswahl aus vielen Regeln), sinkt κ, und die Historie zählt weniger. Bei κ = 0 entscheidet die Engine allein nach
   Vorwärtsdaten; sie verstummt nicht, sondern lernt aus der Gegenwart weiter. Die Lernkurve (κ, Suchumfang, bestes Vorwissen je Lauf) steht in
   `reports/engine_history.jsonl`.

Ergebnisse stehen in `reports/engine.md` und `reports/engine.json`; der Wochenbericht zeigt einen Kurzblock.

## Bausteine
Ohne Schwelle: Organmitglied, Finanzvorstand, Vorstandschef, 10-%-Aktionär ohne Organfunktion, erster Insiderkauf seit 730
Tagen, Kurs gestiegen in 126 Tagen, 13D binnen 90 Tagen. Mit Schwelle: Insider in 30 Tagen (≥2/3/4/5), Kaufgröße (≥25.000 bis
≥500.000 $), Kursrückgang in 126 Tagen (−20/−30/−50 %), Bestandszuwachs (+10/25/50/100 %), Marktwert (< 150/300/600 Mio. $ oder
≥ 300/600 Mio. $), Lieferausfälle (≥0,1/0,3/1 %). Je Regel höchstens ein Baustein je Familie und keine Widersprüche. Neue
Bausteine bedeuten eine neue Fassung (`VERSION`); bereits registrierte Regeln bleiben gültig.

## Lernt sie? Nachweis mit bekannter Wahrheit (`python -m activist.discovery.engine_sim <seed> [--null]`)
Künstliche Insiderkäufe 2010–2016 und eine künstliche Zukunft 2027–2033. Genau eine Regel hat einen echten Vorteil
(Finanzvorstand bei Marktwert < 300 Mio. $, +12 % brutto). Drei Scheinregeln sehen in der Historie mit +20 % besser aus und
haben vorwärts nichts. Die unveränderte Engine läuft Monat für Monat; sie sieht nur gemeldete Käufe und ausgereifte Renditen.
Eine Regel gilt als „echt gut“, wenn ihr wahrer erwarteter Nettovorteil positiv ist.

| Lauf | echte Regel gefunden | bestätigt (alle echt gut) | falsch bestätigt | verworfen | Trefferquote 1. → 2. Hälfte | erste Bestätigung | κ am Ende |
|---|---|---|---|---|---|---|---|
| Effekt, Seed 0 | ja | 4 | 0 | 10 | 36 % → 93 % | 2028-08 | 0,18 |
| Effekt, Seed 1 | ja | 6 | 0 | 11 | 43 % → 87 % | 2029-01 | 0,58 |
| Effekt, Seed 2 | ja | 5 | 0 | 8 | 46 % → 92 % | 2028-08 | 0,38 |
| ohne Effekt, Seed 10 | – | 0 | 0 | 17 | – | – | 0,00 |
| ohne Effekt, Seed 11 | – | 0 | 0 | 20 | – | – | 0,00 |
| ohne Effekt, Seed 12 | – | 0 | 0 | 15 | – | – | 0,00 |

Die Engine registriert zuerst, was historisch am besten aussieht: oft die Scheinregeln. Sie verwirft sie vorwärts, lernt über κ,
dass die Historie überschätzt, und lenkt ihr Budget auf die Regeln, die sich in der Gegenwart bewähren. Dadurch steigt die
Trefferquote ihrer Registrierungen deutlich. In der Welt ohne Effekt bestätigt sie nichts, und κ fällt auf 0.

Zwei Konstruktionsfehler hat erst diese Simulation gezeigt, beide sind behoben:
- κ multiplizierte zunächst das gesamte Vorwissen. Nach den ersten gescheiterten Scheinregeln fiel κ auf 0, und die Engine
  registrierte nie wieder etwas.
- Ein Rang nach reinem Mittelwert lenkte das Budget auf enge Regeln mit wenigen Fällen, die nie genug Evidenz erreichen.

Grenzen: Die künstliche Welt ist einfacher als die echte (unabhängige Fälle, ein klarer Effekt von +9,5 % netto). Echte Effekte
sind kleiner; bestätigt wird dort entsprechend seltener und später.

## Fehlerrate und Trennschärfe (Simulation, 600 bzw. 2.000 Fälle über 10 Jahre, Schwelle 40 = Regel Nr. 1)
| Szenario | ohne Dämpfung | mit Dämpfung |
|---|---|---|
| kein Effekt, unabhängig | 0 % | 0 % |
| kein Effekt, gemeinsamer Schock je 126 Tage, Korrelation 0,3, 600 Fälle | 10 % | 0 % |
| kein Effekt, gemeinsamer Schock je 126 Tage, Korrelation 0,3, 2.000 Fälle | 10 % | 0 % |
| kein Effekt, Quartalsschock, Korrelation 0,1, 2.000 Fälle | – | 0 % |
| +5 % netto, unabhängig, 600 Fälle | 12 % | 12 % |
| +10 % netto, Korrelation 0,1, 600 Fälle | 77 % | 13–15 % |

Nennwert je Regel ist 2,5 %. Ohne Dämpfung wird er bei Korrelation bis zu viermal überschritten, mit Dämpfung in keinem
geprüften Szenario. Der Preis ist geringe Trennschärfe: Nur große, beständige Effekte werden bestätigt. Eine Variante mit
Wetten auf nicht überlappende Monatskohorten wäre exakt gültig, findet aber selbst +20 % netto nie (Einsatz muss auf den
schlimmsten Fall von −410 % ausgelegt sein, und es gibt nur rund zwei unabhängige Wetten im Jahr); sie wurde verworfen.

## Prüfsumme und Register
Die Prüfsumme deckt Regel, Tag, Nummer, Schwelle, Vorwissen und Fassung. Jeder Lauf prüft das ganze Register (Prüfsummen,
fortlaufende Nummern, keine rückwärts laufenden Tage) und bricht sonst ab; der Lauf mit den echten Daten verweigert ein
Datum vor dem heutigen.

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
- Das geschrumpfte Vorwissen ist nur eine Rangfolge und durch Auswahl geschönt; κ korrigiert das erst mit Vorwärtsdaten.
- Online-Testen mit fallenden Anteilen ist streng: Späte Regeln brauchen sehr viel Evidenz. Das ist der Preis dafür, dass die
  Engine unbegrenzt weitersuchen darf, ohne Scheintreffer zu produzieren.

## Befund
Lauf vom 2026-12-22 (Form 4 bis 2026-09-30, Kurse bis 2026-11-30, 72.559 Käufe im Universum): Mit den heutigen Kosten
(10 € Gebühr je 1.000 € Position, 3,5–4,5 % hin und zurück) wird keine Regel registriert. Drei Regeln sind roh knapp positiv
(Finanzvorstand mit Bestand +25 %: +1,0 %; Finanzvorstand bei Marktwert < 300 Mio. $: +0,5 %; ≥3 Insider bei < 300 Mio. $:
+0,3 %), nach Schrumpfung aber negativ. Brutto bringen die besten Regeln +3 bis +5 %; sie würden sich ab etwa 660 bis 1.900 €
je Position tragen (auswahlverzerrt). Der größte Hebel ist also die feste Ordergebühr, nicht eine klügere Regel.
Fassung 2 (618 bewertete Regeln mit Verfeinerung) ändert daran nichts: beste Regel ≥3 Insider bei Marktwert < 600 Mio. $
(n = 1.157, brutto +4,3 %, netto +0,1 %, Vorwissen −1,7 %, lohnt ab etwa 970 €).

## Verhältnis zum Protokoll: Lern-Engine ab 2026-12-22
Die Lern-Engine ist getrennt vom eingefrorenen Haupttest und von den Vorwärtsexperimenten. Sie kann weder handeln noch
etwas freigeben. Sie wertet nur 2010–2016 und Daten ab dem 2026-12-22 aus. Dieser Abschnitt steht hier statt in
`PROTOCOL.md`, weil jene Datei zum Einfrieren gehört (`PROTOCOL_FREEZE.json`) und jede Änderung den Haupttest entsperrt.
