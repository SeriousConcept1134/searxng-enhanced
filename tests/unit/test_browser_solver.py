# SPDX-License-Identifier: AGPL-3.0-or-later
# pylint: disable=missing-module-docstring,missing-class-docstring,missing-function-docstring,protected-access

import io
import json
import os
import tempfile
import time
import typing as t
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import patch

from searx import browser_solver
from searx.exceptions import SearxEngineCaptchaException
from searx.extended_types import SXNG_Response

from tests import SearxTestCase

if t.TYPE_CHECKING:
    from searx.search.processors.online import OnlineParams

SOLVER = "http://flaresolverr:8191/v1"


def _settings(name, default=None):
    return {"outgoing.browser_solver.url": SOLVER, "outgoing.browser_solver.timeout": 60}.get(name, default)


def _params(params: t.Any) -> "OnlineParams":
    """Request parameters with the fields used by the browser solver."""
    return params


def _resp(text: str, status: int = 200, url: str = "https://example.org/search?q=x") -> SXNG_Response:
    resp = SXNG_Response()
    resp.url = url
    resp.status_code = status
    resp.content = text.encode()
    return resp


class FakeCache:  # pylint: disable=too-few-public-methods
    def __init__(self):
        self.store: dict = {}

    def get(self, key, default=None):
        return self.store.get(key, default)

    def set(self, key, value, expire=None):  # pylint: disable=unused-argument
        self.store[key] = value
        return True


class FakeNetwork:  # pylint: disable=too-few-public-methods
    def __init__(self, proxies):
        self.proxies = proxies

    def iter_proxies(self):
        yield from self.proxies.items()


class TestChallengeDetection(SearxTestCase):

    def test_challenges(self):
        self.assertTrue(browser_solver.is_challenge(_resp("<html><title>Just a moment...</title></html>", 403)))
        self.assertTrue(browser_solver.is_challenge(_resp("<html><title>Client Challenge</title></html>")))
        self.assertTrue(browser_solver.is_challenge(_resp("<html>too many requests</html>", 429)))
        self.assertTrue(browser_solver.is_challenge(_resp("", 200, "https://www.google.com/sorry/index?continue=x")))
        self.assertTrue(browser_solver.is_challenge(_resp('<a href="/httpservice/retry/enablejs?sei=1">')))

    def test_no_challenge(self):
        self.assertFalse(browser_solver.is_challenge(_resp("<html><title>Results</title><h3>a</h3></html>")))
        # Google result pages contain the enablejs link for browsers without JS
        page = '<noscript><a href="/httpservice/retry/enablejs?sei=1"></a></noscript><h3>result</h3>'
        self.assertFalse(browser_solver.is_challenge(_resp(page)))
        self.assertFalse(browser_solver.is_challenge(_resp("not found", 404)))


@patch("searx.browser_solver.get_setting", _settings)
class TestEngineSettings(SearxTestCase):

    def test_engine_mode(self):
        self.assertEqual(browser_solver.engine_mode(SimpleNamespace(name="e", browser_solver="clearance")), "clearance")
        self.assertEqual(browser_solver.engine_mode(SimpleNamespace(name="e", browser_solver="")), "")
        self.assertEqual(browser_solver.engine_mode(SimpleNamespace(name="e", browser_solver="bogus")), "")
        with patch("searx.browser_solver.get_setting", lambda name, default=None: default):
            # no solver configured
            self.assertEqual(browser_solver.engine_mode(SimpleNamespace(name="e", browser_solver="render")), "")

    def test_engine_proxy(self):
        cases = [
            ({}, None),
            ({"all://": ["socks5h://warp:9091"]}, "socks5://warp:9091"),
            ({"http://": ["http://a:1"], "https://": ["http://b:2"]}, "http://b:2"),
        ]
        for proxies, expected in cases:
            with patch("searx.network.get_network", return_value=FakeNetwork(proxies)):
                self.assertEqual(browser_solver.engine_proxy("e"), expected)


