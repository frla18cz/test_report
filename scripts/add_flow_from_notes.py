#!/usr/bin/env python3
import argparse
import re
import shutil
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd


def _normalize_text(s: str) -> str:
    if not isinstance(s, str):
        s = "" if s is None else str(s)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return s.lower()


DEPOSIT_KEYS = {
    "deposit", "vklad", "vlozen", "vlozeno", "pripsan", "pripsano", "credit",
}
WITHDRAW_KEYS = {
    "withdraw", "withdrawal", "vyber", "vybrano", "odecet", "odecteno", "odebrano", "debit",
}

# Match amounts like 9,238.50, 9 238.50, 9238, 9.2k, 9,2k, 9238usd, $9,238 etc.
AMOUNT_RE = re.compile(r"(?P<prefix>\$)?\s*(?P<num>[+\-]?\d[\d\s,\.]*\d|[+\-]?\d+(?:[\.,]\d+)?k)\s*(?P<suffix>usd|us\$|\$|dollar|dol)?", re.IGNORECASE)


def _parse_amount(txt: str) -> float | None:
    if not txt:
        return None
    m = AMOUNT_RE.search(txt)
    if not m:
        return None
    raw = m.group("num")
    # Handle 'k' suffix for thousands
    is_k = raw.lower().endswith("k")
    raw_num = raw[:-1] if is_k else raw
    # Normalize separators: remove spaces and commas; keep decimal point
    raw_num = raw_num.replace(" ", "").replace(",", "")
    try:
        val = float(raw_num)
        if is_k:
            val *= 1000.0
        return val
    except ValueError:
        # Try decimal comma case like 18,3k -> handled above; else give up
        try:
            val = float(raw_num.replace(",", "."))
            if is_k:
                val *= 1000.0
            return val
        except Exception:
            return None


def detect_flow(note: str) -> float | None:
    if not isinstance(note, str):
        return None
    n = _normalize_text(note)
    has_dep = any(k in n for k in DEPOSIT_KEYS)
    has_wdr = any(k in n for k in WITHDRAW_KEYS)
    if not (has_dep or has_wdr):
        return None
    amt = _parse_amount(note)
    if amt is None:
        return None
    return float(amt if has_dep and not has_wdr else (-amt if has_wdr and not has_dep else amt))


def main():
    ap = argparse.ArgumentParser(description="Add FlowUSD column based on Poznámka parsing (deposits/withdrawals)")
    ap.add_argument("--csv", required=True, help="Path to CSV to modify in place")
    ap.add_argument("--note-col", default="Poznámka", help="Name of the note column to parse")
    ap.add_argument("--flow-col", default="FlowUSD", help="Name of the flow column to add/fill")
    ap.add_argument("--backup", action="store_true", help="Write a .bak backup before saving")
    args = ap.parse_args()

    path = Path(args.csv)
    if not path.exists():
        raise SystemExit(f"CSV not found: {path}")

    df = pd.read_csv(path)

    if args.note_col not in df.columns:
        raise SystemExit(f"Note column '{args.note_col}' not found in CSV. Columns: {list(df.columns)}")

    if args.flow_col not in df.columns:
        df[args.flow_col] = np.nan

    filled = 0
    for idx, val in df[args.note_col].items():
        if pd.isna(df.loc[idx, args.flow_col]):
            flow = detect_flow(val)
            if flow is not None:
                df.loc[idx, args.flow_col] = flow
                filled += 1

    if args.backup:
        shutil.copy2(path, path.with_suffix(path.suffix + ".bak"))

    df.to_csv(path, index=False)
    print(f"Updated {path} | Added/filled {filled} FlowUSD values")


if __name__ == "__main__":
    main()

