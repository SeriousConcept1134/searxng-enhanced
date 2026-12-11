# SPDX-License-Identifier: AGPL-3.0-or-later
"""
DuckDuckGo Extra (images, videos, news)
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
"""

import typing as t

from datetime import datetime
from urllib.parse import urlencode

from searx.result_types import EngineResults, MainResult, Image, Video
from searx.utils import eval_xpath_getindex, html_to_text
from searx.network import post  # see https://github.com/searxng/searxng/issues/762

from searx.engines.duckduckgo import fetch_traits  # pylint: disable=unused-import
from searx.engines.duckduckgo import ddg_url, get_ddg_lang, get_vqd, set_vqd

if t.TYPE_CHECKING:
    from searx.extended_types import SXNG_Response
    from searx.search.processors import OnlineParams

# about
about = {
    "website": "https://duckduckgo.com/",
    "wikidata_id": "Q12805",
    "use_official_api": False,
    "require_api_key": False,
    "results": "JSON (site requires js to get images)",
}
language_support = True

# engine dependent config
categories = []
ddg_category = ""
"""The category must be any of ``images``, ``videos`` and ``news``
"""
paging = True
safesearch = True

safesearch_cookies = {0: "-2", 1: None, 2: "1"}
safesearch_args = {0: "1", 1: None, 2: "1"}

search_path_map = {"images": "i", "videos": "v", "news": "news"}

send_accept_language_header = False


def setup(engine_settings: dict[str, t.Any]) -> bool | None:

    if engine_settings["ddg_category"] not in ["images", "videos", "news"]:
        raise ValueError(f"Unsupported DuckDuckGo category: {engine_settings['ddg_category']}")


def fetch_vqd(
    query: str,
    params: "OnlineParams",
):
    """Get the ``vqd`` value of the query from DDG-html (no-JS), the same way
    the :py:obj:`duckduckgo <searx.engines.duckduckgo>` engine does (the
    JS-page duckduckgo.com answers bot-like requests with HTTP 202)."""

    logger.debug("fetch_vqd: request value from %s", ddg_url)
    resp = post(
        url=ddg_url,
        data={"q": query, "b": ""},
        headers={
            **params["headers"],
            "Referer": ddg_url,
            "Content-Type": "application/x-www-form-urlencoded",
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "same-origin",
            "Sec-Fetch-User": "?1",
        },
        impersonate=params["impersonate"],
        timeout=2,
    )

    value = ""
    if resp.status_code == 200:
        value = eval_xpath_getindex(resp.html(), '//input[@name="vqd"]/@value', 0, default="")
    if not value:
        logger.error("vqd: no value in the response from %s (HTTP %s)", ddg_url, resp.status_code)
        return ""

    logger.debug("vqd value from %s: '%s'", ddg_url, value)
    set_vqd(query=query, value=value, params=params)
    return value


def request(query: str, params: "OnlineParams") -> None:

    if len(query) >= 500:
        # DDG does not accept queries with more than 499 chars
        params["url"] = None
        return

    # HTTP headers
    # ============

    params["impersonate"] = "firefox"
    headers = params["headers"]
    vqd = get_vqd(query=query, params=params) or fetch_vqd(query=query, params=params)

    headers["Accept"] = "*/*"
    headers["Referer"] = "https://duckduckgo.com/"
    headers["Host"] = "duckduckgo.com"
    # headers["X-Requested-With"] = "XMLHttpRequest"

    # DDG XHTMLRequest
    # ================

    eng_region: str = traits.get_region(
        params["searxng_locale"],
        traits.all_locale,
    )  # pyright: ignore[reportAssignmentType]

    eng_lang: str = get_ddg_lang(traits, params["searxng_locale"]) or "wt-wt"

    args: dict[str, str | int] = {
        "o": "json",
        "q": query,
        "u": "bing",
        "l": eng_region,
        "bpia": "1",
        "vqd": vqd,
        "a": "h_",
    }

    params["cookies"]["ad"] = eng_lang  # zh_CN
    params["cookies"]["ah"] = eng_region  # "us-en,de-de"
    params["cookies"]["l"] = eng_region  # "hk-tzh"

    args["ct"] = "EN"
    if params["searxng_locale"] != "all":
        args["ct"] = params["searxng_locale"].split("-")[0].upper()

    if params["pageno"] > 1:
        args["s"] = (params["pageno"] - 1) * 100

    safe_search = safesearch_cookies.get(params["safesearch"])
    if safe_search is not None:
        params["cookies"]["p"] = safe_search  # "-2", "1"
        args["p"] = safe_search

    params["url"] = f"https://duckduckgo.com/{search_path_map[ddg_category]}.js?{urlencode(args)}"

    logger.debug("param headers: %s", params["headers"])
    logger.debug("param data: %s", params["data"])
    logger.debug("param cookies: %s", params["cookies"])


def _image_result(result):
    return Image(
        url=result['url'],
        title=result['title'],
        content='',
        thumbnail_src=result['thumbnail'],
        img_src=result['image'],
        resolution='%s x %s' % (result['width'], result['height']),
        source=result['source'],
    )


def _video_result(result):
    return Video(
        url=result['content'],
        title=result['title'],
        content=result['description'],
        thumbnail=result['images'].get('small') or result['images'].get('medium'),
        length=result['duration'],
        metadata=result.get('uploader'),
    )


def _news_result(result):
    return MainResult(
        url=result['url'],
        title=result['title'],
        content=html_to_text(result['excerpt']),
        publishedDate=datetime.fromtimestamp(result['date']),
    )


def response(resp: "SXNG_Response") -> EngineResults:
    res = EngineResults()
    res_json = resp.json()

    for result in res_json['results']:
        if ddg_category == 'images':
            res.add(_image_result(result))
        elif ddg_category == 'videos':
            res.add(_video_result(result))
        elif ddg_category == 'news':
            res.add(_news_result(result))
        else:
            raise ValueError(f"Invalid duckduckgo category: {ddg_category}")

    return res
