"""Querschnitts-Lerner: lernt jeden Monat aus ALLEN Universumsaktien, nicht nur aus seltenen Ereignissen (docs/LEARNER.md).

Je Stichtag s (alle STEP Handelstage) eine Prognose je Aktie, nur mit dem, was im Betrieb wirklich vorliegt:
Kurse bis s-LAG (Lieferausfall-Dateien erscheinen verzögert), Form 4 nur aus veröffentlichten Quartalspaketen, Bilanzen 120 Tage
nach Periodenende. Einstieg zum Kurs von s+1. Ein Lernschritt nutzt nur Stichtage, deren Haltedauer bis s-LAG abgelaufen ist.

Alle Vergleiche laufen innerhalb der Branche (Fassung 2): Branchenblind hielt Fassung 1 fast nur Regionalbanken.
Modell: Bayes-Ridge mit Vorwissen b0 (Vorzeichen aus der Fachliteratur) und Vergessen (Halbwertszeit). Mehrere Einstellungen
laufen als Experten parallel; ihr Gewicht folgt ihrer eigenen, bereits ausgereiften Trefferquote (Rangkorrelation).
Kein Handel, keine Freigabe, keine Mails."""
from __future__ import annotations
import json
from itertools import combinations
from pathlib import Path
import numpy as np
import pandas as pd
from ..common import atomic_write_text
from .engine import costs
from .panel import Panel
from .sic import group

STEP, LAG, HT, K = 21, 15, 126, 20              # Stichtagsabstand, Datenverzug, Lernziel (Handelstage), Depotplätze
MAX_SECTOR = 5                                  # höchstens 5 von 20 Plätzen je Branche (25 % wie in config/risk_limits.yaml)
F4_DELAY, FUNDA_DELAY = 45, 120                 # Kalendertage bis Quartalspaket bzw. Bilanz sicher vorliegt
# Merkmal: Vorzeichen des Vorwissens (+1 = hoher Wert gilt laut Literatur als gut, 0 = kein Vorwissen)
FEATS = {"mom12": 1, "mom6": 1, "rev1": 0, "vol": -1, "maxd": -1, "hi52": 1, "lpx": 0, "size": -1, "ftdq": -1, "ftdc": -1,
         "seas": 1, "bm": 1, "ep": 1, "cfp": 1, "roa": 1, "cash": 1, "accr": -1, "grow": -1, "issue": -1, "lev": 0, "droa": 1,
         "buyers": 1, "netins": 1, "sellers": -1, "d13": 1}


def price_path(P) -> np.ndarray:
    """Lückenlose Kursreihe (letzter bekannter Kurs); verschwundene Aktien: letzter Kurs, unter 2 $ zusätzlich -30 %."""
    T, N = P.adj.shape
    F = pd.DataFrame(P.adj).ffill().to_numpy(dtype="float64").copy()
    seen = np.isfinite(P.adj); lastseen = np.where(seen.any(0), T - 1 - seen[::-1].argmax(0), -1)
    raw = pd.DataFrame(P.rawc).ffill().to_numpy()
    for j in np.flatnonzero((lastseen >= 0) & (lastseen < T - 40)):
        if raw[lastseen[j], j] < 2:
            F[lastseen[j] + 1:, j] *= 0.7
    return F


def rank(x: np.ndarray, g: np.ndarray | None = None) -> np.ndarray:
    """Rang um 0, fehlend = 0; mit g innerhalb jeder Branche."""
    g = np.zeros(len(x), int) if g is None else g
    r = pd.Series(x).replace([np.inf, -np.inf], np.nan).groupby(g).rank(pct=True)
    return (r - r.groupby(g).transform("mean")).fillna(0.0).to_numpy()


