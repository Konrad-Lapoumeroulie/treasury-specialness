"""Public data only. Raw files are cached in data/raw and are not committed."""
import io
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import requests

AUCTIONS = "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/od/auctions_query"
LENDING = "https://markets.newyorkfed.org/api/seclending/all/results/details/search.json?startDate={}&endDate={}"
CURVE = "https://www.federalreserve.gov/data/yield-curve-tables/feds200628.csv"
FIELDS = ("cusip,security_type,security_term,original_security_term,auction_date,issue_date,dated_date,"
          "original_dated_date,maturity_date,first_int_payment_date,int_rate,callable,"
          "inflation_index_security,floating_rate,reopening,first_int_period,high_yield,price_per100,"
          "accrued_int_per1000")
CMT = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS{}"
PARAMS = ["BETA0", "BETA1", "BETA2", "BETA3", "TAU1", "TAU2"]
PAR = ["SVENPY10", "SVENPY20", "SVENPY30"]
REOPENED = (10, 20, 30)                       # the tenors Treasury reopens on schedule
START = "2010-01-01"


def _get(url, **kw):
    for k in range(4):
        r = requests.get(url, timeout=90, **kw)
        if r.status_code == 200:
            return r
        time.sleep(2 ** k)
    r.raise_for_status()
    raise RuntimeError(f"unexpected status {r.status_code}: {url}")


def download(raw, end=None):
    raw.mkdir(parents=True, exist_ok=True)
    end = pd.Timestamp(end or pd.Timestamp.today().normalize())
    if not (raw / "auctions.csv").exists():
        rows, page = [], 1
        while True:
            d = _get(AUCTIONS, params={"fields": FIELDS, "filter": "security_type:in:(Note,Bond)",
                                       "sort": "auction_date,cusip", "page[size]": 1000, "page[number]": page}).json()
            rows += d["data"]
            if page >= d["meta"]["total-pages"]:
                break
            page += 1
        pd.DataFrame(rows).to_csv(raw / "auctions.csv", index=False)
    if not (raw / "curve.csv").exists():
        text = _get(CURVE).text
        body = text[text.index("\nDate,") + 1:]
        pd.read_csv(io.StringIO(body))[["Date"] + PARAMS + PAR + ["SVENY10"]].to_csv(raw / "curve.csv", index=False)
    if not (raw / "cmt.csv").exists():
        c = [pd.read_csv(io.StringIO(_get(CMT.format(t)).text), index_col=0) for t in REOPENED]
        pd.concat(c, axis=1).rename_axis("Date").to_csv(raw / "cmt.csv")
    if not (raw / "lending.csv").exists():
        def month(p):
            ops = _get(LENDING.format(p.start_time.date(), min(p.end_time, end).date())).json()["seclending"]["operations"]
            return [(o["operationDate"], o["maturityDate"], d["cusip"], d.get("weightedAverageRate"), d.get("parAmtAccepted"))
                    for o in ops if o["operationType"] == "Securities Lending" for d in o.get("details", [])]
        with ThreadPoolExecutor(3) as ex:
            rows = [x for part in ex.map(month, pd.period_range(START, end, freq="M")) for x in part]
        pd.DataFrame(rows, columns=["date", "back", "cusip", "fee", "par"]).to_csv(raw / "lending.csv", index=False)


def load_auctions(raw):
    """Every auction since 2010 of nominal fixed-coupon notes and bonds, with the bond's own schedule."""
    a = pd.read_csv(raw / "auctions.csv", dtype=str, na_values=["null", "N/A"])
    a = a[(a.inflation_index_security != "Yes") & (a.floating_rate != "Yes") & (a.callable != "Yes")
          & a.int_rate.notna() & a.high_yield.notna()]
    for c in ("auction_date", "issue_date", "maturity_date", "first_int_payment_date", "dated_date"):
        a[c] = pd.to_datetime(a[c])
    a = a.sort_values(["cusip", "auction_date"])
    first = a.groupby("cusip").first()                       # a reopening quotes the NEXT coupon, not the first
    a = a.join(first[["dated_date", "first_int_payment_date", "auction_date"]]
               .rename(columns=lambda c: "orig_" + c), on="cusip")
    a["sale"] = a.groupby("cusip").cumcount()                # 0 = new issue, 1 = first reopening, ...
    years = (a.maturity_date - a.orig_dated_date).dt.days / 365.25
    a["tenor"] = years.round().astype(int)
    a[["int_rate", "high_yield"]] = a[["int_rate", "high_yield"]].astype(float)
    return a[(a.orig_auction_date >= START) & a.tenor.isin([2, 3, 5, 7, 10, 20, 30])].reset_index(drop=True)


def load_curve(raw):
    g = pd.read_csv(raw / "curve.csv", parse_dates=["Date"]).set_index("Date")
    return g.apply(pd.to_numeric, errors="coerce").dropna(subset=PARAMS)


def load_closing_premium(raw, curve):
    """bp by which Treasury's closing on-the-run yield (constant maturity) sits below the same off-the-run curve."""
    c = pd.read_csv(raw / "cmt.csv", parse_dates=["Date"]).set_index("Date").apply(pd.to_numeric, errors="coerce")
    return pd.DataFrame({t: (curve[f"SVENPY{t}"] - c[f"DGS{t}"]) * 100 for t in REOPENED}).dropna(how="all")


def load_lending(raw):
    """Fee in bp (rows: lending days, columns: CUSIPs) and calendar days each loan lasts.

    Two operations on one day: par-weighted average. 'N/A' fees (nothing lent) become missing.
    """
    s = pd.read_csv(raw / "lending.csv", na_values=["N/A", '"N/A"'], dtype={"cusip": str})
    s["fee"], s["par"] = pd.to_numeric(s.fee, errors="coerce"), pd.to_numeric(s.par, errors="coerce")
    for c in ("date", "back"):
        s[c] = pd.to_datetime(s[c])
    span = (s.groupby("date").back.max() - s.groupby("date").back.max().index).dt.days
    s = s[s.fee.notna() & (s.par > 0)]
    s["w"] = s.fee * s.par
    g = s.groupby(["date", "cusip"])[["w", "par"]].sum()
    fee = (g.w / g.par * 100).unstack().reindex(span.index)
    return fee, span.to_numpy()


def zero_curve(p):
    """Svensson zero rate (decimal, continuous) from the Fed's published parameters."""
    b0, b1, b2, b3, t1, t2 = (float(p[k]) for k in PARAMS)

    def z(t):
        t = np.maximum(np.asarray(t, float), 1e-4)
        x, y = t / t1, t / t2
        h, k = (1 - np.exp(-x)) / x, (1 - np.exp(-y)) / y
        return (b0 + b1 * h + b2 * (h - np.exp(-x)) + b3 * (k - np.exp(-y))) / 100
    return z
