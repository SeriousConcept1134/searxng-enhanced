# SPDX-License-Identifier: AGPL-3.0-or-later
"""Continuous paging of the video and image searches.

A page of a video or image search shows the number of results the user has
selected (``results_per_page``).  The results of all engines for one page of
the engines (a *batch*) are usually more: instead of dropping the rest, the
pages of the user are cut out of the batches one after the other, and the
engines are asked for their next page only when the results of the batches are
used up.

The batches of a search are kept in the cache for an hour (the key is a keyed
hash of the query and of the search options, the query is not stored in plain
text), the next pages are shown from the cache without asking the engines.
Only the HTML pages are paged like this, the other formats (JSON ..) return the
results of a page of the engines.
"""

import copy
import json
import pickle
import typing as t

from searx import logger

from searx.enginelib import EngineCache
from searx.results import ResultContainer, Timing
from searx.search import SearchWithPlugins

if t.TYPE_CHECKING:
    from searx.extended_types import SXNG_Request
    from searx.result_types import LegacyResult, MainResult
    from searx.search.models import SearchQuery

    ResultItem = MainResult | LegacyResult

CACHE_EXPIRE = 3600
"""Seconds the batches of a search are kept."""

MAX_BATCHES = 5
"""Upper limit of the searches (pages of the engines) for one page of the user,
e.g. if the user jumps to a page far ahead."""

_cache: EngineCache | None = None


class Page(t.NamedTuple):
    """A page of the user."""

    results: "list[ResultItem]"
    container: ResultContainer
    """Answers, suggestions, timings .. of the last search of the engines; only
    the timings if the page is shown from the cache."""
    search_query: "SearchQuery"
    """The query of the last search (the plugins may change it, e.g. the
    language)."""


class _State(t.TypedDict):
    batches: "list[list[ResultItem]]"
    timings: list[list[Timing]]
    engine_data: dict[str, dict[str, str]]
    """Engine data of the last batch, for the next page of the engines (token
    based paging)."""
    more: bool
    """The engines have more pages."""


def get_cache() -> EngineCache:
    global _cache  # pylint: disable=global-statement
    if _cache is None:
        _cache = EngineCache("continuous_paging")
    return _cache


def _key(search_query: "SearchQuery", request: "SXNG_Request") -> str:
    options = [
        search_query.query,
        sorted((ref.name, ref.category) for ref in search_query.engineref_list),
        search_query.lang,
        search_query.safesearch,
        search_query.time_range,
        search_query.results_per_page,
        sorted(request.user_plugins),
    ]
    return get_cache().secret_hash(json.dumps(options))


def search_page(search_query: "SearchQuery", request: "SXNG_Request") -> Page:
    """The page ``search_query.pageno`` of ``search_query.results_per_page``
    results."""
    per_page: int = search_query.results_per_page  # type: ignore
    start, end = (search_query.pageno - 1) * per_page, search_query.pageno * per_page

    cache = get_cache()
    key = _key(search_query, request)
    state: _State = cache.get(key) or {"batches": [], "timings": [], "engine_data": {}, "more": True}

    container: ResultContainer | None = None
    searched_query = search_query
    for _ in range(MAX_BATCHES):
        if sum(map(len, state["batches"])) >= end or not state["more"]:
            break

        batch_query = copy.copy(search_query)
        batch_query.pageno = len(state["batches"]) + 1
        batch_query.engine_data = state["engine_data"]
        search = SearchWithPlugins(batch_query, request, request.user_plugins)
        container = search.search()
        searched_query = search.search_query
        if container.redirect_url:
            return Page([], container, searched_query)

        shown = {result.url for batch in state["batches"] for result in batch}
        batch = [result for result in container.get_ordered_results() if result.url not in shown]
        state["batches"].append(batch)
        state["timings"].append(container.get_timings())
        state["engine_data"] = dict(container.engine_data)
        state["more"] = container.paging and bool(batch)
        try:
            cache.set(key, state, expire=CACHE_EXPIRE)
        except (pickle.PicklingError, TypeError, AttributeError) as e:
            logger.warning("continuous paging: results not cached (%s)", e)

    stream = [result for batch in state["batches"] for result in batch]
    if container is None:
        # shown from the cache: the response times of the batch the page starts in
        container = ResultContainer()
        container.timings = _timings_at(state, start)
        container.close()
    container.paging = len(stream) > end or state["more"]
    return Page(stream[start:end], container, searched_query)


def _timings_at(state: _State, index: int) -> list[Timing]:
    for batch, timings in zip(state["batches"], state["timings"]):
        if index < len(batch):
            return timings
        index -= len(batch)
    return state["timings"][-1] if state["timings"] else []
