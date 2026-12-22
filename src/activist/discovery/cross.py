"""Querschnitt M1–M3 und Aktivisten-Bilanz M4 nach Protokoll, Fassung 4. Panel mit h = 252."""
from __future__ import annotations
import numpy as np
import pandas as pd
from .panel import ENTRY_WAIT, Panel
from .study import attach, boot, dedupe, holm

FEATS = ["bm", "cfp", "roa", "cash", "issue", "mom", "vol", "ins"]
LAG = pd.Timedelta(days=120)


def asof(fu: pd.DataFrame, tag: str, day, ciks, maxage=550) -> np.ndarray:
    g = fu.get(tag)
    if g is None:
        return np.full(len(ciks), np.nan)
    lim = day - LAG
    x = g[(g.end <= lim) & (g.end > lim - pd.Timedelta(days=maxage))].drop_duplicates("cik", keep="last").set_index("cik").val
    return x.reindex(ciks).to_numpy(dtype=float)


def rank(x: np.ndarray) -> np.ndarray:
    return pd.Series(x).replace([np.inf, -np.inf], np.nan).rank(pct=True).to_numpy() - 0.5


def cross_sections(P: Panel, funda: pd.DataFrame, buys: pd.DataFrame, last: str) -> pd.DataFrame:
    """Alle Universumsaktien je Stichtag mit Rängen (nur Vergangenheit) und Überrendite; Stichtage nach `last` entfallen."""
    fu = {t: g.sort_values("end") for t, g in funda.groupby("tag")}
    b = buys[buys.insider & (buys.val >= 5e3)][["filed", "cik", "owner"]].sort_values("filed"); bf = b.filed.to_numpy(); out = []
    for s in range(260, len(P.days) - 1, 21):
        day = P.days[s]
        if day > pd.Timestamp(last):
            break
        ok, cap = P.universe(s); j = np.flatnonzero(ok)
        if len(j) < 200:
            continue
        ciks = P.cik[j]; cap = cap[j].astype(float); A = asof(fu, "Assets", day, ciks)
        w = P.last[s - 126:s + 1:5, j].astype(float); w[w <= 0] = np.nan
        i0, i1 = np.searchsorted(bf, (day - pd.Timedelta(days=90)).to_datetime64()), np.searchsorted(bf, day.to_datetime64(), side="right")
        ins = b.iloc[i0:i1].groupby("cik").owner.nunique().reindex(ciks).fillna(0).to_numpy()
        f = {"bm": asof(fu, "StockholdersEquity", day, ciks) / cap, "cfp": asof(fu, "NetCashProvidedByUsedInOperatingActivities", day, ciks) / cap,
             "roa": asof(fu, "NetIncomeLoss", day, ciks) / np.where(A > 0, A, np.nan), "cash": asof(fu, "CashAndCashEquivalentsAtCarryingValue", day, ciks) / cap,
             "issue": -(P.shares[s, j] / P.shares[s - 252, j] - 1), "mom": P.mom(s)[j], "vol": -np.nanstd(np.diff(np.log(w), axis=0), axis=0), "ins": ins}
        X = np.column_stack([rank(np.asarray(f[k], dtype=float)) for k in FEATS]); have = np.isfinite(X).sum(1)
        e = P.raw[s + 1:s + 1 + ENTRY_WAIT, j]; first = np.where(np.isfinite(e).any(0), np.isfinite(e).argmax(0), -1)
        t = s + 1 + first; r = np.full(len(j), np.nan); good = (first >= 0) & (t < len(P.fwd)); r[good] = P.fwd[t[good], j[good]]
        d = pd.DataFrame(np.nan_to_num(X), columns=FEATS)
        d["s"], d["day"], d["j"], d["cik"], d["n_ins"], d["have"], d["trad"] = s, day, j, ciks, ins, have, first >= 0
        d["ex"] = r - np.nanmean(r) if np.isfinite(r).any() else np.nan
        d["cost"] = 2 * (0.0125 + np.where(cap < 300e6, 0.01, 0.005)); out.append(d)
    return pd.concat(out, ignore_index=True)


def ridge_score(D: pd.DataFrame, P: Panel) -> np.ndarray:
    sc = np.full(len(D), np.nan); X = D[FEATS].to_numpy(); y = np.clip(D.ex.to_numpy(), -1, 1.5); s = D.s.to_numpy(); yr = D.day.dt.year.to_numpy()
    for Y in np.unique(yr):
        t0 = s[yr == Y].min(); tr = np.isfinite(y) & (s + P.h + 15 < t0)
        if len(np.unique(s[tr])) < 6:
            continue
        b = np.linalg.solve(X[tr].T @ X[tr] + 0.01 * tr.sum() * np.eye(len(FEATS)), X[tr].T @ (y[tr] - y[tr].mean())); sc[yr == Y] = X[yr == Y] @ b
    return sc


