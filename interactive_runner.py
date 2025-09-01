import argparse
import subprocess
import sys
from pathlib import Path
import pandas as pd
import shutil

# --- Configuration ---
DEFAULT_CSV = "NAV-binance - Sheet1-2.csv"
REPORTS_DIR = "reports"
BASIC_REPORTS_SCRIPT = "scripts/generate_basic_reports.py"
# Default column names, can be overridden by args
DEFAULT_INVESTOR_COL = "Účet"
DEFAULT_DATE_COL = "Datum"
DEFAULT_NAV_COL = "NAV"
DEFAULT_FLOW_COL = "FlowUSD"
DEFAULT_BTC_PRICE_COL = "BTC price"
DEFAULT_ETH_PRICE_COL = "ETH price"

def get_python_executable() -> str:
    """Find the python executable in the virtual environment."""
    venv_path = Path(".venv")
    if not venv_path.is_dir():
        print("🐍 Python virtual environment not found. Please run:", file=sys.stderr)
        print("   python3 -m venv .venv", file=sys.stderr)
        print("   .venv/bin/pip install -r requirements.txt", file=sys.stderr)
        sys.exit(1)
    
    python_exec = venv_path / "bin" / "python"
    if not python_exec.exists():
        print(f"❌ Python executable not found at {python_exec}", file=sys.stderr)
        sys.exit(1)
        
    return str(python_exec)

def get_investors(csv_path: Path, investor_col: str) -> list[str]:
    """Reads the CSV and returns a unique list of investors."""
    if not csv_path.exists():
        print(f"❌ CSV file not found at: {csv_path}", file=sys.stderr)
        return []
    try:
        df = pd.read_csv(csv_path)
        if investor_col not in df.columns:
            print(f"❌ Investor column '{investor_col}' not found in the CSV.", file=sys.stderr)
            return []
        return sorted(df[investor_col].dropna().unique().tolist())
    except Exception as e:
        print(f"❌ Failed to read investors from CSV: {e}", file=sys.stderr)
        return []

def run_command(cmd: list[str]):
    """Runs a command and prints its output."""
    print(f"\n▶️  Running: {' '.join(cmd)}\n")
    try:
        # Using capture_output=True and text=True to handle stdout/stderr
        result = subprocess.run(cmd, check=True, text=True, capture_output=True)
        if result.stdout:
            print(result.stdout)
        if result.stderr:
            print(result.stderr, file=sys.stderr)
    except subprocess.CalledProcessError as e:
        print(f"❌ Command failed with exit code {e.returncode}", file=sys.stderr)
        if e.stdout:
            print(e.stdout, file=sys.stderr)
        if e.stderr:
            print(e.stderr, file=sys.stderr)
    except FileNotFoundError:
        print(f"❌ Command not found. Is everything installed correctly?", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description="Interactive runner for generating reports.")
    parser.add_argument("--csv", default=DEFAULT_CSV, help=f"Path to the input CSV file (default: {DEFAULT_CSV})")
    parser.add_argument("--investor-col", default=DEFAULT_INVESTOR_COL)
    parser.add_argument("--date-col", default=DEFAULT_DATE_COL)
    parser.add_argument("--nav-col", default=DEFAULT_NAV_COL)
    parser.add_argument("--flow-col", default=DEFAULT_FLOW_COL)
    parser.add_argument("--btc-price-col", default=DEFAULT_BTC_PRICE_COL)
    parser.add_argument("--eth-price-col", default=DEFAULT_ETH_PRICE_COL)

    args = parser.parse_args()

    python_exec = get_python_executable()
    csv_path = Path(args.csv)
    
    investors = get_investors(csv_path, args.investor_col)
    if not investors:
        sys.exit(1)

    print("--- Report Generation ---")

    # 1. Choose investor(s)
    print("\n👥 Step 1: Select investor(s)")
    print("0) All investors (default)")
    for i, name in enumerate(investors, 1):
        print(f"{i}) {name}")
    
    choice = input(f"Enter number (0-{len(investors)}) [0]: ").strip()
    target_investor = None
    try:
        choice_idx = int(choice or 0)
        if choice_idx == 0:
            print(" -> Generating for all investors.")
        elif 1 <= choice_idx <= len(investors):
            target_investor = investors[choice_idx - 1]
            print(f" -> Generating for: {target_investor}")
        else:
            print("❌ Invalid selection. Aborting.")
            sys.exit(1)
    except ValueError:
        print("❌ Invalid input. Please enter a number. Aborting.")
        sys.exit(1)

    # 2. Choose report type
    print("\n📊 Step 2: Select report type")
    print("1) With Benchmark")
    print("2) USD Only (no benchmark)")
    print("3) Both (default)")
    
    report_type_choice = input("Enter number (1-3) [3]: ").strip()
    run_benchmark = True
    run_usd_only = True
    if report_type_choice == "1":
        run_usd_only = False
        print(" -> Report type: With Benchmark")
    elif report_type_choice == "2":
        run_benchmark = False
        print(" -> Report type: USD Only")
    else:
        print(" -> Report type: Both")

    # 3. Clean directory?
    print("\n🧹 Step 3: Clean output directory?")
    clean_choice = input(f"Do you want to remove the '{REPORTS_DIR}/' directory before running? (y/N) [N]: ").strip().lower()
    do_clean = clean_choice == 'y'
    if do_clean:
        print(f" -> Will clean '{REPORTS_DIR}/'")
        reports_path = Path(REPORTS_DIR)
        if reports_path.exists():
            print(f"Cleaning directory: {reports_path}")
            shutil.rmtree(reports_path)
    else:
        print(f" -> Will not clean '{REPORTS_DIR}/'")

    # --- Build and run command(s) ---
    base_cmd = [
        python_exec,
        BASIC_REPORTS_SCRIPT,
        "--csv", str(csv_path),
        "--date-col", args.date_col,
        "--investor-col", args.investor_col,
        "--nav-col", args.nav_col,
        "--flow-col", args.flow_col,
        "--btc-price-col", args.btc_price_col,
        "--eth-price-col", args.eth_price_col,
    ]

    if target_investor:
        base_cmd.extend(["--only-investor", target_investor])

    # Run the selected report types
    if run_benchmark:
        print("\n--- Generating standard reports (with benchmark) ---")
        run_command(base_cmd)

    if run_usd_only:
        print("\n--- Generating USD-only reports (no benchmark) ---")
        cmd_usd = base_cmd + ["--no-benchmark"]
        run_command(cmd_usd)
    
    print("\n✅ All tasks complete.")

if __name__ == "__main__":
    main()

