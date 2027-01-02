"""Melde-Mail: neue Einstiege von Aktivisten (USA, Japan, Europa) aus den gespeicherten Pflichtmeldungen.

Reine Information: keine Empfehlung, kein Papierkauf, kein Einfluss auf Studie oder Depot.
Auswahl: Erstmeldung und (Melder auf der Liste ODER Aktivistenthemen belegt im Meldungstext; in den USA dann nur Fonds, weil sonst
Gründer, Fusionspartner und Biotech-Finanzierungen überwiegen). Je Lauf höchstens eine Mail.
Gemeldete und aussortierte Fälle stehen in journal/melde_mail_<bereich>.jsonl (append-only), damit nichts doppelt kommt.

  python -m activist.notify.news --scope us_jp | eu [--preview datei.html --days 90]
"""
from __future__ import annotations
import argparse, json, re, unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import requests
from ..common import JOURNAL, EventStore, load_yaml
from . import html as H
from .mail import send

WINDOW = {"us_jp": 10, "eu": 35}                    # Tage zurück; Europa länger, weil ausgefallene Quellen nachgeladen werden
EU_ENTRY = {"UK": 0.03, "NORDIC": 0.05, "BENELUX_FR": 0.05, "DACH": 0.03}
LAND = {"EDGAR": "USA", "EDINET": "Japan", "NSM": "Großbritannien", "AMF_BDIF": "Frankreich", "SIX_SER": "Schweiz",
        "OSLO_NEWSWEB": "Norwegen", "NASDAQ_NORDIC": "Nordeuropa"}
NAME = {"us_jp": "Melde-Mail USA/Japan", "eu": "Melde-Mail Europa"}
US_TOPICS = (("strategic alternatives|sale of the (?:company|issuer)", "Verkauf der Firma prüfen"),
             ("nominat|board composition|special committee|elected to the board", "Sitze im Verwaltungsrat"),
             ("buy-?backs?|repurchase|dividend policy|capital allocation", "Dividende, Rückkauf, Kapitalverwendung"),
             ("liquidation", "Auflösung"), ("governance", "bessere Unternehmensführung"), ("undervalued|holder value", "höherer Firmenwert"))
US_FUND = re.compile(r"(?i)\b(capital|partners|management|advis[eo]rs|funds?|asset|investors|investments?)\b")
JP_TOPICS = (("増配|特別配当", "höhere Dividende"), ("自己株式(?:の)?取得|自社株買", "Aktienrückkauf"), ("取締役候補|社外取締役", "Sitze im Verwaltungsrat"),
             ("政策保有株式.{0,4}売却", "Verkauf von Beteiligungen"), ("自己資本比率|資本配分|資本効率|資本コスト", "bessere Kapitalverwendung"),
             ("資産の譲渡|不採算事業|事業ポートフォリオ", "Verkauf von Geschäftsteilen"), ("非公開化|スピンオフ", "Börsenrückzug oder Abspaltung prüfen"))
JP_ACT = re.compile("提案|求め|要求|要請|推薦|すべき")
JP_MAYBE = re.compile("状況に応じ|場合があ|場合には|可能性があ|可能性もあ|ことがある|こともある")


def norm(s) -> str:
    return re.sub(r"[\W_]", "", unicodedata.normalize("NFKC", str(s or "")).casefold())


def watchlist() -> list[tuple[str, str]]:
    """[(normalisierter Name oder Alias, Anzeigename)], Hauptliste vor Zusatzliste."""
    main, extra = load_yaml("activists.yaml"), load_yaml("melde_mail.yaml")["aktivisten"]
    alias = main.get("aliases") or {}
    pairs = [(n, a["name"]) for a in main["activists"] for n in (a["name"], *alias.get(a["name"], []))]
    pairs += [(n, k) for k, v in (*alias.items(), *extra.items()) for n in (k, *v)]
    return [(norm(n), k) for n, k in pairs if len(norm(n)) >= 3]


