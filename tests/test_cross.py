import numpy as np, pandas as pd
from activist.discovery import cross as C, study as S
from activist.discovery.panel import Panel
from test_discovery import world


def test_fundamentals_lagged_and_planted_edge(monkeypatch):
    ftd, f4, sh, days, px = world(n=360, T=1100); rng = np.random.default_rng(0)
    x = f4[f4.code == 'S'].assign(filed=days[500]); f4 = pd.concat([f4, x], ignore_index=True)     # Ticker bleibt belegt
    P = Panel(ftd, f4, sh, 126)
    q = rng.normal(size=360); fu = pd.DataFrame([(c + 1, days[0] + pd.Timedelta(days=90 * k), q[c] * 1e8, "StockholdersEquity") for c in range(360) for k in range(17)],
                                               columns=["cik", "end", "val", "tag"])
    x = C.asof({"StockholdersEquity": fu.sort_values("end")}, "StockholdersEquity", days[0] + pd.Timedelta(days=119), [1])
    assert np.isnan(x[0])                                                  # 119 Tage nach Periodenende noch unbekannt
    D = C.cross_sections(P, fu, S.purchases(f4), "2099-01-01")
    assert D.groupby("s").ex.mean().abs().max() < 1e-6 and (D.day <= P.days[-1]).all()
    D["ex"] = D.bm * .4 + rng.normal(0, .1, len(D)); D["have"] = 8
    sel = C.select(D, P); assert sel["M2"].ex.mean() > .1 and sel["M1"].groupby("s").size().max() == 20
    D2 = D.copy(); late = D2.s > D2.s.median(); D2.loc[late, "ex"] = 9.0      # Zukunft darf frühere Auswahl nicht ändern
    a, b = C.ridge_score(D, P), C.ridge_score(D2, P); early = (D.day.dt.year <= D[~late].day.dt.year.max() - 1).to_numpy()
    assert np.allclose(a[early], b[early], equal_nan=True)


def test_filer_history_counts_only_finished_cases():
    ftd, f4, sh, days, px = world(n=360, T=1100); P = Panel(ftd, f4, sh, 126).benchmark()
    rows = [(c, "SC 13D", days[t], f"x{i}") for i, (c, t) in enumerate([(1, 300), (2, 310), (3, 320), (4, 350), (5, 510)])]
    f13 = pd.DataFrame(rows + [(999999, "SC 13D", d, a) for _, _, d, a in rows], columns=["cik", "form", "filed", "acc"])
    assert C.filers(f13, P).hn.tolist() == [0, 0, 0, 0, 4]
