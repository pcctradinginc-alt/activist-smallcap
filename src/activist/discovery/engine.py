"""Lernende Alpha-Suche, nur vorwärts gültig (docs/ENGINE.md).

Kreislauf je Lauf:
1. Merkmale aller Insiderkäufe (Bausteine der Entdeckungsstudie: purchases -> context -> attach).
2. Vorwissen je Regel aus 2010–2016 (bereits verbraucht) plus allen Fällen ab ENGINE_START (Vorwärtsdaten), empirisch-bayesianisch
   geschrumpft. Fälle mit Einstieg 2017 bis ENGINE_START werden nie ausgewertet (verbraucht bzw. für unabhängige Hypothesen
   reserviert); diese Jahre liefern nur Merkmale der Vergangenheit (z. B. Kaufpause) für spätere Fälle.
3. Register: die besten noch nicht registrierten Regeln werden mit Datum und Prüfsumme eingetragen, BEVOR ein Fall für sie zählt.
4. Prüfung: je Regel zählen nur Käufe, die nach ihrem Registrierungstag gemeldet wurden. e-Prozess (Wettvermögen) je Regel,
   e-BH über alle 131 möglichen Regeln (feste Zahl, konservativ); zusätzlich Block-Bootstrap. Beides muss halten -> 'bestätigt'.
5. Lernen: Vorwärtsergebnisse fließen in das Vorwissen; schwache Regeln werden verworfen, frei gewordene Plätze neu besetzt.
Kein Handel, keine Freigabe: bestätigte Regeln sind Vorschläge an den Eigentümer (PROTOCOL.md, Vorwärtstest)."""
from __future__ import annotations
import hashlib, json, sys
from datetime import date
from itertools import combinations
from pathlib import Path
import numpy as np
import pandas as pd
from ..common import JOURNAL, REPORTS, atomic_write_text, params
from .panel import H, Panel
from .study import attach, boot, context, dedupe, purchases

VERSION = 1
ENGINE_START = "2026-12-22"                     # Fälle ab hier sind Vorwärtsdaten (nach Festlegung dieses Moduls)
PRIOR = ("2010-01-01", "2016-12-31")             # einzig zulässige Historie für das Vorwissen
REGISTRY = JOURNAL / "engine_registry.jsonl"
ALPHA, MAX_ACTIVE, MAX_NEW, MIN_PRIOR_N, MIN_CONFIRM_N, FUTILE_N = 0.05, 10, 3, 100, 50, 100
LAMBDA_MAX = 0.5
SCALE = 4.5          # |Nettoüberrendite| <= 4,1 (Rendite gekappt bei +300 %, Vergleich zwischen −100 % und +300 %) -> x/SCALE in [−1, 1]

PREDICATES = {                                   # fester Baukasten: nur Information bis zur Meldung
    "insider": ("Organmitglied", lambda o: o.insider),
    "cluster2": ("≥2 Insider in 30 Tagen", lambda o: o.n30 >= 2),
    "cluster3": ("≥3 Insider in 30 Tagen", lambda o: o.n30 >= 3),
    "big": ("Kauf ≥100.000 $", lambda o: o.val >= 1e5),
    "mid": ("Kauf ≥25.000 $", lambda o: o.val >= 25e3),
    "cfo": ("Finanzvorstand", lambda o: o.cfo),
    "ceo": ("Vorstandschef", lambda o: o.ceo),
    "ten": ("10-%-Aktionär ohne Organfunktion", lambda o: o.ten & ~o.insider),
    "rare": ("erster Insiderkauf seit 730 Tagen", lambda o: ~(o.gap < 730) & ((o.filed - o["first"]).dt.days >= 730)),
    "drop30": ("Kurs −30 % in 126 Tagen", lambda o: o.mom126 <= -0.30),
    "momup": ("Kurs gestiegen in 126 Tagen", lambda o: o.mom126 > 0),
    "d13": ("13D binnen 90 Tagen", lambda o: o.d13.astype(bool)),
    "stake25": ("Bestand +25 %", lambda o: o.dpct >= 0.25),
    "ftd": ("Lieferausfälle ≥0,3 %", lambda o: o.ftd >= 0.003),
    "micro": ("Marktwert < 300 Mio. $", lambda o: o.cap < 300e6),
    "small": ("Marktwert ≥ 300 Mio. $", lambda o: o.cap >= 300e6),
}
EXCLUSIVE = {frozenset(("micro", "small")), frozenset(("drop30", "momup")), frozenset(("cluster2", "cluster3")),
             frozenset(("big", "mid")), frozenset(("insider", "ten"))}


