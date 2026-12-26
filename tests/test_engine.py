"""Lern-Engine v2: Regelsprache, Strahlsuche, Kosten, e-Prozess, Online-Testen, Kalibrierung und Registerlauf – ohne Netz/Parquet."""
import json
import numpy as np
import pandas as pd
import pytest
from activist.discovery import engine

CFG = {"costs": {"fixed_fee_eur_per_order": 10.0, "fx_and_fees": 0.0025, "default_half_spread": 0.01, "min_half_spread": 0.005},
       "order": {"position_eur": 1000}}
TODAY, REG = "2028-06-03", "2027-01-01"
COST_SMALL, COST_MICRO = 0.035, 0.045
# Bausteine, die auf die Standardzeilen von frame() nicht zutreffen (Platzhalter für belegte Plätze)
FILLER = ["n30>=2", "n30>=3", "n30>=4", "n30>=5", "valk>=25", "valk>=50", "valk>=100", "ftd>=0.001", "ftd>=0.003", "ftd>=0.01"]


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(engine, "params", lambda: CFG)
    monkeypatch.setattr(engine, "REGISTRY", tmp_path / "engine_registry.jsonl")
    monkeypatch.setattr(engine, "REPORTS", tmp_path)


def frame(n, start="2012-01-02", ex=0.2, step="3D", **flags):
    """Käufe ohne gesetzte Merkmale (nur Marktwert 1 Mrd. $), je Zeile eigener Emittent; flags schaltet Merkmale ein."""
    filed = pd.date_range(start, periods=n, freq=step)
    d = pd.DataFrame({"filed": filed, "entry": filed + pd.Timedelta(days=1), "ex": ex, "cap": 1e9, "insider": False, "n30": 0,
                      "val": 0.0, "cfo": False, "ceo": False, "ten": False, "gap": 10.0, "first": filed, "mom126": np.nan,
                      "d13": False, "dpct": 0.0, "ftd": 0.0})
    return d.assign(**flags)


def join(*parts):
    d = pd.concat(parts, ignore_index=True)
    return d.assign(t=np.arange(len(d)), cik=np.arange(len(d)))


def entry(rule, day=REG, post=0.03, j=1, thr=None, raw=None):
    """Registereintrag mit gültiger Prüfsumme; raw = unkorrigiertes Vorwissen (post = κ·raw)."""
    raw, thr = post if raw is None else raw, engine.threshold(j) if thr is None else thr
    return {"event": "registriert", "rule": rule, "registered": day, "index": j, "e_threshold": thr, "prior_n": 200,
            "prior_raw": raw, "prior_post": post, "kappa": post / raw, "sha256": engine.seal(rule, day, j, thr, post, raw, post / raw),
            "version": engine.VERSION}


def fillers(k):
    return [entry(r, j=i + 1) for i, r in enumerate(FILLER[:k])]


def registered(new):
    return [e for e in new if e["event"] == "registriert"]


# --- Regelsprache ---------------------------------------------------------------------------------------------------------

def test_tokens_unique():
    assert len(engine.TOKENS) == 31 == len(set(engine.TOKENS))


@pytest.mark.parametrize("token, column, values, mask", [
    ("n30>=3", "n30", [2, 3, 4], [False, True, True]),
    ("capM<300", "cap", [299e6, 300e6, 700e6], [True, False, False]),
    ("capM>=600", "cap", [599e6, 600e6, 700e6], [False, True, True]),
    ("mom<=-0.3", "mom126", [-0.4, -0.3, np.nan], [True, True, False]),
    ("ftd>=0.003", "ftd", [0.002, 0.003, np.nan], [False, True, False]),
    ("valk>=100", "val", [99_999.0, 100_000.0, 2e5], [False, True, True]),
])
def test_parse_threshold_masks(token, column, values, mask):
    fam, (text, fn) = engine._parse(token)
    assert fam == engine.family(token) and text
    assert fn(pd.DataFrame({column: values})).tolist() == mask


@pytest.mark.parametrize("token", ["foo", "foo>=3", "n30", "n30>3"])
def test_parse_unknown_token(token):
    with pytest.raises(ValueError, match="unbekannter Baustein"):
        engine._parse(token)


