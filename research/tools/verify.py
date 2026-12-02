"""Verify recorded engine evidence; return failure when any required gate fails."""

import ast
from dataclasses import asdict
from decimal import Decimal
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
EVIDENCE = ROOT / "evidence"
sys.path.insert(0, str(ROOT))

import main


def read_run(label, doubled=False):
    suffix = "double-fee-run" if doubled else "run"
    with gzip.open(EVIDENCE / f"{label}.{suffix}.json.gz", "rt") as stream:
        return json.load(stream)


def metrics(run):
    peak = int(run["start_quote_units"])
    maximum_drawdown = Decimal(0)
    for point in run["equity"]:
        equity = int(point["equity_quote_units"])
        peak = max(peak, equity)
        maximum_drawdown = max(maximum_drawdown, Decimal(peak - equity) / Decimal(peak))
    fills = [fill for fill in run["resolutions"] if fill["kind"] == "order" and fill["status"] == "filled"]
    buys = [int(fill["notional_quote_units"]) for fill in fills if fill["side"] == "buy"]
    return {
        "net_pnl_usdc": str(Decimal(int(run["final_account"]["cash_quote_units"]) - int(run["start_quote_units"])) / 1_000_000),
        "trades": len(fills),
        "minimum_buy_usdc": str(Decimal(min(buys)) / 1_000_000) if buys else None,
        "max_drawdown_pct": str(maximum_drawdown * 100),
        "causal": run["no_future_bars"] and run["aborted"] is None,
        "rejections": sum(fill["status"] == "rejected" for fill in run["resolutions"]),
    }


def main_verify():
    first = (EVIDENCE / "dev-run-1.orders.ndjson").read_bytes()
    second = (EVIDENCE / "dev-run-2.orders.ndjson").read_bytes()
    audited = (EVIDENCE / "runtime-audit.orders.ndjson").read_bytes()
    normal_run = read_run("dev-run-1")
    repeated_run = read_run("dev-run-2")
    final = metrics(normal_run)
    doubled = metrics(read_run("dev-run-1", doubled=True))
    baseline_rows = json.loads((EVIDENCE / "baselines.json").read_text())
    best = max(Decimal(str(row["net_pnl_usdc"])) for row in baseline_rows)
    target = max(Decimal(15), best + 10)
    slices = [metrics(read_run(f"slice-{number}")) for number in range(1, 5)]
    sdk_digest = hashlib.sha256((ROOT / "makefun_bars.py").read_bytes()).hexdigest()
    allowed_imports = {"collections", "dataclasses", "pathlib", "sys", "makefun_bars", "json", "re"}
    runtime_imports = set()
    for filename in ("main.py", "makefun_bars.py"):
        tree = ast.parse((ROOT / filename).read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                runtime_imports.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                runtime_imports.add(node.module.split(".")[0])
    source_digest = hashlib.sha256((ROOT / "main.py").read_bytes()).hexdigest()
    summaries = [json.loads((EVIDENCE / f"{label}.summary.json").read_text()) for label in ("dev-run-1", "dev-run-2", "slice-1", "slice-2", "slice-3", "slice-4")]
    checks = {
        "dev_profit_at_least_15": Decimal(final["net_pnl_usdc"]) >= 15,
        "beats_best_baseline_by_10": Decimal(final["net_pnl_usdc"]) >= best + 10,
        "at_least_20_own_filled_trades": final["trades"] >= 20,
        "every_buy_at_least_100": final["minimum_buy_usdc"] is not None and Decimal(final["minimum_buy_usdc"]) >= 100,
        "dev_drawdown_at_most_15_percent": Decimal(final["max_drawdown_pct"]) <= 15,
        "doubled_fees_positive": Decimal(doubled["net_pnl_usdc"]) > 0,
        "all_slices_above_minus_5_usdc": all(Decimal(part["net_pnl_usdc"]) >= -5 for part in slices),
        "identical_orders_two_processes": first == second,
        "identical_official_engine_runs": normal_run == repeated_run,
        "runtime_effects_blocked_same_orders": first == audited,
        "official_causality_audit": final["causal"] and doubled["causal"] and all(part["causal"] for part in slices),
        "no_rejected_orders": final["rejections"] == doubled["rejections"] == 0,
        "six_baselines_measured": len(baseline_rows) == 6 and len({row["label"] for row in baseline_rows}) == 6,
        "final_source_matches_recorded_runs": all(row["provenance"]["bot_source_sha256"] == source_digest for row in summaries),
        "runtime_imports_stdlib_and_sdk_only": runtime_imports <= allowed_imports,
        "sdk_byte_identical": sdk_digest == "80452b00d2eb1e9c959e73d41cda6ca726cdbe7bfa4065d48278c22eccd276ff",
        "prompt_exact": (ROOT / "prompt.txt").read_bytes() == b"garap bounty ini sampai jadi yang terbaik\n",
        "license_spdx_and_copyright": (ROOT / "LICENSE").read_text().startswith("SPDX-License-Identifier: MIT\n") and "Copyright (c) 2026 joyrichh" in (ROOT / "LICENSE").read_text(),
    }
    result = {
        "status": "PASS" if all(checks.values()) else "FAIL_DO_NOT_SUBMIT",
        "checks": checks, "dev": final, "doubled_fees": doubled, "slices": slices,
        "best_baseline_pnl_usdc": str(best), "required_pnl_usdc": str(target),
        "baseline_difference_usdc": str(Decimal(final["net_pnl_usdc"]) - best),
        "orders_sha256": hashlib.sha256(first).hexdigest(),
        "orders_bytes": len(first), "reply_count": len(first.splitlines()),
        "main_sha256": source_digest, "sdk_sha256": sdk_digest,
        "parameters": asdict(main.Parameters()),
        "local_python_version": sys.version.split()[0], "python_3_13_execution_verified": sys.version_info[:2] == (3, 13),
        "slice_loss_threshold_usdc": -5,
    }
    (EVIDENCE / "verification.json").write_text(json.dumps(result, indent=2) + "\n")
    for check, passed in checks.items():
        print(f"{'PASS' if passed else 'FAIL'} {check}")
    print(result["status"])
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main_verify())
