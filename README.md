# Shorting new Treasuries: does the premium pay for the borrow?

A new Treasury costs more than older, similar ones. The textbook trade is to short the new bond and wait for the gap to
close. **Does the gap close by enough to pay the fee for borrowing the bond?**

## Answer: no, once you trade a day late

- **The borrow is a two-week problem.** Treasury sells more of the same 10-year a month after launch (a "reopening"). The fee
  to borrow the bond averages **101 bp** a year on the last day before that new supply settles, and **5.5 bp** the day it
  settles. The median is far lower, 35 bp: a few severe squeezes drive the average.
- **At auction prices the 10-year short looks good:** +1.41 bp of yield per trade after the fee, over 67 trades. On $100 million of bonds, about $120,000.
- **One day later it is gone:** at the next close the premium falls by 0.31 bp and the fee takes 0.30 bp. Nothing is left, before any bid-ask cost.
- **The risk is not small:** at next-day prices one trade typically swings by 2.8 bp (standard deviation) and the worst lost 8.0 bp,
  about $700,000 on $100 million.
- **The premium does not warn you about the fee.** Across the 67 issues, their rank correlation is 0.03: a more expensive new bond was not a
  costlier one to borrow. I checked this after seeing the main result, so treat it as a lead, not a proof.

![Borrowing fee and what is left of the trade](results/figure.png)

<!-- table:start -->
| Short held from, to | Trades | Fee paid | Left, auction prices | **Left, next day's close** |
|---|---|---|---|---|
| 10-year, new issue to 1st reopening | 67 | 0.30 | 1.41 (0.47 to 2.33) | **0.01** (-0.67 to 0.69) |
| 10-year, 1st to 2nd reopening | 67 | 0.09 | 0.58 (-0.23 to 1.39) | **0.16** (-0.30 to 0.62) |
| 20-year, new issue to 1st reopening | 26 | 0.43 | 0.05 (-1.04 to 1.14) | **0.41** (-0.55 to 1.33) |
| 20-year, 1st to 2nd reopening | 25 | 0.07 | 0.04 (-0.89 to 0.96) | **-0.11** (-0.68 to 0.38) |
| 30-year, new issue to 1st reopening | 67 | 0.04 | -0.65 (-1.99 to 0.57) | **-0.04** (-0.78 to 0.69) |
| 30-year, 1st to 2nd reopening | 67 | 0.03 | 0.08 (-1.05 to 1.31) | **0.25** (-0.31 to 0.84) |
<!-- table:end -->

bp of the bond's yield per trade, 95% bootstrap interval, auctions from January 2010 to October 2026. All six trades are shown;
only one interval excludes zero, and it does not survive the one-day delay. By period, one pocket does: the 10-year from first to
second reopening earned 0.87 bp in 2010-2017 at next-day prices, then lost 0.48 bp in 2018-2026.

## Method

1. **Premium.** Each auction yield is compared with the Federal Reserve's curve of older Treasuries, repriced on the bond's exact cash flows.
2. **Trade.** Short at one auction, buy back at the next auction of the same bond. No parameter was fitted.
3. **Fee.** What the New York Fed charged each day to lend that exact bond, paid until the reopening *settles*, since that is when the bond comes back.
   The fee plays the role of repo specialness: the interest a short gives up by lending cash against this bond instead of any Treasury.
4. **Stress.** Same trades at the next day's close, using Treasury's constant-maturity yield.

## Limits

- **The Fed's fee is not a client's fee.** Dealers bid for a limited amount; a hedge fund would probably pay more. If so, the answer is still no.
- **The hedge is a curve, not bonds.** A real trade also pays bid-ask on the older bonds it buys. This too makes the result worse.
- **The next-day test uses an index** of the newest 10-year yield, not the bond itself. Waiting for settlement days gives the same answer (`net_settle` in `results/summary.csv`).
- **Carry is left out.** The hedge yields more than the short, which adds about 0.05 bp per 10-year trade (`carry` in `results/summary.csv`). It does not change the answer.
- **Days without a loan** are charged the Fed's 5 bp minimum. On the peak day, 85% of the 10-year issues were lent.
- **The 20- and 30-year premium level is unreliable:** the Fed's curve fits that sector poorly. Only its change is used.

The premium and its link to repo were studied by [Krishnamurthy (2002)](https://www.johnhcochrane.com/s/krishnamurthy_bond_spread_jfe.pdf).
What is added here: the actual fee bond by bond, its timing around reopenings, and the one-day delay test, on 2010-2026 data.

## Run

```
pip install -r requirements.txt
python run.py          # downloads public data, about 1 minute, rebuilds every number above
python -m pytest -q
```

The pricing code reproduces Treasury's published price at 698 auctions to within 0.000002. Choices and their best
alternatives are in [DECISIONS.md](DECISIONS.md).

**Data:** [Treasury Fiscal Data API](https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/od/auctions_query),
[Federal Reserve Board yield curve](https://www.federalreserve.gov/data/nominal-yield-curve.htm),
[FRED constant-maturity yields](https://fred.stlouisfed.org/series/DGS10),
[New York Fed securities lending](https://www.newyorkfed.org/markets/desk-operations/securities-lending).
Lending fees: © 2026 Federal Reserve Bank of New York, content subject to the Terms of Use at newyorkfed.org. Averages and
trade results are my own calculations; the New York Fed does not endorse them. Raw files are downloaded, not redistributed here.