def test_describe_joins_german_texts():
    assert engine.describe(("insider", "capM<300")) == "Organmitglied und Marktwert < 300 Mio. $ (126 Tage)"
    assert engine.describe(("n30>=3", "valk>=100", "h252")) == "≥3 Insider in 30 Tagen und Kauf ≥100.000 $ (252 Tage)"
    assert all(engine.describe((t,)) for t in engine.TOKENS)


@pytest.mark.parametrize("rule", [("capM<300", "capM>=600"), ("n30>=2", "n30>=3"), ("momup", "mom<=-0.3"), ("insider", "ten"),
                                  ("insider", "cfo", "ceo", "d13")])
def test_valid_rejects(rule):
    assert not engine.valid(rule)


def test_valid_and_canon():
    assert engine.MAX_LEN == 3 and engine.valid(("insider", "capM<300", "mom<=-0.3"))
    assert engine.canon(("capM<300", "insider", "insider")) == engine.canon(("insider", "capM<300")) == ("insider", "capM<300")
    assert engine.split(engine.rule_id(("insider", "capM<300"))) == ("insider", "capM<300")


def test_base_rules():
    rs = engine.base_rules()
    assert len(rs) == 2 * 454 == len({engine.rule_id(r) for r in rs})            # jede Bedingung mit 126 und 252 Tagen
    assert all(engine.valid(r) and engine.canon(r) == r and sum(t != "h252" for t in r) <= 2 for r in rs)
    assert {engine.horizon(r) for r in rs} == {126, 252}


def test_horizon_token_does_not_count_and_is_unique():
    assert engine.valid(("insider", "capM<300", "mom<=-0.3", "h252"))              # 3 Bedingungen + Haltedauer
    assert not engine.valid(("insider", "h252", "h252"))
    assert engine.canon(("h252", "capM<300", "insider")) == ("insider", "capM<300", "h252")
    assert engine.horizon(("insider",)) == 126 and engine.excol(252) == "ex_252" and engine.excol(126) == "ex"
    o = pd.DataFrame({"t": [0, 10, 300], "cik": [1, 1, 1], "insider": [True] * 3})
    assert len(engine.select(o, ("insider",))) == 2 and len(engine.select(o, ("insider", "h252"))) == 2
    assert len(engine.select(o.assign(t=[0, 200, 300]), ("insider", "h252"))) == 2   # 300-0 >= 252, 200 innerhalb
    assert len(engine.select(o.assign(t=[0, 200, 300]), ("insider",))) == 2          # 200 >= 126 -> neuer Fall, 300 nicht


def test_expand_adds_one_token():
    top = [("insider",), ("insider", "capM<300"), ("cfo", "capM<300")]
    out = engine.expand(top)
    assert out and len(set(out)) == len(out)
    assert all(engine.valid(r) and engine.canon(r) == r for r in out)
    assert all(any(set(t) < set(r) and len(r) == len(t) + 1 for t in top) for r in out)
    assert ("insider", "cfo", "capM<300") in out
    assert engine.expand([("insider", "cfo", "capM<300")]) == []


# --- Kosten ---------------------------------------------------------------------------------------------------------------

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


# --- e-Prozess und Online-Testen ------------------------------------------------------------------------------------------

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


def test_gamma_and_threshold_spend_at_most_alpha():
    js = range(1, 10_001)
    assert engine.gamma(1) == 0.5 and sum(engine.gamma(j) for j in js) < 1
    assert engine.threshold(1, 0.05) == pytest.approx(40)
    assert all(engine.threshold(j) < engine.threshold(j + 1) for j in range(1, 100))
    assert sum(1 / engine.threshold(j) for j in js) <= engine.ALPHA


# --- Kalibrierung ---------------------------------------------------------------------------------------------------------

def cal(means, raw=0.04, kappa=1.0, n=None):
    st = {f"r{i}": {"prior_raw": raw, "prior_post": kappa * raw} for i in range(len(means))}
    res = {f"r{i}": {"mean": m, "n": engine.MIN_CAL_N if n is None else n} for i, m in enumerate(means)}
    return engine.calibrate(st, res)


