"""Live-Betrieb des Lerners: Prognosen einfrieren, nie überschreiben, Manipulation erkennen, ehrlich abrechnen."""
import json
import numpy as np, pandas as pd, pytest
from activist.discovery import learner as L, learner_live as V, sic
from test_discovery import world
from test_learner import CFG


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    from activist.discovery import engine
    monkeypatch.setattr(engine, "params", lambda: CFG)
    monkeypatch.setattr(V, "BOOK", tmp_path / "learner"); monkeypatch.setattr(V, "REPORTS", tmp_path)


def test_monthly_cycle(tmp_path, monkeypatch):
    ftd, f4, sh, days, px = world(n=360, T=900); f4 = pd.concat([f4, f4[f4.code == "S"].assign(filed=days[500])], ignore_index=True)
    fu = pd.DataFrame([(c + 1, days[0] + pd.Timedelta(days=90 * q), 1e8, "StockholdersEquity") for c in range(360) for q in range(14)], columns=["cik", "end", "val", "tag"])
    f13 = pd.DataFrame({"cik": [1], "form": ["SC 13D"], "filed": [days[400]], "acc": ["z"]}); cut = lambda d, c, t: d[d[c] <= t]
    monkeypatch.setattr(L, "load", lambda data: (L.Panel(cut(ftd, "date", now), cut(f4, "filed", now), cut(sh, "end", now), L.STEP, forward=False), cut(fu, "end", now), cut(f4, "filed", now), f13, None))
    runs = [days[k] for k in (700, 722, 744)]
    for k, now in zip((700, 722, 744), runs):                                    # Daten enden am Lauftag
        out = V.main("test", str(now.date()))
    assert out["prognosen"] == 3 and out["monate"] == 1                          # zweite Prognose endet erst nach dem nächsten Einstieg
    again = V.main("test", str((runs[-1] + pd.Timedelta(days=1)).date())); assert again["prognosen"] == 3       # gleicher Monat: kein Überschreiben
    d, x = V.forecasts()[0]; now = days[899]; P = L.load("")[0]; m = V.settle(P, V.forecasts())
    c = x.cusip.astype(int).to_numpy(); r = px[723, c] / px[701, c] - 1                                       # Einstieg jeweils am Tag nach der Prognose
    assert m.markt.iloc[0] == pytest.approx(r.mean(), abs=1e-4) and len(m) == 2
    assert (tmp_path / "learner.md").read_text().count("offen") == 4
    monkeypatch.setattr(V, "VERSION", V.VERSION + 1); assert V.forecasts() == []                              # neue Fassung: Test beginnt neu
    p = V.BOOK / f"{d}.csv"; p.write_text(p.read_text().replace("0.5", "0.6", 1))
    with pytest.raises(ValueError):
        V.forecasts()


def test_real_data_refuses_other_dates():
    with pytest.raises(SystemExit):
        V.main(today="2020-01-01")


def test_e_value_rarely_false_and_finds_real_signal():
    rng = np.random.default_rng(0); hit = lambda mu, k, n: np.mean([max(V.e_value(x[:i], *V.BET[k]) for i in range(12, n + 1, 12)) >= V.E_NEEDED
                                                                   for x in rng.normal(mu, V.BET[k][2], (100, n))])
    assert hit(0.0, "V1", 120) <= .05 and hit(0.0, "V4", 120) <= .05 and hit(.045, "V1", 60) > .8


def test_sealed_years_stay_unseen():
    days = pd.bdate_range("2019-01-01", "2027-12-31"); s = np.arange(0, len(days) - 150, L.STEP)
    D = V.seal(pd.DataFrame({"s": s, "day": days[s], "r1": 1.0, "y": 1.0}), days)
    for c, h in (("r1", L.STEP), ("y", L.HT)):
        end = days[s + 1 + h]; dark = (D.day < "2026-12-24") & (end > pd.Timestamp("2020-12-31"))
        assert D[c].isna().equals(dark) and D[c][D.day >= "2026-12-24"].notna().all() and D[c][end <= pd.Timestamp("2020-12-31")].notna().all()


def test_sic_package_and_groups():
    import io, zipfile
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("sub.txt", "adsh\tcik\tname\tsic\tfiled\nA\t5\tX\t6022\t20160510\nB\t6\tY\t\t20160510\n")
    d = sic.parse(b.getvalue()); assert d.cik.tolist() == [5] and d.sic.tolist() == [6022]
    assert [sic.group(x) for x in (6022, 2834, 1311, 7372, 6798, 9995)] == [0, 3, 5, 7, 2, 11]


def test_proof_only_in_fixed_order():
    assert V.proven({"V1": 5, "V3": 99, "V2": 99, "V4": 99}) == dict.fromkeys(V.ORDER, False)
    assert V.proven({"V1": 25, "V3": 21, "V2": 3, "V4": 99}) == {"V1": True, "V3": True, "V2": False, "V4": False}
