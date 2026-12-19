# SPDX-License-Identifier: AGPL-3.0-or-later
# pylint: disable=missing-module-docstring,disable=missing-class-docstring,invalid-name


from searx.result_types import LegacyResult, Video
from searx.results import ResultContainer, merge_two_main_results
from tests import SearxTestCase


class ResultContainerTestCase(SearxTestCase):
    # pylint: disable=use-dict-literal

    TEST_SETTINGS = "test_result_container.yml"

    def test_empty(self):
        container = ResultContainer()
        self.assertEqual(container.get_ordered_results(), [])

    def test_one_result(self):
        result = dict(url="https://example.org", title="title ..", content="Lorem ..")

        container = ResultContainer()
        container.extend("google", [result])
        container.close()

        self.assertEqual(len(container.get_ordered_results()), 1)

        res = LegacyResult(result)
        res.normalize_result_fields()
        self.assertIn(res, container.get_ordered_results())

    def test_one_suggestion(self):
        result = dict(suggestion="lorem ipsum ..")

        container = ResultContainer()
        container.extend("duckduckgo", [result])
        container.close()

        self.assertEqual(len(container.get_ordered_results()), 0)
        self.assertEqual(len(container.suggestions), 1)
        self.assertIn(result["suggestion"], container.suggestions)

    def test_merge_url_result(self):
        # from the merge of eng1 and eng2 we expect this result
        result = LegacyResult(
            url="https://example.org", title="very long title, lorem ipsum", content="Lorem ipsum dolor sit amet .."
        )
        result.normalize_result_fields()
        eng1 = dict(url=result.url, title="short title", content=result.content, engine="google")
        eng2 = dict(url="http://example.org", title=result.title, content="lorem ipsum", engine="duckduckgo")

        container = ResultContainer()
        container.extend(None, [eng1, eng2])
        container.close()

        result_list = container.get_ordered_results()
        self.assertEqual(len(container.get_ordered_results()), 1)
        self.assertIn(result, result_list)
        self.assertEqual(result_list[0].title, result.title)
        self.assertEqual(result_list[0].content, result.content)

    def test_merge_video_preview(self):
        """The preview of a video is merged into a result of another engine for
        the same video, also between a typed and a legacy result."""
        url = "https://www.youtube.com/watch?v=abc"
        preview = "https://i.ytimg.com/an_webp/abc/mqdefault_6s.webp"

        def legacy(**fields: str) -> LegacyResult:
            result = LegacyResult(url=url, title="v", engine="youtube", template="videos.html", **fields)
            result.normalize_result_fields()
            return result

        def typed(own_preview: str = "") -> Video:
            result = Video(url=url, title="v", engine="yandex videos", preview=own_preview)
            result.normalize_result_fields()
            return result

        for origin, other in (
            (typed(), legacy(preview=preview)),
            (legacy(), typed(preview)),
            (typed(), typed(preview)),
            (legacy(), legacy(preview=preview)),
        ):
            merge_two_main_results(origin, other)
            self.assertEqual(origin.preview, preview)

        origin = typed("https://video-preview.s3.yandex.net/own.mp4")
        merge_two_main_results(origin, legacy(preview=preview))
        self.assertEqual(origin.preview, "https://video-preview.s3.yandex.net/own.mp4")

    def test_normalize_text_types(self):
        res_none = LegacyResult(dict(url="https://example.org", title=None, content=None))
        res_none.normalize_result_fields()
        self.assertEqual(res_none.title, "")
        self.assertEqual(res_none.content, "")

        res_int = LegacyResult(dict(url="https://example.org", title=123, content=0))
        res_int.normalize_result_fields()
        self.assertEqual(res_int.title, "123")
        self.assertEqual(res_int.content, "0")
