# Spine: liquidator capital, not the LLTV, binds when Coinbase's Morpho loan book meets a fast crash

[![ci](https://github.com/RahilBhavan/spine/actions/workflows/ci.yml/badge.svg)](https://github.com/RahilBhavan/spine/actions/workflows/ci.yml)
[![refresh](https://github.com/RahilBhavan/spine/actions/workflows/refresh.yml/badge.svg)](https://github.com/RahilBhavan/spine/actions/workflows/refresh.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**Live:** https://spine.rahilbhavan.com

[![Spine dashboard on 2026-09-23: $1.6B borrowed across nine Morpho markets on Base, cbBTC 11% from its liquidation capacity, and, as two separate measures on the worst modeled path, a $9.2M loss by the end of the path and $158M left unserved at the trough](docs/screenshot.png)](https://spine.rahilbhavan.com/site/)

Spine is a risk dashboard and liquidation backtest for the nine Morpho Blue markets on Base that fund the USDC loans in Coinbase's app. Python fetchers read positions, liquidations, Chainlink oracle updates, Coinbase 5-minute candles and CEX and DEX depth from public endpoints. The pipeline writes `data/summary.json` for a static dashboard. A numpy backtest replays rebuilt historical loan books through seven crash paths and recommends a liquidation LTV (LLTV) and maximum draw for each collateral.

## Replay demo

In the local dashboard select **cbBTC → Inspect loss and repayments**. The first rows separate modeled lender loss from liquidation repayments. Compare the June 2026b miss with November’s offsetting wallet errors, then switch to WETH to see the coverage limit. [Reproduce the investigation](docs/replay-demo.md).

## Reading the dashboard

The first screen summarizes observed borrowing, the selected market’s modeled capacity threshold, and its worst replay loss, with trough exposure shown separately. Daily comparisons use a saved snapshot near 24 hours before the displayed book and print both timestamps; stale or missing data is labeled explicitly. One market selection carries through a sortable/filterable nine-market watchlist, an exact-sample price-shock inspector, positions, liquidation charts, crash replays and supplier exposure. The URL preserves the investigation state and supports back/forward navigation. System/light/dark theme persists locally, and the view can be copied as a link.

Stress results identify their saved book, assumptions and held-out calibration limits. The [UI improvement loop](tools/uiloop/README.md) requires working charts, screenshots and a recorded reader check before accepting a candidate. [Workstation implementation and verification record](docs/ui-workstation-review.md). The [blue graph refinement](docs/graph-review.md) adds stable matrix scales, phone-readable labels, explicit log views, source summaries and color-vision proof captures.

## Results

The headline: on a March 2020 path, losses depend on how much capital liquidators can deploy in a day. Cutting the haircut or the LLTV changes little.

- **Book.** $1.63B borrowed against $3.66B of collateral across 68,772 positions in nine markets. Coinbase Smart Wallets hold 97.5% of the borrowing. Source: `data/summary.json`, snapshot 2026-09-23 19:05 UTC. The live site shows current figures.
- **Track record.** The cbBTC market cleared $256M of liquidations in the four stress weeks of three events (Oct 2025, Feb 2026, Jun 2026) with zero bad debt. Source: `WRITEUP.md`.
- **Calibration.** The borrower-response parameters (70% responsive, two-hour reaction) were fitted on three cbBTC events, where the model reproduces realized liquidation volume at 0.85–0.99x (Oct 2025 0.95x, Feb 2026 0.99x, Jun 2026 0.85x). On five more cbBTC events chosen by a fixed rule (every UTC day with over $5M repaid, since launch) and kept out of the fit, it gives 0.42x to 1.08x (Oct 2025a 0.52x, Nov 2025 1.02x, Nov 2025a 1.08x, Jan 2026 0.77x, Jun 2026b 0.42x). Across all eight events the range is 0.42–1.08x, so the model is not within 15% across events. Held-out WETH events come in at 1.58x and 0.85x. Source: `data/backtest.json`, key `calibrated.ratios`; method in [WRITEUP.md](WRITEUP.md) section 3.
- **Stress replay.** 5,562 saved backtest runs over seven crash windows at 5-minute resolution. Source: `data/backtest.json` and `data/prices/index.json`.
- **Replay book.** The replay ran on the cbBTC/USDC market's loan book as of 2026-09-19, the date of `WRITEUP.md` (`latest_book` in `data/backtest.json`). All percentages of supply below are of that book's $1.58B of USDC supplied. The Book figures above are a different, later snapshot (2026-09-23, all nine markets).
- **March 2020 at today's 86% LLTV, loss by end of path.** $9.2M (0.6% of supply) realized, because BTC bounced and the queue was served above water on the way back up. Source: `WRITEUP.md`.
- **March 2020 trough exposure at 86% LLTV.** At the lowest oracle print, the replay records $158.4M (10.0% of supply) in cumulative realized loss plus shortfall on positions still open. A 77% LLTV reduces this measure to 8.4%. Tripling the rolling liquidator capital cap reduces it to 6.2%. Source: `data/backtest.json`, reproduced by `spine.writeup_tables`.
- **March 2020 with a Coinbase backstop liquidator.** $0 left unserved and $13.1M (0.8%) realized loss. Source: `WRITEUP.md`.

Recommended parameters, from [WRITEUP.md](WRITEUP.md):

| Collateral | Today (LLTV / max draw) | Recommended | Why |
|---|---|---|---|
| cbBTC | 86% / 75% | A committed backstop liquidator first, then 80% / 66–70% | Liquidator capital binds on the March 2020 path. At 80% every other path is clean. |
| WETH | 86% / 75% | 77% / 70% | ETH gaps more than the 4.38% liquidation bonus inside five minutes. At 86%, three of seven paths leave bad debt. |
| cbXRP, SOL, cbDOGE, cbADA, cbLTC, JitoSOL | 62.5% / 55% | 62.5%, max draw 47%, per-asset book cap | No on-chain venue on Base, so every seized unit clears through Coinbase's own order book. |

[WRITEUP.md](WRITEUP.md) has the full argument. Its changelog shows how the headline moved as the model was corrected.

## How it works

- Fetchers in `spine/` (`fetch_positions`, `fetch_liquidations`, `tag_coinbase`, `fetch_prices`, `fetch_depth`, `fetch_vaults`, `fetch_markets`, `fetch_oracle`) read the Morpho API, Base RPC, Coinbase Exchange and Chainlink logs. They use only the standard library.
- `spine/summarize.py` writes `data/summary.json`. `site/index.html`, `site/charts.js` and `site/app.js` render it with no build step. The page's loan check reads one address's positions from Morpho's public API in the visitor's browser.
- `spine/calibrate.py` measures liquidator latency, bonus and throughput on the real events. `spine/rebuild_book.py` rebuilds historical books from on-chain events.
- `spine/backtest.py` (numpy) replays books through the crash paths with fitted borrower response and liquidator capacity. `spine/writeup_tables.py` prints the tables in `WRITEUP.md`. `spine/stress_grid.py` writes the crash path x LLTV x liquidator capital grid to `data/stress_grid.csv`. `spine/whatif.py` runs one cell of that kind offline on a committed book.
- `.github/workflows/refresh.yml` is scheduled hourly (GitHub runs it best-effort). It refreshes the data, advances the backtest, publishes to the `data` branch and GitHub Pages, and runs `spine/alert.py`. The alert opens a GitHub issue when any market is within 10% of its liquidation capacity. Vercel serves the `data` branch at the live URL.

[CODEBASE_GUIDE.md](CODEBASE_GUIDE.md) explains the architecture module by module.

## Run it

Prerequisites: Python 3.12 or later and [uv](https://docs.astral.sh/uv/). No API keys. Every endpoint is public.

Install and test:

```bash
uv sync --extra dev
.venv/bin/python -m pytest -q tests
```

`uv.lock` pins the dependencies. Tests run against the frozen snapshot in `data/` without network access.

Reproduce the research tables from the committed model outputs before refreshing the live dashboard:

```bash
.venv/bin/python -m spine.writeup_tables
```

In the baseline March 2020 replay at 86% liquidation LTV, the fitted borrower response plus capacity scenario reports $9.2M of modeled end-of-path loss and $158.4M of exposure at the lowest oracle print. The backstop realizes $13.1M by the end of the replay. The saved outputs include cumulative loss at the end of the path and combined exposure at the trough. The positive part of trough exposure minus final realized loss is a lower bound on the shortfall still open at the trough.

Across the 27 saved 86% replay scenarios with 0, 5, or 15 minutes of oracle lag and different executable DEX and CEX depth multipliers, realized loss ranges from $5.3M to $15.6M and trough exposure ranges from $130.3M to $183.0M. The rolling capital cap stays fixed at $101.1M in that sweep. See the [dated study](WRITEUP.md) for the model assumptions.

Rebuild the dashboard data. The positions files are not committed, so run `fetch_positions` first on a fresh clone. These commands overwrite files in `data/`.

```bash
.venv/bin/python -m spine.fetch_positions      # all positions, 9 markets (3 min 43 s on 2026-10-21)
.venv/bin/python -m spine.fetch_liquidations   # every liquidation (incremental after the first run)
.venv/bin/python -m spine.tag_coinbase         # Coinbase Smart Wallet tags via Multicall3
.venv/bin/python -m spine.fetch_prices         # Coinbase 5-minute candles for 7 crash windows (cached)
.venv/bin/python -m spine.fetch_depth          # CEX L2 depth and DEX quoter capacity
.venv/bin/python -m spine.fetch_vaults         # vaults that fund each market
.venv/bin/python -m spine.fetch_markets        # every Base market over $10M borrowed (market level)
.venv/bin/python -m spine.summarize            # writes data/summary.json
.venv/bin/python -m http.server 8000           # local copy of https://spine.rahilbhavan.com/site/ on port 8000
```

Serve the saved data as a read-only JSON API. Each response carries `api_version`, `snapshot_time` and `source`, and the numbers are the ones in `data/summary.json`.

```bash
.venv/bin/python -m spine.serve --port 8001   # binds 127.0.0.1
curl -s localhost:8001/v1/markets              # every market's state and the book totals
curl -s localhost:8001/v1/markets/cbBTC/capacity   # name or Morpho market id; modeled liquidator capacity, its depth inputs, liquidatable borrow by price drop
```

Run the stress-test pipeline. It is slow. `fetch_oracle`, `calibrate`, `rebuild_book` and `backtest` take `--max-seconds N`, save progress to `data/cache/` and resume on the next run.

```bash
.venv/bin/python -m spine.fetch_oracle                   # Chainlink AnswerUpdated paths for the real events
.venv/bin/python -m spine.calibrate                      # realized latency, bonus and throughput
.venv/bin/python -m spine.rebuild_book cbBTC 2026-02-03 2026-06-01 2025-10-09
.venv/bin/python -m spine.backtest calib
.venv/bin/python -m spine.backtest grid --market cbBTC
```

Stress-test a Morpho market offline. `spine/whatif.py` replays a committed rebuilt loan book (`data/book_<market>_<date>.json`) through a crash path with your own LLTV and liquidator capital. It reads only committed files (`data/prices/`, `data/depth.json`, `data/backtest.json`'s calibrated fit), never the gitignored `positions_*.json`, and needs no network or keys.

```bash
.venv/bin/python -m spine.whatif --list    # committed books and the paths valid for each
.venv/bin/python -m spine.whatif --market cbBTC --book 2026-06-01 --path Mar2020 --lltv 0.80 --capital-multiple 3
.venv/bin/python -m spine.whatif --market cbBTC --book 2026-06-01 --path event:Jun2026a   # the real Jun 2026 path; defaults repeat a stored calibration run
.venv/bin/python -m spine.whatif --market cbBTC --book 2026-06-01 --bench --repeats 3     # time the 140 stress-grid cells on this book
```

- **Output.** The command names the book, path and every parameter, then prints `underwater_unserved_at_trough` and `realized_loss` on separate lines. They are taken at different moments and are not added. Percentages are of the book's debt, not of market supply.
- **Paths.** A crash path (`Mar2020`, `May2021`, `FTX2022`, `Aug2024`, `Oct2025`, `Feb2026`, `Jun2026`) rescales the pre-trough peak-to-recovery shape onto the book's price and re-draws the book under `--lltv` and `--cap`, as `spine.stress_grid` does. An `event:<name>` path replays the book on the real price path that followed it; the book is not reshaped, so `--cap` does not apply.
- **Defaults.** The market's LLTV and max draw, observed liquidator capital (`--capital-multiple 1`, about $101.1M a day) and the calibrated borrower-response fit in `data/backtest.json`. `--scenario`, `--resp-share` and `--react-min` override the model; `--capital-multiple inf` removes the capital limit.
- **Check against stored runs.** With the defaults, an `event:` replay repeats a calibration run in `data/backtest.json`, and the command says `reproduced` or `differs`. `tests/test_whatif.py` enforces this for all ten stored events: nine reproduce exactly; `event:Feb2026` on the cbBTC book differs on `liquidated_usd` because stored runs used the depth snapshot of the hour they ran in, which is not kept. Crash-path rows in `data/stress_grid.csv` and the crash-path rows in `data/backtest.json` were run on the uncommitted live book, so they cannot be reproduced from a fresh clone. A crash-path what-if on a committed book has no stored row, and the command says so.
- **Bad names.** An unknown market, book or path exits with an error that lists the valid choices.
- **Runtime.** `--bench` times `backtest.run` (reshape, capacity and `simulate`) over the stress grid's cells: 7 crash paths x 4 LLTV/cap pairs x 5 capital levels = 140 on the cbBTC 2026-06-01 book (30,216 positions). Measured on 2026-10-29 with a machine load average near 90 on 32 CPUs: 30.6 s per pass, 218 ms mean per cell (median 204 ms, 70 to 521 ms). Rerun it for your own figure.

## Repository layout

- `spine/`: fetchers, summarizer, calibration, book rebuild, backtest, offline what-if (`whatif.py`), alert, risk API and writeup renderer.
- `tests/`: pytest checks for the summarizer, backtest, what-if, alert, risk API and committed data.
- `data/`: one frozen snapshot of the generated data, so a fresh clone renders and tests pass. The `data` branch holds the latest.
- `site/`: the static dashboard and `writeup.html`, rendered from `WRITEUP.md`.
- `research/`: source sweeps, the self-liquidation check, outreach drafts and `crash_table.py`.
- `docs/`: the dashboard screenshot and the social card.
- `.github/workflows/`: `ci.yml` (tests), `refresh.yml` (hourly data) and `links.yml` (weekly link check).

## Documentation

- [WRITEUP.md](WRITEUP.md): the long-form argument for each haircut, with every table and its changelog.
- [CODEBASE_GUIDE.md](CODEBASE_GUIDE.md): architecture, design choices, a module tour and a reading plan.
- [PLAN.md](PLAN.md): the original specification and recorded decisions, from 2026-09-15.
- [ROADMAP.md](ROADMAP.md): later corrections and unfinished work.
- [CONTRIBUTING.md](CONTRIBUTING.md): the code, data and review rules the repository follows.
- [CHANGELOG.md](CHANGELOG.md): release notes.
- [research/](research/): sources for markets, crashes, depth and prior art.
- [docs/screenshot.png](docs/screenshot.png): the dashboard on 2026-09-23.

## Sources

- Morpho Blue API (`blue-api.morpho.org`) and Base RPC: positions, liquidations, vaults and Coinbase Smart Wallet tags.
- Chainlink `AnswerUpdated` logs on Base: oracle paths for the real stress events.
- Coinbase Exchange: 5-minute candles for seven crash windows from March 2020 to June 2026, and L2 order-book depth.
- Aerodrome and Uniswap quoters on Base: on-chain liquidation capacity.

`main` holds one frozen snapshot from 2026-09-23. The hourly job replaces the `data` branch with a single new commit each run. Every table in `WRITEUP.md` is printed by a script from the files in `data/`. If you reuse the calibration numbers, cite the writeup by date.

## Scope and limits

- Independent analysis from public on-chain data. Not affiliated with or endorsed by Coinbase or Morpho.
- Research, not risk advice. The recommendations are model outputs.
- The borrower-response fit has two parameters on three events. `WRITEUP.md` says this deserves modest confidence.
- Historical order-book depth for the crash windows is the least-known input.
- The busiest liquidation day was not a binding day, so it sets a floor on liquidator capacity, not an estimate.
- Numbers in this README come from the 2026-09-23 snapshot. A fresh fetch gives different live figures.

## License

MIT. See [LICENSE](LICENSE). The license covers this project's code, not third-party data from Morpho, Chainlink or Coinbase.

Part of [Rahil Bhavan's projects](https://github.com/RahilBhavan).
