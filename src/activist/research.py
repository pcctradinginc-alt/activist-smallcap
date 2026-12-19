"""Forward-only US experiments. Separate ledgers, no mail or authority over the reviewed book."""
from collections import Counter
from datetime import date, timedelta
from functools import lru_cache
import json
import math
from statistics import mean

import pandas as pd

from .common import EventStore, JOURNAL, REPORTS, atomic_write_text, params
from .paper import portfolio as paper
from .paper.execution import cost_one_side
from .risk.rules import check_portfolio, portfolio_size_factor
from .sources import prices
from .sources.fx import eur_per_unit
from .study import dataset
from .study.alpha import bootstrap_p, holm, current_artifact

STATE = JOURNAL / "experiments.json"
DELAYS = {"delay5": 5, "delay10": 10, "delay20": 20}
NAMES = ("base", "quality", "sale", "board", "capital_return", "increase",
         *DELAYS, "reversal", "multiple")
START = "2026-12-20"
LABELS = dict(zip(NAMES, ("Basis", "Aktivistenbilanz", "Verkauf", "Verwaltungsrat",
    "Kapitalrückgabe", "Aufstockung", "Warten 5T", "Warten 10T", "Warten 20T",
    "Rücksetzer", "Mehrere Aktivisten")))


def fresh():
    cash = params()["study"]["econ_portfolio_eur"]
    return {"start": START, "last": None, "signals": {}, "updates": {},
            "books": {k: {"cash": cash, "start_value": cash, "peak_value": cash,
                          "positions": {}, "orders": {}, "closed": [], "ledger": [], "history": []}
                      for k in NAMES}}


def save(path, obj):
    atomic_write_text(path, json.dumps(obj, ensure_ascii=False, allow_nan=False, indent=1, default=str))


def pair(r):
    return tuple(str(r.get(k) or "").lstrip("0") for k in ("issuer_id", "filer_id"))


def discover(state, events, today):
    since = max(state["start"], str(date.fromisoformat(state["last"] or state["start"]) - timedelta(days=7)))
    df, _ = dataset.build(events, since=since, end=today, include_cofilers=True)
    for r in json.loads(df.to_json(orient="records")):
        key = r["event_id"]
        old = state["signals"].get(key)
        if old and old["eligible"]:
            continue
        r["eligible"] = bool(r["status"] == "qualifiziert" and r.get("ticker_check") == "prior_issuer_filing"
                             and r.get("price_check") is True and r.get("demand_evidence")
                             and r.get("demand") not in (None, "none") and r.get("signal_class") == "A")
        if not r["eligible"] and r["status"] == "qualifiziert":
            r["status"] = "Prüfung offen: Forderung, historischer Ticker oder Zweitkurs"
        if old:
            r["status_history"] = old.get("status_history",[])
            if old["status"] != r["status"]:
                r["status_history"].append([old["observed"],old["status"]])
        r.update(first_seen=old["first_seen"] if old else str(today), observed=str(today), decisions={})
        state["signals"][key] = r
    active = {pair(r) for r in state["signals"].values() if r["eligible"] and len(r["decisions"]) < len(NAMES)}
    cache = dataset._parsed_cache()
    for e in events:
        if e.get("form") not in dataset.AMEND or pair(e) not in active or e["published"][:10] < state["start"]:
            continue
        if e["event_id"] in state["updates"] or not e.get("url"):
            continue
        parsed = dataset._parse(e["url"], cache)
        if not parsed.get("error"):
            state["updates"][e["event_id"]] = {**{k:e.get(k) for k in ("issuer_id","filer_id","published")},
                "seen": str(today), "stake": parsed.get("percent_of_class"), "exit": parsed.get("is_exit")}


