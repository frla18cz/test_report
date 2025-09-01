#!/usr/bin/env python3
import argparse
import re
import sys
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd
import quantstats as qs


def _normalize(s: str) -> str:
    if s is None:
        return ""
    s = unicodedata.normalize("NFKD", str(s))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return s.lower().strip()


def _slugify(s: str) -> str:
    s = _normalize(s)
    s = re.sub(r"[^a-z0-9]+", "-", s)
    s = s.strip("-")
    return s or "investor"


def _find_col(cols, candidates):
    if not cols:
        return None
    normalized = { _normalize(c): c for c in cols }
    # exact normalized match
    for cand in candidates:
        key = _normalize(cand)
        if key in normalized:
            return normalized[key]
    # partial match
    for c in cols:
        nc = _normalize(c)
        if any(_normalize(cand) in nc for cand in candidates):
            return c
    return None


def _clean_money_like(series: pd.Series) -> pd.Series:
    # Remove anything that's not 0-9 . or -
    return pd.to_numeric(series.astype(str).str.replace(r"[^0-9.\-]", "", regex=True), errors="coerce")


def _clean_return_like(series: pd.Series) -> pd.Series:
    s = series.astype(str)
    # If there are % signs, treat as percent values
    if s.str.contains("%", na=False).any():
        s = s.str.replace(r"[^0-9.\-]", "", regex=True)
        out = pd.to_numeric(s, errors="coerce") / 100.0
        return out
    # else treat as decimal returns
    return pd.to_numeric(s.str.replace(r"[^0-9.\-]", "", regex=True), errors="coerce")


def _compute_twr(nav: pd.Series, flow: pd.Series) -> pd.Series:
    """Compute daily time-weighted returns given NAV and net external flow.
    r_t = (NAV_t - Flow_t) / NAV_{t-1} - 1
    Positive flow means contribution (deposit), negative means withdrawal.
    """
    nav = nav.astype(float)
    flow = flow.fillna(0.0).astype(float)
    ret = (nav - flow) / nav.shift(1) - 1.0
    return ret.replace([np.inf, -np.inf], np.nan).dropna()


def _monthly_rebalanced_5050(b: pd.Series, e: pd.Series) -> pd.Series:
    """Build daily portfolio returns for a 50/50 BTC-ETH portfolio rebalanced monthly.

    Weights reset to 50/50 at the first observation of each calendar month; within
    the month, weights drift with asset performance.
    """
    df = pd.DataFrame({"b": b.astype(float), "e": e.astype(float)}).dropna()
    if df.empty:
        return df.get("b", pd.Series(dtype=float))  # empty fallback

    w_b, w_e = 0.5, 0.5
    prev_period = None
    out_idx = []
    out_vals = []

    for ts, row in df.iterrows():
        period = ts.to_period("M")
        # Rebalance at the first timestamp of a new month
        if prev_period is None or period != prev_period:
            w_b, w_e = 0.5, 0.5
        r_b = float(row["b"]) if pd.notna(row["b"]) else 0.0
        r_e = float(row["e"]) if pd.notna(row["e"]) else 0.0
        r_p = w_b * r_b + w_e * r_e
        out_idx.append(ts)
        out_vals.append(r_p)
        denom = (w_b * (1.0 + r_b) + w_e * (1.0 + r_e))
        if denom and not np.isnan(denom) and denom != 0.0:
            w_b = (w_b * (1.0 + r_b)) / denom
            w_e = (w_e * (1.0 + r_e)) / denom
        else:
            w_b, w_e = 0.5, 0.5
        prev_period = period

    s = pd.Series(out_vals, index=pd.DatetimeIndex(out_idx))
    s.name = "50/50 BTC-ETH (Monthly Rebalanced)"
    return s


