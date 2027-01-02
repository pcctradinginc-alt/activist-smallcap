"""Melde-Mail: Auswahl, Forderungserkennung, keine Dubletten, Fehler brechen nichts ab."""
import json
from datetime import date
import pytest
from activist import health
from activist.notify import news as N

T = date(2027, 1, 5)
BOILER = ("提出者は、施行令第14条の8の2第1項第5号(役員の構成の重要な変更(任期に係る重要な変更を含む。))、第8号(配当に関する方針の重要な変更)に関する事項について、"
          "発行者に対して提案を行う予定である。")
DEMAND = "提出者は、発行者に対し、増配及び自己株式の取得を行うよう提案した。"


def eu(i, day, who, ratio, prev=None, iss="GB0000000001", **kw):
    return {"event_id": f"NSM:{i}", "source": "NSM", "region": "UK", "form": "MajorHolding", "published": f"{day}T10:00:00+00:00", "filing_date": day,
            "has_time": True, "filer_name": who, "issuer_name": "Firma plc", "issuer_isin": iss, "issuer_id": iss, "holding_ratio": ratio,
            "previous_ratio": prev, "url": "https://example.org/x", **kw}


def jp(i, who, text, form="LargeHolding", day="2027-01-04"):
    return {"event_id": f"EDINET:{i}", "source": "EDINET", "region": "JP", "form": form, "published": f"{day}T15:00:00+09:00", "filing_date": day, "has_time": True,
            "doc_parsed": True, "filer_id": f"E{i}", "filer_name": who, "issuer_id": "E1", "issuer_name": "株式会社テスト", "issuer_sec_code": "1234",
            "holding_ratio": .0515, "total_shares_outstanding": 1e6, "purpose_text": text, "url": "https://example.org/j"}


def us(i, who, form="SCHEDULE 13D", day="2027-01-04"):
    return {"event_id": f"EDGAR:{i}", "source": "EDGAR", "region": "US", "form": form, "published": f"{day}T18:05:05-05:00", "filing_date": day, "has_time": True,
            "filer_id": f"00{i}", "filer_name": who, "issuer_id": "0000999", "issuer_name": "ACME INC", "url": f"https://example.org/{i}"}


@pytest.fixture(autouse=True)
def offline(tmp_path, monkeypatch):
    from activist.sources import fx, openfigi, secmeta
    from activist.study import dataset
    monkeypatch.setattr(N, "JOURNAL", tmp_path)
    monkeypatch.setattr(health, "REPORTS", tmp_path)
    monkeypatch.setattr(N, "quote", lambda s: {"price": 10.0, "currency": "USD", "name": "Acme, Inc."} if s else {})
    monkeypatch.setattr(fx, "eur_per_unit", lambda *a: .5)
    monkeypatch.setattr(openfigi, "isin_to_yahoo", lambda i: "FIR.L")
    monkeypatch.setattr(secmeta, "ticker_asof", lambda *a: {"ticker": "ACME"})
    monkeypatch.setattr(secmeta, "shares_outstanding_asof", lambda *a: (2e7, "", ""))
    parsed = {"https://example.org/1": {"percent_of_class": 7.3, "demand": "none", "item4_text": "The Reporting Persons purchased the Shares."},
              "https://example.org/2": {"percent_of_class": 6.0, "demand": "board", "demand_evidence": "intends to nominate two directors"},
              "https://example.org/3": {"percent_of_class": 9.0, "demand": "board", "demand_evidence": "nominate directors"},
              "https://example.org/5": {"percent_of_class": 9.0, "demand": "sale", "demand_evidence": "shares issued in the Business Combination"}, "https://example.org/4": {"error": "HTTP 503"}}
    monkeypatch.setattr(dataset, "_parse", lambda url, cache: parsed[url])
    return tmp_path


def ids(c):
    return [x["event_id"].split(":")[1] for x in c]


def test_europe_only_new_entries_of_known_activists():
    ev = [eu(1, "2026-12-20", "Paul E. Singer", .031), eu(2, "2026-12-28", "Elliott Advisors (UK) Limited", .05),                # Einstieg, Aufstockung
          eu(3, "2026-12-29", "BlackRock, Inc.", .06, iss="GB2"), eu(4, "2026-12-29", "Saba Capital Management, L.P.", .08, prev=.07, iss="GB3"),
          eu(5, "2020-01-01", "Harwood Capital LLP", .06, iss="GB4"), eu(6, "2026-12-30", "Harwood Capital LLP", .07, iss="GB4"),  # seit Jahren dabei
          eu(7, "2020-01-01", "Harwood Capital LLP", .02, iss="GB5"), eu(8, "2026-12-30", "Harwood Capital LLP", .04, iss="GB5"),  # Wiedereinstieg
          eu(9, "2026-12-30", "Harwood Capital LLP", .01, iss="GB6")]
    c = N.candidates(ev, "eu", T)
    assert ids(c) == ["1", "8"] and [x["seen_before"] for x in c] == [False, True]
    assert c[0]["activist"] == "Elliott Investment Management"


