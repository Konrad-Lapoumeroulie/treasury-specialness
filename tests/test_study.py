import numpy as np
import pandas as pd
import pytest

from specialness import study
from specialness.data import zero_curve

DAYS = pd.to_datetime(["2020-02-14", "2020-02-18", "2020-02-19", "2020-02-20"])
SPAN = np.array([4, 1, 1, 1])                                  # Friday before a long weekend: 4 days
FEE = pd.DataFrame({"A": [5.0, np.nan, 100.0, 300.0]}, index=DAYS)
FLAT = pd.Series({"BETA0": 3.0, "BETA1": 0.0, "BETA2": 0.0, "BETA3": 0.0, "TAU1": 1.0, "TAU2": 5.0})


def test_fee_cost_by_hand():
    # held 14 Feb to 20 Feb: 5bp x 4 days, unlent day at the 5bp minimum, 100bp x 1; the 300bp day is not paid
    got = study.fee_cost(FEE, SPAN, "A", DAYS[0], DAYS[3], dirty=100.0, dv01=0.08)
    assert got == pytest.approx((5 * 4 + 5 + 100) / 360 / 1e4 * 100 / 0.08)
    low = study.fee_cost(FEE, SPAN, "A", DAYS[0], DAYS[3], 100.0, 0.08, unlent=0.0)
    assert low == pytest.approx((5 * 4 + 100) / 360 / 1e4 * 100 / 0.08)


def test_bond_never_lent_pays_the_minimum():
    assert study.fee_cost(FEE, SPAN, "Z", DAYS[0], DAYS[2], 100.0, 0.08) == pytest.approx(25 / 360 / 1e4 * 100 / 0.08)


def auction(sale, day, settle, y):
    d = pd.Timestamp
    return {"cusip": "A", "tenor": 10, "sale": sale, "auction_date": d(day), "issue_date": d(settle), "int_rate": 3.0,
            "high_yield": y, "orig_dated_date": d("2020-02-15"), "orig_first_int_payment_date": d("2020-08-15"),
            "maturity_date": d("2030-02-15")}


def test_premium_sign_and_size():
    """On a flat 3% continuous curve the fair semi-annual yield is 2*(exp(.015)-1)."""
    fair = 200 * np.expm1(0.015)
    a = pd.DataFrame([auction(0, "2020-02-12", "2020-02-18", fair - 0.05)])
    curve = pd.DataFrame([FLAT], index=[pd.Timestamp("2020-02-12")])
    assert study.add_premium(a, curve).premium[0] == pytest.approx(5.0, abs=0.05)


def test_trade_pays_fees_until_the_reopening_settles():
    """The squeeze days between the reopening auction and its settlement belong to the short."""
    a = pd.DataFrame([auction(0, "2020-02-12", "2020-02-14", 3.0), auction(1, "2020-02-18", "2020-02-20", 3.0)])
    a["premium"], a["dirty"], a["dv01"] = [6.0, 2.0], 100.0, 0.08
    t = study.short_to_reopening(a, FEE, SPAN)
    assert len(t) == 1 and t.gain[0] == 4.0
    assert t.fee[0] == pytest.approx(125 / 360 / 1e4 * 100 / 0.08)
    assert t.net[0] == pytest.approx(t.gain[0] - t.fee[0])


def test_carry_by_hand():
    # 5bp more yield for 73 days on a 100 price is 0.01 points; at 0.08 points per bp that is 0.125 bp
    assert study.hedge_carry(5.0, 73, 100.0, 0.08) == pytest.approx(0.125)


def test_event_window_is_centred_on_settlement():
    a = pd.DataFrame([auction(0, "2020-02-12", "2020-02-14", 3.0), auction(1, "2020-02-18", "2020-02-19", 3.0)])
    e, lent = study.around_reopening(a, FEE, 10, before=2, after=1)
    assert list(e.loc["A"]) == [5.0, 5.0, 100.0, 300.0]
    assert list(lent.loc["A"]) == [True, False, True, True]


def test_svensson_matches_the_feds_own_yield():
    """Real published row, 17 Dec 2026: parameters must give back SVENY10."""
    row = pd.read_csv(__file__.replace("test_study.py", "fixtures/curve_row.csv")).iloc[0]
    assert zero_curve(row)(10.0) * 100 == pytest.approx(row.SVENY10, abs=1e-4)


def test_next_day_uses_the_close_after_each_auction():
    closing = pd.DataFrame({10: [9.0, 7.0, 6.0, 1.0, 0.5]}, index=pd.to_datetime(
        ["2020-02-12", "2020-02-13", "2020-02-14", "2020-02-18", "2020-02-19"]))
    t = pd.DataFrame({"tenor": [10], "sold": pd.to_datetime(["2020-02-12"]), "bought": pd.to_datetime(["2020-02-14"]),
                      "issued": pd.to_datetime(["2020-02-13"]), "returned": pd.to_datetime(["2020-02-19"]), "fee": [0.5],
                      "premium_bought": [2.0]})
    r = study.add_next_day(t, closing).iloc[0]
    assert (r.gain_next, r.net_next, r.gain_settle) == (6.0, 5.5, 6.5)
    assert (r.gain_close, r.gain_late_sale, r.rebound) == (3.0, 1.0, -5.0)
    assert r.net_mixed == 4.5