def guess_columns(df: pd.DataFrame, args: argparse.Namespace):
    cols = list(df.columns)
    # Use provided overrides if present
    date_col = args.date_col or _find_col(cols, ["date", "datum", "datetime", "timestamp", "time"]) 
    investor_col = args.investor_col or _find_col(cols, ["investor", "client", "account", "účet", "ucet", "ucto", "name", "owner"]) 

    # Strategy
    strat_ret_col = args.strategy_return_col or _find_col(cols, ["strategy_return", "return", "daily return", "ret", "nav_return"]) 
    nav_col = args.nav_col or args.strategy_value_col or _find_col(cols, ["nav", "equity", "value", "portfolio value", "portfolio_value", "strategy value", "strategy_value"]) 
    flow_col = args.flow_col or _find_col(cols, [
        "flowusd","flow","cashflow","cash flow","net flow","contribution","withdrawal","deposit",
        "vklad","výběr","vyber","vlozeno","odecteno"
    ])

    # Benchmark
    bench_ret_col = args.benchmark_return_col or _find_col(cols, ["benchmark_return", "bench_return", "bench ret", "50/50", "5050", "ethbtc 50/50", "ethbtc benchmark"]) 

    btc_ret_col = args.btc_return_col or _find_col(cols, ["btc return", "btc_ret", "ret_btc", "return_btc"]) 
    eth_ret_col = args.eth_return_col or _find_col(cols, ["eth return", "eth_ret", "ret_eth", "return_eth"]) 

    btc_price_col = args.btc_price_col or _find_col(cols, ["btc price", "btc_price", "bitcoin price", "btc spot", "btc", "btc close", "btc usd"]) 
    eth_price_col = args.eth_price_col or _find_col(cols, ["eth price", "eth_price", "ethereum price", "eth spot", "eth", "eth close", "eth usd"]) 

    return {
        "date": date_col,
        "investor": investor_col,
        "strat_ret": strat_ret_col,
        "nav": nav_col,
        "flow": flow_col,
        "bench_ret": bench_ret_col,
        "btc_ret": btc_ret_col,
        "eth_ret": eth_ret_col,
        "btc_price": btc_price_col,
        "eth_price": eth_price_col,
    }


def compute_series(group: pd.DataFrame, mapping: dict) -> tuple[pd.Series, pd.Series]:
    # Date index
    if mapping["date"] is None:
        raise ValueError("Date column not found. Use --date-col to specify it.")
    g = group.copy()
    g[mapping["date"]] = pd.to_datetime(g[mapping["date"]], errors="coerce", dayfirst=False)
    g = g.dropna(subset=[mapping["date"]]).sort_values(mapping["date"]).set_index(mapping["date"])

    # Strategy returns
    if mapping["strat_ret"] is not None and mapping["strat_ret"] in g.columns:
        strat_ret = _clean_return_like(g[mapping["strat_ret"]]).dropna()
    elif mapping["nav"] is not None and mapping["nav"] in g.columns:
        nav = _clean_money_like(g[mapping["nav"]])
        # Use TWR if flow column is available; otherwise simple pct_change
        if mapping.get("flow") is not None and mapping["flow"] in g.columns:
            flow = _clean_money_like(g[mapping["flow"]])
            strat_ret = _compute_twr(nav, flow)
        else:
            strat_ret = nav.pct_change().dropna()
    else:
        raise ValueError("Missing strategy return or NAV column. Use --strategy-return-col or --nav-col.")

    # Benchmark returns (50/50 BTC-ETH, monthly rebalanced by default)
    if mapping["bench_ret"] is not None and mapping["bench_ret"] in g.columns:
        bench_ret = _clean_return_like(g[mapping["bench_ret"]]).dropna()
    else:
        # Build 50/50 from returns or prices
        if mapping["btc_ret"] in g.columns and mapping["eth_ret"] in g.columns:
            b = _clean_return_like(g[mapping["btc_ret"]])
            e = _clean_return_like(g[mapping["eth_ret"]])
        elif mapping["btc_price"] in g.columns and mapping["eth_price"] in g.columns:
            bp = _clean_money_like(g[mapping["btc_price"]])
            ep = _clean_money_like(g[mapping["eth_price"]])
            b = bp.pct_change()
            e = ep.pct_change()
        else:
            raise ValueError("Cannot derive benchmark. Provide --benchmark-return-col or BTC/ETH return/price columns.")

        bench_ret = _monthly_rebalanced_5050(b, e).dropna()

    # Align
    common_idx = strat_ret.index.intersection(bench_ret.index)
    strat_ret = strat_ret.loc[common_idx].replace([np.inf, -np.inf], np.nan).dropna()
    bench_ret = bench_ret.loc[common_idx].replace([np.inf, -np.inf], np.nan).dropna()

    return strat_ret, bench_ret