def sectors(sic: pd.DataFrame | None, ciks: np.ndarray, day) -> np.ndarray:
    """Branchengruppe je Emittent nach der letzten Meldung bis `day` (davor: erste bekannte); unbekannt = 11."""
    if sic is None:
        return np.full(len(ciks), 11)
    now = sic[sic.filed <= day].drop_duplicates("cik", keep="last").set_index("cik").sic.reindex(ciks)
    x = now.fillna(sic.drop_duplicates("cik").set_index("cik").sic.reindex(ciks))
    return np.array([group(v) if v == v else 11 for v in x])


def known_quarter(day: pd.Timestamp) -> pd.Timestamp:
    """Letztes Quartalsende, dessen Form-4-Paket am Tag `day` sicher veröffentlicht ist."""
    return (day - pd.Timedelta(days=F4_DELAY)).to_period("Q").start_time - pd.Timedelta(days=1)


def _asof(g: pd.DataFrame | None, lim, ciks, maxage=550) -> np.ndarray:
    if g is None:
        return np.full(len(ciks), np.nan)
    e = pd.DatetimeIndex(g.end); a, b = e.searchsorted(lim - pd.Timedelta(days=maxage)), e.searchsorted(lim, side="right")
    x = g.iloc[a:b]
    return x.drop_duplicates("cik", keep="last").set_index("cik").val.reindex(ciks).to_numpy(dtype=float)


def insiders(f4: pd.DataFrame) -> pd.DataFrame:
    """Offene Käufe (+) und Verkäufe (-) von Organmitgliedern, je Meldung und Emittent."""
    d = f4[f4.code.isin(["P", "S"]) & (f4.px > 0) & (f4.shares > 0) & f4.filed.notna() & f4.cik.notna()]
    d = d[d.rel.fillna("").str.contains("officer|director", case=False)]
    v = d.shares * d.px * np.where(d.code == "P", 1.0, -1.0)
    return pd.DataFrame({"filed": d.filed, "cik": d.cik.astype("int64"), "owner": d.owner, "v": v.clip(-1e8, 1e8)}).sort_values("filed").reset_index(drop=True)


