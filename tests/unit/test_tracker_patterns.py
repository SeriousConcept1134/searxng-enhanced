# SPDX-License-Identifier: AGPL-3.0-or-later
# pylint: disable=missing-module-docstring,missing-class-docstring

from unittest import mock

from searx.data.tracker_patterns import TrackerPatternsDB

from tests import SearxTestCase

RULES = [(r"^https?://", [r"^https?://ignored\.example\.org"], [r"utm_\w+", r"fbclid"])]


class TestTrackerPatterns(SearxTestCase):

    def setUp(self):
        super().setUp()
        self.patterns = TrackerPatternsDB()
        patcher = mock.patch.object(self.patterns, "rules", return_value=RULES)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_removes_tracker_args(self):
        self.assertEqual(
            self.patterns.clean_url("https://example.org/a?q=a+b&utm_source=news&page=2&fbclid=x"),
            "https://example.org/a?q=a+b&page=2",
        )
        self.assertEqual(self.patterns.clean_url("https://example.org/?utm_source=news"), "https://example.org/")

    def test_keeps_arg_encoding(self):
        signed = "https://cdn.example.org/t.jpg?hdnea=st=1~exp=2~acl=/*~hmac=ff&hash=abc=="
        self.assertIs(self.patterns.clean_url(signed), True)
        self.assertEqual(self.patterns.clean_url(signed + "&utm_medium=x"), signed)

    def test_ignored_urls(self):
        self.assertIs(self.patterns.clean_url("https://ignored.example.org/?utm_source=news"), True)
        self.assertIs(self.patterns.clean_url("https://example.org/a"), True)
