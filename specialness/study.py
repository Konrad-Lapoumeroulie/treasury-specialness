"""Premium of new issues, the fee to short them, and what is left of the trade."""
import numpy as np
import pandas as pd

from .bonds import BondSet, to_int
from .data import zero_curve

MIN_FEE = 5.0          # bp: the Fed's minimum fee, charged here on days it did not lend the bond


def add_premium(a, curve):
    """bp by which the auction yield sits BELOW the Fed's off-the-run curve (positive = expensive)."""
    a = a[a.auction_date.isin(curve.index)].reset_index(drop=True)
    d = lambda c: a[c].dt.date.tolist()
    bs = BondSet(a.int_rate, d("orig_dated_date"), d("orig_first_int_payment_date"), d("maturity_date"))
    rows = []
    for i, (day, settle, y) in enumerate(zip(a.auction_date, to_int(a.issue_date), a.high_yield / 100)):
        v = bs.at([i], settle)
        fair = v.yld(v.curve_price(zero_curve(curve.loc[day])))[0]
        yy = np.array([y])
        rows.append(((fair - y) * 1e4, v.price(yy)[0], v.dv01(yy)[0]))
    a[["premium", "dirty", "dv01"]] = rows
    return a


def fee_cost(fee, span, cusip, start, end, dirty, dv01, unlent=MIN_FEE):
    """Fees paid on a short held from settlement `start` to settlement `end`, in bp of the bond's yield."""
    k = (fee.index >= start) & (fee.index < end)
    f = fee[cusip].to_numpy()[k] if cusip in fee else np.full(k.sum(), np.nan)
    paid = np.where(np.isfinite(f), f, unlent) * span[k]              # bp x days
    return float(paid.sum() / 360 / 1e4 * dirty / dv01)


def hedge_carry(premium, days, dirty, dv01):
    """Yield earned on the hedge above the yield paid on the short, in bp of the bond's yield. Same DV01 on both legs."""
    return premium / 1e4 * dirty * days / 365 / dv01


def short_to_reopening(a, fee, span):
    """Sell the bond at one auction, buy it back at its next one. Both legs settle on issue dates.

    gain = fall in premium. Fees run to the reopening's SETTLEMENT: that is when the bond comes back.
    """
    rows = []
    for (cusip, tenor), g in a.groupby(["cusip", "tenor"]):
        g = g.set_index("sale")
        for s in (0, 1):
            if s not in g.index or s + 1 not in g.index:
                continue
            p, q = g.loc[s], g.loc[s + 1]
            if (q.auction_date - p.auction_date).days > 45:
                continue
            args = fee, span, cusip, p.issue_date, q.issue_date, p.dirty, p.dv01
            rows.append({"cusip": cusip, "tenor": tenor, "leg": s, "sold": p.auction_date, "bought": q.auction_date,
                         "issued": p.issue_date, "returned": q.issue_date, "premium_sold": p.premium, "premium_bought": q.premium,
                         "dv01": p.dv01,
                         "carry": hedge_carry(p.premium, (q.issue_date - p.issue_date).days, p.dirty, p.dv01),
                         "gain": p.premium - q.premium, "fee": fee_cost(*args), "fee_low": fee_cost(*args, unlent=0.0)})
    t = pd.DataFrame(rows).sort_values(["tenor", "leg", "sold"]).reset_index(drop=True)
    t["net"] = t.gain - t.fee
    return t


def _next_close(p, days, skip=1):
    """Value `skip` observations after each date; NaN past the end."""
    i = p.index.searchsorted(days) + skip
    return np.where(i < len(p), p.to_numpy()[np.minimum(i, len(p) - 1)], np.nan)


def add_next_day(t, closing):
    """Same trades priced on a closing index instead of the auction price.

    `gain_close`: both legs at the close of the auction day. `gain_late_sale`: only the sale waits for the next close.
    `gain_next`: both legs wait for the next close.

    Delivery dates, and so fees, do not change. Uses an index of the on-the-run yield, not the bond itself.
    `gain_settle` waits for each settlement day, when the index surely refers to the new bond.
    """
    t = t.copy()
    for tenor, g in t.groupby("tenor"):
        p = closing[tenor].dropna()
        t.loc[g.index, "gain_close"] = _next_close(p, g.sold, 0) - _next_close(p, g.bought, 0)
        t.loc[g.index, "gain_late_sale"] = _next_close(p, g.sold) - _next_close(p, g.bought, 0)
        t.loc[g.index, "gain_mixed"] = _next_close(p, g.sold) - g.premium_bought      # index minus auction: see DECISIONS.md
        t.loc[g.index, "gain_next"] = _next_close(p, g.sold) - _next_close(p, g.bought)
        t.loc[g.index, "gain_settle"] = _next_close(p, g.issued, 0) - _next_close(p, g.returned, 0)
    for c in ("close", "late_sale", "mixed", "next", "settle"):
        t[f"net_{c}"] = t[f"gain_{c}"] - t.fee
    t["rebound"] = t.gain_late_sale - t.gain_next          # rise in premium the day after the buy-back auction
    return t


def around_reopening(a, fee, tenor, before=20, after=10):
    """Fee by lending day around the settlement of the FIRST reopening (day 0). One row per issue."""
    out, seen = {}, {}
    for cusip, g in a[a.tenor == tenor].groupby("cusip"):
        g = g.set_index("sale")
        if 0 not in g.index or 1 not in g.index or (g.issue_date[1] - g.issue_date[0]).days > 45:
            continue
        i = fee.index.searchsorted(g.issue_date[1])
        if i < before or i + after >= len(fee) or fee.index[i] != g.issue_date[1]:
            continue
        f = fee[cusip].to_numpy()[i - before:i + after + 1] if cusip in fee else np.full(before + after + 1, np.nan)
        out[cusip], seen[cusip] = np.where(np.isfinite(f), f, MIN_FEE), np.isfinite(f)
    cols = range(-before, after + 1)
    return pd.DataFrame(out, index=cols).T, pd.DataFrame(seen, index=cols).T


def mean_ci(x, n=10000, seed=0):
    """Mean with a 95% bootstrap interval. Trades of one tenor do not overlap within a leg."""
    x = np.asarray(x, float)
    m = x[np.random.default_rng(seed).integers(0, len(x), (n, len(x)))].mean(1)
    return float(x.mean()), float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))