def dataset(P, funda: pd.DataFrame, f4: pd.DataFrame, f13: pd.DataFrame, sic: pd.DataFrame | None = None, start: int = 300,
            live: str | None = None) -> pd.DataFrame:
    """Alle Universumsaktien je Stichtag: Merkmalsränge, Folgerendite r1 (ein Monat), Lernziel y (Rang der HT-Rendite).
    live = heutiger Tag: zusätzlicher Stichtag mit den jüngsten vorliegenden Daten, Folgerendite unbekannt."""
    F = price_path(P); T = len(P.days)
    fu = {t: g.sort_values("end") for t, g in funda.groupby("tag")}
    b = insiders(f4); bf = pd.DatetimeIndex(b.filed); n13 = f13[~f13.form.str.endswith("/A")].sort_values("filed"); nf = pd.DatetimeIndex(n13.filed)
    lr = np.diff(np.log(np.where(F > 0, F, np.nan)), axis=0, prepend=np.nan); obs = np.isfinite(P.raw)
    out = []
    for s in [*range(start, T, STEP), *([T - 1 + LAG] if live else [])]:
        i = s - LAG; day = P.days[s] if s < T else pd.Timestamp(live)
        if live and s < T and day >= pd.Timestamp(live):          # Lauftag fällt auf einen regulären Stichtag: nur einmal führen
            continue
        ok, cap = P.universe(i); j = np.flatnonzero(ok & np.isfinite(F[i]))
        if len(j) < 200:
            continue
        ciks, c = P.cik[j], cap[j].astype(float); g = sectors(sic, ciks, day); px = lambda k: F[k, j] if k >= 0 else np.full(len(j), np.nan)
        lim = day - pd.Timedelta(days=FUNDA_DELAY); yr = pd.Timedelta(days=365)
        at = lambda tag, l=lim: _asof(fu.get(tag), l, ciks)
        A, A1, E = at("Assets"), at("Assets", lim - yr), at("StockholdersEquity"); A = np.where(A > 0, A, np.nan); A1 = np.where(A1 > 0, A1, np.nan)
        NI, NI1, CF = at("NetIncomeLoss"), at("NetIncomeLoss", lim - yr), at("NetCashProvidedByUsedInOperatingActivities")
        q = known_quarter(day); lo, hi = bf.searchsorted(q - pd.Timedelta(days=180), side="right"), bf.searchsorted(q + pd.Timedelta(days=1))
        w = b.iloc[lo:hi]; cnt = lambda x: x.groupby("cik").owner.nunique().reindex(ciks).fillna(0).to_numpy(dtype=float)
        a13 = n13.iloc[nf.searchsorted(P.days[i] - pd.Timedelta(days=180)):nf.searchsorted(P.days[i], side="right")]
        win = lr[max(0, i - 125):i + 1, j]; hist = F[max(0, i - 251):i + 1, j]
        seas = [F[s + 1 + STEP - 252 * k, j] / F[s + 1 - 252 * k, j] - 1 for k in (1, 2, 3) if s + 1 - 252 * k >= 0 and s + 1 + STEP - 252 * k <= i]
        with np.errstate(all="ignore"):
            f = {"mom12": px(i - 21) / px(i - 252) - 1, "mom6": px(i - 21) / px(i - 126) - 1, "rev1": px(i) / px(i - 21) - 1,
                 "vol": np.nanstd(win, axis=0), "maxd": np.nanmax(np.nan_to_num(win), axis=0), "hi52": px(i) / np.nanmax(hist, axis=0),
                 "lpx": P.last_raw[i, j], "size": c, "ftdq": P.qty[max(0, i - 41):i + 1, j].mean(0) / P.shares[i, j],
                 "ftdc": obs[max(0, i - 125):i + 1, j].mean(0), "seas": np.nanmean(seas, axis=0) if seas else np.full(len(j), np.nan),
                 "bm": E / c, "ep": NI / c, "cfp": CF / c, "roa": NI / A, "cash": at("CashAndCashEquivalentsAtCarryingValue") / c,
                 "accr": (NI - CF) / A, "grow": A / A1 - 1, "issue": P.shares[i, j] / P.shares[max(0, i - 252), j] - 1, "lev": E / A,
                 "droa": NI / A - NI1 / A1, "buyers": cnt(w[w.v > 0]), "sellers": cnt(w[w.v < 0]),
                 "netins": w.groupby("cik").v.sum().reindex(ciks).fillna(0).to_numpy(dtype=float) / c,
                 "d13": pd.Index(ciks).isin(a13.cik).astype(float)}
            d = pd.DataFrame({k: rank(np.asarray(f[k], dtype=float), g) for k in FEATS})
            r1 = np.clip(F[s + 1 + STEP, j] / F[s + 1, j] - 1, -1, 3) if s + 1 + STEP < T else np.full(len(j), np.nan)
            w = parts(F, s + 1, s + 1 + STEP, j) if s + 1 + STEP < T else np.full((len(j), PARTS), np.nan)
            y = rank(F[s + 1 + HT, j] / F[s + 1, j] - 1, g) if s + 1 + HT < T else np.full(len(j), np.nan)
        d["s"], d["day"], d["j"], d["cik"], d["g"], d["cap"], d["r1"], d["y"] = s, day, j, ciks, g, c, r1, y
        d["beta"], d["volw"] = exposures(F, i, j); d[[f"w{k}" for k in range(PARTS)]] = w
        e = s if s < T else i                                     # zuletzt gehandelt: Kurs in den Tagen um den Einstieg (live: letzte Datentage)
        d["trad"] = obs[max(0, e - 4):e + 2, j].any(0)
        out.append(d)
    return pd.concat(out, ignore_index=True)