def peer(r, pool):
    """Match only already observed, non-selected stocks with similar size and liquidity."""
    matches = []
    for c in pool:
        if (not r.get("sector") or c.get("sector") != r["sector"] or c.get("ticker") == r["ticker"]
                or c.get("issuer_id") == r["issuer_id"] or c.get("eligible") or not c.get("ticker")
                or c.get("ticker_check") != "prior_issuer_filing" or c.get("price_check") is not True
                or not 0 <= (date.fromisoformat(r["observed"]) - date.fromisoformat(c["observed"])).days <= 90):
            continue
        if all((x.get(k) or 0) > 0 for x in (r,c) for k in ("mcap","adv")):
            gaps = [abs(math.log(r[k]/c[k])) for k in ("mcap","adv")]
            if max(gaps) <= math.log(3):
                matches.append((sum(gaps), c["ticker"]))
    return min(matches)[1] if matches else None


def triggers(r, state, today, path):
    day = str(today)
    prior = [x["net_excess"] for x in state["books"]["base"]["closed"]
             if x["exit_date"] < day and x["filer_id"] == r["filer_id"] and x["net_excess"] is not None]
    choices = {"base": True, "quality": len(prior) >= 3 and mean(prior) > 0,
               **{k:r["demand"] == k for k in ("sale","board","capital_return")}}
    moves = sorted((m for m in state["updates"].values() if pair(m) == pair(r)
                    and r["published"] < m["published"] and m["seen"] <= day), key=lambda m:m["published"])
    if any(m.get("exit") for m in moves) or r.get("exit_events"):
        return dict.fromkeys(NAMES, False)
    last = r.get("stake")
    for m in moves:
        if m["stake"] is not None and last is not None and m["stake"] > last:
            choices["increase"] = True
        last = m["stake"]
    issuer, filer = pair(r)
    if (today-date.fromisoformat(r["observed"])).days <= 30 and any(
            e["eligible"] and pair(e)[0] == issuer and pair(e)[1] not in ("",filer)
            and 0 <= (today-date.fromisoformat(e["observed"])).days <= 30
            and e.get("filer_name") != r.get("filer_name") for e in state["signals"].values()):
        choices["multiple"] = True
    after = path[path.index > pd.Timestamp(r["observed"])]
    for key, n in DELAYS.items():
        if len(after) >= n:
            choices[key] = len(after) == n
    before = path[path.index <= pd.Timestamp(r["observed"])]
    if not before.empty and len(after) and (after.close.iloc[:20] <= before.close.iloc[-1]*0.95).any():
        choices["reversal"] = True
    elif len(after) >= 20:
        choices["reversal"] = False
    return choices


def submit(book, r, today, p, rate):
    nav = paper.portfolio_value(book, today)
    amount = p["order"]["position_eur"] * portfolio_size_factor(1-nav/book["peak_value"])
    if not amount:
        return "Verlustbremse"
    fee = cost_one_side(r.get("half_spread"), p["costs"], "US", "buy", amount)
    held = list(book["orders"].values()) + list(book["positions"].values())
    free = book["cash"] - sum(o["position_eur"]*(1+o["buy_cost_est"]) for o in book["orders"].values())
    reason = check_portfolio(held, dict(r, position_eur=amount, buy_cost=fee), nav, free, regions_passed=0)
    if reason:
        return reason
    order = {k:r.get(k) for k in ("event_id","campaign_key","ticker","issuer_id","filer_id","filer_name",
             "published","activist","region","signal_class","half_spread","sector","peer","demand")}
    book["orders"][r["event_id"]] = dict(order, position_eur=amount, buy_cost_est=fee,
        position_eur_local=amount/rate, order_date=str(today), validated=False)
    return "Order"


