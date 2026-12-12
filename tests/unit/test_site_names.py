# SPDX-License-Identifier: AGPL-3.0-or-later
# pylint: disable=missing-module-docstring,missing-class-docstring,missing-function-docstring,protected-access

import os
import tempfile
from unittest.mock import patch
from urllib.parse import urlparse

from searx import site_names

from tests import SearxTestCase


class TestSiteNames(SearxTestCase):

    def setUp(self):
        super().setUp()
        tmpdir = tempfile.TemporaryDirectory()  # pylint: disable=consider-using-with
        self.addCleanup(tmpdir.cleanup)
        settings = {"ui.site_names.db_url": os.path.join(tmpdir.name, "site_names.db")}
        get_setting = patch("searx.site_names.get_setting", lambda name, default=None: settings.get(name, default))
        get_setting.start()
        self.addCleanup(get_setting.stop)
        self.addCleanup(setattr, site_names, "_CACHE", None)
        site_names._CACHE = None

    def name(self, url: str) -> str:
        return site_names.site_name(urlparse(url))

    def test_valid_name(self):
        self.assertEqual(site_names.valid_name("  Japan   Consulting Office "), "Japan Consulting Office")
        self.assertEqual(site_names.valid_name("MATCHA - Your Essential Guide to Japan Travel"), "")
        self.assertEqual(site_names.valid_name("Example | Home"), "")
        self.assertEqual(site_names.valid_name("A" * 33), "")

    def test_known_sites(self):
        self.assertEqual(self.name("https://www.youtube.com/watch?v=x"), "YouTube")
        self.assertEqual(self.name("https://en.wikipedia.org/wiki/Fox"), "Wikipedia")
        self.assertEqual(self.name("https://developer.mozilla.org/en-US/"), "MDN Web Docs")
        self.assertEqual(self.name("https://www.mozilla.org/"), "Mozilla")
        self.assertEqual(self.name("https://notwikipedia.org/"), "notwikipedia.org")

    def test_host_without_www(self):
        self.assertEqual(self.name("https://www.example.org/path"), "example.org")
        self.assertEqual(self.name("https://blog.example.org/"), "blog.example.org")

    def test_remembered_names(self):
        url = "https://www.japanconsultingoffice.com/japanese/"
        site_names.remember(url, "Japan Consulting Office", site_names.FROM_PAGE)
        self.assertEqual(self.name("https://japanconsultingoffice.com/"), "Japan Consulting Office")

        # a site name chosen by a search engine is preferred to the name of the page ..
        site_names.remember(url, "JCO", site_names.FROM_SEARCH_ENGINE)
        self.assertEqual(self.name(url), "JCO")
        # .. and it is not replaced by the name of the page
        site_names.remember(url, "Japan Consulting Office", site_names.FROM_PAGE)
        self.assertEqual(self.name(url), "JCO")

    def test_unusable_names(self):
        site_names.remember("https://matcha-jp.com/en/1", "MATCHA - Your Essential Guide", site_names.FROM_PAGE)
        self.assertEqual(self.name("https://matcha-jp.com/en/1"), "matcha-jp.com")
        # the built-in list wins
        site_names.remember("https://www.reddit.com/r/x", "reddit dot com", site_names.FROM_SEARCH_ENGINE)
        self.assertEqual(self.name("https://www.reddit.com/r/x"), "Reddit")

    def test_engine_site_names(self):
        # pylint: disable=import-outside-toplevel
        from searx.engines import brave, google_cse

        brave.parse_search_result(
            {"url": "/go/v1/x", "profile": {"name": "JLPT Sensei"}, "meta_url": {"hostname": "jlptsensei.com"}}
        )
        google_cse.web_item(
            {
                "unescapedUrl": "https://fromjapan.info/x",
                "titleNoFormatting": "t",
                "richSnippet": {"metatags": {"ogSiteName": "fromJapan"}},  # type: ignore
            }
        )
        self.assertEqual(self.name("https://jlptsensei.com/"), "JLPT Sensei")
        self.assertEqual(self.name("https://fromjapan.info/"), "fromJapan")
