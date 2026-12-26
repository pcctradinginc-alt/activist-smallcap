# Ereignisstudie – Research Protocol v1

Haupttest: **qualifiziert:main** (Orderregeln, Ausstieg inkl. −30 %-Stopp, Kosten, gegen Regionsindex). Alle anderen Zeilen sind Erkundung bzw. Schattenportfolio und zählen nicht als Nachweis. Die Erkundungstabellen enthalten nur den Entwicklungszeitraum (Veröffentlichung bis 2022-12-31); bereits eingesehene Testfälle sind für den Bestätigungstest ausgeschlossen.

## Datentrichter

- EU Ereignisse: 117099
- EU Ereignisse ohne Melder (PDF/Text nötig): 19887
- gesperrt: kein geprüfter Identitätsnachweis: 2310
- kampagnen: 2119
- EU kampagnen: 363
- EU gesperrt: kein geprüfter Identitätsnachweis: 363
- JP kampagnen: 192
- EU erste Meldung unter Ausstiegsschwelle (kein Einstieg): 6
- im Universum: 1
- qualifiziert: 1

Kampagnen ohne geprüften Identitätsnachweis wurden vor dem Kursabruf ausgeschlossen.

| Region | Rohmeldungen | Eindeutig | Kampagnen | Qualifiziert | Ausgeführt | Abgeschlossen |
|---|---:|---:|---:|---:|---:|---:|
| BENELUX_FR | 9070 | 9070 | 9 | 0 | 0 | 0 |
| DACH | 8195 | 8195 | 12 | 0 | 0 | 0 |
| JP | 75564 | 75564 | 192 | 0 | 0 | 0 |
| NORDIC | 13053 | 13053 | 1 | 0 | 0 | 0 |
| UK | 86781 | 86781 | 341 | 0 | 0 | 0 |
| US | 62678 | 62678 | 2119 | 1 | 1 | 1 |

**Survivorship: 0 verschwundene Titel über historischen Ticker + Tiingo zurückgeholt; 0% der Kampagnen weiterhin ohne Kursreihe** (nur Endwert, siehe Spannweite unten).

## Ausführung

- US/A: {'signale': 1, 'ausgeführt': 1, 'offen': 0}

## Extremwerte (zur Prüfung der Kursdaten)

Wegen unplausiblem Vergleichsindex ausgeschlossen: 0

Keine abgeschlossenen Haupttrades mit |Nettoüberrendite| > 100 %.

## Bestätigender Alpha-Test (nur geprüfte Veröffentlichungen nach dem Einfrieren, Holm-korrigiert)

**Ergebnis: NICHT BEURTEILBAR**

- Geprüfte Kampagnen: 1 | ungeprüft (zählen nicht): 0 | Anteil geprüft 100%
- Kursprüfung: USA zweite Kursreihe (Tiingo); Japan nur Kursniveau gegen EDINET-Preisangaben des Meldenden (schwächer, eigene Zeilen JP/…)
- Protokoll: eingefroren am 2026-12-19T18:54:26+00:00



**Lernstufe:** zu wenig Daten · aktiv: NEIN · abgeschlossene geprüfte Kampagnen 1 / 200

## Champion vs. Challenger und Merkmalsanalyse (Training ≤ 2019, feste Regeln)

- zu wenig Daten (n Training 0, Validierung 0; Mindestumfang 200)

Die Basisstrategie bleibt aktiv; der Challenger handelt nicht und ändert keine Regeln.