def update(state, events, today, loader, fx):
    p = params()
    day = str(today)
    if state["last"] and day <= state["last"]:
        return
    for b in state["books"].values():
        paper.process_orders(b, today, p, loader, fx, ledger=b["ledger"])
        paper.process_exits(b, today, p, events, loader, fx, ledger=b["ledger"])
        nav = paper.portfolio_value(b, today)
        b["peak_value"] = max(nav,b["peak_value"])
        stale = sum((today-date.fromisoformat(x.get("last_date",x["entry_date"]))).days > 5
                    for x in b["positions"].values())
        b["history"].append(dict(date=day, value=None if stale else nav, stale=stale, cash=b["cash"]))
    rows = sorted(state["signals"].values(), key=lambda r:(r["observed"],r["event_id"]))
    for r in rows:
        if not r["eligible"] or len(r["decisions"]) == len(NAMES):
            continue
        first = date.fromisoformat(r["observed"])
        if first > today:
            continue
        if (today-first).days > 90:
            for k in NAMES:
                r["decisions"].setdefault(k, [day,"Frist abgelaufen"])
            continue
        try:
            path = loader(r["ticker"], "US", first-timedelta(days=8), today).loc[:day]
            rate = fx(r["ticker"], "US", today)
            if path.empty or (today-path.index.max().date()).days > 5 or not math.isfinite(rate) or rate <= 0:
                raise ValueError("stale")
        except Exception as exc:
            r["gap"] = type(exc).__name__
            continue
        r.pop("gap",None)
        if "peer" not in r:
            r["peer"] = peer(r,rows)
        for k, yes in triggers(r,state,today,path).items():
            if k not in r["decisions"]:
                result = submit(state["books"][k],r,today,p,rate) if yes else "Regel nicht erfüllt"
                r["decisions"][k] = [day,result]
    state["last"] = day


def match_returns(state, loader, fx):
    for book in state["books"].values():
        for x in book["closed"]:
            if not x.get("peer") or "peer_excess" in x:
                continue
            start, end = [date.fromisoformat(x[k]) for k in ("entry_date","exit_date")]
            ticker = x["peer"]
            try:
                px = loader(ticker,"US",start,end)
                a = px.at[pd.Timestamp(start),"open"] * fx(ticker,"US",start)
                b = px.at[pd.Timestamp(end),"close" if x["reason"] == "12 Monate" else "open"] * fx(ticker,"US",end)
                if math.isfinite(a) and math.isfinite(b) and a > 0 and b > 0:
                    x["peer_excess"] = float(x["net_eur"] - (b/a-1))
            except Exception:
                continue


def avg(values):
    data = [v for v in values if v is not None and math.isfinite(v)]
    return mean(data) if data else None


def analyze(state, today):
    stats, tests = {}, {}
    cutoff = str(today-timedelta(days=380))
    for k,b in state["books"].items():
        closed = b["closed"]
        valid = [x for x in closed if x.get("net_excess") is not None]
        mature = [x for x in valid if x["order_date"] <= cutoff]
        annual = {}
        for year in sorted({x["order_date"][:4] for x in valid}):
            history = [x for x in valid if x["exit_date"][:4] < year]
            test = [x for x in valid if x["order_date"][:4] == year]
            annual[year] = {"train_n": len(history), "train_mean": avg(x["net_excess"] for x in history),
                            "test_n": len(test), "test_mean": avg(x["net_excess"] for x in test)}
        nav = b["history"][-1]["value"] if b["history"] else b["start_value"]
        old = [x for x in b["history"] if x["date"] <= str(today-timedelta(days=7))]
        previous = old[-1]["value"] if old else None
        stats[k] = dict(closed=len(closed), positions=len(b["positions"]), orders=len(b["orders"]),
            nav=nav, weekly=nav/previous-1 if previous and nav is not None else None,
            net=avg(x["net_eur"] for x in closed), excess=avg(x["net_excess"] for x in valid),
            wins=sum(x["net_excess"] > 0 for x in valid), index_n=len(valid),
            peer=avg(x.get("peer_excess") for x in closed), peer_n=sum("peer_excess" in x for x in closed),
            mature=len(mature), walk_forward=annual,
            median=float(pd.Series([x["net_excess"] for x in valid]).median()) if valid else None,
            realized=sum(x["exit_proceeds_eur"]-x["entry_debit_eur"] for x in closed))
        missing = any(x["order_date"] <= cutoff for x in b["positions"].values()) or any(
            x["order_date"] <= cutoff and x.get("net_excess") is None for x in closed)
        if len(mature) >= params()["study"]["min_campaigns"] and not missing:
            df = pd.DataFrame(mature)
            ps = [bootstrap_p(df.assign(activist=df[group])) for group in ("issuer_id","filer_id")]
            if all(math.isfinite(v) for v in ps):
                tests[k] = max(max(ps),1/2001)
    for k,v in holm({k:tests.get(k,1.0) for k in NAMES}).items():
        stats[k]["p_holm"] = v if k in tests else None
    signals = list(state["signals"].values())
    return {"date":str(today), "last_run":state["last"], "books":stats,
            "signals":len(signals), "eligible":sum(r["eligible"] for r in signals),
            "gaps":sum("gap" in r for r in signals), "reasons":dict(Counter(r["status"] for r in signals))}


