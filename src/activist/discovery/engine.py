"""Lernende Alpha-Suche, nur vorwärts gültig (docs/ENGINE.md).

Kreislauf je Lauf:
1. Merkmale aller Insiderkäufe (Bausteine der Entdeckungsstudie: purchases -> context -> attach) und Überrendite für jede
   Haltedauer in HORIZONS (126 und 252 Handelstage). Die Kosten fallen je Trade an, die Überrendite wächst mit der Zeit:
   Haltedauer ist deshalb Teil jeder Regel, und die Engine sucht selbst, wo der Vorteil die Kosten überholt.
2. Suche: Regelsprache aus Merkmalen mit Schwellen (31 Bausteine). Grundraum = Einzelbausteine und Paare; dazu verfeinert die
   Engine ihre derzeit besten Regeln um einen weiteren Baustein (Strahlsuche). Der Suchraum wächst also mit dem Gelernten.
3. Vorwissen je Regel aus 2010–2016 (bereits verbraucht) plus allen Fällen ab ENGINE_START, empirisch-bayesianisch geschrumpft
   und mit dem Kalibrierfaktor κ korrigiert. Fälle mit Einstieg 2017 bis ENGINE_START werden nie ausgewertet (verbraucht bzw.
   reserviert); diese Jahre liefern nur Merkmale der Vergangenheit (z. B. Kaufpause) für spätere Fälle.
4. Register (Erkunden): registriert wird optimistisch – Vorwissen + EXPLORE_Z Standardabweichungen > 0 (UCB) –, damit die
   Engine unsichere, aber aussichtsreiche Regeln überhaupt testet; Varianten derselben Idee (mehr als MAX_OVERLAP der Käufe
   der kleineren Regel stecken in einer aktiven) nicht doppelt – die Plätze gehen an verschiedene Ideen. Die besten noch nicht registrierten Regeln werden mit Datum, Prüfsumme und eigener e-Schwelle eingetragen, BEVOR
   ein Fall für sie zählt. Online-Testen: Regel Nr. j bekommt den Fehleranteil α·γ_j mit Σγ_j <= 1 (γ_j = 1/(j(j+1))); damit
   ist die Wahrscheinlichkeit irgendeiner falschen Bestätigung über unbegrenzt viele Regeln höchstens α (exakt bei
   unabhängigen Fällen, bei Korrelation näherungsweise über die Dämpfung in 5.).
   Die besten Ideen
   bekommen das größte Budget – eine bessere Rangfolge zahlt sich direkt aus.
5. Prüfung: je Regel nur Käufe nach ihrem Registrierungstag. e-Prozess (Wettvermögen) je Fall, gedämpft mit dem
   Designeffekt D (Block-Bootstrap-Varianz des Mittels / naive Varianz, >= 1): maßgeblich ist e^(1/D). Gleichzeitige Fälle
   teilen Marktschocks; ohne Dämpfung wäre die Fehlerrate dann bis zu viermal zu hoch (Simulation in docs/ENGINE.md), mit
   Dämpfung lag sie in allen geprüften Szenarien unter dem Nennwert. Dazu Block-Bootstrap p < α.
6. Selbstkalibrierung: κ = wie stark sich das Vorwissen registrierter Regeln vorwärts bewahrheitet (0 … 1). Überschätzt die
   Engine sich, sinkt κ und sie registriert vorsichtiger; bei κ = 0 hört sie auf, Budget zu verbrauchen.
Kein Handel, keine Freigabe: bestätigte Regeln sind Vorschläge an den Eigentümer (PROTOCOL.md, Vorwärtstest)."""
from __future__ import annotations
import hashlib, json, re, sys
from datetime import date
from itertools import combinations
from pathlib import Path
import numpy as np
import pandas as pd
from ..common import JOURNAL, REPORTS, atomic_write_text, params
from .panel import H, Panel
from .study import attach, boot, context, dedupe, purchases