def select(D: pd.DataFrame, P: Panel, n: int = 20) -> dict:
    D = D.assign(m1=D[FEATS].mean(axis=1), m2=ridge_score(D, P)); D = D[(D.have >= 5) & D.trad]          # Handelbarkeit am Einstieg nötig, nicht die Rendite
    top = lambda x, c: x[x[c].notna()].sort_values(c, ascending=False).groupby("s", sort=False).head(n)
    return {"M1": top(D, "m1"), "M2": top(D, "m2"), "M3": top(D[D.n_ins >= 2], "m1")}


def filers(f13: pd.DataFrame, P: Panel) -> pd.DataFrame:
    """Neue 13D mit Vorgeschichte des Melders: n und Mittel seiner vor der Meldung abgeschlossenen Fälle."""
    q = f13[~f13.form.str.endswith("/A")].drop_duplicates(["acc", "cik"]); issuer = q.cik.isin(set(P.cik))
    a = q[issuer].drop_duplicates("acc", keep=False); f = q[~issuer][["acc", "cik"]].rename(columns={"cik": "filer"}).drop_duplicates("acc")
    a = a.merge(f, on="acc").sort_values("filed").reset_index(drop=True); d = attach(a, P)
    d = d.sort_values("s"); hist, n, m = {}, [], []
    for r in d.itertuples():
        past = [x for t, x in hist.get(r.filer, []) if t + P.h + 15 < r.s and np.isfinite(x)]
        n.append(len(past)); m.append(np.mean(past) if past else np.nan); hist.setdefault(r.filer, []).append((r.t, r.ex))
    return d.assign(hn=n, hm=m, day=d.entry)


def evaluate(sel: dict, a: str, b: str, alpha: float) -> dict:
    res = {}
    for k, d in sel.items():
        x = d[(d.day >= a) & (d.day <= b) & d.ex.notna()]; r = {"n": len(x)}
        if len(x) >= 30:
            g = x.ex.to_numpy(float); nt = g - x.cost.to_numpy(float); mo = (x.day.dt.year * 12 + x.day.dt.month).to_numpy()
            p, ci = boot(nt, mo, block=12); h = x.day < pd.Timestamp(a) + (pd.Timestamp(b) - pd.Timestamp(a)) / 2
            r |= {"gross": float(g.mean()), "net": float(nt.mean()), "ci90": [float(c) for c in ci], "median": float(np.median(g)), "p": p,
                  "ohne_ausgang": float(d[(d.day >= a) & (d.day <= b)].ex.isna().mean()), "haelften": [float(g[h].mean()), float(g[~h].mean())]}
        res[k] = r
    hp = holm({k: r.get("p", np.nan) for k, r in res.items()})
    for k in res:
        res[k] |= {"p_holm": hp[k], "pass": bool(res[k].get("net", -1) > 0 and hp[k] < alpha)}
    return res


def main(data: str = "data/discovery", out: str = "reports/discovery_cross.json"):
    """Fassung 4: Entdeckung aller Regeln, Validierung nur von M3, Verschluss nur bei Bestehen."""
    import json
    from .study import purchases
    rd = lambda n: pd.read_parquet(f"{data}/{n}.parquet")
    f4, fu, f13 = rd("form4"), rd("funda"), rd("f13d"); P = Panel(rd("ftd"), f4, rd("shares"), 252).benchmark(); b = purchases(f4)
    sel = select(cross_sections(P, fu, b, "2016-12-31"), P); f = filers(f13[f13.filed <= "2016-12-31"], P)
    sel["M4"] = dedupe(f[(f.hn >= 3) & (f.hm > 0)].sort_values("t"), 252)
    res = {"entdeckung": evaluate(sel, "2011-01-01", "2016-12-31", 0.05)}
    for name, a, e, lim in (("validierung", "2017-01-01", "2020-12-31", 0.0167), ("verschluss", "2021-01-01", "2099-01-01", 0.05)):
        res[name] = evaluate({"M3": select(cross_sections(P, fu, b, e), P)["M3"]}, a, e, lim)
        if not res[name]["M3"]["pass"]:
            break
    with open(out, "w") as h:
        json.dump(res, h, indent=1)
    return res


if __name__ == "__main__":
    print(main())