def lines(today):
    info = current_artifact(REPORTS)
    rows = (info.get("result") or {}).get("regional_funnel",{})
    out = ["Papierhandel " + ("pausiert" if (JOURNAL/"PAUSE_PAPER").exists() else "freigegeben")
           + " · letzter Depottag " + str(paper.load_state().get("last_run") or "–")]
    if not info:
        out.append("Keine Studie mit aktuellem Regelstand.")
    if rows:
        out.append("Kampagnen → qualifiziert → abgeschlossen · " + " | ".join(
            f"{k} {v['campaigns']} → {v['qualified']} → {v['closed']}" for k,v in rows.items()))
        missing = sum(n for v in rows.values() for reason,n in v["disposition"].items() if "Identitätsnachweis" in reason)
        out.append(f"Fehlender Identitätsnachweis bei {missing} Kampagnen.")
    state = json.loads(STATE.read_text()) if STATE.exists() else fresh()
    summary = analyze(state,today)
    if today > date.fromisoformat(state["last"] or state["start"]) + timedelta(days=4):
        out.append("Warnung: US-Forschung seit über vier Tagen ohne erfolgreichen Lauf.")
    out.append(f"US-Experimente ab {state['start']} · explorativ · Stand {state['last'] or 'ausstehend'}")
    out.append(f"{summary['signals']} Signale · {summary['eligible']} geeignet · {summary['gaps']} Kurs-/FX-Lücken")
    out.extend(f"{n} × {reason}" for reason,n in summary["reasons"].items())
    def pct(x):
        return "–" if x is None else f"{x:+.2%}"
    for k,v in summary["books"].items():
        nav = f"{v['nav']:.0f} €" if v["nav"] is not None else "Kurs fehlt"
        out.append(f"{LABELS[k]} · {nav} · 7T {pct(v['weekly'])} · {v['closed']} beendet · "
                   f"Ø netto {pct(v['net'])} · ggü. IWM {pct(v['excess'])} ({v['wins']}/{v['index_n']}) · "
                   f"ggü. Vergleichsaktie {pct(v['peer'])} (n={v['peer_n']}) · Holm {v['p_holm'] if v['p_holm'] is not None else '–'}")
    effects = []
    for cohort,groups in (info.get("result") or {}).get("policy_comparisons",{}).items():
        for section in ("filters","exits"):
            for name,v in groups.get(section,{}).items():
                if v.get("delta_mean") is not None:
                    effects.append(f"{cohort} · {name} · Änderung der Überrendite {pct(v['delta_mean'])}")
    return out + (effects or ["Filterwirkung noch nicht beurteilbar."])


def run(today):
    if (JOURNAL/"PAUSE_PAPER").exists():
        return
    state = json.loads(STATE.read_text()) if STATE.exists() else fresh()
    if str(today) < state["start"] or (state["last"] and state["last"] >= str(today)):
        return
    events = [e for e in EventStore().all() if e["region"]=="US" and e["published"][:10]<=str(today)]
    discover(state,events,today)
    @lru_cache(maxsize=256)
    def quotes(ticker, region, start, end):
        return prices.yahoo(ticker,start,end)
    update(state,events,today,quotes,eur_per_unit)
    match_returns(state,quotes,eur_per_unit)
    report = analyze(state,today)
    save(STATE,state)
    save(REPORTS/"experiments.json",report)
    print(f"{report['signals']} signals, {report['eligible']} eligible, {report['gaps']} gaps")


if __name__ == "__main__":
    run(date.today())
