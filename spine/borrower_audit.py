"""Fetch public transaction histories for crossing or liquidated cbBTC wallets only."""
import argparse
import json
from collections import Counter
from math import isclose

import numpy as np

from spine.api import CHAIN, MARKETS, graphql, load, save
from spine.backtest import BAR_MIN, book_arrays, candles_for, lagged, oracle_end, real_path
from spine.calibrate import HIST_Q, HIST_TYPES, fetch_page, liquidations
from spine.rebuild_book import apply

WINDOWS = ('Jun2026b', 'Nov2025')


def history(users, end):
    page = fetch_page('cbBTC', users, end)
    if len(page) < 1000:
        return page
    cutoff = min(e['timestamp'] for e in page)
    newer = [e for e in page if e['timestamp'] > cutoff]
    if not newer:
        raise ValueError('Cannot split a full page at one timestamp')
    return newer + history(users, cutoff)


def inspect(window, fetch=False):
    row, = [r for r in load('backtest')['runs'] if r.get('calib_window') == window
            and r['market'] == 'cbBTC' and r['scenario'] == 'AB' and not r['resp_share']]
    raw = load('book_cbBTC_' + row['book'])
    start, end = raw['as_of'], oracle_end(window, 'cbBTC')
    path = real_path(candles_for('cbBTC', row['window']), start, end)
    coll, debt, _, _ = book_arrays(raw, 'cbBTC')
    positions = {p['user'].lower(): p for p in raw['positions']
                 if p['borrow_usd'] > 0 and int(p['collateral']) > 0}
    prices = lagged(path, row['lag_bars'])
    low = prices.min()
    crossing = {}
    for u, threshold in zip(positions, debt / (coll * row['lltv']), strict=True):
        if threshold > low:
            crossing[u] = start + int(np.argmax(prices < threshold)) * BAR_MIN * 60
    events = liquidations('cbBTC', window)
    users = sorted(set(crossing) | {e['borrower'].lower() for e in events})
    records = []
    for i in range(0, len(users), 40):
        batch = users[i:i+40]
        key = f'cache/replay_{window}_{i}'
        saved = load(key)
        if not saved or saved['users'] != batch or saved['end'] != end:
            if not fetch:
                raise ValueError('Missing history. Run with --fetch')
            saved = dict(users=batch, end=end, items=history(batch, end-1))
            save(key, saved)
        records.extend(saved['items'])
    args = positions, start, events, users, records, raw['shares_to_assets'], crossing
    # A short multi-user page can omit older history. Re-query discrepant wallets alone.
    retries = reconcile(*args, return_mismatches=True)
    replacements = []
    for u in retries:
        key = f'cache/replay_{window}_{u}_{end}'
        saved = load(key)
        if saved is None:
            if not fetch:
                raise ValueError('Missing single-wallet history. Run with --fetch')
            saved = history([u], end-1)
            save(key, saved)
        replacements.extend(saved)
    records[:] = [e for e in records if e['user']['address'].lower() not in retries] + replacements
    # Query the window separately so a truncated history cannot silently erase a response.
    key = f'cache/replay_slice_{window}_{end}'
    sliced = load(key)
    if not sliced or sliced['users'] != users:
        if not fetch:
            raise ValueError('Missing window check. Run with --fetch')
        items = []
        for i in range(0, len(users), 80):
            where = dict(chainId_in=[CHAIN], marketUniqueKey_in=[MARKETS['cbBTC']['id']],
                         userAddress_in=users[i:i+80], timestamp_gte=start+1,
                         timestamp_lte=end-1, type_in=HIST_TYPES)
            page = graphql(HIST_Q, {'w': where})['marketTransactions']['items']
            if len(page) >= 1000:
                raise ValueError('Incomplete window check')
            items.extend(page)
        sliced = dict(users=users, items=items)
        save(key, sliced)
    def counts(rows):
        return Counter(json.dumps(e, sort_keys=True) for e in rows)
    if counts(sliced['items']) != counts(e for e in records if e['timestamp'] > start):
        raise ValueError('History differs from bounded window query')
    return args


def reconcile(positions, start, events, users, records, ratio, crossing, return_mismatches=False):
    opening, actions, liquidated = {}, set(), set()
    txs = Counter()
    first = {}
    for e in events:
        u = e['borrower'].lower()
        first[u] = min(first.get(u, e['ts']), e['ts'])
    early = set()
    for event in sorted(records, key=lambda e: e['blockNumber']):
        u = event['user']['address'].lower()
        if event['timestamp'] <= start:
            apply(opening, dict(event, user={'address': u}))
        elif event['type'] == 'Liquidation':
            liquidated.add(u)
            txs[u, event['txHash'].lower(), int(event['data']['repaidAssets'])] += 1
        elif event['type'] in ('Repay', 'SupplyCollateral') and event['timestamp'] < first.get(u, float('inf')):
            actions.add(u)
            if event["timestamp"] < crossing.get(u, 0):
                early.add(u)
    expected = Counter((e['borrower'].lower(), e['tx'].lower(), int(e['repaid_assets'])) for e in events)
    if txs != expected:
        raise ValueError(f'Liquidation mismatch: {sum((expected-txs).values())} missing, {sum((txs-expected).values())} extra')
    mismatch = []
    for u in users:
        c, shares = opening.get(u, (0, 0))
        pos = positions.get(u)
        if pos is None:
            if shares > 0:
                mismatch.append(u)
        elif int(pos['collateral']) != c or not isclose(pos['borrow_usd'], shares * ratio / 1e6, abs_tol=1e-6):
            mismatch.append(u)
    if return_mismatches:
        return set(mismatch)
    survivors = set(users) - liquidated
    return dict(early_wallets=len(early), crossing_wallets=len(crossing),
                early_debt=sum(positions[u]['borrow_usd'] for u in sorted(early)),
                crossing_debt=sum(positions[u]['borrow_usd'] for u in sorted(crossing)),
                wallets=len(users), transactions=len(records), opening_mismatches=len(mismatch),
                events=len(events), liquidated=len(liquidated), actions_before_liquidation=len(actions & liquidated),
                unliquidated=len(survivors), actions_without_liquidation=len(actions & survivors))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fetch', action='store_true')
    args = parser.parse_args()
    result = {window: reconcile(*inspect(window, args.fetch)) for window in WINDOWS}
    if any(a['opening_mismatches'] for a in result.values()):
        raise ValueError('Opening mismatch after individual checks')
    print(json.dumps(result, indent=2))