VERSION = 3
ENGINE_START = "2026-12-22"                     # Fälle ab hier sind Vorwärtsdaten (nach Festlegung dieses Moduls)
PRIOR = ("2010-01-01", "2016-12-31")             # einzig zulässige Historie für das Vorwissen
REGISTRY = JOURNAL / "engine_registry.jsonl"
ALPHA, MAX_ACTIVE, MAX_NEW, MIN_PRIOR_N, MIN_CONFIRM_N, FUTILE_N = 0.05, 10, 3, 100, 50, 100
BEAM, MAX_LEN, MIN_CAL_N, MIN_CAL_RULES, MAX_AGE_DAYS = 10, 3, 30, 3, 1826   # aktive Regel läuft höchstens 5 Jahre
LAMBDA_MAX = 0.5
HORIZONS = (H, 252)                              # Haltedauern in Handelstagen; H = 126 ist Vorgabe (Regel ohne h-Baustein)
HTOK = {f"h{h}": h for h in HORIZONS if h != H}  # Baustein für abweichende Haltedauer, zählt nicht zur Regellänge
EXPLORE_Z, MAX_OVERLAP = 1.0, 0.5                # Optimismus bei Unsicherheit; höchstens 50 % der kleineren Regel geteilt
SCALE = 4.5          # |Nettoüberrendite| <= 4,1 (Rendite gekappt bei +300 %, Vergleich zwischen −100 % und +300 %) -> x/SCALE in [−1, 1]

BOOL = {                                         # Bausteine ohne Schwelle; nur Information bis zur Meldung
    "insider": ("Organmitglied", lambda o: o.insider),
    "cfo": ("Finanzvorstand", lambda o: o.cfo),
    "ceo": ("Vorstandschef", lambda o: o.ceo),
    "ten": ("10-%-Aktionär ohne Organfunktion", lambda o: o.ten & ~o.insider),
    "rare": ("erster Insiderkauf seit 730 Tagen", lambda o: ~(o.gap < 730) & ((o.filed - o["first"]).dt.days >= 730)),
    "momup": ("Kurs gestiegen in 126 Tagen", lambda o: o.mom126 > 0),
    "d13": ("13D binnen 90 Tagen", lambda o: o.d13.astype(bool)),
}
NUM = {                                          # Familie: (Spalte, [(Operator, Schwellen)], Beschreibung)
    "n30": (lambda o: o.n30, [(">=", (2, 3, 4, 5))], lambda op, v: f"≥{v:g} Insider in 30 Tagen"),
    "valk": (lambda o: o.val / 1e3, [(">=", (25, 50, 100, 250, 500))], lambda op, v: f"Kauf ≥{v * 1e3:,.0f} $".replace(",", ".")),
    "mom": (lambda o: o.mom126, [("<=", (-0.2, -0.3, -0.5))], lambda op, v: f"Kurs {v:+.0%} oder schlechter in 126 Tagen"),
    "dpct": (lambda o: o.dpct, [(">=", (0.1, 0.25, 0.5, 1))], lambda op, v: f"Bestand +{v:.0%} oder mehr"),
    "capM": (lambda o: o.cap / 1e6, [("<", (150, 300, 600)), (">=", (300, 600))],
             lambda op, v: f"Marktwert {'<' if op == '<' else '≥'} {v:g} Mio. $"),
    "ftd": (lambda o: o.ftd, [(">=", (0.001, 0.003, 0.01))], lambda op, v: f"Lieferausfälle ≥{v:.1%}"),
}
CONFLICT = {frozenset(("momup", "mom")), frozenset(("insider", "ten"))}
_TOK = re.compile(r"^([A-Za-z0-9]+?)(>=|<=|<)(-?[0-9.]+)$")
TOKENS = list(BOOL) + [f"{f}{op}{v:g}" for f, (_, grid, _) in NUM.items() for op, vs in grid for v in vs]
_ORDER = {t: i for i, t in enumerate(TOKENS + list(HTOK))}


def horizon(rule) -> int:
    return next((HTOK[t] for t in rule if t in HTOK), H)


def excol(h: int) -> str:
    return "ex" if h == H else f"ex_{h}"


def _parse(tok: str):
    if tok in HTOK:
        return "h", (f"{HTOK[tok]} Handelstage halten", lambda o: pd.Series(True, index=o.index))
    if tok in BOOL:
        return tok, BOOL[tok]
    m = _TOK.match(tok)
    if not m or m.group(1) not in NUM:
        raise ValueError(f"unbekannter Baustein: {tok}")
    f, op, v = m.group(1), m.group(2), float(m.group(3))
    col, _, desc = NUM[f]
    test = {">=": lambda s: s >= v, "<=": lambda s: s <= v, "<": lambda s: s < v}[op]
    return f, (desc(op, v), lambda o: test(col(o)))


