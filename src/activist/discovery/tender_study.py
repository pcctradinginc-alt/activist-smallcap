"""Auswertung der Odd-Lot-Angebote nach Protokoll, Fassung 3."""
from __future__ import annotations
import json, sys
from pathlib import Path
import numpy as np
import pandas as pd
from .panel import ENTRY_WAIT, Panel
from .study import boot, holm


def cases(o: pd.DataFrame, ciks) -> pd.DataFrame:
    k = o[(o.form == "SC TO-I") & (o.odd == True) & (o.prio == True) & (o.common == True) & (o.option != True)            # noqa: E712
          & o.low.notna() & (o.low > 0) & (o.high >= o.low) & (o.high <= 3 * o.low) & o.cik.isin(set(ciks))].sort_values("filed")
    am = o[o.form == "SC TO-I/A"].sort_values("filed"); fin, term, end = [], [], []
    for r in k.itertuples():
        nxt = k[(k.cik == r.cik) & (k.filed > r.filed)].filed.min(); stop = min(x for x in (nxt, r.filed + pd.Timedelta(days=150)) if pd.notna(x))
        a = am[(am.cik == r.cik) & (am.filed >= r.filed) & (am.filed < stop)]
        f = a[a.final.notna() & a.final.between(r.low * .999, r.high * 1.5)]
        fin.append(f.final.iloc[-1] if len(f) else np.nan); term.append(bool(len(a) and a.terminated.iloc[-1] == True and not len(f)))   # noqa: E712
        end.append(f.filed.iloc[-1] if len(f) else (r.expires if pd.notna(r.expires) and r.filed < r.expires < stop else r.filed + pd.Timedelta(days=30)))
    return k.assign(fin=fin, term=term, end=pd.to_datetime(end)).drop_duplicates(["cik", "filed"])


def evaluate(k: pd.DataFrame, P: Panel) -> pd.DataFrame:
    D = P.days.to_numpy(); out = []
    for r in k.itertuples():
        s = int(np.searchsorted(D, np.datetime64(r.filed), side="right")) - 1
        if s < 1 or s + 1 >= len(D):
            continue
        j = P.cusips_at(r.cik, s)
        if j is None:
            continue
        w = np.flatnonzero(np.isfinite(P.raw[s + 1:s + 1 + ENTRY_WAIT, j]))
        e = int(np.searchsorted(D, np.datetime64(r.end)))
        if not len(w) or e + 3 >= len(D):
            continue
        t = s + 1 + int(w[0]); px = float(P.raw[t, j])
        if e <= t:
            continue
        n = min(99, int(1600 // px)) if px > 0 else 0
        if n * px < 300:
            continue
        mkt = np.flatnonzero(np.isfinite(P.raw[e:e + 11, j]))
        pay = (float(P.raw[e + mkt[0], j]) if len(mkt) else np.nan) if r.term else (r.fin if r.fin == r.fin else r.low)
        ok, _ = P.universe(t); u = P.last[min(e + 1, len(D) - 1)][ok] / P.last[t][ok] - 1; bench = float(np.nanmean(np.clip(u, -1, 3)))
        cost = 22 / (n * px) + 0.005 + 0.01
        out.append((r.name, r.cik, r.filed, D[t], px, r.low, r.high, r.fin, r.term, e - t, n, pay / px - 1, bench, cost))
    d = pd.DataFrame(out, columns=["name", "cik", "filed", "entry", "px", "low", "high", "fin", "term", "days", "n", "gross", "bench", "cost"])
    return d.assign(net=d.gross - d.bench - d.cost)


def run(P: Panel, o: pd.DataFrame, confirm: bool = False):
    k = cases(o, P.cik); lim = pd.Timestamp("2018-12-31")
    if not confirm:
        k = k[k.filed <= lim]                              # Bestätigungszeitraum wird gar nicht erst berechnet
    d = evaluate(k, P); T = {"T1": d[d.px <= d.high], "T2": d[d.px <= 0.98 * d.low]}; res = {}
    for name, x in T.items():
        x = x[(x.filed > lim) if confirm else (x.filed <= lim)]; x = x[x.net.notna()]; r = {"n": len(x)}
        if len(x) >= 5:
            mo = (pd.DatetimeIndex(x.entry).year * 12 + pd.DatetimeIndex(x.entry).month).to_numpy(); p, ci = boot(x.net.to_numpy(), mo)
            r |= {"gross": float(x.gross.mean()), "net": float(x.net.mean()), "median": float(x.net.median()), "ci90": [float(c) for c in ci],
                  "hit": float((x.net > 0).mean()), "p": p, "eur_je_fall": float((x.net * x.n * x.px).mean())}
        res[name] = r
    h = holm({a: r.get("p", np.nan) for a, r in res.items()})
    for a in res:
        res[a] |= {"p_holm": h[a], "pass": bool(res[a].get("net", -1) > 0 and h[a] < (0.025 if confirm else 0.05))}
    return res, d
