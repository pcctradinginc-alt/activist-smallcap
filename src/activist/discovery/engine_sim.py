"""Lernnachweis der Engine mit bekannter Wahrheit (docs/ENGINE.md, Abschnitt „Lernt sie?“).

Künstliche Insiderkäufe: Vorwissen-Zeitraum 2010–2016 und eine künstliche Zukunft ab ENGINE_START. Genau eine Regel
(PLANTED) hat einen echten Vorteil, der sich wie in echten Daten über die Zeit aufbaut: bei 126 Tagen deckt er die Kosten
nicht, bei 252 Tagen schon. Im Vorwissen bekommen zusätzlich einige Scheinregeln einen Vorteil, der vorwärts verschwindet
(Auswahleffekt wie in echten Daten). Die unveränderte engine.step läuft Monat für Monat; sie sieht nur
gemeldete Käufe und nur ausgereifte Renditen. Gemessen: findet und bestätigt sie die echte Regel, bestätigt sie Scheinregeln,
lernt κ die Überschätzung, steigt die Trefferquote der Registrierungen. Keine echten Daten, nichts Reserviertes."""
from __future__ import annotations
import json, sys
import numpy as np
import pandas as pd
from . import engine as E
from .panel import H

PLANTED = ("cfo", "capM<300")                 # echte Regel
FAKES = [("ceo", "mom<=-0.3"), ("ten", "ftd>=0.003"), ("d13", "dpct>=0.5")]   # nur im Vorwissen „profitabel“


BASE = {H: 0.02, 252: 0.03}                     # Grundrendite brutto je Haltedauer: nach Kosten (3,5–4,5 %) klar negativ


def universe(seed: int = 0, n_prior: int = 30000, n_fwd: int = 60000, edge: float = 0.10, fake: float = 0.20,
             early: float = 0.2):
    """edge = wahrer Bruttovorteil der echten Regel nach 252 Tagen, davon Anteil `early` schon nach 126 Tagen."""
    rng = np.random.default_rng(seed)
    days = pd.bdate_range("2010-01-01", "2034-12-31")
    a, b = days.searchsorted(pd.Timestamp("2010-01-04")), days.searchsorted(pd.Timestamp("2016-06-30"))
    c, d = days.searchsorted(pd.Timestamp(E.ENGINE_START)) + 1, days.searchsorted(pd.Timestamp("2033-06-30"))
    t = np.concatenate([rng.integers(a, b, n_prior), rng.integers(c, d, n_fwd)]); n = len(t)
    o = pd.DataFrame({"t": t, "cik": rng.integers(0, 4000, n), "insider": rng.random(n) < 0.8, "cfo": rng.random(n) < 0.12,
                      "ceo": rng.random(n) < 0.2, "ten": rng.random(n) < 0.1, "gap": rng.exponential(400, n),
                      "mom126": rng.normal(0, 0.3, n), "d13": (rng.random(n) < 0.05).astype(int), "n30": rng.poisson(1, n) + 1,
                      "val": rng.lognormal(10.5, 1.2, n), "dpct": rng.exponential(0.2, n), "cap": rng.lognormal(19.5, 1.2, n),
                      "ftd": rng.exponential(0.002, n)})
    o["ten"] &= ~o.insider
    o["filed"] = days[o.t]; o["entry"] = days[np.minimum(o.t + 1, len(days) - 1)]; o["first"] = pd.Timestamp("2005-01-01")
    o["t"] = o.t + 1                                                   # Einstieg am Tag nach der Meldung
    o["ex"] = BASE[H] + rng.normal(0, 0.45, n)                         # Grundrauschen 126 Tage
    prior = o.filed < pd.Timestamp(E.ENGINE_START)
    ip = E.select(o, PLANTED, h=0).index
    o["true_edge"] = 0.0; o["true_edge_252"] = 0.0                    # Wahrheit, für die Engine unsichtbar (nur Messung)
    o.loc[ip, "ex"] += early * edge; o.loc[ip, "true_edge"] = early * edge
    for f in FAKES:
        ix = E.select(o[prior], f, h=0).index
        o.loc[ix, "ex"] += fake
    o["ex_252"] = o.ex + (BASE[252] - BASE[H]) + rng.normal(0, 0.40, n)   # 252 Tage = erste Hälfte + zweite Hälfte
    o.loc[ip, "ex_252"] += (1 - early) * edge; o.loc[ip, "true_edge_252"] = edge
    return o.sort_values("t").reset_index(drop=True), days


