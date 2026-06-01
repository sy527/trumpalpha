"""Build the data layer for the Trump-event stock tracker.

Reads data/events.yaml and data/universe.yaml, downloads prices,
computes per-stock per-category event-study metrics, and writes
JSON files that the static site consumes.

Outputs in site/data/:
  events.json       list of events with mapped trading day and SPY reaction
  stocks.json       per-stock metrics across all categories
  categories.json   per-category basket-level summaries
  prices.json       small price history for the headline chart
  basket.json       Trump long/short basket cumulative performance
  meta.json         build timestamp, window, universe size
"""
from __future__ import annotations

import datetime as dt
import json
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")

import numpy as np
import pandas as pd
import yaml
import yfinance as yf

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SITE_DATA = ROOT / "site" / "data"
CACHE = ROOT / "cache"
SITE_DATA.mkdir(parents=True, exist_ok=True)
CACHE.mkdir(parents=True, exist_ok=True)

END = dt.date.today()
START = dt.date(2023, 12, 1)


def load_yaml(path):
    return yaml.safe_load(path.read_text())


def load_universe():
    cfg = load_yaml(DATA / "universe.yaml")
    benchmark = cfg["benchmark"]
    themes = cfg["themes"]
    ticker_theme = {}
    all_tickers = {benchmark}
    for theme_key, t in themes.items():
        for tk in t["tickers"]:
            all_tickers.add(tk)
            ticker_theme.setdefault(tk, []).append(theme_key)
    return {
        "benchmark": benchmark,
        "themes": themes,
        "ticker_theme": ticker_theme,
        "all_tickers": sorted(all_tickers),
    }


def load_events():
    cfg = load_yaml(DATA / "events.yaml")
    df = pd.DataFrame(cfg["events"])
    df["date"] = pd.to_datetime(df["date"]).dt.date
    return df


def download_prices(tickers, force=False) -> pd.DataFrame:
    cache_file = CACHE / f"prices_{START}_{END}.parquet"
    if cache_file.exists() and not force:
        cached = pd.read_parquet(cache_file)
        if set(cached.columns) >= set(tickers):
            print(f"[cache] using {cache_file.name}", file=sys.stderr)
            return cached[[c for c in tickers if c in cached.columns]]

    print(f"[yfinance] downloading {len(tickers)} tickers...", file=sys.stderr)
    frames = []
    batch = 80
    for i in range(0, len(tickers), batch):
        chunk = tickers[i:i + batch]
        df = yf.download(chunk, start=START.isoformat(), end=END.isoformat(),
                         auto_adjust=True, progress=False, threads=True)
        if isinstance(df.columns, pd.MultiIndex):
            close = df["Close"]
        else:
            close = df[["Close"]].rename(columns={"Close": chunk[0]})
        frames.append(close)
    prices = pd.concat(frames, axis=1).dropna(axis=1, how="all")
    prices.to_parquet(cache_file)
    return prices


def next_trading_day(idx: pd.DatetimeIndex, d) -> pd.Timestamp | None:
    ts = pd.Timestamp(d)
    pos = idx.searchsorted(ts)
    if pos >= len(idx):
        return None
    return idx[pos]


