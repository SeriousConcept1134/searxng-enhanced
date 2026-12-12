# SPDX-License-Identifier: AGPL-3.0-or-later
# pylint: disable=missing-module-docstring,disable=missing-class-docstring,invalid-name

import pathlib
import re

from searx import simple_styles

from tests import SearxTestCase

STYLES_FOLDER = pathlib.Path(__file__).parents[2] / "client" / "simple" / "src" / "less" / "styles"


class TestSimpleStyles(SearxTestCase):

    def test_styles_of_the_client(self):
        """Every style besides auto, light, dark and black (definitions.less)
        has a stylesheet in the client."""
        imported = re.findall(r'^@import "(\w+)\.less";$', (STYLES_FOLDER / "all.less").read_text(), re.M)
        styles = [name for name in simple_styles.STYLES if name not in ("auto", "light", "dark", "black")]

        self.assertCountEqual(imported, styles)
        for name in styles:
            stylesheet = (STYLES_FOLDER / f"{name}.less").read_text()
            self.assertIn(f":root.theme-{name} {{", stylesheet)