def replay(seed: int = 0, end: str = "2033-06-30", every: int = 1, edge: float = 0.10, explore_z: float | None = None) -> dict:
    o, days = universe(seed, edge=edge)
    reg, hist = [], []
    z0 = E.EXPLORE_Z
    if explore_z is not None:
        E.EXPLORE_Z = explore_z
    months = pd.date_range(E.ENGINE_START, end, freq="MS")[::every]
    for m in months:
        today = m.date().isoformat(); tt = days.searchsorted(m)
        seen = o[o.filed <= m].copy()
        seen.loc[seen.t + H > tt, "ex"] = np.nan                      # Rendite erst nach Ablauf der Haltedauer bekannt
        seen.loc[seen.t + 252 > tt, "ex_252"] = np.nan
        new, out = E.step(seen, reg, today)
        reg += new
        st = E.state(reg)
        hist.append({"date": today, "kappa": out["kappa"], "registered": len(st),
                     "confirmed": sorted(r for r, s in st.items() if s["status"] == "bestätigt"),
                     "discarded": sum(s["status"] == "verworfen" for s in st.values())})
    E.EXPLORE_Z = z0
    st = E.state(reg); good = E.rule_id(E.canon(PLANTED))
    fut = o[o.filed >= pd.Timestamp(E.ENGINE_START)]
    def truly_good(r):                                                 # wahrer erwarteter Nettovorteil vorwärts > 0
        h = E.horizon(E.split(r)); d = E.select(fut, E.split(r))
        te = d.true_edge if h == H else d.true_edge_252
        return bool(len(d)) and float((BASE[h] + te - E.costs(d)).mean()) > 0
    regs = sorted(st.items(), key=lambda kv: kv[1]["index"])
    half = len(regs) // 2
    hit = lambda rs: round(float(np.mean([truly_good(r) for r, _ in rs])), 2) if rs else None
    return {"seed": seed, "steps": len(hist), "registered": len(st),
            "confirmed": [r for r, s in st.items() if s["status"] == "bestätigt"],
            "false_confirmed": [r for r, s in st.items() if s["status"] == "bestätigt" and not truly_good(r)],
            "planted_found": any(truly_good(r) for r in st), "planted_id": good,
            "discarded": sum(s["status"] == "verworfen" for s in st.values()),
            "first_good_registration": next((s["registered"] for r, s in regs if truly_good(r)), None),
            "hit_rate_first_half": hit(regs[:half]), "hit_rate_second_half": hit(regs[half:]),
            "kappa_start": hist[0]["kappa"], "kappa_end": hist[-1]["kappa"],
            "first_confirm": next((h["date"] for h in hist if h["confirmed"]), None),
            "confirmed_horizons": sorted({E.horizon(E.split(r)) for r, s in st.items() if s["status"] == "bestätigt"}),
            "registered_good": [r for r, _ in regs if truly_good(r)][:5],
            "registry": [(r, s["status"], s["registered"], truly_good(r)) for r, s in regs], "history": hist}


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    opt = dict(a[2:].split("=") for a in sys.argv[1:] if a.startswith("--") and "=" in a)
    null = "--null" in sys.argv                                         # Gegenprobe: kein echter Effekt
    for s in [int(a) for a in args] or [0]:
        r = replay(s, edge=0.0 if null else float(opt.get("edge", 0.10)),
                   explore_z=float(opt["z"]) if "z" in opt else None)
        print(json.dumps({k: v for k, v in r.items() if k not in ("history", "registry")}, ensure_ascii=False))
        print("  Register:", " | ".join(f"{a}:{b[:4]}{'+' if g else ''}" for a, b, _, g in r["registry"]))
        print("  κ-Verlauf:", " ".join(f"{h['date'][:7]}:{h['kappa']:.2f}" for h in r["history"][::6]))
