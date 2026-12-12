# SPDX-License-Identifier: AGPL-3.0-or-later
# pylint: disable=missing-module-docstring,disable=missing-class-docstring,invalid-name

import lxml.html
import mock

from searx import logger
from searx.engines import duckduckgo_web
from searx.exceptions import SearxEngineCaptchaException, SearxEngineResponseException

from tests import SearxTestCase

FIRST_PAGE_LINK = "https://links.duckduckgo.com/d.js?q=rust&vqd=1&dp=TOKEN"


def fake_response(text: str, status_code: int = 200) -> mock.Mock:
    return mock.Mock(text=text, status_code=status_code, html=mock.Mock(return_value=lxml.html.fromstring(text)))


class TestDuckDuckGoWebEngine(SearxTestCase):

    def setUp(self):
        super().setUp()
        self.cache = mock.Mock(get=mock.Mock(return_value=None))

    def fetch_first_page_link(self, resp: mock.Mock) -> str:
        with (
            mock.patch.object(duckduckgo_web, "get", return_value=resp),
            mock.patch.object(duckduckgo_web, "CACHE", self.cache, create=True),
            mock.patch.object(duckduckgo_web, "logger", logger.getChild("test_duckduckgo_web"), create=True),
        ):
            return duckduckgo_web._fetch_first_page_link("rust", {})  # pylint: disable=protected-access

    def test_anomaly_detection_raises_captcha(self):
        resp = fake_response(
            "<html><body><script>DDG.deep.anomalyDetectionBlock({});</script></body></html>", status_code=202
        )
        with self.assertRaises(SearxEngineCaptchaException):
            self.fetch_first_page_link(resp)

    def test_missing_first_page_link_raises(self):
        resp = fake_response("<html><head><title>DuckDuckGo</title></head><body></body></html>")
        with self.assertRaises(SearxEngineResponseException) as ctx:
            self.fetch_first_page_link(resp)
        self.assertIs(type(ctx.exception), SearxEngineResponseException)

    def test_first_page_link(self):
        resp = fake_response(
            f'<html><head><link id="deep_preload_link" rel="preload" as="script" href="{FIRST_PAGE_LINK}">'
            "</head><body></body></html>"
        )
        self.assertEqual(self.fetch_first_page_link(resp), FIRST_PAGE_LINK)
        self.cache.set.assert_called_once()
