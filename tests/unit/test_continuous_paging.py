# SPDX-License-Identifier: AGPL-3.0-or-later
# pylint: disable=missing-module-docstring,missing-class-docstring,missing-function-docstring,too-few-public-methods

import typing as t

import mock

from searx.result_types import MainResult
from searx.search import continuous_paging
from searx.search.models import EngineRef, SearchQuery

from tests import SearxTestCase


class FakeSearch:
    """The engines return ``sizes[pageno]`` results for a page."""

    sizes: dict[int, int] = {}
    duplicates: dict[int, list[str]] = {}
    queries: list[SearchQuery] = []

    def __init__(self, search_query: SearchQuery, _request: t.Any, _user_plugins: list[str]):
        self.search_query = search_query

    def search(self) -> mock.Mock:
        FakeSearch.queries.append(self.search_query)
        pageno = self.search_query.pageno
        size = FakeSearch.sizes.get(pageno, 0)
        urls = FakeSearch.duplicates.get(pageno, []) + [f"https://example.org/{pageno}/{i}" for i in range(size)]
        return mock.Mock(
            redirect_url=None,
            paging=size > 0,
            engine_data={"engine": {"next": f"token-{pageno}"}},
            get_ordered_results=lambda: [MainResult(url=url, title=url) for url in urls],
            get_timings=lambda: [],
        )


class TestContinuousPaging(SearxTestCase):

    def setUp(self):
        super().setUp()
        store: dict[str, t.Any] = {}
        cache = mock.Mock(
            get=lambda key, default=None: store.get(key, default),
            set=lambda key, value, expire=None: store.__setitem__(key, value),
            secret_hash=lambda name: name,
        )
        FakeSearch.sizes, FakeSearch.duplicates, FakeSearch.queries = {}, {}, []
        for name, value in (("SearchWithPlugins", FakeSearch), ("get_cache", lambda: cache)):
            patcher = mock.patch.object(continuous_paging, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.request = mock.Mock(user_plugins=[])

    def page(self, pageno: int) -> continuous_paging.Page:
        query = SearchQuery("q", [EngineRef("engine", "videos")], pageno=pageno, results_per_page=10)
        return continuous_paging.search_page(query, self.request)

    def test_no_gaps(self):
        FakeSearch.sizes = {1: 25, 2: 7}

        shown = []
        for pageno, searched, more in ((1, [1], True), (2, [1], True), (3, [1, 2], True), (4, [1, 2, 3], False)):
            page = self.page(pageno)
            shown += [r.url for r in page.results]
            self.assertEqual([q.pageno for q in FakeSearch.queries], searched, f"page {pageno}")
            self.assertEqual(page.container.paging, more, f"page {pageno}")

        expected = [f"https://example.org/1/{i}" for i in range(25)] + [f"https://example.org/2/{i}" for i in range(7)]
        self.assertEqual(shown, expected)

    def test_no_repeats(self):
        FakeSearch.sizes = {1: 10, 2: 3}
        FakeSearch.duplicates = {2: ["https://example.org/1/0"]}

        self.page(1)
        urls = [r.url for r in self.page(2).results]
        self.assertEqual(urls, [f"https://example.org/2/{i}" for i in range(3)])

    def test_engine_data(self):
        FakeSearch.sizes = {1: 10, 2: 10}

        self.page(1)
        self.page(2)
        self.assertEqual(FakeSearch.queries[1].engine_data, {"engine": {"next": "token-1"}})

    def test_cached_page(self):
        FakeSearch.sizes = {1: 25}

        self.page(1)
        page = self.page(2)
        self.assertEqual(len(FakeSearch.queries), 1)
        with self.assertNoLogs("searx", level="ERROR"):
            self.assertEqual(page.container.get_timings(), [])
