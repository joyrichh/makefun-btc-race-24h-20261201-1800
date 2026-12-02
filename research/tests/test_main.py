import gzip
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import main
from makefun_bars import BarsState, Holding


class MomentumProtocolTests(unittest.TestCase):
    def setUp(self):
        with gzip.open(ROOT / "research/evidence/resume-audit-pre-1.input.ndjson.gz", "rt") as stream:
            self.hello = json.loads(stream.readline())
        self.hello["symbols"][0].update(price_scale=0, qty_scale=0)
        self.state = BarsState(self.hello)
        self.trader = main.MomentumTrader()
        self.trader.closes.extend([10_000] * main.LOOKBACK_BARS)

    def batch(self, close=10_030, fills=None, bars=None):
        return {
            "seq": 40,
            "bars": [{"symbol": main.SYMBOL, "c": str(close)}] if bars is None else bars,
            "fills": [] if fills is None else fills,
        }

    def decide(self, close=10_030, fills=None):
        batch = self.batch(close, fills)
        self.state.seq = batch["seq"]
        return self.trader.on_batch(self.state, batch)

    def test_signed_integer_division_truncates_toward_zero(self):
        self.assertEqual(main._truncate_ratio(29, 10), 2)
        self.assertEqual(main._truncate_ratio(-29, 10), -2)

    def test_requires_thirty_prior_closes(self):
        self.trader.closes.clear()
        for unused in range(main.LOOKBACK_BARS):
            self.assertEqual(self.decide(), [])

    def test_warmup_collects_history_then_allows_first_scored_order(self):
        self.state.warmup_bars = 41
        self.assertEqual(self.decide(), [])
        self.assertEqual(len(self.trader.closes), 31)
        self.state.warmup_bars = 40
        self.assertEqual(self.decide()[0]["side"], "buy")

    def test_missing_symbol_does_not_extend_history(self):
        before = list(self.trader.closes)
        self.assertEqual(self.trader.on_batch(self.state, self.batch(bars=[])), [])
        self.assertEqual(list(self.trader.closes), before)

    def test_cash_below_advertised_minimum_does_not_consume_id(self):
        self.state.cash = 99_999_999
        self.assertEqual(self.decide(), [])
        self.assertEqual(self.trader.order_number, 0)
        self.assertTrue(self.trader.armed)

    def test_cash_equal_to_advertised_minimum_can_buy(self):
        self.state.cash = 100_000_000
        order = self.decide()[0]
        self.assertEqual(order["notional_quote_units"], self.state.cash)
        self.assertEqual(order["client_id"], "m1")

    def test_zero_cash_never_creates_zero_amount_order(self):
        self.state.hello["fees"]["min_notional_quote_units"] = "0"
        self.state.cash = 0
        self.assertEqual(self.decide(), [])

    def test_unrelated_fill_does_not_release_pending_order(self):
        self.trader.pending_id = "m7"
        self.assertEqual(self.decide(fills=[{"client_id": "m6"}]), [])
        self.assertEqual(self.trader.pending_id, "m7")

    def test_rejected_buy_releases_pending_without_immediate_reentry(self):
        self.trader.pending_id = "m7"
        self.trader.armed = False
        self.assertEqual(self.decide(fills=[{"client_id": "m7", "status": "rejected"}]), [])
        self.assertIsNone(self.trader.pending_id)
        self.assertFalse(self.trader.armed)

    def test_signal_must_reset_before_reentry(self):
        self.trader.armed = False
        self.assertEqual(self.decide(10_020), [])
        self.assertTrue(self.trader.armed)
        self.assertEqual(self.decide()[0]["side"], "buy")

    def test_zero_quantity_position_is_flat(self):
        self.state.positions[main.SYMBOL] = Holding(0, 0)
        self.assertEqual(self.decide()[0]["side"], "buy")

    def test_positive_quantity_zero_cost_is_closed_without_division(self):
        self.state.positions[main.SYMBOL] = Holding(1, 0)
        order = self.decide()[0]
        self.assertEqual(order["side"], "sell")
        self.assertEqual(order["qty"], 1)

    def test_position_inside_exit_band_is_held(self):
        self.state.positions[main.SYMBOL] = Holding(1, 10_000_000_000)
        self.assertEqual(self.decide(), [])

    def test_take_profit_boundary_sells(self):
        self.state.positions[main.SYMBOL] = Holding(1, 10_000_000_000)
        self.assertEqual(self.decide(10_150)[0]["side"], "sell")

    def test_adverse_exit_boundary_sells(self):
        self.state.positions[main.SYMBOL] = Holding(1, 10_000_000_000)
        self.assertEqual(self.decide(9_900)[0]["side"], "sell")

    def test_known_done_reasons_release_pending_without_order(self):
        for reason in ("end_of_data", "aborted"):
            with self.subTest(reason=reason):
                self.trader.pending_id = "m7"
                self.assertIsNone(self.trader.on_done(self.state, {"reason": reason}))
                self.assertIsNone(self.trader.pending_id)

    def test_unknown_done_reason_is_rejected(self):
        with self.assertRaises(RuntimeError):
            self.trader.on_done(self.state, {"reason": "unexpected"})


if __name__ == "__main__":
    unittest.main()
