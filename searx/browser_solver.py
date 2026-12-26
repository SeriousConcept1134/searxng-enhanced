# SPDX-License-Identifier: AGPL-3.0-or-later
"""Pass JavaScript challenges of origin engines with a real browser.

Some sites answer requests that do not come from a real browser with a
JavaScript challenge (Cloudflare's *Just a moment ...*, Fastly's *Client
Challenge*, Google's *enablejs* page ..).  A browser solver service such as
FlareSolverr_ loads the page in a browser, which executes the challenge, and
returns the HTML and the cookies of the page.

The solver is enabled in ``settings.yml`` by the URL of its API:

.. code:: yaml

   outgoing:
     browser_solver:
       url: http://flaresolverr:8191/v1
       timeout: 60
       db_url: /var/cache/searxng/browser_solver.db

The cookies of the browser are stored in the SQLite database ``db_url``.  If
unset, the database is created in the temporary directory (in a container it is
lost when the container is recreated).

An engine uses the solver if ``browser_solver`` is set in its settings:

``clearance``
  The engine sends its requests as usual, with the cookies and the User-Agent
  of the browser's last visit.  If the response is a challenge, the page is
  loaded by the browser, the cookies are renewed and the browser's page is
  used as response.

``render``
  Each page is loaded by the browser (sites where the cookies of the browser
  can not be reused).  The browser of the engine stays open (a session of the
  solver): a challenge is passed by the first visit, the next visits load the
  page without waiting.  ``browser_solver_session: false`` in the settings of
  the engine starts a new browser for each page instead.

``browser_solver_wait`` (seconds) lets the browser wait after loading the page,
for challenges that reload the page when they are passed.  In a session the
browser only waits if it has to pass the challenge: on the first visit, and
(first with a shorter wait) if the challenge is shown again.

Only HTTP GET requests can be sent through the browser.  The browser uses the
same proxy as the engine.  If no solver URL is configured, ``browser_solver``
in the engine settings has no effect.

.. _FlareSolverr: https://github.com/FlareSolverr/FlareSolverr
"""

from __future__ import annotations

import json
import re
import threading
import time
import typing as t
import urllib.error
import urllib.request

from searx import get_setting, logger
from searx.cache import ExpireCacheCfg, ExpireCacheSQLite
from searx.exceptions import SearxEngineAPIException, SearxEngineCaptchaException
from searx.extended_types import SXNG_Response

if t.TYPE_CHECKING:
    from searx.enginelib import Engine
    from searx.search.processors.online import OnlineParams

logger = logger.getChild("browser_solver")

MODES = ("clearance", "render")
"""Values of the engine setting ``browser_solver``."""

CLEARANCE_EXPIRE = 60 * 60 * 24
"""Seconds the cookies of the browser are kept.  The origin decides when the
cookies are no longer valid: they are renewed when the origin answers with a
challenge again."""

CHALLENGE_TITLES = (
    "<title>Just a moment...</title>",  # Cloudflare
    "<title>Client Challenge</title>",  # Fastly
)

BROWSER_CHALLENGE_MARKERS = (
    *CHALLENGE_TITLES,
    'id="anubis_challenge"',  # Anubis proof of work (Startpage)
)
"""A page of the browser that contains one of these strings is a challenge the
browser has not passed yet."""

SESSION_MAX_AGE = 60 * 30
"""Seconds a browser session is used, then a new browser is started."""

SESSION_CHALLENGE_WAIT = 2
"""Seconds the browser of a session waits when the origin shows the challenge
again (measured with Startpage: 4.6 sec per search on average, 6.2 sec with
``browser_solver_wait: 4``)."""

_sessions: dict[str, float] = {}
"""Start time of the browser sessions this process has opened (key: session
ID).  The calls for one engine are serialized by the engine's lock."""

_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()

_CACHE: ExpireCacheSQLite | None = None
_CACHE_LOCK = threading.Lock()


def solver_url() -> str:
    return get_setting("outgoing.browser_solver.url", "") or ""


def engine_mode(engine: "Engine | t.Any") -> str:
    """The browser solver mode of the engine, empty if the engine does not use
    the solver or no solver is configured."""
    mode = getattr(engine, "browser_solver", "") or ""
    if not mode or not solver_url():
        return ""
    if mode not in MODES:
        logger.error("%s: invalid browser_solver %r (valid: %s)", engine.name, mode, ", ".join(MODES))
        return ""
    return mode


