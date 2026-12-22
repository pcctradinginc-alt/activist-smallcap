"""Lern-Engine: Suchraum, Kosten, e-Prozess, e-BH, Zeittrennung und Registerlauf – ohne Netz und ohne Parquet."""
import json
import numpy as np
import pandas as pd
import pytest
from activist.discovery import engine

CFG = {"costs": {"fixed_fee_eur_per_order": 10.0, "fx_and_fees": 0.0025, "default_half_spread": 0.01, "min_half_spread": 0.005},
       "order": {"position_eur": 1000}}
TODAY, REG = "2028-06-03", "2027-01-01"
COST_SMALL, COST_MICRO = 0.035, 0.045


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(engine, "params", lambda: CFG)
    monkeypatch.setattr(engine, "REGISTRY", tmp_path / "engine_registry.jsonl")
    monkeypatch.setattr(engine, "REPORTS", tmp_path)


def frame(n, start="2012-01-02", ex=0.2, step="3D", **flags):
    """Käufe ohne gesetzte Merkmale (nur 'small'), je Zeile eigener Emittent; flags schaltet Merkmale ein."""
    filed = pd.date_range(start, periods=n, freq=step)
    d = pd.DataFrame({"filed": filed, "entry": filed + pd.Timedelta(days=1), "ex": ex, "cap": 1e9, "insider": False, "n30": 0,
                      "val": 0.0, "cfo": False, "ceo": False, "ten": False, "gap": 10.0, "first": filed, "mom126": np.nan,
                      "d13": False, "dpct": 0.0, "ftd": 0.0})
    return d.assign(**flags)


def join(*parts):
    d = pd.concat(parts, ignore_index=True)
    return d.assign(t=np.arange(len(d)), cik=np.arange(len(d)))


def entry(rule, day=REG, post=0.03):
    return {"event": "registriert", "rule": rule, "registered": day, "prior_n": 200, "prior_post": post,
            "sha256": engine.seal(rule, day), "version": engine.VERSION}


def test_rules_finite_unique_and_without_exclusive_pairs():
    rs = engine.rules()
    assert len(rs) == 131 and len({engine.rule_id(r) for r in rs}) == 131
    assert not any(frozenset(r) in engine.EXCLUSIVE for r in rs)


def test_costs_spread_and_position_size():
    d = pd.DataFrame({"cap": [100e6, 1e9]})
    assert engine.costs(d).tolist() == pytest.approx([COST_MICRO, COST_SMALL])
    assert (engine.costs(d) - engine.costs(d, 2000)).tolist() == pytest.approx([0.01, 0.01])


def test_break_even():
    d = pd.DataFrame({"ex": [0.05, 0.05, np.nan], "cap": 1e9})
    assert engine.break_even(d) == pytest.approx(10 / (0.025 - 0.0025 - 0.005))
    assert engine.costs(d, engine.break_even(d)).iloc[0] == pytest.approx(0.05)
    assert engine.break_even(d.assign(ex=0.01)) is None
    assert engine.break_even(d.iloc[:0]) is None


def ep(x, gap=1, mu0=0.03):
    t = np.arange(len(x)) * 10
    return engine.e_process(np.asarray(x, float), t, t + gap, mu0)


def test_e_process_bounds_and_growth():
    assert ep([]) == 1.0
    assert ep(np.full(200, 0.2)) > 1 / engine.ALPHA
    for x in (np.zeros(50), np.full(50, -0.2), np.full(2000, -4.1)):
        assert 0 <= ep(x, mu0=0.05) <= 1


def test_e_process_stake_uses_only_past_cases():
    past = np.array([0.3, -0.1, 0.2, 0.05])
    base = ep(past)
    lam = [(ep(np.append(past, a)) / base - 1) / a for a in (-0.5, 0.1, 0.9)]
    assert lam[0] > 0 and lam == pytest.approx([lam[0]] * 3)         # Einsatz hängt nicht vom aktuellen Fall ab


def test_e_process_ignores_cases_still_open_at_entry():
    """Fälle, die beim Einstieg noch laufen (126 Tage Haltedauer), dürfen den Einsatz nicht beeinflussen."""
    t_in, t_out = np.array([0, 1, 2, 3]), np.array([500, 500, 500, 503])
    lam = lambda past: (engine.e_process(np.append(past, 0.4), t_in, t_out, 0.03)
                        / engine.e_process(past, t_in[:3], t_out[:3], 0.03) - 1) / 0.4
    assert lam(np.array([0.9, 0.9, 0.9])) == pytest.approx(lam(np.array([-0.9, -0.9, -0.9])))


def test_e_bh_known_example():
    e = {"a": 400.0, "b": 250.0, "c": 3.0}
    assert engine.e_bh(e, 10, 0.05) == {"a", "b"}
    assert engine.e_bh(e, 1000, 0.05) == set()


