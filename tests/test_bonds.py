from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from specialness.bonds import BondSet, to_int

RAW = Path(__file__).parent / "fixtures"


def one(c, dated, first, mat):
    return BondSet([c], [dated], [first], [mat])


def d2i(d):
    return int(to_int([d])[0])


def test_reproduces_official_auction_prices():
    """Real data: price from the auction's high yield must equal Treasury's published price."""
    a = pd.read_csv(RAW / "auctions.csv", dtype=str, na_values=["null"])
    a = a[(a.inflation_index_security != "Yes") & (a.floating_rate != "Yes") & (a.callable != "Yes")
          & (a.first_int_period == "Normal") & (a.reopening == "No") & (a.auction_date >= "2008")
          & a.price_per100.notna() & a.high_yield.notna() & (a.issue_date == a.dated_date)]
    assert len(a) > 650
    dt = lambda c: pd.to_datetime(a[c]).dt.date.tolist()
    bs = BondSet(a.int_rate.astype(float), dt("dated_date"), dt("first_int_payment_date"), dt("maturity_date"))
    err = []
    for i, (iss, y, p) in enumerate(zip(a.issue_date, a.high_yield.astype(float), a.price_per100.astype(float))):
        v = bs.at([i], d2i(iss))
        err.append(v.price(np.array([y / 100]))[0] - v.accrued[0] - p)
    assert np.abs(err).max() < 2e-6                       # published to six decimals


def test_reopening_accrued_matches_official():
    a = pd.read_csv(RAW / "auctions.csv", dtype=str, na_values=["null"])
    a = a[(a.inflation_index_security != "Yes") & (a.floating_rate != "Yes") & (a.reopening == "Yes")
          & (a.auction_date >= "2010") & a.accrued_int_per1000.notna() & a.original_dated_date.notna()
          & (a.original_dated_date < a.issue_date)]
    a = a[a.accrued_int_per1000.astype(float) > 0]
    assert len(a) > 200
    dt = lambda c: pd.to_datetime(a[c]).dt.date.tolist()
    # The file gives the NEXT coupon for a reopening, so the original regular first coupon is rebuilt.
    first = [(pd.Timestamp(d) + pd.DateOffset(months=6)).date() for d in dt("original_dated_date")]
    bs = BondSet(a.int_rate.astype(float), dt("original_dated_date"), first, dt("maturity_date"))
    got = np.array([bs.at([i], d2i(s)).accrued[0] for i, s in enumerate(a.issue_date)]) * 10
    assert np.median(np.abs(got - a.accrued_int_per1000.astype(float))) < 1e-5
    assert (np.abs(got - a.accrued_int_per1000.astype(float)) < 1e-4).all()


def test_yield_round_trip_and_dv01():
    bs = one(4.25, date(2015, 5, 15), date(2015, 11, 15), date(2045, 5, 15))
    v = bs.at([0], d2i("2020-02-03"))
    p = v.price(np.array([0.021]))
    assert v.yld(p)[0] == pytest.approx(0.021, abs=1e-12)
    fd = (v.price(np.array([0.02095])) - v.price(np.array([0.02105])))[0] / 1.0
    assert v.dv01(np.array([0.021]))[0] == pytest.approx(fd, rel=1e-5)


def test_dirty_price_is_continuous_through_a_coupon():
    bs = one(6.0, date(2010, 1, 31), date(2010, 7, 31), date(2020, 1, 31))
    s = d2i("2012-07-31")
    a, b = bs.at([0], s - 1), bs.at([0], s)
    drop = a.price(np.array([0.03]))[0] - b.price(np.array([0.03]))[0]
    assert drop == pytest.approx(3.0, abs=0.02)
    assert b.accrued[0] == 0


def test_end_of_month_rule_and_short_first_coupon():
    bs = one(4.0, date(2020, 3, 16), date(2020, 6, 30), date(2022, 6, 30))
    assert d2i("2021-12-31") in bs.dates[0]
    q = (d2i("2020-06-30") - d2i("2020-03-16")) / (d2i("2020-06-30") - d2i("2019-12-31"))
    assert bs.pay[0, 1] == pytest.approx(2.0 * q)