def family(tok: str) -> str:
    return _parse(tok)[0]


def valid(rule) -> bool:
    fams = [family(t) for t in rule]
    return sum(t not in HTOK for t in rule) <= MAX_LEN and len(set(fams)) == len(fams) and not any(
        frozenset(p) in CONFLICT for p in combinations(fams, 2))


def canon(rule) -> tuple[str, ...]:
    return tuple(sorted(set(rule), key=_ORDER.get))


def base_rules() -> list[tuple[str, ...]]:
    """Grundraum: alle Einzelbausteine und gültigen Paare, je mit jeder Haltedauer (vorab bekannt)."""
    cond = [(t,) for t in TOKENS] + [p for p in combinations(TOKENS, 2) if valid(p)]
    return cond + [r + (t,) for t in HTOK for r in cond]


def expand(top: list[tuple[str, ...]]) -> list[tuple[str, ...]]:
    """Strahlsuche: jede der besten Regeln um einen weiteren gültigen Baustein verfeinern."""
    out = {canon(r + (t,)) for r in top if sum(x not in HTOK for x in r) < MAX_LEN for t in TOKENS if t not in r}
    return sorted((r for r in out if valid(r)), key=lambda r: [_ORDER[t] for t in r])


def rule_id(rule) -> str:
    return "+".join(rule)


def split(rid: str) -> tuple[str, ...]:
    return tuple(rid.split("+"))


def describe(rule) -> str:
    cond = " und ".join(_parse(t)[1][0] for t in rule if t not in HTOK) or "alle Käufe"
    return f"{cond} ({horizon(rule)} Tage)"


def mask(o: pd.DataFrame, rule) -> np.ndarray:
    """Alle Käufe, die die Bedingungen der Regel erfüllen (vor dem Entdoppeln)."""
    m = np.ones(len(o), bool)
    for t in rule:
        m &= _parse(t)[1][1](o).fillna(False).to_numpy(dtype=bool)
    return m


def select(o: pd.DataFrame, rule, h: int | None = None) -> pd.DataFrame:
    """Fälle der Regel; je Emittent höchstens ein Fall pro Haltedauer (Vorgabe: Haltedauer der Regel)."""
    return dedupe(o[mask(o, rule)].sort_values("t"), horizon(rule) if h is None else h)


def costs(d: pd.DataFrame, position_eur: float | None = None) -> pd.Series:
    """Kosten hin und zurück aus config/params.yaml (wie das Papierdepot): 2 × (Ordergebühr/Position + Gebühren/FX + halbe
    Spanne; Spanne wie in der Entdeckungsstudie 1,0 % unter 300 Mio. $, sonst 0,5 %)."""
    c, pe = params()["costs"], position_eur or params()["order"]["position_eur"]
    spread = np.where(d.cap < 300e6, c["default_half_spread"], c["min_half_spread"])
    return pd.Series(2 * (c["fixed_fee_eur_per_order"] / pe + c["fx_and_fees"] + spread), index=d.index)


def net(d: pd.DataFrame, h: int = H) -> pd.Series:
    """Nettoüberrendite (nach Kosten) bei Haltedauer h, nur ausgereifte Fälle, ungekappt (Mittel unverzerrt)."""
    d = d[d[excol(h)].notna()]
    return d[excol(h)] - costs(d)


def break_even(d: pd.DataFrame, h: int = H) -> float | None:
    """Positionsgröße in EUR, ab der die mittlere Überrendite die Kosten deckt (None = auch unendlich groß reicht nicht)."""
    d = d[d[excol(h)].notna()]
    if d.empty:
        return None
    c = params()["costs"]
    room = d[excol(h)].mean() / 2 - c["fx_and_fees"] - np.where(d.cap < 300e6, c["default_half_spread"], c["min_half_spread"]).mean()
    return float(c["fixed_fee_eur_per_order"] / room) if room > 0 else None


def _usable(o: pd.DataFrame) -> pd.DataFrame:
    a, b = map(pd.Timestamp, PRIOR)
    return o[((o.entry >= a) & (o.entry <= b)) | (o.filed >= pd.Timestamp(ENGINE_START))]


