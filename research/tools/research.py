"""Small one-order research replay; official replay remains the final authority."""

from dataclasses import asdict, replace
import gzip
import itertools
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import main
import makefun_bars


def load_bars():
    source = ROOT.parent / "kit/btc-race-4h-20261129-1500-kit/dataset/bars/CBBTC.ndjson.gz"
    with gzip.open(source, "rt") as stream:
        return [json.loads(line) for line in stream]


def replay(parameters, bars, multiplier=1, fixed_orders=None):
    with gzip.open(ROOT / "evidence/initial-dev.run.json.gz", "rt") as stream:
        hello = json.load(stream)["hello"]
    state = makefun_bars.BarsState(hello)
    strategy = main.RegimeScalper(parameters)
    cash = 1_000_000_000
    quantity = 0
    cost = 0
    pending = []
    previous_close = None
    equity_peak = cash
    drawdown = 0.0
    orders = []
    trades = 0
    minimum_buy = None
    rejected = 0
    fee_bps = 4 * multiplier
    for sequence, raw_bar in enumerate(bars):
        bar = {**raw_bar, "symbol": "CBBTC"}
        fills = []
        opening = int(bar["o"])
        close = int(bar["c"])
        depth = int(bar["o_depth"][0])
        for order in pending:
            side = order["side"]
            fill = {"side": side, "symbol": "CBBTC", "status": "filled", "price": "0"}
            if side == "buy":
                amount = int(order["notional_quote_units"])
                if fixed_orders is not None:
                    amount = min(amount, cash)
                spend = amount * (10_000 - fee_bps) // 10_000
                price = opening * 10_002 * (depth + spend) // (10_000 * depth)
                filled_qty = spend * 10_000_000 // price
                valid = amount <= cash and price * 10_000 <= previous_close * (10_000 + order["max_slippage_bps"])
                if valid:
                    cash -= amount
                    quantity += filled_qty
                    cost += amount
                    minimum_buy = amount if minimum_buy is None else min(minimum_buy, amount)
            else:
                filled_qty = int(order["qty"])
                if fixed_orders is not None:
                    filled_qty = min(filled_qty, quantity)
                value = filled_qty * opening // 10_000_000
                price = max(1, opening * 9998 * depth // (10_000 * (depth + value)))
                gross = filled_qty * price // 10_000_000
                valid = filled_qty <= quantity and price * 10_000 >= previous_close * (10_000 - order["max_slippage_bps"])
                if valid:
                    cash += gross * (10_000 - fee_bps) // 10_000
                    cost = cost * (quantity - filled_qty) // quantity if quantity else 0
                    quantity -= filled_qty
            fill["price"] = str(price)
            if valid:
                trades += 1
            else:
                fill["status"] = "rejected"
                rejected += 1
            fills.append(fill)
        equity = cash + quantity * close // 10_000_000
        equity_peak = max(equity_peak, equity)
        drawdown = max(drawdown, 1 - equity / equity_peak)
        account = {
            "cash_quote_units": str(cash), "equity_quote_units": str(equity),
            "positions": [{"symbol": "CBBTC", "qty": str(quantity), "cost_quote_units": str(cost)}] if quantity else [],
        }
        batch = {"type": "batch", "seq": sequence, "t": bar["t"], "bars": [bar], "fills": fills, "account": account}
        state.apply_batch(batch)
        pending = strategy.on_batch(state, batch) if fixed_orders is None else fixed_orders[sequence]
        orders.append(pending)
        previous_close = close
    if quantity:
        depth = int(bars[-1]["c_depth"][0])
        value = quantity * previous_close // 10_000_000
        price = max(1, previous_close * 9998 * depth // (10_000 * (depth + value)))
        gross = quantity * price // 10_000_000
        cash += gross * (10_000 - fee_bps) // 10_000
    drawdown = max(drawdown, 1 - cash / equity_peak)
    return {
        "pnl": (cash - 1_000_000_000) / 1e6, "trades": trades,
        "dd_pct": drawdown * 100, "min_buy": minimum_buy / 1e6 if minimum_buy else None,
        "rejected": rejected,
    }, orders


def evaluate(parameters, bars):
    whole, orders = replay(parameters, bars)
    stressed, unused_orders = replay(parameters, bars, multiplier=2, fixed_orders=orders)
    slices = [replay(parameters, bars[start:start + 360])[0] for start in range(0, len(bars), 360)]
    return {"parameters": asdict(parameters), "dev": whole, "double_fee": stressed, "slices": slices}


def main_search():
    bars = load_bars()
    initial = replay(main.Parameters(), bars)[0]
    print("Independent replay:", initial, flush=True)
    official = json.loads((ROOT / "evidence/dev-run-1.summary.json").read_text())
    if initial["pnl"] != official["net_pnl_usdc"] or initial["trades"] != official["trades"]:
        raise RuntimeError("Research replay disagrees with the final official replay")
    results = []
    settings = main.Parameters()
    candidates = itertools.product([0.20, 0.45, 0.70], [6, 12], [36, 72], [3.0, 8.0], ["breakout", "pullback", "recovery"], [30, 60])
    for exposure, fast_span, slow_span, trail_atr, trend_entry, forecast_bars in candidates:
        parameters = replace(settings, exposure=exposure, fast_span=fast_span, lookback=slow_span,
                             slow_span=slow_span, trail_atr=trail_atr, stop_atr=trail_atr,
                             trend_slope=0.20, range_slope=0.25, range_efficiency=0.45, trend_entry=trend_entry,
                             forecast_bars=forecast_bars, max_hold=120)
        results.append(evaluate(parameters, bars))
    results.sort(key=lambda result: (min(part["pnl"] for part in result["slices"]), result["double_fee"]["pnl"]), reverse=True)
    encoded = (json.dumps(results, indent=2) + "\n").encode()
    (ROOT / "evidence/research-adaptive-sizing.json.gz").write_bytes(gzip.compress(encoded, mtime=0))
    for result in sorted(results, key=lambda result: result["dev"]["pnl"], reverse=True)[:5]:
        print(json.dumps({"parameters": result["parameters"], "dev": result["dev"], "double_fee_pnl": result["double_fee"]["pnl"], "slice_pnl": [part["pnl"] for part in result["slices"]]}), flush=True)
    print("Configs:", len(results), "full gates passing:", sum(result["dev"]["pnl"] >= 16.386275 and result["dev"]["trades"] >= 20 and result["double_fee"]["pnl"] > 0 and min(part["pnl"] for part in result["slices"]) >= -5 for result in results))


if __name__ == "__main__":
    main_search()
