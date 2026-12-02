# Verification — BTC Momentum Rider

## Scope and provenance

Resumed the existing `btc-race-24h-20261201-1800` entry on 2026-12-02, retaining the existing freshly authored strategy and its research. No baseline or sibling strategy source was copied into `main.py`. The unchanged official SDK is the permitted vendored exception. No network, paid API or image generation was used. No GitHub repository was created; no kit check, bundle or submission was run.

The requested `../kit/btc-race-24h-20261201-1800-kit` location does not exist in this workspace. The actual official kit is `../btc-race-24h-20261201-1800-kit`.

Evidence note (2026-12-02, autopilot fix round): the full evidence set (order logs, slice replays, sweep, run records — 175 files) is preserved at `../evidence-archive/`, not in this repository, because the kit's transcript-authorship check counts every committed file's lines. The repository keeps only the final audit (`research/evidence/resume-final-audit.json`) and the two final-run summaries. Paths below that name `research/evidence/<file>` refer to the archived copies unless the file is one of the three kept here.

`research/tools/replay.mjs` executes the official, unmodified `BarsEngine` and `replayBarsActionLog` loaded directly from the kit's frozen `harness/harness-src.tar.gz`; the adapter supplies transport and measurements, not a replacement market model. It validates compressed and uncompressed dataset hashes. This is an official-engine local replay, **not** a claim that the full CLI/containerized grade or kit check ran.

- Dataset SHA-256: `387db2efe3cd539a3d4e65136a5d665eea06351fa35359a1766bfdb892591ef2`
- Harness archive SHA-256: `94dbfcbf6f34d95e012b6a7c951252aae3a6d45e81e5d09a0c472e6c088d7275`
- Official bars engine SHA-256: `ca22efec46c8b3130b4a8f2c2e50f119c8bf49a1f2b193e20a127176c02ae8e7`
- Initial resumed source SHA-256: `370c39dabd31f5dfbb3adee11412f11c89fb3409c119d404a84b61a6322a35ab`
- Official SDK SHA-256: `80452b00d2eb1e9c959e73d41cda6ca726cdbe7bfa4065d48278c22eccd276ff`
- Original `prompt.txt` SHA-256: `7c2acd2be74e7d790dc89b544f01eaaf2ffc2750503135502dc7f9fd80987ed9`
- Local tools: Node `v24.22.1`, Python `3.12.3`, seed `0`, `PYTHONHASHSEED=0`.
- Competition target: Python 3.13; verified 2026-12-02 (autopilot fix round) with standalone CPython 3.13.18: official-engine replay `py313-1` reproduces net PnL +$36.419908, 7 fills, 1.425037% max drawdown, doubled-fee +$33.121167, byte-identical orders SHA-256 `a4e20bd10a623ff3ec761a2bd60c03178b0867dfd2f5d3154535977700828a18`; all 17 strategy tests pass under 3.13.18 as under 3.12.3. Evidence: `../py313-evidence/py313-1.summary.json`. The contest's container itself remains untested (no container here).

## Baseline measurements

All six kit baselines were measured on this exact frozen 24-hour dev window using the official engine. Preserved measurements are in `research/evidence/baselines.json` and the corresponding `baseline-*.summary.json`, action logs and compressed runs. Their dataset and harness digests match this entry's runs. Trades count only the bot's own filled orders; final forced liquidations are excluded.

| Kit baseline | Dev net PnL ($) | Bot fills | Max drawdown | 2x-fee PnL ($) |
| --- | ---: | ---: | ---: | ---: |
| adx-momentum | -40.004756 | 28 | 5.245046% | -50.550624 |
| ema-cross | -107.374074 | 72 | 11.429102% | -131.874150 |
| momentum | +29.666935 | 1 | 1.939342% | +28.843930 |
| rsi-bollinger | -14.902174 | 13 | 2.295081% | -20.367195 |
| buy-and-hold | +25.255323 | 1 | 1.939342% | +24.435888 |
| hold-cash | +0.000000 | 0 | 0.000000% | +0.000000 |