def evidence(o: pd.DataFrame, rs: list, kappa: float = 1.0, pool: set | None = None) -> pd.DataFrame:
    """Vorwissen je Regel aus zwei Quellen:
    - Historie 2010–2016: Mittel empirisch-bayesianisch geschrumpft (post_raw; Ziel und Stärke nur aus dem Grundraum `pool`,
      nicht aus Verfeinerungen der Sieger). Ihr traut die Engine nur zum Anteil κ (Übertragbarkeit, selbst gelernt).
    - Vorwärtsfälle ab ENGINE_START: frisch, ohne Abschlag.
    post = (n_hist·κ·post_raw + n_vorwärts·Mittel_vorwärts) / (n_hist + n_vorwärts). Bei κ = 0 zählen nur noch Vorwärtsdaten –
    die Engine verstummt nicht, sondern lernt aus der Gegenwart weiter. gross/mean/break_even über beide Quellen (Bericht)."""
    a, b = map(pd.Timestamp, PRIOR)
    hist_m, rows = (o.entry >= a) & (o.entry <= b), []
    use, fwd_m = o[hist_m | (o.filed >= pd.Timestamp(ENGINE_START))], o.filed >= pd.Timestamp(ENGINE_START)
    for r in rs:
        h = horizon(r); col = excol(h)
        if col not in use:
            continue
        d = select(use, r); d = d[d[col].notna()]; x = net(d, h)
        xh, xf = x[hist_m.reindex(d.index).to_numpy()].to_numpy(), x[fwd_m.reindex(d.index).to_numpy()].to_numpy()
        rows.append((rule_id(r), h, len(x), d[col].mean() if len(x) else np.nan, x.mean() if len(x) else np.nan,
                     len(xh), xh.mean() if len(xh) else np.nan, xh.var(ddof=1) / len(xh) if len(xh) > 1 else np.nan,
                     len(xf), xf.mean() if len(xf) else np.nan, xf.var(ddof=1) / len(xf) if len(xf) > 1 else np.nan,
                     break_even(d, h)))
    ev = pd.DataFrame(rows, columns=["rule", "h", "n", "gross", "mean", "n_hist", "mean_hist", "se2", "n_fwd", "mean_fwd",
                                     "se2_fwd", "break_even_eur"]).drop_duplicates("rule").set_index("rule")
    ev["post_raw"] = np.nan; ev["var_raw"] = np.nan
    for h, g in ev.groupby("h"):                        # Schrumpfung je Haltedauer: andere Haltedauer, anderes Niveau
        ok = g[(g.n_hist >= MIN_PRIOR_N) & (g.index.isin(pool) if pool is not None else True)]
        mu0 = ok.mean_hist.mean() if len(ok) else 0.0
        tau2 = max(0.0, ok.mean_hist.var() - ok.se2.mean()) if len(ok) > 2 else 0.0
        w = tau2 / (tau2 + g.se2) if tau2 > 0 else 0.0
        ev.loc[g.index, "post_raw"] = mu0 + w * (g.mean_hist - mu0)   # Rangfolge, kein Nachweis (Regeln überlappen stark)
        ev.loc[g.index, "var_raw"] = w * g.se2                         # Unsicherheit nach Schrumpfung
    ev.loc[ev.n_hist < MIN_PRIOR_N, "post_raw"] = np.nan
    nh = ev.n_hist.where(ev.post_raw.notna(), 0)
    num = nh * kappa * ev.post_raw.fillna(0) + ev.n_fwd * ev.mean_fwd.fillna(0)
    a, b = nh / (nh + ev.n_fwd), ev.n_fwd / (nh + ev.n_fwd)
    ev["post"] = (num / (nh + ev.n_fwd)).where(ev.n >= MIN_PRIOR_N)
    sd = np.sqrt((a * kappa) ** 2 * ev.var_raw.fillna(0) + b ** 2 * ev.se2_fwd.fillna(0))
    ev["ucb"] = ev.post + EXPLORE_Z * sd                               # optimistisch: so gut könnte die Regel plausibel sein
    ev["score"] = ev.ucb.where(ev.ucb <= 0, ev.ucb * np.sqrt(ev.n))   # erwartete Evidenz ~ Vorteil·√n (nur bei Vorteil > 0)
    ev["per_year"] = ev["mean"] * 252 / ev.h                          # zum Vergleich der Haltedauern (Kapitalbindung)
    return ev.sort_values(["score", "mean"], ascending=False)         # enge Zufallstreffer verlieren gegen breite Effekte


