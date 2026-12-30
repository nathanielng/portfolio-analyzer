"""
Interactive chart of one shareholding: stock and cash over time, split into
vests, share price, exchange rate, sales and income tax.

Your figures live in data/share_lots.json, which git ignores. This script puts
them into the page template, so the result is one file that opens in a browser
with no server and no internet connection.

Setup:
  cp examples/share_lots.json data/share_lots.json   # then edit it

Usage:
  python scripts/share_value_split.py
  python scripts/share_value_split.py --lots examples/share_lots.json
  open output/share-value-split.html

Output:
  output/share-value-split.html  (gitignored: it contains your figures)
"""

import argparse
import json
import logging
import os
import sys
from datetime import date
from pathlib import Path
from typing import Any, Dict

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import pandas as pd
from dotenv import load_dotenv

from src import config
from src.analyzers.value_split import split_value
from src.fetchers.fx import FXConverter
from src.fetchers.history import HistoryFetcher

load_dotenv()
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger('portfolio_analyzer.share_value_split')

PROJECT_ROOT = Path(__file__).parent.parent
OUTPUT_DIR = Path(os.getenv('OUTPUT_DIR', str(PROJECT_ROOT / 'output')))
LOTS_FILE = PROJECT_ROOT / 'data' / 'share_lots.json'
TEMPLATE = PROJECT_ROOT / 'src' / 'templates' / 'share_value_split.html'
PLACEHOLDER = '/*__DATA__*/null'


def build_payload(lots: Dict[str, Any], split: pd.DataFrame) -> Dict[str, Any]:
    """Shape the lots and their daily split into the data the page reads."""
    return {
        'name': lots.get('name', lots['symbol']),
        'currency': config.BASE_CURRENCY,
        'taxPercent': lots.get('income_tax_percent', 0),
        'sellingCost': lots.get('selling_cost', 0),
        'dates': [day.date().isoformat() for day in split.index],
        **{part: split[part].round().astype(int).tolist()
           for part in ('vested', 'price', 'fx', 'sold')},
    }


def render(payload: Dict[str, Any], template: str) -> str:
    """Put the data into the page template."""
    if template.count(PLACEHOLDER) != 1:
        raise ValueError(f"Template must contain {PLACEHOLDER} exactly once")
    # Escape "<" so no text in the data can close the script tag
    data = json.dumps(payload, separators=(',', ':')).replace('<', '\\u003c')
    return template.replace(PLACEHOLDER, data)


def build_split(lots: Dict[str, Any]) -> pd.DataFrame:
    """Fetch prices and FX rates for the lots, and split their value by day."""
    symbol = lots['symbol']
    start = min(vest['date'] for vest in lots['vests'])
    end = date.today().isoformat()
    closes = HistoryFetcher().fetch([symbol], start, end)
    if symbol not in closes:
        raise ValueError(f"No price history for {symbol}")
    fx = FXConverter().fetch_fx_series(lots.get('currency', 'USD'), start, end)
    return split_value(lots['vests'], lots.get('sales', []), closes[symbol], fx)


def main() -> int:
    parser = argparse.ArgumentParser(description='Chart one shareholding: stock and cash over time')
    parser.add_argument('--lots', type=Path, default=LOTS_FILE, help='Path to the lots JSON')
    args = parser.parse_args()

    if not args.lots.exists():
        logger.error("%s not found. Copy examples/share_lots.json there and edit it.", args.lots)
        return 1
    lots = json.loads(args.lots.read_text(encoding='utf-8'))
    try:
        split = build_split(lots)
    except ValueError as e:
        logger.error("%s", e)
        return 1

    out = OUTPUT_DIR / 'share-value-split.html'
    out.parent.mkdir(parents=True, exist_ok=True)
    page = render(build_payload(lots, split), TEMPLATE.read_text(encoding='utf-8'))
    out.write_text(page, encoding='utf-8')
    logger.info("%s: %d days to %s", lots['symbol'], len(split), split.index[-1].date())
    logger.info("Chart saved: %s", out)
    return 0


if __name__ == '__main__':
    sys.exit(main())