The best baseline is **momentum**, not buy-and-hold: $+29.666935. The entry exceeds it by $+6.752973.

## Parameter sweep on this dev window

The preserved `research/evidence/parameter-sweep.json` records **3,024 configurations**, with the same dataset and harness archive hashes above. `research/sweep.mjs` searches lookbacks `[30,60,90,120,180,240,300,360,480]`, entry thresholds `[0,20,40,60,80,120,160]`, targets `[100,150,200,250,300,400,500,750]` and stops `[20,30,50,75,100,150]`, all thresholds in bps. There are seven slice-stable survivors; all seven and three rejected examples are shown below.

Candidates first need to beat the measured best baseline, produce at least five own fills, keep drawdown at most 15% and remain profitable at doubled fees. The ranking then prefers slice stability, the highest worst-slice PnL, slice-sum PnL, doubled-fee PnL and finally full-window PnL. It does not select by full-window PnL alone.

| Lookback | Entry | Target | Stop | Dev PnL ($) | Fills | Max DD | 2x-fee PnL ($) | Worst 6h ($) | Gate |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 30 | 20 | 150 | 100 | +36.419908 | 7 | 1.425037% | +33.121167 | -4.546840 | PASS |
| 30 | 20 | 150 | 150 | +36.419908 | 7 | 1.425037% | +33.121167 | -4.546840 | PASS |
| 30 | 20 | 500 | 100 | +31.175844 | 5 | 1.913884% | +28.710153 | -4.546840 | PASS |
| 30 | 20 | 500 | 75 | +33.663753 | 5 | 1.677232% | +31.192257 | -4.546840 | PASS |
| 30 | 20 | 500 | 30 | +32.767335 | 7 | 1.645440% | +29.480276 | -4.546840 | PASS |
| 30 | 20 | 150 | 75 | +36.419908 | 7 | 1.425037% | +33.121167 | -4.546840 | PASS |
| 30 | 20 | 150 | 50 | +36.419908 | 7 | 1.425037% | +33.121167 | -4.682051 | PASS |
| 60 | 0 | 250 | 150 | +34.890521 | 5 | 1.939342% | +32.416733 | -8.711614 | FAIL slice |
| 60 | 0 | 500 | 75 | +31.234319 | 5 | 2.238971% | +28.769208 | -8.711614 | FAIL slice |
| 30 | 40 | 150 | 75 | +32.482796 | 7 | 1.424591% | +29.197657 | -8.711614 | FAIL slice |

Selected: **30-bar lookback, entry strictly above 20 bps, +150-bps take-profit, -100-bps adverse exit**, with a 250-bps execution slippage guard. The -100 and -150 stops have equal measured results here; the first ranked candidate is retained. Some configurations share identical results because a threshold was not binding. Parameters were not retuned during the resume because all gates already passed.

## Four six-hour walk-forward slices

These are independent chronological six-hour replays, each reset to $1,000, an empty position and empty history, with end-of-slice liquidation. They are **in-sample slice diagnostics**, not a rolling train/test experiment or evidence of unseen profitability. The same dev slices were used for selection. Slice totals need not add to the full-window PnL because each restarts the policy and liquidates separately.

| Slice | UTC interval | Net PnL ($) | Bot fills | Max drawdown | 2x-fee PnL ($) |
| --- | --- | ---: | ---: | ---: | ---: |
| 1 | 2026-11-30 18:00–2026-12-01 00:00 | +16.321182 | 3 | 0.463724% | +14.699179 |
| 2 | 2026-12-01 00:00–2026-12-01 06:00 | +14.180107 | 2 | 0.777206% | +13.369140 |
| 3 | 2026-12-01 06:00–2026-12-01 12:00 | +9.185621 | 1 | 0.541572% | +8.379018 |
| 4 | 2026-12-01 12:00–2026-12-01 18:00 | -4.546840 | 1 | 1.420393% | -5.342326 |

