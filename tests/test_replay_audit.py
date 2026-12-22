import numpy as np
import pytest

from spine.api import load
from spine.replay_audit import audit, crossings


@pytest.mark.parametrize("window, missing, median, spared", [
    ("Jun2026b", 0, 2780, 9921550),
    ("Nov2025", 4, 2290, 6694333),
])
def test_saved_repayment_split(window, missing, median, spared):
    result = audit(load("backtest"), window)
    assert result["missing"] == missing
    assert result["median"] == median
    short, spared_group, paid = result["groups"]
    assert round(spared_group[3]) == spared
    assert spared_group[4] == 0
    assert paid[4] == pytest.approx(result["fitted"])
    assert sum(g[2] for g in result["groups"]) == pytest.approx(result["off"])
    observed = result["absent"] + result["never"] + sum(g[3] for g in result["groups"])
    assert observed == pytest.approx(result["actual"], abs=1e-6)


def test_synthetic_cumulative_warning_stops_at_first_crossing():
    # Synthetic boundary case. Healthy bars pause the clock, later warnings do not count.
    args = (np.ones(2), np.array([85., 90.]), [100, 120, 100, 98, 100],
            dict(lltv=.86, warn_gap=.06, react_min=10))
    entered, minutes, debt = crossings(*args, False)
    assert entered.tolist() == [True, True]
    assert minutes.tolist() == [10, 0]
    assert debt.tolist() == [85, 90]
    entered, _, debt = crossings(*args, True)
    assert entered.tolist() == [False, True]
    assert debt.tolist() == [74, 90]


def test_frozen_dashboard_matches_replay():
    from pathlib import Path
    from spine.response_scores import dashboard_data
    assert (Path(__file__).parents[1] / 'site/replay-data.js').read_text() == dashboard_data()


def test_separate_november_window_uses_queue():
    from spine.response_scores import scores
    fit, faster, off = scores('Nov2025a')
    assert round(fit[2]) == 6350736
    assert round(fit[3]) == 118893897
    assert faster[1:] == pytest.approx(fit[1:])
    assert off[2] > fit[2] and off[3] > fit[3]


def test_synthetic_history_cutoff_and_tx_check():
    from spine.borrower_audit import reconcile
    # Synthetic timestamps and wallet. A deposit at the crossing is too late.
    def event(t, kind, **data):
        return dict(timestamp=t, blockNumber=t, type=kind, user=dict(address='U00012'),
                    txHash='T00041', data=data)
    records = [event(1, 'Borrow', shares=1000000), event(1, 'SupplyCollateral', assets=2),
               event(3, 'SupplyCollateral', assets=1), event(4, 'Liquidation', repaidAssets=20)]
    events = [dict(borrower='u00012', tx='t00041', ts=4, repaid_assets=20)]
    positions = {'u00012': dict(borrow_usd=1, collateral='2')}
    args = positions, 1, events, list(positions), records, 1
    assert reconcile(*args, {'u00012': 3})['early_wallets'] == 0
    assert reconcile(*args, {'u00012': 4})['early_debt'] == 1
    events[0]['repaid_assets'] = 21
    with pytest.raises(ValueError, match='Liquidation mismatch'):
        reconcile(*args, {'u00012': 4})
