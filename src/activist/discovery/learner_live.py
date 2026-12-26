"""Monatlicher Betrieb des Querschnitts-Lerners (docs/LEARNER.md): nachlernen, neue Prognose einfrieren, alte Prognosen abrechnen.

Einzige gültige Vorwärtszahl: Prognosen, die vor dem Einstieg mit Prüfsumme im Repo lagen (journal/learner, nur anhängen).
Kein Handel, keine Freigabe, keine Mails."""
from __future__ import annotations
import hashlib, io, json, sys
from datetime import date
import numpy as np
import pandas as pd
from ..common import JOURNAL, REPORTS, atomic_write_text
from . import learner as L

BOOK = JOURNAL / "learner"
VERSION = 2                                     # Fassung des Prognoseverfahrens; neue Fassung = Vorwärtstest beginnt neu
MIN_GAP = 25                                    # Kalendertage zwischen zwei Prognosen
SEALED = ("2020-12-31", "2026-12-24")          # Ergebnisse dazwischen bleiben verschlossen (docs/LEARNER.md), auch als Lernstoff


def index() -> list[dict]:
    p = BOOK / "index.jsonl"
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


def forecasts() -> list[tuple[str, pd.DataFrame]]:
    """Eingefrorene Prognosen der laufenden Fassung; bricht ab, wenn irgendeine Datei nachträglich verändert wurde."""
    out, last = [], ""
    for e in index():
        raw = (BOOK / f"{e['date']}.csv").read_text(encoding="utf-8")
        if hashlib.sha256(raw.encode()).hexdigest() != e["sha256"] or e["date"] <= last:
            raise ValueError(f"Prognose {e['date']} verändert oder falsch einsortiert")
        last = e["date"]
        if e["version"] == VERSION:
            out.append((e["date"], pd.read_csv(io.StringIO(raw), dtype={"cusip": str})))
    return out


