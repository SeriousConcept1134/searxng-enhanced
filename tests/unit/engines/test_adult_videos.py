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
                "default_thumb": {"src": "https://static-eu-cdn.eporner.com/thumbs/static4/2/24/242/2420997/1_240.jpg"},
                "embed": "https://www.eporner.com/embed/e1/",
            },
            {"url": "https://www.eporner.com/video-e2/two/", "title": "eporner two"},
        ]
    }
)

PORNHUB = """<html><body><ul id="videoSearchResult">
<li data-video-vkey="p1" data-video-id="1">
  <a href="/view_video.php?viewkey=p1" title="pornhub one" class="linkVideoThumb">
    <img src="https://ei.phncdn.com/p1.jpg" data-mediumthumb="https://ei.phncdn.com/p1-medium.jpg"
         data-mediabook="https://kw.phncdn.com/p1.webm?hdnea=st=1~exp=2~hmac=ff">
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
     data-src="https://pix-cdn77.rdtcdn.com/r1.jpg?validto=1&amp;hash=x" data-o_thumb="https://pix-cdn77.rdtcdn.com/r1.jpg"
     data-mediabook="https://ev-ph.rdtcdn.com/r1_fb.mp4?validto=1&amp;hash=y"></a>
  <span class="video-properties tm_video_duration">1:13:52</span>
  <a class="video-title-text js-pop" href="/312321561" title="redtube one">redtube one</a>
  <span class="info-views">2.2K</span><span class="info-views">90%</span>
</li>
</ul></div>
<div id="trending_videos_block"><li data-video-id="9"><a class="video-title-text" title="trending">x</a></li></div>
</body></html>"""