@patch("searx.browser_solver.get_setting", _settings)
class TestRender(SearxTestCase):

    def setUp(self):
        super().setUp()
        cache = patch("searx.browser_solver._cache", return_value=FakeCache())
        cache.start()
        self.addCleanup(cache.stop)
        self.engine = SimpleNamespace(name="eng", browser_solver="clearance", browser_solver_wait=10)
        self.params = _params({"method": "GET", "url": "https://example.org/search?q=x", "headers": {}, "cookies": {}})

    def _solver_reply(self, response: str, status: str = "ok"):
        solution = {
            "url": "https://example.org/search?q=x",
            "status": 200,
            "cookies": [{"name": "cf_clearance", "value": "abc"}],
            "userAgent": "Mozilla/5.0 Chrome",
            "response": response,
        }
        return io.BytesIO(json.dumps({"status": status, "message": "Challenge solved!", "solution": solution}).encode())

    def test_render_and_clearance(self):
        with (
            patch("searx.network.get_network", return_value=FakeNetwork({"all://": ["socks5h://warp:9091"]})),
            patch("urllib.request.urlopen", return_value=self._solver_reply("<h3>result</h3>")) as urlopen,
        ):
            resp = browser_solver.render(self.engine, self.params)

        self.assertEqual(resp.text, "<h3>result</h3>")
        self.assertEqual(resp.status_code, 200)
        # further requests of this search use the browser's identity
        self.assertEqual(self.params["headers"]["User-Agent"], "Mozilla/5.0 Chrome")
        body = json.loads(urlopen.call_args.args[0].data)
        self.assertEqual(body["proxy"], {"url": "socks5://warp:9091"})
        self.assertEqual(body["waitInSeconds"], 10)

        # the next request of the engine is sent with the browser's identity
        params = _params({"headers": {"User-Agent": "SearXNG"}, "cookies": {"a": "b"}})
        browser_solver.apply_clearance("eng", params)
        self.assertEqual(params["headers"]["User-Agent"], "Mozilla/5.0 Chrome")
        self.assertEqual(params["cookies"], {"a": "b", "cf_clearance": "abc"})

    def test_challenge_not_passed(self):
        with (
            patch("searx.network.get_network", return_value=FakeNetwork({})),
            patch("urllib.request.urlopen", return_value=self._solver_reply("<title>Client Challenge</title>")),
        ):
            with self.assertRaises(SearxEngineCaptchaException):
                browser_solver.render(self.engine, self.params)

    def test_solver_error(self):
        with (
            patch("searx.network.get_network", return_value=FakeNetwork({})),
            patch("urllib.request.urlopen", return_value=self._solver_reply("", status="error")),
        ):
            with self.assertRaises(SearxEngineCaptchaException):
                browser_solver.render(self.engine, self.params)


RESULT = "<h3>result</h3>"
CHALLENGE = '<script id="anubis_challenge" type="application/json">{}</script>'


