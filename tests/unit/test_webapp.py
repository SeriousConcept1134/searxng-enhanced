# SPDX-License-Identifier: AGPL-3.0-or-later
# pylint: disable=missing-module-docstring,disable=missing-class-docstring,invalid-name

import json
import babel
from mock import Mock

import searx.webapp
import searx.search
import searx.search.processors
from searx.result_types import Video
from searx.result_types._base import MainResult

from searx.results import Timing
from searx.preferences import Preferences
from tests import SearxTestCase


class ViewsTestCase(SearxTestCase):  # pylint: disable=too-many-public-methods

    def setUp(self):
        super().setUp()

        # skip init function (no external HTTP request)
        def dummy(*args, **kwargs):  # pylint: disable=unused-argument
            pass

        self.setattr4test(searx.search.processors.PROCESSORS, 'init', dummy)

        # set some defaults
        test_results = [
            MainResult(
                title="First Test",
                url="http://first.test.xyz",
                content="first test content",
                engine="startpage",
            ),
            MainResult(
                title="Second Test",
                url="http://second.test.xyz",
                content="second test content",
                engine="youtube",
            ),
        ]
        for r in test_results:
            r.normalize_result_fields()
        timings = [
            Timing(engine='startpage', total=0.8, load=0.7),
            Timing(engine='youtube', total=0.9, load=0.6),
        ]

        def search_mock(search_self, *args):  # pylint: disable=unused-argument
            search_self.result_container = Mock(
                get_ordered_results=lambda: test_results,
                answers={},
                corrections=set(),
                suggestions=set(),
                infoboxes=[],
                unresponsive_engines=set(),
                results=test_results,
                results_length=lambda: len(test_results),
                get_timings=lambda: timings,
                redirect_url=None,
                engine_data={},
            )
            search_self.search_query.locale = babel.Locale.parse("en-US", sep='-')

        self.setattr4test(searx.search.Search, 'search', search_mock)

        original_preferences_get_value = Preferences.get_value

        def preferences_get_value(preferences_self, user_setting_name: str):
            if user_setting_name == 'theme':
                return 'simple'
            return original_preferences_get_value(preferences_self, user_setting_name)

        self.setattr4test(Preferences, 'get_value', preferences_get_value)

        # to see full diffs
        self.maxDiff = None  # pylint: disable=invalid-name

    def test_index_empty(self):
        result = self.client.post('/')
        self.assertEqual(result.status_code, 200)
        self.assertIn(b'<div class="title"><h1>SearXNG</h1><svg', result.data)
        self.assertIn(b'class="searxng-logo-color"', result.data)

    def test_index_html_post(self):
        result = self.client.post('/', data={'q': 'test'})
        self.assertEqual(result.status_code, 308)
        self.assertEqual(result.location, '/search')

    def test_index_html_get(self):
        result = self.client.post('/?q=test')
        self.assertEqual(result.status_code, 308)
        self.assertEqual(result.location, '/search?q=test')

    def test_search_empty_html(self):
        result = self.client.post('/search', data={'q': ''})
        self.assertEqual(result.status_code, 200)
        self.assertIn(b'<div class="title"><h1>SearXNG</h1><svg', result.data)

    def test_search_empty_json(self):
        result = self.client.post('/search', data={'q': '', 'format': 'json'})
        self.assertEqual(result.status_code, 400)

    def test_search_empty_csv(self):
        result = self.client.post('/search', data={'q': '', 'format': 'csv'})
        self.assertEqual(result.status_code, 400)

    def test_search_empty_rss(self):
        result = self.client.post('/search', data={'q': '', 'format': 'rss'})
        self.assertEqual(result.status_code, 400)

    def test_search_html(self):
        result = self.client.post('/search', data={'q': 'test'})

        self.assertIn(
            b'<span class="url_o1"><span class="url_i1">http://second.test.xyz</span></span>',
            result.data,
        )
        self.assertIn(b'<span class="site_name">Test</span>', result.data)
        self.assertIn(
            b'<p class="content">\n    second <span class="highlight">test</span> ',
            result.data,
        )

    def test_search_html_sidebar_default(self):
        # the bang of the dummy engine selects its category "general"
        result = self.client.post('/search', data={'q': '!gd test'})

        self.assertIn(b'data-sidebar="general:response_time">', result.data)
        self.assertIn(b'data-sidebar="general:apis">', result.data)

    def test_search_html_sidebar_remembered(self):
        self.client.set_cookie('sidebar_open', 'general%3Asuggestions.general%3Aresponse_time')
        self.client.set_cookie('sidebar_closed', 'general%3Aapis')
        result = self.client.post('/search', data={'q': '!gd test'})

        self.assertIn(b'data-sidebar="general:response_time" open>', result.data)
        self.assertIn(b'data-sidebar="general:apis">', result.data)

    def test_search_html_sidebar_other_category(self):
        self.client.set_cookie('sidebar_open', 'images%3Aresponse_time')
        result = self.client.post('/search', data={'q': '!gd test'})

        self.assertIn(b'data-sidebar="general:response_time">', result.data)

    def test_search_html_sidebar_unknown_key(self):
        self.client.set_cookie('sidebar_open', 'general%3Aresponse')
        result = self.client.post('/search', data={'q': '!gd test'})

        self.assertIn(b'data-sidebar="general:response_time">', result.data)

    def test_search_html_engine_filter(self):
        result = self.client.post('/search', data={'q': 'test'})

        self.assertIn(b'<div id="engine_filter"', result.data)
        for engine in (b'startpage', b'youtube'):
            self.assertIn(b'data-engines="' + engine + b'"', result.data)
            item = b'value="%s" checked><span class="engine-name">%s</span><span class="result-count">1</span>'
            self.assertIn(item % (engine, engine), result.data)

    def test_search_html_engine_filter_remembered(self):
        self.client.set_cookie('engine_filter_hidden', 'youtube')
        result = self.client.post('/search', data={'q': 'test'})

        self.assertIn(b'data-engines="youtube" hidden>', result.data)
        self.assertIn(b'data-engines="startpage">', result.data)
        self.assertIn(b'value="youtube"><span class="engine-name">youtube</span>', result.data)
        self.assertIn(b'value="startpage" checked><span class="engine-name">startpage</span>', result.data)
        self.assertIn(b'>Engines: 1/2</button>', result.data)

    def test_engine_filter_hidden(self):
        cookies = 'engine_filter_hidden=google%20cse%2Cyoutube'
        with searx.webapp.app.test_request_context(headers={'Cookie': cookies}):
            self.assertEqual(searx.webapp.engine_filter_hidden(), {'google cse', 'youtube'})
            self.assertTrue(searx.webapp.hidden_by_engine_filter({'youtube'}))
            self.assertTrue(searx.webapp.hidden_by_engine_filter({'youtube', 'google cse'}))
            self.assertFalse(searx.webapp.hidden_by_engine_filter({'youtube', 'startpage'}))
            self.assertFalse(searx.webapp.hidden_by_engine_filter(set()))

        with searx.webapp.app.test_request_context():
            self.assertEqual(searx.webapp.engine_filter_hidden(), set())

    def test_image_proxify_referer_hosts(self):
        self.setattr4test(searx.webapp, 'image_referer', lambda url: 'https://r.test/' if 'cdn.r.test' in url else None)
        with searx.webapp.app.test_request_context():
            searx.webapp.sxng_request.preferences = Mock(get_value=lambda name: False)  # image proxy turned off
            self.assertEqual(searx.webapp.image_proxify('https://other.test/a.jpg'), 'https://other.test/a.jpg')
            self.assertRegex(searx.webapp.image_proxify('https://cdn.r.test/a.jpg') or '', r'^/image\?url=')

    def test_preview_proxify(self):
        with searx.webapp.app.test_request_context():
            searx.webapp.sxng_request.preferences = Mock(get_value=lambda name: False)  # image proxy turned off
            self.assertRegex(
                searx.webapp.preview_proxify('https://c.test/p.mp4'), r'^/image\?url=https%3A%2F%2Fc\.test'
            )
            self.assertEqual(searx.webapp.preview_proxify(''), '')

    def test_thumbnail_with_preview(self):
        template = searx.webapp.app.jinja_env.from_string(
            "{% from 'simple/macros.html' import result_thumbnail with context %}"
            "{{ result_thumbnail(result, image_proxify) }}"
        )
        with searx.webapp.app.test_request_context():
            searx.webapp.sxng_request.preferences = Mock(get_value=lambda name: False)

            def render(preview: str = '') -> str:
                return template.render(
                    result=Video(url='https://v.test/1', title='v', thumbnail='https://t.test/1.jpg', preview=preview),
                    image_proxify=searx.webapp.image_proxify,
                    preview_attributes=searx.webapp.preview_attributes,
                )

            clip = render(preview='https://c.test/p.mp4')
            self.assertIn('data-preview="/image?url=https%3A%2F%2Fc.test%2Fp.mp4', clip)
            self.assertNotIn('data-preview-type', clip)
            self.assertIn('data-preview-type="image"', render(preview='https://i.test/an_webp/x.webp?du=3000'))
            self.assertNotIn('data-preview', render())

    def test_image_proxy_video_range(self):
        url = 'https://c.test/p.mp4'
        signature = searx.webapp.new_hmac(searx.webapp.settings['server']['secret_key'], url.encode())
        requests = []

        def stream(content_type: str, status_code: int):
            headers = {'Content-Type': content_type, 'Content-Length': '4', 'Content-Range': 'bytes 0-3/10'}

            def fake_stream(**kwargs):
                requests.append(kwargs)
                return Mock(status_code=status_code, headers=headers), iter([b'abcd'])

            return fake_stream

        self.setattr4test(searx.webapp, 'http_stream', stream('video/mp4', 206))
        result = self.client.get('/image', query_string={'url': url, 'h': signature}, headers={'Range': 'bytes=0-3'})
        self.assertEqual(result.status_code, 206)
        self.assertEqual(result.headers['Content-Range'], 'bytes 0-3/10')
        self.assertEqual(result.data, b'abcd')
        self.assertEqual(requests[0]['headers']['Range'], 'bytes=0-3')

        self.setattr4test(searx.webapp, 'http_stream', stream('text/html', 200))
        self.assertEqual(self.client.get('/image', query_string={'url': url, 'h': signature}).status_code, 400)

    def test_sidebar_attributes(self):
        cookies = 'sidebar_open=images%3Asuggestions.images%3Aapis; sidebar_closed=images%3Ainfoboxes'
        template = searx.webapp.app.jinja_env.from_string('{{ sidebar_attributes(key, default) }}')

        def attributes(key: str, default: bool = False, categories: tuple[str, ...] = ('images',)) -> str:
            return template.render(key=key, default=default, selected_categories=categories)

        with searx.webapp.app.test_request_context(headers={'Cookie': cookies}):
            self.assertEqual(attributes('apis'), ' data-sidebar="images:apis" open')
            self.assertEqual(attributes('infoboxes', True), ' data-sidebar="images:infoboxes"')
            self.assertEqual(attributes('engine_messages', True), ' data-sidebar="images:engine_messages" open')
            self.assertEqual(attributes('response_time'), ' data-sidebar="images:response_time"')
            self.assertEqual(attributes('apis', categories=('general',)), ' data-sidebar="general:apis"')
            self.assertEqual(
                attributes('apis', categories=('general', 'images')), ' data-sidebar="general+images:apis"'
            )

    def test_index_json(self):
        result = self.client.post('/', data={'q': 'test', 'format': 'json'})
        self.assertEqual(result.status_code, 308)

    def test_search_json(self):
        result = self.client.post('/search', data={'q': 'test', 'format': 'json'})
        result_dict = json.loads(result.data.decode())

        self.assertEqual('test', result_dict['query'])
        self.assertEqual(len(result_dict['results']), 2)
        self.assertEqual(result_dict['results'][0]['content'], 'first test content')
        self.assertEqual(result_dict['results'][0]['url'], 'http://first.test.xyz')

    def test_index_csv(self):
        result = self.client.post('/', data={'q': 'test', 'format': 'csv'})
        self.assertEqual(result.status_code, 308)

    def test_search_csv(self):
        result = self.client.post('/search', data={'q': 'test', 'format': 'csv'})
        self.assertEqual(
            b'title,url,content,host,engine,score,type\r\n'
            + b'First Test,http://first.test.xyz,first test content,first.test.xyz,startpage,0,result\r\n'
            + b'Second Test,http://second.test.xyz,second test content,second.test.xyz,youtube,0,result\r\n',
            result.data,
        )

    def test_index_rss(self):
        result = self.client.post('/', data={'q': 'test', 'format': 'rss'})
        self.assertEqual(result.status_code, 308)

    def test_search_rss(self):
        result = self.client.post('/search', data={'q': 'test', 'format': 'rss'})

        self.assertIn(b'<description>Search results for "test" - SearXNG</description>', result.data)

        self.assertIn(b'<title>First Test</title>', result.data)

        self.assertIn(b'<link>http://first.test.xyz</link>', result.data)

        self.assertIn(b'<description>first test content</description>', result.data)

    def test_redirect_about(self):
        result = self.client.get('/about')
        self.assertEqual(result.status_code, 302)

    def test_info_page(self):
        result = self.client.get('/info/en/search-syntax')
        self.assertEqual(result.status_code, 200)
        self.assertIn(b'<h1>Search syntax</h1>', result.data)

    def test_health(self):
        result = self.client.get('/healthz')
        self.assertEqual(result.status_code, 200)
        self.assertIn(b'OK', result.data)

    def test_preferences(self):
        result = self.client.get('/preferences')
        self.assertEqual(result.status_code, 200)
        self.assertIn(b'<form id="search_form" method="post" action="/preferences"', result.data)
        self.assertIn(b'<div id="categories_container">', result.data)
        self.assertIn(b'<legend id="pref_ui_locale">Interface language</legend>', result.data)

    def test_page_with_header_logo(self):
        result = self.client.get('/preferences')

        self.assertIn(b'<a class="logo" href="/" aria-label="SearXNG"><svg', result.data)
        self.assertIn(b'class="searxng-logo-color"', result.data)

    def test_preferences_background_save(self):
        headers = {'X-Requested-With': 'XMLHttpRequest'}
        result = self.client.post('/preferences', data={'safesearch': '2'}, headers=headers)
        self.assertEqual(result.status_code, 204)
        self.assertTrue(any(c.startswith('safesearch=2;') for c in result.headers.getlist('Set-Cookie')))

        result = self.client.post('/preferences', data={'safesearch': '9'}, headers=headers)
        self.assertEqual(result.status_code, 400)

    def test_style_menu(self):
        result = self.client.get('/')

        self.assertIn(b'<html class="no-js theme-auto center-alignment-no"', result.data)
        self.assertIn(b'<span>Auto</span>', result.data)
        self.assertIn(b'data-style="auto" aria-pressed="true">Auto</button>', result.data)
        self.assertIn(b'data-style="latte" aria-pressed="false">Catppuccin Latte</button>', result.data)
        self.assertIn(b'data-style="mocha" data-dark aria-pressed="false">Catppuccin Mocha</button>', result.data)

    def test_style_menu_dark_style(self):
        self.client.set_cookie('simple_style', 'mocha')
        result = self.client.get('/')

        self.assertIn(b'<html class="no-js theme-mocha dark-style center-alignment-no"', result.data)
        self.assertIn(b'<span>Catppuccin Mocha</span>', result.data)
        self.assertIn(b'data-style="mocha" data-dark aria-pressed="true">', result.data)
        self.assertIn(b'data-style="auto" aria-pressed="false">', result.data)

    def test_style_menu_light_style(self):
        self.client.set_cookie('simple_style', 'latte')
        result = self.client.get('/')

        self.assertIn(b'<html class="no-js theme-latte center-alignment-no"', result.data)

    def test_preferences_styles(self):
        result = self.client.get('/preferences')

        self.assertNotIn(b'id="theme_menu"', result.data)
        self.assertIn(b'<option value="dark">Dark</option>', result.data)
        self.assertIn(b'<option value="gruvboxmat">Gruvbox Material</option>', result.data)

    def test_manifest_style_colors(self):
        for style, colors in (('auto', 'light'), ('latte', 'light'), ('black', 'black'), ('mocha', 'dark')):
            self.client.set_cookie('simple_style', style)
            manifest = json.loads(self.client.get('/manifest.json').data)

            background = searx.webapp.get_setting(f'brand.pwa_colors.background_color_{colors}')
            self.assertEqual(manifest['background_color'], background, style)

    def test_browser_locale(self):
        result = self.client.get('/preferences', headers={'Accept-Language': 'zh-tw;q=0.8'})
        self.assertEqual(result.status_code, 200)
        self.assertIn(
            b'<option value="zh-Hant-TW" selected="selected">',
            result.data,
            'Interface locale ignored browser preference.',
        )
        self.assertIn(
            b'<option value="zh-Hant-TW" selected="selected">',
            result.data,
            'Search language ignored browser preference.',
        )

    def test_browser_empty_locale(self):
        result = self.client.get('/preferences', headers={'Accept-Language': ''})
        self.assertEqual(result.status_code, 200)
        self.assertIn(
            b'<option value="en" selected="selected">', result.data, 'Interface locale ignored browser preference.'
        )

    def test_locale_occitan(self):
        result = self.client.get('/preferences?locale=oc')
        self.assertEqual(result.status_code, 200)
        self.assertIn(
            b'<option value="oc" selected="selected">', result.data, 'Interface locale ignored browser preference.'
        )

    def test_stats(self):
        result = self.client.get('/stats')
        self.assertEqual(result.status_code, 200)
        self.assertIn(b'<h1>Engine stats</h1>', result.data)

    def test_robots_txt(self):
        result = self.client.get('/robots.txt')
        self.assertEqual(result.status_code, 200)
        self.assertIn(b'Allow: /', result.data)

    def test_opensearch_xml(self):
        result = self.client.get('/opensearch.xml')
        self.assertEqual(result.status_code, 200)
        self.assertIn(
            b'<Description>SearXNG is a metasearch engine that respects your privacy.</Description>', result.data
        )

    def test_favicon(self):
        result = self.client.get('/favicon.ico')
        result.close()
        self.assertEqual(result.status_code, 200)

    def test_config(self):
        result = self.client.get('/config')
        self.assertEqual(result.status_code, 200)
        json_result = result.get_json()
        self.assertTrue(json_result)
