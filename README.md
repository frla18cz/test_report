# Test Report Admin (lokální dashboard)

Jednoduchý lokální admin web postavený na FastAPI pro:
- nahrání CSV,
- nastavení (oddělovač, hlavička, kódování),
- spuštění generování reportu,
- prohlížení/stahování vygenerovaných reportů.

## Požadavky
- Python 3.10+

## Instalace (doporučeno v virtuálním prostředí)
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Spuštění
```bash
uvicorn app.main:app --reload
```
Aplikace poběží na http://127.0.0.1:8000

## Použití
1) V sekci Settings nastav oddělovač (comma/semicolon/tab), volitelně kódování a zda má CSV hlavičku.
2) Nahraj CSV v sekci Upload CSV.
3) Zmáčkni Generate report – vytvoří se HTML report v `data/reports/` a objeví se v seznamu na stránce.

## Struktura
- `app/main.py` – FastAPI server, routy a UI.
- `app/reporting.py` – logika generování reportu z CSV (základní statistiky a ukázka dat).
- `app/state.py` – persistence nastavení a posledního nahraného souboru.
- `app/templates/` – Jinja2 šablony (UI).
- `app/static/` – CSS.
- `data/uploads/` – nahraná CSV (ignorováno v git).
- `data/reports/` – vygenerované reporty (ignorováno v git).

## Poznámky
- Tento admin není zabezpečený – používej lokálně.
- Report je generický (statistiky/sloupečky). Pokud budeš chtít doménově specifický obsah, uprav funkci `generate_report` v `app/reporting.py`.

## Ovládání a příkazy (jak spouštět a co se stane)

Tento projekt lze používat dvěma způsoby: přes webový admin (FastAPI) a přes skripty v `scripts/` (CLI pipeline).

### 1) Webový admin (UI)
- Spuštění serveru:
```bash
uvicorn app.main:app --reload
```
- Aplikace běží na http://127.0.0.1:8000
- Co se stane, když:
  - Klikneš „Save“ v sekci Settings: uloží se oddělovač, kódování a informace o hlavičce do `data/state.json`.
  - Nahraješ CSV v „Upload CSV“: soubor se uloží do `data/uploads/` a nastaví se jako poslední nahraný.
  - Klikneš „Generate report“: nad posledním nahraným CSV se vygeneruje HTML report do `data/reports/` (soubor `report_YYYYMMDD_HHMMSS.html`) a objeví se v seznamu na hlavní stránce.
  - Není nahrané CSV: zobrazí se hláška „No CSV uploaded yet“.

Poznámka: Webový admin používá jednoduchý generátor `app/reporting.py`—statistiky sloupců + ukázka dat.

### 2) Pipeline z příkazové řádky (vše v jednom)
Spuštění end‑to‑end pipeline (doplnění FlowUSD z poznámek -> generování reportů -> souhrnný CSV):
```bash
# doporučeno mít aktivní virtuální prostředí
source .venv/bin/activate
python scripts/run_reports.py --clean --csv "NAV-binance - Sheet1-2.csv"
```
Co se stane:
1) `add_flow_from_notes.py` upraví CSV „in‑place“: doplní/naplní sloupec `FlowUSD` podle textu v poznámkách (vytvoří i `.bak` zálohu).
2) `generate_basic_reports.py` vygeneruje pro každého investora HTML i PDF do `reports/<investor_slug>/`.
3) `summarize_reports.py` vytvoří souhrn `reports/summary.csv` (PnL, TWR vs 50/50 BTC‑ETH, atd.).

Důležité:
- `--clean` nejprve smaže celý adresář `reports/` (bez dotazu).
- Výchozí CSV je `NAV-binance - Sheet1-2.csv`. Lze změnit přes `--csv path.csv`.
- Pokud CSV nemá sloupec s poznámkami `Poznámka`, krok (1) selže. V tom případě spusť `add_flow_from_notes.py` zvlášť s `--note-col "<název sloupce>"`, nebo CSV uprav.
- Chceš zpracovat jen jednoho investora: přidej `--only-investor "Jméno investora"`.
- Když chybí některé sloupce nebo mají jiné názvy, použij přepínače (viz níže „Mapování sloupců“).

### Samostatné kroky (detailní příkazy)

