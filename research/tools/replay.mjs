import { spawn } from 'node:child_process';
import { createHash } from 'node:crypto';
import { readFileSync, mkdirSync, writeFileSync } from 'node:fs';
import { registerHooks, stripTypeScriptTypes } from 'node:module';
import { resolve } from 'node:path';
import { createInterface } from 'node:readline';
import { pathToFileURL } from 'node:url';
import { gunzipSync, gzipSync } from 'node:zlib';

const options = Object.fromEntries(process.argv.slice(2).map((argument) => {
  const normalized = argument.replace(/^--/, '');
  const separator = normalized.indexOf('=');
  return separator < 0 ? [normalized, true] : [normalized.slice(0, separator), normalized.slice(separator + 1)];
}));
const kit = resolve(options.kit ?? '../kit/btc-race-4h-20261129-1500-kit');
const evidence = resolve(options.out ?? 'evidence');
const compressedHarness = readFileSync(`${kit}/harness/harness-src.tar.gz`);
const archive = gunzipSync(compressedHarness);
const sources = new Map();
for (let offset = 0; offset + 512 <= archive.length;) {
  const header = archive.subarray(offset, offset + 512);
  const filename = header.subarray(0, 100).toString().replace(/\0.*$/, '');
  const size = Number.parseInt(header.subarray(124, 136).toString().replace(/\0.*$/, '').trim() || '0', 8);
  if (filename.endsWith('.ts')) sources.set(filename, archive.subarray(offset + 512, offset + 512 + size).toString());
  offset += 512 + Math.ceil(size / 512) * 512;
}
const virtualRoot = 'file:///__makefun_frozen_harness__/';
const zod = pathToFileURL(resolve(options.zod ?? '/opt/hatch/skills/spaces/ts-runtime/dist/space-ts-deps/node_modules/zod/index.js')).href;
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
    const source = sources.get(url.slice(virtualRoot.length));
    if (source === undefined) throw new Error(`Missing frozen harness module: ${url}`);
    return { format: 'module', source: stripTypeScriptTypes(source, { mode: 'transform' }), shortCircuit: true };
  },
});
const { BarsEngine, replayBarsActionLog, decisionAccepted } = await import(`${virtualRoot}sim/bars/engine.ts`);
const manifest = JSON.parse(readFileSync(`${kit}/dataset/manifest.json`, 'utf8'));
const compressedBars = readFileSync(`${kit}/dataset/bars/CBBTC.ndjson.gz`);
const uncompressedBars = gunzipSync(compressedBars);
const digest = (bytes) => createHash('sha256').update(bytes).digest('hex');
if (digest(compressedBars) !== manifest.symbols[0].sha256 || digest(uncompressedBars) !== manifest.dataset_sha256) {
  throw new Error('Frozen dev data digest mismatch');
}
const allBars = uncompressedBars.toString().trim().split('\n').map(JSON.parse);
const symbol = Object.fromEntries(['symbol', 'mint', 'price_scale', 'qty_scale'].map((key) => [key, manifest.symbols[0][key]]));
mkdirSync(evidence, { recursive: true });

function dataset(start = 0, stop = allBars.length) {
  const bars = allBars.slice(start, stop);
  return {
    sha256: manifest.dataset_sha256,
    interval: '1m',
    window: { start_ms: bars[0].t - 60_000, end_ms: bars.at(-1).t, bars: bars.length },
    symbols: [{ ...symbol, bars }],
  };
}

function hello(data) {
  return {
    type: 'hello', protocol: 'agent-fun/bars-replay/v1', seed: '0', symbols: [symbol],
    capital: { quote: 'USDC', quote_scale: 6, quote_units: '1000000000' },
    bar_interval: '1m', first_close_ms: data.window.start_ms + 60_000,
    caps: { max_open_positions: 1, max_orders_per_bar: 16, max_weight_bps: 10_000, shorts: false, leverage: false },
    fees: { fee_bps: 4, slippage_bps: 2, min_notional_quote_units: '100000000' }, latency_bars: 1,
  };
}

