# SPDX-License-Identifier: AGPL-3.0-or-later
# pylint: disable=missing-module-docstring,disable=missing-class-docstring,invalid-name

from types import SimpleNamespace
from unittest.mock import patch

import searx.plugins

from searx.engines import engines
from searx.preferences import Preferences
from searx.search.models import EngineRef
from searx.webadapter import get_displayed_categories, validate_engineref_list

from tests import SearxTestCase

PRIVATE_ENGINE_NAME = "dummy private engine"  # from the ./settings/test_settings.yml
SEARCHQUERY = [EngineRef(PRIVATE_ENGINE_NAME, "general")]


class ValidateQueryCase(SearxTestCase):

    def test_without_token(self):
        preferences = Preferences(['simple'], ['general'], engines, searx.plugins.STORAGE)
        valid, unknown, invalid_token = validate_engineref_list(SEARCHQUERY, preferences)
        self.assertEqual(len(valid), 0)
        self.assertEqual(len(unknown), 0)
        self.assertEqual(len(invalid_token), 1)

    def test_with_incorrect_token(self):
        preferences_with_tokens = Preferences(['simple'], ['general'], engines, searx.plugins.STORAGE)
        preferences_with_tokens.parse_dict({'tokens': 'bad-token'})
        valid, unknown, invalid_token = validate_engineref_list(SEARCHQUERY, preferences_with_tokens)
        self.assertEqual(len(valid), 0)
        self.assertEqual(len(unknown), 0)
        self.assertEqual(len(invalid_token), 1)

    def test_with_correct_token(self):
        preferences_with_tokens = Preferences(['simple'], ['general'], engines, searx.plugins.STORAGE)
        preferences_with_tokens.parse_dict({'tokens': 'my-token'})
        valid, unknown, invalid_token = validate_engineref_list(SEARCHQUERY, preferences_with_tokens)
        self.assertEqual(len(valid), 1)
        self.assertEqual(len(unknown), 0)
        self.assertEqual(len(invalid_token), 0)


class DisplayedCategoriesTestCase(SearxTestCase):

    def test_displayed_categories(self):
        fake_engines = {
            "yt": SimpleNamespace(categories=["videos", "music"]),
            "go": SimpleNamespace(categories=["general", "web"]),
        }
        with patch("searx.webadapter.engines", fake_engines):
            # engines selected by a bang: the first category of the engine
            self.assertEqual(get_displayed_categories([EngineRef("yt", "none")]), ["videos"])
            self.assertEqual(
                get_displayed_categories([EngineRef("yt", "none"), EngineRef("go", "none")]), ["general", "videos"]
            )
            # engines selected by a category
            self.assertEqual(get_displayed_categories([EngineRef("yt", "music")]), ["music"])
