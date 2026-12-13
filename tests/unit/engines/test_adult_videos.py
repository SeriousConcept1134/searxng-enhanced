# SPDX-License-Identifier: AGPL-3.0-or-later
# pylint: disable=missing-module-docstring,disable=missing-class-docstring,invalid-name,protected-access

import datetime
import json
import typing as t

import mock

from searx.engines import adult_videos
from searx.result_types import Video

from tests import SearxTestCase

EPORNER = json.dumps(
    {
        "videos": [
            {
                "url": "https://www.eporner.com/video-e1/one/",
                "title": "eporner one",
                "length_sec": 649,
                "views": 58419,
                "added": "2026-12-03 09:54:37",
                "default_thumb": {"src": "https://static-eu-cdn.eporner.com/thumbs/e1.jpg"},
                "embed": "https://www.eporner.com/embed/e1/",
            },
            {"url": "https://www.eporner.com/video-e2/two/", "title": "eporner two"},
        ]
    }
)

PORNHUB = """<html><body><ul id="videoSearchResult">
<li data-video-vkey="p1" data-video-id="1">
  <a href="/view_video.php?viewkey=p1" title="pornhub one" class="linkVideoThumb">
    <img src="https://ei.phncdn.com/p1.jpg" data-mediumthumb="https://ei.phncdn.com/p1-medium.jpg">
    <var class="duration">10:37</var>
  </a>
  <span class="views"><var>2.7M</var> views</span>
</li>
<li data-video-vkey="p2"><span class="title">no link</span></li>
</ul>
<ul id="hottestMenuSection"><li data-video-vkey="menu"><a href="/view_video.php?viewkey=menu" title="menu">x</a></li></ul>
</body></html>"""

REDTUBE = """<html><body><div id="videolist_results_container"><ul>
<li data-video-id="312321561">
  <a class="video_link" href="/312321561"><img class="lazy img_video_list js_thumbImageTag thumb"
     data-src="https://pix-cdn77.rdtcdn.com/r1.jpg?validto=1&amp;hash=x" data-o_thumb="https://pix-cdn77.rdtcdn.com/r1.jpg"></a>
  <span class="video-properties tm_video_duration">1:13:52</span>
  <a class="video-title-text js-pop" href="/312321561" title="redtube one">redtube one</a>
  <span class="info-views">2.2K</span><span class="info-views">90%</span>
</li>
</ul></div>
<div id="trending_videos_block"><li data-video-id="9"><a class="video-title-text" title="trending">x</a></li></div>
</body></html>"""

XVIDEOS = """<html><body>
<div class="thumb-block" data-id="82403169">
  <img src="placeholder.png" data-src="https://cdn77-pic.xvideos-cdn.com/x1.jpg">
  <span class="duration">1 h 5 min</span>
  <p class="title"><a href="/video.x1/xvideos_one" title="xvideos one">xvideos o..</a></p>
</div>
<div class="thumb-block" data-id="2"><p class="metadata">no title link</p></div>
</body></html>"""

XHAMSTER = (
    "<html><script>window.initials = "
    + json.dumps(
        {
            "searchResult": {
                "videoThumbProps": [
                    {
                        "id": 24005003,
                        "pageURL": "https://xhamster.com/videos/xhamster-one-24005003",
                        "title": "xhamster one",
                        "duration": 982,
                        "views": 7400940,
                        "created": 1700000000,
                        "thumbURL": "https://ic-vt-nss.xhcdn.com/x1.jpg",
                    }
                ]
            }
        }
    )
    + ";</script></html>"
)


