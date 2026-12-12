# SPDX-License-Identifier: AGPL-3.0-or-later
"""Names of the web sites, shown above the URL of a result like on Google's
results page (e.g. *YouTube* instead of ``youtube.com``).

The name of a site is taken from:

1. the built-in list :py:obj:`KNOWN_SITES` of big sites (many of them declare
   no name or an odd one),
2. the site names that engines deliver with their results, remembered per site
   (host without ``www.``): Brave's site names (:py:obj:`FROM_SEARCH_ENGINE`)
   are preferred to the ``og:site_name`` of the pages that Google CSE delivers
   (:py:obj:`FROM_PAGE`),
3. otherwise the name of the domain, capitalized: ``www.deviantart.com`` -->
   *Deviantart*, ``mlcjapanese.co.jp`` --> *Mlcjapanese*
   (:py:obj:`domain_name`).

Names that look like taglines (too long, ``Name - Slogan``) are not used, like
on Google's results page.  The remembered names are stored in the SQLite
database ``ui.site_names.db_url`` (default: in the temporary directory, in a
container it is lost when the container is recreated):

.. code:: yaml

   ui:
     site_names:
       db_url: /var/cache/searxng/site_names.db
"""

from __future__ import annotations

import threading
import typing as t
from urllib.parse import urlparse

from searx import get_setting
from searx.cache import ExpireCacheCfg, ExpireCacheSQLite

if t.TYPE_CHECKING:
    from urllib.parse import ParseResult

FROM_SEARCH_ENGINE = 2
"""Rank of a site name chosen by a search engine (Brave)."""

FROM_PAGE = 1
"""Rank of a site name the page declares (``og:site_name``)."""

NAME_MAX_LENGTH = 32
TAGLINE_SEPARATORS = (" | ", " - ", " – ", " — ", ": ")

SECOND_LEVEL_DOMAINS = {
    "ac",
    "co",
    "com",
    "edu",
    "gob",
    "gov",
    "ltd",
    "me",
    "mil",
    "ne",
    "net",
    "nic",
    "or",
    "org",
    "plc",
}
"""Second level domains under country code domains (``co.uk``, ``ne.jp`` ..):
the name of the site is the label before them."""

EXPIRE = 60 * 60 * 24 * 30
"""Seconds a remembered site name is kept."""

KNOWN_SITES: dict[str, str] = {
    "adobe.com": "Adobe",
    "aliexpress.com": "AliExpress",
    "amazon.co.uk": "Amazon",
    "amazon.com": "Amazon",
    "amazon.de": "Amazon",
    "apple.com": "Apple",
    "archive.org": "Internet Archive",
    "artstation.com": "ArtStation",
    "askubuntu.com": "Ask Ubuntu",
    "bandcamp.com": "Bandcamp",
    "bbc.co.uk": "BBC",
    "bbc.com": "BBC",
    "behance.net": "Behance",
    "bing.com": "Bing",
    "booking.com": "Booking.com",
    "britannica.com": "Britannica",
    "canva.com": "Canva",
    "cnn.com": "CNN",
    "dailymotion.com": "Dailymotion",
    "developer.mozilla.org": "MDN Web Docs",
    "deviantart.com": "DeviantArt",
    "dictionary.cambridge.org": "Cambridge Dictionary",
    "discord.com": "Discord",
    "docs.python.org": "Python documentation",
    "dribbble.com": "Dribbble",
    "dropbox.com": "Dropbox",
    "duckduckgo.com": "DuckDuckGo",
    "ebay.com": "eBay",
    "etsy.com": "Etsy",
    "facebook.com": "Facebook",
    "fandom.com": "Fandom",
    "flickr.com": "Flickr",
    "geeksforgeeks.org": "GeeksforGeeks",
    "gettyimages.com": "Getty Images",
    "github.com": "GitHub",
    "gitlab.com": "GitLab",
    "goodreads.com": "Goodreads",
    "google.com": "Google",
    "imdb.com": "IMDb",
    "imgur.com": "Imgur",
    "instagram.com": "Instagram",
    "linkedin.com": "LinkedIn",
    "maps.google.com": "Google Maps",
    "mediawiki.org": "MediaWiki",
    "medium.com": "Medium",
    "merriam-webster.com": "Merriam-Webster",
    "microsoft.com": "Microsoft",
    "mozilla.org": "Mozilla",
    "nasa.gov": "NASA",
    "nationalgeographic.com": "National Geographic",
    "netflix.com": "Netflix",
    "npmjs.com": "npm",
    "nytimes.com": "The New York Times",
    "openstreetmap.org": "OpenStreetMap",
    "paypal.com": "PayPal",
    "pexels.com": "Pexels",
    "pinterest.com": "Pinterest",
    "pixiv.net": "pixiv",
    "play.google.com": "Google Play",
    "pypi.org": "PyPI",
    "python.org": "Python",
    "quora.com": "Quora",
    "reddit.com": "Reddit",
    "serverfault.com": "Server Fault",
    "shutterstock.com": "Shutterstock",
    "soundcloud.com": "SoundCloud",
    "spotify.com": "Spotify",
    "stackexchange.com": "Stack Exchange",
    "stackoverflow.com": "Stack Overflow",
    "steampowered.com": "Steam",
    "superuser.com": "Super User",
    "telegram.org": "Telegram",
    "theguardian.com": "The Guardian",
    "threads.net": "Threads",
    "tiktok.com": "TikTok",
    "tripadvisor.com": "Tripadvisor",
    "twitch.tv": "Twitch",
    "twitter.com": "X",
    "unsplash.com": "Unsplash",
    "vimeo.com": "Vimeo",
    "w3schools.com": "W3Schools",
    "walmart.com": "Walmart",
    "whatsapp.com": "WhatsApp",
    "who.int": "World Health Organization",
    "wikibooks.org": "Wikibooks",
    "wikidata.org": "Wikidata",
    "wikihow.com": "wikiHow",
    "wikimedia.org": "Wikimedia",
    "wikinews.org": "Wikinews",
    "wikipedia.org": "Wikipedia",
    "wikiquote.org": "Wikiquote",
    "wikisource.org": "Wikisource",
    "wikiversity.org": "Wikiversity",
    "wikivoyage.org": "Wikivoyage",
    "wiktionary.org": "Wiktionary",
    "x.com": "X",
    "yahoo.com": "Yahoo",
    "yelp.com": "Yelp",
    "youtu.be": "YouTube",
    "youtube-nocookie.com": "YouTube",
    "youtube.com": "YouTube",
}
"""Names of big sites, for the site and its subdomains (the most specific
entry wins: ``developer.mozilla.org`` before ``mozilla.org``)."""

