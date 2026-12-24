"""Querschnitts-Lerner: kein Blick in die Zukunft, lernt gepflanzte Zusammenhänge, meldet ohne Effekt nichts."""
import numpy as np, pandas as pd, pytest
from activist.discovery import learner as L
from activist.discovery.panel import Panel
from test_discovery import world

CFG = {"costs": {"fixed_fee_eur_per_order": 10.0, "fx_and_fees": 0.0025, "default_half_spread": 0.01, "min_half_spread": 0.005},
       "order": {"position_eur": 1000}}


@pytest.fixture(autouse=True)
def env(monkeypatch):
    from activist.discovery import engine
    monkeypatch.setattr(engine, "params", lambda: CFG)


def synth(coef, months=60, n=300, seed=0, noise=.10, flip=None):
    """Künstlicher Querschnitt: r1 = Merkmale·coef + Rauschen; y = Rang der Summe über HT/STEP Monate."""
    rng = np.random.default_rng(seed); X = rng.uniform(-.5, .5, (n, len(L.COLS))); out = []; B = rng.normal(size=(2, n))
    R = np.stack([X @ (coef if flip is None or m < flip else -coef) + rng.normal(0, noise, n) for m in range(months)]); h = L.HT // L.STEP
    for m in range(months):
        d = pd.DataFrame(X, columns=L.COLS); d["s"], d["day"] = 300 + L.STEP * m, pd.Timestamp("2010-01-04") + pd.Timedelta(days=30 * m)
        d["j"] = d["cik"] = np.arange(n); d["g"], d["cap"], d["trad"], d["r1"] = np.arange(n) % 6, 1e9, True, R[m]
        d["beta"], d["volw"] = B; d[[f"w{k}" for k in range(L.PARTS)]] = R[m][:, None] / L.PARTS + rng.normal(0, noise / 2, (n, L.PARTS))
        d["y"] = L.rank(R[m:m + h].sum(0)) if m + h <= months else np.nan; out.append(d)
    return pd.concat(out, ignore_index=True)


def month(D):
    return L.signals(D).groupby("s").S1.mean()


def coef(**kw):
    c = np.zeros(len(L.COLS))
    for k, v in kw.items():
        c[L.COLS.index(k)] = v
    return c


def test_learns_effect_against_wrong_prior():
    D = synth(coef(mom12=-.06, mom6=-.06)); D["z"], W, b = L.learn(D); m = month(D)            # Vorwissen sagt: +
    assert m.iloc[0] < 0 < m.iloc[-12:].mean() and m.iloc[-12:].mean() > .05     # Wochenwerte: höchstens rund 0,11
    assert W["Vorwissen"].iloc[0] == pytest.approx(1 / len(L.EXPERTS)) and W["Vorwissen"].iloc[-1] < .02
    assert b[L.COLS.index("mom12")] < 0


def test_forgets_when_world_changes():
    D = synth(coef(lpx=.12), months=110, flip=50); D["z"], W, _ = L.learn(D); m = month(D)
    assert m.iloc[30:50].mean() > .1 and m.iloc[52:58].mean() < 0 < m.iloc[-12:].mean()


def test_no_effect_no_pass():
    D = synth(coef(), months=72); D["z"], _, _ = L.learn(D); r = L.verdict(L.series(D[D.day >= "2012-01-01"]))
    assert not any(v["belegt"] for v in r.values()) and r["S4"]["mittel"] < 0              # Kosten bleiben übrig


def test_factor_neutral_measure_ignores_known_risk():
    D = synth(coef(), months=24); D["z"] = D.beta.rank(pct=True)                           # Prognose ist nur Marktbeta, Beta wird belohnt
    for k in range(L.PARTS):
        D[f"w{k}"] = .02 * D.beta + np.random.default_rng(k).normal(0, .02, len(D))
    r = L.verdict(L.series(D)); assert r["S1"]["belegt"] and not r["S2"]["belegt"] and abs(r["S2"]["mittel"]) < .1 < r["S1"]["mittel"]


def test_verdict_fixed_dates_and_order():
    up, no = np.tile([.05, .03, .04, .06], 7), np.tile([.05, -.05], 14); s4 = np.full(7, .01) + np.arange(7) / 1e4
    r = L.verdict({"S1": (up, 4), "S2": (no, 4), "S3": (up, 4), "S4": (s4, 1)})
    assert [r[k]["belegt"] for k in L.TESTS] == [True, False, False, False] and list(r["S1"]["termine"]) == [6] and r["S1"]["naechster_termin"] == 9
    assert not L.verdict({k: (up[:20], 4) for k in L.TESTS})["S1"]["belegt"]                # Monat 5: noch kein Prüftermin