1) Doplnění peněžních toků z poznámek (vklad/výběr):
```bash
python scripts/add_flow_from_notes.py --csv "NAV-binance - Sheet1-2.csv" --backup
# volitelné: --note-col "Poznámka"  --flow-col "FlowUSD"
```
- Rozpoznává klíčová slova jako „deposit/vklad“ a „withdraw/výběr“ a částky ve tvarech `9,238.50`, `9 238`, `$9,238`, `9.2k`, `9238usd` apod.
- Výstup: CSV se upraví na místě, prázdné `FlowUSD` se doplní; při `--backup` vznikne `*.bak` soubor.

2) Základní reporty (HTML + PDF):
```bash
python scripts/generate_basic_reports.py \
  --csv "NAV-binance - Sheet1-2.csv" \
  --out-dir reports \
  --only-investor "Jméno" \
  --date-col Datum --investor-col "Účet" --nav-col NAV --flow-col FlowUSD \
  --btc-price-col "BTC price" --eth-price-col "ETH price"
```
- Výstup: `reports/<investor_slug>/report.html` a `report.pdf` (graf index=100, NAV graf, základní metriky).
- Pokud tok (`FlowUSD`) chybí, TWR se nahradí jednoduchým `pct_change()` z NAV.

3) QuantStats reporty (HTML):
```bash
python scripts/generate_quantstats_reports.py \
  --csv "NAV-binance - Sheet1-2.csv" \
  --out-dir reports \
  --rf 0.0 \
  --date-col Datum --investor-col "Účet" --nav-col NAV --flow-col FlowUSD \
  --btc-price-col "BTC price" --eth-price-col "ETH price"
```
- Vytvoří jeden HTML report na investora do `reports/<investor_slug>/report.html`.
- Vyžaduje alespoň 3 body na investora; jinak investora přeskočí s varováním.

4) Souhrnný CSV (PnL, TWR vs 50/50, excess, atd.):
```bash
python scripts/summarize_reports.py \
  --csv "NAV-binance - Sheet1-2.csv" \
  --out-csv reports/summary.csv \
  --only-investor "Jméno" \
  --date-col Datum --investor-col "Účet" --nav-col NAV --flow-col FlowUSD \
  --btc-price-col "BTC price" --eth-price-col "ETH price"
```
- Výstupní sloupce zahrnují např.: `period_start`, `period_end`, `n_points`, `nav_start`, `flows_sum`, `nav_end`, `pnl_usd`, `return_twr`, `benchmark_return`, `excess`.

### Mapování sloupců (když názvy v CSV nesedí)
Skripty se snaží uhádnout sloupce dle běžných názvů (CZ/EN, diakritika ignorována):
- datum: `date`, `datum`, `datetime`, `timestamp`
- investor: `investor`, `client`, `account`, `účet`, `ucet`, `name`
- NAV: `nav`, `equity`, `value`, `portfolio value`
- flow: `flowusd`, `flow`, `cashflow`, `net flow`, `vklad`, `výběr`, `vyber`, `vlozeno`, `odecteno`
- benchmark: buď přímo `benchmark_return`, nebo z BTC/ETH (`btc_return`/`eth_return` nebo `btc_price`/`eth_price`)

Když se auto‑detekce netrefí, přidej přepínače:
```bash
python scripts/generate_quantstats_reports.py \
  --csv data.csv \
  --date-col "Date" --investor-col "Account" \
  --nav-col "NAV" --flow-col "FlowUSD" \
  --btc-price-col "BTC" --eth-price-col "ETH"
```

### Kam se ukládají výstupy
- Webový admin: `data/reports/` (statické HTML reporty z `app/reporting.py`).
- CLI pipeline: `reports/` (investor‑specifické HTML/PDF + `summary.csv`).

### Troubleshooting
- „Missing required columns…“: specifikuj názvy sloupců přes `--date-col`, `--investor-col`, `--nav-col`, `--flow-col`, …
- Nemáš sloupec `Poznámka`: krok doplňování `FlowUSD` selže. Spusť `add_flow_from_notes.py` se správným `--note-col`, nebo tento krok vynechej a pracuj bez TWR.
- Máš jen 1–2 řádky: QuantStats report investora přeskočí, základní report se i tak vygeneruje (graf se přizpůsobí).
