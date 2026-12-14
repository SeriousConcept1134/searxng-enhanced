# SPDX-License-Identifier: AGPL-3.0-or-later
"""Adult videos: one engine for the videos of several adult sites (Eporner,
Pornhub, RedTube, XVideos and xHamster).  The sites are searched in parallel,
their results are interleaved.  xHamster has no embedded player (it answers its
embed URLs with HTTP 410), its results only link to the site.

Pornhub and RedTube are read from their search pages: the thumbnails of their
APIs are often unusable (a placeholder or a CDN URL that is refused).  The CDNs
of Pornhub and RedTube deliver some thumbnails only with the site as
``Referer``, the image proxy sends it (``image_referers``).

Each site contributes its share of the results the user has selected per page
(e.g. 2 of 10 with 5 sites), the page shows all of them.  The position in the
results of each site where the next page starts is remembered (cache), so the
pages continue without gaps, also across the pages of the sites.

The engine is meant to be used on demand (``!av`` or ``!avideos``): it is
disabled in the default settings, so it is not part of the searches of a
category.  If safe search is on, it does not search.

.. code:: yaml

  - name: adult videos
    engine: adult_videos
    shortcut: av
    shortcut_aliases: [avideos]
    categories: [videos]
    disabled: true
    # the sites to search, the results are interleaved in this order
    sources: [eporner, pornhub, redtube, xvideos, xhamster]
"""

import datetime
import itertools
import json
import re
import typing as t
from urllib.parse import quote, urlencode, urljoin

from lxml import html

from searx.enginelib import EngineCache
from searx.network import Request, multi_requests
from searx.result_types import EngineResults, Video
from searx.utils import eval_xpath_getindex, eval_xpath_list, extract_text, humanize_number, parse_duration_string

if t.TYPE_CHECKING:
    from searx.extended_types import SXNG_Response
    from searx.search.processors import OnlineParams

about = {
    "website": None,
    "use_official_api": False,
    "require_api_key": False,
    "results": "JSON, HTML",
}

categories = ["videos"]
paging = True
safesearch = True
multipaging = False
"""The pages of several sites are merged, they can't be stitched together."""

sources: list[str] = ["eporner", "pornhub", "redtube", "xvideos", "xhamster"]
"""The sites to search, their results are interleaved in this order."""

image_referers = {"phncdn.com": "https://www.pornhub.com/", "rdtcdn.com": "https://www.redtube.com/"}
"""The CDN77 hosts of Pornhub and RedTube deliver the thumbnails only with the
site as ``Referer``."""


class Source(t.NamedTuple):
    """A site and how its results are requested and read."""

    url: t.Callable[[str, int], str]
    """URL of the page ``pageno`` of the results of ``query``."""
    parse: t.Callable[[str], list[Video]]
    """Videos of the response."""
    page_size: int
    """Usual number of results of a page of the site."""


class Cursor(t.NamedTuple):
    """Position of the first result of a page of the engine in the results of
    a site."""

    page: int
    offset: int


CACHE: EngineCache


