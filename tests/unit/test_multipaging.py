# SPDX-License-Identifier: AGPL-3.0-or-later
# pylint: disable=missing-module-docstring,missing-class-docstring,missing-function-docstring,protected-access

import logging
from types import SimpleNamespace
from unittest.mock import patch

from searx.result_types import LegacyResult
from searx.search import multipaging
from searx.search.models import EngineRef
from searx.webadapter import is_category_search

from tests import SearxTestCase


def _page(start: int, count: int, token: str | None = None) -> list[LegacyResult]:
    res = [
        LegacyResult({"url": f"https://example.org/{i}", "title": f"result {i}"}) for i in range(start, start + count)
    ]
    res.append(LegacyResult({"suggestion": "a suggestion"}))
    if token:
        res.append(LegacyResult({"engine_data": token, "key": "next_page_token"}))
    return res


class FakeProcessor:  # pylint: disable=too-few-public-methods
    """Processor whose engine returns ``page_size`` results per page and
    ``total`` results in total."""

    def __init__(self, page_size: int | None = 10, total: int = 100, token_paging: bool = False):
        self.engine = SimpleNamespace(name="fake", paging=True, timeout=3.0, page_size=page_size)
        self.logger = logging.getLogger("fake")
        self.total = total
        self.token_paging = token_paging
        self.requests: list[dict] = []

    def _search_basic(self, _query, params):
        self.requests.append(params)
        size = self.engine.page_size or multipaging.DEFAULT_PAGE_SIZE
        if self.token_paging:
            token = params["engine_data"].get("next_page_token")
            page_no = int(token) if token else 1
        else:
            page_no = params["pageno"]
        start = (page_no - 1) * size
        count = max(0, min(size, self.total - start))
        return _page(start, count, token=str(page_no + 1) if self.token_paging else None)


def _params(pageno: int, results_per_page: int) -> dict:
    return {"pageno": pageno, "results_per_page": results_per_page, "engine_data": {}}


def _urls(results) -> list[str]:
    return [r["url"] for r in results if multipaging.is_main_result(r)]


@patch(
    "searx.search.multipaging.get_setting",
    lambda name, default=None: False if name.endswith("speed_limit") else default,
)
class MultipagingTestCase(SearxTestCase):

    def _search(self, proc: FakeProcessor, pageno: int, results_per_page: int):
        params = _params(pageno, results_per_page)
        multipaging.pre_process_params(proc, params)  # type: ignore
        first = proc._search_basic("q", params)
        return multipaging.fetch_multiple_pages(proc, "q", params, first)  # type: ignore

    def test_is_applicable(self):
        engine = SimpleNamespace(paging=True, page_size=10)
        self.assertFalse(multipaging.is_applicable(engine, None))
        self.assertFalse(multipaging.is_applicable(engine, 10))
        self.assertTrue(multipaging.is_applicable(engine, 20))
        engine.paging = False
        self.assertFalse(multipaging.is_applicable(engine, 20))

    def test_is_applicable_opt_out(self):
        engine = SimpleNamespace(paging=True, page_size=10, multipaging=False)
        self.assertFalse(multipaging.is_applicable(engine, 20))

    def test_stitch_first_page(self):
        proc = FakeProcessor()
        results = self._search(proc, pageno=1, results_per_page=30)
        self.assertEqual(_urls(results), [f"https://example.org/{i}" for i in range(30)])
        self.assertEqual([p["pageno"] for p in proc.requests], [1, 2, 3])
        # non main results are kept
        self.assertTrue(any("suggestion" in r for r in results))

    def test_stitch_second_page(self):
        # user page 2 with 30 results per page starts at result 30 -> engine page 4
        proc = FakeProcessor()
        results = self._search(proc, pageno=2, results_per_page=30)
        self.assertEqual(_urls(results), [f"https://example.org/{i}" for i in range(30, 60)])
        self.assertEqual([p["pageno"] for p in proc.requests], [4, 5, 6])

    def test_truncate_to_target(self):
        proc = FakeProcessor(page_size=20)
        results = self._search(proc, pageno=1, results_per_page=30)
        self.assertEqual(len(_urls(results)), 30)
        self.assertEqual(len(proc.requests), 2)

    def test_engine_exhausted(self):
        proc = FakeProcessor(total=15)
        results = self._search(proc, pageno=1, results_per_page=50)
        self.assertEqual(len(_urls(results)), 15)
        self.assertEqual(len(proc.requests), 3)  # third page is empty

    def test_token_paging(self):
        # the token of the last fetched page is passed to the next request and
        # is the only engine data returned to the result container
        proc = FakeProcessor(token_paging=True)
        results = self._search(proc, pageno=1, results_per_page=30)
        self.assertEqual(_urls(results), [f"https://example.org/{i}" for i in range(30)])
        engine_data = [r["engine_data"] for r in results if multipaging.is_engine_data(r)]
        self.assertEqual(engine_data, ["4"])

    def test_timeout(self):
        engine = SimpleNamespace(paging=True, page_size=10, timeout=3.0)
        self.assertEqual(multipaging.timeout(engine, 30), 9.0)


class CategorySearchTestCase(SearxTestCase):

    def test_is_category_search(self):
        engines = {
            "v": SimpleNamespace(categories=["videos"]),
            "g": SimpleNamespace(categories=["general"]),
        }
        with patch("searx.webadapter.engines", engines):
            self.assertTrue(is_category_search([EngineRef("v", "videos")], "videos"))
            self.assertTrue(is_category_search([EngineRef("v", "none")], "videos"))  # !bang
            self.assertFalse(is_category_search([EngineRef("v", "none"), EngineRef("g", "none")], "videos"))
            self.assertFalse(is_category_search([EngineRef("g", "general")], "videos"))
            self.assertFalse(is_category_search([], "videos"))