def engine_proxy(engine_name: str) -> str | None:
    """The proxy URL of the engine's network (the browser has to use the same
    route as the engine, the cookies of a passed challenge are bound to the IP).
    Chrome resolves host names through SOCKS5 proxies, ``socks5h://`` is passed
    as ``socks5://``."""
    from searx.network import get_network  # pylint: disable=import-outside-toplevel

    network = get_network(engine_name)
    proxies = dict(network.iter_proxies()) if network else {}
    for pattern in ("https://", "all://", "http://"):
        if proxies.get(pattern):
            proxy = proxies[pattern][0]
            if proxy.startswith("socks5h://"):
                proxy = "socks5://" + proxy[len("socks5h://") :]
            return proxy
    return None


def is_challenge(resp: SXNG_Response) -> bool:
    """``True`` if the response is a JavaScript challenge instead of the
    requested page."""
    if resp.status_code == 429 or "/sorry/" in str(resp.url):
        # Google: too many requests / CAPTCHA page
        return True
    text = resp.text
    if any(title in text for title in CHALLENGE_TITLES):
        return True
    # Google's JavaScript check: the result pages also contain this link (in a
    # <noscript> element), but they contain results (<h3>).
    return "/httpservice/retry/enablejs" in text and "<h3" not in text


def _lock(engine_name: str) -> threading.Lock:
    with _locks_guard:
        return _locks.setdefault(engine_name, threading.Lock())


def _cache() -> ExpireCacheSQLite:
    """Cache of the browser's cookies and User-Agent, the key is the name of
    the engine."""
    global _CACHE  # pylint: disable=global-statement
    with _CACHE_LOCK:
        if _CACHE is None:
            cache = ExpireCacheSQLite.build_cache(
                ExpireCacheCfg(
                    name="BROWSER_SOLVER",
                    db_url=get_setting("outgoing.browser_solver.db_url", "") or "",
                    MAX_VALUE_LEN=1024 * 100,
                    MAXHOLD_TIME=CLEARANCE_EXPIRE,
                )
            )
            # the first access creates the tables, other threads must wait for it
            cache.DB  # pylint: disable=pointless-statement
            _CACHE = cache
        return _CACHE


def apply_clearance(engine_name: str, params: "OnlineParams") -> None:
    """Send the request with the User-Agent and the cookies of the browser's
    last visit (if any)."""
    clearance: dict[str, t.Any] | None = _cache().get(engine_name)
    if not clearance:
        return
    params["headers"]["User-Agent"] = clearance["user_agent"]
    params["cookies"].update(clearance["cookies"])


def solve(engine: "Engine | t.Any", url: str) -> dict[str, t.Any]:
    """Load ``url`` in the browser (through the engine's proxy) and return the
    solution (FlareSolverr API: ``url``, ``status``, ``cookies``,
    ``userAgent``, ``response``)."""
    timeout = int(get_setting("outgoing.browser_solver.timeout", 60))
    wait = int(getattr(engine, "browser_solver_wait", 0) or 0)
    start = time.time()
    data: dict[str, t.Any] | None = None

    if engine_mode(engine) == "render" and getattr(engine, "browser_solver_session", True):
        try:
            data = _solve_in_session(engine, url, timeout, wait)
        except SearxEngineAPIException as e:
            logger.warning("%s: browser session failed (%s), a new browser is used", engine.name, e)
        if data is None or data.get("status") != "ok" or not data.get("solution"):
            _close_session(engine.name)
            data = None

    if data is None:
        body: dict[str, t.Any] = {"cmd": "request.get", "url": url, "maxTimeout": timeout * 1000}
        proxy = engine_proxy(engine.name)
        if proxy:
            body["proxy"] = {"url": proxy}
        if wait:
            body["waitInSeconds"] = wait
        data = _api(body, timeout + wait + 10)

    logger.debug("%s: browser loaded %s in %.1fs: %s", engine.name, url, time.time() - start, data.get("message"))
    if data.get("status") != "ok" or not data.get("solution"):
        raise SearxEngineCaptchaException(message=f"browser solver: {data.get('message', 'failed')}")
    return data["solution"]


