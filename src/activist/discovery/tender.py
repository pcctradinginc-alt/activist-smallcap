"""Rückkaufangebote (SC TO-I) mit Vorrang für Kleinbestände unter 100 Aktien ('odd lots'): Abruf und Textauswertung."""
from __future__ import annotations
import gzip, html, re, sys, time
from datetime import date
from pathlib import Path
import pandas as pd

FORMS = ("SC TO-I", "SC TO-I/A")
MONEY = r"\$\s?(\d{1,4}(?:,\d{3})*(?:\.\d{1,4})?)"


def clean(raw: str) -> str:
    t = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", raw)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))).replace("\u2019", "'")


def _m(s): return float(s.replace(",", ""))


def parse_offer(raw: str) -> dict:
    """Preisspanne, Vorrang für Kleinbestände, Wertpapierart. Nur eindeutige Textbelege, sonst None."""
    t = clean(raw); r = {"low": None, "high": None, "expires": pd.NaT}
    r["odd"] = bool(re.search(r"(?i)\bodd[\s-]?lots?\b", t))
    r["prio"] = bool(re.search(r"(?i)(fewer|less) than 100 shares", t))
    r["common"] = bool(re.search(r"(?i)shares of (its|our|the company's)?[^.$]{0,60}(common stock|common shares|ordinary shares)", t))
    r["option"] = bool(re.search(r"(?i)(offer to exchange|eligible (stock )?options|outstanding options to purchase|repurchase of (limited liability|interests)|units of (beneficial|limited)|convertible (senior )?notes due)", t[:15000]))
    for pat in (rf"(?i)not (?:greater|more|higher) than {MONEY}[^$]{{0,80}}?(?:nor|and not|or) (?:less|lower) than {MONEY}",):
        if m := re.search(pat, t):
            r["high"], r["low"] = _m(m[1]), _m(m[2])
    if r["low"] is None and (m := re.search(rf"(?i)not less than {MONEY}[^$]{{0,80}}?(?:nor|and not|or) (?:greater|more|higher) than {MONEY}", t)):
        r["low"], r["high"] = _m(m[1]), _m(m[2])
    if r["low"] is None and (m := re.search(rf"(?i)(?:at a (?:fixed )?(?:purchase )?price of|purchase price of|for) {MONEY} (?:net )?per share", t)):
        r["low"] = r["high"] = _m(m[1])
    if m := re.search(r"(?i)expire.{0,160}?((?:January|February|March|April|May|June|July|August|September|October|November|December) \d{1,2}, \d{4})", t):
        r["expires"] = pd.to_datetime(m[1], errors="coerce")
    return r


def parse_final(raw: str) -> dict:
    """Endpreis nur aus einem Ergebnissatz; Sätze mit Höchst-/Mindestpreis, Spanne oder Bedingung zählen nicht."""
    t = clean(raw); r = {"final": None, "snip": None, "terminated": bool(re.search(r"(?i)(terminat|withdr[ae]w)\w* (the|its) (tender )?offer", t))}
    for m in re.finditer(rf"(?i)(?:has accepted|accepted|accept|has purchased|purchased|will purchase|expects to (?:accept|purchase))[^$]{{0,350}}?price of (?:only )?{MONEY}", t):
        pre = re.split(r"[a-z0-9]\. (?=[A-Z])", t[max(0, m.start() - 60):m.start()])[-1]      # nur derselbe Satz
        ctx = pre + t[m.start():m.end() + 25]
        if re.search(r"(?i)(up to \$|not (?:greater|less|more|higher|lower) than|nor (?:less|greater)|maximum|minimum|range|\bif\b|would|offer to purchase (?:up to|for cash)|offering to|low end|high end)", ctx):
            continue
        if not re.search(r"(?i)(accept\w* for (?:purchase|payment)|has (?:accepted|purchased)|(?:preliminary|final) (?:results|count))", t[max(0, m.start() - 600):m.end() + 200]):
            continue
        r["final"], r["snip"] = _m(m[1]), ctx[:500]
        break
    return r


def main(out="data/discovery"):
    from .fetch import BASE, get
    p = Path(out); p.mkdir(parents=True, exist_ok=True); rows = []
    for y in range(2009, date.today().year + 1):
        for q in range(1, 5):
            if date(y, 3 * q - 2, 1) > date.today():
                continue
            raw = get(f"{BASE}/Archives/edgar/full-index/{y}/QTR{q}/master.gz")
            for l in gzip.decompress(raw).decode("latin-1").splitlines() if raw else []:
                s = l.split("|")
                if len(s) == 5 and s[2] in FORMS:
                    rows.append((int(s[0]), s[1], s[2], s[3], s[4]))
    d = pd.DataFrame(rows, columns=["cik", "name", "form", "filed", "path"]).drop_duplicates("path"); d["filed"] = pd.to_datetime(d.filed)
    fund = d.name.str.contains(r"\bfund|\bllc\b|\bl\.?p\.?\b|\bbdc\b|partners|interval|municipal", case=False)
    print("Meldungen", len(d), "ohne Fonds", (~fund).sum()); d = d[~fund].reset_index(drop=True)
    res, first = [], set()
    t0 = time.time()
    for i, r in d[d.form == "SC TO-I"].iterrows():
        raw = get(f"{BASE}/Archives/{r.path}")
        x = parse_offer(raw.decode("latin-1", "replace")) if raw else {}
        res.append({"path": r.path, **x})
        if x.get("odd"):
            first.add(r.cik)
    print("Angebote gelesen", len(res), "mit Odd-Lot-Regel", sum(bool(x.get("odd")) for x in res), round(time.time() - t0), "s", flush=True)
    for i, r in d[(d.form == "SC TO-I/A") & d.cik.isin(first)].iterrows():
        raw = get(f"{BASE}/Archives/{r.path}")
        res.append({"path": r.path, **(parse_final(raw.decode("latin-1", "replace")) if raw else {})})
    o = d.merge(pd.DataFrame(res), on="path", how="left"); o.to_parquet(p / "tender.parquet", index=False)
    k = o[(o.form == "SC TO-I") & (o.odd == True)]                              # noqa: E712
    print("je Jahr", k.groupby(k.filed.dt.year).size().to_dict()); print("mit Preis", k.low.notna().sum(), "mit Vorrangtext", k.prio.sum(), "Ergebnisse", o.final.notna().sum())


if __name__ == "__main__":
    main(*sys.argv[1:])
