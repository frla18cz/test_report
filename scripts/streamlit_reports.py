#!/usr/bin/env python3
"""
Streamlit app to explore different report styles for this project.

Features
- Load CSV (file uploader or path).
- Auto-detect or override column mapping.
- Pick investor and risk-free rate.
- Switch between: Basic Summary, QuantStats Basic (full HTML), and Metrics Only.
- Toggle visibility of potentially sensitive sections (daily table, raw flows).

Run
  streamlit run scripts/streamlit_reports.py
"""
from __future__ import annotations

import io
import os
import sys
from pathlib import Path
from typing import Optional, Tuple

import numpy as np
import pandas as pd
import streamlit as st


# Ensure Matplotlib/QuantStats can write caches inside the repo (no home access)
BASE = Path(__file__).resolve().parents[1]
os.environ.setdefault("MPLBACKEND", "Agg")
os.environ.setdefault("XDG_CACHE_HOME", str(BASE / ".cache"))
os.environ.setdefault("MPLCONFIGDIR", str(BASE / ".cache" / "mpl"))
(BASE / ".cache" / "mpl").mkdir(parents=True, exist_ok=True)

# Make ./scripts importable to reuse helpers from generate_quantstats_reports.py
SCRIPTS_DIR = str(BASE / "scripts")
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

try:
    # Reuse robust column guessing + TWR logic
    from generate_quantstats_reports import guess_columns, compute_series  # type: ignore
except Exception:
    guess_columns = None  # type: ignore
    compute_series = None  # type: ignore


def _read_csv_from_input(uploaded, path_str: str) -> pd.DataFrame:
    if uploaded is not None:
        return pd.read_csv(uploaded)
    path = Path(path_str)
    return pd.read_csv(path)


def _normalize(s: str) -> str:
    import unicodedata
    if s is None:
        return ""
    s = unicodedata.normalize("NFKD", str(s))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return s.lower().strip()


def _find_col(cols, candidates):
    if not cols:
        return None
    normalized = {_normalize(c): c for c in cols}
    for cand in candidates:
        key = _normalize(cand)
        if key in normalized:
            return normalized[key]
    for c in cols:
        nc = _normalize(c)
        if any(_normalize(cand) in nc for cand in candidates):
            return c
    return None


def _clean_money_like(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series.astype(str).str.replace(r"[^0-9.\-]", "", regex=True), errors="coerce")


def _compute_basic_series(df: pd.DataFrame, mapping: dict) -> Tuple[pd.Series, pd.Series, Optional[pd.Series], Optional[pd.Series]]:
    """Fallback compute if generate_quantstats_reports helpers are unavailable.
    Returns: strat_ret, bench_ret, nav, flow
    """
    # Date index
    date_col = mapping["date"] or _find_col(df.columns, ["date", "datum", "datetime", "timestamp", "time"]) 
    if date_col is None:
        raise ValueError("Date column not found. Set it in the sidebar.")
    g = df.copy()
    g[date_col] = pd.to_datetime(g[date_col], errors="coerce")
    g = g.dropna(subset=[date_col]).sort_values(date_col).set_index(date_col)

    nav_col = mapping.get("nav") or _find_col(g.columns, ["nav", "equity", "value", "portfolio value"]) 
    flow_col = mapping.get("flow") or _find_col(g.columns, ["flowusd","flow","cashflow","net flow","vklad","výběr","vyber"]) 

    nav = _clean_money_like(g[nav_col]) if nav_col in g.columns else None
    flow = _clean_money_like(g[flow_col]) if flow_col in g.columns else None

    # Strategy returns (simple pct_change if flow missing)
    if nav is not None:
        if flow is not None:
            nav_f = nav.astype(float)
            flow_f = flow.fillna(0.0).astype(float)
            strat_ret = (nav_f - flow_f) / nav_f.shift(1) - 1.0
        else:
            strat_ret = nav.pct_change()
        strat_ret = strat_ret.replace([np.inf, -np.inf], np.nan).dropna()
    else:
        raise ValueError("NAV column not found; provide Strategy Return or NAV via mapping.")

    # Benchmark from BTC/ETH prices if present
    btc_price = mapping.get("btc_price") or _find_col(g.columns, ["btc price", "btc_price", "btc"])
    eth_price = mapping.get("eth_price") or _find_col(g.columns, ["eth price", "eth_price", "eth"])
    if btc_price in g.columns and eth_price in g.columns:
        bp = _clean_money_like(g[btc_price]).pct_change()
        ep = _clean_money_like(g[eth_price]).pct_change()
        bench_ret = 0.5 * bp + 0.5 * ep
    else:
        bench_ret = strat_ret.copy() * 0  # fallback flat benchmark

    # Align
    common = strat_ret.index.intersection(bench_ret.index)
    strat_ret = strat_ret.loc[common].dropna()
    bench_ret = bench_ret.loc[common].dropna()
    return strat_ret, bench_ret, nav, flow