def _api(body: dict[str, t.Any], timeout: float) -> dict[str, t.Any]:
    """Send a command to the API of the solver."""
    req = urllib.request.Request(
        solver_url(), data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as e:
        # FlareSolverr answers a failed command with HTTP 500
        e.close()
        raise SearxEngineAPIException(f"browser solver: {e}") from e
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        raise SearxEngineAPIException(f"browser solver: {e}") from e


def _session_id(engine_name: str) -> str:
    return "sxng-" + re.sub(r"[^a-z0-9]+", "-", engine_name.lower()).strip("-")


def _close_session(engine_name: str) -> None:
    session = _session_id(engine_name)
    _sessions.pop(session, None)
    try:
        _api({"cmd": "sessions.destroy", "session": session}, 30)
    except SearxEngineAPIException:
        pass  # the session does not exist


def _open_session(engine: "Engine | t.Any") -> tuple[str, bool]:
    """Open the browser session of the engine, returns the session ID and
    ``True`` if a new browser was started.

    The proxy of a session is set when the session is created.  A request to a
    session that does not exist lets FlareSolverr create one *without* a proxy:
    the session is always created here, before it is used."""
    session = _session_id(engine.name)
    started = _sessions.get(session)
    if started is None or time.time() - started > SESSION_MAX_AGE:
        # a session of a former process (its age and proxy are unknown) or a
        # browser that is open for a long time: start a new browser
        _close_session(engine.name)

    body: dict[str, t.Any] = {"cmd": "sessions.create", "session": session}
    proxy = engine_proxy(engine.name)
    if proxy:
        body["proxy"] = {"url": proxy}
    data = _api(body, 60)
    if data.get("status") != "ok":
        raise SearxEngineAPIException(f"browser solver: {data.get('message', 'no session')}")

    fresh = "already exists" not in (data.get("message") or "").lower()
    if fresh or session not in _sessions:
        _sessions[session] = time.time()
    return session, fresh


def _is_browser_challenge(data: dict[str, t.Any]) -> bool:
    solution: dict[str, t.Any] = data.get("solution") or {}
    html: str = solution.get("response") or ""
    return any(marker in html for marker in BROWSER_CHALLENGE_MARKERS)


def _solve_in_session(engine: "Engine | t.Any", url: str, timeout: int, wait: int) -> dict[str, t.Any]:
    """Load ``url`` in the browser session of the engine.  A browser that has
    passed the challenge of the origin loads the page without waiting, the
    browser waits (``browser_solver_wait``) if it has to pass the challenge."""
    session, fresh = _open_session(engine)
    body: dict[str, t.Any] = {"cmd": "request.get", "url": url, "maxTimeout": timeout * 1000, "session": session}

    def load(seconds: int) -> dict[str, t.Any]:
        if seconds:
            return _api({**body, "waitInSeconds": seconds}, timeout + seconds + 10)
        return _api(body, timeout + 10)

    if fresh:
        return load(wait)

    data = load(0)
    # The origin shows the challenge again: an open browser passes it faster
    # than a new one, the page is loaded with a short wait first and with the
    # wait of the engine if this was not enough.
    for seconds in (min(wait, SESSION_CHALLENGE_WAIT), wait):
        if not seconds or data.get("status") != "ok" or not _is_browser_challenge(data):
            break
        logger.debug("%s: the origin shows the challenge again, the browser waits %ss", engine.name, seconds)
        data = load(seconds)
    return data


def render(engine: "Engine | t.Any", params: "OnlineParams") -> SXNG_Response:
    """Load the page of the request in the browser and return it as response.
    The cookies and the User-Agent of the browser are kept for the engine's
    next requests (:py:obj:`apply_clearance`)."""
    url = params["url"]
    if params["method"] != "GET" or not url:
        raise SearxEngineAPIException(f"browser solver: HTTP {params['method']} {url} is not supported")

    # one browser visit at a time per engine: concurrent searches that hit a
    # challenge wait for the cookies of the first visit
    with _lock(engine.name):
        solution = solve(engine, url)

    _cache().set(
        engine.name,
        {
            "user_agent": solution.get("userAgent", ""),
            "cookies": {c["name"]: c["value"] for c in solution.get("cookies", [])},
        },
        expire=CLEARANCE_EXPIRE,
    )
    # further requests of the engine for this search (e.g. in the response
    # function) are sent with the browser's identity
    apply_clearance(engine.name, params)

    resp = SXNG_Response()
    resp.url = solution.get("url") or url
    resp.status_code = int(solution.get("status") or 200)
    resp.ok = resp.status_code < 400
    resp.content = (solution.get("response") or "").encode("utf-8")
    resp.encoding = "utf-8"
    if is_challenge(resp):
        raise SearxEngineCaptchaException(message="browser solver: the challenge was not passed")
    return resp