def search(o: pd.DataFrame, kappa: float = 1.0) -> pd.DataFrame:
    """Grundraum bewerten, die besten BEAM Regeln verfeinern, alles gemeinsam neu bewerten."""
    base = base_rules(); pool = {rule_id(r) for r in base}
    top = [split(r) for r in evidence(o, base, kappa, pool).dropna(subset=["score"]).head(BEAM).index]
    return evidence(o, base + expand(top), kappa, pool)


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


def seal(rule: str, day: str, index: int = 0, e_threshold: float = 0.0, prior_post: float = 0.0, prior_raw: float | None = None,
         kappa: float | None = None) -> str:
    """Prüfsumme über alles, was Prüfung und Kalibrierung festlegt (Regel, Tag, Nummer, Schwelle, Vorwissen, κ, Fassung).
    Ohne Schlüssel: erkennt versehentliche Änderungen, nicht absichtliche (dafür ist die Git-Historie da)."""
    extra = "" if prior_raw is None else f"|{prior_raw:.6g}|{kappa:.6g}"
    return hashlib.sha256(f"{rule}|{day}|{index}|{e_threshold:.6g}|{prior_post:.6g}{extra}|v{VERSION}".encode()).hexdigest()


def verify(reg: list[dict]) -> None:
    """Register darf nur angehängt werden: Prüfsummen stimmen, Registrierungstage nicht rückwärts, Nummern fortlaufend."""
    last, j = "", 0
    for e in reg:
        if e["event"] != "registriert":
            continue
        j += 1
        if e["index"] != j or e["registered"] < last or e["sha256"] != seal(
                e["rule"], e["registered"], e["index"], e["e_threshold"], e["prior_post"], e.get("prior_raw"), e.get("kappa")):
            raise ValueError(f"Register verletzt bei {e['rule']} ({e['registered']})")
        last = e["registered"]


def gamma(j: int) -> float:
    """Anteil des Fehlerbudgets für die j-te registrierte Regel (j >= 1); Σ γ_j = 1."""
    return 1.0 / (j * (j + 1))


def threshold(j: int, alpha: float = ALPHA) -> float:
    """e-Schwelle der j-ten Regel: Ville je Regel + Σ α·γ_j <= α -> P(irgendeine falsche Bestätigung) <= α."""
    return 1.0 / (alpha * gamma(j))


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


def design_effect(x: np.ndarray, month: np.ndarray) -> tuple[float, float]:
    """(D, Bootstrap-p): D = (Block-Bootstrap-Standardfehler / naiver Standardfehler)², mindestens 1; NaN bei zu wenig Daten."""
    if len(x) < 2:
        return np.nan, np.nan
    p, (a, b) = boot(x, month)
    if p != p:
        return np.nan, np.nan
    naive = x.var(ddof=1) / len(x)
    return (max(1.0, ((b - a) / 3.29) ** 2 / naive) if naive > 0 else np.nan), float(p)


def forward(o: pd.DataFrame, rule: str, registered: str) -> pd.DataFrame:
    """Nur Käufe, die NACH dem Registrierungstag gemeldet wurden."""
    return select(o[o.filed > pd.Timestamp(registered)], split(rule))


def excess_at(o: pd.DataFrame, P: Panel, h: int) -> np.ndarray:
    """Überrendite bei Haltedauer h für bereits verknüpfte Käufe (Spalten t, j, cap, mom126), gleiche Vergleichsgruppe wie
    attach (Marktwert- × Kursverlauf-Drittel der Woche). Setzt P auf die Haltedauer h."""
    P.h = h; P.fwd = P._forward(); P.benchmark()
    weeks, out = np.array(sorted(P.bench)), np.full(len(o), np.nan)
    if not len(weeks):
        return out
    for k, (t, j, cap, mom) in enumerate(zip(o.t.to_numpy(), o.j.to_numpy(), o.cap.to_numpy(), o.mom126.to_numpy())):
        if t >= len(P.fwd) or not np.isfinite(mom):
            continue
        wk = weeks[np.argmin(np.abs(weeks - t))]
        if abs(wk - t) <= 5:
            qs, qm, mu, _ = P.bench[wk]
            out[k] = P.fwd[t, j] - mu[np.searchsorted(qs, cap) * 3 + np.searchsorted(qm, mom)]
    return out