def _compute_series(df: pd.DataFrame, mapping: dict) -> Tuple[pd.Series, pd.Series, Optional[pd.Series], Optional[pd.Series]]:
    if guess_columns is not None and compute_series is not None:
        # Use robust logic from scripts
        strat_ret, bench_ret = compute_series(df, mapping)
        nav = _clean_money_like(df[mapping["nav"]]) if mapping.get("nav") in df.columns else None
        flow = _clean_money_like(df[mapping["flow"]]) if mapping.get("flow") in df.columns else None
        return strat_ret, bench_ret, nav, flow
    return _compute_basic_series(df, mapping)


def _cumprod(ret: pd.Series) -> pd.Series:
    return (1.0 + ret.fillna(0.0)).cumprod() - 1.0


def _max_drawdown(cum: pd.Series) -> float:
    peaks = cum.cummax()
    dd = (cum - peaks) / peaks.replace(0, np.nan)
    return float(dd.min()) if not dd.empty else 0.0


def main():
    st.set_page_config(page_title="Report Explorer", layout="wide")
    st.title("Report Explorer (Streamlit)")

    with st.sidebar:
        st.header("Input")
        uploaded = st.file_uploader("Upload CSV", type=["csv"], accept_multiple_files=False)
        default_path = "NAV-binance - Sheet1-2.csv"
        path_str = st.text_input("CSV path (optional if uploaded)", value=default_path)
        rf = st.number_input("Risk-free rate (decimal)", value=0.0, step=0.005, format="%0.4f")

        st.divider()
        st.header("Column Mapping (optional)")
        date_col = st.text_input("Date column", value="") or None
        investor_col = st.text_input("Investor column", value="") or None
        nav_col = st.text_input("NAV column", value="") or None
        flow_col = st.text_input("Flow column", value="") or None
        btc_price_col = st.text_input("BTC price column", value="") or None
        eth_price_col = st.text_input("ETH price column", value="") or None

        st.divider()
        report_type = st.radio(
            "Report type",
            ["Basic Summary", "QuantStats Basic", "Metrics Only"],
            index=0,
        )
        show_sensitive = st.checkbox("Show potentially sensitive sections", value=False)

    # Load CSV
    try:
        df = _read_csv_from_input(uploaded, path_str)
    except Exception as e:
        st.warning(f"Could not read CSV: {e}")
        st.stop()

    # Build mapping (reuse guesser if available)
    args_like = type("Args", (), {
        "date_col": date_col,
        "investor_col": investor_col,
        "strategy_return_col": None,
        "strategy_value_col": None,
        "nav_col": nav_col,
        "flow_col": flow_col,
        "benchmark_return_col": None,
        "btc_return_col": None,
        "eth_return_col": None,
        "btc_price_col": btc_price_col,
        "eth_price_col": eth_price_col,
    })()

    if guess_columns is not None:
        mapping = guess_columns(df, args_like)
        # respect explicit overrides
        if date_col: mapping["date"] = date_col
        if investor_col: mapping["investor"] = investor_col
        if nav_col: mapping["nav"] = nav_col
        if flow_col: mapping["flow"] = flow_col
        if btc_price_col: mapping["btc_price"] = btc_price_col
        if eth_price_col: mapping["eth_price"] = eth_price_col
    else:
        mapping = {
            "date": date_col,
            "investor": investor_col,
            "nav": nav_col,
            "flow": flow_col,
            "btc_price": btc_price_col,
            "eth_price": eth_price_col,
        }

    # Investor selection
    inv_col = mapping.get("investor")
    if inv_col and inv_col in df.columns:
        investors = sorted([str(x) for x in df[inv_col].dropna().unique().tolist()])
    else:
        investors = ["General"]
    inv = st.selectbox("Investor", options=investors, index=0)

    # Filter to investor
    g = df[df[inv_col] == inv] if inv_col and inv in df.get(inv_col, []) else df

    # Compute series
    try:
        strat_ret, bench_ret, nav, flow = _compute_series(g, mapping)
    except Exception as e:
        st.error(f"Failed to compute series: {e}")
        st.stop()

    # Header info
    st.subheader(f"{inv} — {report_type}")
    st.caption(f"Rows: {len(g)} | Returns points: {len(strat_ret)} | Benchmark points: {len(bench_ret)}")

    if report_type == "Basic Summary":
        col1, col2 = st.columns(2)
        cum_s = _cumprod(strat_ret)
        cum_b = _cumprod(bench_ret)
        with col1:
            st.markdown("**Cumulative Return**")
            st.line_chart(pd.DataFrame({"Strategy": cum_s, "Benchmark": cum_b}))
        with col2:
            st.markdown("**Key Metrics**")
            sr = strat_ret.mean() / (strat_ret.std(ddof=0) + 1e-12) * np.sqrt(252)
            mdd = _max_drawdown((1 + strat_ret).cumprod())
            perf = pd.DataFrame({
                "Metric": ["Sharpe (252d)", "Max Drawdown"],
                "Value": [round(float(sr), 3), f"{mdd:.2%}"],
            })
            st.table(perf)

        if show_sensitive:
            st.markdown("**Daily Returns (sensitive)**")
            st.dataframe(strat_ret.to_frame("return").style.format("{:.4%}"))

        if nav is not None and (show_sensitive or st.checkbox("Show NAV/Flow chart", value=False)):
            df_nav = pd.DataFrame({"NAV": nav})
            if flow is not None:
                df_nav["FlowUSD"] = flow
            st.markdown("**NAV and Flows**")
            st.line_chart(df_nav)

    elif report_type == "QuantStats Basic":
        import quantstats as qs
        # Write HTML to a temp report and embed
        out_dir = BASE / "reports" / "_streamlit" / inv.replace(" ", "-").lower()
        out_dir.mkdir(parents=True, exist_ok=True)
        out_file = out_dir / "qs_basic.html"
        # Ensure names present for nicer titles
        s = strat_ret.copy()
        b = bench_ret.copy()
        s.name = s.name or "Strategy"
        b.name = b.name or "50/50 BTC-ETH"
        qs.reports.basic(
            returns=s,
            benchmark=b,
            rf=rf,
            grayscale=False,
            title=f"Investor Report: {inv} vs. 50/50 BTC-ETH",
            output=str(out_file),
        )
        html = Path(out_file).read_text(encoding="utf-8", errors="ignore")
        # If sensitive sections disabled, mask common blocks by simple CSS
        if not show_sensitive:
            mask_css = """
            <style>
            /* Hide drawdowns table and daily returns sections heuristically */
            .table .dataframe { display: none !important; }
            </style>
            """
            html = mask_css + html
        st.components.v1.html(html, height=1000, scrolling=True)

    else:  # Metrics Only
        s = strat_ret
        b = bench_ret
        # Basic annualization
        ann_factor = 252
        metrics = {
            "Observations": len(s),
            "CAGR (approx)": (1 + s.mean() * ann_factor) ** 1 - 1,
            "Sharpe (252d)": (s.mean() / (s.std(ddof=0) + 1e-12)) * np.sqrt(ann_factor),
            "Sortino (252d)": (s.mean() / (s[s < 0].std(ddof=0) + 1e-12)) * np.sqrt(ann_factor),
            "Max Drawdown": _max_drawdown((1 + s).cumprod()),
            "Beta vs Bench": np.cov(s, b)[0, 1] / (np.var(b) + 1e-12),
            "Tracking Error": np.std(s - b, ddof=0) * np.sqrt(ann_factor),
        }
        dfm = pd.DataFrame({"Metric": list(metrics.keys()), "Value": list(metrics.values())})
        dfm.loc[dfm["Metric"] == "CAGR (approx)", "Value"] = dfm.loc[dfm["Metric"] == "CAGR (approx)", "Value"].apply(lambda x: f"{float(x):.2%}")
        dfm.loc[dfm["Metric"] == "Max Drawdown", "Value"] = dfm.loc[dfm["Metric"] == "Max Drawdown", "Value"].apply(lambda x: f"{float(x):.2%}")
        dfm.loc[dfm["Metric"].str.contains("Sharpe|Sortino|Beta|Tracking"), "Value"] = dfm.loc[dfm["Metric"].str.contains("Sharpe|Sortino|Beta|Tracking"), "Value"].apply(lambda x: round(float(x), 3))
        st.table(dfm)

        if show_sensitive:
            st.markdown("**Top Drawdowns (sensitive)**")
            cum = (1 + s).cumprod()
            peaks = cum.cummax()
            dd = ((cum - peaks) / peaks).sort_values().head(10)
            st.dataframe(dd.to_frame("drawdown").style.format("{:.2%}"))


if __name__ == "__main__":
    main()