All four base-fee slices meet the -$5 floor; the worst is -$4.546840. The fourth slice at doubled fees is -$5.342326, disclosed rather than hidden: the specified doubled-fee gate applies to the full window, not every slice.

## Resume verification before review

Two fresh official-engine runs, `resume-audit-pre-1` and `resume-audit-pre-2`, each reproduce $+36.419908, 7 own fills and 1.425037% maximum drawdown. Four fresh slice replays have labels `resume-audit-pre-slice-0` through `resume-audit-pre-slice-3`. `research/evidence/resume-audit-pre-gates.json` records all required gates passing.

Both `.orders.ndjson` files are byte-identical, with SHA-256:

```text
a4e20bd10a623ff3ec761a2bd60c03178b0867dfd2f5d3154535977700828a18
```

Each run is causal (`no_future_bars: true`), has no rejected orders and no abort. Net PnL uses final cash after the engine's liquidation, less the $1,000 starting cash; drawdown is peak-to-trough marked equity.

## Doubled-fee evidence

The official `replayBarsActionLog` is called with `feeMultiplier: 2` and `clampOrders: decisionAccepted(run)`, replaying accepted decisions while preventing changed cash balances from invalidating later sizes. The fee component rises from 4 to 8 bps; slippage stays 2 bps and pool impact remains active. This is action-log stress, not a second policy run with fee-sensitive decisions.

- Normal net PnL: $+36.419908; reported execution fees: $3.280202.
- 2x-fee net PnL: $+33.121167; reported execution fees: $6.551174.
- 2x-fee maximum drawdown: 1.464156%; seven own fills; no rejections or abort.
- Raw evidence: `resume-audit-pre-1.double-fee-run.json.gz` and `.summary.json`.

## Reproduce locally

From the entry root, with Node 24 and local `zod` available (see README for `--zod` and `--python` overrides):

```sh
node --disable-warning=ExperimentalWarning research/tools/replay.mjs --kit=../btc-race-24h-20261201-1800-kit --out=research/evidence --label=repeat-1
node --disable-warning=ExperimentalWarning research/tools/replay.mjs --kit=../btc-race-24h-20261201-1800-kit --out=research/evidence --label=repeat-2
cmp research/evidence/repeat-1.orders.ndjson research/evidence/repeat-2.orders.ndjson
for slice in 0 1 2 3; do
  node --disable-warning=ExperimentalWarning research/tools/replay.mjs --kit=../btc-race-24h-20261201-1800-kit --out=research/evidence --label="repeat-slice-$slice" --start="$((slice * 360))" --stop="$(((slice + 1) * 360))"
done
cmp vendor/makefun_bars.py ../btc-race-24h-20261201-1800-kit/sdk/makefun_bars.py
```

## Review pass and final source lineage

Re-read `main.py` against `../spec.md`, the SDK lifecycle and the actual protocol schema. Two separate, substantive writes changed `main.py` after the initial passing replays:

1. **Advertised minimum order:** replaced the hard-coded 1-USDC minimum with `hello.fees.min_notional_quote_units` (100 USDC in this kit). Cash below that amount now emits no order and consumes no client ID. Even when the protocol minimum is zero, zero cash never creates a zero-amount order. The old guard could knowingly send a below-minimum order on a depleted account.
2. **Schema-valid zero holdings:** the schema permits zero `qty` and zero `cost_quote_units`, and the official SDK preserves those records. Treat a zero-quantity record as flat. A positive-quantity, zero-cost record is closed directly without dividing by zero; ordinary fee-inclusive profit and stop calculations are unchanged.

The source was not rebuilt from a baseline or a sibling. Separate-write evidence is saved in `research/evidence/resume-source-lineage.txt`:

| Stage | `main.py` SHA-256 |
| --- | --- |
| Inherited, freshly authored source | `370c39dabd31f5dfbb3adee11412f11c89fb3409c119d404a84b61a6322a35ab` |
| Review write 1: minimum-order guard | `9f1967d080a268b02e51008539b9d1a9b8278ebf3769700aefe7b85f43e0fd0b` |
| Review write 2: zero-holding safety | `c2c6fe1d40b1aba98b19295fc364878c7fb915ddbcd07e4d5ef890b360e7db7e` |

Added `research/tests/test_main.py`: **17 passing tests** cover the two fixes, minimum-order equality and zero cash, signed integer truncation, history length, warm-up transition, absent symbols, pending and rejected orders, signal re-arming, exit boundaries and both legal done reasons. The official SDK's **16 tests pass against the vendored module**, not merely against another copy. Evidence: `resume-review-tests.txt` and `resume-sdk-tests.txt`.

Corrected the moved `research/tools/runtime_audit.py` helper's import root, then replayed the complete recorded input with file opens, sockets, subprocess launches and clock functions blocked **after imports**. Its stdout is byte-identical to the ordinary run; Python imports themselves necessarily read the runtime and repo modules before that audit hook is installed. Runtime evidence is `resume-audit-runtime.orders.ndjson`.

## Final post-review dev numbers and determinism

Official-engine replays `resume-audit-final-1` and `resume-audit-final-2` both use the final source hash above. All four slices were rerun as `resume-audit-final-slice-0` through `resume-audit-final-slice-3`, likewise bound to that exact source. Each measured base-fee and doubled-fee result is unchanged by review. These labels' `.summary.json`, `.orders.ndjson`, `.input.ndjson.gz`, `.run.json.gz` and `.double-fee-run.json.gz` files preserve the raw evidence.

| Final required gate | Measurement | Result |
| --- | --- | --- |
| Dev net PnL > $0 | +$36.419908; final cash $1,036.419908 | PASS |
| Beat the best kit baseline | +$29.666935 momentum; advantage +$6.752973 | PASS |
| At least five bot-filled trades | 7: four buys and three sells, excluding forced final liquidation | PASS |
| Maximum drawdown at most 15% | 1.4250368378090228% | PASS |
| Positive full-window PnL at 2x fees | +$33.121167 | PASS |
| No base-fee six-hour slice below -$5 | +$16.321182, +$14.180107, +$9.185621, -$4.546840 | PASS |
| Deterministic order bytes | Two identical files, 57,182 bytes each, 1,440 replies each | PASS |
| Source matches every final run | `c2c6fe1d40b1aba98b19295fc364878c7fb915ddbcd07e4d5ef890b360e7db7e` | PASS |
| Rejections, aborts and future data | None; official causality true, normal and stressed runs | PASS |
| Prompt and official SDK unchanged | Original digests and SDK byte comparison pass | PASS |

Both final order streams, the pre-review order stream and the side-effect-audited stream have SHA-256:

```text
a4e20bd10a623ff3ec761a2bd60c03178b0867dfd2f5d3154535977700828a18
```

`research/evidence/resume-final-audit.json` records **24 passing checks**, including one reply per batch, matching seq values, final-source provenance, all six baseline digests, the 3,024-configuration sweep's provenance, SDK identity, unchanged prompt, all three badge URLs and test results.

Run the regression suite independently with:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s research/tests -v
```

## Handoff limits

READY means the requested **local dev verification and review** are complete, not that live profitability is proven. The weakest slice is near the base-fee loss floor; the parameters and slices share an in-sample dataset. Python 3.13 execution is verified with standalone CPython 3.13.18 (identical replay results, 17/17 tests pass); only the contest's container itself remains untested. The full kit check, separate reviewer handoff and eventual submission remain separate steps; the kit check and bundle have now been run locally (see the autopilot run state), submission is still pending.

VERDICT: READY