B0 = np.array(list(FEATS.values()), dtype=float); B0 = B0 / np.abs(B0).sum()
COLS = list(FEATS); PAIRS = list(combinations(range(len(COLS)), 2))
ETA = 2.0                                       # Lernrate der Expertengewichte (exponentielle Gewichtung)
EXPERTS = {"Vorwissen": None,                   # (Paarprodukte?, Stärke des Vorwissens, Halbwertszeit in Monaten)
           "linear, 24 Monate": (False, 0.3, 24), "linear, alles": (False, 0.3, 1e9),
           "linear vorsichtig, 24 Monate": (False, 3.0, 24), "linear vorsichtig, alles": (False, 3.0, 1e9),
           "Paare": (True, 3.0, 1e9), "Paare vorsichtig": (True, 30.0, 1e9)}


def moments(Z: np.ndarray, y: np.ndarray, groups: dict) -> dict:
    """Je Stichtag Z'Z/n und Z'y/n – mehr braucht der Lerner nicht, darum ist Nachlernen billig."""
    out = {}
    for s, ix in groups.items():
        m = np.isfinite(y[ix]); z = Z[ix][m]
        out[s] = (z.T @ z / m.sum(), z.T @ y[ix][m] / m.sum()) if m.sum() >= 200 else None
    return out


def fit(M: dict, s: int, lam: float, hl: float, b0: np.ndarray, ht: int = HT, lag: int = LAG) -> np.ndarray:
    """Gewichte am Stichtag s aus allen bis s-LAG ausgereiften Stichtagen (mit Vergessen); Vorwissen b0 zählt lam*12 Monate."""
    p = len(b0); A, c = np.zeros((p, p)), np.zeros(p)
    for u, m in M.items():
        if m is None or u + 1 + ht > s - lag:
            continue
        w = 0.5 ** ((s - u) / STEP / hl); A += w * m[0]; c += w * m[1]
    return np.linalg.solve(A + lam * np.eye(p), c + lam * 0.1 * b0)          # 12 Monate * Varianz 1/12 eines Rangmerkmals = 1


def ic(a: np.ndarray, b: np.ndarray) -> float:
    m = np.isfinite(a) & np.isfinite(b)
    return float(np.corrcoef(pd.Series(a[m]).rank(), pd.Series(b[m]).rank())[0, 1]) if m.sum() >= 100 else np.nan


def learn(D: pd.DataFrame) -> tuple[np.ndarray, pd.DataFrame, np.ndarray]:
    """Monat für Monat lernen und prognostizieren -> (Prognose je Zeile, Expertengewichte je Stichtag, letzte lineare Gewichte)."""
    X, y, r1 = D[COLS].to_numpy(), D.y.to_numpy(), D.r1.to_numpy(); G = {int(s): ix for s, ix in sorted(D.groupby("s").indices.items())}
    X2 = np.column_stack([X] + [X[:, a] * X[:, b] * 12 ** 0.5 for a, b in PAIRS])
    M, M2, b2 = moments(X, y, G), moments(X2, y, G), np.r_[B0, np.zeros(len(PAIRS))]
    gain = pd.DataFrame(0.0, index=list(G), columns=list(EXPERTS)); W, z, b = {}, np.full(len(D), np.nan), B0
    for s, ix in G.items():
        f = {}
        for k, e in EXPERTS.items():
            if e is None:
                f[k] = X[ix] @ B0
            elif e[0]:
                f[k] = X2[ix] @ fit(M2, s, e[1], e[2], b2)
            else:
                b = fit(M, s, e[1], e[2], B0); f[k] = X[ix] @ b
        f = {k: rank(v) for k, v in f.items()}
        past = gain[gain.index + 1 + STEP <= s - LAG].sum(); w = np.exp(ETA * (past - past.max())); w /= w.sum(); W[s] = w
        z[ix] = rank(sum(w[k] * f[k] for k in f), D.g.to_numpy()[ix])
        gain.loc[s] = [np.nan_to_num(ic(f[k], r1[ix])) for k in EXPERTS]      # erst nach Ablauf (Zeile `past`) verwendet
    return z, pd.DataFrame(W).T, b