def main():
    p = argparse.ArgumentParser(description="Generate QuantStats HTML reports per investor from a CSV")
    p.add_argument("--csv", default="NAV-binance - Sheet1-2.csv", help="Path to input CSV")
    p.add_argument("--out-dir", default="reports", help="Directory to write reports into")
    p.add_argument("--rf", type=float, default=0.0, help="Risk-free rate (decimal, e.g., 0.02 for 2%)")
    p.add_argument("--title-template", default="Investor Report: {investor} vs. 50/50 BTC-ETH", help="Title template for reports")

    # Column overrides (optional)
    p.add_argument("--date-col")
    p.add_argument("--investor-col")
    p.add_argument("--strategy-return-col")
    p.add_argument("--strategy-value-col")
    p.add_argument("--nav-col")
    p.add_argument("--flow-col")
    p.add_argument("--benchmark-return-col")
    p.add_argument("--btc-return-col")
    p.add_argument("--eth-return-col")
    p.add_argument("--btc-price-col")
    p.add_argument("--eth-price-col")

    args = p.parse_args()

    csv_path = Path(args.csv)
    if not csv_path.exists():
        sys.exit(f"CSV not found: {csv_path}")

    # Read first without parsing dates; we'll parse after we know the column
    df = pd.read_csv(csv_path)

    mapping = guess_columns(df, args)

    missing = []
    if mapping["date"] is None:
        missing.append("date-col")
    if mapping["investor"] is None:
        # Single-report mode if no investor col: treat whole CSV as one investor
        pass

    if missing:
        sys.exit("Missing required columns: " + ", ".join(missing))

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    investor_col = mapping["investor"]
    if investor_col and investor_col in df.columns:
        investors = df[investor_col].dropna().unique().tolist()
    else:
        investors = ["General"]

    written = []
    for inv in investors:
        if investor_col and investor_col in df.columns:
            group = df[df[investor_col] == inv]
        else:
            group = df

        try:
            strat_ret, bench_ret = compute_series(group, mapping)
        except Exception as e:
            print(f"[WARN] Skipping investor '{inv}': {e}")
            continue

        if len(strat_ret) < 3 or len(bench_ret) < 3:
            print(f"[WARN] Not enough data for investor '{inv}' (need >= 3 points)")
            continue

        inv_slug = _slugify(inv)
        inv_dir = out_dir / inv_slug
        inv_dir.mkdir(parents=True, exist_ok=True)
        out_file = inv_dir / "report.html"

        title = args.title_template.format(investor=inv)

        # Ensure series have names for QuantStats to render benchmark title correctly
        if strat_ret.name is None or str(strat_ret.name).strip() == "":
            strat_ret.name = "Strategy"
        if bench_ret.name is None or str(bench_ret.name).strip() == "":
            bench_ret.name = "50/50 BTC-ETH"

        qs.reports.html(
            returns=strat_ret,
            benchmark=bench_ret,
            rf=args.rf,
            grayscale=False,
            title=title,
            output=str(out_file),
        )
        print(f"[OK] Wrote: {out_file}")
        written.append((inv, out_file))

    if not written:
        sys.exit("No reports generated. Check column mappings and data.")

    # Optional: print a small summary with file paths
    print("\nGenerated reports:")
    for inv, path in written:
        print(f" - {inv}: {path}")


if __name__ == "__main__":
    main()