def calibrate(st: dict, res: dict) -> tuple[float, list]:
    """κ = Steigung (durch 0) des vorwärts beobachteten Mittels auf das ungekürzte Vorwissen bei Registrierung, in [0, 1].
    Erst ab MIN_CAL_RULES Regeln mit je >= MIN_CAL_N Vorwärtsfällen; vorher κ = 1."""
    pairs = [(s["prior_raw"], res[r]["mean"]) for r, s in st.items()        # ungekürztes Vorwissen: keine Doppelkorrektur
             if r in res and res[r]["n"] >= MIN_CAL_N and res[r]["mean"] is not None and s.get("prior_raw", 0) > 0]
    if len(pairs) < MIN_CAL_RULES:
        return 1.0, pairs
    x, y = np.array(pairs).T
    return float(np.clip((x * y).sum() / (x * x).sum(), 0.0, 1.0)), pairs


def step(o: pd.DataFrame, reg: list[dict], today: str) -> tuple[list[dict], dict]:
    """Ein Lauf: prüfen, bestätigen/verwerfen, selbst kalibrieren, suchen, freie Plätze registrieren."""
    verify(reg)
    last_reg = max((e["registered"] for e in reg if e["event"] == "registriert"), default="")
    if today < last_reg:
        raise ValueError(f"Lauftag {today} liegt vor der letzten Registrierung {last_reg}")
    st, new, res = state(reg), [], {}
    last_t = int(o.t.max()) if len(o) else 0
    for rid, s in st.items():
        h = horizon(split(rid)); col = excol(h)
        d = forward(o, rid, s["registered"])
        missing = int((d[col].isna() & (d.t + h + 15 < last_t)).sum())  # ausgereift, aber ohne Rendite (sichtbar machen)
        d = d[d[col].notna()]; x = net(d, h).to_numpy()
        mo = (d.entry.dt.year * 12 + d.entry.dt.month).to_numpy()
        D, p = design_effect(x, mo) if len(x) >= MIN_CONFIRM_N else (np.nan, np.nan)
        e = e_process(x, d.t.to_numpy(), d.t.to_numpy() + h, s["prior_post"])
        early = None
        if h != H:                                                     # Zwischenstand nach H Tagen (brutto) für frühes Verwerfen
            d_all = forward(o, rid, s["registered"]); d_all = d_all[d_all.ex.notna()]
            ge = d_all.ex.to_numpy()
            early = (len(ge), float(ge.mean()) if len(ge) else None,
                     float(ge.mean() + EXPLORE_Z * ge.std(ddof=1) / np.sqrt(len(ge))) if len(ge) > 1 else None)
        se = x.std(ddof=1) / np.sqrt(len(x)) * (np.sqrt(D) if D == D else 1.0) if len(x) > 1 else np.nan
        res[rid] = {"n": len(x), "mean": float(x.mean()) if len(x) else None, "e_raw": e, "interim": early,
                    "ucb": None if se != se else float(x.mean() + EXPLORE_Z * se),
                    "deff": None if D != D else float(D), "e": e ** (1 / D) if D == D else 1.0, "missing": missing,
                    "p_boot": None if p != p else float(p), "status": s["status"], "threshold": s["e_threshold"]}
    for r, s in st.items():
        v = res[r]
        if s["status"] != "aktiv":
            continue
        if v["e"] >= s["e_threshold"] and v["n"] >= MIN_CONFIRM_N and v["mean"] > 0 and v["p_boot"] is not None \
                and v["p_boot"] < ALPHA:                     # Robustheit; die Fehlerkontrolle leistet die e-Schwelle
            new.append({"event": "bestätigt", "rule": r, "date": today, "n": v["n"], "e": v["e"], "p_boot": v["p_boot"]})
        elif v["n"] >= FUTILE_N and v["ucb"] is not None and v["ucb"] <= 0:   # selbst optimistisch kein Vorteil (symmetrisch
            new.append({"event": "verworfen", "rule": r, "date": today, "n": v["n"], "mean": v["mean"], "ucb": v["ucb"]})   # zur Registrierung)
        elif v.get("interim") and v["interim"][0] >= FUTILE_N and v["interim"][2] is not None and v["interim"][2] <= 0:
            new.append({"event": "verworfen", "rule": r, "date": today, "n": v["interim"][0],    # nach halber Zeit brutto
                        "interim_gross": v["interim"][1]})                                    # selbst optimistisch nichts
        elif (date.fromisoformat(today) - date.fromisoformat(s["registered"])).days > MAX_AGE_DAYS:
            new.append({"event": "abgelaufen", "rule": r, "date": today, "n": v["n"], "e": v["e"]})   # Platz nicht ewig belegen
    for e in new:
        res[e["rule"]]["status"] = e["event"]
    kappa, pairs = calibrate(st, res)
    ev = search(o, kappa)
    active = sum(1 for v in res.values() if v["status"] == "aktiv")
    month = sum(1 for e in reg if e["event"] == "registriert" and e["registered"][:7] == today[:7])
    cand = [(r, row) for r, row in ev.iterrows() if r not in st and row.ucb == row.ucb and row.ucb > 0 and row["mean"] > 0]
    use = _usable(o)
    cases = lambda r: set(use.index[mask(use, split(r))])                  # Rohfälle: Entdoppeln wählt je Regel anders
    taken = [cases(r) for r, v in res.items() if v["status"] == "aktiv"]
    j, room = len(st), max(0, min(MAX_ACTIVE - active, MAX_NEW - month))   # höchstens MAX_NEW je Kalendermonat
    for r, row in cand:
        if room <= 0:
            break
        c = cases(r)
        if any(len(c & t) / max(1, min(len(c), len(t))) > MAX_OVERLAP for t in taken):   # Enthaltensein: Varianten einer Idee
            continue
        taken.append(c); room -= 1; j += 1
        post, thr = float(row.post), threshold(j)
        new.append({"event": "registriert", "rule": r, "registered": today, "index": j, "e_threshold": thr,
                    "prior_n": int(row.n), "prior_raw": float(row.post_raw) if row.post_raw == row.post_raw else 0.0, "prior_post": post, "kappa": kappa,
                    "sha256": seal(r, today, j, thr, post, float(row.post_raw) if row.post_raw == row.post_raw else 0.0, kappa), "version": VERSION})
    top = ev.head(15).reset_index().astype(object)
    return new, {"results": res, "evidence": top.where(top.notna(), None).to_dict("records"), "kappa": kappa,
                 "calibration_pairs": len(pairs), "searched": len(ev), "registered_total": j}