def portfolio(D: pd.DataFrame, k: int = K, keep: float = 0.4, cost=costs) -> pd.DataFrame:
    """Rechnerisches Depot mit k Plätzen: halten, solange die Aktie im besten `keep`-Anteil der Prognose z liegt, sonst durch die
    beste ersetzen. Positionen laufen mit. Vergleich: Mittel aller Universumsaktien (ohne Kosten). Je Seite halbe Umlaufkosten."""
    pos, sec, cash, rows = {}, {}, 1.0, []
    for s, g in D[D.z.notna() & D.r1.notna()].groupby("s", sort=True):
        g = g.set_index("j"); r = g.z.rank(pct=True, ascending=False); half = cost(g) / 2; nav0 = cash + sum(pos.values())
        for j in [j for j in pos if j not in r.index or r[j] > keep]:
            cash += pos.pop(j) * (1 - (half[j] if j in half.index else half.max())); sec.pop(j)
        new = []
        for j in r[g.trad].sort_values().index:
            if len(sec) >= k:
                break
            if j not in sec and sum(v == g.g[j] for v in sec.values()) < MAX_SECTOR:
                sec[j] = g.g[j]; new.append(j)
        size = cash / len(new) if new else 0.0
        for j in new:
            pos[j] = size * (1 - half[j]); cash -= size
        pos = {j: v * (1 + g.r1[j]) for j, v in pos.items()}
        rows.append((s, g.day.iloc[0], (cash + sum(pos.values())) / nav0 - 1, g.r1.mean(), len(new)))
    return pd.DataFrame(rows, columns=["s", "day", "r", "bench", "neu"]).assign(ex=lambda x: x.r - x.bench)


# Messwerte in fester Prüfreihenfolge (docs/LEARNER.md, Fassung 3)
TESTS = {"S1": "Rangsignal: Prognose gegen Folgerendite", "S2": "dasselbe ohne Marktrisiko, Schwankung, Größe",
         "S3": "wie S2, in Ertrag statt Rang", "S4": "Depot mit 20 Plätzen gegen Universum, nach Kosten"}
LOOKS, T_NEEDED, PARTS = (6, 9, 12, 18, 24, 36), 2.3, 4   # Prüftermine in Monaten, nötiger t-Wert, Messabschnitte je Monat


