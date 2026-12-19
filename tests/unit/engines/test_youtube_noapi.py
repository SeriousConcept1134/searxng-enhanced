# SPDX-License-Identifier: AGPL-3.0-or-later
# pylint: disable=missing-module-docstring,missing-class-docstring

import typing as t

from searx.engines import youtube_noapi

from tests import SearxTestCase

MOVING_THUMBNAIL = "https://i.ytimg.com/an_webp/abc/mqdefault_6s.webp?du=3000&sqp=x&rs=y"


class TestYoutubeNoapi(SearxTestCase):

    def test_preview(self):
        video: dict[str, t.Any] = {
            "videoId": "abc",
            "title": {"runs": [{"text": "a video"}]},
            "richThumbnail": {
                "movingThumbnailRenderer": {"movingThumbnailDetails": {"thumbnails": [{"url": MOVING_THUMBNAIL}]}}
            },
        }
        result = youtube_noapi.parse_video_renderer(video) or {}
        self.assertEqual(result["preview"], MOVING_THUMBNAIL)

        del video["richThumbnail"]
        result = youtube_noapi.parse_video_renderer(video) or {}
        self.assertEqual(result["preview"], "")
