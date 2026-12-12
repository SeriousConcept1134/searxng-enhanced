# SPDX-License-Identifier: AGPL-3.0-or-later
"""Styles of the simple theme, the color schemes of the preference
``simple_style``.  The colors of a style are defined in the client
(``client/simple/src/less/definitions.less`` and ``less/styles/``).

A dark style is rendered with the class ``dark-style`` on top of the colors
of the ``dark`` style: the colors a dark style does not define, the dark
variants of the select arrows and of the code highlighting.  The style
``auto`` follows the color scheme of the browser.
"""

import typing as t


class SimpleStyle(t.NamedTuple):
    """A style of the simple theme."""

    label: str
    """Name of the style in the UI, if empty the name of the style is
    translated."""

    dark: bool


STYLES: dict[str, SimpleStyle] = {
    "auto": SimpleStyle("", False),
    "light": SimpleStyle("", False),
    "latte": SimpleStyle("Catppuccin Latte", False),
    "dark": SimpleStyle("", True),
    "black": SimpleStyle("", True),
    "paulgo": SimpleStyle("PaulGO", True),
    "frappe": SimpleStyle("Catppuccin Frappé", True),
    "macchiato": SimpleStyle("Catppuccin Macchiato", True),
    "mocha": SimpleStyle("Catppuccin Mocha", True),
    "kagi": SimpleStyle("Kagi", True),
    "brave": SimpleStyle("Brave", True),
    "moa": SimpleStyle("Moa", True),
    "night": SimpleStyle("Night", True),
    "dracula": SimpleStyle("Dracula", True),
    "gruvbox": SimpleStyle("Gruvbox", True),
    "gruvboxmat": SimpleStyle("Gruvbox Material", True),
    "everforest": SimpleStyle("Everforest", True),
    "nord": SimpleStyle("Nord", True),
    "matcha": SimpleStyle("Matcha", True),
    "evergarden": SimpleStyle("Evergarden", True),
}
