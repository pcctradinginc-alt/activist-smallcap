"""Kostenlose SEC-Massendaten -> kompakte Parquet-Dateien (Forschung; getrennt vom eingefrorenen Haupttest).

ftd.parquet      Fails-to-Deliver: CUSIP, damaliger Ticker, Schlusskurs des Vortags (auch später verschwundene Aktien)
form4.parquet    Käufe/Verkäufe am offenen Markt (Code P/S) mit Emittenten-CIK und damaligem Ticker
f13d.parquet     13D/13D-A-Einreichungen (CIK laut Index)
shares.parquet   Aktienzahl laut XBRL-Frames (dei), Stichtag je Quartal
"""
from __future__ import annotations
import gzip, io, re, sys, time, zipfile
from datetime import date
from pathlib import Path
import pandas as pd
import requests
from ..common import USER_AGENT

BASE = "https://www.sec.gov"
PAGES = {"ftd": "/data-research/sec-markets-data/fails-deliver-data",
         "form4": "/data-research/sec-markets-data/insider-transactions-data-sets"}
START = 2009
_S = requests.Session()
_S.headers.update({"User-Agent": USER_AGENT})


def get(url: str, tries: int = 4) -> bytes | None:
    for i in range(tries):
        time.sleep(0.2)                                   # SEC-Grenze: 10 Abrufe/s
        r = _S.get(url, timeout=120)
        if r.status_code == 200:
            return r.content
        if r.status_code == 404:
            return None
        time.sleep(5 * (i + 1))
    raise RuntimeError(f"HTTP {r.status_code}: {url}")


def links(kind: str, pat: str) -> list[str]:
    html = get(BASE + PAGES[kind]).decode("utf-8", "replace")
    out = sorted({h if h.startswith("http") else BASE + h for h in re.findall(r'href="([^"]+)"', html) if re.search(pat, h)})
    if not out:
        raise RuntimeError(f"keine Dateien auf {PAGES[kind]}")
    return out


def parse_ftd(raw: bytes) -> pd.DataFrame:
    z = zipfile.ZipFile(io.BytesIO(raw))
    d = pd.read_csv(io.BytesIO(z.read(z.namelist()[0])), sep="|", dtype=str, encoding="latin-1", on_bad_lines="skip",
                    quoting=3)
    d.columns = [c.strip().upper() for c in d.columns]
    p = next(c for c in d.columns if c.startswith("PRICE"))
    q = next(c for c in d.columns if c.startswith("QUANTITY"))
    d = pd.DataFrame({"date": pd.to_datetime(d["SETTLEMENT DATE"], format="%Y%m%d", errors="coerce"),
                      "cusip": d["CUSIP"].str.strip(), "symbol": d["SYMBOL"].str.strip().str.upper(),
                      "qty": pd.to_numeric(d[q], errors="coerce"), "price": pd.to_numeric(d[p], errors="coerce")})
    return d[d.date.notna() & (d.price > 0) & d.cusip.str.len().eq(9)]


def fetch_ftd() -> pd.DataFrame:
    fs = [u for u in links("ftd", r"cnsfails\d{6}[ab][^/]*\.zip")
          if int(re.search(r"cnsfails(\d{4})", u).group(1)) >= START]
    out = []
    for u in fs:
        raw = get(u)
        if raw is None:
            print("fehlt", u); continue
        out.append(parse_ftd(raw))
    d = pd.concat(out, ignore_index=True).drop_duplicates(["date", "cusip"])
    d["price"] = d.price.astype("float32"); d["qty"] = d.qty.astype("float32")
    for c in ("cusip", "symbol"):
        d[c] = d[c].astype("category")
    return d.sort_values(["cusip", "date"]).reset_index(drop=True)


