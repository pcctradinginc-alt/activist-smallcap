"""Entdeckungsstudie nach docs/DISCOVERY_PROTOCOL.md: Hypothesen H1–H10, drei Stufen, Verschluss im Code erzwungen."""
from __future__ import annotations
import json, sys
from pathlib import Path
import numpy as np
import pandas as pd
from .panel import ENTRY_WAIT, H, Panel

STAGES = {"entdeckung": ("2010-01-01", "2016-12-31"), "validierung": ("2017-01-01", "2020-12-31"),
          "verschluss": ("2021-01-01", "2099-12-31")}
NAMES = {"H1": "Cluster ≥3 Insider", "H2": "Kauf nach −30 %", "H3": "Insider nach 13D", "H4": "seltener Kauf",
         "H5": "Finanzvorstand", "H6": "10-%-Aktionär stockt auf", "H7": "Bestand +25 %", "H8": "neue 13D (Maßstab)",
         "H9": "Kauf gegen Lieferausfälle", "H10": "Ridge, oberstes Fünftel"}
FEATURES = ["lval", "val_cap", "dpct", "n30", "mom126", "mom21", "lcap", "lpx", "cfo", "ceo", "officer", "d13", "gap", "ftd"]


def purchases(f4: pd.DataFrame) -> pd.DataFrame:
    """Käufe am offenen Markt, je Meldung zusammengefasst."""
    d = f4[(f4.code == "P") & (f4.px > 0) & (f4.shares > 0) & f4.filed.notna() & f4.trans.notna()]
    d = d[(d.filed - d.trans).dt.days.between(0, 10)]
    d = d[~d.title.fillna("").str.contains("prefer|warrant|note|unit|bond|debenture|option", case=False)]
    d = d[~d.issuer.fillna("").str.contains(r"\bfund\b|\betf\b|income trust|municipal", case=False)]
    d = d.assign(val=d.shares * d.px)
    g = d.sort_values(["acc", "trans"]).groupby("acc", sort=False)
    o = g.agg(filed=("filed", "first"), cik=("cik", "first"), owner=("owner", "first"), rel=("rel", "first"),
              role=("role", "first"), shares=("shares", "sum"), val=("val", "sum"), after=("after", "max")).reset_index()
    rel, role = o.rel.fillna("").str.lower(), o.role.fillna("").str.lower()
    o["officer"] = rel.str.contains("officer"); o["insider"] = o.officer | rel.str.contains("director")
    o["ten"] = rel.str.contains("ten")
    o["cfo"] = role.str.contains(r"\bcfo\b|chief financial|finance"); o["ceo"] = role.str.contains(r"\bceo\b|chief executive")
    o["px"] = o.val / o.shares
    before = (o.after - o.shares).clip(lower=0)
    o["dpct"] = np.where(o.after > 0, np.where(before > 0, o.shares / before.replace(0, np.nan), 10.0), np.nan)
    return o.sort_values("filed").reset_index(drop=True)


def attach(o: pd.DataFrame, P: Panel) -> pd.DataFrame:
    """Einstieg, Merkmale (nur Vergangenheit) und Überrendite je Ereignis; außerhalb des Universums entfällt es."""
    days = P.days.to_numpy(); rows = []; weeks = np.array(sorted(P.bench))
    for i, (f, c) in enumerate(zip(o.filed.to_numpy(), o.cik.to_numpy())):
        s = int(np.searchsorted(days, f, side="right")) - 1            # letzter Handelstag bis zur Meldung
        if s < 126 or s + 1 >= len(days) or not np.isfinite(c):
            continue
        j = P.cusips_at(int(c), s)
        if j is None:
            continue
        cap = P.shares[s, j] * P.last_raw[s, j]
        if not (50e6 <= cap <= 2e9 and P.last_raw[s, j] >= 1):
            continue
        w = P.raw[s + 1:s + 1 + ENTRY_WAIT, j]; k = np.flatnonzero(np.isfinite(w))
        if not len(k):
            continue
        t = s + 1 + int(k[0]); r = P.fwd[t, j] if t < len(P.fwd) else np.nan
        mom = P.last[s, j] / P.last[s - 126, j] - 1; m21 = P.last[s, j] / P.last[s - 21, j] - 1
        wk = weeks[np.argmin(np.abs(weeks - t))] if len(weeks) else -1
        bm = np.nan
        if len(weeks) and abs(wk - t) <= 5:
            qs, qm, mu, _ = P.bench[wk]
            bm = mu[np.searchsorted(qs, cap) * 3 + np.searchsorted(qm, mom)] if np.isfinite(mom) else np.nan
        ftd = np.nanmax(P.qty[max(0, s - 21):s + 1, j]) / P.shares[s, j]
        rows.append((i, s, t, P.days[t], j, cap, float(P.last_raw[s, j]), mom, m21, float(ftd), r, r - bm))
    a = pd.DataFrame(rows, columns=["i", "s", "t", "entry", "j", "cap", "px0", "mom126", "mom21", "ftd", "ret", "ex"]).set_index("i")
    d = o.join(a, how="inner")
    d["cost"] = 2 * (0.01 + 0.0025 + np.where(d.cap < 300e6, 0.01, 0.005))
    return d