_CACHE: ExpireCacheSQLite | None = None
_CACHE_LOCK = threading.Lock()


def _cache() -> ExpireCacheSQLite:
    global _CACHE  # pylint: disable=global-statement
    with _CACHE_LOCK:
        if _CACHE is None:
            _CACHE = ExpireCacheSQLite.build_cache(
                ExpireCacheCfg(
                    name="SITE_NAMES",
                    db_url=get_setting("ui.site_names.db_url", "") or "",
                    MAXHOLD_TIME=EXPIRE,
                )
            )
        return _CACHE


def site_host(host: str) -> str:
    """The host of a site: lower case, without ``www.``."""
    host = host.lower().rstrip(".")
    return host[4:] if host.startswith("www.") else host


def valid_name(name: str) -> str:
    """The name if it is usable as site name, otherwise an empty string
    (taglines like ``Name - Your Guide to ..``, too long names)."""
    name = " ".join(name.split())
    if len(name) > NAME_MAX_LENGTH or any(sep in name for sep in TAGLINE_SEPARATORS):
        return ""
    return name


def domain_name(host: str) -> str:
    """The name of a site that is not known: the label of its domain (without
    subdomains and top level domain), capitalized.  IP addresses and hosts
    without a domain are returned as they are."""
    labels = host.split(".")
    if len(labels) < 2 or ":" in host or labels[-1].isdigit():
        return host
    label = labels[-2]
    if len(labels) > 2 and len(labels[-1]) == 2 and label in SECOND_LEVEL_DOMAINS:
        label = labels[-3]
    try:
        label = label.encode("ascii").decode("idna")
    except UnicodeError:
        pass
    return label.capitalize()


def known_name(host: str) -> str:
    """The name of the site from :py:obj:`KNOWN_SITES`, if any."""
    labels = host.split(".")
    for i in range(len(labels) - 1):
        name = KNOWN_SITES.get(".".join(labels[i:]))
        if name:
            return name
    return ""


def remember(url: str, name: str, rank: int) -> None:
    """Remember the site name an engine delivered for the site of ``url``.  A
    name is not replaced by a name of a lower rank (:py:obj:`FROM_SEARCH_ENGINE`,
    :py:obj:`FROM_PAGE`)."""
    host = site_host(urlparse(url).hostname or "")
    name = valid_name(name)
    if not (host and name) or known_name(host):
        return
    cached: tuple[str, int] | None = _cache().get(host)
    if cached and (cached[1] > rank or tuple(cached) == (name, rank)):
        return
    _cache().set(host, (name, rank), expire=EXPIRE)


def site_name(parsed_url: "ParseResult") -> str:
    """The name of the site of a result URL (see module documentation)."""
    host = site_host(parsed_url.hostname or parsed_url.netloc)
    if name := known_name(host):
        return name
    cached: tuple[str, int] | None = _cache().get(host)
    return cached[0] if cached else domain_name(host)
