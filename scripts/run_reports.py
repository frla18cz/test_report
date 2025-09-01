#!/usr/bin/env python3
import argparse
import shutil
import subprocess
from pathlib import Path


def run(cmd: list[str]) -> None:
    print("$", " ".join(cmd))
    subprocess.run(cmd, check=True)


def main():
    p = argparse.ArgumentParser(description="Central runner: clean, parse flows, generate reports (HTML+PDF), and summary CSV")
    p.add_argument("--csv", default="NAV-binance - Sheet1-2.csv")
    p.add_argument("--clean", action="store_true", help="Remove existing reports/ before generating")
    p.add_argument("--only-investor", help="Generate only for this investor (exact match)")
    p.add_argument("--date-col", default="Datum")
    p.add_argument("--investor-col", default="Účet")
    p.add_argument("--nav-col", default="NAV")
    p.add_argument("--flow-col", default="FlowUSD")
    p.add_argument("--btc-price-col", default="BTC price")
    p.add_argument("--eth-price-col", default="ETH price")
    args = p.parse_args()

    repo = Path(__file__).resolve().parents[1]
    reports = repo / "reports"

    if args.clean and reports.exists():
        print(f"Cleaning directory: {reports}")
        shutil.rmtree(reports, ignore_errors=True)

    # 1) Parse flows from notes (creates backup)
    run([
        str(repo / ".venv/bin/python"),
        str(repo / "scripts/add_flow_from_notes.py"),
        "--csv", str(repo / args.csv),
        "--backup",
    ])

    # 2) Generate basic reports (HTML + PDF)
    gen_cmd = [
        str(repo / ".venv/bin/python"),
        str(repo / "scripts/generate_basic_reports.py"),
        "--csv", str(repo / args.csv),
        "--date-col", args.date_col,
        "--investor-col", args.investor_col,
        "--nav-col", args.nav_col,
        "--flow-col", args.flow_col,
        "--btc-price-col", args.btc_price_col,
        "--eth-price-col", args.eth_price_col,
    ]
    if args.only_investor:
        gen_cmd += ["--only-investor", args.only_investor]
    run(gen_cmd)

    # 2b) Generate USD-only basic reports (no benchmark)
    gen_cmd_usd = gen_cmd + ["--no-benchmark"]
    run(gen_cmd_usd)

    # 3) Generate CSV summary
    sum_cmd = [
        str(repo / ".venv/bin/python"),
        str(repo / "scripts/summarize_reports.py"),
        "--csv", str(repo / args.csv),
        "--date-col", args.date_col,
        "--investor-col", args.investor_col,
        "--nav-col", args.nav_col,
        "--flow-col", args.flow_col,
        "--btc-price-col", args.btc_price_col,
        "--eth-price-col", args.eth_price_col,
        "--out-csv", str(reports / "summary.csv"),
    ]
    if args.only_investor:
        sum_cmd += ["--only-investor", args.only_investor]
    run(sum_cmd)


if __name__ == "__main__":
    main()