def test_calibrate_needs_enough_rules_and_cases():
    assert cal([0.0] * (engine.MIN_CAL_RULES - 1))[0] == 1.0
    kappa, pairs = cal([0.0] * 5, n=engine.MIN_CAL_N - 1)
    assert kappa == 1.0 and pairs == []


def test_calibrate_slope_is_clipped():
    kappa, pairs = cal([0.02] * 3)
    assert kappa == pytest.approx(0.5) and len(pairs) == 3
    assert cal([-0.02] * 3)[0] == 0.0
    assert cal([0.4] * 3)[0] == 1.0


def test_calibrate_does_not_correct_twice():
    """Mit κ = 0,5 registrierte Regeln, die 0,5·raw liefern: κ bleibt 0,5 und driftet nicht auf 1 zurück."""
    assert cal([0.02] * 3, kappa=0.5)[0] == pytest.approx(0.5)


def test_step_keeps_kappa_and_stores_raw_prior():
    fwd = frame(150, "2027-01-02", ex=0.02 + COST_SMALL, insider=True, cfo=True, ceo=True)
    reg = [entry(r, post=0.02, raw=0.04, j=i + 1) for i, r in enumerate(["insider", "cfo", "ceo"])]
    new, out = engine.step(join(*[mixed(), fwd]), reg, TODAY)
    assert out["kappa"] == pytest.approx(0.5) and out["calibration_pairs"] == 3
    added = registered(new)
    assert added and all(e["kappa"] == out["kappa"] and e["prior_post"] == pytest.approx(0.5 * e["prior_raw"]) for e in added)
    engine.verify(reg + new)


# --- Vorwissen und Suche --------------------------------------------------------------------------------------------------

def mixed():
    """Klar beste Paarregel 'Organmitglied und < 300 Mio. $', daneben schwächere Gruppen mit genug Fällen."""
    return join(frame(150, ex=0.4, insider=True, cap=1e8), frame(150, ex=0.0, insider=True),
                frame(150, ex=0.0, cap=1e8), frame(150, ex=-0.1, cfo=True))


def test_search_refines_best_rules_without_duplicates():
    ev = engine.search(mixed())                                     # ohne Spalte ex_252: nur 126-Tage-Regeln bewertet
    assert ev.index.is_unique and len(ev) > len(engine.base_rules()) // 2 and set(ev.h) == {126}
    lens = [len(engine.split(r)) for r in ev.index]
    assert max(lens) == 3
    assert any({"insider", "capM<300"} < set(engine.split(r)) for r in ev.index)
    assert "insider+capM<300" in ev.head(engine.BEAM).index


def test_evidence_kappa_scales_post_only():
    o, rs = mixed(), engine.base_rules()
    a, b = engine.evidence(o, rs), engine.evidence(o, rs, kappa=0.5)
    assert a.post.notna().any()
    pd.testing.assert_series_equal(a.post, a.post_raw, check_names=False)
    pd.testing.assert_series_equal(b.post_raw, a.post_raw)
    pd.testing.assert_series_equal(b.post, 0.5 * a.post_raw, check_names=False)


def test_evidence_shrinks_with_pool_only():
    """Regeln außerhalb des Grundraums (pool) ändern Schrumpfungsziel und -stärke nicht."""
    o = mixed()
    o = o.assign(ex=o.ex + np.random.default_rng(3).normal(0, 1, len(o)))     # Streuung, damit überhaupt geschrumpft wird
    base, child = [("insider",), ("cfo",), ("capM<300",)], ("insider", "capM<300")
    pool = {engine.rule_id(r) for r in base}
    a, b = engine.evidence(o, base, pool=pool), engine.evidence(o, base + [child], pool=pool)
    assert b.loc["insider+capM<300", "n"] >= engine.MIN_PRIOR_N
    pd.testing.assert_series_equal(b.post_raw.loc[a.index], a.post_raw)
    assert not np.allclose(engine.evidence(o, base + [child]).post_raw.loc[a.index], a.post_raw)
    full = engine.evidence(o, engine.base_rules(), pool={engine.rule_id(r) for r in engine.base_rules()})
    pd.testing.assert_series_equal(engine.search(o).post_raw.loc[full.index], full.post_raw)