def freeze(D: pd.DataFrame, P, f4: pd.DataFrame, today: str, extra: dict) -> bool:
    """Höchstens alle MIN_GAP Tage eine Prognose einfrieren (ein Messmonat soll ein Monat sein); vorhandene werden nie überschrieben."""
    old = [e["date"] for e in index()]
    if old and (date.fromisoformat(today) - date.fromisoformat(old[-1])).days < MIN_GAP:
        return False
    d = D[D.day == pd.Timestamp(today)]
    sym = f4.dropna(subset=["cik"]).sort_values("filed").drop_duplicates("cik", keep="last").set_index("cik").symbol
    t = pd.DataFrame({"cusip": P.ids[d.j], "cik": d.cik.to_numpy(), "ticker": sym.reindex(d.cik).to_numpy(), "branche": d.g.to_numpy(), "cap_mio": (d.cap / 1e6).round(1).to_numpy(),
                      "handelbar": d.trad.astype(int).to_numpy(), "rang": (d.z + 0.5).round(5).to_numpy()}).sort_values(["rang", "cusip"], ascending=[False, True])
    raw = t.to_csv(index=False, lineterminator="\n"); BOOK.mkdir(parents=True, exist_ok=True)
    atomic_write_text(BOOK / f"{today}.csv", raw)
    with open(BOOK / "index.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"date": today, "sha256": hashlib.sha256(raw.encode()).hexdigest(), "aktien": len(t), "version": VERSION, **extra}, ensure_ascii=False) + "\n")
    return True


def settle(P, fc: list) -> pd.DataFrame:
    """Abrechnung: vom ersten Handelstag nach einer Prognose bis zum ersten Handelstag nach der nächsten."""
    days = P.days; F = L.price_path(P); t = [int(days.searchsorted(pd.Timestamp(d), side="right")) for d, _ in fc]; out = []
    for (d, x), a, b in zip(fc, t, t[1:]):
        if b >= len(days) or b < a + L.PARTS:
            continue
        j = P.ids.get_indexer(x.cusip); m = j >= 0; m[m] &= np.isfinite(F[a, j[m]]); j = j[m]; beta, vol = L.exposures(F, a - 1, j)
        q = pd.DataFrame({"s": a, "day": pd.Timestamp(d), "j": j, "g": x.branche[m].to_numpy(), "cap": x.cap_mio[m].to_numpy() * 1e6, "z": x.rang[m].to_numpy(),
                          "trad": x.handelbar[m].to_numpy() == 1, "r1": np.clip(F[b, j] / F[a, j] - 1, -1, 3), "beta": beta, "volw": vol})
        q[[f"w{k}" for k in range(L.PARTS)]] = L.parts(F, a, b, j); out.append(q)
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame()


def seal(D: pd.DataFrame, days: pd.DatetimeIndex) -> pd.DataFrame:
    """Folgerenditen löschen, die in den Verschluss reichen. Kurse dieser Jahre dienen nur als Merkmale für heutige Prognosen."""
    old = D.day < pd.Timestamp(SEALED[1]); end = lambda h: days[np.minimum(D.s.to_numpy() + 1 + h, len(days) - 1)] > pd.Timestamp(SEALED[0])
    w = {c: D[c].mask(old & end(L.STEP)) for c in ("r1", *(f"w{k}" for k in range(L.PARTS)))}
    return D.assign(**w, y=D.y.mask(old & end(L.HT)))


def report(out: dict) -> str:
    de = lambda v, n: "–" if v is None else f"{v:+.{n}f}".replace(".", ","); q = lambda v: "–" if v is None else f"{v:+.1%}".replace(".", ",")
    A = [f"# Querschnitts-Lerner (Stand {out['date']})", "", "Forschung, kein Handel, keine Kaufempfehlung. Verfahren und Prüfregeln: `docs/LEARNER.md`.", "",
         f"Gelernt aus {out['zeilen']:,} Aktienmonaten (2021 bis zum Start des Vorwärtstests gesperrt); Kurse bis {out['kurse_bis']}, Form 4 bis {out['form4_bis']}.".replace(",", ".", 1),
         f"Eingefrorene Prognosen: {out['prognosen']}, davon abgerechnet: {out['monate']} Monate.", "", "## Vorwärtstest (nur eingefrorene Prognosen)", "",
         f"Belegt ab t = {str(L.T_NEEDED).replace('.', ',')} an einem festen Prüftermin (Monat {', '.join(map(str, L.LOOKS))}) und nur, wenn alle Zeilen darüber belegt sind.", "",
         "| | Messwert | Monate | Mittel | t bisher | nächster Termin | Stand |", "|---|---|---:|---:|---:|---:|---|"]
    for k, n in L.TESTS.items():
        v = out["vorwaerts"][k]; x = q(v["mittel"]) if k == "S4" else de(v["mittel"], 4 if k == "S3" else 3)
        A.append(f"| {k} | {n} | {v['monate']} | {x} | {de(v['t'], 1) if v['monate'] else '–'} | {'Monat ' + str(v['naechster_termin']) if v['naechster_termin'] else '–'} | {'belegt' if v['belegt'] else 'offen'} |")
    A += ["", "## Was er gerade gelernt hat", "", "Gewicht der Lernvarianten: " + ", ".join(f"{k} {v:.0%}" for k, v in out["varianten"].items()) + ".", "",
          "Stärkste Merkmale der linearen Variante (+ hoher Rang gut, − hoher Rang schlecht): " + ", ".join(f"{k} {'+' if v > 0 else '−'}" for k, v in out["merkmale"]) + "."]
    return "\n".join(A) + "\n"


def main(data: str = "data/discovery", today: str | None = None) -> dict:
    today = today or date.today().isoformat()
    if today != date.today().isoformat() and data == "data/discovery":
        raise SystemExit("Nur der heutige Tag ist erlaubt (kein Rück- oder Vordatieren).")
    P, fu, f4, f13, sic = L.load(data); D = seal(L.dataset(P, fu, f4, f13, sic, live=today), P.days)
    if not (D.day == pd.Timestamp(today)).any():
        raise SystemExit("Zu wenige Aktien mit aktuellen Daten – keine Prognose.")
    D["z"], W, b = L.learn(D); w = W.iloc[-1]; top = sorted(zip(L.COLS, b), key=lambda t: -abs(t[1]))[:8]
    info = {"kurse_bis": str(P.days[-1].date()), "form4_bis": str(f4.filed.max().date())}
    fc = forecasts(); m = settle(P, fc); neu = freeze(D, P, f4, today, info)
    ser = L.series(m) if len(m) else {k: (np.array([]), 1) for k in L.TESTS}
    out = {"date": today, **info, "zeilen": int(D.y.notna().sum()), "prognosen": len(fc) + neu, "monate": int(m.s.nunique()) if len(m) else 0,
           "vorwaerts": L.verdict(ser),
           "varianten": {k: round(float(v), 3) for k, v in w.items()}, "merkmale": [(k, round(float(v), 4)) for k, v in top]}
    atomic_write_text(REPORTS / "learner.json", json.dumps(out, ensure_ascii=False, indent=1)); atomic_write_text(REPORTS / "learner.md", report(out))
    with open(REPORTS / "learner_history.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({k: out[k] for k in ("date", "monate", "varianten", "merkmale")}, ensure_ascii=False) + "\n")
    print(report(out))
    return out


if __name__ == "__main__":
    main(*sys.argv[1:])
