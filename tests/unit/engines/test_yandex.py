# SPDX-License-Identifier: AGPL-3.0-or-later
# pylint: disable=missing-module-docstring,disable=missing-class-docstring,invalid-name

import datetime
import json
import typing as t

import mock

from searx.engines import yandex

from tests import SearxTestCase

STATE = {
    "pages": {
        "search": {
            "serpItems": [
                {"type": "videoSnippet", "props": {"videoId": "1"}},
                {"type": "direct", "props": {"isAdult": False, "position": 1}},
                {"type": "videoSnippet", "props": {"videoId": "2"}},
            ]
        }
    },
    "clips": {
        "items": {
            "1": {
                "url": "http://www.youtube.com/watch?v=UUR8rQRVZig",
                "description": "Minnesota residents are treated to a light show",
                "preview": {
                    "posterSrc": "//avatars.mds.yandex.net/get-vthumb/1/564",
                    "videoSrc": "//video-preview.s3.yandex.net/clip1.mp4",
                },
            },
            "2": {"url": "https://rutube.ru/video/abc/", "preview": {}},
        },
        "dups": {
            "1": {
                "cleanTitle": "Northern lights over Minnesota",
                "duration": {"value": "67", "text": "1:07"},
                "views": {"text": "3.9K"},
                "modifyTime": 1444262400000,
                "player": {"embedUrl": "https://www.youtube.com/embed/UUR8rQRVZig"},
            },
            "2": {
                "cleanTitle": "Rutube video",
                "player": {"embedUrl": "//rutube.ru/play/embed/abc"},
            },
        },
    },
}


class TestYandexVideos(SearxTestCase):

    def test_video_results(self):
        videos = yandex.video_results(json.loads(json.dumps(STATE)))

        self.assertEqual(len(videos), 2)
        youtube, rutube = videos[0], videos[1]
        self.assertEqual(youtube.url, "http://www.youtube.com/watch?v=UUR8rQRVZig")
        self.assertEqual(rutube.url, "https://rutube.ru/video/abc/")
        self.assertEqual(youtube.title, "Northern lights over Minnesota")
        self.assertEqual(youtube.length, datetime.timedelta(seconds=67))
        self.assertEqual(youtube.views, "3.9K")
        self.assertEqual(youtube.thumbnail, "https://avatars.mds.yandex.net/get-vthumb/1/564")
        self.assertEqual(youtube.preview, "https://video-preview.s3.yandex.net/clip1.mp4")
        self.assertEqual(rutube.preview, "")
        self.assertEqual(youtube.publishedDate, datetime.datetime(2015, 10, 8, tzinfo=datetime.timezone.utc))
        self.assertIn("youtube-nocookie.com/embed/UUR8rQRVZig", youtube.iframe_src)
        self.assertEqual(rutube.iframe_src, "https://rutube.ru/play/embed/abc")
        self.assertIsNone(rutube.length)

    def test_family_filter(self):
        with mock.patch.object(yandex, "search_type", "videos"):
            for safesearch, family in ((0, False), (1, True), (2, True)):
                params: dict[str, t.Any] = {
                    "pageno": 1,
                    "safesearch": safesearch,
                    "searxng_locale": "en",
                    "time_range": None,
                }
                yandex.request("aurora", params)  # type: ignore
                self.assertTrue(params["url"].startswith("https://yandex.com/video/search?text=aurora"))
                self.assertEqual("family=yes" in params["url"], family)

    def test_safesearch_support(self):
        for search_type, supported in (("web", False), ("images", False), ("videos", True)):
            with mock.patch.object(yandex, "search_type", search_type), mock.patch.object(yandex, "safesearch", False):
                yandex.setup({})
                self.assertEqual(yandex.safesearch, supported)