def compute_event_metrics(prices, events, benchmark):
    rets = prices.pct_change()
    spy = rets[benchmark]
    stocks = [c for c in rets.columns if c != benchmark]
    ar = rets[stocks].sub(spy, axis=0)  # abnormal returns

    # Map each event to a trading day
    ev = events.copy()
    ev["trading_day"] = ev["date"].map(lambda d: next_trading_day(ar.index, d))
    ev = ev.dropna(subset=["trading_day"]).drop_duplicates("trading_day")

    # Per-event SPY and basket reactions (for the events table)
    ev["spy_return_%"] = ev["trading_day"].map(
        lambda d: round(float(spy.loc[d]) * 100, 2) if d in spy.index else None
    )

    # Per-stock per-category metrics
    categories = ["tariff", "truth_social", "powell", "fomc", "political", "legal", "ALL"]

    def metrics_for(events_subset, label):
        signed = events_subset[events_subset["sign"] != 0]
        n = len(signed)
        if n == 0:
            return None
        sign_series = signed.set_index("trading_day")["sign"]
        common = ar.index.intersection(sign_series.index)
        sign_series = sign_series.loc[common]
        ar_signed = ar.loc[common].mul(sign_series, axis=0)
        mean = ar_signed.mean()
        std = ar_signed.std()
        t = mean / (std / np.sqrt(max(n, 1)))
        return pd.DataFrame({
            f"{label}_AR": (mean * 100).round(3),
            f"{label}_t": t.round(2),
            f"{label}_n": n,
        })

    pieces = []
    for cat in categories:
        sub = ev if cat == "ALL" else ev[ev["category"] == cat]
        m = metrics_for(sub, cat)
        if m is not None:
            pieces.append(m)

    # Reactivity (direction-agnostic)
    event_days = ev["trading_day"].values
    ar_event = ar.loc[ar.index.intersection(event_days)]
    ar_non = ar.loc[~ar.index.isin(event_days)]
    react = pd.DataFrame({
        "abs_AR_event": (ar_event.abs().mean() * 100).round(3),
        "vol_ratio": (ar_event.std() / ar_non.std()).round(2),
    })
    pieces.append(react)

    metrics = pd.concat(pieces, axis=1)

    # Headline volatility (annualized) and price stats over the window
    daily_ret = rets[stocks]
    metrics["ann_vol"] = (daily_ret.std() * np.sqrt(252) * 100).round(2)
    metrics["total_return"] = ((prices[stocks].iloc[-1] / prices[stocks].iloc[0] - 1) * 100).round(2)
    metrics["max_drawdown"] = ((prices[stocks] / prices[stocks].cummax() - 1).min() * 100).round(2)

    return ev, metrics, ar


def build_basket_performance(prices, metrics, ev, benchmark):
    """Long top-quintile Trump-positive (ALL_AR > 0 with t > 1.5), short bottom-quintile.
    Daily equal-weighted basket. Compare to SPY.
    """
    elig = metrics.dropna(subset=["ALL_AR", "ALL_t"]).copy()
    longs = elig[(elig["ALL_t"] >= 1.5) & (elig["ALL_AR"] > 0)].sort_values("ALL_AR", ascending=False).head(15).index.tolist()
    shorts = elig[(elig["ALL_t"] <= -1.5) & (elig["ALL_AR"] < 0)].sort_values("ALL_AR", ascending=True).head(15).index.tolist()
    if not longs or not shorts:
        # fall back to t>1, t<-1
        longs = elig[(elig["ALL_t"] >= 1.0) & (elig["ALL_AR"] > 0)].sort_values("ALL_AR", ascending=False).head(15).index.tolist()
        shorts = elig[(elig["ALL_t"] <= -1.0) & (elig["ALL_AR"] < 0)].sort_values("ALL_AR", ascending=True).head(15).index.tolist()

    rets = prices.pct_change().fillna(0)
    long_ret = rets[longs].mean(axis=1) if longs else pd.Series(0, index=rets.index)
    short_ret = rets[shorts].mean(axis=1) if shorts else pd.Series(0, index=rets.index)
    ls_ret = long_ret - short_ret
    spy_ret = rets[benchmark]

    cum_ls = (1 + ls_ret).cumprod() - 1
    cum_long = (1 + long_ret).cumprod() - 1
    cum_short = (1 + short_ret).cumprod() - 1
    cum_spy = (1 + spy_ret).cumprod() - 1

    return {
        "longs": longs,
        "shorts": shorts,
        "dates": [d.strftime("%Y-%m-%d") for d in cum_ls.index],
        "long_short_pct": (cum_ls.values * 100).round(2).tolist(),
        "long_only_pct": (cum_long.values * 100).round(2).tolist(),
        "short_only_pct": (cum_short.values * 100).round(2).tolist(),
        "spy_pct": (cum_spy.values * 100).round(2).tolist(),
    }


