"""Kurs-Panel aus FTD-Dateien: Kursmatrix (Handelstag x CUSIP), Splits bereinigt, Zuordnung CIK -> CUSIP je Zeitpunkt."""
from __future__ import annotations
import numpy as np
import pandas as pd

ENTRY_WAIT, EXIT_WAIT, H = 5, 10, 126
SPLITS_DOWN = (1 / 2, 1 / 3, 1 / 4, 1 / 5, 1 / 6, 1 / 7, 1 / 8, 1 / 10, 2 / 3)


def split_factors(p: np.ndarray) -> np.ndarray:
    """Kumulativer Faktor je Beobachtung, damit die Reihe über Splits hinweg stetig ist (p * f vergleichbar)."""
    f = np.ones(len(p))
    if len(p) < 2:
        return f
    r = p[1:] / p[:-1]
    adj = np.ones(len(r))
    for s in SPLITS_DOWN:                                 # Aktiensplit: hoher Kurs fällt fast genau auf den Bruchteil
        adj[(np.abs(r / s - 1) < 0.03) & (p[:-1] >= 10)] = 1 / s
    k = np.round(r)
    rev = (r >= 3.5) & (p[:-1] < 5)                       # Zusammenlegung: niedriger Kurs springt auf ein Vielfaches
    adj[rev] = 1 / k[rev]
    f[1:] = np.cumprod(adj)
    return f


