from datetime import date
import json
import pandas as pd
from activist import research as lab


def signal():
    return dict(event_id="a", campaign_key="1-2", issuer_id="2", filer_id="1", filer_name="F",
                ticker="ZZ", region="US", activist="F", sector="Energy", demand="sale",
                published="2026-12-21T11:00:00Z", observed="2026-12-21", status="qualifiziert",
                eligible=True, stake=6, decisions={}, adv=500000, mcap=1e8)


def test_trigger_times_and_same_issuer():
    r, state = signal(), lab.fresh()
    state["signals"]["a"] = r
    px = pd.DataFrame({"close":[10,9,10,10,10,10]},index=pd.bdate_range("2026-12-21",periods=6))
    c = lab.triggers(r,state,date(2026,12,21),px.iloc[:1])
    assert c["sale"] and not c["quality"] and "delay5" not in c and "increase" not in c
    state["updates"]["m"] = dict(issuer_id="2",filer_id="1",published="2026-12-23",seen="2026-12-28",stake=7)
    state["signals"]["b"] = dict(r,event_id="b",filer_name="W",filer_id="3",observed="2026-12-28")
    c = lab.triggers(r,state,date(2026,12,24),px.iloc[:4])
    assert "multiple" not in c and "increase" not in c and c["reversal"]
    c = lab.triggers(r,state,date(2026,12,28),px)
    assert c["increase"] and c["multiple"] and c["delay5"] and "delay10" not in c


def test_independent_books_and_net_stop(monkeypatch,tmp_path):
    state = lab.fresh()
    state["signals"]["a"] = signal()
    monkeypatch.setattr(lab.paper,"_bench_close",lambda *a:100)
    monkeypatch.setattr(lab.paper,"book_trade",lambda *a:1/0)
    px = pd.DataFrame({"open":[10,10,6],"close":[10,10,6],"low":[10,10,6],"volume":100000},
                      index=pd.date_range("2026-12-21",periods=3))
    def loader(t,r,s,e):
        return px.loc[str(s):str(e)]
    for d in (21,22,22,23):
        lab.update(state,[],date(2026,12,d),loader,lambda *a:1)
    for k in ("base","sale"):
        b = state["books"][k]
        assert len(b["history"])==3 and len(b["ledger"])==2 and b["cash"] < 19600
        assert b["closed"][0]["net_excess"] < -0.4
    assert state["books"]["board"]["cash"] == 20000
    report = lab.analyze(state,date(2026,12,23))
    assert report["books"]["sale"]["p_holm"] is None
    lab.save(tmp_path/"s.json",state)
    assert json.loads((tmp_path/"s.json").read_text())["last"]=="2026-12-23"


def test_peer_and_quality_no_future():
    r, state = signal(),lab.fresh()
    other = dict(r,eligible=False,issuer_id="4",ticker="YY",ticker_check="prior_issuer_filing",price_check=True)
    assert lab.peer(r,[other])=="YY"
    assert lab.peer(r,[dict(other,observed="2027-01-01")]) is None
    state["books"]["base"]["closed"] = [dict(exit_date="2026-12-22",filer_id="1",net_excess=.2)]*3
    px = pd.DataFrame({"close":[10]},index=pd.to_datetime(["2026-12-21"]))
    assert not lab.triggers(r,state,date(2026,12,22),px)["quality"]
    assert lab.triggers(r,state,date(2026,12,23),px)["quality"]


def test_empty_execution(tmp_path):
    from activist.study.event_study import evaluate,write_report
    from collections import Counter
    t = pd.DataFrame([dict(region="US",signal_class="A",published="2021-01-01",variant="main",qualified=True,executed=False)])
    write_report(evaluate(t),Counter(),pd.DataFrame(),t,path=tmp_path/"nothing.md")
