import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { gunzipSync } from 'node:zlib';
import { registerHooks, stripTypeScriptTypes } from 'node:module';

const folder = dirname(fileURLToPath(import.meta.url));
const entry = resolve(folder, '..');
const kit = resolve(folder, '../../btc-race-24h-20261201-1800-kit');
const compressed = readFileSync(`${kit}/harness/harness-src.tar.gz`);
const archive = gunzipSync(compressed);
const sourceFiles = new Map();

for (let offset = 0; offset + 512 <= archive.length;) {
  const header = archive.subarray(offset, offset + 512);
  const name = header.subarray(0, 100).toString().replace(/\0.*$/, '');
  const size = Number.parseInt(header.subarray(124, 136).toString().replace(/\0.*$/, '').trim() || '0', 8);
  if (name.endsWith('.ts')) sourceFiles.set(name, archive.subarray(offset + 512, offset + 512 + size).toString());
  offset += 512 + Math.ceil(size / 512) * 512;
}

const virtualRoot = 'file:///__race_dev_harness__/';
const zod = pathToFileURL(resolve('/opt/hatch/skills/spaces/ts-runtime/dist/space-ts-deps/node_modules/zod/index.js')).href;
registerHooks({
  resolve(specifier, context, nextResolve) {
    if (specifier === 'zod') return nextResolve(zod, context);
    if (specifier.startsWith(virtualRoot) || (context.parentURL?.startsWith(virtualRoot) && specifier.startsWith('.'))) {
      return { url: new URL(specifier, context.parentURL ?? virtualRoot).href, shortCircuit: true };
    }
    return nextResolve(specifier, context);
  },
  load(url, context, nextLoad) {
    if (!url.startsWith(virtualRoot)) return nextLoad(url, context);
    const source = sourceFiles.get(url.slice(virtualRoot.length));
    if (source === undefined) throw new Error(`Missing frozen harness module: ${url}`);
    return { format: 'module', source: stripTypeScriptTypes(source, { mode: 'transform' }), shortCircuit: true };
  },
});

const { BarsEngine, replayBarsActionLog, decisionAccepted } = await import(`${virtualRoot}sim/bars/engine.ts`);
const manifest = JSON.parse(readFileSync(`${kit}/dataset/manifest.json`, 'utf8'));
const symbolInfo = manifest.symbols[0];
const rawBars = gunzipSync(readFileSync(`${kit}/dataset/bars/CBBTC.ndjson.gz`));
const bars = rawBars.toString().trim().split('\n').map(JSON.parse);
const symbol = Object.fromEntries(['symbol', 'mint', 'price_scale', 'qty_scale'].map((key) => [key, symbolInfo[key]]));
const base = 29.666935;

function makeDataset(start, stop) {
  const windowBars = bars.slice(start, stop);
  return {
    sha256: manifest.dataset_sha256,
    interval: '1m',
    window: { start_ms: windowBars[0].t - 60_000, end_ms: windowBars.at(-1).t, bars: windowBars.length },
    symbols: [{ ...symbol, bars: windowBars }],
  };
}

function makeHello(data) {
  return {
    type: 'hello', protocol: 'agent-fun/bars-replay/v1', seed: '0', symbols: [symbol],
    capital: { quote: 'USDC', quote_scale: 6, quote_units: '1000000000' },
    bar_interval: '1m', first_close_ms: data.window.start_ms + 60_000,
    caps: { max_open_positions: 1, max_orders_per_bar: 16, max_weight_bps: 10_000, shorts: false, leverage: false },
    fees: { fee_bps: 4, slippage_bps: 2, min_notional_quote_units: '1000000' }, latency_bars: 1,
  };
}

function summarize(run) {
  let peak = BigInt(run.start_quote_units);
  let worst = 0;
  for (const point of run.equity) {
    const equity = BigInt(point.equity_quote_units);
    if (equity > peak) peak = equity;
    worst = Math.max(worst, Number(peak - equity) / Number(peak));
  }
  return {
    pnl: Number(BigInt(run.final_account.cash_quote_units) - BigInt(run.start_quote_units)) / 1e6,
    fills: run.resolutions.filter((fill) => fill.kind === 'order' && fill.status === 'filled').length,
    dd: worst * 100,
  };
}

function divideTowardZero(numerator, denominator) {
  const result = numerator / denominator;
  return Number(result);
}