def rules() -> list[tuple[str, ...]]:
    """Alle Einzelmerkmale und Paare (ohne Widersprüche/Teilmengen-Paare): endlicher, vorab bekannter Suchraum."""
    k = list(PREDICATES)
    return [(a,) for a in k] + [(a, b) for a, b in combinations(k, 2) if frozenset((a, b)) not in EXCLUSIVE]


def rule_id(rule: tuple[str, ...]) -> str:
    return "+".join(rule)


def describe(rule) -> str:
    return " und ".join(PREDICATES[p][0] for p in rule)


def select(o: pd.DataFrame, rule, h: int = H) -> pd.DataFrame:
    m = np.ones(len(o), bool)
    for p in rule:
        m &= PREDICATES[p][1](o).fillna(False).to_numpy(dtype=bool)
    return dedupe(o[m].sort_values("t"), h)


def costs(d: pd.DataFrame, position_eur: float | None = None) -> pd.Series:
    """Kosten hin und zurück aus config/params.yaml (wie das Papierdepot): 2 × (Ordergebühr/Position + Gebühren/FX + halbe
    Spanne; Spanne wie in der Entdeckungsstudie 1,0 % unter 300 Mio. $, sonst 0,5 %)."""
    c, pe = params()["costs"], position_eur or params()["order"]["position_eur"]
    spread = np.where(d.cap < 300e6, c["default_half_spread"], c["min_half_spread"])
    return pd.Series(2 * (c["fixed_fee_eur_per_order"] / pe + c["fx_and_fees"] + spread), index=d.index)


def net(d: pd.DataFrame) -> pd.Series:
    """Nettoüberrendite (nach Kosten), nur ausgereifte Fälle, ungekappt (Mittel unverzerrt)."""
    d = d[d.ex.notna()]
    return d.ex - costs(d)


def break_even(d: pd.DataFrame) -> float | None:
    """Positionsgröße in EUR, ab der die mittlere Überrendite die Kosten deckt (None = auch unendlich groß reicht nicht)."""
    d = d[d.ex.notna()]
    if d.empty:
        return None
    c = params()["costs"]
    room = d.ex.mean() / 2 - c["fx_and_fees"] - np.where(d.cap < 300e6, c["default_half_spread"],
                                                                         c["min_half_spread"]).mean()
    return float(c["fixed_fee_eur_per_order"] / room) if room > 0 else None


def evidence(o: pd.DataFrame, rs: list) -> pd.DataFrame:
    """Vorwissen je Regel: Historie 2010–2016 + Vorwärtsdaten ab ENGINE_START, empirisch-bayesianisch geschrumpft."""
    a, b = map(pd.Timestamp, PRIOR)
    use = o[((o.entry >= a) & (o.entry <= b)) | (o.filed >= pd.Timestamp(ENGINE_START))]
    rows = []
    for r in rs:
        d = select(use, r)
        x = net(d).to_numpy()
        rows.append((rule_id(r), len(x), d[d.ex.notna()].ex.mean() if len(x) else np.nan,
                     x.mean() if len(x) else np.nan, x.var(ddof=1) / len(x) if len(x) > 1 else np.nan, break_even(d)))
    ev = pd.DataFrame(rows, columns=["rule", "n", "gross", "mean", "se2", "break_even_eur"]).set_index("rule")
    ok = ev[ev.n >= MIN_PRIOR_N]
    mu0 = ok["mean"].mean() if len(ok) else 0.0
    tau2 = max(0.0, ok["mean"].var() - ok.se2.mean()) if len(ok) > 2 else 0.0
    w = tau2 / (tau2 + ev.se2) if tau2 > 0 else 0.0
    ev["post"] = mu0 + w * (ev["mean"] - mu0)       # Rangfolge, kein Nachweis (Regeln überlappen stark)
    ev.loc[ev.n < MIN_PRIOR_N, "post"] = np.nan
    return ev.sort_values("post", ascending=False)


def load_registry(path: Path = None) -> list[dict]:
    p = path or REGISTRY
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


def state(reg: list[dict]) -> dict[str, dict]:
    """Register (append-only) -> aktueller Stand je Regel."""
    out = {}
    for e in reg:
        if e["event"] == "registriert":
            out[e["rule"]] = dict(e, status="aktiv")
        elif e["rule"] in out:
            out[e["rule"]]["status"] = e["event"]
    return out


def seal(rule: str, day: str) -> str:
    return hashlib.sha256(f"{rule}|{day}|v{VERSION}".encode()).hexdigest()


