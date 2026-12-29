"""Vectorised Treasury bond maths. Dates are integer days since 1970-01-01.

Conventions: actual/actual semi-annual coupons, end-of-month rule, street-convention yield.
"""
import calendar
from datetime import date

import numpy as np
import pandas as pd

BIG = 10**7
EPOCH = date(1970, 1, 1).toordinal()


def to_int(x):
    return pd.to_datetime(x).values.astype("datetime64[D]").astype("int64")


def _month_shift(d, months, eom):
    m = d.year * 12 + d.month - 1 + months
    y, m = divmod(m, 12)
    last = calendar.monthrange(y, m + 1)[1]
    return date(y, m + 1, last if eom else min(d.day, last))


def _schedule(dated, first_coupon, maturity):
    """Quasi-coupon dates from the period containing `dated` through maturity."""
    eom = maturity.day == calendar.monthrange(maturity.year, maturity.month)[1]
    out, k = [maturity], 0
    while out[-1] > dated:
        k += 1
        out.append(_month_shift(maturity, -6 * k, eom))
    return out[::-1]


class BondSet:
    """Cash flows of N fixed-coupon Treasuries in padded matrices."""

    def __init__(self, coupon, dated, first_coupon, maturity):
        n = len(coupon)
        self.coupon = np.asarray(coupon, float)
        rows = [_schedule(d, f, m) for d, f, m in zip(dated, first_coupon, maturity)]
        width = max(map(len, rows))
        self.dates = np.full((n, width), BIG)     # quasi-coupon dates, first is <= dated
        self.pay = np.zeros((n, width))           # cash paid per 100 face on that date
        self.base = np.zeros((n, width))          # accrued just after each quasi date
        self.dated = np.array([d.toordinal() - EPOCH for d in dated])
        self.maturity = np.array([m.toordinal() - EPOCH for m in maturity])
        for i, r in enumerate(rows):
            q = np.array([d.toordinal() - EPOCH for d in r])
            self.dates[i, :len(q)] = q
            first = first_coupon[i].toordinal() - EPOCH
            accr, half = 0.0, self.coupon[i] / 2
            # Coupons on weekends are paid next business day without interest; timing ignored.
            for k in range(1, len(q)):
                start = max(q[k - 1], self.dated[i])
                accr += half * (q[k] - start) / (q[k] - q[k - 1])
                if q[k] >= first - 5 or k == len(q) - 1:
                    self.pay[i, k], accr = accr, 0.0
                self.base[i, k] = accr
            self.pay[i, len(q) - 1] += 100.0

    def at(self, idx, settle):
        return BondView(self, np.asarray(idx), settle)


class BondView:
    """The subset `idx` of a BondSet seen from one settlement date."""

    def __init__(self, bs, idx, settle):
        self.idx, self.settle = idx, settle
        D, self.pay = bs.dates[idx], bs.pay[idx]
        k = (D <= settle).sum(1)                       # index of next quasi date
        r = np.arange(len(idx))
        if (k == 0).any() or (D[r, np.minimum(k, D.shape[1] - 1)] == BIG).any():
            raise ValueError("settlement outside bond life")
        prev, nxt = D[r, k - 1], D[r, k]
        start = np.maximum(prev, bs.dated[idx])
        self.accrued = bs.base[idx, k - 1] + bs.coupon[idx] / 2 * np.maximum(settle - start, 0) / (nxt - prev)
        w = (nxt - settle) / (nxt - prev)
        width = D.shape[1]
        self.live = (D > settle) & (D < BIG)
        self.expo = (w - k)[:, None] + np.arange(width)[None, :]   # periods to each flow
        self.cf = np.where(self.live, self.pay, 0.0)
        self.expo = np.where(self.live, self.expo, 0.0)
        self.days = np.where(self.live, D - settle, 0)
        self.ttm = (bs.maturity[idx] - settle) / 365.25

    def price(self, y):
        """Dirty price from street yield y (decimal)."""
        return (self.cf * np.exp(-self.expo * np.log1p(np.asarray(y) / 2)[:, None])).sum(1)

    def yld(self, dirty, y0=None):
        """Street yield from dirty price, Newton."""
        y = np.full(len(self.idx), 0.03) if y0 is None else np.array(y0, float)
        for _ in range(30):
            pv = self.cf * np.exp(-self.expo * np.log1p(y / 2)[:, None])
            f = pv.sum(1) - dirty
            df = -(pv * self.expo).sum(1) / 2 / (1 + y / 2)
            step = np.clip(f / df, -0.05, 0.05)
            y = y - step
            if np.abs(step).max() < 1e-12:
                break
        return y

    def dv01(self, y):
        """Price points per 100 face lost for +1bp in yield (positive number)."""
        pv = self.cf * np.exp(-self.expo * np.log1p(y / 2)[:, None])
        return (pv * self.expo).sum(1) / 2 / (1 + y / 2) * 1e-4

    def curve_price(self, zero):
        """Dirty price off `zero`, a function from years to a continuously compounded rate."""
        t = self.days / 365.25
        return (self.cf * np.exp(-zero(t) * t)).sum(1)