def test_us_and_japan_selection():
    oasis = "Ｏａｓｉｓ　Ｍａｎａｇｅｍｅｎｔ　Ｃｏｍｐａｎｙ　Ｌｔｄ．"
    ev = [us(1, "ENGINE CAPITAL, L.P."), us(5, "VA Partners I, LLC"), us(6, "ENGINE CAPITAL, L.P.", "SCHEDULE 13D/A"),
          us(7, "ENGINE CAPITAL, L.P.", day="2026-12-01"), jp(11, oasis, BOILER), jp(12, oasis, DEMAND, "LargeHoldingChange"),
          jp(13, "山田太郎", "安定株主として保有"), jp(14, "山田太郎", DEMAND), jp(15, "三菱ＵＦＪ信託銀行株式会社", DEMAND)]
    c = {x["event_id"].split(":")[1]: x["activist"] for x in N.candidates(ev, "us_jp", T)}
    assert c == {"1": "Engine Capital", "5": "ValueAct", "11": "Oasis Management", "14": None}


def test_japanese_demand_ignores_statute_lists_and_maybes():
    assert N.jp_demand(BOILER) == (None, None) and N.jp_demand(None) == (None, None)
    assert N.jp_demand("増配を提案する可能性がある。増配を求めることは目的としていない。") == (None, None)
    de, proof = N.jp_demand(BOILER + DEMAND)
    assert de == "höhere Dividende, Aktienrückkauf" and "増配" in proof


def test_run_mails_once_and_retries_only_failures(offline):
    ev, box, ok = [us(1, "ENGINE CAPITAL, L.P."), us(2, "Neuer Fund LP"), us(3, "Gründer John"), us(4, "Unlesbar LP"),
                   us(5, "Biotech Capital Partners")], [], [False]

    def mailer(subj, text, html=None):
        box.append((subj, text, html))
        return ok[0]
    r = N.run("us_jp", T, ev, mailer)
    assert (r["cases"], r["sent"], r["rejected"], len(r["errors"])) == (2, False, 2, 1)
    ok[0] = True
    assert N.run("us_jp", T, ev, mailer)["sent"] and len(box) == 2                    # nicht versendet: erneut versucht
    r = N.run("us_jp", T, ev, mailer)
    assert r["cases"] == 0 and len(box) == 2 and len(r["errors"]) == 1                # danach keine Dublette
    log = [json.loads(x) for x in (offline / "melde_mail_us_jp.jsonl").read_text().splitlines()]
    assert {x["event_id"]: x["gemeldet"] for x in log} == {"EDGAR:3": False, "EDGAR:5": False, "EDGAR:1": True, "EDGAR:2": True}
    subj, text, html = box[-1]
    assert "2 neue Einstiege" in subj and "7,30 %" in text and "rund 100 Mio. €" in text
    assert "Sitze im Verwaltungsrat" in text and "Keine Kaufempfehlung" in text
    assert "04.01.2027, 18:05 Uhr" in html and "Engine Capital" in html


def test_known_activist_is_mailed_even_if_filing_unreadable():
    d = N.details({**us(4, "ENGINE CAPITAL, L.P."), "activist": "Engine Capital"}, T)
    subj, text, _ = N.compose([d], T)
    assert d["stake"] is None and "nicht lesbar" in text and subj.startswith("[Melde-Mail] Engine Capital bei Acme")


def test_cautious_wording_when_entry_may_be_old():
    low, high = (N.details({**eu(i, "2026-12-30", "Harwood Capital LLP", r), "activist": "Harwood Capital"}, T) for i, r in ((1, .031), (2, .083)))
    big = N.details({**jp(1, "Oasis Management", DEMAND), "holding_ratio": .189, "activist": "Oasis Management"}, T)
    assert big["unsure"] and not N.details({**jp(2, "Oasis Management", DEMAND), "activist": "Oasis Management"}, T)["unsure"]
    text = N.compose([low, high], T)[1]
    assert "Harwood Capital steigt bei" in text and "Harwood Capital meldet einen Anteil an" in text and "10:00 Uhr UTC" in text and "–" not in text


def test_nothing_new_sends_nothing():
    assert N.run("eu", T, [], lambda *a, **k: pytest.fail("keine Mail erwartet"))["cases"] == 0


def test_main_never_raises_and_reports_error(offline, monkeypatch):
    def boom(scope):
        raise OSError("SMTP weg")
    last = lambda: json.loads((offline / "health_melde_mail_eu.json").read_text())[-1]["sources"]["Melde-Mail Europa"]
    monkeypatch.setattr(N, "run", boom)
    N.main(["--scope", "eu"])
    assert last()["error"] == "OSError" and not last()["ok"]
    monkeypatch.setattr(N, "run", lambda scope: {"cases": 1, "sent": True, "rejected": 0, "errors": []})
    N.main(["--scope", "eu"])
    assert last()["ok"]