def jp_demand(text) -> tuple[str | None, str | None]:
    """-> (Forderungen auf Deutsch, Textbeleg). Gesetzesaufzählungen ('第8号(配当に…)'), Möglichkeitsformen und Verneinungen zählen nicht."""
    from ..sources.edinet_docs import _NEG
    t = re.sub(r"第\d+号(?:\([^()]*(?:\([^()]*\)[^()]*)*\))?", "", unicodedata.normalize("NFKC", str(text or "")))
    hits = [(c, [k for pat, k in JP_TOPICS if re.search(pat, c)]) for c in re.split(r"[。\n]", t)
            if JP_ACT.search(c) and not JP_MAYBE.search(c) and not _NEG.search(c)]
    hits = [h for h in hits if h[1]]
    return (", ".join(dict.fromkeys(k for _, ks in hits for k in ks)) or None, "。".join(c.strip() for c, _ in hits) or None)


def activist(e: dict, names) -> str | None:
    """Anzeigename, wenn Melder (oder in Europa die Kontrollkette) auf der Liste steht."""
    f = norm(e.get("filer_name"))
    chain = norm(e.get("chain_text")) if e.get("region") in EU_ENTRY else ""
    return next((k for n, k in names if f and n in f), None) or next((k for n, k in names if len(n) >= 8 and n in chain), None)


def candidates(events: list[dict], scope: str, today: date, names=None, days: int | None = None) -> list[dict]:
    """Erstmeldungen im Zeitfenster. US-Melder ohne Listeneintrag bleiben drin; ihr Text wird erst in details() gelesen."""
    from ..sources.edinet_docs import proposal_category
    from ..study.dataset import INITIAL, is_jp_financial
    names = names or watchlist()
    since, out, last = str(today - timedelta(days=days or WINDOW[scope])), [], {}
    for e in sorted(events, key=lambda e: e["published"]):
        new, region = e["published"][:10] >= since, e.get("region")
        if scope == "eu" and region in EU_ENTRY and e.get("form") == "MajorHolding":
            if not (who := activist(e, names)):
                continue
            key, limit, ratio = (who, e.get("issuer_isin") or e.get("issuer_id") or norm(e.get("issuer_name"))), EU_ENTRY[region], e.get("holding_ratio")
            before = e["previous_ratio"] if e.get("previous_ratio") is not None else last.get(key, 0.0)
            last[key] = limit if ratio is None else ratio          # unlesbarer Anteil: als bestehende Beteiligung merken
            if new and before < limit and (ratio is None or ratio >= limit):
                out.append({**e, "activist": who, "seen_before": before > 0})
        elif scope == "us_jp" and new and region == "US" and e.get("form") in INITIAL:
            if norm(e.get("filer_id")).lstrip("0") != norm(e.get("issuer_id")).lstrip("0"):
                out.append({**e, "activist": activist(e, names)})
        elif scope == "us_jp" and new and e.get("source") == "EDINET" and e.get("form") == "LargeHolding" and e.get("doc_parsed"):
            who = activist(e, names)
            if who or (proposal_category(e.get("purpose_text")) == "specific_intervention" and not is_jp_financial(e.get("filer_name"))):
                out.append({**e, "activist": who})
    return out


def quote(symbol: str | None) -> dict:
    """Letzter Kurs, Währung und englischer Firmenname von Yahoo; {} wenn nicht verfügbar."""
    if not symbol:
        return {}
    try:
        from ..sources.prices import HDR
        r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}", params={"range": "5d", "interval": "1d"}, headers=HDR, timeout=20)
        m = r.json()["chart"]["result"][0]["meta"]
        pence = m.get("currency") == "GBp"
        return {"price": m["regularMarketPrice"] / (100 if pence else 1), "currency": "GBP" if pence else m.get("currency"),
                "name": m.get("longName") or m.get("shortName")}
    except Exception:
        return {}


def _try(f, *a):
    try:
        return f(*a)
    except Exception:
        return None


