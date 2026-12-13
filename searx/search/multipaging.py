# SPDX-License-Identifier: AGPL-3.0-or-later
"""Multi-paging: stitch several result pages of a single engine together.

Most engines return a fixed number of results per request (e.g. Google Videos
returns 10).  When a video search is sent to *one* engine only (e.g. ``!gov``)
and the user has selected more results per page than the engine delivers, the
next pages of the engine are fetched and merged until the requested number of
results is reached.

The engine's number of results per request is taken from the engine's
``page_size`` attribute, if the engine does not define one, a page size of
:py:obj:`DEFAULT_PAGE_SIZE` is assumed.  Engines that return fewer results per
request than ``page_size`` (they filter their results) can't be stitched
together, they set ``multipaging = False``.

Between the requests a randomized delay is inserted (see ``multipaging`` in
settings.yml).
"""

from __future__ import annotations

import math
import random
import time
import typing as t
from copy import deepcopy

from searx import get_setting
from searx.result_types._base import MainResult

if t.TYPE_CHECKING:
    from searx.enginelib import Engine
    from searx.search.processors.online import OnlineProcessor, OnlineParams
    from searx.result_types import Result, LegacyResult

    ResultItem = Result | LegacyResult

DEFAULT_PAGE_SIZE = 10
"""Assumed number of results per request of engines without ``page_size``."""

MAX_SUB_REQUESTS = 10
"""Upper limit of additional requests sent for one search."""

_NON_MAIN_RESULT_KEYS = ("answer", "suggestion", "correction", "infobox", "engine_data", "number_of_results")


def engine_page_size(engine: "Engine | t.Any") -> int:
    """Number of results the engine returns per request."""
    page_size = getattr(engine, "page_size", None)
    if isinstance(page_size, int) and page_size > 0:
        return page_size
    return DEFAULT_PAGE_SIZE


def is_main_result(result: "ResultItem") -> bool:
    """A *main* result is a result with an URL that is shown in the result list
    (no answer, suggestion, infobox, engine data ..)."""
    if isinstance(result, dict):
        return bool(result.get("url")) and not any(key in result for key in _NON_MAIN_RESULT_KEYS)
    return isinstance(result, MainResult)


def is_engine_data(result: "ResultItem") -> bool:
    return isinstance(result, dict) and "engine_data" in result


def sub_request_delay() -> float:
    """Randomized delay (seconds) to wait before each additional request (0 if
    ``multipaging.speed_limit`` is disabled)."""
    if not get_setting("multipaging.speed_limit", True):
        return 0.0
    min_delay = get_setting("multipaging.min_delay", 500) / 1000.0
    max_delay = get_setting("multipaging.max_delay", 1000) / 1000.0
    if max_delay > min_delay:
        return random.uniform(min_delay, max_delay)
    return min_delay


def max_sub_request_delay() -> float:
    if not get_setting("multipaging.speed_limit", True):
        return 0.0
    return max(get_setting("multipaging.min_delay", 500), get_setting("multipaging.max_delay", 1000)) / 1000.0


def pages_needed(engine: "Engine | t.Any", results_per_page: int) -> int:
    """Number of engine requests needed to collect ``results_per_page`` results."""
    return min(math.ceil(results_per_page / engine_page_size(engine)), MAX_SUB_REQUESTS + 1)


def is_applicable(engine: "Engine | t.Any", results_per_page: int | None) -> bool:
    """Multi-paging is only of use if the engine supports paging and returns
    fewer results per request than the user has requested."""
    return bool(
        results_per_page
        and engine.paging
        and getattr(engine, "multipaging", True)
        and results_per_page > engine_page_size(engine)
    )


def timeout(engine: "Engine | t.Any", results_per_page: int) -> float:
    """Timeout for the engine, when several pages have to be fetched."""
    pages = pages_needed(engine, results_per_page)
    return engine.timeout * pages + max_sub_request_delay() * (pages - 1)


def pre_process_params(processor: "OnlineProcessor", params: "OnlineParams") -> None:
    """Translate the page number of the user (pages of ``results_per_page``
    results) into the page number of the engine (pages of ``page_size``)."""
    results_per_page: int = params["results_per_page"]  # type: ignore
    page_size = engine_page_size(processor.engine)
    first_result = (params["pageno"] - 1) * results_per_page
    params["pageno"] = first_result // page_size + 1


def fetch_multiple_pages(
    processor: "OnlineProcessor",
    query: str,
    params: "OnlineParams",
    initial_results: "t.Sequence[ResultItem]",
) -> "list[ResultItem]":
    """Fetch the next pages of the engine and merge the results until the number
    of results the user has requested (``params["results_per_page"]``) is
    reached."""

    target: int = params["results_per_page"]  # type: ignore
    main_count = sum(1 for r in initial_results if is_main_result(r))
    if main_count == 0 or main_count >= target:
        return _truncate(initial_results, target)

    # results without engine data (engine data is replaced by the one of the
    # last page fetched, it is needed to continue with the next page)
    results = [r for r in initial_results if not is_engine_data(r)]
    engine_data = [r for r in initial_results if is_engine_data(r)]

    sub_params = params
    for _ in range(MAX_SUB_REQUESTS):
        if main_count >= target:
            break

        delay = sub_request_delay()
        if delay:
            processor.logger.debug("multipaging: sleeping %.2fs before fetching the next page", delay)
            time.sleep(delay)

        sub_params = deepcopy(sub_params)
        sub_params["pageno"] += 1
        # engines with token based paging (e.g. youtube_noapi) continue with
        # the token of the last page
        for item in engine_data:
            sub_params["engine_data"][item["key"]] = item["engine_data"]

        try:
            # pylint: disable=protected-access
            page = processor._search_basic(query, sub_params)
        except Exception as e:  # pylint: disable=broad-except
            processor.logger.error("multipaging: request of page %s failed: %s", sub_params["pageno"], e)
            break

        page_results = [r for r in page or [] if is_main_result(r)]
        if not page_results:
            # no more results
            break

        results.extend(page_results)
        main_count += len(page_results)
        engine_data = [r for r in page or [] if is_engine_data(r)] or engine_data

    results.extend(engine_data)
    return _truncate(results, target)


def _truncate(results: "t.Sequence[ResultItem]", limit: int) -> "list[ResultItem]":
    """Keep the first ``limit`` main results and all other results (answers,
    suggestions, engine data ..)."""
    truncated: "list[ResultItem]" = []
    count = 0
    for result in results:
        if is_main_result(result):
            if count >= limit:
                continue
            count += 1
        truncated.append(result)
    return truncated