def test_evidence_ties_are_ranked_by_own_mean():
    ev = engine.evidence(join(frame(200, ex=0.2, insider=True), frame(200, ex=0.21, cfo=True)), [("insider",), ("cfo",)])
    assert ev.post_raw.nunique() == 1 and ev.index.tolist() == ["cfo", "insider"]


def test_evidence_never_reads_reserved_years():
    prior = frame(150, insider=True)
    reserved = join(frame(150, "2017-01-02", insider=True), frame(5, "2026-12-01", insider=True))
    fwd = frame(150, engine.ENGINE_START, insider=True)
    assert reserved.entry.max() < pd.Timestamp(engine.ENGINE_START)
    rs = engine.base_rules()
    a = engine.evidence(join(prior, reserved), rs)
    b = engine.evidence(join(prior, reserved.assign(ex=-9.0, cap=1e8)), rs)
    pd.testing.assert_frame_equal(a, b)
    assert a.loc["insider", "n"] == 150
    with_fwd = engine.evidence(join(prior, reserved, fwd.assign(ex=-0.5)), rs)
    assert with_fwd.loc["insider", "n"] == 300 and with_fwd.loc["insider", "mean"] < a.loc["insider", "mean"]


def test_evidence_small_rules_have_no_ranking():
    o = join(frame(150), frame(engine.MIN_PRIOR_N - 1, "2014-01-02", cfo=True))
    ev = engine.evidence(o, engine.base_rules())
    assert ev.loc["cfo", "n"] == 99 and np.isnan(ev.loc["cfo", "post"])
    assert ev.loc["capM>=600", "post"] > 0


def test_forward_only_after_registration():
    o = join(frame(3, "2026-12-30", step="1D"))                         # 30.12., 31.12., 01.01.
    assert engine.forward(o, "capM>=600", "2026-12-31").filed.tolist() == [pd.Timestamp("2027-01-01")]
    assert engine.forward(o, "capM>=600", REG).empty


# --- Registerlauf ---------------------------------------------------------------------------------------------------------

def test_step_registers_nothing_on_negative_prior():
    new, out = engine.step(join(frame(200, ex=-0.1, insider=True)), [], TODAY)
    assert new == [] and out["registered_total"] == 0 and out["searched"] >= 454 and out["kappa"] == 1.0


def test_step_registers_sealed_indexed_and_monthly_limited(monkeypatch):
    monkeypatch.setattr(engine, "MAX_OVERLAP", 1.01)                   # Kontingent prüfen, nicht die Vielfalt
    o = mixed()
    new, out = engine.step(o, [], TODAY)
    assert len(new) == engine.MAX_NEW == out["registered_total"]
    assert [e["index"] for e in new] == [1, 2, 3] and len({e["rule"] for e in new}) == 3
    for e in new:
        assert e["event"] == "registriert" and e["registered"] == TODAY and e["sha256"] == engine.seal(e["rule"], TODAY, e["index"], e["e_threshold"], e["prior_post"], e["prior_raw"], e["kappa"])
        assert e["e_threshold"] == engine.threshold(e["index"]) and e["kappa"] == 1.0 and e["version"] == engine.VERSION
        assert e["prior_post"] > 0 and e["prior_n"] >= engine.MIN_PRIOR_N
    assert engine.step(o, new, TODAY[:7] + "-28")[0] == []              # gleicher Monat: Kontingent erschöpft
    later, _ = engine.step(o, new, "2028-07-03")
    assert [e["index"] for e in later] == [4, 5, 6] and not {e["rule"] for e in later} & {e["rule"] for e in new}


def test_step_never_exceeds_max_active():
    o = join(frame(200, insider=True, cfo=True, ceo=True))
    one, _ = engine.step(o, fillers(engine.MAX_ACTIVE - 1), TODAY)
    full, _ = engine.step(o, fillers(engine.MAX_ACTIVE), TODAY)
    assert [e["index"] for e in one] == [engine.MAX_ACTIVE] and full == []


def strong():
    x = 0.25 + 0.1 * np.sin(np.arange(400))
    return join(frame(400, "2027-01-02", ex=x, insider=True))