def details(c: dict, today: date) -> dict | None:
    """Anteil, Themen, Kurs und Marktwert ergänzen. None = kein Fall für die Mail. Lesefehler der US-Meldung werden ausgelöst."""
    from ..sources import fx, openfigi, secmeta
    from ..study import dataset
    d = {"land": LAND.get(c.get("source"), c.get("region")), "stake": c.get("holding_ratio"), "demand": None, "quote_text": None, "ticker": None, "shares": None}
    if c["region"] == "US":
        p = dataset._parse(c["url"], {})
        if p.get("error"):
            if not c["activist"]:
                raise RuntimeError(f"Meldung nicht lesbar: {p['error'][:80]}")
            p = {}
        proof = p.get("demand_evidence") or ""
        d["demand"] = ", ".join(k for pat, k in US_TOPICS if re.search(pat, proof, re.I)) or None
        if not c["activist"] and not (d["demand"] and US_FUND.search(c.get("filer_name") or "")):
            return None
        d["stake"] = p["percent_of_class"] / 100 if p.get("percent_of_class") else None
        d["quote_text"] = proof or p.get("item4_text")
        d["ticker"] = (_try(secmeta.ticker_asof, c["issuer_id"], today) or {}).get("ticker")
        d["shares"] = (_try(secmeta.shares_outstanding_asof, c["issuer_id"], today) or [None])[0]
        symbol = d["ticker"]
    elif c["region"] == "JP":
        d["demand"], d["quote_text"] = jp_demand(c.get("purpose_text"))
        d["talks"] = bool(re.search("提案|対話", c.get("purpose_text") or ""))
        d["ticker"], d["shares"] = c.get("issuer_sec_code"), c.get("total_shares_outstanding")
        symbol = f"{d['ticker']}.T" if d["ticker"] else None
    else:
        isin = c.get("issuer_isin")
        symbol = d["ticker"] = _try(openfigi.isin_to_yahoo, isin) if isin else None
    q = quote(symbol)
    rate = _try(fx.eur_per_unit, d["ticker"], c["region"], today) if d["shares"] else None
    english = [n for n in c.get("document_filer_names") or [] if re.search("[A-Za-z]{3}", n) and not re.search("[぀-ヿ一-鿿]", n)]
    d.update(price=q.get("price"), currency=q.get("currency"), company=q.get("name") or c.get("issuer_name") or "?",
             mcap=q["price"] * d["shares"] * rate if q.get("price") and d["shares"] and rate else None,
             who=c["activist"] or (english[0] if english else unicodedata.normalize("NFKC", c.get("filer_name") or "?")))
    gaps = []
    if d["price"] is None:
        gaps.append("Kurs nicht gefunden")
    elif d["mcap"] is None:
        gaps.append("Marktwert unbekannt")
    if c["region"] in EU_ENTRY:
        d["unsure"] = (d["stake"] or 0) >= EU_ENTRY[c["region"]] + 0.01
        if d["unsure"]:
            gaps.append("Anteil schon klar über der ersten Meldeschwelle, der Einstieg kann länger her sein")
    if c.get("seen_before"):
        gaps.append("Wiedereinstieg, war schon früher beteiligt")
    return {**c, **d, "gaps": gaps}


