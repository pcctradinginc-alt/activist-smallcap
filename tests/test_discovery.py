import numpy as np, pandas as pd, pytest
from activist.discovery.panel import H, Panel, split_factors
from activist.discovery import study as S


def test_split_factors():
    p = np.array([40, 20.1, 21.0]); a = p * split_factors(p); assert abs(a[1] / a[0] - 1) < .02
    p = np.array([0.5, 5.2, 5.0]); a = p * split_factors(p); assert a[1] / a[0] == pytest.approx(1.04, abs=.01)
    p = np.array([4.0, 2.0]); assert (split_factors(p) == 1).all()          # billiger Titel: echter Einbruch bleibt


def world(edge=0.0, n=360, T=900, seed=1):
    rng = np.random.default_rng(seed); days = pd.bdate_range("2010-01-04", periods=T)
    ret = rng.normal(0, .01, (T, n)); f4 = []; ev = []
    for c in range(n):
        f4.append(("a%d" % c, days[0], days[0], "S", c + 1, "S%d" % c, 1, "Director", 10., 10., 0))
        for t in range(200 + c, T - 300, 250) if c % 6 == 0 and c < 240 else ():
            ret[t + 2:t + 100, c] += edge / 98
            ev.append((c, t))
    px = 20 * np.exp(np.cumsum(ret, 0))
    for c, t in ev:
        f4.append(("p%d_%d" % (c, t), days[t], days[t], "P", c + 1, "S%d" % c, 5, "Director", 2e5 / px[t, c], px[t, c], 1e6))
    f4 = pd.DataFrame(f4, columns=["acc", "filed", "trans", "code", "cik", "symbol", "owner", "rel", "shares", "px", "after"])
    f4["title"] = "Common Stock"; f4["issuer"] = "X"; f4["role"] = ""
    ftd = pd.DataFrame([(days[t + 1], "%09d" % c, "S%d" % c, 100., px[t, c]) for t in range(T - 1) for c in range(n)],
                       columns=["date", "cusip", "symbol", "qty", "price"])
    sh = pd.DataFrame([(c + 1, days[0] - pd.Timedelta(days=200) + pd.Timedelta(days=90 * k), 2e7 * (1 + c / n)) for c in range(n) for k in range(16)],
                      columns=["cik", "end", "val"])
    return ftd, f4, sh, days, px


@pytest.mark.parametrize("edge", [0.0, 0.25])
def test_recovers_planted_edge_and_no_false_one(edge):
    ftd, f4, sh, days, px = world(edge)
    P = Panel(ftd, f4, sh).benchmark(); o = S.purchases(f4)
    f13 = pd.DataFrame({"cik": [1], "form": ["SC 13D"], "filed": [days[0]], "acc": ["z"]})
    d = S.attach(S.context(o, f13), P)
    assert len(d) > 50 and (d.entry > d.filed).all()                        # Einstieg strikt nach der Meldung
    i = d.index[0]; t, j = d.t[i], d.j[i]
    w = days.get_loc(P.days[t]); assert P.fwd[t, j] == pytest.approx(px[w + H, j] / px[w, j] - 1, abs=1e-4)
    assert d.ex.mean() == pytest.approx(edge, abs=.06)


def test_delisted_keeps_loss():
    ftd, f4, sh, days, px = world()
    dead = (ftd.symbol == "S0") & (ftd.date > days[400]); ftd = ftd[~dead].copy()
    ftd.loc[(ftd.symbol == "S0") & (ftd.date > days[390]), "price"] = 1.0
    P = Panel(ftd, f4, sh); j = P.ids.get_loc("000000000")
    assert P.fwd[380, j] == pytest.approx(0.7 / px[days.get_loc(P.days[380]), 0] - 1, abs=.01)


def test_lockbox_not_computed_for_losers():
    rng = np.random.default_rng(0); e = pd.date_range("2010-01-05", "2023-12-31", freq="7D")
    d = pd.DataFrame({"entry": e, "ex": rng.normal(-.05, .1, len(e)), "cost": .04})
    r = S.stage({"H1": d}, "entdeckung", False); assert not r["H1"]["pass"]


def test_ridge_uses_only_finished_cases():
    ftd, f4, sh, days, px = world(); P = Panel(ftd, f4, sh).benchmark()
    assert S.holm({"a": .01, "b": .04})["b"] == pytest.approx(.04) and S.holm({"a": .01, "b": .04})["a"] == pytest.approx(.02)
