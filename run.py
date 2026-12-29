#!/usr/bin/env python3
"""python run.py: download what is missing (about 1 minute), compute everything, write results/ and the README table."""
import json
import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from specialness import data, study

ROOT = Path(__file__).parent
BLUE, ORANGE, INK, MUTED, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e4e4e4"


def figure(ev, summ, path):
    plt.rcParams.update({"font.size": 9, "text.color": INK, "axes.labelcolor": MUTED,
                         "xtick.color": MUTED, "ytick.color": MUTED})
    fig, (l, r) = plt.subplots(1, 2, figsize=(10, 3.8), width_ratios=[1.35, 1])
    l.plot(ev.columns, ev.mean(), color=BLUE, lw=2, label="Average")
    l.plot(ev.columns, ev.median(), color=ORANGE, lw=2, label="Median")
    l.axvline(0, color=MUTED, lw=1, ls=":")
    l.annotate("new supply\nsettles", (0, 0.72), xycoords=("data", "axes fraction"), xytext=(5, 0),
               textcoords="offset points", fontsize=8, color=MUTED)
    l.legend(frameon=False, loc="upper left")
    l.set_ylim(0, None)
    l.set_title(f"Fee to borrow a new 10-year, {len(ev)} issues", loc="left", fontweight="bold", fontsize=10)
    l.set_xlabel("Lending days from settlement of the first reopening")
    l.set_ylabel("Fed lending fee, bp per year")
    s = summ[(summ["sample"] == "all") & (summ.leg == 0) & (summ.tenor == 10)].iloc[0]
    steps = (("net", MUTED, "Auction\nprices"), ("net_close", BLUE, "Same-day\nclose"),
             ("net_late_sale", BLUE, "Sell one\nday later"), ("net_next", BLUE, "Both one\nday later"))
    for x, (col, color, _) in enumerate(steps):
        r.vlines(x, s[f"{col}_lo"], s[f"{col}_hi"], color=color, lw=2)
        r.plot(x, s[col], "o", color=color, ms=7)
        r.annotate(f"{s[col]:+.2f}", (x, s[col]), xytext=(7, 5), textcoords="offset points", fontsize=9)
    r.axhline(0, color=MUTED, lw=0.8)
    r.set_xticks(range(len(steps)), [lab for *_, lab in steps])
    r.set_xlim(-0.4, len(steps) - 0.4)
    r.set_title("10-year short, left after the fee", loc="left", fontweight="bold", fontsize=10)
    r.set_ylabel("bp of yield per trade, 95% interval")
    for ax in (l, r):
        ax.spines[["top", "right"]].set_visible(False)
        ax.spines[["left", "bottom"]].set_color(GRID)
        ax.grid(axis="y", color=GRID, lw=0.6)
        ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main():
    raw, out = ROOT / "data" / "raw", ROOT / "results"
    out.mkdir(exist_ok=True)
    data.download(raw)
    fee, span = data.load_lending(raw)
    curve = data.load_curve(raw)
    a = study.add_premium(data.load_auctions(raw), curve)
    t = study.add_next_day(study.short_to_reopening(a, fee, span), data.load_closing_premium(raw, curve))
    t.to_csv(out / "trades.csv", index=False, float_format="%.4f")
    rows, res = [], {"first_auction": str(a.auction_date.min().date()), "last_auction": str(a.auction_date.max().date()),
                     "last_lending_day": str(fee.index[-1].date())}
    for (tenor, leg), g in t.groupby(["tenor", "leg"]):
        for lab, s in (("all", g), ("2010-2017", g[g.sold < "2018"]), ("2018-2026", g[g.sold >= "2018"])):
            if len(s) < 5:
                continue
            ci = {}
            for c in ("net", "net_close", "net_late_sale", "net_mixed", "net_next", "net_settle", "rebound"):
                ci[c], ci[c + "_lo"], ci[c + "_hi"] = study.mean_ci(s[c].dropna())
            rows.append({"tenor": tenor, "leg": leg, "sample": lab, "trades": len(s), "premium_sold": s.premium_sold.mean(),
                         "gain": s.gain.mean(), "gain_next": s.gain_next.mean(), "fee": s.fee.mean(), "fee_if_unlent_free": s.fee_low.mean(),
                         "fee_max": s.fee.max(), **ci, "share_positive_next": (s.net_next > 0).mean(),
                         "carry": s.carry.mean(), "sd_next": s.net_next.std(), "worst_next": s.net_next.min(),
                         **{f"usd_per_100m_{c}": (s[c] * s.dv01 * 1e6).mean() for c in ("net", "net_next", "fee")},
                         "rank_corr_premium_fee": s.premium_sold.rank().corr(s.fee.rank())})
    summ = pd.DataFrame(rows)
    summ.to_csv(out / "summary.csv", index=False, float_format="%.3f")
    ev = {}
    for tenor in (10, 20, 30):
        e, lent = study.around_reopening(a, fee, tenor)
        ev[tenor] = e
        pd.DataFrame({"mean": e.mean(), "median": e.median(), "p90": e.quantile(0.9), "share_above_50bp": (e > 50).mean(),
                      "share_lent": lent.mean()}).rename_axis("day").to_csv(out / f"fee_around_reopening_{tenor}y.csv",
                                                                           float_format="%.3f")
        res[f"{tenor}y"] = {"issues": len(e), "day_before_mean": e[-1].mean(), "day_before_median": e[-1].median(),
                            "settlement_day_mean": e[0].mean(), "share_above_50bp_day_before": (e[-1] > 50).mean(),
                            "share_lent_day_before": lent[-1].mean()}
    (out / "summary.json").write_text(json.dumps(res, indent=1, default=float))
    figure(ev[10], summ, out / "figure.png")
    L = ["| Short held from, to | Trades | Fee paid | Left, auction prices | Left, same-day close | Left, next day's close |", "|---|---|---|---|---|---|"]
    for r in summ[summ["sample"] == "all"].itertuples():
        L.append(f"| {r.tenor}-year, {'new issue to 1st reopening' if r.leg == 0 else '1st to 2nd reopening'} | {r.trades} "
                 f"| {r.fee:.2f} | {r.net:.2f} ({r.net_lo:.2f} to {r.net_hi:.2f}) | {r.net_close:.2f} ({r.net_close_lo:.2f} to {r.net_close_hi:.2f}) "
                 f"| {r.net_next:.2f} ({r.net_next_lo:.2f} to {r.net_next_hi:.2f}) |")
    readme = ROOT / "README.md"
    if readme.exists():
        s = re.sub(r"(<!-- table:start -->\n).*?(\n<!-- table:end -->)", lambda m: m[1] + "\n".join(L) + m[2],
                   readme.read_text(), flags=re.S)
        readme.write_text(s)
    print("\n".join(L))
    print(json.dumps(res, indent=1, default=float))
    print(summ[summ["sample"] != "all"].round(2).to_string())


if __name__ == "__main__":
    main()
