from __future__ import annotations

import csv
import html
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any


def _coerce_float(v: str) -> float | None:
    try:
        if v is None:
            return None
        s = str(v).strip()
        if s == "":
            return None
        return float(s)
    except Exception:
        return None


def generate_report(csv_path: str, settings: Dict[str, Any], output_dir: str = "data/reports") -> str:
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV not found: {path}")

    delimiter = settings.get("delimiter", ",") or ","
    encoding = settings.get("encoding", "utf-8") or "utf-8"
    has_header = bool(settings.get("has_header", True))

    # Read CSV
    rows: List[List[str]] = []
    with path.open("r", encoding=encoding, newline="") as f:
        reader = csv.reader(f, delimiter=delimiter)
        for row in reader:
            rows.append([None if c is None else str(c) for c in row])

    if not rows:
        raise ValueError("CSV is empty")

    # Determine width
    width = max(len(r) for r in rows)

    # Header and data rows
    if has_header and len(rows) > 0:
        header = rows[0]
        data_rows = rows[1:]
    else:
        header = [f"col_{i+1}" for i in range(width)]
        data_rows = rows

    # Normalize row lengths
    norm_rows = [r + [""] * (width - len(r)) for r in data_rows]

    # Stats per column
    stats_html_parts: List[str] = []
    for col_idx in range(width):
        col_name = header[col_idx] if col_idx < len(header) else f"col_{col_idx+1}"
        values = [r[col_idx] for r in norm_rows]

        nums = [x for x in (_coerce_float(v) for v in values) if x is not None]
        total = len(values)

        stats_html_parts.append("<div class='stat-block'>")
        stats_html_parts.append(f"<h4>{html.escape(str(col_name))}</h4>")
        stats_html_parts.append(f"<p>Total rows: {total}</p>")

        if nums:
            mn = min(nums)
            mx = max(nums)
            avg = sum(nums) / len(nums)
            stats_html_parts.append(
                f"<p>Numeric — count: {len(nums)}, min: {mn:.4g}, max: {mx:.4g}, mean: {avg:.4g}</p>"
            )
        else:
            top = Counter(values).most_common(5)
            items = ", ".join(f"{html.escape(str(k))} ({v})" for k, v in top)
            stats_html_parts.append(f"<p>Categorical — top values: {items}</p>")
        stats_html_parts.append("</div>")

    # Sample table (first 50 rows)
    sample_limit = 50
    sample_rows = norm_rows[:sample_limit]
    table_html = ["<table class='data-table'>"]
    table_html.append("<thead><tr>" + "".join(f"<th>{html.escape(str(h))}</th>" for h in header) + "</tr></thead>")
    table_html.append("<tbody>")
    for r in sample_rows:
        tds = "".join(f"<td>{html.escape(str(c if c is not None else ''))}</td>" for c in r)
        table_html.append(f"<tr>{tds}</tr>")
    table_html.append("</tbody></table>")

    # Final HTML
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    body = f"""
<!DOCTYPE html>
<html lang=\"en\">
<head>
  <meta charset=\"utf-8\" />
  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\" />
  <title>CSV Report</title>
  <link rel=\"stylesheet\" href=\"/static/styles.css\" />
</head>
<body>
  <header>
    <h1>CSV Report</h1>
    <p>Source file: {html.escape(path.name)} | Generated: {generated_at}</p>
    <p><a href=\"/\">← Back to dashboard</a></p>
  </header>

  <section>
    <h2>Column statistics</h2>
    <div class=\"stats\">{''.join(stats_html_parts)}</div>
  </section>

  <section>
    <h2>Sample (first {len(sample_rows)} rows)</h2>
    {''.join(table_html)}
  </section>
</body>
</html>
"""

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    outfile = out_dir / f"report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.html"
    outfile.write_text(body, encoding="utf-8")
    return str(outfile)