def parse_form4(raw: bytes) -> pd.DataFrame:
    z = zipfile.ZipFile(io.BytesIO(raw))
    names = {n.split("/")[-1].upper(): n for n in z.namelist()}
    rd = lambda n: pd.read_csv(io.BytesIO(z.read(names[n])), sep="\t", dtype=str, encoding="latin-1", on_bad_lines="skip",
                               quoting=3)
    s = rd("SUBMISSION.TSV"); t = rd("NONDERIV_TRANS.TSV"); o = rd("REPORTINGOWNER.TSV")
    s = s[s.DOCUMENT_TYPE == "4"]                          # nur Erstmeldungen, keine 4/A
    t = t[t.TRANS_CODE.isin(["P", "S"])]
    o = o.drop_duplicates("ACCESSION_NUMBER")              # erster Melder = Hauptmelder
    d = t.merge(s, on="ACCESSION_NUMBER").merge(o, on="ACCESSION_NUMBER", how="left")
    num = lambda c: pd.to_numeric(d[c], errors="coerce")
    dt = lambda c: pd.to_datetime(d[c], format="%d-%b-%Y", errors="coerce")
    return pd.DataFrame({
        "acc": d.ACCESSION_NUMBER, "filed": dt("FILING_DATE"), "trans": dt("TRANS_DATE"), "code": d.TRANS_CODE,
        "cik": num("ISSUERCIK"), "symbol": d.ISSUERTRADINGSYMBOL.str.strip().str.upper(), "issuer": d.ISSUERNAME,
        "title": d.SECURITY_TITLE, "owner": num("RPTOWNERCIK"), "rel": d.RPTOWNER_RELATIONSHIP, "role": d.RPTOWNER_TITLE,
        "shares": num("TRANS_SHARES"), "px": num("TRANS_PRICEPERSHARE"), "after": num("SHRS_OWND_FOLWNG_TRANS"),
        "plan": d.AFF10B5ONE if "AFF10B5ONE" in d else None})


def fetch_form4() -> pd.DataFrame:
    fs = [u for u in links("form4", r"\d{4}q\d_form345[^/]*\.zip") if int(re.search(r"(\d{4})q\d_form", u).group(1)) >= 2006]
    return pd.concat([parse_form4(get(u)) for u in fs], ignore_index=True)


def fetch_13d() -> pd.DataFrame:
    out = []
    for y in range(START, date.today().year + 1):
        for q in range(1, 5):
            raw = get(f"{BASE}/Archives/edgar/full-index/{y}/QTR{q}/master.gz") if date(y, 3 * q - 2, 1) <= date.today() else None
            if raw is None:
                continue
            for l in gzip.decompress(raw).decode("latin-1").splitlines():
                p = l.split("|")
                if len(p) == 5 and p[2] in ("SC 13D", "SC 13D/A", "SCHEDULE 13D", "SCHEDULE 13D/A"):
                    out.append((int(p[0]), p[1], p[2], p[3], p[4].split("/")[-1].replace(".txt", "")))
    d = pd.DataFrame(out, columns=["cik", "name", "form", "filed", "acc"])
    d["filed"] = pd.to_datetime(d.filed)
    return d


def fetch_shares() -> pd.DataFrame:
    out = []
    for y in range(START, date.today().year + 1):
        for q in range(1, 5):
            raw = get(f"https://data.sec.gov/api/xbrl/frames/dei/EntityCommonStockSharesOutstanding/shares/CY{y}Q{q}I.json")
            if raw is None:
                continue
            f = pd.DataFrame(__import__("json").loads(raw)["data"])
            out.append(f[["cik", "end", "val", "accn"]])
    d = pd.concat(out, ignore_index=True); d["end"] = pd.to_datetime(d.end)
    return d


def main(out: str = "data/discovery"):
    p = Path(out); p.mkdir(parents=True, exist_ok=True)
    for name, fn in (("shares", fetch_shares), ("form4", fetch_form4), ("f13d", fetch_13d), ("ftd", fetch_ftd)):
        f = p / f"{name}.parquet"
        if f.exists():
            print(name, "aus Cache"); continue
        t = time.time(); d = fn(); d.to_parquet(f, index=False)
        dc = "end" if name == "shares" else "date" if name == "ftd" else "filed"
        print(f"{name}: {len(d):,} Zeilen, {d[dc].min():%Y-%m-%d} bis {d[dc].max():%Y-%m-%d}, {time.time()-t:.0f} s", flush=True)
        print(d.groupby(d[dc].dt.year).size().to_dict(), flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
