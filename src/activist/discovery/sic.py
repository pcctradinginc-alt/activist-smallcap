"""Branchencode (SIC) je Emittent und Meldetag aus den kostenlosen SEC Financial Statement Data Sets -> sic.parquet: cik, filed, sic.
Je Jahr genügt das zweite Quartal (dort melden alle laufenden Emittenten) sowie das jüngste Paket."""
from __future__ import annotations
import io, re, sys, zipfile
from pathlib import Path
import pandas as pd

PAGE = "/data-research/sec-markets-data/financial-statement-data-sets"
# Zwölf Branchen nach Fama/French, vereinfacht über SIC-Bereiche; Rest = 11
GROUPS = [(0, [(6000, 6199), (6710, 6712)]), (1, [(6300, 6411)]), (2, [(6500, 6799), (6200, 6299)]), (3, [(2830, 2836), (8731, 8734)]),
          (4, [(3840, 3851), (8000, 8099), (5047, 5047), (5122, 5122)]), (5, [(1200, 1399), (2900, 2999)]), (6, [(4900, 4999)]),
          (7, [(7370, 7379), (3570, 3579), (3660, 3699), (3810, 3839), (4800, 4899)]), (8, [(5200, 5999), (5000, 5199), (7000, 7369), (7380, 7999)]),
          (9, [(100, 999), (2000, 2399), (2500, 2599), (2700, 2799), (3000, 3199), (3630, 3659), (3900, 3999)]),
          (10, [(1000, 1199), (1400, 1999), (2400, 2499), (2600, 2699), (2800, 2829), (2840, 2899), (3200, 3569), (3580, 3629), (3700, 3809), (4000, 4799)])]


def group(sic) -> int:
    for g, rs in GROUPS:
        if any(a <= sic <= b for a, b in rs):
            return g
    return 11


def parse(raw: bytes) -> pd.DataFrame:
    z = zipfile.ZipFile(io.BytesIO(raw)); n = next(x for x in z.namelist() if x.lower().endswith("sub.txt"))
    d = pd.read_csv(io.BytesIO(z.read(n)), sep="\t", dtype=str, encoding="latin-1", usecols=["cik", "sic", "filed"], quoting=3)
    d = pd.DataFrame({"cik": pd.to_numeric(d.cik, errors="coerce"), "filed": pd.to_datetime(d.filed, format="%Y%m%d", errors="coerce"),
                      "sic": pd.to_numeric(d.sic, errors="coerce")}).dropna()
    return d.astype({"cik": "int64", "sic": "int64"}).sort_values("filed").drop_duplicates(["cik", "sic"])


def main(out: str = "data/discovery"):
    from .fetch import BASE, get
    html = get(BASE + PAGE).decode("utf-8", "replace")
    fs = sorted({(m, h) for h in re.findall(r'href="([^"]+)"', html) for m in re.findall(r"(\d{4}q\d)[^/]*\.zip$", h)})
    if not fs:
        raise RuntimeError("keine Branchenpakete gefunden")
    parts = []
    for q, h in fs:
        if q.endswith("q2") or q == fs[-1][0]:
            d = parse(get(h if h.startswith("http") else BASE + h)); parts.append(d); print(q, len(d), flush=True)
    d = pd.concat(parts).sort_values("filed"); d = d[d.sic != d.groupby("cik").sic.shift()]          # nur Wechsel behalten
    Path(out).mkdir(parents=True, exist_ok=True); d.to_parquet(Path(out) / "sic.parquet", index=False); print(len(d), "Zeilen", d.cik.nunique(), "Emittenten")


if __name__ == "__main__":
    main(*sys.argv[1:])
