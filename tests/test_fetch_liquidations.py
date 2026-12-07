"""spine.fetch_liquidations against a fake API: one transaction that liquidates the same borrower twice.
Run: .venv/bin/python -m pytest -q tests"""
import spine.fetch_liquidations as fl


def event(ts, tx, log, user, repaid):
    return dict(txHash=tx, logIndex=log, timestamp=ts, blockNumber=ts, user={'address': user},
                data=dict(liquidator='0xliq', repaidAssets=repaid, seizedAssets=str(repaid * 10), badDebtAssets=0))


EVENTS = [event(100, '0xa', 3, '0xBob', 5), event(200, '0xb', 7, '0xBob', 6),
          event(200, '0xb', 9, '0xBob', 8), event(300, '0xc', 1, '0xAmy', 4)]


def fake_page(where):
    rows = [e for e in EVENTS if e['timestamp'] >= where.get('timestamp_gte', 0)
            and e['timestamp'] <= where.get('timestamp_lte', 10 ** 12)]
    return len(EVENTS), sorted(rows, key=lambda e: -e['timestamp'])[:1000]


def run(monkeypatch, saved):
    store = {'liquidations_cbETH': saved}
    monkeypatch.setattr(fl, 'page', fake_page)
    monkeypatch.setattr(fl, 'load', lambda name: store.get(name))
    monkeypatch.setattr(fl, 'save', lambda name, out: store.__setitem__(name, out))
    total, out = fl.fetch_market('cbETH')
    assert store['liquidations_cbETH'] is out
    return total, out


def test_two_liquidations_of_one_borrower_in_one_tx_are_both_kept(monkeypatch):
    total, out = run(monkeypatch, None)
    assert total == out['count'] == 4
    assert sorted(r['repaid_assets'] for r in out['items'] if r['tx'] == '0xb') == ['6', '8']


def test_rows_saved_without_a_log_index_trigger_a_full_refetch(monkeypatch):
    legacy = [dict(fl.row(e), log=None) for e in EVENTS[:2]]
    for r in legacy:
        del r['log']
    total, out = run(monkeypatch, {'items': legacy})
    assert out['count'] == 4 and all('log' in r for r in out['items'])


def test_incremental_merge_does_not_duplicate_saved_rows(monkeypatch):
    saved = {'items': [fl.row(e) for e in EVENTS]}
    total, out = run(monkeypatch, saved)
    assert out['count'] == total == 4