def e_process(x: np.ndarray, t_in: np.ndarray, t_out: np.ndarray, mu0: float, var0: float = 0.25) -> float:
    """Wettvermögen gegen H0: Mittel <= 0, Fälle in Einstiegsreihenfolge. Der Einsatz für Fall i nutzt nur Fälle, die vor
    dessen Einstieg schon abgeschlossen waren (Ausstieg < Einstieg), plus Vorwissen -> vorhersehbar. Werte als x/SCALE in
    [−1, 1], 0 <= λ <= 0,5 -> Faktor >= 0,5. Bei unabhängigen Fällen unter H0 ein Super-Martingal: P(sup E >= 1/α) <= α."""
    o = np.argsort(t_in, kind="stable")
    x, t_in, t_out = np.clip(np.asarray(x, float)[o] / SCALE, -1, 1), np.asarray(t_in)[o], np.asarray(t_out)[o]
    m0, v0 = mu0 / SCALE, var0 / SCALE ** 2
    w = 1.0
    for i in range(len(x)):
        past = x[t_out < t_in[i]]
        m, v = (m0 + past.sum()) / (1 + len(past)), (v0 + (past ** 2).sum()) / (1 + len(past))   # Vorwissen = ein Fall
        lam = min(max(m / (v + m * m), 0.0), LAMBDA_MAX) if v + m * m > 0 else 0.0
        w *= 1 + lam * x[i]
    return float(w)


def e_bh(e: dict[str, float], m: int, alpha: float = ALPHA) -> set[str]:
    """e-BH (Wang & Ramdas): gültig bei beliebiger Abhängigkeit der e-Werte; m = Zahl aller möglichen Regeln (fest)."""
    ks = sorted(e, key=e.get, reverse=True)
    k = max([i + 1 for i, r in enumerate(ks) if e[r] >= m / (alpha * (i + 1))], default=0)
    return set(ks[:k])


def forward(o: pd.DataFrame, rule: str, registered: str) -> pd.DataFrame:
    """Nur Käufe, die NACH dem Registrierungstag gemeldet wurden."""
    return select(o[o.filed > pd.Timestamp(registered)], tuple(rule.split("+")))


def step(o: pd.DataFrame, reg: list[dict], today: str) -> tuple[list[dict], dict]:
    """Ein Lauf: prüfen, verwerfen/bestätigen, Vorwissen aktualisieren, freie Plätze neu registrieren."""
    st, new, rs = state(reg), [], rules()
    ev = evidence(o, rs)
    res = {}
    for rid, s in st.items():
        d = forward(o, rid, s["registered"]); d = d[d.ex.notna()]; x = net(d).to_numpy()
        mo = (d.entry.dt.year * 12 + d.entry.dt.month).to_numpy()
        p = boot(x, mo)[0] if len(x) >= MIN_CONFIRM_N else np.nan
        e = e_process(x, d.t.to_numpy(), d.t.to_numpy() + H, s["prior_post"])
        res[rid] = {"n": len(x), "mean": float(x.mean()) if len(x) else None, "e": e,
                    "p_boot": None if p != p else float(p), "status": s["status"]}
    active = [r for r, s in st.items() if s["status"] == "aktiv"]
    m_tests = len(rs)
    rej = e_bh({r: res[r]["e"] for r in active}, m_tests)
    for r in active:
        v = res[r]
        if r in rej and v["n"] >= MIN_CONFIRM_N and v["mean"] > 0 and v["p_boot"] is not None \
                and v["p_boot"] < ALPHA:                 # Robustheit; die Mehrfachtest-Kontrolle leistet e-BH
            new.append({"event": "bestätigt", "rule": r, "date": today, "n": v["n"], "e": v["e"], "p_boot": v["p_boot"]})
        elif v["n"] >= FUTILE_N and v["mean"] <= 0:
            new.append({"event": "verworfen", "rule": r, "date": today, "n": v["n"], "mean": v["mean"]})
    for e in new:
        res[e["rule"]]["status"] = e["event"]
    free = MAX_ACTIVE - sum(1 for r in active if res[r]["status"] == "aktiv")
    month = sum(1 for e in reg if e["event"] == "registriert" and e["registered"][:7] == today[:7])
    cand = [(r, row) for r, row in ev.iterrows() if r not in st and row.post == row.post and row.post > 0 and row["mean"] > 0]
    for r, row in cand[:max(0, min(free, MAX_NEW - month))]:                # höchstens MAX_NEW je Kalendermonat
        new.append({"event": "registriert", "rule": r, "registered": today, "prior_n": int(row.n),
                    "prior_post": float(row.post), "sha256": seal(r, today), "version": VERSION})
    top = ev.head(15).reset_index().astype(object)
    return new, {"results": res, "evidence": top.where(top.notna(), None).to_dict("records"), "m": m_tests}


