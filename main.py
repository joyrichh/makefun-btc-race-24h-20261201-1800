from collections import deque
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "vendor"))

from makefun_bars import BarsState, run


SYMBOL = "CBBTC"
LOOKBACK_BARS = 30
ENTRY_BPS = 20
TAKE_PROFIT_BPS = 150
ADVERSE_EXIT_BPS = 100
MAX_SLIPPAGE_BPS = 250
BASIS_POINTS = 10_000


def _truncate_ratio(numerator, denominator):
    if numerator >= 0:
        return numerator // denominator
    return -((-numerator) // denominator)


class MomentumTrader:
    def __init__(self):
        self.closes = deque(maxlen=LOOKBACK_BARS + 1)
        self.armed = True
        self.pending_id = None
        self.order_number = 0

    def _order_id(self):
        self.order_number += 1
        return f"m{self.order_number}"

    def on_batch(self, state: BarsState, batch):
        for fill in batch["fills"]:
            if fill.get("client_id") == self.pending_id:
                self.pending_id = None

        bar = next((item for item in batch["bars"] if item["symbol"] == SYMBOL), None)
        if bar is None:
            return []

        close = int(bar["c"])
        self.closes.append(close)
        if state.warming_up or self.pending_id is not None or len(self.closes) <= LOOKBACK_BARS:
            return []

        lagged_close = self.closes[0]
        momentum_bps = _truncate_ratio((close - lagged_close) * BASIS_POINTS, lagged_close)
        holding = state.positions.get(SYMBOL)

        if holding is None or holding.qty == 0:
            if momentum_bps <= ENTRY_BPS:
                self.armed = True
                return []
            minimum_order = max(1, int(state.hello["fees"]["min_notional_quote_units"]))
            if not self.armed or state.cash < minimum_order:
                return []

            order_id = self._order_id()
            self.pending_id = order_id
            self.armed = False
            return [
                {
                    "side": "buy",
                    "client_id": order_id,
                    "symbol": SYMBOL,
                    "notional_quote_units": state.cash,
                    "max_slippage_bps": MAX_SLIPPAGE_BPS,
                }
            ]

        if holding.cost > 0:
            marked_value = state.value(SYMBOL, holding.qty, price=close)
            profit_bps = _truncate_ratio(
                (marked_value - holding.cost) * BASIS_POINTS,
                holding.cost,
            )
            if profit_bps < TAKE_PROFIT_BPS and profit_bps > -ADVERSE_EXIT_BPS:
                return []

        order_id = self._order_id()
        self.pending_id = order_id
        return [
            {
                "side": "sell",
                "client_id": order_id,
                "symbol": SYMBOL,
                "qty": holding.qty,
                "max_slippage_bps": MAX_SLIPPAGE_BPS,
            }
        ]

    def on_done(self, state: BarsState, done):
        if done["reason"] not in {"end_of_data", "aborted"}:
            raise RuntimeError("unexpected terminal reason")
        self.pending_id = None


def main():
    trader = MomentumTrader()
    run(trader.on_batch, on_done=trader.on_done)


if __name__ == "__main__":
    main()
