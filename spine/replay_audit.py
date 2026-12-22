"""Offline cbBTC holdout audit. Run .venv/bin/python -m spine.replay_audit [Jun2026b]."""
import argparse
from collections import Counter
from math import isclose

import numpy as np

from spine.api import load
from spine.backtest import BAR_MIN, book_arrays, candles_for, capacity, lagged, oracle_end, real_path, simulate
from spine.calibrate import liquidations
from tools.response_check import compare


def check(name, value, expected):
    if not isclose(value, expected, abs_tol=1e-6):
        raise ValueError(f"{name}: {value} differs from {expected}")


def crossings(coll, debt, prices, row, responsive):
    """Independent full-close calculation for shallow paths. Verify against saved AB below."""
    limit, gap = row["lltv"], row["warn_gap"]
    minutes = np.zeros(len(debt), int)
    entered = np.zeros(len(debt), bool)
    balance = debt.copy()
    for price in prices:
        ltv = balance / (coll * price)
        entered |= ltv > limit
        warn = ~entered & (ltv > limit - gap)
        minutes[warn] += BAR_MIN
        act = warn & responsive & (minutes >= row["react_min"])
        balance[act] = (limit - 2 * gap) * coll[act] * price
        minutes[act] = 0
    return entered, minutes, balance


def audit(data, window):
    actual, fitted, off = {w: vals for w, *vals in compare(data)}[window]
    fit = data["calibrated"]
    row, = [r for r in data["runs"] if r.get("calib_window") == window
            and r["market"] == "cbBTC" and r["scenario"] == "AB"
            and r["resp_share"] == fit["resp_share"] and r["react_min"] == fit["react_min"]]
    if row["reshape"] or row["cure"] or row["close_target"] != 1 or row["realized_bad_debt_usd"]:
        raise ValueError("Expected an unreshaped full-close replay without bad debt")
    raw = load("book_cbBTC_" + row["book"])
    coll, debt, _, hashes = book_arrays(raw, "cbBTC", row["seed"])
    users = [p["user"].lower() for p in raw["positions"]
             if p["borrow_usd"] > 0 and int(p["collateral"]) > 0]
    check("unique opening wallets", len(set(users)), len(users))
    check("opening count", len(raw["positions"]), raw["count"])
    check("opening debt", sum(p["borrow_usd"] for p in raw["positions"]), raw["borrow_usd_total"])
    observed = Counter()
    events = liquidations("cbBTC", window)
    end = oracle_end(window, "cbBTC")
    for event in events:
        if not raw["as_of"] <= event["ts"] < end:
            raise ValueError("Liquidation outside replay horizon")
        observed[event["borrower"].lower()] += int(event["repaid_assets"]) / 1e6
    volume = load("calibration")["windows"][window]["cbBTC"]["volume"]
    check("events", len(events), volume["n"])
    check("borrowers", len(observed), volume["borrowers"])
    check("observed", sum(observed.values()), actual)
    check("calibration", actual, volume["repaid_usd"])
    candles = candles_for("cbBTC", row["window"])
    times = [c[0] for c in candles if raw["as_of"] <= c[0] < end]
    if times != list(range(raw["as_of"], end, BAR_MIN * 60)):
        raise ValueError("Incomplete or unordered five-minute path")
    path = real_path(candles, raw["as_of"], end)
    check("bars", len(path), row["steps"])
    prices = lagged(path, row["lag_bars"])
    # Only opening positions that can cross need a bar-by-bar calculation.
    risk = debt / (coll * prices.min()) > row["lltv"]
    args = coll[risk], debt[risk], prices, row
    crossed, minutes, opening = crossings(*args, False)
    paid, _, balance = crossings(*args, hashes[risk] < row["resp_share"])
    check("crossings", crossed.sum(), risk.sum())
    check("off", opening[crossed].sum(), off)
    check("fitted", balance[paid].sum(), fitted)
    check("entry debt", opening.sum(), row["at_risk_usd_at_trough"])
    check("fitted closures", paid.sum(), row["n_liquidated"])
    # Aggregate matches can conceal a different set of liquidated wallets.
    traced = np.zeros_like(debt)
    params = dict(row, base_eff=capacity(load("depth"), "cbBTC", row["lltv"], row))
    simulate((coll, debt, hashes), path, params, repayments=traced)
    if not np.array_equal(traced[risk] > 0, paid) or np.any(traced[~risk]):
        raise ValueError("Full queue disagrees on liquidated wallets")
    check("wallet repayments", traced.sum(), fitted)
    realized = np.array([observed[u] for u in users])
    missing = observed.keys() - set(users)
    enough = minutes >= row["react_min"]
    cohorts = [("Short warning", ~enough), ("Met, fit spared", enough & ~paid),
               ("Met, fit paid", enough & paid)]
    return dict(delay=row["react_min"], window=window, actual=actual, fitted=fitted, off=off,
                wallets=len(users), book=debt.sum(), market=raw["market_state"]["borrowAssetsUsd"],
                borrowers=len(observed), missing=len(missing), absent=sum(observed[u] for u in missing),
                never=realized[~risk].sum(), median=np.median(minutes),
                groups=[(name, mask.sum(), opening[mask].sum(), realized[risk][mask].sum(),
                         balance[mask & paid].sum())
                        for name, mask in cohorts])


def report(a):
    print(f"\ncbBTC / {a['window']}   USD   observed {a['actual']:,.0f}   "
          f"fit {a['fitted']:,.0f} ({a['fitted']/a['actual']:.3f}x)   "
          f"off {a['off']:,.0f} ({a['off']/a['actual']:.3f}x)")
    print(f"Eligible {a['wallets']:,} wallets, debt {a['book']:,.0f} "
          f"({a['book']/a['market']-1:+.3%} vs market). "
          f"Absent {a['missing']}/{a['borrowers']} liquidated wallets.")
    print(f"Median cumulative warning before first crossing (response off) {a['median']:g} min")
    print(f"Met = at least {a['delay']} min. Spared = no simulated liquidation.")
    print("Opening cohort    wallets   entry debt     observed       fitted")
    for name, amount in [("Absent", a["absent"]), ("Never crosses", a["never"])]:
        print(f"{name:16} {'-':>8} {'-':>12} {amount:12,.0f} {0:12}")
    for name, n, debt, actual, fitted in a["groups"]:
        print(f"{name:16} {n:8} {debt:12,.3f} {actual:12,.0f} {fitted:12,.0f}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("window", nargs="?", choices=["Jun2026b", "Nov2025"])
    selected = parser.parse_args().window
    data = load("backtest")
    for window in ([selected] if selected else ["Jun2026b", "Nov2025"]):
        report(audit(data, window))
