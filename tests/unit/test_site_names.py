# SPDX-License-Identifier: AGPL-3.0-or-later
# pylint: disable=missing-module-docstring,missing-class-docstring,missing-function-docstring,protected-access

import os
import tempfile
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch
from urllib.parse import urlparse

from searx import site_names

from tests import SearxTestCase


class TestSiteNames(SearxTestCase):

    def setUp(self):
        super().setUp()
        tmpdir = tempfile.TemporaryDirectory()  # pylint: disable=consider-using-with
        self.addCleanup(tmpdir.cleanup)
        self.tmpdir = tmpdir.name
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
        self.assertEqual(self.name("https://www.deviantart.com/tag/fox"), "DeviantArt")
        self.assertEqual(self.name("https://notwikipedia.org/"), "Notwikipedia")
        # the entry of a second level domain names that site only
        self.assertEqual(self.name("https://www.gov.uk/browse"), "GOV.UK")
        self.assertEqual(self.name("https://www.legislation.gov.uk/"), "Legislation.gov.uk")
        self.assertEqual(self.name("https://www.somecouncil.gov.uk/"), "Somecouncil")

    def test_domain_name(self):
        self.assertEqual(self.name("https://www.example.org/path"), "Example")
        self.assertEqual(self.name("https://blog.example.org/"), "Example")
        self.assertEqual(self.name("https://www.mlcjapanese.co.jp/"), "Mlcjapanese")
        self.assertEqual(self.name("https://wildlifeonline.me.uk/"), "Wildlifeonline")
        self.assertEqual(self.name("https://x.co/"), "X")
        self.assertEqual(self.name("https://xn--bcher-kva.example/"), "Bücher")
        self.assertEqual(self.name("http://192.168.1.10:8080/"), "192.168.1.10")
        self.assertEqual(self.name("http://[::1]:8080/"), "::1")
        self.assertEqual(self.name("http://localhost:8888/"), "localhost")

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
        self.assertEqual(self.name("https://matcha-jp.com/en/1"), "Matcha-jp")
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

    def test_concurrent_first_access(self):
        # the first searches after the DB was created must not fail
        threads = 8
        for i in range(10):
            site_names._CACHE = None
            barrier = Barrier(threads)

            def lookup(url: str, barrier: Barrier = barrier) -> str:
                barrier.wait()
                return self.name(url)

            db_url = os.path.join(self.tmpdir, f"concurrent_{i}.db")
            with (
                patch("searx.site_names.get_setting", return_value=db_url),
                ThreadPoolExecutor(threads) as executor,
            ):
                names = list(executor.map(lookup, ["https://www.example.org/"] * threads))
            self.assertEqual(names, ["Example"] * threads)
