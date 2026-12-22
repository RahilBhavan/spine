# Can a close repayment total hide a bad prediction?

From the project root, run `.venv/bin/python -m spine.render_writeup` to refresh the methods page, then serve the local checkout with `python3 -m http.server 8000 --bind 127.0.0.1`. Open `/site/?market=cbBTC` on that server. The comparison works without the chart CDN.

1. In Risk overview open **Inspect loss and repayments**. The worst AB path shows liquidation repayments separately from losses on liquidations and the remaining shortfall. The latter two add to the loss headline.
2. Read June 2026b. The fit predicts $6.43M against $15.36M observed. Wallets that repaid or added collateral early held 26.3% of the debt crossing the threshold with response off. November’s share was 70.5%.
3. Read November 2025. The total misses by $0.21M because two larger errors nearly cancel: $6.69M missed on wallets the model spared and $6.90M overpredicted on the rest. The [frozen-rule table](../WRITEUP.md) gives the full sum of absolute wallet errors, $13.60M. Switch to WETH. Its own loss breakdown replaces cbBTC and the wallet comparison stays scoped to cbBTC.

## Reproduce from the root

Measured on 2026-12-21. See [the analysis](../WRITEUP.md) for denominators, source limitations and the rule comparison. The wallet history check uses Morpho's public API only when its cache is missing and fetch is enabled. Raw histories stay under ignored `data/cache/`. The dashboard uses frozen aggregates.

```sh
python3 tools/response_check.py
.venv/bin/python -m spine.replay_audit
.venv/bin/python -m spine.response_scores
.venv/bin/python -m spine.borrower_audit --fetch | diff - data/borrower_audit.json
.venv/bin/python -c 'from spine.response_scores import dashboard_data; print(dashboard_data(), end="")' | diff - site/replay-data.js
.venv/bin/python -m pytest -q tests
node tools/uiloop/check-replay.mjs
```

The last command uses the project's Playwright setup and Chromium. On the shared host run the suite and browser commands separately through the workload gate.

## Resume

The overview previously linked to a crash grid without explaining wallet errors. The new disclosure uses the selected market, keeps historical books separate and links to saved runs, observations and methods. Single-wallet retries fixed truncated history batches. The queue trace reconciles wallet repayments including partial fills.

Retain the original fit. For the next distinct sell-off, freeze the event selection and both error measures before viewing outcomes. Add the window to the score comparison only after checking the oracle horizon and opening book. Actual warning delivery, intent and the counterfactual effect of a deposit remain unknown.

## Local verification · 2026-12-21

Measured after implementation. All 35 Python tests passed through the shared workload gate on retry after the first queue owner exited. The briefing and workspace scripts passed. Chromium passed at 320, 390 and 1440 CSS pixels with keyboard expansion, sticky toolbar clearance, sourced figures, content width and market switching. These are browser emulations. The chart CDN was blocked for this comparison. Local screenshots and audit outputs are under `.artifacts/replay-dec21/`.