def test_evidence_never_reads_reserved_years():
    prior = frame(150, insider=True)
    reserved = join(frame(150, "2017-01-02", insider=True), frame(5, "2026-12-01", insider=True))
    fwd = frame(150, engine.ENGINE_START, insider=True)
    assert reserved.entry.max() < pd.Timestamp(engine.ENGINE_START)
    a = engine.evidence(join(prior, reserved), engine.rules())
    b = engine.evidence(join(prior, reserved.assign(ex=-9.0, cap=1e8)), engine.rules())
    pd.testing.assert_frame_equal(a, b)
    assert a.loc["insider", "n"] == 150
    with_fwd = engine.evidence(join(prior, reserved, fwd.assign(ex=-0.5)), engine.rules())
    assert with_fwd.loc["insider", "n"] == 300 and with_fwd.loc["insider", "mean"] < a.loc["insider", "mean"]


def test_evidence_small_rules_have_no_ranking():
    ev = engine.evidence(join(frame(150), frame(engine.MIN_PRIOR_N - 1, "2014-01-02", cfo=True)), engine.rules())
    assert ev.loc["cfo", "n"] == 99 and np.isnan(ev.loc["cfo", "post"])
    assert ev.loc["small", "post"] > 0


def test_forward_only_after_registration():
    o = join(frame(3, "2026-12-30", step="1D"))                         # 30.12., 31.12., 01.01.
    assert engine.forward(o, "small", "2026-12-31").filed.tolist() == [pd.Timestamp("2027-01-01")]
    assert engine.forward(o, "small", REG).empty


def test_step_registers_nothing_on_negative_prior():
    new, out = engine.step(join(frame(200, ex=-0.1, insider=True)), [], TODAY)
    assert new == [] and out["m"] == 131


def test_step_registers_sealed_and_limited():
    o = join(frame(200, insider=True, cfo=True, ceo=True))
    new, out = engine.step(o, [], TODAY)
    assert len(new) == engine.MAX_NEW and out["m"] == 131
    again, _ = engine.step(o, new, TODAY)                                 # gleicher Monat: Kontingent erschöpft
    assert again == []
    for e in new:
        assert e["event"] == "registriert" and e["registered"] == TODAY and e["sha256"] == engine.seal(e["rule"], TODAY)
    filler = ["cluster2", "cluster3", "big", "mid", "ten", "rare", "drop30", "momup", "d13", "ftd"]
    one, _ = engine.step(o, [entry(r) for r in filler[:engine.MAX_ACTIVE - 1]], TODAY)
    full, _ = engine.step(o, [entry(r) for r in filler[:engine.MAX_ACTIVE]], TODAY)
    assert len(one) == 1 and full == []


def test_step_confirms_strong_forward_rule():
    x = 0.25 + 0.1 * np.sin(np.arange(400))
    o = join(frame(400, REG.replace("-01-01", "-01-02"), ex=x, insider=True))
    new, out = engine.step(o, [entry("insider")], TODAY)
    v = out["results"]["insider"]
    assert v["n"] >= engine.MIN_CONFIRM_N and v["e"] >= 1 / engine.ALPHA and v["p_boot"] < engine.ALPHA
    assert [(e["event"], e["rule"]) for e in new if e["event"] != "registriert"] == [("bestätigt", "insider")]
    assert v["status"] == "bestätigt"


def test_step_discards_futile_rule_and_refills_slot():
    o = join(frame(150, insider=True), frame(120, "2027-01-02", ex=0.0, cfo=True))
    filler = ["cluster2", "cluster3", "big", "mid", "ceo", "ten", "rare", "drop30", "momup"]
    reg = [entry(r) for r in ["cfo", *filler]]
    new, out = engine.step(o, reg, TODAY)
    assert out["results"]["cfo"]["n"] == 120 >= engine.FUTILE_N
    assert out["results"]["cfo"]["mean"] == pytest.approx(-COST_SMALL)
    assert [e["rule"] for e in new if e["event"] == "verworfen"] == ["cfo"]
    added = [e["rule"] for e in new if e["event"] == "registriert"]
    assert len(added) == 1 and added[0] != "cfo"


def test_state_replays_append_only_registry():
    reg = [entry("insider"), entry("cfo"), {"event": "verworfen", "rule": "cfo"}, {"event": "bestätigt", "rule": "unbekannt"}]
    engine.REGISTRY.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in reg), encoding="utf-8")
    st = engine.state(engine.load_registry())
    assert {r: s["status"] for r, s in st.items()} == {"insider": "aktiv", "cfo": "verworfen"}
    assert st["cfo"]["registered"] == REG and st["cfo"]["sha256"] == engine.seal("cfo", REG)


def test_report_lists_rule_and_break_even():
    row = {"rule": "insider", "n": 200, "gross": 0.05, "mean": 0.015, "post": 0.01, "break_even_eur": 1234.4}
    out = {"m": 1, "results": {"insider": {"n": 7, "mean": 0.021, "e": 1.5, "p_boot": None, "status": "aktiv"}},
           "evidence": [row, dict(row, rule="cfo", break_even_eur=None)]}
    md = engine.report([entry("insider")], out, TODAY, {})
    assert "| Organmitglied | aktiv | 2027-01-01 | +3.0% | 7 | +2.1% | 1.50 | – |" in md
    assert "lohnt ab Position" in md and "| 1.234 € |" in md and "| nie |" in md
