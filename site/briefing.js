'use strict';

// Compare with the nearest saved snapshot to 24 h before the displayed book, within 6 h.
// Anchor to the data timestamp, so a stale book never appears to describe today's change.
function dailyBaseline(rows, key, asOf) {
  const now = Date.parse(asOf), target = now - 864e5;
  return rows.filter(r => r.market === key && Date.parse(r.utc_ts) < now && Math.abs(Date.parse(r.utc_ts) - target) <= 216e5)
    .sort((a, b) => Math.abs(Date.parse(a.utc_ts) - target) - Math.abs(Date.parse(b.utc_ts) - target))[0] || null;
}

function deltaText(current, previous, kind) {
  if (current == null || previous == null) return 'Not comparable';
  const d = current - previous;
  if (Math.abs(d) < (kind === 'points' ? 0.00005 : 0.5)) return 'No change';
  return (d > 0 ? '+' : '−') + (kind === 'points' ? (Math.abs(d) * 100).toFixed(1) + ' pp' : usd(Math.abs(d)));
}

function worstReplay(bt, key, metric) {
  return WINDOWS.map(w => todayRow(bt, key, w)).filter(Boolean)
    .sort((a, b) => metric(b) - metric(a))[0] || null;
}

function renderBriefing() {
  const el = document.getElementById('risk-briefing');
  if (!el || !DATA) return;
  const s = DATA.markets[market].state, d = s.distance_to_capacity;
  const loss = BT && worstReplay(BT, market, METRICS['Loss by end of path']);
  const trough = BT && worstReplay(BT, market, METRICS['Exposure at trough']);
  renderReplayCheck(loss);
  const lossText = loss ? usd(METRICS['Loss by end of path'](loss)) : 'Unavailable';
  const exposure = trough ? usd(METRICS['Exposure at trough'](trough)) : 'Unavailable';
  const hasCapacity = s.capacity_ab_usd > 0;
  const threshold = !hasCapacity ? 'No positive capacity estimate in this snapshot' : d == null
    ? 'No crossing through a 70% fall' : 'Fall that first puts debt above capacity · ' + band(d)[3];
  el.innerHTML = '<dl class="briefing-rows">' +
    '<div><dt>Observed borrowing</dt><dd><strong id="brief-market-borrow">' + usd(s.borrow_usd) + '</strong><span class="brief-detail">In ' + market +
    ' · <span id="brief-borrow">' + usd(DATA.totals.borrow_usd) + '</span> across all nine markets</span><a href="#book">View the loan book <span aria-hidden="true">→</span></a></dd></div>' +
    '<div class="brief-threshold"><dt>Modeled capacity threshold</dt><dd><strong id="brief-distance">' + (!hasCapacity ? 'Unavailable' : d == null ? '>70%' : pct(d, 0)) + '</strong>' +
    '<span class="brief-detail">' + threshold + '</span><a href="#explore">Inspect a price shock <span aria-hidden="true">→</span></a></dd></div>' +
    '<div><dt>Worst historical replay (AB)</dt><dd id="brief-worst"><strong>' + lossText + '</strong><span class="brief-detail">Modeled end-of-path loss' + (loss ? ' · ' + PATH_LABELS[loss.window] : '') +
    '</span><span class="brief-detail">Worst trough exposure ' + exposure + (trough ? ' · ' + PATH_LABELS[trough.window] : '') + '</span>' +
    '<a href="#stress">Compare crash paths <span aria-hidden="true">→</span></a></dd></div></dl>' +
    '<ul class="briefing-date"><li>Observed book <time datetime="' + esc(DATA.generated_at) + '">' + utc(Date.parse(DATA.generated_at)) + '</time></li>' +
    '<li>' + (BT ? 'Modeled replays use the saved ' + esc(BT.latest_book) + ' book' : 'Saved replay data loading or unavailable') + '</li></ul>';
}

function renderDailyChanges() {
  const el = document.getElementById('daily-changes');
  if (!el || HIST == null) return;
  const before = dailyBaseline(HIST, market, DATA.generated_at), s = DATA.markets[market].state;
  if (!before) {
    el.innerHTML = '<h3>Change over roughly 24 hours · ' + market + '</h3><p class="muted">No saved snapshot within 6 hours of the prior-day comparison time. Daily changes are unavailable for this book.</p>';
    return;
  }
  const entries = [['Borrowed', s.borrow_usd, before.borrow_usd, 'money'], ['Stressed capacity', s.capacity_ab_usd, before.capacity_ab_usd, 'money'], ['Price fall to capacity', s.distance_to_capacity, before.distance_to_capacity, 'points']];
  const cell = (v, kind) => kind === 'points' ? v == null ? '>70%' : pct(v, 0) : usd(v);
  el.innerHTML = '<h3>Change over roughly 24 hours · ' + market + '</h3><p class="muted">' + utc(Date.parse(before.utc_ts)) + ' → ' + utc(Date.parse(DATA.generated_at)) + '. Capacity and distance are model estimates; pp means percentage points.</p>' +
    '<div class="scroll-x" tabindex="0" role="region" aria-label="Daily market comparison"><table><thead><tr><th scope="col">Measure</th><th scope="col">Prior</th><th scope="col">Book snapshot</th><th scope="col">Change</th></tr></thead><tbody>' +
    entries.map(([name, current, prior, kind]) => '<tr><th scope="row">' + name + '</th><td>' + cell(prior, kind) + '</td><td>' + cell(current, kind) + '</td><td>' + deltaText(current, prior, kind) + '</td></tr>').join('') + '</tbody></table></div>' +
    '<p class="muted">A smaller price-fall threshold means less room before capacity is exceeded. Capacity combines market depth and stress assumptions; its change is not a measurement of depth alone.</p>';
}