function summarize(run) {
  let peak = BigInt(run.start_quote_units);
  let maxDrawdown = 0;
  for (const point of run.equity) {
    const equity = BigInt(point.equity_quote_units);
    if (equity > peak) peak = equity;
    maxDrawdown = Math.max(maxDrawdown, Number(peak - equity) / Number(peak));
  }
  const ownFills = run.resolutions.filter((fill) => fill.kind === 'order' && fill.status === 'filled');
  const buys = ownFills.filter((fill) => fill.side === 'buy');
  const rejections = run.resolutions.filter((fill) => fill.status === 'rejected');
  return {
    net_pnl_usdc: Number(BigInt(run.final_account.cash_quote_units) - BigInt(run.start_quote_units)) / 1e6,
    trades: ownFills.length, buys: buys.length,
    minimum_buy_usdc: buys.length ? Math.min(...buys.map((fill) => Number(fill.notional_quote_units) / 1e6)) : null,
    max_drawdown_pct: maxDrawdown * 100,
    fees_usdc: run.per_symbol.reduce((total, row) => total + Number(row.fees_quote_units) / 1e6, 0),
    rejections: rejections.map((fill) => ({ seq: fill.seq, reason: fill.reason })),
    no_future_bars: run.no_future_bars, aborted: run.aborted,
  };
}

async function execute(label, command, args, start = 0, stop = allBars.length) {
  const data = dataset(start, stop);
  const engine = new BarsEngine(data, hello(data));
  const child = spawn(command, args, {
    stdio: ['pipe', 'pipe', 'pipe'],
    env: { ...process.env, PYTHONHASHSEED: '0', PYTHONDONTWRITEBYTECODE: '1' },
  });
  const lines = createInterface({ input: child.stdout })[Symbol.asyncIterator]();
  let stderr = '';
  child.stderr.on('data', (bytes) => { stderr += bytes; });
  const exited = new Promise((accept, reject) => {
    child.on('error', reject);
    child.on('exit', (code) => code === 0 ? accept() : reject(new Error(`${label} exited ${code}: ${stderr}`)));
  });
  exited.catch(() => {});
  const replies = [];
  const messages = [JSON.stringify(engine.hello) + '\n'];
  child.stdin.write(JSON.stringify(engine.hello) + '\n');
  for (let batch; (batch = engine.nextBatch()) !== null;) {
    const message = JSON.stringify(batch) + '\n';
    messages.push(message);
    child.stdin.write(message);
    const next = await lines.next();
    if (next.done) throw new Error(`${label} ended before reply ${batch.seq}: ${stderr}`);
    replies.push(next.value + '\n');
    engine.submit(JSON.parse(next.value));
  }
  const { done, run } = engine.finish();
  const ending = JSON.stringify(done) + '\n';
  messages.push(ending);
  child.stdin.end(ending);
  await exited;
  const extra = await lines.next();
  if (!extra.done) throw new Error(`${label}: unexpected stdout after final reply`);
  const bytes = replies.join('');
  writeFileSync(`${evidence}/${label}.orders.ndjson`, bytes);
  writeFileSync(`${evidence}/${label}.input.ndjson.gz`, gzipSync(messages.join('')));
  writeFileSync(`${evidence}/${label}.run.json.gz`, gzipSync(JSON.stringify(run) + '\n'));
  const stressed = replayBarsActionLog(data, run.action_log, { feeMultiplier: 2, clampOrders: decisionAccepted(run) });
  writeFileSync(`${evidence}/${label}.double-fee-run.json.gz`, gzipSync(JSON.stringify(stressed) + '\n'));
  const result = {
    label, start_bar: start, end_bar: stop,
    ...summarize(run), orders_sha256: digest(bytes),
    doubled_fees: summarize(stressed),
    provenance: {
      dataset_sha256: manifest.dataset_sha256,
      harness_archive_sha256: digest(compressedHarness),
      bars_engine_sha256: digest(sources.get('sim/bars/engine.ts')),
      bot_source_sha256: digest(readFileSync(args.at(-1))),
      node_version: process.version, seed: run.hello.seed,
      scored_start_ms: run.window.start_ms, scored_end_ms: run.window.end_ms,
    },
  };
  writeFileSync(`${evidence}/${label}.summary.json`, JSON.stringify(result, null, 2) + '\n');
  console.log(JSON.stringify(result));
  return result;
}

if (options.baselines) {
  const results = [];
  for (const name of ['adx-momentum', 'ema-cross', 'momentum', 'rsi-bollinger', 'buy-and-hold', 'hold-cash']) {
    results.push(await execute(`baseline-${name}`, 'python3', [resolve('tools/process_bridge.py'), process.execPath, `${kit}/baselines/${name}/main.ts`]));
  }
  writeFileSync(`${evidence}/baselines.json`, JSON.stringify(results, null, 2) + '\n');
} else {
  const python = options.python ?? 'python3';
  const entry = resolve(options.entry ?? 'main.py');
  await execute(options.label ?? 'dev-run-1', python, ['-P', '-s', entry], Number(options.start ?? 0), Number(options.stop ?? allBars.length));
}