def report(reg: list[dict], out: dict, today: str, info: dict) -> str:
    st = state(reg)
    fmt = lambda v, f: "–" if v is None or v != v else format(v, f)
    L = [f"# Lern-Engine (Stand {today})", "",
         "Nur vorwärts gültig: Für jede Regel zählen ausschließlich Insiderkäufe, die nach ihrer Registrierung gemeldet wurden.",
         f"Online-Testen: Regel Nr. j braucht einen e-Wert ≥ 1/(α·γ_j), α = {ALPHA}, γ_j = 1/(j(j+1)) – falsche Bestätigung "
         f"insgesamt höchstens {ALPHA:.0%}, auch bei unbegrenzt vielen Regeln (exakt bei unabhängigen Fällen); der e-Wert wird mit "
         f"dem Designeffekt D gedämpft (e^(1/D)), weil gleichzeitige Fälle Marktschocks teilen; dazu Block-Bootstrap (p < {ALPHA}).",
         "Kein Handel, keine Freigabe – eine bestätigte Regel ist ein Vorschlag an den Eigentümer.", "",
         f"Daten: Käufe im Universum {info.get('käufe')}, Kurse bis {info.get('bis')}, Meldungen bis {info.get('form4_bis')}.",
         f"Suche: {out['searched']} Regeln bewertet (Grundraum + Verfeinerung der besten {BEAM}); "
         f"Selbstkalibrierung κ = {out['kappa']:.2f} "
         f"({'aus ' + str(out['calibration_pairs']) + ' Regeln' if out['calibration_pairs'] >= MIN_CAL_RULES else 'noch keine Vorwärtsdaten, Startwert'}).",
         "", "| Nr. | Regel | Status | registriert | Vorwissen netto | n vorwärts | ohne Rendite | Ø netto vorwärts | D | e-Wert gedämpft | e-Schwelle | Bootstrap-p |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r, s in sorted(st.items(), key=lambda kv: kv[1]["index"]):
        v = out["results"].get(r, {"n": 0, "mean": None, "e": 1.0, "p_boot": None, "status": s["status"]})
        L.append(f"| {s['index']} | {describe(split(r))} | {v['status']} | {s['registered']} | {fmt(s['prior_post'], '+.1%')} | "
                 f"{v['n']} | {v.get('missing', 0)} | {fmt(v['mean'], '+.1%')} | {fmt(v.get('deff'), '.1f')} | {fmt(v['e'], '.2f')} | {s['e_threshold']:,.0f} | {fmt(v['p_boot'], '.3f')} |")
    if not st:
        L.append("| – | keine Regel registriert: keine hat nach Kosten ein positives erwartetes Ergebnis | | | | | | | | | | |")
    L += ["", "## Rangfolge des Vorwissens (beste 15)", "",
          "| Regel | n | Ø brutto | Ø netto | netto je Jahr | Vorwissen | lohnt ab Position |", "|---|---|---|---|---|---|---|"]
    for e in out["evidence"]:
        be = e.get("break_even_eur")
        L.append(f"| {describe(split(e['rule']))} | {e['n']} | {fmt(e.get('gross'), '+.1%')} | {fmt(e['mean'], '+.1%')} | "
                 f"{fmt(e.get('per_year'), '+.1%')} | {fmt(e['post'], '+.1%')} | "
                 f"{'nie' if be is None or be != be else f'{be:,.0f} €'.replace(',', '.')} |")
    L += ["", "Grenzen: Überlappende Haltedauern verschiedener Fälle sind nicht unabhängig; deshalb zusätzlich Bootstrap über",
          "Einstiegsmonate. Das Vorwissen ist eine Rangfolge der besten Regeln eines großen Suchraums, also durch Auswahl geschönt;",
          "genau das misst und korrigiert κ, sobald Vorwärtsdaten vorliegen.",
          f"Kosten aus config/params.yaml: Position {params()['order']['position_eur']:.0f} €, hin und zurück "
          f"{costs(pd.DataFrame({'cap': [1e8]})).iloc[0]:.1%} unter 300 Mio. $, sonst {costs(pd.DataFrame({'cap': [1e9]})).iloc[0]:.1%}."]
    return "\n".join(L) + "\n"


def main(data: str = "data/discovery", today: str | None = None):
    today = today or date.today().isoformat()
    rd = lambda n: pd.read_parquet(Path(data) / f"{n}.parquet")
    f4, f13 = rd("form4"), rd("f13d"); P = Panel(rd("ftd"), f4, rd("shares")).benchmark()
    o = attach(context(purchases(f4), f13), P); o = o[(o.px / o.px0).between(0.5, 2)]
    for h in HORIZONS:
        if h != H:
            o[excol(h)] = excess_at(o, P, h)
    reg = load_registry()
    if today != date.today().isoformat() and data == "data/discovery":
        raise SystemExit("Nur der heutige Tag ist erlaubt (kein Rück- oder Vordatieren): Registrierungen gelten ab dem tatsächlichen Lauftag.")
    new, out = step(o, reg, today)
    reg += new
    if new:
        REGISTRY.parent.mkdir(parents=True, exist_ok=True)
        with open(REGISTRY, "a", encoding="utf-8") as f:            # append-only: nichts wird überschrieben
            for e in new:
                f.write(json.dumps(e, ensure_ascii=False) + "\n")
    info = {"käufe": len(o), "bis": str(P.days[-1])[:10], "form4_bis": str(f4.filed.max())[:10]}
    hist = REPORTS / "engine_history.jsonl"                             # Lernkurve: κ und Suchumfang je Lauf
    with open(hist, "a", encoding="utf-8") as f:
        f.write(json.dumps({"date": today, "kappa": out["kappa"], "calibration_pairs": out["calibration_pairs"],
                            "searched": out["searched"], "registered_total": out["registered_total"],
                            "best_post": out["evidence"][0]["post"] if out["evidence"] else None}) + "\n")
    md = report(reg, out, today, info)
    atomic_write_text(REPORTS / "engine.md", md)
    atomic_write_text(REPORTS / "engine.json", json.dumps({"date": today, "info": info, **out}, ensure_ascii=False,
                                                          indent=1, default=str))
    print(md)
    return new, out


if __name__ == "__main__":
    main(*sys.argv[1:])
