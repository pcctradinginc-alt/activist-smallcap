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

## Kreislauf je Lauf (monatlich, `.github/workflows/engine.yml`), Fassung 3
1. **Suche:** Regelsprache aus 31 Bausteinen (7 ohne Schwelle, 24 mit Schwelle, siehe unten) plus **Haltedauer** (126 oder
   252 Handelstage). Die Kosten fallen je Trade an, die Überrendite wächst mit der Zeit; deshalb sucht die Engine selbst, bei
   welcher Haltedauer der Vorteil die Kosten überholt. Grundraum = alle Einzelbausteine und gültigen Paare, je mit beiden
   Haltedauern (908 Regeln). Die Engine verfeinert ihre zehn derzeit besten Regeln um je einen weiteren Baustein
   (Strahlsuche, höchstens 3 Bausteine). Was sie verfeinert, hängt vom Gelernten ab: Der Suchraum wächst in die
   vielversprechende Richtung.
2. **Vorwissen** je Regel aus zwei Quellen: Historie 2010–2016 (empirisch-bayesianisch geschrumpft, Schrumpfung nur aus dem
   Grundraum, getrennt je Haltedauer) mit Gewicht κ, und Vorwärtsfälle ab dem 2026-12-22 ohne Abschlag, gewichtet nach
   Fallzahl. Dazu die Unsicherheit beider Quellen.
   **Erkunden:** Rangfolge und Registrierung nach dem optimistischen Wert UCB = Vorwissen + 1 Standardabweichung, mal √n
   (erwartete Evidenz). Eine Regel, die knapp unter null geschätzt, aber unsicher ist, wird getestet, statt nie geprüft zu
   werden. Wer nie testet, lernt nie. Die Fehlerkontrolle bleibt unberührt, denn sie liegt allein in den e-Schwellen; der Preis
   ist Fehlerbudget für spätere Regeln.
3. **Registrierung** mit Datum, Prüfsumme, laufender Nummer j und eigener e-Schwelle in `journal/engine_registry.jsonl` (nur
   anhängen), bevor ein Fall zählt. Höchstens 3 neue Regeln je Kalendermonat und 10 aktive; nur Regeln mit mindestens 100
   Fällen, positivem eigenem Mittel und UCB > 0. **Vielfalt:** Stecken mehr als 50 % der Käufe der kleineren Regel in einer
   aktiven Regel (Enthaltensein, gemessen vor dem Entdoppeln), wird sie nicht registriert. Die Plätze gehen an verschiedene
   Ideen statt an Varianten derselben Idee; das hat die Simulation als entscheidend gezeigt.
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
   e ≥ eigener Schwelle **und** Block-Bootstrap p < 0,05, mindestens 50 Fällen und positivem Mittel. **Verworfen** wird
   symmetrisch zur Registrierung: bei mindestens 100 Vorwärtsfällen, wenn selbst der optimistische Wert (Mittel + 1
   Standardfehler, mit Designeffekt) ≤ 0 ist. Das frühere Kriterium „Mittel ≤ 0“ hat in der Simulation echte Regeln verworfen,
   weil das Mittel bei monatlicher Prüfung irgendwann zufällig unter null fällt. **Früh verworfen** wird eine 252-Tage-Regel
   schon nach 126 Tagen, wenn ihre Fälle dann brutto selbst optimistisch keine Überrendite zeigen. Verwerfen kann keine falsche
   Bestätigung erzeugen; frühes Verwerfen halbiert die Zeit bis zur Rückmeldung. Nach 5 Jahren ohne Entscheidung läuft eine Regel ab. Frei gewordene Plätze werden neu besetzt.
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

## Lernt sie? Nachweis mit bekannter Wahrheit (`python -m activist.discovery.engine_sim <seed> [--null] [--edge=0.05]`)
Künstliche Insiderkäufe: 30.000 im Vorwissen-Zeitraum 2010–2016 und 60.000 in einer künstlichen Zukunft 2027–2033.
Genau eine Regel hat einen echten Vorteil (Finanzvorstand bei Marktwert < 300 Mio. $). Er baut sich wie in echten Daten
über die Zeit auf: +2 % brutto nach 126 Tagen (deckt die Kosten nicht), +10 % nach 252 Tagen. Drei Scheinregeln sehen in
der Historie mit +20 % besser aus und haben vorwärts nichts. Rauschen je Fall: 45 % (126 Tage) bzw. rund 60 % (252 Tage).
Die unveränderte Engine läuft Monat für Monat. Sie sieht nur gemeldete Käufe und ausgereifte Renditen. Eine Regel gilt
als „echt gut“, wenn ihr wahrer erwarteter Nettovorteil bei ihrer Haltedauer positiv ist.

| Lauf | Vorteil nach 252 Tagen | bestätigt | falsch bestätigt | echt gute verworfen | Trefferquote 1. → 2. Hälfte | erste Bestätigung | κ am Ende |
|---|---|---|---|---|---|---|---|
| Seed 0 | +10 % | echte Regel, 252 Tage | 0 | 0 | 18 % → 83 % | 2029-01 | 0,27 |
| Seed 1 | +10 % | echte Regel, 252 Tage | 0 | 2 | 17 % → 67 % | 2030-09 | 0,09 |
| Seed 2 | +10 % | – (Obermenge „Finanzvorstand“ registriert, abgelaufen) | 0 | 0 | 10 % → 50 % | – | 0,02 |
| Seed 10 | kein Effekt | – | 0 | – | – | – | 0,00 |
| Seed 11 | kein Effekt | – | 0 | – | – | – | 0,00 |
| Seed 5 | +5 % | – | 0 | 0 | 9 % → 25 % | – | 0,00 |
| Seed 6 | +5 % | – | 0 | 0 | 10 % → 55 % | – | 0,03 |