def test_step_confirms_strong_forward_rule():
    new, out = engine.step(strong(), [entry("insider")], TODAY)
    v = out["results"]["insider"]
    assert v["threshold"] == pytest.approx(40) and v["e"] >= 40
    assert v["n"] >= engine.MIN_CONFIRM_N and v["p_boot"] < engine.ALPHA
    assert [(e["event"], e["rule"]) for e in new if e["event"] != "registriert"] == [("bestätigt", "insider")]
    assert v["status"] == "bestätigt"


def test_step_respects_own_e_threshold():
    new, out = engine.step(strong(), [entry("insider", thr=1e12)], TODAY)
    assert out["results"]["insider"]["status"] == "aktiv" and out["results"]["insider"]["p_boot"] < engine.ALPHA
    assert all(e["event"] == "registriert" for e in new)


def test_step_discards_futile_rule_and_refills_slot():
    o = join(frame(150, insider=True), frame(120, "2027-01-02", ex=0.0, cfo=True))
    reg = [*fillers(engine.MAX_ACTIVE - 1), entry("cfo", j=engine.MAX_ACTIVE)]
    new, out = engine.step(o, reg, TODAY)
    assert out["results"]["cfo"]["n"] == 120 >= engine.FUTILE_N
    assert out["results"]["cfo"]["mean"] == pytest.approx(-COST_SMALL)
    assert [e["rule"] for e in new if e["event"] == "verworfen"] == ["cfo"]
    added = registered(new)
    assert len(added) == 1 and added[0]["rule"] != "cfo" and added[0]["index"] == engine.MAX_ACTIVE + 1


def test_step_expires_old_rules_and_frees_slots(monkeypatch):
    monkeypatch.setattr(engine, "MAX_OVERLAP", 1.01)                   # Plätze prüfen, nicht die Vielfalt
    o, reg = mixed(), fillers(engine.MAX_ACTIVE)
    assert engine.step(o, reg, "2032-01-01")[0] == []                     # genau MAX_AGE_DAYS: läuft noch
    new, out = engine.step(o, reg, "2032-01-02")
    assert [e["rule"] for e in new if e["event"] == "abgelaufen"] == FILLER[:engine.MAX_ACTIVE]
    assert {v["status"] for v in out["results"].values()} == {"abgelaufen"}
    assert len(registered(new)) == engine.MAX_NEW
    assert engine.state(reg + new)[FILLER[0]]["status"] == "abgelaufen"


# --- Designeffekt und fehlende Renditen -----------------------------------------------------------------------------------