function renderConfidence(bt) {
  const el = document.getElementById('model-confidence');
  if (!bt) { el.textContent = 'Replay unavailable. Current book observations remain available above.'; return; }
  const c = bt.calibrated || {}, held = (c.held_out_cbBTC || []).map(k => c.ratios[k]).filter(Number.isFinite);
  el.innerHTML = '<p><b>Modeled estimate · modest confidence.</b> Replay book: ' + esc(bt.latest_book) + '; run: ' + utc(bt.generated_at * 1000) + '. Current observations above use a separate snapshot.</p>' +
    '<p>Heatmap scenario ' + btScenario + ': ' + ({A: 'on-chain liquidators only.', AB: 'on-chain and exchange-hedged liquidators, with limited daily capital.', ABC: 'hypothetical Coinbase backstop; unlimited disposal depth is an assumption, not a committed facility.'})[btScenario] + '</p>' +
    '<details><summary>Assumptions and validation limits</summary><p>Borrower response: ' + pct(c.resp_share, 0) + ' within ' + c.react_min + ' minutes. Depth retained: DEX ' + pct(bt.defaults.k_dex, 0) + ', CEX ' + pct(bt.defaults.k_cex, 0) + '. Exchange-liquidator daily capital: ' + usd(bt.cexCap) + '.</p>' +
    '<p>' + (held.length ? 'Across ' + held.length + ' held-out cbBTC events, simulated/observed liquidation volume ranges from ' + Math.min(...held).toFixed(2) + '× to ' + Math.max(...held).toFixed(2) + '×. This is a validation range, not a loss confidence interval. ' : 'Held-out validation is unavailable in this dataset. ') +
    'Historical crash depth is uncertain, and observed capital is a floor rather than a proven crash limit. Calibration on cbBTC does not establish the same accuracy for other assets.</p>' +
    '<p>End-of-path loss and trough exposure measure the shortfall at two points on the same path. <a href="writeup.html">Read the methodology</a>.</p></details>';
}

// Keep the selected stress path distinct from historical calibration books.
function renderReplayCheck(loss) {
  const panel = document.getElementById('replay-check');
  panel.hidden = !loss;
  if (!loss) return;
  panel.querySelector('summary').textContent = market + ' · Inspect loss and repayments';
  const money = value => Number.isFinite(value) ? '$' + Math.round(value).toLocaleString('en-US') : 'Unavailable';
  const line = (label, value) => '<div><dt>' + label + '</dt><dd>' + money(value) + '</dd></div>';
  let html = '<h3>' + PATH_LABELS[loss.window] + ' · Worst end-of-path loss</h3>' +
    '<p>Scenario AB replays the ' + esc(loss.book) + ' ' + market + ' book. Liquidation repayments reduce debt. Loss adds the two shortfalls below.</p>' +
    '<dl class="loss-lines">' + line('Liquidation repayments', loss.repaid_usd) +
    line('Loss on liquidations', loss.realized_bad_debt_usd) +
    line('Open shortfall at path end', loss.unrealized_bad_debt_usd) +
    line('Total modeled loss', METRICS['Loss by end of path'](loss)) + '</dl>';
  if (market === 'cbBTC') {
    html += '<h3>How well did AB predict liquidation repayments?</h3>';
    const fit = BT.calibrated;
    const cases = [['Jun2026b', 'June 2026b'], ['Nov2025', 'November 2025']];
    const valid = typeof REPLAY_AUDIT !== 'undefined' && cases.every(([key]) => {
      const a = REPLAY_AUDIT[key];
      const runs = BT.runs.filter(r => r.market === market && r.calib_window === key && r.scenario === 'AB');
      return a && fit && runs.some(r => r.resp_share === fit.resp_share && r.react_min === fit.react_min &&
        r.repaid_usd === a.fitted && r.realized_repaid_usd === a.observed) &&
        runs.some(r => !r.resp_share && r.repaid_usd === a.off);
    });
    if (valid) {
      html += '<p>Each sell-off uses its own opening book. The gaps below measure repayment error.</p>';
      for (const [key, title] of cases) {
        const a = REPLAY_AUDIT[key], gap = a.fitted - a.observed;
        html += '<h4>' + title + ' · ' + money(Math.abs(gap)) + (gap < 0 ? ' below' : ' above') + ' observed</h4>' +
          '<dl class="loss-lines">' + line('Observed', a.observed) + line('Fitted (' + (a.fitted / a.observed).toFixed(3) + '×)', a.fitted) +
          line('Response off', a.off) + '</dl><p>Wallets the model expected to avoid liquidation accounted for ' + money(a.spared) +
          ' in observed repayments. The model overpredicted the rest by ' + money(a.spared + gap) + '.</p>' +
          '<p>Among wallets that would cross the liquidation threshold with response off, median modeled warning time was ' + (a.warning / 60).toFixed(1) + ' hours. Those that repaid or added collateral early held <strong>' +
          (100 * a.earlyShare).toFixed(1) + '%</strong> of the group’s opening debt, whatever the size of the action.</p>';
      }
      html += '<p>We count actions before the first modeled crossing or actual liquidation, whichever came first. An action alone does not establish a cure or receipt of a warning.</p>';
    } else html += '<p>Wallet comparison unavailable for this calibration.</p>';
  } else html += '<p>The wallet comparison covers cbBTC only. It has not been run for ' + market + '.</p>';
  document.getElementById('replay-breakdown').innerHTML = html +
    '<p><a href="../data/backtest.json">Simulation runs</a> · <a href="../data/calibration.json">Observed events</a> · <a href="writeup.html">Methods and limits</a></p>';
}
