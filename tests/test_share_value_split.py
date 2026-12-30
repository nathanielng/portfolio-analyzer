"""Tests for the share value split page. All figures are made up."""

import json
import os
import re
import sys

import pandas as pd
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from scripts.share_value_split import TEMPLATE, build_payload, render


def test_page_holds_the_data_and_needs_no_network():
    split = pd.DataFrame({'vested': [100.4], 'price': [5.0], 'fx': [-2.0], 'sold': [0.0]},
                         index=pd.to_datetime(['2025-01-02']))
    payload = build_payload({'symbol': 'X', 'name': '</script>'}, split)
    page = render(payload, TEMPLATE.read_text(encoding='utf-8'))
    data = re.search(r'const DATA = (.*);\n', page)[1]
    assert '<' not in data
    assert json.loads(data) == payload
    assert payload['vested'] == [100]
    assert not re.search(r'https?://|\ssrc=|\shref=', page)


def test_template_without_placeholder_is_refused():
    with pytest.raises(ValueError, match='exactly once'):
        render({}, '<html></html>')