def correlated(n=504):
    """Gemeinsamer Schock je 126er-Block plus kleines Rauschen."""
    shock = np.array([0.4, -0.1, 0.3, -0.1])[(np.arange(n) // 126) % 4]
    return 0.05 + shock + 0.05 * np.sin(np.arange(n))


def test_design_effect():
    month = np.arange(504) // 10
    rng = np.random.default_rng(1)
    D, p = engine.design_effect(rng.normal(0.1, 0.3, 504), month)
    assert 1 <= D < 2 and p < engine.ALPHA
    assert engine.design_effect(correlated(), month)[0] > 3
    for x, mo in ((np.array([0.1]), np.array([1])), (np.full(40, 0.1), np.zeros(40))):
        assert all(np.isnan(v) for v in engine.design_effect(x, mo))


def test_step_damps_e_value_of_correlated_cases():
    o = join(frame(504, "2027-01-02", ex=correlated() + COST_SMALL, insider=True))
    _, out = engine.step(o, [entry("insider")], TODAY)
    v = out["results"]["insider"]
    assert v["deff"] > 1 and v["e_raw"] > 1
    assert v["e"] == pytest.approx(v["e_raw"] ** (1 / v["deff"])) and v["e"] < v["e_raw"]
    new, out = engine.step(o, [entry("insider", thr=(v["e"] + v["e_raw"]) / 2)], TODAY)   # roh genug, gedämpft nicht
    assert out["results"]["insider"]["status"] == "aktiv" and all(e["event"] == "registriert" for e in new)


def test_step_without_design_effect_has_neutral_e():
    o = join(frame(engine.MIN_CONFIRM_N - 1, "2027-01-02", insider=True))
    v = engine.step(o, [entry("insider")], TODAY)[1]["results"]["insider"]
    assert v["deff"] is None and v["e"] == 1.0 and v["e_raw"] > 1


def test_step_counts_matured_cases_without_return():
    ex = np.full(300, 0.2); ex[:5] = np.nan; ex[-5:] = np.nan               # nur die ersten fünf sind ausgereift
    v = engine.step(join(frame(300, "2027-01-02", ex=ex, insider=True)), [entry("insider")], TODAY)[1]["results"]["insider"]
    assert v["missing"] == 5 and v["n"] == 290


# --- Register -------------------------------------------------------------------------------------------------------------

def chain():
    return [entry("insider"), {"event": "verworfen", "rule": "insider"}, entry("cfo", "2027-02-01", j=2)]


def test_verify_accepts_appended_registry():
    engine.verify([])
    engine.verify(chain())


@pytest.mark.parametrize("key, value", [("e_threshold", 1.0), ("prior_post", 0.5), ("rule", "ceo"), ("sha256", "0" * 64),
                                        ("registered", "2027-03-01"), ("index", 3)])
def test_verify_rejects_tampering(key, value):
    reg = chain()
    reg[2][key] = value
    with pytest.raises(ValueError, match="Register verletzt"):
        engine.verify(reg)
    with pytest.raises(ValueError):
        engine.step(mixed(), reg, TODAY)


@pytest.mark.parametrize("second", [entry("cfo", "2026-12-31", j=2), entry("cfo", "2027-02-01", j=3)])
def test_verify_rejects_backdating_and_gaps(second):
    """Prüfsumme stimmt, aber Tag läuft rückwärts bzw. Nummer springt."""
    with pytest.raises(ValueError):
        engine.verify([entry("insider"), second])


def test_state_replays_append_only_registry():
    reg = [entry("insider"), entry("cfo", j=2), {"event": "verworfen", "rule": "cfo"}, {"event": "bestätigt", "rule": "unbekannt"}]
    engine.REGISTRY.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in reg), encoding="utf-8")
    st = engine.state(engine.load_registry())
    assert {r: s["status"] for r, s in st.items()} == {"insider": "aktiv", "cfo": "verworfen"}
    assert st["cfo"]["registered"] == REG and st["cfo"]["sha256"] == entry("cfo", j=2)["sha256"] and st["cfo"]["index"] == 2


# --- Bericht --------------------------------------------------------------------------------------------------------------

def output(**kw):
    row = {"rule": "insider+capM<300", "n": 200, "gross": 0.05, "mean": 0.015, "post": 0.01, "break_even_eur": 1234.4}
    return dict({"searched": 500, "kappa": 0.75, "calibration_pairs": 0, "results": {},
                 "evidence": [row, dict(row, rule="cfo", break_even_eur=None)]}, **kw)


def test_report_without_rules():
    md = engine.report([], output(), TODAY, {})
    table = [l for l in md.split("## Rangfolge")[0].splitlines() if l.startswith("|")]
    assert len(table) == 3 and {l.count("|") for l in table} == {13}            # 12 Spalten
    assert "ohne Rendite" in table[0] and "| D |" in table[0]
    assert "keine Regel registriert" in md and "κ = 0.75" in md and "noch keine Vorwärtsdaten" in md


def test_report_lists_rule_threshold_and_break_even():
    results = {"insider": {"n": 7, "mean": 0.021, "e": 1.5, "p_boot": None, "status": "aktiv",
                           "missing": 2, "deff": 1.8}}
    md = engine.report([entry("insider")], output(results=results, calibration_pairs=3), TODAY, {})
    assert "| 1 | Organmitglied (126 Tage) | aktiv | 2027-01-01 | +3.0% | 7 | 2 | +2.1% | 1.8 | 1.50 | 40 | – |" in md
    assert "keine Regel registriert" not in md and "aus 3 Regeln" in md
    assert "| Organmitglied und Marktwert < 300 Mio. $ (126 Tage) |" in md and "lohnt ab Position" in md
    assert "| 1.234 € |" in md and "| nie |" in md


def test_step_refuses_day_before_last_registration():
    """Ein Lauf mit Datum vor der letzten Registrierung würde das Register unprüfbar machen -> Abbruch."""
    o = pd.DataFrame({"t": [0], "cik": [1], "filed": [pd.Timestamp("2027-01-01")], "entry": [pd.Timestamp("2027-01-02")]})
    with pytest.raises(ValueError):
        engine.step(o, [entry("insider", day="2027-06-01")], "2027-05-01")