def exposures(F: np.ndarray, i: int, j: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Marktbeta und Schwankung aus Wochenrenditen eines Jahres bis zum Tag i."""
    w = F[max(0, i - 250):i + 1:5][:, j]; r = np.clip(np.diff(np.log(np.where(w > 0, w, np.nan)), axis=0), -0.5, 0.5); ok = np.isfinite(r)
    m = np.nanmean(r, axis=1); m = m - m.mean(); r0 = np.where(ok, r, 0.0)
    b = np.where(ok.sum(0) >= 30, (r0 * m[:, None]).sum(0) / (ok * m[:, None] ** 2).sum(0), np.nan)
    return b, np.where(ok.sum(0) >= 30, np.nanstd(r, axis=0), np.nan)


def parts(F: np.ndarray, a: int, b: int, j: np.ndarray) -> np.ndarray:
    """Rendite von Tag a bis b in vier aneinandergrenzenden Abschnitten (n x 4)."""
    k = np.round(np.linspace(a, b, PARTS + 1)).astype(int)
    return np.stack([np.clip(F[v, j] / F[u, j] - 1, -1, 3) for u, v in zip(k, k[1:])], axis=1)


def signals(D: pd.DataFrame) -> pd.DataFrame:
    """Je Stichtag und Abschnitt S1 bis S3. S2/S3: Prognose und Rendite von Branche, Beta, Schwankung und Größe bereinigt."""
    rk = lambda x: rank(x)
    rows = []
    for s, g in D[D.z.notna() & D.r1.notna()].groupby("s", sort=True):
        E = np.column_stack([pd.get_dummies(g.g).to_numpy(float), rk(g.beta.to_numpy()), rk(g.volw.to_numpy()), rk(g.cap.to_numpy())])
        q, r = np.linalg.qr(E); q = q[:, np.abs(np.diag(r)) > 1e-8]; res = lambda v: v - q @ (q.T @ v)
        z = rk(g.z.to_numpy()); zn = res(z); zn = zn / zn.std() if zn.std() > 1e-9 else zn * 0
        for k in range(PARTS):
            v = g[f"w{k}"].to_numpy(); y = rk(v); e = res(np.clip(np.nan_to_num(v - np.nanmean(v)), -0.5, 0.5)); c = lambda a, b: float(np.corrcoef(a, b)[0, 1])
            rows.append((s, g.day.iloc[0], k, c(z, y), c(zn, res(y)) if zn.any() else 0.0, float((zn * e).mean())))
    return pd.DataFrame(rows, columns=["s", "day", "teil", "S1", "S2", "S3"])


def series(D: pd.DataFrame) -> dict:
    """Messreihen je Test und Werte je Monat."""
    S = signals(D); return {k: (S[k].to_numpy(), PARTS) for k in ("S1", "S2", "S3")} | {"S4": (portfolio(D).ex.to_numpy(), 1)}


def tval(x: np.ndarray) -> float:
    return float(x.mean() / x.std(ddof=1) * len(x) ** 0.5) if len(x) > 2 and x.std(ddof=1) > 0 else 0.0


def verdict(ser: dict) -> dict:
    """Prüfung nur an den festen Terminen; ein Messwert zählt erst, wenn alle davor belegt sind."""
    ok, out = True, {}
    for k in TESTS:
        x, per = ser[k]; n = len(x) // per; at = {m: round(tval(x[:m * per]), 2) for m in LOOKS if m <= n}
        ok = ok and any(t >= T_NEEDED for t in at.values())
        out[k] = {"monate": n, "mittel": float(x.mean()) if len(x) else None, "t": round(tval(x), 2), "termine": at, "belegt": ok,
                  "naechster_termin": next((m for m in LOOKS if m > n), None)}
    return out


STUDY = (("2012_2016", "2012-07-01", "2016-12-31"), ("2017_2020", "2017-01-01", "2020-12-31"), ("2012_2020", "2012-07-01", "2020-12-31"))


def load(data: str, until: str | None = None):
    rd = lambda n: pd.read_parquet(Path(data) / f"{n}.parquet")
    cut = lambda d, c: d if until is None else d[d[c] <= pd.Timestamp(until)]
    f4 = cut(rd("form4"), "filed")
    return (Panel(cut(rd("ftd"), "date"), f4, cut(rd("shares"), "end"), STEP, forward=False), cut(rd("funda"), "end"), f4, cut(rd("f13d"), "filed"),
            rd("sic").sort_values("filed"))


def study(data: str = "data/discovery", out: str = "reports/learner_study_v2.json") -> dict:
    """Entwicklungswerte (kein Nachweis, Daten nach 2020 werden nicht geladen) und Rückprobe des Prüfplans: Wie oft wäre ein
    Messwert für sich nach 6, 9 oder 12 Monaten belegt gewesen, gestartet an jedem Stichtag?"""
    D = dataset(*load(data, "2020-12-31")); D["z"], W, _ = learn(D); res = {"gewichte": W.iloc[-1].round(3).to_dict()}
    for n, a, b in STUDY:
        ser = series(D[(D.day >= a) & (D.day <= b)]); res[n] = {}
        for k, (x, per) in ser.items():
            m = len(x) // per; hit = {q: [any(tval(x[i * per:(i + l) * per]) >= T_NEEDED for l in LOOKS if l <= q) for i in range(m - 11)] for q in (6, 9, 12)}
            res[n][k] = {"monate": m, "mittel": float(x.mean()), "t": round(tval(x), 2), "belegt_bis_monat": {q: round(float(np.mean(h)), 2) for q, h in hit.items()}}
    atomic_write_text(Path(out), json.dumps(res, indent=1, ensure_ascii=False))
    return res
