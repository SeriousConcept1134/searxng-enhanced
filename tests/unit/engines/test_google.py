# SPDX-License-Identifier: AGPL-3.0-or-later
# pylint: disable=missing-module-docstring,disable=missing-class-docstring,invalid-name

import typing as t

from searx.enginelib.traits import EngineTraitsMap
from searx.engines import google

from tests import SearxTestCase


class TestGoogleRequest(SearxTestCase):

    def params(self, safesearch: int) -> dict[str, t.Any]:
        params: dict[str, t.Any] = {
            "pageno": 1,
            "safesearch": safesearch,
            "time_range": None,
            "searxng_locale": "en-US",
            "headers": {},
            "cookies": {},
        }
        google.google_request("aurora", params, eng_traits=EngineTraitsMap.from_data()["google"])  # type: ignore
        return params

    def test_safe_search(self):
        """safe=off is sent too, without it Google blurs explicit images."""
        for safesearch, safe in ((0, "off"), (1, "medium"), (2, "high")):
            self.assertIn(f"&safe={safe}&", self.params(safesearch)["url"])

    def test_consent_cookies(self):
        """Without the consent cookies Google redirects requests from the EU to
        its consent page."""
        self.assertEqual(self.params(0)["cookies"], {"CONSENT": "YES+", "SOCS": "CAI"})
