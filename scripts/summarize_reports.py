#!/usr/bin/env python3
import argparse
import importlib.util
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd


@dataclass
class Metrics:
    investor: str
    n: int
    period_years: float
    total_return: float
    total_return_bench: float
    cagr: float
    cagr_bench: float
    ann_vol: float
    ann_vol_bench: float
    sharpe: float
    sortino: float
    max_dd: float
    ir: float  # Information ratio vs benchmark
    corr: float
    hit_rate: float


def ann_factor(n_obs: int, years: float) -> float:
    if years <= 0:
        return np.nan
    return n_obs / years


def compute_metrics(strat_ret: pd.Series, bench_ret: pd.Series, rf: float = 0.0) -> Metrics:
    # Align
    idx = strat_ret.index.intersection(bench_ret.index)
    strat_ret = strat_ret.loc[idx].dropna()
    bench_ret = bench_ret.loc[idx].dropna()
    n = len(strat_ret)
    if n < 3:
        raise ValueError("Not enough data")

    years = (idx[-1] - idx[0]).days / 365.25
    k = ann_factor(n, years)

    # Totals & CAGR based on period length
    strat_total = (1.0 + strat_ret).prod() - 1.0
    bench_total = (1.0 + bench_ret).prod() - 1.0
    cagr = (1.0 + strat_total) ** (1.0 / years) - 1.0 if years > 0 else np.nan
    cagr_bench = (1.0 + bench_total) ** (1.0 / years) - 1.0 if years > 0 else np.nan

    # Annualized mean & vol using observed frequency
    ann_mean = strat_ret.mean() * k if not np.isnan(k) else np.nan
    ann_vol = strat_ret.std(ddof=1) * np.sqrt(k) if not np.isnan(k) else np.nan

    ann_mean_b = bench_ret.mean() * k if not np.isnan(k) else np.nan
    ann_vol_b = bench_ret.std(ddof=1) * np.sqrt(k) if not np.isnan(k) else np.nan

    sharpe = (ann_mean - rf) / ann_vol if ann_vol and not np.isnan(ann_vol) else np.nan

    downside = strat_ret[strat_ret < 0]
    down_std = downside.std(ddof=1)
    ann_down = down_std * np.sqrt(k) if not np.isnan(k) else np.nan
    sortino = (ann_mean - rf) / ann_down if ann_down and not np.isnan(ann_down) else np.nan

    # Max drawdown
    eq = (1.0 + strat_ret).cumprod()
    mdd = (eq / eq.cummax() - 1.0).min()

    # Information ratio vs benchmark
    ex = strat_ret - bench_ret
    ann_ex = ex.mean() * k if not np.isnan(k) else np.nan
    ann_ex_vol = ex.std(ddof=1) * np.sqrt(k) if not np.isnan(k) else np.nan
    ir = ann_ex / ann_ex_vol if ann_ex_vol and not np.isnan(ann_ex_vol) else np.nan

    corr = strat_ret.corr(bench_ret)

    hit_rate = float((strat_ret > bench_ret).sum()) / n

    return Metrics(
        investor=str(strat_ret.name or "Investor"),
        n=n,
        period_years=years,
        total_return=strat_total,
        total_return_bench=bench_total,
        cagr=cagr,
        cagr_bench=cagr_bench,
        ann_vol=ann_vol,
        ann_vol_bench=ann_vol_b,
        sharpe=sharpe,
        sortino=sortino,
        max_dd=mdd,
        ir=ir,
        corr=corr,
        hit_rate=hit_rate,
    )


