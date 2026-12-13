# SPDX-License-Identifier: AGPL-3.0-or-later
# pylint: disable=missing-module-docstring,disable=missing-class-docstring,invalid-name

import datetime
import json

import mock

from searx.engines import google_cse
from searx.result_types import Video

from tests import SearxTestCase

YOUTUBE = {
    "unescapedUrl": "https://www.youtube.com/watch?v=oJDzh2mVBms",
    "titleNoFormatting": "Arctic Auroras - 8K Northern Lights Timelapse",
    "contentNoFormatting": "I recently spent three weeks in Fort Yukon, Alaska ...",
    "richSnippet": {
        "videoobject": {
            "embedurl": "https://www.youtube.com/embed/oJDzh2mVBms",
            "uploaddate": "2022-03-26T10:00:28-07:00",
            "duration": "PT3M39S",
            "thumbnailurl": "https://i.ytimg.com/vi/oJDzh2mVBms/maxresdefault.jpg",
        },
        "person": {"name": "Apalapse", "url": "http://www.youtube.com/@Apalapse"},
        "interactioncounter": [
            {"userinteractioncount": "9708", "interactiontype": "https://schema.org/LikeAction"},
            {"userinteractioncount": "831462", "interactiontype": "https://schema.org/WatchAction"},
        ],
        "cseThumbnail": {"src": "https://encrypted-tbn0.gstatic.com/images?q=tbn:yt", "width": "300"},
        "cseImage": {"src": "https://i.ytimg.com/vi/oJDzh2mVBms/maxresdefault.jpg?sqp=x"},
        "metatags": {"ogType": "video.other", "ogSiteName": "YouTube"},
    },
}

OPEN_GRAPH_VIDEO = {
    "unescapedUrl": "https://www.bbc.com/news/videos/cd9k598qkvwo",
    "titleNoFormatting": "Northern Lights timelapse captures glittering display over coastline",
    "contentNoFormatting": "A rare display of the Northern Lights ...",
    "richSnippet": {
        "cseImage": {"src": "https://ichef.bbci.co.uk/news/1024/branded_news/aurora.jpg"},
        "metatags": {"ogType": "video.other"},
    },
}

ARTICLE = {
    "unescapedUrl": "https://theauroraguy.com/blogs/blog/a-beginners-guide",
    "titleNoFormatting": "A beginner's guide to timelapses",
    "richSnippet": {"cseThumbnail": {"src": "https://encrypted-tbn0.gstatic.com/images?q=tbn:a"}},
}


class TestGoogleCseVideos(SearxTestCase):

    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(google_cse.site_names, "remember")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_video_metadata(self):
        video = google_cse.video_item(YOUTUBE)

        assert video is not None
        self.assertEqual(video.url, "https://www.youtube.com/watch?v=oJDzh2mVBms")
        self.assertEqual(video.length, datetime.timedelta(minutes=3, seconds=39))
        self.assertEqual(video.publishedDate, datetime.datetime.fromisoformat("2022-03-26T10:00:28-07:00"))
        self.assertEqual(video.author, "Apalapse")
        self.assertEqual(video.views, "831K")
        self.assertEqual(video.thumbnail, "https://encrypted-tbn0.gstatic.com/images?q=tbn:yt")
        self.assertIn("youtube-nocookie.com/embed/oJDzh2mVBms", video.iframe_src)

    def test_open_graph_video(self):
        video = google_cse.video_item(OPEN_GRAPH_VIDEO)

        assert video is not None
        self.assertEqual(video.thumbnail, "https://ichef.bbci.co.uk/news/1024/branded_news/aurora.jpg")
        self.assertIsNone(video.length)
        self.assertIsNone(video.publishedDate)

    def test_page_without_video(self):
        self.assertIsNone(google_cse.video_item(ARTICLE))

    def test_response_keeps_the_videos(self):
        resp = mock.Mock(text="/*O_o*/\n_(" + json.dumps({"results": [YOUTUBE, ARTICLE, OPEN_GRAPH_VIDEO]}) + ");")
        with mock.patch.object(google_cse, "google_categ", "video"):
            results = google_cse.response(resp)

        self.assertEqual([r.url for r in results], [YOUTUBE["unescapedUrl"], OPEN_GRAPH_VIDEO["unescapedUrl"]])
        self.assertTrue(all(isinstance(r, Video) for r in results))
