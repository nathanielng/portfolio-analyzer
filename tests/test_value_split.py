"""Tests for the share value split. All figures are made up."""

import os
import sys

import pandas as pd
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src.analyzers.value_split import split_value

DAYS = pd.to_datetime(['2025-01-02', '2025-01-03', '2025-01-06', '2025-01-07'])
CLOSES = pd.Series([100.0, 110.0, 120.0, 90.0], index=DAYS)
FX = pd.Series([1.30, 1.35, 1.32, 1.40], index=DAYS)
PARTS = ['price', 'fx', 'vested', 'sold']


def test_parts_add_up_to_value():
    vests = [{'date': '2025-01-02', 'shares': 10, 'value': 950},
             {'date': '2025-01-06', 'shares': 5}]
    sales = [{'date': '2025-01-06', 'shares': 8, 'price': 118}]
    out = split_value(vests, sales, CLOSES, FX)
    pd.testing.assert_series_equal(out[PARTS].sum(axis=1), out['value'], check_names=False)
    assert out['shares'].tolist() == [10, 10, 7, 7]
    assert out['value'].iloc[-1] == pytest.approx(7 * 90 * 1.40)
    assert out['vested'].iloc[-1] == pytest.approx(950 * 1.30 + 5 * 120 * 1.32)
    assert out['sold'].iloc[-1] == pytest.approx(-8 * 118 * 1.32)


def test_steady_fx_puts_every_move_in_price():
    out = split_value([{'date': '2025-01-02', 'shares': 10}], [], CLOSES, FX * 0 + 1.3)
    assert out['fx'].abs().max() == pytest.approx(0)
    assert out['price'].iloc[-1] == pytest.approx(10 * (90 - 100) * 1.3)


def test_weekend_vest_moves_to_next_trading_day():
    vests = [{'date': '2025-01-02', 'shares': 1}, {'date': '2025-01-04', 'shares': 1}]
    assert split_value(vests, [], CLOSES, FX)['shares'].tolist() == [1, 1, 2, 2]


def test_shares_sold_on_their_vest_day():
    lot = {'date': '2025-01-02', 'shares': 4}
    out = split_value([lot], [{**lot, 'price': 100}], CLOSES, FX)
    assert out['value'].tolist() == [0, 0, 0, 0]


@pytest.mark.parametrize('vests, sales, fx, message', [
    ([], [], FX, 'No vests'),
    ([{'date': '2025-01-02', 'shares': 1}], [{'date': '2025-01-03', 'shares': 2, 'price': 1}], FX, 'More shares sold'),
    ([{'date': '2025-01-03', 'shares': 1}], [{'date': '2025-01-02', 'shares': 1, 'price': 1}], FX, 'before the first vest'),
    ([{'date': '2024-06-03', 'shares': 1}], [], FX, 'No price'),
    ([{'date': '2025-01-02', 'shares': 1}], [], FX[:0], 'No FX rate'),
])
def test_bad_input_is_refused(vests, sales, fx, message):
    with pytest.raises(ValueError, match=message):
        split_value(vests, sales, CLOSES, fx)
