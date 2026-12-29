# Decisions

Each entry: the choice and its best rival / what a trader attacks first / what was done.

**1. Trade at auctions, then repeat one day later**
- Rival: auction prices only. They are official and were really traded, by buyers.
- Attack: "You sold at the auction's own price, at 1 pm, and marked against a closing curve."
- Done: the same trades at the next close. The 10-year profit disappears, so that is the headline.

**2. Fees run until the reopening settles, not until it is auctioned**
- Rival: stop at the auction, when the price risk ends. My first version did this and gave 0.20 bp.
- Attack: "You bought the bond back, but you do not have it yet." The missing days are the most expensive ones.
- Done: corrected; the 10-year fee rises to 0.30 bp. A test locks it in.

**3. Fee: the New York Fed's lending auctions**
- Rival: special repo rates from a broker. Better, but not free.
- Attack: "Nobody outside the dealers borrows there." True, and stated in the README; it works against the trade.
- Done: days with no loan are charged the 5 bp minimum. Charging zero instead changes the 10-year fee by about 0.01 bp.

**4. Fair value: the Fed's published off-the-run curve**
- Rival: fit my own curve. It needs daily prices for every bond, which are not free to download in bulk.
- Attack: "That curve is wrong at 20 and 30 years." It is, by several bp.
- Done: results use the change in premium between two auctions a month apart, so a stable curve error cancels.

**5. Only 10-, 20- and 30-year bonds**
- Rival: all maturities. The 2-, 3-, 5- and 7-year are not reopened on schedule, so the same bond has no second auction price.
- Attack: "You picked the ones that work." All six possible trades are shown and most do not work.

**6. No fitted parameter**
- Rival: enter only when the premium is large. More profitable on paper, and a choice made after seeing the data.
- Done: every issue is traded. Results before and after 2018 are in `results/summary.csv`; neither half shows a next-day profit from launch to reopening.

**7. Carry is reported, not added to the profit**
- Rival: add it. Correct in principle: the hedge earns the premium as extra yield while the trade is on.
- Attack: "Where is your carry?" It is 0.05 bp per 10-year trade, against 0.30 bp of fee.
- Done: kept separate because it needs the level of the premium, which the Fed curve gets wrong at 20 and 30 years.

**8. Bootstrap over trades**
- Rival: a daily Sharpe ratio. The bond's own daily price is not free, so it would have to be invented.
- Done: trades of one maturity do not overlap within a holding period, so they are resampled one by one.
