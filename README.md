# BTC Momentum Rider — 30-bar lookback, +20bps entry, +150/−100bps exits, 7 trades, +$36.42 dev PnL

[![make.fun · btc-race-24h-20261201-1800](https://make.fun/badge/btc-race-24h-20261201-1800.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800)
[![rank](https://make.fun/badge/btc-race-24h-20261201-1800/joyrichh/makefun-btc-race-24h-20261201-1800/rank.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800/leaderboard)
[![reward](https://make.fun/badge/btc-race-24h-20261201-1800/joyrichh/makefun-btc-race-24h-20261201-1800/reward.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800)

A deterministic, long-only Python bot for the [BTC 24-hour race](https://make.fun/bounty/btc-race-24h-20261201-1800), repository `joyrichh/makefun-btc-race-24h-20261201-1800`. It trades closed one-minute CBBTC bars under `agent-fun/bars-replay/v1`, rather than scalping every fluctuation. Badges are live links; their presence does not mean this local entry has been submitted.

## Strategy

- Compare the current close with the close 30 bars earlier; enter when the truncated momentum is strictly above 20 bps and the entry signal is armed.
- Hold one cash-funded position, honoring the minimum order advertised in `hello`; request an exit at +150 bps or -100 bps versus fee-inclusive acquisition cost. Actual next-open execution may differ.
- Re-arm only after a flat-period momentum reading at or below 20 bps. Use unique sequential order IDs and wait for pending orders to resolve.
- Collect warm-up history without trading. Orders fill at the following bar's open, subject to the kit's fees, slippage, pool impact and 250-bps slippage guard.

The runtime uses only the standard library and the byte-identical official shim in `vendor/makefun_bars.py`. It does not use the clock, network, random numbers or external strategy data.

## Run it

The competition runtime is Python 3.13; no Python packages are required. Supply the harness's newline-delimited `hello`, `batch`, and `done` messages on stdin:

```sh
PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1 python3 -P -s main.py < input.ndjson > orders.ndjson
```

For a local official-engine replay, from this repository root with the unpacked competition kit at the sibling path used in this workspace:

```sh
node --disable-warning=ExperimentalWarning research/tools/replay.mjs \
  --kit=../btc-race-24h-20261201-1800-kit \
  --out=research/evidence --label=local-dev
```

The replay adapter loads the unmodified `BarsEngine` from the kit's frozen harness archive, verifies the dataset hashes and starts the Python process using `-P -s`. It needs Node 24 with `node:module` TypeScript transforms and a locally available `zod`; pass `--zod=/absolute/path/to/zod/index.js` if the adapter's existing workspace default is unavailable. Pass `--python=/path/to/python3.13` to select a Python interpreter. No package installation or network access is part of these commands. A replay is not the full containerized kit check.

## Frozen dev backtest

Window: 2026-11-30 18:00 UTC through 2026-12-01 18:00 UTC, 1,440 bars, starting with $1,000 paper USDC. Values include official execution costs and end-of-window liquidation.

| Metric | Measured result |
| --- | ---: |
| Dev net PnL | $+36.419908 |
| Bot-filled trades | 7 (4 buys, 3 sells; automatic final liquidation excluded) |
| Maximum drawdown | 1.425037% |
| Best of all six kit baselines | momentum: $+29.666935 |
| Advantage over best baseline | $+6.752973 |
| 2x-fee net PnL | $+33.121167 |
| Rejected orders | 0 |
| Repeated order streams | Byte-identical |

### Four six-hour slices

Each slice starts independently with $1,000 and no carried position or history. These are in-sample robustness checks, **not** unseen walk-forward performance; the parameters were selected using this same dev dataset.

| Slice | UTC interval | Net PnL ($) | Bot fills | Max drawdown | 2x-fee PnL ($) |
| --- | --- | ---: | ---: | ---: | ---: |
| 1 | 2026-11-30 18:00–2026-12-01 00:00 | +16.321182 | 3 | 0.463724% | +14.699179 |
| 2 | 2026-12-01 00:00–2026-12-01 06:00 | +14.180107 | 2 | 0.777206% | +13.369140 |
| 3 | 2026-12-01 06:00–2026-12-01 12:00 | +9.185621 | 1 | 0.541572% | +8.379018 |
| 4 | 2026-12-01 12:00–2026-12-01 18:00 | -4.546840 | 1 | 1.420393% | -5.342326 |

The base-fee slice gate is no loss worse than $5; the worst slice is -$4.546840. The fourth slice loses -$5.342326 at doubled fees: only the **full-window** doubled-fee result must be positive. Fee stress replays the accepted action log with `feeMultiplier: 2` and official order clamping; it does not rerun the policy with different account balances.

See [VERIFICATION.md](VERIFICATION.md) for all six baselines, the parameter sweep, hashes, review notes and reproducible evidence. The full evidence set (order logs, slice replays, sweep) is archived alongside this repo at `../evidence-archive/` — not committed, because the kit counts every committed file's lines toward the transcript-authorship check. The repo keeps the final audit and the two final-run summaries in `research/evidence/`. Local replays use the installed Python 3.12.3; the entry was also replayed under standalone CPython 3.13.18 (2026-12-02, autopilot fix round) with byte-identical results — net PnL +$36.419908, 7 trades, orders SHA-256 a4e20bd10a623ff3ec761a2bd60c03178b0867dfd2f5d3154535977700828a18 — and all 17 strategy tests pass under both interpreters. Kit check and transcript bundle have been run locally; repository creation and submission are still pending.

The final reviewed source reproduces the table above in `research/evidence/resume-audit-final-1.summary.json` and `resume-audit-final-2.summary.json`. All 17 strategy regressions and all 16 official SDK tests pass. Run the strategy tests with:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s research/tests -v
```

## Files and license

`main.py` is the entry; `vendor/makefun_bars.py` is the official SDK shim. `research/sweep.mjs` and `research/tools/replay.mjs` are the active research/verification entry points, with measured outputs in `research/evidence/`. `prompt.txt` is preserved unchanged.

MIT; see [LICENSE](LICENSE).