def _num(v: float, digits: int) -> str:
    return f"{v:,.{digits}f}".replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def _rows(d: dict) -> list[tuple[str, str]]:
    day = date.fromisoformat(d.get("filing_date") or d["published"][:10])
    at = datetime.fromisoformat(d["published"])
    when = f"{at:%d.%m.%Y, %H:%M} Uhr {'Ortszeit' if at.utcoffset() else 'UTC'}" if d.get("has_time") else f"{day:%d.%m.%Y}, ohne Uhrzeit"
    demand = d["demand"] or ("europäische Meldungen nennen keine" if d["region"] in EU_ENTRY else
                             "keine konkreten; Gespräche oder Vorschläge angekündigt" if d.get("talks") else "keine erkannt")
    rows = [("Anteil", f"{_num(d['stake'] * 100, 2)} %" if d["stake"] else "nicht lesbar"), ("Land", d["land"]),
            ("Ticker", " · ".join(str(x) for x in (d["ticker"], d.get("issuer_isin")) if x) or "nicht gefunden"),
            ("Kurs", f"{_num(d['price'], 2)} {d['currency'] or ''}" if d["price"] else "–"),
            ("Marktwert", f"rund {_num(d['mcap'] / 1e6, 0)} Mio. €" if d["mcap"] else "–"),
            ("Gemeldet", when), ("Art", {"US": "13D, erste Meldung über 5 %", "JP": "Großaktionär, erste Meldung über 5 %"}.get(
                d["region"], "Stimmrechte, erste Meldung in unseren Daten")),
            ("Themen", demand), ("Melder", unicodedata.normalize("NFKC", d.get("filer_name") or "–"))]
    return [r for r in rows if r[1] != "–"]


def _headline(d: dict) -> tuple[str, str]:
    """Verbteile um den Firmennamen; vorsichtig, wenn der Einstieg länger her sein kann."""
    return ("meldet einen Anteil an", "") if d.get("unsure") else ("steigt bei", " ein")


def _excerpt(d: dict, n: int = 320) -> str:
    t = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", d.get("quote_text") or "")).strip()
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + " …"


FOOT = ("Reine Information aus amtlichen Pflichtmeldungen. Keine Kaufempfehlung, kein Papierkauf, kein belegtes Alpha. "
        "Themen und Zahlen automatisch ausgelesen, Kurse aus einer Quelle. Maßgeblich ist die Originalmeldung.")


def compose(cases: list[dict], today: date) -> tuple[str, str, str]:
    short = lambda d: f"{d['who']} bei {d['company']}"
    n = len(cases)
    subj = f"[Melde-Mail] {short(cases[0])} ({cases[0]['land']})" if n == 1 else f"[Melde-Mail] {n} neue Einstiege: {short(cases[0])} u. a."
    lines, cards = [f"NEUE AKTIVISTEN-EINSTIEGE ({today:%d.%m.%Y})", ""], []
    for d in cases:
        rows, ex, note, (verb, tail) = _rows(d), _excerpt(d), "; ".join(d["gaps"]), _headline(d)
        src = "Auszug aus der Meldung" + (" (Japanisch)" if d["region"] == "JP" else "")
        lines += [f"{d['who']} {verb} {d['company']}{tail}", *(f"  {k}: {v}" for k, v in rows), *([f"  {src}: {ex}"] if ex else []),
                  *([f"  Zu beachten: {note}"] if note else []), f"  Link: {d['url']}", ""]
        grid = "".join(f'<tr><td style="font-size:14px;color:{H.SUB};padding:5px 12px 5px 0;white-space:nowrap;vertical-align:top">{H.e(k)}</td>'
                       f'<td style="font-size:14px;color:{H.INK};padding:5px 0">{H.e(v)}</td></tr>' for k, v in rows)
        cards.append(H.card(None, f'<div style="font-size:19px;line-height:1.35;color:{H.INK};margin-bottom:12px"><b>{H.e(d["who"])}</b> {verb} '
                                  f'<b>{H.e(d["company"])}</b>{tail}</div><table cellpadding="0" cellspacing="0" role="presentation" width="100%">{grid}</table>'
                            + (f'<div style="margin-top:12px;padding:12px 14px;background:{H.BG};border-radius:12px;font-size:13px;line-height:1.5;color:{H.SUB}"><b>{src}:</b> {H.e(ex)}</div>' if ex else "")
                            + (f'<div style="margin-top:12px;font-size:13px;color:{H.ORANGE}">Zu beachten: {H.e(note)}</div>' if note else "")
                            + f'<div style="margin-top:12px"><a href="{H.e(d["url"])}" style="color:{H.BLUE};text-decoration:none;font-size:14px;font-weight:500">Zur Originalmeldung ›</a></div>'))
    html = H.page("activist-smallcap · Melde-Mail", "Neue Aktivisten-Einstiege", f"{n} {'Fall' if n == 1 else 'Fälle'} · {today:%d.%m.%Y}", cards, H.e(FOOT),
                  banner="Nur zur Information, keine Kaufempfehlung")
    return subj, "\n".join(lines + [FOOT]), html


