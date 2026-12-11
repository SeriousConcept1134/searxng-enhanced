# SPDX-License-Identifier: AGPL-3.0-or-later
# pylint: disable=missing-module-docstring,disable=missing-class-docstring,invalid-name

from searx import engines
from searx.data import CURRENCIES
from searx.search.models import EngineRef, SearchQuery
from searx.search.processors.online_currency import OnlineCurrencyProcessor

from tests import SearxTestCase

TEST_ENGINE_NAME = "dummy engine"  # from the ./settings/test_settings.yml


class TestOnlineCurrencyProcessor(SearxTestCase):

    def setUp(self):
        super().setUp()
        CURRENCIES.load()  # the data cache of the test environment may be empty

    def _params(self, query: str):
        processor = OnlineCurrencyProcessor(engines.engines[TEST_ENGINE_NAME])
        search_query = SearchQuery(query, [EngineRef(TEST_ENGINE_NAME, 'currency')], 'all', 0, 1, None, None, None)
        return processor.get_params(search_query, 'currency')

    def test_iso4217_case_insensitive(self):
        for query in ("10 eur to usd", "10 EUR to USD", "10 Eur in uSd"):
            params = self._params(query)
            self.assertIsNotNone(params, query)
            assert params is not None
            self.assertEqual((params["from_iso4217"], params["to_iso4217"]), ("EUR", "USD"))
            self.assertEqual(params["amount"], 10.0)

    def test_currency_names(self):
        params = self._params("25 euro to yen")
        assert params is not None
        self.assertEqual((params["from_iso4217"], params["to_iso4217"]), ("EUR", "JPY"))

    def test_no_currency(self):
        self.assertIsNone(self._params("10 apples to pears"))
