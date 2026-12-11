# SPDX-License-Identifier: AGPL-3.0-or-later
# pylint: disable=missing-module-docstring,missing-class-docstring,missing-function-docstring,protected-access

import io
import json
import os
import tempfile
import typing as t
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


class TestCache(SearxTestCase):

    def setUp(self):
        super().setUp()
        tmpdir = tempfile.TemporaryDirectory()  # pylint: disable=consider-using-with
        self.addCleanup(tmpdir.cleanup)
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