def log_path(scope: str) -> Path:
    return JOURNAL / f"melde_mail_{scope}.jsonl"


def _seen(scope: str) -> set[str]:
    p = log_path(scope)
    return {json.loads(x)["event_id"] for x in p.read_text(encoding="utf-8").splitlines() if x.strip()} if p.exists() else set()


def _log(scope: str, ids: list[str], today: date, mailed: bool) -> None:
    with open(log_path(scope), "a", encoding="utf-8") as f:
        f.writelines(json.dumps({"event_id": i, "datum": str(today), "gemeldet": mailed}) + "\n" for i in ids)


def collect(cands: list[dict], today: date) -> tuple[list[dict], list[str], list[str]]:
    """-> (Fälle für die Mail, aussortierte IDs, Lesefehler)"""
    cases, rejected, errors = [], [], []
    for c in cands:
        try:
            d = details(c, today)
        except Exception as e:                      # nächster Lauf versucht es erneut
            errors.append(f"{c['event_id']}: {e}"); continue
        cases.append(d) if d else rejected.append(c["event_id"])
    return cases, rejected, errors


def run(scope: str, today: date | None = None, events: list[dict] | None = None, mailer=send) -> dict:
    today, seen = today or datetime.now(timezone.utc).date(), _seen(scope)
    cands = [c for c in candidates(events if events is not None else EventStore().all(), scope, today) if c["event_id"] not in seen]
    cases, rejected, errors = collect(cands, today)
    _log(scope, rejected, today, False)
    sent = False
    if cases:
        subj, text, html = compose(cases, today)
        sent = mailer(subj, text, html=html)
        if sent:                                    # erst nach erfolgreichem Versand merken
            _log(scope, [c["event_id"] for c in cases], today, True)
    return {"cases": len(cases), "sent": bool(sent), "rejected": len(rejected), "errors": errors}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(); ap.add_argument("--scope", choices=list(WINDOW), required=True)
    ap.add_argument("--preview", help="HTML-Datei schreiben statt senden, Journal bleibt unverändert"); ap.add_argument("--days", type=int)
    a = ap.parse_args(argv)
    if a.preview:
        today = datetime.now(timezone.utc).date()
        cases, rejected, errors = collect(candidates(EventStore().all(), a.scope, today, days=a.days), today)
        for d in cases:
            print(d["published"][:10], d["land"], d["who"], "|", d["company"], "|", d["stake"], "|", d["demand"], "|", "Liste" if d["activist"] else "Text")
        print(f"{a.scope}: {len(cases)} Fälle, {len(rejected)} aussortiert, {len(errors)} Lesefehler", *errors[:5], sep="\n  ")
        if cases:
            Path(a.preview).write_text(compose(cases, today)[2], encoding="utf-8")
        return
    from ..health import record_run
    try:
        r = run(a.scope); print(NAME[a.scope], r)
        err = None if r["sent"] or not r["cases"] else "Mail nicht versendet"
    except Exception as e:                          # Mail- und Lesefehler dürfen den Datenlauf nie abbrechen, stehen aber im Wochenbericht
        r, err = {"cases": 0}, type(e).__name__; print(f"{NAME[a.scope]} fehlgeschlagen: {e}")
    record_run(f"melde_mail_{a.scope}", {NAME[a.scope]: {"ok": err is None, "n_new": r["cases"], "error": err}})


if __name__ == "__main__":
    main()
