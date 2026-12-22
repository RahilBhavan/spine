"""Compare saved cbBTC calibration runs with borrower response switched off.

Run python3 tools/response_check.py from any directory. No network or refit.
"""
import json
from math import isclose
from pathlib import Path


def compare(data):
    fit = data["calibrated"]
    for label in fit["held_out_cbBTC"]:
        window, market = label.split()
        if label in fit["fit_on"] or market != "cbBTC":
            raise ValueError(f"Invalid held-out label: {label}")
        rows = [r for r in data["runs"] if r.get("calib_window") == window
                and r["market"] == market and r["scenario"] == "AB"]
        off, = [r for r in rows if r["resp_share"] == 0]
        on, = [r for r in rows if r["resp_share"] == fit["resp_share"]
               and r["react_min"] == fit["react_min"]]
        for key in ("book", "realized_repaid_usd", "lltv", "cap", "seed", "steps",
                    "warn_gap", "margin", "full_below_usd", "close_target", "beta",
                    "k_dex", "k_cex", "r", "lag_bars", "reshape", "cex_cap_usd",
                    "book_multiple", "hold_bars"):
            if on[key] != off[key]:
                raise ValueError(f"{label} differs on {key}")
        actual = on["realized_repaid_usd"]
        if not isclose(on["repaid_usd"] / actual, fit["ratios"][label]):
            raise ValueError(f"{label} disagrees with saved calibration")
        yield window, actual, on["repaid_usd"], off["repaid_usd"]


if __name__ == "__main__":
    path = Path(__file__).resolve().parents[1] / "data/backtest.json"
    print("Held-out cbBTC | observed USD | fitted / observed | response off / observed")
    for window, actual, fitted, off in compare(json.loads(path.read_text())):
        print(f"{window:14} | {actual:12,.0f} | {fitted/actual:17.3f} | {off/actual:23.3f}")
