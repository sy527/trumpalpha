"""Render the static site from data/*.json into site/*.html."""
from __future__ import annotations

import json
import sys
import datetime as dt
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
SITE_DATA = SITE / "data"
TPL_DIR = ROOT / "scripts" / "templates"


def load_json(name):
    return json.loads((SITE_DATA / name).read_text())


def sig_class(t):
    if t is None:
        return "sig-0"
    a = abs(t)
    if a >= 3: return "sig-3"
    if a >= 2: return "sig-2"
    if a >= 1: return "sig-1"
    return "sig-0"


def fmt_num(x, dp=2, sign=False):
    if x is None: return "—"
    s = f"{x:+.{dp}f}" if sign else f"{x:.{dp}f}"
    return s


def category_summary(events):
    out = {}
    for e in events:
        c = e["category"]
        out.setdefault(c, {"n": 0, "pos": 0, "neg": 0, "neut": 0})
        out[c]["n"] += 1
        if e["sign"] > 0: out[c]["pos"] += 1
        elif e["sign"] < 0: out[c]["neg"] += 1
        else: out[c]["neut"] += 1
    return out


def top_by(stocks, key, n, ascending=False, t_filter=1.0):
    valid = [s for s in stocks if s.get(key) is not None and s.get(key.replace("_AR","_t")) is not None]
    if t_filter is not None:
        t_key = key.replace("_AR", "_t")
        valid = [s for s in valid if abs(s[t_key]) >= t_filter or True]  # keep all but rank by AR
    valid.sort(key=lambda s: s[key], reverse=not ascending)
    return valid[:n]


def main():
    env = Environment(
        loader=FileSystemLoader(str(TPL_DIR)),
        autoescape=select_autoescape(["html"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.globals.update(
        sig_class=sig_class,
        fmt_num=fmt_num,
        abs=abs,
    )

    meta = load_json("meta.json")
    events = load_json("events.json")
    stocks = load_json("stocks.json")
    categories = load_json("categories.json")
    basket = load_json("basket.json")
    prices = load_json("prices.json")

    # Sort events newest-first for display
    events_sorted = sorted(events, key=lambda e: e["trading_day"], reverse=True)

    # Top winners/losers by category
    cats = ["ALL", "tariff", "truth_social", "powell", "fomc"]
    rankings = {}
    for c in cats:
        ar_key = f"{c}_AR"
        rankings[c] = {
            "winners": top_by(stocks, ar_key, 15),
            "losers": top_by(stocks, ar_key, 15, ascending=True),
        }

    # Stat strip for hero
    long_short_final = basket["long_short_pct"][-1]
    long_final = basket["long_only_pct"][-1]
    spy_final = basket["spy_pct"][-1]
    excess_long = long_final - spy_final

    common = dict(
        meta=meta,
        n_events=len(events),
        n_signed=sum(1 for e in events if e["sign"] != 0),
        cat_summary=category_summary(events),
        long_short_final=long_short_final,
        long_final=long_final,
        spy_final=spy_final,
        excess_long=excess_long,
        n_longs=len(basket["longs"]),
        n_shorts=len(basket["shorts"]),
    )

    pages = {
        "index.html": dict(
            page="home",
            title="Trump Alpha — Event-study tracker",
            rankings=rankings,
            basket=basket,
            prices=prices,
            categories=categories,
            events_recent=events_sorted[:10],
        ),
        "events.html": dict(
            page="events",
            title="Events — Trump Alpha",
            events=events_sorted,
        ),
        "stocks.html": dict(
            page="stocks",
            title="Stocks — Trump Alpha",
            stocks=stocks,
        ),
        "categories.html": dict(
            page="categories",
            title="Categories — Trump Alpha",
            categories=categories,
            rankings=rankings,
        ),
        "methodology.html": dict(
            page="methodology",
            title="Methodology — Trump Alpha",
        ),
    }
    for path, ctx in pages.items():
        tpl = env.get_template(path)
        out = tpl.render(**common, **ctx)
        (SITE / path).write_text(out)
        print(f"  wrote {path}", file=sys.stderr)

    print(f"[OK] Rendered {len(pages)} pages to {SITE}", file=sys.stderr)


if __name__ == "__main__":
    main()