def test_seal_covers_calibration_inputs():
    """Geändertes ungekürztes Vorwissen oder κ verletzt die Prüfsumme."""
    e = entry("insider", post=0.02, raw=0.04)
    with pytest.raises(ValueError):
        engine.verify([dict(e, prior_raw=0.08)])
    with pytest.raises(ValueError):
        engine.verify([dict(e, kappa=1.0)])


def test_kappa_zero_keeps_learning_from_forward_data():
    """κ = 0 entwertet nur die Historie: eine Regel mit guten Vorwärtsfällen behält positives Vorwissen (Engine verstummt nicht)."""
    from activist.discovery import engine_sim as S
    o, _ = S.universe(seed=3, n_prior=6000, n_fwd=12000)
    ev = engine.evidence(o, [S.PLANTED, S.FAKES[0]], kappa=0.0)
    good, fake = engine.rule_id(S.PLANTED + ("h252",)), engine.rule_id(engine.canon(S.FAKES[0]))
    ev = engine.evidence(o, [S.PLANTED + ("h252",), S.FAKES[0]], kappa=0.0)   # echter Vorteil baut sich über 252 Tage auf
    assert ev.loc[good, "post"] > 0 and ev.loc[good, "n_fwd"] > 0
    assert ev.loc[fake, "post"] < 0                       # Scheinregel: Historie zählt nicht mehr, vorwärts negativ
    ev1 = engine.evidence(o, [S.FAKES[0]], kappa=1.0)
    assert ev1.loc[fake, "post"] > ev.loc[fake, "post"]   # mit vollem Vertrauen in die Historie sähe sie besser aus


def test_step_skips_near_duplicates_of_active_rules():
    """Vielfalt: steckt mehr als MAX_OVERLAP der Käufe der kleineren Regel in einer aktiven, wird sie nicht registriert."""
    o = mixed()
    new, _ = engine.step(o, [], TODAY)
    use = engine._usable(o)
    sets = [set(use.index[engine.mask(use, engine.split(e["rule"]))]) for e in new]
    for i in range(len(sets)):
        for k in range(i):
            assert len(sets[i] & sets[k]) / min(len(sets[i]), len(sets[k])) <= engine.MAX_OVERLAP


def test_ucb_is_optimistic_and_vanishes_without_exploration(monkeypatch):
    """Erkunden: UCB liegt nie unter der Punktschätzung; mit EXPLORE_Z = 0 fallen beide zusammen."""
    rng = np.random.default_rng(0)
    o = join(frame(120, ex=0.04 + rng.normal(0, 0.5, 120), insider=True, cap=1e8),
             *[frame(120, ex=-0.03 + rng.normal(0, 0.5, 120), cfo=True) for _ in range(3)])
    ev = engine.evidence(o, engine.base_rules(), 1.0, {engine.rule_id(r) for r in engine.base_rules()})
    e = ev.dropna(subset=["post"]); assert len(e) and (e.ucb >= e.post).all() and (e.ucb > e.post).any()
    monkeypatch.setattr(engine, "EXPLORE_Z", 0.0)
    ev0 = engine.evidence(o, engine.base_rules(), 1.0, {engine.rule_id(r) for r in engine.base_rules()})
    e0 = ev0.dropna(subset=["post"]); assert np.allclose(e0.ucb, e0.post)


def test_252_rule_discarded_early_when_halfway_gross_is_flat():
    """Frühes Verwerfen: 252-Tage-Regel, deren Fälle nach 126 Tagen brutto ≤ 0 liegen (n >= FUTILE_N), fliegt vor Reife raus."""
    n = engine.FUTILE_N + 20
    o = frame(n, ex=-0.02, insider=True).assign(ex_252=np.nan, filed=pd.Timestamp("2027-03-01"), entry=pd.Timestamp("2027-03-02"))
    o = o.assign(t=np.arange(n) * 130, cik=np.arange(n))
    reg = [entry("insider+h252", day="2027-01-01")]
    new, out = engine.step(o, reg, "2028-01-03")
    assert any(e["event"] == "verworfen" and e["rule"] == "insider+h252" and "interim_gross" in e for e in new)