def build_category_baskets(ev, ar, prices, universe, benchmark):
    """For each theme, compute per-category signed AR (basket-level)."""
    out = {}
    categories = ["tariff", "truth_social", "powell", "fomc", "political", "legal"]
    for theme_key, theme in universe["themes"].items():
        if theme_key == "benchmarks":
            continue
        tix = [t for t in theme["tickers"] if t in ar.columns]
        if not tix:
            continue
        row = {"label": theme["label"], "color": theme["color"], "tickers": tix, "by_category": {}}
        for cat in categories:
            sub = ev[(ev["category"] == cat) & (ev["sign"] != 0)]
            if len(sub) == 0:
                continue
            sign_series = sub.set_index("trading_day")["sign"]
            common = ar.index.intersection(sign_series.index)
            sign_series = sign_series.loc[common]
            ar_signed = ar.loc[common, tix].mean(axis=1).mul(sign_series, axis=0)
            row["by_category"][cat] = {
                "mean_AR": round(float(ar_signed.mean() * 100), 2),
                "n": int(len(common)),
            }
        out[theme_key] = row
    return out


def main():
    universe = load_universe()
    events = load_events()
    prices = download_prices(universe["all_tickers"])

    # Coverage filter
    min_obs = int(0.8 * prices.shape[0])
    prices = prices.loc[:, prices.count() >= min_obs]
    if universe["benchmark"] not in prices.columns:
        raise RuntimeError(f"benchmark {universe['benchmark']} missing from prices")

    ev, metrics, ar = compute_event_metrics(prices, events, universe["benchmark"])

    # Drop suspect penny/delisted-stub tickers
    metrics = metrics[(prices[metrics.index].median() >= 1.0)]
    metrics = metrics[metrics["max_drawdown"] > -97]  # not defunct

    # --- write events.json ---
    ev_out = ev.copy()
    ev_out["date"] = ev_out["date"].astype(str)
    ev_out["trading_day"] = ev_out["trading_day"].dt.strftime("%Y-%m-%d")
    (SITE_DATA / "events.json").write_text(json.dumps(
        ev_out.to_dict(orient="records"), indent=2
    ))

    # --- write stocks.json ---
    metrics.index.name = "ticker"
    metrics_out = metrics.reset_index()
    metrics_out["themes"] = metrics_out["ticker"].map(lambda t: universe["ticker_theme"].get(t, []))
    metrics_out = metrics_out.replace({np.nan: None})
    (SITE_DATA / "stocks.json").write_text(json.dumps(
        metrics_out.to_dict(orient="records"), indent=2
    ))

    # --- write categories.json (theme baskets x category) ---
    cat_baskets = build_category_baskets(ev, ar, prices, universe, universe["benchmark"])
    (SITE_DATA / "categories.json").write_text(json.dumps(cat_baskets, indent=2))

    # --- basket backtest ---
    basket = build_basket_performance(prices, metrics, ev, universe["benchmark"])
    (SITE_DATA / "basket.json").write_text(json.dumps(basket, indent=2))

    # --- small price history for headline chart (DJT vs SPY) ---
    headline_tix = [t for t in ["DJT", "SPY", "QQQ"] if t in prices.columns]
    headline = (prices[headline_tix] / prices[headline_tix].iloc[0] * 100).round(2)
    headline_out = {
        "dates": [d.strftime("%Y-%m-%d") for d in headline.index],
        "series": {c: headline[c].fillna(method="ffill").tolist() for c in headline.columns},
    }
    (SITE_DATA / "prices.json").write_text(json.dumps(headline_out, separators=(",", ":")))

    # --- meta.json ---
    meta = {
        "built_at": dt.datetime.utcnow().isoformat() + "Z",
        "window_start": str(START),
        "window_end": str(END),
        "n_events": int(len(ev)),
        "n_signed_events": int((ev["sign"] != 0).sum()),
        "n_stocks": int(len(metrics)),
        "benchmark": universe["benchmark"],
        "event_counts_by_category": ev.groupby("category").size().to_dict(),
    }
    (SITE_DATA / "meta.json").write_text(json.dumps(meta, indent=2))

    print(f"[OK] Wrote site/data/ — {meta['n_events']} events, {meta['n_stocks']} stocks", file=sys.stderr)
    print(json.dumps(meta, indent=2), file=sys.stderr)


if __name__ == "__main__":
    main()
