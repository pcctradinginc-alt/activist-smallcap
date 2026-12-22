"""Bilanzdaten aus SEC-XBRL-Frames (kostenlos) -> funda.parquet: cik, tag, end, val."""
from __future__ import annotations
import json, sys
from datetime import date
from pathlib import Path
import pandas as pd

INSTANT = ("StockholdersEquity", "Assets", "CashAndCashEquivalentsAtCarryingValue")
ANNUAL = ("NetIncomeLoss", "NetCashProvidedByUsedInOperatingActivities")


def main(out="data/discovery"):
    from .fetch import get
    rows = []
    for tag in INSTANT + ANNUAL:
        for y in range(2009, date.today().year + 1):
            for per in ([f"CY{y}Q{q}I" for q in range(1, 5)] if tag in INSTANT else [f"CY{y}"]):
                raw = get(f"https://data.sec.gov/api/xbrl/frames/us-gaap/{tag}/USD/{per}.json")
                if raw:
                    rows.append(pd.DataFrame(json.loads(raw)["data"])[["cik", "end", "val"]].assign(tag=tag))
        print(tag, sum(len(r) for r in rows if r.tag.iloc[0] == tag), flush=True)
    d = pd.concat(rows, ignore_index=True); d["end"] = pd.to_datetime(d.end); d["val"] = d.val.astype(float)
    Path(out).mkdir(parents=True, exist_ok=True); d.to_parquet(Path(out) / "funda.parquet", index=False)


if __name__ == "__main__":
    main(*sys.argv[1:])