class TestAdultVideos(SearxTestCase):

    def setUp(self):
        super().setUp()
        self.cache: dict[str, t.Any] = {}
        cache = mock.Mock(
            get=lambda key, default=None: self.cache.get(key, default),
            set=lambda key, value, expire=None: self.cache.__setitem__(key, value),
            secret_hash=lambda name: f"hash({name})",
        )
        for name, value in (("logger", mock.DEFAULT), ("CACHE", cache)):
            patcher = mock.patch.object(adult_videos, name, value, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_no_search_with_safe_search(self):
        params: dict[str, t.Any] = {"safesearch": 1, "pageno": 1}
        adult_videos.request("beach", params)  # type: ignore
        self.assertIsNone(params["url"])

    def test_first_source_is_the_request(self):
        params: dict[str, t.Any] = {"safesearch": 0, "pageno": 2, "results_on_page": None}
        adult_videos.request("beach", params)  # type: ignore
        self.assertTrue(params["url"].startswith("https://www.eporner.com/api/v2/video/search/?query=beach"))
        self.assertIn("page=2", params["url"])

    def test_eporner(self):
        video = adult_videos._eporner(EPORNER)[0]
        self.assertEqual(video.length, datetime.timedelta(seconds=649))
        self.assertEqual(video.views, "58K")
        self.assertEqual(video.publishedDate, datetime.datetime(2026, 12, 3, 9, 54, 37))
        self.assertEqual(video.thumbnail, "https://static-eu-cdn.eporner.com/thumbs/e1.jpg")
        self.assertEqual(video.iframe_src, "https://www.eporner.com/embed/e1/")

    def test_pornhub(self):
        videos = adult_videos._pornhub(PORNHUB)
        self.assertEqual(len(videos), 1)
        self.assertEqual(videos[0].url, "https://www.pornhub.com/view_video.php?viewkey=p1")
        self.assertEqual(videos[0].title, "pornhub one")
        self.assertEqual(videos[0].thumbnail, "https://ei.phncdn.com/p1-medium.jpg")
        self.assertEqual(videos[0].length, datetime.timedelta(minutes=10, seconds=37))
        self.assertEqual(videos[0].views, "2.7M")
        self.assertEqual(videos[0].iframe_src, "https://www.pornhub.com/embed/p1")

    def test_redtube(self):
        videos = adult_videos._redtube(REDTUBE)
        self.assertEqual(len(videos), 1)
        self.assertEqual(videos[0].url, "https://www.redtube.com/312321561")
        self.assertEqual(videos[0].title, "redtube one")
        self.assertEqual(videos[0].thumbnail, "https://pix-cdn77.rdtcdn.com/r1.jpg?validto=1&hash=x")
        self.assertEqual(videos[0].length, datetime.timedelta(hours=1, minutes=13, seconds=52))
        self.assertEqual(videos[0].views, "2.2K")
        self.assertEqual(videos[0].iframe_src, "https://embed.redtube.com/?id=312321561")

    def test_xvideos(self):
        videos = adult_videos._xvideos(XVIDEOS)
        self.assertEqual(len(videos), 1)
        self.assertEqual(videos[0].url, "https://www.xvideos.com/video.x1/xvideos_one")
        self.assertEqual(videos[0].title, "xvideos one")
        self.assertEqual(videos[0].thumbnail, "https://cdn77-pic.xvideos-cdn.com/x1.jpg")
        self.assertEqual(videos[0].length, datetime.timedelta(hours=1, minutes=5))
        self.assertEqual(videos[0].iframe_src, "https://www.xvideos.com/embedframe/x1")

    def test_xhamster(self):
        video = adult_videos._xhamster(XHAMSTER)[0]
        self.assertEqual(video.length, datetime.timedelta(seconds=982))
        self.assertEqual(video.views, "7M")
        self.assertEqual(video.iframe_src, "")

    def test_results_are_interleaved(self):
        resp = mock.Mock(
            text=EPORNER, status_code=200, search_params={"query": "beach", "pageno": 1, "results_on_page": None}
        )
        others = [
            mock.Mock(text=PORNHUB, status_code=200),
            ConnectionError("redtube is down"),
            mock.Mock(text="", status_code=503),
            mock.Mock(text=XHAMSTER, status_code=200),
        ]
        with mock.patch.object(adult_videos, "multi_requests", return_value=others):
            results = adult_videos.response(resp)

        videos = [r for r in results if isinstance(r, Video)]
        self.assertEqual(len(videos), len(results))
        self.assertEqual([v.title for v in videos], ["eporner one", "pornhub one", "xhamster one", "eporner two"])

    def test_pages_without_gaps(self):
        """Each site contributes its share of the results selected per page, the
        next page continues where the previous one has stopped, also across the
        pages of the sites."""

        def fake_source(name: str) -> adult_videos.Source:
            return adult_videos.Source(
                url=lambda query, page: f"https://{name}/{page}",
                parse=lambda text: [Video(url=url, title=url) for url in json.loads(text)],
                page_size=3,
            )

        def page(url: str) -> mock.Mock:
            name, number = url[len("https://") :].split("/")
            first = (int(number) - 1) * 3
            return mock.Mock(status_code=200, text=json.dumps([f"{name}{i}" for i in range(first, min(first + 3, 8))]))

        fakes = {"a": fake_source("a"), "b": fake_source("b")}
        shown: list[str] = []
        with (
            mock.patch.object(adult_videos, "SOURCES", fakes),
            mock.patch.object(adult_videos, "sources", ["a", "b"]),
            mock.patch.object(adult_videos, "multi_requests", lambda requests: [page(r.url) for r in requests]),
        ):
            for pageno in range(1, 5):
                params: dict[str, t.Any] = {"safesearch": 0, "pageno": pageno, "results_on_page": 4}
                adult_videos.request("q", params)  # type: ignore
                resp = page(params["url"])
                resp.search_params = {"query": "q", "pageno": pageno, "results_on_page": 4}
                shown.extend(str(r.url) for r in adult_videos.response(resp) if isinstance(r, Video))

        self.assertEqual(sorted(u for u in shown if u.startswith("a")), [f"a{i}" for i in range(8)])
        self.assertEqual(sorted(u for u in shown if u.startswith("b")), [f"b{i}" for i in range(8)])
        self.assertEqual(shown[:4], ["a0", "b0", "a1", "b1"])