class Panel:
    def __init__(self, ftd: pd.DataFrame, form4: pd.DataFrame, shares: pd.DataFrame, h: int = H, forward: bool = True):
        self.h = h
        f4 = form4[["filed", "cik", "symbol"]].dropna().drop_duplicates()
        f4 = f4[~f4.symbol.isin(["NONE", "N/A", "NA", ""])]
        f4["symbol"] = f4.symbol.str.replace(r"[.\-/ ]", "", regex=True)
        ftd = ftd.assign(symbol=ftd.symbol.astype(str), cusip=ftd.cusip.astype(str))
        ftd = ftd[ftd.symbol.isin(set(f4.symbol))]
        # damaliger Emittent des Tickers: letzte Form-4-Meldung mit diesem Ticker, höchstens 2 Jahre alt
        a = ftd.sort_values("date"); b = f4.sort_values("filed").rename(columns={"filed": "date"})
        a = pd.merge_asof(a, b, on="date", by="symbol", tolerance=pd.Timedelta(days=730))
        ftd = a.dropna(subset=["cik"]).astype({"cik": "int64"})
        # Kurs gilt für den Handelstag VOR dem Abwicklungstag
        days = np.array(sorted(ftd.date.unique())); self.days = pd.DatetimeIndex(days)
        ftd["t"] = np.searchsorted(days, ftd.date.values) - 1
        ftd = ftd[ftd.t >= 0].sort_values(["cusip", "t"]).drop_duplicates(["cusip", "t"])
        own = ftd.groupby("cusip").cik.agg(lambda s: s.mode().iloc[0])      # ein CUSIP gehört einem Emittenten
        ftd = ftd[ftd.cik == ftd.cusip.map(own)]
        self.ids = pd.Index(own.index); self.cik = own.to_numpy()
        ftd["j"] = self.ids.get_indexer(ftd.cusip)
        ftd["f"] = np.concatenate([split_factors(g.to_numpy(dtype=float)) for _, g in ftd.groupby("j", sort=True).price]) \
            if len(ftd) else 1.0
        T, N = len(days), len(self.ids)
        self.raw = np.full((T, N), np.nan, "float32"); self.raw[ftd.t, ftd.j] = ftd.price
        self.adj = np.full((T, N), np.nan, "float32"); self.adj[ftd.t, ftd.j] = ftd.price * ftd.f
        self.qty = np.zeros((T, N), "float32"); self.qty[ftd.t, ftd.j] = ftd.qty.fillna(0)
        self.rawc = self.raw.copy()                       # wie raw, aber über CUSIP-Wechsel fortgesetzt
        self._chain(ftd)
        self._shares(shares)
        # letzter bekannter Kurs der letzten 10 Tage (für Merkmale, kein Blick nach vorn)
        self.last = pd.DataFrame(self.adj).ffill(limit=10).to_numpy()
        self.last_raw = pd.DataFrame(self.raw).ffill(limit=10).to_numpy()
        if forward:                                       # teuer; der Querschnitts-Lerner rechnet Folgerenditen selbst
            self.next = pd.DataFrame(self.adj).bfill(limit=EXIT_WAIT).to_numpy()
            self.fwd = self._forward()

    def _chain(self, ftd):
        """Neue CUSIP desselben Emittenten binnen 30 Handelstagen (Umfirmierung, Zusammenlegung) -> Reihe fortsetzen."""
        g = ftd.groupby("j").t.agg(["min", "max"]); T = len(self.days)
        by = {}
        for j, (lo, hi) in zip(g.index, g.to_numpy()):
            by.setdefault(self.cik[j], []).append((lo, hi, j))
        for v in by.values():
            v.sort()
            for (lo, hi, j), (lo2, hi2, j2) in reversed(list(zip(v, v[1:]))):
                if not (0 < lo2 - hi <= 30):
                    continue
                r = self.adj[lo2, j2] / self.adj[hi, j]
                k = 1.0 if 0.5 < r < 1.8 else (max(round(r), 1) if r >= 1.8 else None)
                if k is None:
                    continue
                m = slice(lo2, T)
                self.adj[m, j] = self.adj[m, j2] / k      # nur Fortsetzung zur Renditemessung
                self.rawc[m, j] = self.rawc[m, j2]

    def _shares(self, sh):
        sh = sh[(sh.val > 1e5)].sort_values("end").drop_duplicates(["cik", "end"], keep="last")
        grid = pd.DataFrame({"end": self.days - pd.Timedelta(days=100), "t": range(len(self.days))}).iloc[::5]
        out = np.full((len(self.days), len(self.ids)), np.nan, "float32")
        pos = {}
        for j, c in enumerate(self.cik):
            pos.setdefault(c, []).append(j)
        for c, g in sh.groupby("cik"):
            if c in pos:
                m = pd.merge_asof(grid, g[["end", "val"]], on="end", tolerance=pd.Timedelta(days=450)).val.to_numpy()
                full = np.repeat(m, 5)[:len(self.days)]
                for j in pos[c]:
                    out[:, j] = full
        self.shares = out

    def _forward(self):
        """Rendite über H Handelstage ab Schlusskurs t; verschwundene Aktien: letzter Kurs, unter 2 $ zusätzlich -30 %."""
        T, N = self.adj.shape
        ff = pd.DataFrame(self.adj).ffill().to_numpy(); ffr = pd.DataFrame(self.rawc).ffill().to_numpy()
        seen_later = pd.DataFrame(np.isfinite(self.adj)[::-1]).cummax().to_numpy()[::-1]
        out = np.full((T, N), np.nan, "float32"); H = self.h
        for t in range(T - H - EXIT_WAIT):
            e = self.next[t + H]
            gone = ~np.isfinite(e) & ~seen_later[t + H]
            late = ~np.isfinite(e) & seen_later[t + H]    # Kurs erst später wieder da: letzter Kurs vor dem Ausstieg
            x = np.where(np.isfinite(e), e, ff[t + H])
            x = np.where(gone & (ffr[t + H] < 2), x * 0.7, x)
            stale = late & ~np.isfinite(self.last[t + H]) & (np.isfinite(self.adj[max(0, t + H - 40):t + H]).sum(0) == 0)
            out[t] = np.where(stale, np.nan, x / self.adj[t] - 1)
        return np.clip(out, -1, 3)

    def universe(self, t):
        cap = self.shares[t] * self.last_raw[t]
        return (cap >= 50e6) & (cap <= 2e9) & (self.last_raw[t] >= 1), cap

    def mom(self, t, n=126):
        return self.last[t] / self.last[t - n] - 1 if t >= n else np.full(len(self.ids), np.nan)

    def benchmark(self):
        """Je Woche: Zellgrenzen und mittlere Folgerendite; Kursbeobachtung in dieser Woche nötig (wie beim Ereignis)."""
        self.bench = {}
        for w in range(130, len(self.days) - self.h - EXIT_WAIT, 5):
            ok, cap = self.universe(w); mom = self.mom(w)
            r = np.full(len(self.ids), np.nan)
            for d in range(4, -1, -1):
                r = np.where(np.isfinite(self.fwd[w + d]), self.fwd[w + d], r)
            m = ok & np.isfinite(mom) & np.isfinite(r)
            if m.sum() < 90:
                continue
            qs = np.quantile(cap[m], [1 / 3, 2 / 3]); qm = np.quantile(mom[m], [1 / 3, 2 / 3])
            cell = np.searchsorted(qs, cap[m]) * 3 + np.searchsorted(qm, mom[m])
            self.bench[w] = (qs, qm, np.array([r[m][cell == c].mean() if (cell == c).any() else np.nan for c in range(9)]), int(m.sum()))
        return self

    def cusips_at(self, cik: int, t: int):
        """Spalte des Emittenten mit dem jüngsten Kurs bis t (höchstens 40 Handelstage alt)."""
        if not hasattr(self, "_pos"):
            self._pos = {}
            for j, c in enumerate(self.cik):
                self._pos.setdefault(int(c), []).append(j)
        best = None
        for j in self._pos.get(int(cik), []):
            s = np.flatnonzero(np.isfinite(self.raw[max(0, t - 40):t + 1, j]))
            if len(s) and (best is None or s[-1] > best[0]):
                best = (s[-1], j)
        return None if best is None else best[1]
