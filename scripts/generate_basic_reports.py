#!/usr/bin/env python3
import argparse
import base64
import importlib.util
import io
import re
import unicodedata
from pathlib import Path

import quantstats as qs
import matplotlib.image as mpimg

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import matplotlib.dates as mdates


def _normalize(s: str) -> str:
    if s is None:
        return ""
    s = unicodedata.normalize("NFKD", str(s))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return s.strip()


def _slugify(s: str) -> str:
    s = _normalize(s).lower()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    s = s.strip("-")
    return s or "investor"


def money(x: float | None) -> str:
    if x is None or (isinstance(x, float) and (np.isnan(x) or np.isinf(x))):
        return "-"
    return f"${x:,.2f}"


def pct(x: float | None) -> str:
    if x is None or (isinstance(x, float) and (np.isnan(x) or np.isinf(x))):
        return "-"
    return f"{x*100:.2f}%"


def plot_equity(eq_s_pct: pd.Series, eq_b_pct: pd.Series | None = None) -> str:
    # Align index depending on availability of benchmark
    if eq_b_pct is not None:
        idx = eq_s_pct.index.intersection(eq_b_pct.index)
        eq_s_pct = eq_s_pct.loc[idx]
        eq_b_pct = eq_b_pct.loc[idx]
    else:
        idx = eq_s_pct.index
        eq_s_pct = eq_s_pct.loc[idx]

    fig, ax = plt.subplots(figsize=(6.0, 3.0), dpi=150)
    # Use markers so even a single-point series is visible
    ax.plot(eq_s_pct.index, eq_s_pct.values, label=str(eq_s_pct.name or "Strategy"), color="#0B6E4F", marker="o", markersize=3)
    if eq_b_pct is not None:
        ax.plot(eq_b_pct.index, eq_b_pct.values, label=str(eq_b_pct.name or "Benchmark"), color="#3b82f6", marker="o", markersize=3)

    if len(idx) < 2:
        ax.set_title("Cumulative Return (%) — single period")
        # Add small horizontal padding so the single point isn't clipped
        if len(idx) == 1:
            x = idx[0]
            try:
                ax.set_xlim(pd.Timestamp(x) - pd.Timedelta(days=1), pd.Timestamp(x) + pd.Timedelta(days=1))
            except Exception:
                pass
    else:
        ax.set_title("Cumulative Return (%)")

    ax.set_ylabel("Return (%)")
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(xmax=1.0))
    # Nicer tick density and padded limits so values aren’t flush with the edge
    try:
        ax.yaxis.set_major_locator(mtick.MaxNLocator(nbins=6))
    except Exception:
        pass
    try:
        if eq_b_pct is not None:
            y_min = float(np.nanmin([eq_s_pct.min(), eq_b_pct.min()]))
            y_max = float(np.nanmax([eq_s_pct.max(), eq_b_pct.max()]))
        else:
            y_min = float(eq_s_pct.min())
            y_max = float(eq_s_pct.max())
        if np.isfinite(y_min) and np.isfinite(y_max) and y_min != y_max:
            span = y_max - y_min
            pad = span * 0.06
            ax.set_ylim(y_min - pad, y_max + pad)
    except Exception:
        pass
    ax.grid(True, alpha=0.2)
    if eq_b_pct is not None:
        ax.legend()
    fig.autofmt_xdate()

    buf = io.BytesIO()
    fig.tight_layout()
    fig.savefig(buf, format="png", bbox_inches="tight")
    plt.close(fig)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def main():
    p = argparse.ArgumentParser(description="Generate minimal investor reports (PnL, TWR vs monthly 50/50 BTC-ETH). Can also generate USD-only variant without benchmark.")
    p.add_argument("--csv", required=True)
    p.add_argument("--out-dir", default="reports")
    p.add_argument("--date-col")
    p.add_argument("--investor-col")
    p.add_argument("--nav-col")
    p.add_argument("--flow-col")
    p.add_argument("--btc-price-col")
    p.add_argument("--eth-price-col")
    p.add_argument("--only-investor", help="Generate report only for this investor (exact match)")
    p.add_argument("--no-benchmark", action="store_true", help="Generate USD-only report: omit benchmark visuals/metrics and write report_usd.(html|pdf)")
    args = p.parse_args()

    # Reuse helpers from the generator module
    gen_path = Path(__file__).resolve().parent / "generate_quantstats_reports.py"
    spec = importlib.util.spec_from_file_location("reportgen", str(gen_path))
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)

    df = pd.read_csv(args.csv)

    # Build an args-like object for guess_columns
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

    out_root = Path(args.out_dir)
    out_root.mkdir(parents=True, exist_ok=True)

    for inv in investors:
        g = df[df[inv_col] == inv] if inv_col and inv_col in df.columns else df
        # Prepare date index
        date_col = mapping["date"]
        gg = g.copy()
        gg[date_col] = pd.to_datetime(gg[date_col], errors="coerce", dayfirst=False)
        gg = gg.dropna(subset=[date_col]).sort_values(date_col).set_index(date_col)

        try:
            strat_ret, bench_ret = mod.compute_series(gg.reset_index(), mapping)
        except Exception as e:
            print(f"[WARN] Skipping {inv}: {e}")
            continue

        if len(strat_ret) < 1:
            print(f"[WARN] Not enough data for {inv}")
            continue

        # NAV & Flow for aligned PnL window (consistent with returns)
        nav = mod._clean_money_like(gg[mapping["nav"]]) if mapping["nav"] in gg.columns else None
        flow = mod._clean_money_like(gg[mapping["flow"]]) if mapping.get("flow") in gg.columns else pd.Series(0.0, index=gg.index)
        idx = strat_ret.index
        # Determine previous NAV before first return
        if nav is not None:
            try:
                first_ret_pos = nav.index.get_loc(idx[0])
            except KeyError:
                first_ret_pos = max(1, nav.index.searchsorted(idx[0]) - 1)
            window_start_date = nav.index[first_ret_pos - 1]
            window_end_date = idx[-1]
            nav_start = float(nav.iloc[first_ret_pos - 1])
            nav_end = float(nav.loc[window_end_date])
        else:
            window_start_date = idx[0]
            window_end_date = idx[-1]
            nav_start = float("nan")
            nav_end = float("nan")
        flow_sum = float(flow.reindex(idx).fillna(0.0).sum()) if flow is not None else 0.0
        pnl_balance = (nav_end - nav_start - flow_sum) if (nav is not None) else float("nan")

        # Totals
        strat_total = float((1.0 + strat_ret).prod() - 1.0)
        if args.no_benchmark:
            bench_total = float("nan")
            excess = float("nan")
        else:
            bench_total = float((1.0 + bench_ret).prod() - 1.0)
            excess = strat_total - bench_total

        # Build equity curves and explicitly include start baseline at 1.0
        eq_s = (1.0 + strat_ret).cumprod()
        if not args.no_benchmark:
            eq_b = (1.0 + bench_ret).cumprod()
        else:
            eq_b = None
        # Names for legend
        eq_s.name = "Strategy"
        if eq_b is not None:
            eq_b.name = "50/50 BTC-ETH (Monthly Rebalanced)"
        # Prepend baseline point at the aligned start date
        eq_s = pd.concat([pd.Series([1.0], index=[window_start_date]), eq_s]).sort_index()
        if eq_b is not None:
            eq_b = pd.concat([pd.Series([1.0], index=[window_start_date]), eq_b]).sort_index()
        # Plot 1: cumulative return (%) for strategy (and benchmark if present)
        eq_s_pct = eq_s - 1.0
        _eqs_name = eq_s.name
        if _eqs_name is None:
            _eqs_name = "Strategy"
        eq_s_pct.name = _eqs_name

        if eq_b is not None:
            eq_b_pct = eq_b - 1.0
            _eqb_name = eq_b.name
            if _eqb_name is None:
                _eqb_name = "Benchmark"
            eq_b_pct.name = _eqb_name
        else:
            eq_b_pct = None

        img_perf = plot_equity(eq_s_pct, eq_b_pct)

        # Plot 2: NAV (USD) – strategy only (step plot)
        nav_plot = nav.dropna()
        fig2, ax2 = plt.subplots(figsize=(6.0, 3.0), dpi=150)
        if len(nav_plot) > 0:
            ax2.step(nav_plot.index, nav_plot.values, where="post", color="#0B6E4F")
        ax2.set_title("NAV (USD) — Strategy only")
        ax2.set_ylabel("USD")
        ax2.yaxis.set_major_formatter(mtick.FuncFormatter(lambda y, p: f"${y:,.0f}"))
        try:
            ax2.yaxis.set_major_locator(mtick.MaxNLocator(nbins=6))
        except Exception:
            pass
        # Reduce x-label overlap
        try:
            ax2.xaxis.set_major_locator(mdates.AutoDateLocator(minticks=3, maxticks=6))
        except Exception:
            ax2.xaxis.set_major_locator(mdates.AutoDateLocator())
        for lbl in ax2.get_xticklabels():
            lbl.set_rotation(30)
            lbl.set_ha('right')
        ax2.grid(True, alpha=0.2)
        buf2 = io.BytesIO()
        fig2.autofmt_xdate()
        fig2.tight_layout()
        fig2.savefig(buf2, format="png", bbox_inches="tight")
        plt.close(fig2)
        import base64 as _b64
        img_nav = f"data:image/png;base64,{_b64.b64encode(buf2.getvalue()).decode('ascii')}"

        # Ensure output dir exists before writing any files
        inv_slug = _slugify(inv)
        out_dir = out_root / inv_slug
        out_dir.mkdir(parents=True, exist_ok=True)

        # Also create a PDF containing the two charts from this basic report
        try:
            from matplotlib.backends.backend_pdf import PdfPages
            pdf_path = out_dir / ("report_usd.pdf" if args.no_benchmark else "report.pdf")

            # Decode base64 images to temporary PNGs
            perf_png = out_dir / f"_tmp_{inv_slug}_perf{'_usd' if args.no_benchmark else ''}.png"
            nav_png = out_dir / f"_tmp_{inv_slug}_nav{'_usd' if args.no_benchmark else ''}.png"
            try:
                with open(perf_png, "wb") as f_perf:
                    b64 = img_perf.split(",", 1)[1] if "," in img_perf else img_perf
                    f_perf.write(base64.b64decode(b64))
                with open(nav_png, "wb") as f_nav:
                    b64n = img_nav.split(",", 1)[1] if "," in img_nav else img_nav
                    f_nav.write(base64.b64decode(b64n))
            except Exception as e:
                print(f"[WARN] Could not materialize images for PDF: {e}")

            with PdfPages(str(pdf_path)) as pdf:
                fig = plt.figure(figsize=(8.27, 11.69))  # A4 portrait
                title_txt = f"Investor Report: {inv} (USD only)" if args.no_benchmark else f"Investor Report: {inv}"
                fig.suptitle(title_txt, fontsize=16, y=0.98)
                gs = fig.add_gridspec(3, 1, height_ratios=[0.7, 1, 1.05])

                # Top section: period + metrics grid (same content as HTML)
                ax_top = fig.add_subplot(gs[0])
                ax_top.axis('off')
                # Subline
                ax_top.text(0.01, 0.92, f"Period: {window_start_date.date()} — {window_end_date.date()}   |   Points: {len(idx)}", fontsize=10, color="#555")
                # Metrics grid: 2 rows x 3 cols
                row0 = [
                    f"NAV start\n{money(nav_start)}",
                    f"Flows (Σ)\n{money(flow_sum)}",
                    f"NAV end\n{money(nav_end)}",
                ]
                if args.no_benchmark:
                    row1 = [
                        f"PnL (USD)\n{money(pnl_balance)}",
                        f"Return (TWR)\n{pct(strat_total)}",
                        "",
                    ]
                else:
                    row1 = [
                        f"PnL (USD)\n{money(pnl_balance)}",
                        f"Return (TWR)\n{pct(strat_total)}",
                        f"Benchmark (50/50, monthly)\n{pct(bench_total)}",
                    ]
                tbl = ax_top.table(cellText=[row0, row1], cellLoc='left', loc='center', bbox=[0.01, 0.05, 0.98, 0.75])
                tbl.auto_set_font_size(False)
                tbl.set_fontsize(9)
                for (_, _), cell in tbl.get_celld().items():
                    cell.set_linewidth(0.2)

                # Middle: performance chart
                ax1 = fig.add_subplot(gs[1])
                img1 = mpimg.imread(str(perf_png))
                ax1.imshow(img1)
                ax1.set_title('Cumulative return (%)')
                ax1.axis('off')

                # Bottom: NAV chart
                ax2 = fig.add_subplot(gs[2])
                img2 = mpimg.imread(str(nav_png))
                ax2.imshow(img2)
                ax2.set_title('NAV (USD) — Strategy only')
                ax2.axis('off')

                fig.tight_layout(rect=[0, 0, 1, 0.96])
                pdf.savefig(fig)
                plt.close(fig)

            # Clean up temporary images
            for tmp in [perf_png, nav_png]:
                try:
                    tmp.unlink()
                except OSError as e:
                    print(f"[WARN] Could not remove temp file {tmp}: {e}")

        except Exception as _e:
            print(f"[WARN] Could not write PDF for {inv}: {_e}")

        # HTML
        title = f"Investor Report (Basic): {inv}" if not args.no_benchmark else f"Investor Report (Basic, USD only): {inv}"
        grid_bench_block = "" if args.no_benchmark else f"<div><div class=\"label\">Benchmark (50/50, monthly)</div><div class=\"value\">{pct(bench_total)}</div></div>"
        html = f"""
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{title}</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif; color: #111; margin: 24px; }}
  h1 {{ font-size: 20px; margin: 0 0 8px; }}
  .sub {{ color: #555; margin-bottom: 16px; }}
  .grid {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px 16px; margin: 12px 0 18px; }}
  .label {{ color: #555; font-size: 12px; }}
  .value {{ font-weight: 600; }}
  .chart {{ margin-top: 8px; }}
</style>
</head>
<body>
  <h1>{title}</h1>
  <div class="sub">Period: {window_start_date.date()} — {window_end_date.date()} &nbsp;|&nbsp; Points: {len(idx)}</div>

  <div class="grid">
    <div><div class="label">NAV start</div><div class="value">{money(nav_start)}</div></div>
    <div><div class="label">Flows (Σ)</div><div class="value">{money(flow_sum)}</div></div>
    <div><div class="label">NAV end</div><div class="value">{money(nav_end)}</div></div>
    <div><div class="label">PnL (USD)</div><div class="value">{money(pnl_balance)}</div></div>
    <div><div class="label">Return (TWR)</div><div class="value">{pct(strat_total)}</div></div>
    {grid_bench_block}
  </div>

  <div class="chart">
    <h3 style="margin:0 0 6px 0; font-size:14px; color:#222;">Cumulative return (%)</h3>
    <img alt="Cumulative return (%)" src="{img_perf}" />
  </div>
  <div class="chart" style="margin-top:14px;">
    <h3 style="margin:0 0 6px 0; font-size:14px; color:#222;">NAV (USD) — Strategy only</h3>
    <img alt="NAV (USD)" src="{img_nav}" />
  </div>
</body>
</html>
"""
        out_file = out_dir / ("report_usd.html" if args.no_benchmark else "report.html")
        out_file.write_text(html, encoding="utf-8")
        print(f"[OK] Wrote {out_file}")


if __name__ == "__main__":
    main()