def main():
    ap = argparse.ArgumentParser(description="Pure PnL (USD) and Return vs monthly 50/50 BTC-ETH (TWR aware, with cross-check)")
    ap.add_argument("--csv", required=True)
    ap.add_argument("--date-col", required=False)
    ap.add_argument("--investor-col", required=False)
    ap.add_argument("--nav-col", required=False)
    ap.add_argument("--flow-col", required=False)
    ap.add_argument("--btc-price-col", required=False)
    ap.add_argument("--eth-price-col", required=False)
    ap.add_argument("--rf", type=float, default=0.0)
    ap.add_argument("--out-csv", default="reports/summary.csv")
    ap.add_argument("--only-investor", help="Summarize only this investor (exact match)")
    args = ap.parse_args()

    # Import generator helpers
    gen_path = Path(__file__).resolve().parent / "generate_quantstats_reports.py"
    spec = importlib.util.spec_from_file_location("reportgen", str(gen_path))
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)

    df = pd.read_csv(args.csv)
    # Build a Namespace-like object to reuse guess_columns
    class _A: pass
    a = _A()
    a.date_col = args.date_col
    a.investor_col = args.investor_col
    a.strategy_return_col = None
    a.strategy_value_col = None
    a.nav_col = args.nav_col
    a.benchmark_return_col = None
    a.btc_return_col = None
    a.eth_return_col = None
    a.btc_price_col = args.btc_price_col
    a.eth_price_col = args.eth_price_col
    a.flow_col = args.flow_col

    mapping = mod.guess_columns(df, a)

    inv_col = mapping.get("investor")
    if inv_col and inv_col in df.columns:
        investors = df[inv_col].dropna().unique().tolist()
    else:
        investors = ["General"]

    if args.only_investor:
        investors = [i for i in investors if str(i) == args.only_investor]

    def money(x):
        if x is None or (isinstance(x, float) and (np.isnan(x) or np.isinf(x))):
            return "-"
        return f"${x:,.2f}"

    def pct(x):
        if x is None or (isinstance(x, float) and (np.isnan(x) or np.isinf(x))):
            return "-"
        return f"{x*100:.2f}%"

    rows = []
    for inv in investors:
        g = df[df[inv_col] == inv] if inv_col and inv_col in df.columns else df
        try:
            # Compute returns (TWR if flow available) and bench
            strat_ret, bench_ret = mod.compute_series(g, mapping)

            # Prepare NAV/Flow series for PnL computation and checks
            date_col = mapping["date"]
            gg = g.copy()
            gg[date_col] = pd.to_datetime(gg[date_col], errors="coerce", dayfirst=False)
            gg = gg.dropna(subset=[date_col]).sort_values(date_col).set_index(date_col)

            nav_col = mapping["nav"]
            if nav_col is None:
                raise ValueError("NAV column required for PnL computation")
            nav = mod._clean_money_like(gg[nav_col])

            flow_col = mapping.get("flow")
            flow = mod._clean_money_like(gg[flow_col]) if flow_col and flow_col in gg.columns else pd.Series(0.0, index=gg.index)

            # Returns index
            idx = strat_ret.index

            # Determine window aligned with returns: from previous NAV before first return -> last return date
            try:
                first_ret_pos = nav.index.get_loc(idx[0])
            except KeyError:
                # In rare case of mismatched timestamps, align by nearest previous date
                first_ret_pos = max(1, nav.index.searchsorted(idx[0]) - 1)
            window_start_date = nav.index[first_ret_pos - 1]
            window_end_date = idx[-1]

            nav_start = float(nav.iloc[first_ret_pos - 1])
            nav_end = float(nav.loc[window_end_date])
            flow_sum = float(flow.reindex(idx).fillna(0.0).sum())

            # PnL via balance method on the aligned window
            pnl_balance = nav_end - nav_start - flow_sum

            # PnL via daily performance contributions using previous NAV (aligned properly)
            nav_prev_at_ret = nav.shift(1).reindex(idx)
            pnl_daily = float((strat_ret * nav_prev_at_ret).dropna().sum())
            delta = pnl_daily - pnl_balance

            # Returns
            strat_total = float((1.0 + strat_ret).prod() - 1.0)
            bench_total = float((1.0 + bench_ret).prod() - 1.0)
            excess = strat_total - bench_total

            start_date = window_start_date.date()
            end_date = window_end_date.date()
            n = len(idx)

            print(f"Investor: {inv}")
            print(f"Period: {start_date} — {end_date}  |  N={n}")
            print(f"NAV_start: {money(nav_start)}   Flows(Σ): {money(flow_sum)}   NAV_end: {money(nav_end)}")
            print(f"PnL_USD: {money(pnl_balance)}   cross-check(daily): {money(pnl_daily)}   Δ: {money(delta)}")
            print(f"Return (TWR): {pct(strat_total)}   Benchmark: {pct(bench_total)}   Excess: {pct(excess)}")
            # Add a blank line between investors
            print()

            rows.append({
                "investor": str(inv),
                "period_start": str(start_date),
                "period_end": str(end_date),
                "n_points": n,
                "nav_start": nav_start,
                "flows_sum": flow_sum,
                "nav_end": nav_end,
                "pnl_usd": pnl_balance,
                "return_twr": strat_total,
                "benchmark_return": bench_total,
                "excess": excess,
            })
        except Exception as e:
            print(f"[WARN] Skipping {inv}: {e}")

    # Write CSV summary if requested
    if rows:
        out_path = Path(args.out_csv)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(rows).to_csv(out_path, index=False)
        print(f"[OK] Wrote CSV summary: {out_path}")
    else:
        print("[WARN] No rows to summarize; CSV not written.")


if __name__ == "__main__":
    main()

