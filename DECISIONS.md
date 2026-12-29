# Design notes

**Auction prices flatter the trade.** They are the official prices of a new Treasury, but nobody can sell short at the auction's
own yield, and the auction is at 1 pm while the Fed's curve is a closing curve. So every trade is also run on a closing index, the
same day and the next day. The 10-year profit is mostly gone by the same-day close, so the delay alone does not explain it.

**No mixed prices.** Selling at the close and buying back at the auction yield would be the closest to what a desk can do, and it looks
profitable: 1.12 bp after the fee (`net_mixed`). I do not count it, because it subtracts an auction yield from an index, and a
constant gap between the two would show up as profit. Checking it needs prices of the bond itself.

**The fee stops when the reopening settles.** Buying the bond back at the reopening auction ends the price risk, not the loan:
the bond only arrives a few days later, and those are the most expensive days to borrow it. Stopping at the auction gives a
10-year fee of 0.20 bp; counting to settlement gives 0.30 bp. A test covers this.

**Fees come from the New York Fed's lending auctions.** Special repo rates from a broker would be better, but they are not free.
Only dealers can borrow from the Fed, so a fund's cost is probably higher. Days when the Fed lent nothing are charged its 5 bp
minimum; charging zero moves the 10-year fee by about 0.01 bp.

**Fair value is the Fed's published curve.** Fitting my own would need daily prices for every bond. The Fed's curve is off by
several bp at 20 and 30 years, so the results only use the change in premium over about a month, where a stable error cancels.
Carry depends on the level, so it is reported next to the profit instead of being added to it.

**Nothing is selected.** Every 10-, 20- and 30-year issue is traded, whatever its premium. Shorter maturities are left out
because they are not reopened on a schedule, so they have no second auction price. Entering only when the premium is large would
have been a rule chosen after seeing the data.

The intervals come from resampling whole trades. A daily Sharpe ratio would need the bond's own daily price, which I do not have.