XVIDEOS = """<html><body>
<div class="thumb-block" data-id="82403169">
  <img src="placeholder.png" data-src="https://cdn77-pic.xvideos-cdn.com/x1.jpg"
       data-pvv="https://thumb-cdn77.xvideos-cdn.com/x1/preview.mp4">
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
                        "trailerURL": "https://thumb-v3.xhcdn.com/x1.av1.mp4",
                        "trailerFallbackUrl": "https://thumb-v3.xhcdn.com/x1.mp4",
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
        for name, value in (
            ("logger", mock.DEFAULT),
            ("CACHE", cache),
            ("NETWORK", "adult videos"),
            ("set_context_network_name", mock.DEFAULT),
        ):
            patcher = mock.patch.object(adult_videos, name, value, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)

    @staticmethod
    def search(query: str, pageno: int = 1, results_on_page: int | None = None, safesearch: int = 0) -> list[Video]:
        params = {"safesearch": safesearch, "pageno": pageno, "results_on_page": results_on_page}
        return [r for r in adult_videos.search(query, params) if isinstance(r, Video)]  # type: ignore

    def test_no_search_with_safe_search(self):
        with mock.patch.object(adult_videos, "multi_requests") as multi_requests:
            self.assertEqual(self.search("beach", safesearch=1), [])
        multi_requests.assert_not_called()

    def test_all_sites_at_once(self):
        with mock.patch.object(adult_videos, "multi_requests", return_value=[]) as multi_requests:
            self.search("beach", pageno=2)
        requests = multi_requests.call_args.args[0]
        self.assertEqual(len(requests), len(adult_videos.sources))
        self.assertTrue(requests[0].url.startswith("https://www.eporner.com/api/v2/video/search/?query=beach"))
        self.assertIn("page=2", requests[0].url)
        for request in requests:
            self.assertLess(request.kwargs["timeout"], adult_videos.timeout)

    def test_no_request_without_time(self):
        with mock.patch.object(adult_videos, "multi_requests") as multi_requests:
            self.assertEqual(adult_videos._fetch("beach", {"eporner": 1}, deadline=0.0), ({}, []))
        multi_requests.assert_not_called()

    def test_error_if_no_site_answers(self):
        responses = [TimeoutError("slow")] + [mock.Mock(text="", status_code=503)] * 4
        with mock.patch.object(adult_videos, "multi_requests", return_value=responses):
            with self.assertRaises(TimeoutError):
                self.search("beach")

    def test_eporner(self):
        video, without_thumbnail = adult_videos._eporner(EPORNER)
        self.assertEqual(video.length, datetime.timedelta(seconds=649))
        self.assertEqual(video.views, "58K")
        self.assertEqual(video.publishedDate, datetime.datetime(2026, 12, 3, 9, 54, 37))
        folder = "https://static-eu-cdn.eporner.com/thumbs/static4/2/24/242/2420997"
        self.assertEqual(video.thumbnail, f"{folder}/1_240.jpg")
        self.assertEqual(video.preview, f"{folder}/2420997-preview.mp4")
        self.assertEqual(video.iframe_src, "https://www.eporner.com/embed/e1/")
        self.assertEqual(without_thumbnail.preview, "")

    def test_pornhub(self):
        videos = adult_videos._pornhub(PORNHUB)
        self.assertEqual(len(videos), 1)
        self.assertEqual(videos[0].url, "https://www.pornhub.com/view_video.php?viewkey=p1")
        self.assertEqual(videos[0].title, "pornhub one")
        self.assertEqual(videos[0].thumbnail, "https://ei.phncdn.com/p1-medium.jpg")
        self.assertEqual(videos[0].preview, "https://kw.phncdn.com/p1.webm?hdnea=st=1~exp=2~hmac=ff")
        self.assertEqual(videos[0].length, datetime.timedelta(minutes=10, seconds=37))
        self.assertEqual(videos[0].views, "2.7M")
        self.assertEqual(videos[0].iframe_src, "https://www.pornhub.com/embed/p1")

    def test_redtube(self):
        videos = adult_videos._redtube(REDTUBE)
        self.assertEqual(len(videos), 1)
        self.assertEqual(videos[0].url, "https://www.redtube.com/312321561")
        self.assertEqual(videos[0].title, "redtube one")
        self.assertEqual(videos[0].thumbnail, "https://pix-cdn77.rdtcdn.com/r1.jpg?validto=1&hash=x")
        self.assertEqual(videos[0].preview, "https://ev-ph.rdtcdn.com/r1_fb.mp4?validto=1&hash=y")
        self.assertEqual(videos[0].length, datetime.timedelta(hours=1, minutes=13, seconds=52))
        self.assertEqual(videos[0].views, "2.2K")
        self.assertEqual(videos[0].iframe_src, "https://embed.redtube.com/?id=312321561")

    def test_xvideos(self):
        videos = adult_videos._xvideos(XVIDEOS)
        self.assertEqual(len(videos), 1)
        self.assertEqual(videos[0].url, "https://www.xvideos.com/video.x1/xvideos_one")
        self.assertEqual(videos[0].title, "xvideos one")
        self.assertEqual(videos[0].thumbnail, "https://cdn77-pic.xvideos-cdn.com/x1.jpg")
        self.assertEqual(videos[0].preview, "https://thumb-cdn77.xvideos-cdn.com/x1/preview.mp4")
        self.assertEqual(videos[0].length, datetime.timedelta(hours=1, minutes=5))
        self.assertEqual(videos[0].iframe_src, "https://www.xvideos.com/embedframe/x1")

    def test_xhamster(self):
        video = adult_videos._xhamster(XHAMSTER)[0]
        self.assertEqual(video.length, datetime.timedelta(seconds=982))
        self.assertEqual(video.views, "7M")
        self.assertEqual(video.iframe_src, "")
        self.assertEqual(video.preview, "https://thumb-v3.xhcdn.com/x1.mp4")

    def test_results_are_interleaved(self):
        """The sites that fail are left out, the results of the others are shown."""
        responses = [
            mock.Mock(text=EPORNER, status_code=200),
            mock.Mock(text=PORNHUB, status_code=200),
            ConnectionError("redtube is down"),
            mock.Mock(text="", status_code=503),
            mock.Mock(text=XHAMSTER, status_code=200),
        ]
        with mock.patch.object(adult_videos, "multi_requests", return_value=responses):
            videos = self.search("beach")

        self.assertEqual([v.title for v in videos], ["eporner one", "pornhub one", "xhamster one", "eporner two"])

    def test_shares_of_failed_sites(self):
        shares: dict[str, int | None] = {"a": 4, "b": 3, "c": 3}
        self.assertEqual(adult_videos._quotas(shares, {"a": 20, "c": 20}), {"a": 6, "c": 4})
        self.assertEqual(adult_videos._quotas(shares, {"a": 5, "c": 20}), {"a": 5, "c": 5})
        self.assertEqual(adult_videos._quotas(shares, {"a": 2}), {"a": 4})
        self.assertEqual(adult_videos._quotas({"a": None, "b": None}, {"a": 20}), {"a": None})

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
                shown.extend(str(v.url) for v in self.search("q", pageno=pageno, results_on_page=4))

        self.assertEqual(sorted(u for u in shown if u.startswith("a")), [f"a{i}" for i in range(8)])
        self.assertEqual(sorted(u for u in shown if u.startswith("b")), [f"b{i}" for i in range(8)])
        self.assertEqual(shown[:4], ["a0", "b0", "a1", "b1"])