Trefferquote = Anteil der Registrierungen, die echt gut sind. Was die Simulation zeigt:
- Die Engine registriert zuerst, was historisch am besten aussieht: oft die Scheinregeln. Sie verwirft sie vorwärts,
  lernt über κ, dass die Historie überschätzt, und lenkt ihr Budget auf Regeln, die sich in der Gegenwart bewähren. Die
  Trefferquote steigt in jedem Lauf mit Effekt deutlich; am Ende sind bis zu 10 von 10 aktiven Regeln echt gut.
- Sie findet die richtige Haltedauer selbst: Alle Bestätigungen liegen bei 252 Tagen, keine bei 126 Tagen, wo der
  Vorteil die Kosten nicht deckt.
- Nie eine falsche Bestätigung, in der Welt ohne Effekt keine Bestätigung, und κ fällt dort auf 0.
- Bestätigen ist langsam: bei +10 % netto zwei bis vier Jahre nach Start, bei +5 % bis 2033 gar nicht. Bei kleinen
  Effekten zeigt sich das Lernen nur in der Auswahl, nicht in Bestätigungen.

Konstruktionsfehler, die erst diese Simulation gezeigt hat (alle behoben):
- κ multiplizierte zunächst das gesamte Vorwissen. Nach den ersten gescheiterten Scheinregeln fiel κ auf 0, und die Engine
  registrierte nie wieder etwas.
- Ein Rang nach reinem Mittelwert lenkte das Budget auf enge Regeln mit wenigen Fällen, die nie genug Evidenz erreichen.
- Vielfalt nach Jaccard-Ähnlichkeit ließ Varianten derselben Scheinregel alle Plätze füllen. Jetzt zählt der Anteil
  gemeinsamer Fälle an der kleineren Regel.
- „Verwerfen bei Ø ≤ 0 ab 100 Fällen“, monatlich geprüft, warf in denselben Seeds 7 echt gute Regeln weg. Mit der
  optimistischen Schranke (obere Grenze ≤ 0) sind es 2.

Grenzen: Die künstliche Welt ist einfacher als die echte (ein klarer Effekt, keine Strukturbrüche). Echte Effekte sind
kleiner; bestätigt wird dort entsprechend seltener und später.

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
- Die Form-4-Massendaten erscheinen quartalsweise mit Verzug (höchstens rund 115 Tage nach der Meldung). Das bremst das
  Lernen nicht: Eine 126-Tage-Rendite ist erst etwa 230 Tage nach der Meldung auswertbar (Einstieg, Haltedauer,
  Ausstiegsfenster, rund 4 Wochen Verzug der FTD-Kurse). Bis dahin steht jeder Fall längst in den Massendaten.
  Tagesaktuelle Form-4-Daten würden offene Fälle nur früher zeigen, nicht früher bewerten. Nötig werden sie erst, wenn
  eine bestätigte Regel gehandelt werden soll.
- Bei 126 Handelstagen Haltedauer liegen die ersten Vorwärtsergebnisse frühestens Mitte 2027 vor, bei 252 Tagen frühestens
  Anfang bis Mitte 2028 (Zwischenstand nach 126 Tagen für frühes Verwerfen: Ende 2027).
- Kleine echte Vorteile sind auch vorwärts schwer zu bestätigen: Bei +3 % netto je Trade braucht der e-Prozess einige tausend
  Vorwärtsfälle. Bis dahin liefert die Engine Schätzungen mit Unsicherheit, keine Bestätigung.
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

Fassung 3 (Haltedauer als Suchdimension, Lauf vom 2026-12-24, 1.105 bewertete Regeln): Bei 252 Tagen sind viele Regeln roh
positiv nach Kosten, bei 126 Tagen keine. Überrendite 2010–2016 je Haltedauer (ausgewählte Regeln, netto nach Kosten):

| Regel | 21 Tage | 63 Tage | 126 Tage | 252 Tage |
|---|---|---|---|---|
| alle Insiderkäufe | −3,5 % | −3,0 % | −2,3 % | −0,5 % |
| ≥3 Insider, Marktwert < 300 Mio. $ | −3,5 % | −2,0 % | +0,3 % | +3,5 % |
| Finanzvorstand, Marktwert < 300 Mio. $ | −3,5 % | −1,0 % | +0,5 % | +2,9 % |
| ≥3 Insider, Marktwert < 600 Mio. $ | −3,4 % | −2,2 % | +0,1 % | +2,4 % |

Mit Erkunden und Vielfalt registriert die Engine erstmals Regeln, alle mit 252 Tagen und drei verschiedene Ideen:
Organmitglied bei Marktwert < 300 Mio. $ (roh +1,9 % netto, lohnt ab etwa 510 €), Organmitglied mit Bestand +25 % und
Organmitglied bei gestiegenem Kurs mit Kauf ≥ 25.000 $. Geschrumpft liegen alle unter null (−0,1 bis −0,8 %); registriert
werden sie, weil der optimistische Wert positiv ist. Ob der Vorteil echt ist, zeigt erst die Vorwärtsprüfung.

## Verhältnis zum Protokoll: Lern-Engine ab 2026-12-22
Die Lern-Engine ist getrennt vom eingefrorenen Haupttest und von den Vorwärtsexperimenten. Sie kann weder handeln noch
etwas freigeben. Sie wertet nur 2010–2016 und Daten ab dem 2026-12-22 aus. Dieser Abschnitt steht hier statt in
`PROTOCOL.md`, weil jene Datei zum Einfrieren gehört (`PROTOCOL_FREEZE.json`) und jede Änderung den Haupttest entsperrt.