def context(o: pd.DataFrame, f13: pd.DataFrame) -> pd.DataFrame:
    """Cluster, Kaufpause und Nähe zur 13D je Kauf, nur aus früher oder gleichzeitig gemeldeten Käufen."""
    n30, gap, s30 = np.zeros(len(o)), np.full(len(o), np.nan), np.zeros(len(o))
    first = o.groupby("cik").filed.transform("min")
    for _, g in o.groupby("cik", sort=False):
        ix, f, ow, ins, v = g.index.to_numpy(), g.filed.to_numpy(), g.owner.to_numpy(), g.insider.to_numpy(), g.val.to_numpy()
        for a in range(len(g)):
            lo = np.searchsorted(f, f[a] - np.timedelta64(30, "D")); sel = slice(lo, a + 1)
            n30[ix[a]] = len(set(ow[sel][ins[sel]])); s30[ix[a]] = v[sel][ow[sel] == ow[a]].sum()
            p = np.flatnonzero(ins[:a] & (f[:a] < f[a]))
            if len(p):
                gap[ix[a]] = (f[a] - f[p[-1]]) / np.timedelta64(1, "D")
    o = o.assign(n30=n30, gap=gap, s30=s30, first=first)
    i = f13[~f13.form.str.endswith("/A")][["cik", "filed"]].sort_values("filed").assign(d13d=lambda x: x.filed)
    m = pd.merge_asof(o.sort_values("filed").reset_index(), i, on="filed", by="cik", tolerance=pd.Timedelta(days=90))
    return o.assign(d13=m.set_index("index").d13d.notna().reindex(o.index).to_numpy())


def dedupe(d: pd.DataFrame, H: int = H) -> pd.DataFrame:
    last, keep = {}, []
    for i, c, t in zip(d.index, d.cik, d.t):
        if t - last.get(c, -10**9) >= H:
            last[c] = t; keep.append(i)
    return d.loc[keep]


def ridge(d: pd.DataFrame, P: Panel) -> pd.Series:
    """Jährlich vorwärts: Training nur mit Fällen, deren Haltedauer vor Jahresbeginn endete. True = oberstes Fünftel."""
    X = d.assign(lval=np.log(d.val), val_cap=np.log(d.val / d.cap), dpct=d.dpct.clip(0, 10).fillna(0), lcap=np.log(d.cap),
                 lpx=np.log(d.px0), gap=np.log1p(d.gap.fillna(1500).clip(0, 1500)), ftd=np.log1p(d.ftd.fillna(0) * 1000),
                 mom126=d.mom126.clip(-1, 3).fillna(0), mom21=d.mom21.clip(-1, 3).fillna(0))[FEATURES].astype(float)
    pick = pd.Series(False, index=d.index); ex = pd.Series(np.clip(d.ex, -1, 1.5), index=d.index)
    for y in range(2012, P.days[-1].year + 1):
        t0 = np.searchsorted(P.days.to_numpy(), np.datetime64(f"{y}-01-01"))
        tr = (d.t + P.h + 15 < t0) & ex.notna(); te = d.entry.dt.year == y
        if tr.sum() < 1000 or not te.any():
            continue
        mu, sd = X[tr].mean(), X[tr].std().replace(0, 1)
        A, Y = ((X[tr] - mu) / sd).to_numpy(), ex[tr].to_numpy()
        b = np.linalg.solve(A.T @ A + 0.1 * len(A) * np.eye(A.shape[1]), A.T @ (Y - Y.mean()))
        pick[te] = ((X[te] - mu) / sd).to_numpy() @ b >= np.quantile(A @ b, 0.8)
    return pick


def hypotheses(o: pd.DataFrame, d13: pd.DataFrame, P: Panel, data_start) -> dict[str, pd.DataFrame]:
    I = o[o.insider]; big = I.val >= 1e5; mid = I.val >= 25e3
    old = (I.filed - data_start).dt.days >= 730
    sel = {"H1": I[I.n30 >= 3], "H2": I[big & (I.mom126 <= -0.30)], "H3": I[I.d13],
           "H4": I[big & old & ~(I.gap < 730)], "H5": I[I.cfo & mid], "H6": o[o.ten & ~o.insider & (o.s30 >= 250e3)],
           "H7": I[big & (I.dpct >= 0.25)], "H8": d13, "H9": I[mid & (I.ftd >= 0.003)]}
    m = I[mid]; sel["H10"] = m[ridge(m, P)]
    return {k: dedupe(v.sort_values("t"), P.h) for k, v in sel.items()}