@patch("searx.browser_solver.get_setting", _settings)
class TestSession(SearxTestCase):
    """The browser of an engine in the ``render`` mode stays open (a session
    of the solver)."""

    def setUp(self):
        super().setUp()
        for patcher in (
            patch("searx.browser_solver._cache", return_value=FakeCache()),
            patch("searx.network.get_network", return_value=FakeNetwork({"all://": ["http://vpn:8888"]})),
            patch("urllib.request.urlopen", side_effect=self._solver),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        browser_solver._sessions.clear()
        self.addCleanup(browser_solver._sessions.clear)

        self.engine = SimpleNamespace(name="start page", browser_solver="render", browser_solver_wait=4)
        self.session = "sxng-start-page"
        # commands sent to the solver
        self.calls: list[dict[str, t.Any]] = []
        # pages the browser of the solver loads (request.get)
        self.pages: list[str | Exception] = []
        # sessions of the solver
        self.solver_sessions: set[str] = set()

    def _solver(self, req, timeout=None):  # pylint: disable=unused-argument
        """A FlareSolverr API."""
        body = json.loads(req.data)
        self.calls.append(body)

        def reply(**kwargs):
            return io.BytesIO(json.dumps({"status": "ok", **kwargs}).encode())

        if body["cmd"] == "sessions.destroy":
            if body["session"] not in self.solver_sessions:
                raise urllib.error.HTTPError(SOLVER, 500, "Internal Server Error", None, io.BytesIO(b"{}"))  # type: ignore
            self.solver_sessions.remove(body["session"])
            return reply(message="The session has been removed.")

        if body["cmd"] == "sessions.create":
            exists = body["session"] in self.solver_sessions
            self.solver_sessions.add(body["session"])
            return reply(message="Session already exists." if exists else "Session created successfully.")

        page = self.pages.pop(0)
        if isinstance(page, Exception):
            raise page
        solution = {
            "url": body["url"],
            "status": 200,
            "cookies": [],
            "userAgent": "Mozilla/5.0 Chrome",
            "response": page,
        }
        return reply(message="Challenge not detected!", solution=solution)

    def _render(self, *pages: str | Exception, engine=None) -> tuple[str, list[dict[str, t.Any]]]:
        """Load a page, returns the text of the response and the commands sent
        to the solver."""
        self.pages = list(pages)
        self.calls = []
        params = _params({"method": "GET", "url": "https://example.org/search?q=x", "headers": {}, "cookies": {}})
        resp = browser_solver.render(engine or self.engine, params)
        self.assertEqual(self.pages, [])
        return resp.text, self.calls

    def _waits(self, calls) -> list[int]:
        """The seconds the browser waited in each of the page loads."""
        return [c.get("waitInSeconds", 0) for c in calls if c["cmd"] == "request.get"]

    def test_first_visit(self):
        text, calls = self._render(RESULT)
        self.assertEqual(text, RESULT)
        self.assertEqual([c["cmd"] for c in calls], ["sessions.destroy", "sessions.create", "request.get"])
        # the proxy of a session is set when the session is created
        self.assertEqual(
            calls[1], {"cmd": "sessions.create", "session": self.session, "proxy": {"url": "http://vpn:8888"}}
        )
        self.assertEqual(calls[2]["session"], self.session)
        self.assertNotIn("proxy", calls[2])
        # a new browser has to pass the challenge
        self.assertEqual(self._waits(calls), [4])

    def test_next_visits_do_not_wait(self):
        self._render(RESULT)
        for _ in range(2):
            text, calls = self._render(RESULT)
            self.assertEqual(text, RESULT)
            # the session is always created before it is used, a session that
            # does not exist would be created without a proxy by the solver
            self.assertEqual([c["cmd"] for c in calls], ["sessions.create", "request.get"])
            self.assertEqual(self._waits(calls), [0])

    def test_challenge_is_shown_again(self):
        self._render(RESULT)
        text, calls = self._render(CHALLENGE, RESULT)
        self.assertEqual(text, RESULT)
        self.assertEqual(self._waits(calls), [0, browser_solver.SESSION_CHALLENGE_WAIT])

        # the short wait was not enough
        text, calls = self._render(CHALLENGE, CHALLENGE, RESULT)
        self.assertEqual(text, RESULT)
        self.assertEqual(self._waits(calls), [0, browser_solver.SESSION_CHALLENGE_WAIT, 4])

        # the challenge is not passed
        text, calls = self._render(CHALLENGE, CHALLENGE, CHALLENGE)
        self.assertEqual(text, CHALLENGE)
        self.assertEqual(self._waits(calls), [0, browser_solver.SESSION_CHALLENGE_WAIT, 4])

    def test_solver_was_restarted(self):
        self._render(RESULT)
        self.solver_sessions.clear()
        _, calls = self._render(RESULT)
        self.assertEqual([c["cmd"] for c in calls], ["sessions.create", "request.get"])
        self.assertEqual(calls[0]["proxy"], {"url": "http://vpn:8888"})
        self.assertEqual(self._waits(calls), [4])

    def test_new_process(self):
        # the session of a former process: its age and its proxy are unknown
        self.solver_sessions.add(self.session)
        _, calls = self._render(RESULT)
        self.assertEqual([c["cmd"] for c in calls], ["sessions.destroy", "sessions.create", "request.get"])
        self.assertEqual(self._waits(calls), [4])

    def test_session_max_age(self):
        self._render(RESULT)
        browser_solver._sessions[self.session] = time.time() - browser_solver.SESSION_MAX_AGE - 1
        _, calls = self._render(RESULT)
        self.assertEqual([c["cmd"] for c in calls], ["sessions.destroy", "sessions.create", "request.get"])
        self.assertEqual(self._waits(calls), [4])
        _, calls = self._render(RESULT)
        self.assertEqual(self._waits(calls), [0])

    def test_session_fails(self):
        self._render(RESULT)
        error = urllib.error.HTTPError(SOLVER, 500, "Internal Server Error", None, io.BytesIO(b"{}"))  # type: ignore
        text, calls = self._render(error, RESULT)
        # the page is loaded by a new browser, the session is closed
        self.assertEqual(text, RESULT)
        self.assertEqual(
            [c["cmd"] for c in calls], ["sessions.create", "request.get", "sessions.destroy", "request.get"]
        )
        self.assertNotIn("session", calls[3])
        self.assertEqual(calls[3]["proxy"], {"url": "http://vpn:8888"})
        self.assertEqual(calls[3]["waitInSeconds"], 4)
        self.assertEqual(self.solver_sessions, set())

        # the next visit opens a new session
        _, calls = self._render(RESULT)
        self.assertEqual([c["cmd"] for c in calls], ["sessions.destroy", "sessions.create", "request.get"])

    def test_without_session(self):
        engines = (
            SimpleNamespace(name="e", browser_solver="render", browser_solver_wait=4, browser_solver_session=False),
            SimpleNamespace(name="e", browser_solver="clearance", browser_solver_wait=4),
        )
        for engine in engines:
            text, calls = self._render(RESULT, engine=engine)
            self.assertEqual(text, RESULT)
            self.assertEqual([c["cmd"] for c in calls], ["request.get"])
            self.assertNotIn("session", calls[0])
            self.assertEqual(calls[0]["proxy"], {"url": "http://vpn:8888"})
            self.assertEqual(calls[0]["waitInSeconds"], 4)

    def test_session_id(self):
        self.assertEqual(browser_solver._session_id("startpage"), "sxng-startpage")
        self.assertEqual(browser_solver._session_id("Start Page (news)"), "sxng-start-page-news")


class TestCache(SearxTestCase):

    def setUp(self):
        super().setUp()
        tmpdir = tempfile.TemporaryDirectory()  # pylint: disable=consider-using-with
        self.addCleanup(tmpdir.cleanup)
        self.tmpdir = tmpdir.name
        self.db_url = os.path.join(tmpdir.name, "browser_solver.db")
        self.addCleanup(setattr, browser_solver, "_CACHE", None)
        browser_solver._CACHE = None

    def test_cookies_are_kept_in_db_url(self):
        settings = {"outgoing.browser_solver.db_url": self.db_url}
        with patch("searx.browser_solver.get_setting", lambda name, default=None: settings.get(name, default)):
            browser_solver._cache().set(
                "eng", {"user_agent": "Mozilla/5.0 Chrome", "cookies": {"cf_clearance": "abc"}}, expire=60
            )
            # a new process, e.g. after the container was recreated
            browser_solver._CACHE = None
            params = _params({"headers": {}, "cookies": {}})
            browser_solver.apply_clearance("eng", params)

        self.assertTrue(os.path.exists(self.db_url))
        self.assertEqual(params["headers"]["User-Agent"], "Mozilla/5.0 Chrome")
        self.assertEqual(params["cookies"], {"cf_clearance": "abc"})

    def test_concurrent_first_access(self):
        threads = 8
        for i in range(10):
            browser_solver._CACHE = None
            barrier = Barrier(threads)

            def lookup(engine_name: str, barrier: Barrier = barrier):
                barrier.wait()
                return browser_solver._cache().get(engine_name)

            db_url = os.path.join(self.tmpdir, f"concurrent_{i}.db")
            with (
                patch("searx.browser_solver.get_setting", return_value=db_url),
                ThreadPoolExecutor(threads) as executor,
            ):
                self.assertEqual(list(executor.map(lookup, ["eng"] * threads)), [None] * threads)
