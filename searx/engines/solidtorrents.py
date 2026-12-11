# SPDX-License-Identifier: AGPL-3.0-or-later
"""SolidTorrents (now Bitsearch)"""

from datetime import datetime
from urllib.parse import urlencode
import random

from searx.utils import extract_text, eval_xpath, eval_xpath_getindex

about = {
    "website": 'https://bitsearch.eu/',
    "wikidata_id": None,
    "official_api_documentation": None,
    "use_official_api": False,
    "require_api_key": False,
    "results": 'HTML',
}

categories = ['files']
paging = True

# base_url can be overwritten by a list of URLs in the settings.yml
base_url = 'https://bitsearch.eu'


def request(query, params):
    if isinstance(base_url, list):
        params['base_url'] = random.choice(base_url)
    else:
        params['base_url'] = base_url
    search_url = params['base_url'] + '/search?{query}'
    query = urlencode({'q': query, 'page': params['pageno']})
    params['url'] = search_url.format(query=query)
    return params


def response(resp):
    results = []
    dom = resp.html()

    for result in eval_xpath(dom, '//div[contains(@class, "torrent-result-card")]'):
        torrentfile = eval_xpath_getindex(result, './/a[starts-with(@href, "/download/torrent/")]/@href', 0, None)
        magnet = eval_xpath_getindex(result, './/a[starts-with(@href, "magnet:")]/@href', 0, None)
        title = eval_xpath_getindex(result, './/h3/a', 0, None)
        if torrentfile is None or magnet is None or title is None:
            continue

        # category, file size and date
        meta = [
            extract_text(span) for span in eval_xpath(result, './/div[contains(@class, "torrent-result-meta")][1]/span')
        ]
        meta += [""] * (3 - len(meta))

        params = {
            'seed': extract_text(eval_xpath(result, './/span[@data-swarm-field="seeders"]')),
            'leech': extract_text(eval_xpath(result, './/span[@data-swarm-field="leechers"]')),
            'title': extract_text(title),
            'url': resp.search_params['base_url'] + title.get('href'),
            'filesize': meta[1],
            'magnetlink': magnet,
            'torrentfile': resp.search_params['base_url'] + torrentfile,
            'metadata': meta[0],
            'template': "torrent.html",
        }

        try:
            params['publishedDate'] = datetime.strptime(meta[2], '%m/%d/%Y')
        except ValueError:
            pass

        results.append(params)

    return results