function score(config, start, stop, includeStress = false) {
  const data = makeDataset(start, stop);
  const engine = new BarsEngine(data, makeHello(data));
  const closes = [];
  let pendingId = null;
  let orderNumber = 0;
  let armed = true;

  for (let batch = engine.nextBatch(); batch !== null; batch = engine.nextBatch()) {
    if (pendingId !== null && batch.fills.some((fill) => fill.client_id === pendingId)) pendingId = null;
    const bar = batch.bars.find((item) => item.symbol === symbol.symbol);
    const holding = batch.account.positions.find((position) => position.symbol === symbol.symbol);
    let orders = [];

    if (bar) {
      const current = BigInt(bar.c);
      closes.push(current);
      let move = null;
      if (closes.length > config.lookback) {
        const prior = closes[closes.length - 1 - config.lookback];
        move = divideTowardZero((current - prior) * 10_000n, prior);
      }

      if (pendingId === null && !holding && move !== null) {
        if (move <= config.entry) armed = true;
        else if (armed && !engine.hello.warmup_bars) {
          const clientId = `o${++orderNumber}`;
          orders = [{ side: 'buy', client_id: clientId, symbol: symbol.symbol, notional_quote_units: batch.account.cash_quote_units, max_slippage_bps: 10_000 }];
          pendingId = clientId;
          armed = false;
        }
      } else if (pendingId === null && holding) {
        const priceFactor = 10n ** BigInt(symbol.qty_scale + symbol.price_scale - data.symbols[0].price_scale - 1);
        const mark = BigInt(holding.qty) * current / priceFactor;
        const basis = BigInt(holding.cost_quote_units);
        const pnlBps = divideTowardZero((mark - basis) * 10_000n, basis);
        if (pnlBps >= config.target || pnlBps <= -config.stop) {
          const clientId = `o${++orderNumber}`;
          orders = [{ side: 'sell', client_id: clientId, symbol: symbol.symbol, qty: holding.qty, max_slippage_bps: 10_000 }];
          pendingId = clientId;
        }
      }
    }

    engine.submit({ type: 'reply', seq: batch.seq, orders });
  }

  const { run } = engine.finish();
  const full = summarize(run);
  if (!includeStress) return { full, run };
  const stress = replayBarsActionLog(data, run.action_log, { feeMultiplier: 2, clampOrders: decisionAccepted(run) });
  return { full, double: summarize(stress) };
}

const lookbacks = [30, 60, 90, 120, 180, 240, 300, 360, 480];
const entries = [0, 20, 40, 60, 80, 120, 160];
const targets = [100, 150, 200, 250, 300, 400, 500, 750];
const stops = [20, 30, 50, 75, 100, 150];
const candidates = [];
let tested = 0;

for (const lookback of lookbacks) {
  for (const entryThreshold of entries) {
    for (const target of targets) {
      for (const stop of stops) {
        const config = { lookback, entry: entryThreshold, target, stop };
        const result = score(config, 0, bars.length);
        tested += 1;
        if (result.full.pnl <= base || result.full.fills < 5 || result.full.dd > 15) continue;

        const stressed = score(config, 0, bars.length, true).double;
        if (stressed.pnl <= 0) continue;
        const slices = [];
        for (let start = 0; start < bars.length; start += 360) {
          slices.push(score(config, start, Math.min(start + 360, bars.length)).full);
        }
        candidates.push({ ...config, full: result.full, double: stressed, slices });
      }
    }
  }
  if (lookback % 120 === 0) {
    console.error(`lookback ${lookback}: ${tested} configurations checked; ${candidates.length} meet the full-window and fee gates`);
  }
}

for (const candidate of candidates) {
  candidate.worstSlice = Math.min(...candidate.slices.map((slice) => slice.pnl));
  candidate.sliceSum = candidate.slices.reduce((total, slice) => total + slice.pnl, 0);
  candidate.sliceStable = candidate.worstSlice >= -5;
}

candidates.sort((left, right) => Number(right.sliceStable) - Number(left.sliceStable)
  || right.worstSlice - left.worstSlice
  || right.sliceSum - left.sliceSum
  || right.double.pnl - left.double.pnl
  || right.full.pnl - left.full.pnl);

const output = {
  source: createHash('sha256').update(compressed).digest('hex'),
  dataset: manifest.dataset_sha256,
  baseline: base,
  tested,
  passing: candidates.filter((candidate) => candidate.sliceStable),
  nearMisses: candidates.slice(0, 12),
};
const resultFile = resolve(entry, 'research/evidence/parameter-sweep.json');
await import('node:fs/promises').then(({ writeFile }) => writeFile(resultFile, JSON.stringify(output, null, 2) + '\n'));
console.log(JSON.stringify({ tested: output.tested, passing: output.passing.length, selected: output.passing[0] ?? output.nearMisses[0] ?? null }, null, 2));