def test_verdict_false_alarm_rate():
    rng = np.random.default_rng(1); x = rng.standard_t(5, (3000, 144))
    hit = np.mean([any(L.tval(v[:m * 4]) >= L.T_NEEDED for m in L.LOOKS) for v in x]); assert hit <= .055


def test_prediction_ignores_unfinished_outcomes():
    D = synth(coef(bm=.1)); z, W, _ = L.learn(D); s = 300 + L.STEP * 40; X = D.copy()
    X.loc[X.s + 1 + L.STEP > s - L.LAG, "r1"] = 9.0; X.loc[X.s + 1 + L.HT > s - L.LAG, "y"] = .5
    z2, W2, _ = L.learn(X); m = (D.s <= s).to_numpy()
    assert np.allclose(z[m], z2[m]) and np.allclose(W.loc[:s], W2.loc[:s])


def test_dataset_point_in_time_and_live_row():
    ftd, f4, sh, days, px = world(n=360, T=900); k = 700
    sell = f4[f4.code == "S"].assign(filed=days[500]); f4 = pd.concat([f4, sell], ignore_index=True)            # Ticker bleibt belegt
    fu = pd.DataFrame([(c + 1, days[0] + pd.Timedelta(days=90 * q), 1e8 * (1 + c % 7), "StockholdersEquity") for c in range(360) for q in range(14)],
                      columns=["cik", "end", "val", "tag"])
    f13 = pd.DataFrame({"cik": [1], "form": ["SC 13D"], "filed": [days[400]], "acc": ["z"]})
    full = L.dataset(Panel(ftd, f4, sh, L.STEP, forward=False), fu, f4, f13)
    cut = lambda d, c: d[d[c] <= days[k]]
    part = L.dataset(Panel(cut(ftd, "date"), cut(f4, "filed"), sh, L.STEP, forward=False), cut(fu, "end"), cut(f4, "filed"), f13, None, live=str(days[k + 20].date()))
    a, b = (d[d.s <= k - 30].set_index(["s", "j"])[L.COLS] for d in (full, part))
    assert len(a) and np.allclose(a, b)                                                    # spätere Daten ändern frühere Merkmale nicht
    live = part[part.day == days[k + 20]]
    assert len(live) >= 200 and live.r1.isna().all() and live.y.isna().all()
    s, j = full.s.iloc[0], full.j.iloc[0]; c = int(full.cik.iloc[0]) - 1; r = full[(full.s == s) & (full.j == j)].r1.iloc[0]
    d0 = days.get_loc(full.day.iloc[0]); assert r == pytest.approx(px[d0 + 1 + L.STEP, c] / px[d0 + 1, c] - 1, abs=1e-4)   # Einstieg nach dem Stichtag


def test_known_quarter_waits_for_release():
    assert L.known_quarter(pd.Timestamp("2016-05-10")) == pd.Timestamp("2015-12-31")
    assert L.known_quarter(pd.Timestamp("2016-05-20")) == pd.Timestamp("2016-03-31")


def test_portfolio_costs_and_holding():
    D = synth(coef(), months=6, noise=0.0); D["z"] = D.groupby("s").j.transform(lambda x: -x.astype(float))
    p = L.portfolio(D); assert p.neu.tolist() == [L.K, 0, 0, 0, 0, 0]                      # gleiche Prognose -> kein Umschlag
    assert p.ex.iloc[0] == pytest.approx(-.0175) and np.allclose(p.ex.iloc[1:], 0)


def test_sector_neutral_and_capped():
    x, g = np.array([1., 2, 3, 100, 200, 300, np.nan]), np.array([0, 0, 0, 1, 1, 1, 1])
    r = L.rank(x, g); assert np.allclose(r[:3], r[3:6]) and r[6] == 0                       # Niveauunterschied der Branchen verschwindet
    D = synth(coef(), months=2); D["z"] = -(D.g + D.j / 1e4)                                # Prognose will nur Branche 0
    assert L.portfolio(D).neu.iloc[0] == L.K
    D["r1"] = np.where(D.g == 0, 1.0, 0.0); q = L.portfolio(D, cost=lambda d: d.cap * 0)
    assert q.r.iloc[0] == pytest.approx(L.MAX_SECTOR / L.K)                                 # höchstens ein Viertel in einer Branche


def test_sector_point_in_time():
    s = pd.DataFrame({"cik": [1, 1], "filed": pd.to_datetime(["2012-05-01", "2015-05-01"]), "sic": [6022, 2834]})
    at = lambda d: L.sectors(s, np.array([1, 2]), pd.Timestamp(d)).tolist()
    assert at("2011-01-01") == [0, 11] and at("2014-01-01") == [0, 11] and at("2016-01-01") == [3, 11]