def report(reg: list[dict], out: dict, today: str, info: dict) -> str:
    st = state(reg)
    L = [f"# Lern-Engine (Stand {today})", "",
         "Nur vorwärts gültig: Für jede Regel zählen ausschließlich Insiderkäufe, die nach ihrer Registrierung gemeldet wurden.",
         f"Bestätigung: e-BH (α = {ALPHA}) über alle {out['m']} möglichen Regeln **und** Block-Bootstrap (p < {ALPHA}); "
         "kein Handel, keine Freigabe – Vorschlag an den Eigentümer.", "",
         f"Daten: Käufe im Universum {info.get('käufe')}, Kurse bis {info.get('bis')}, Meldungen bis {info.get('form4_bis')}.", "",
         "| Regel | Status | registriert | Vorwissen netto | n vorwärts | Ø netto vorwärts | e-Wert | Bootstrap-p |",
         "|---|---|---|---|---|---|---|---|"]
    fmt = lambda v, f: "–" if v is None or v != v else format(v, f)
    for r, s in sorted(st.items(), key=lambda kv: kv[1]["registered"]):
        v = out["results"].get(r, {"n": 0, "mean": None, "e": 1.0, "p_boot": None, "status": s["status"]})
        L.append(f"| {describe(r.split('+'))} | {v['status']} | {s['registered']} | {fmt(s['prior_post'], '+.1%')} | {v['n']} | "
                 f"{fmt(v['mean'], '+.1%')} | {fmt(v['e'], '.2f')} | {fmt(v['p_boot'], '.3f')} |")
    L += ["", "## Rangfolge des Vorwissens (beste 15)", "",
          "| Regel | n | Ø brutto | Ø netto | geschrumpft | lohnt ab Position |", "|---|---|---|---|---|---|"]
    for e in out["evidence"]:
        be = e.get("break_even_eur")
        L.append(f"| {describe(e['rule'].split('+'))} | {e['n']} | {fmt(e.get('gross'), '+.1%')} | {fmt(e['mean'], '+.1%')} | "
                 f"{fmt(e['post'], '+.1%')} | {'nie' if be is None or be != be else f'{be:,.0f} €'.replace(',', '.')} |")
    L += ["", "Grenzen: Überlappende Haltedauern verschiedener Fälle sind nicht unabhängig; deshalb zusätzlich Bootstrap über",
          "Einstiegsmonate. Das Vorwissen ist eine Rangfolge der besten von 131 Regeln, also durch Auswahl geschönt, kein Nachweis.",
          f"Kosten aus config/params.yaml: Position {params()['order']['position_eur']:.0f} €, hin und zurück "
          f"{costs(pd.DataFrame({'cap': [1e8]})).iloc[0]:.1%} unter 300 Mio. $, sonst {costs(pd.DataFrame({'cap': [1e9]})).iloc[0]:.1%}."]
    return "\n".join(L) + "\n"


def main(data: str = "data/discovery", today: str | None = None):
    today = today or date.today().isoformat()
    rd = lambda n: pd.read_parquet(Path(data) / f"{n}.parquet")
    f4, f13 = rd("form4"), rd("f13d"); P = Panel(rd("ftd"), f4, rd("shares")).benchmark()
    o = attach(context(purchases(f4), f13), P); o = o[(o.px / o.px0).between(0.5, 2)]
    reg = load_registry()
    new, out = step(o, reg, today)
    reg += new
    if new:
        REGISTRY.parent.mkdir(parents=True, exist_ok=True)
        with open(REGISTRY, "a", encoding="utf-8") as f:            # append-only: nichts wird überschrieben
            for e in new:
                f.write(json.dumps(e, ensure_ascii=False) + "\n")
    info = {"käufe": len(o), "bis": str(P.days[-1])[:10], "form4_bis": str(f4.filed.max())[:10]}
    md = report(reg, out, today, info)
    atomic_write_text(REPORTS / "engine.md", md)
    atomic_write_text(REPORTS / "engine.json", json.dumps({"date": today, "info": info, **out}, ensure_ascii=False,
                                                          indent=1, default=str))
    print(md)
    return new, out


if __name__ == "__main__":
    main(*sys.argv[1:])