def boot(x: np.ndarray, month: np.ndarray, reps: int = 5000, block: int = 6, seed: int = 7):
    """Block-Bootstrap über Kalendermonate. -> (einseitiger p-Wert für Mittel > 0, 90-%-Intervall)."""
    u = np.arange(month.min(), month.max() + 1); n = len(u)
    S = np.array([x[month == m].sum() for m in u]); C = np.array([(month == m).sum() for m in u])
    if n < 2 * block or C.sum() < 30:
        return np.nan, (np.nan, np.nan)
    rng = np.random.default_rng(seed); st = rng.integers(0, n, (reps, int(np.ceil(n / block))))
    ix = ((st[:, :, None] + np.arange(block)) % n).reshape(reps, -1)[:, :n]
    c = C[ix].sum(1); b = S[ix].sum(1)[c > 0] / c[c > 0]; mu = x.mean()
    return float((1 + (b - mu >= mu).sum()) / (1 + len(b))), tuple(np.quantile(b, [0.05, 0.95]))


def holm(p: dict) -> dict:
    out, run, ks = {}, 0.0, sorted(p, key=lambda k: (np.isnan(p[k]), p[k]))
    for i, k in enumerate(ks):
        run = max(run, min(1.0, (len(ks) - i) * p[k])) if np.isfinite(p[k]) else 1.0
        out[k] = run
    return out


def stage(ev: dict, name: str, net: bool) -> dict:
    a, b = map(pd.Timestamp, STAGES[name]); res = {}
    for k, d in ev.items():
        x = d[(d.entry >= a) & (d.entry <= b) & d.ex.notna()]
        r = {"n": len(x)}
        if len(x) >= 30:
            g = x.ex.to_numpy(dtype=float); nt = g - x.cost.to_numpy(); mo = (x.entry.dt.year * 12 + x.entry.dt.month).to_numpy()
            p, _ = boot(nt if net else g, mo); _, ci = boot(nt, mo)
            r |= {"gross": float(g.mean()), "net": float(nt.mean()), "net_ci90": [float(c) for c in ci], "median": float(np.median(g)), "hit": float((nt > 0).mean()), "p": p}
        res[k] = r
    h = holm({k: r.get("p", np.nan) for k, r in res.items()}) if res else {}
    for k in res:
        res[k]["p_holm"] = h[k]
        res[k]["pass"] = bool(res[k].get("net", -1) > 0 and h[k] < (0.05 if net else 0.10))
    return res


def run(data: str = "data/discovery", out: str = "reports/discovery.json", max_stage: str = "entdeckung"):
    rd = lambda n: pd.read_parquet(Path(data) / f"{n}.parquet")
    f4, f13 = rd("form4"), rd("f13d"); P = Panel(rd("ftd"), f4, rd("shares")).benchmark()
    o = purchases(f4); start = o.filed.min()
    o = attach(context(o, f13), P); o = o[(o.px / o.px0).between(0.5, 2)]            # Kaufpreis passt zum Kurs der Reihe
    q = f13[~f13.form.str.endswith("/A")].drop_duplicates("acc").sort_values("filed").reset_index(drop=True)
    q = attach(q[q.cik.isin(set(P.cik))].reset_index(drop=True), P)
    ev = hypotheses(o, q, P, start)
    info = {"tage": len(P.days), "bis": str(P.days[-1])[:10], "cusips": len(P.ids), "emittenten": int(len(set(P.cik))),
            "vergleichsaktien_je_woche": float(np.median([b[3] for b in P.bench.values()])), "käufe_im_universum": len(o)}
    res = {"info": info, "stufen": {}}
    for s, net in (("entdeckung", False), ("validierung", True), ("verschluss", True)):
        r = res["stufen"][s] = stage(ev, s, net); ev = {k: v for k, v in ev.items() if r[k]["pass"]}
        print(f"\n== {s} ==")
        for k, v in r.items():
            print(k, NAMES[k], {a: (round(b, 4) if isinstance(b, float) else b) for a, b in v.items() if a != "net_ci90"}, [round(c, 3) for c in v.get("net_ci90", [])])
        if s == max_stage or not ev:
            break
    print(info); Path(out).write_text(json.dumps(res, ensure_ascii=False, indent=1)); return res, P, o



def k1(o: pd.DataFrame, h: int = 252) -> pd.DataFrame:
    """Eingefrorener Kandidat K1 (Protokoll, Fassung 2)."""
    return dedupe(o[o.insider & (o.n30 >= 3) & (o.cap < 300e6)].sort_values("t"), h)


def confirm(data: str = "data/discovery", out: str = "reports/discovery_k1.json"):
    """K1: Validierung; der Verschluss wird nur bei Bestehen berechnet."""
    rd = lambda n: pd.read_parquet(Path(data) / f"{n}.parquet")
    f4, f13 = rd("form4"), rd("f13d"); P = Panel(rd("ftd"), f4, rd("shares"), 252).benchmark()
    o = attach(context(purchases(f4), f13), P); o = o[(o.px / o.px0).between(0.5, 2)]
    ev = {"K1": k1(o)}; res = {}
    for s in ("validierung", "verschluss"):
        res[s] = stage(ev, s, True)["K1"]; print(s, res[s])
        if not res[s]["pass"]:
            break
    Path(out).write_text(json.dumps(res, ensure_ascii=False, indent=1)); return res, P, o


if __name__ == "__main__":
    if sys.argv[1:] == ["k1"]:
        confirm()
    else:
        run(max_stage=sys.argv[1] if len(sys.argv) > 1 else "entdeckung")