def _date(value: str | None) -> datetime.datetime | None:
    try:
        return datetime.datetime.strptime(value or "", "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None


def _views(value: t.Any) -> str:
    return humanize_number(value) if isinstance(value, int) and value > 0 else ""


def _eporner_url(query: str, pageno: int) -> str:
    args = {
        "query": query,
        "per_page": 30,
        "page": pageno,
        "thumbsize": "big",
        "order": "most-popular",
        "format": "json",
    }
    return "https://www.eporner.com/api/v2/video/search/?" + urlencode(args)


def _eporner(text: str) -> list[Video]:
    return [
        Video(
            url=video["url"],
            title=video.get("title", ""),
            thumbnail=(video.get("default_thumb") or {}).get("src", ""),
            length=datetime.timedelta(seconds=video["length_sec"]) if video.get("length_sec") else None,
            views=_views(video.get("views")),
            publishedDate=_date(video.get("added")),
            iframe_src=video.get("embed", ""),
        )
        for video in json.loads(text).get("videos", [])
    ]


def _pornhub_url(query: str, pageno: int) -> str:
    return "https://www.pornhub.com/video/search?" + urlencode({"search": query, "page": pageno})


def _pornhub(text: str) -> list[Video]:
    videos: list[Video] = []
    for item in eval_xpath_list(html.fromstring(text), '//ul[@id="videoSearchResult"]/li[@data-video-vkey]'):
        key = item.get("data-video-vkey")
        link = eval_xpath_getindex(item, ".//a[@href and @title]", 0, default=None)
        if link is None:
            continue
        videos.append(
            Video(
                url=f"https://www.pornhub.com/view_video.php?viewkey={key}",
                title=link.get("title", ""),
                thumbnail=eval_xpath_getindex(item, ".//img/@data-mediumthumb", 0, default=""),
                length=parse_duration_string(
                    extract_text(eval_xpath_getindex(item, './/var[contains(@class, "duration")]', 0, default=None))
                    or ""
                ),
                views=extract_text(eval_xpath_getindex(item, './/span[contains(@class, "views")]/var', 0, default=None))
                or "",
                iframe_src=f"https://www.pornhub.com/embed/{key}",
            )
        )
    return videos


def _redtube_url(query: str, pageno: int) -> str:
    return "https://www.redtube.com/?" + urlencode({"search": query, "page": pageno})


def _redtube(text: str) -> list[Video]:
    videos: list[Video] = []
    for item in eval_xpath_list(html.fromstring(text), '//*[@id="videolist_results_container"]//li[@data-video-id]'):
        video_id = item.get("data-video-id")
        title = eval_xpath_getindex(item, './/a[contains(@class, "video-title-text")]', 0, default=None)
        if title is None:
            continue
        image = eval_xpath_getindex(item, './/img[contains(@class, "js_thumbImageTag")]', 0, default=None)
        videos.append(
            Video(
                url=f"https://www.redtube.com/{video_id}",
                title=title.get("title") or extract_text(title) or "",
                thumbnail=(image.get("data-src") or image.get("data-o_thumb", "")) if image is not None else "",
                length=parse_duration_string(
                    extract_text(
                        eval_xpath_getindex(item, './/span[contains(@class, "tm_video_duration")]', 0, default=None)
                    )
                    or ""
                ),
                views=extract_text(
                    eval_xpath_getindex(item, './/span[contains(@class, "info-views")]', 0, default=None)
                )
                or "",
                iframe_src=f"https://embed.redtube.com/?id={video_id}",
            )
        )
    return videos


def _xvideos_url(query: str, pageno: int) -> str:
    return "https://www.xvideos.com/?" + urlencode({"k": query, "p": pageno - 1})


def _xvideos_length(text: str) -> datetime.timedelta | None:
    """Durations like ``6 min``, ``1 h 5 min`` or ``45 sec``."""
    parts = {unit: int(value) for value, unit in re.findall(r"(\d+)\s*(h|min|sec)", text)}
    if not parts:
        return None
    return datetime.timedelta(hours=parts.get("h", 0), minutes=parts.get("min", 0), seconds=parts.get("sec", 0))


def _xvideos(text: str) -> list[Video]:
    videos: list[Video] = []
    for block in eval_xpath_list(html.fromstring(text), '//div[contains(@class, "thumb-block") and @data-id]'):
        link = eval_xpath_getindex(block, './/p[contains(@class, "title")]/a', 0, default=None)
        if link is None:
            continue
        # the player is addressed by the code in the URL (/video.<code>/title)
        code = re.search(r"/video\.([^/]+)/", link.get("href", ""))
        videos.append(
            Video(
                url=urljoin("https://www.xvideos.com/", link.get("href", "")),
                title=link.get("title") or extract_text(link) or "",
                thumbnail=eval_xpath_getindex(block, ".//img/@data-src", 0, default=""),
                length=_xvideos_length(
                    extract_text(eval_xpath_getindex(block, './/span[contains(@class, "duration")]', 0, default=None))
                    or ""
                ),
                iframe_src=f"https://www.xvideos.com/embedframe/{code.group(1)}" if code else "",
            )
        )
    return videos


def _xhamster_url(query: str, pageno: int) -> str:
    return f"https://xhamster.com/search/{quote(query)}?" + urlencode({"page": pageno})


def _xhamster(text: str) -> list[Video]:
    initials = re.search(r"window\.initials\s*=\s*(\{.*?\});\s*</script>", text, re.S)
    if not initials:
        return []
    return [
        Video(
            url=video["pageURL"],
            title=video.get("title", ""),
            thumbnail=video.get("thumbURL") or video.get("imageURL", ""),
            length=datetime.timedelta(seconds=video["duration"]) if video.get("duration") else None,
            views=_views(video.get("views")),
            publishedDate=(
                datetime.datetime.fromtimestamp(video["created"], tz=datetime.timezone.utc)
                if video.get("created")
                else None
            ),
        )
        for video in json.loads(initials.group(1)).get("searchResult", {}).get("videoThumbProps", [])
    ]


SOURCES: dict[str, Source] = {
    "eporner": Source(_eporner_url, _eporner, 30),
    "pornhub": Source(_pornhub_url, _pornhub, 32),
    "redtube": Source(_redtube_url, _redtube, 32),
    "xvideos": Source(_xvideos_url, _xvideos, 27),
    "xhamster": Source(_xhamster_url, _xhamster, 46),
}


def setup(engine_settings: dict[str, t.Any]) -> bool:
    global CACHE  # pylint: disable=global-statement

    unknown = set(sources) - set(SOURCES)
    if unknown:
        logger.error("unknown sources: %s", ", ".join(sorted(unknown)))
        return False
    CACHE = EngineCache(engine_settings["name"])
    return True


def _shares(results_on_page: int | None) -> dict[str, int | None]:
    """Number of results each site contributes to a page, together the number
    of results the user has selected per page (``None``: a whole page)."""
    if not results_on_page:
        return {name: None for name in sources}
    base, extra = divmod(results_on_page, len(sources))
    return {name: base + (i < extra) for i, name in enumerate(sources)}


def _cursors_key(query: str, pageno: int, shares: dict[str, int | None]) -> str:
    # a keyed hash, the query is not stored in plain text
    return CACHE.secret_hash(
        f"cursors|{query}|{pageno}|" + ",".join(f"{name}:{share}" for name, share in shares.items())
    )


def _cursors(query: str, pageno: int, shares: dict[str, int | None]) -> dict[str, Cursor]:
    """Where the page starts in the results of each site: remembered by the
    previous page, else computed from the usual size of the pages of the site."""
    remembered: dict[str, list[int]] = CACHE.get(_cursors_key(query, pageno, shares)) or {}
    cursors: dict[str, Cursor] = {}
    for name, share in shares.items():
        if name in remembered:
            cursors[name] = Cursor(*remembered[name])
            continue
        page_size = SOURCES[name].page_size
        start = (pageno - 1) * (share or page_size)
        cursors[name] = Cursor(start // page_size + 1, start % page_size)
    return cursors


def _parse(name: str, page: "SXNG_Response | Exception") -> list[Video] | None:
    if isinstance(page, Exception):
        logger.warning("%s: %s", name, page)
        return None
    if page.status_code != 200:
        logger.warning("%s: HTTP %s", name, page.status_code)
        return None
    try:
        return SOURCES[name].parse(page.text)
    except (ValueError, KeyError, TypeError) as e:
        logger.warning("%s: unexpected response (%s)", name, e)
        return None


def _fetch(query: str, pages: dict[str, int]) -> dict[str, list[Video]]:
    """Request the ``pages`` (site: page) in parallel."""
    names = list(pages)
    responses = multi_requests([Request.get(SOURCES[name].url(query, pages[name])) for name in names])
    return {name: videos for name, page in zip(names, responses) if (videos := _parse(name, page)) is not None}


def request(query: str, params: "OnlineParams") -> None:
    if params["safesearch"] or not sources:
        params["url"] = None
        return
    # the first site is the request of the engine, the others are requested in
    # parallel when its response has arrived (response)
    cursors = _cursors(query, params["pageno"], _shares(params["results_on_page"]))
    params["url"] = SOURCES[sources[0]].url(query, cursors[sources[0]].page)
    params["raise_for_httperror"] = False


def response(resp: "SXNG_Response") -> EngineResults:
    params = resp.search_params
    query, pageno = params["query"], params["pageno"]
    shares = _shares(params["results_on_page"])
    cursors = _cursors(query, pageno, shares)

    pages: dict[str, list[Video]] = {}
    if (videos := _parse(sources[0], resp)) is not None:
        pages[sources[0]] = videos
    pages.update(_fetch(query, {name: cursors[name].page for name in sources[1:]}))

    # the share of a site that does not fit on its page continues on its next page
    more = {
        name: cursors[name].page + 1
        for name, videos in pages.items()
        if shares[name] and videos and len(videos) - cursors[name].offset < (shares[name] or 0)
    }
    following = _fetch(query, more) if more else {}

    per_source: list[list[Video]] = []
    next_cursors: dict[str, list[int]] = {}
    for name in sources:
        cursor, share = cursors[name], shares[name]
        if name not in pages:
            # the site has failed, the next page starts at the same position
            next_cursors[name] = list(cursor)
            continue
        on_page = pages[name][cursor.offset :]
        videos = (on_page + following.get(name, []))[:share] if share else on_page
        per_source.append(videos)
        if len(videos) < len(on_page):
            next_cursors[name] = [cursor.page, cursor.offset + len(videos)]
        else:
            next_cursors[name] = [cursor.page + 1, len(videos) - len(on_page)]
    CACHE.set(_cursors_key(query, pageno + 1, shares), next_cursors, expire=3600)

    results = EngineResults()
    for videos in itertools.zip_longest(*per_source):
        for video in videos:
            if video is not None:
                results.add(video)
    return results
