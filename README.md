# trumpalpha

Event-study tracker for Trump-related stock moves.

For every Trump tariff action, Truth Social post, Powell attack, and FOMC decision
since late 2023, we compute each stock's **signed abnormal return vs SPY** on the
next trading day, then report:

- per-stock **t-stats** by event category (tariff / truth_social / powell / fomc / political / legal)
- a **long/short basket backtest** built from the highest-t names
- a **theme × category** heatmap so you can see, e.g., that oil services
  reliably rally on tariff days while gold rallies on Powell-firing-threat days

No black box: the entire event timeline lives in `data/events.yaml`, the universe
in `data/universe.yaml`, and the math is in `scripts/build_data.py` (≈200 lines).

## Local dev

```bash
pip install -r requirements.txt
python scripts/build_data.py     # downloads prices, computes metrics
python scripts/build_site.py     # renders HTML
cd site && python -m http.server 8899
# open http://127.0.0.1:8899
```

First run takes ~30s (yfinance downloads ~130 tickers). Subsequent runs are
near-instant — prices cache to `cache/prices_*.parquet`.

## How to add a new event

Append to `data/events.yaml`:

```yaml
- {date: 2026-06-15, sign: -1, category: tariff, label: "<one-line description>"}
```

Then rebuild. `sign` is `+1` if the market read it as Trump-positive / risk-on /
dovish-Fed, `-1` for the opposite, `0` for mixed.

Calendar dates are auto-mapped to the next trading day, so a Saturday tweet
attributes to Monday's close.

## How to add a new stock

Append to the relevant theme in `data/universe.yaml`:

```yaml
themes:
  metals:
    tickers: [CLF, NUE, STLD, AA, CENX, NEWTICKER]
```

Themes are just for display grouping — t-stats are computed independently per
stock from price data.

## Deploy

### GitHub Pages (free, recommended)

1. Push to a public repo.
2. Settings → Pages → Source = "GitHub Actions".
3. The workflow at `.github/workflows/build.yml` runs nightly at 06:30 UTC
   (after US close), regenerates JSON, rebuilds HTML, and deploys.

### Vercel / Netlify

Point to `site/` as the publish dir. Build command:
```bash
pip install -r requirements.txt && python scripts/build_data.py && python scripts/build_site.py
```

### Static hosting (any)

`scripts/build_*.py` produce a fully static `site/` — just upload it.

## Project layout

```
.
├── data/
│   ├── events.yaml         # the curated event timeline (THE source of truth)
│   └── universe.yaml       # tickers grouped by theme, with display colors
├── scripts/
│   ├── build_data.py       # yfinance → JSON metrics
│   ├── build_site.py       # JSON + Jinja → static HTML
│   └── templates/
│       ├── _base.html
│       ├── index.html
│       ├── events.html
│       ├── stocks.html
│       ├── categories.html
│       └── methodology.html
├── site/
│   ├── *.html              # rendered pages
│   ├── assets/             # CSS + Plotly theme
│   └── data/*.json         # generated data (gitignored — built fresh)
├── cache/                  # parquet price cache (gitignored)
├── requirements.txt
└── .github/workflows/build.yml
```

## Methodology

See `/methodology.html` on the rendered site, or read `scripts/build_data.py`.
Short version: abnormal return = stock return − SPY return on the event trading day;
signed AR = AR × event_sign; t-stat = mean / (stdev / √N).

## Limitations

- **Look-ahead bias.** Event signs are assigned in hindsight. A live version
  would tag posts via NLP + LLM classifier; this version is intended as research.
- **Daily granularity.** Intraday reversals are invisible.
- **Small per-category samples** for Powell (6) and FOMC (4 signed) — those t-stats
  are noisier than tariff (15).
- **Survivorship.** Stocks with <80% coverage or <$1 median price are dropped.
- **Not investment advice.**
