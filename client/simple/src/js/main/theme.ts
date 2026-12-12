// SPDX-License-Identifier: AGPL-3.0-or-later

/**
 * Menu of the theme styles in the top navigation (``#theme_menu``).  A click on
 * a style applies it to the page without a reload and remembers it in the
 * cookie ``simple_style``, the preference the server renders the next pages
 * with.  A dark style (``data-dark``) gets the class ``dark-style``, see
 * ``searx/simple_styles.py``.
 *
 * The menu stays open after a click, to compare the styles; the browser closes
 * the popover on a click outside of it, on a click on its button and on Escape.
 */

import { listen } from "../toolkit.ts";
import { setCookie } from "../util/cookie.ts";
import { placePopover } from "../util/placePopover.ts";

const html = document.documentElement;
const button = document.querySelector<HTMLButtonElement>("#theme_menu .theme-menu-button");
const menu = document.getElementById("theme_menu_list");

const applyStyle = (item: HTMLButtonElement): void => {
  const { style } = item.dataset;
  if (!(style && menu)) return;

  for (const name of Array.from(html.classList)) {
    if (name.startsWith("theme-")) {
      html.classList.remove(name);
    }
  }
  html.classList.add(`theme-${style}`);
  html.classList.toggle("dark-style", "dark" in item.dataset);

  for (const other of menu.querySelectorAll<HTMLButtonElement>("button[data-style]")) {
    other.setAttribute("aria-pressed", String(other === item));
  }
  const label = button?.querySelector("span");
  if (label) {
    label.textContent = item.textContent;
  }
  setCookie("simple_style", style);
};

if (button && menu) {
  listen("click", "#theme_menu_list button[data-style]", function (this: HTMLButtonElement) {
    applyStyle(this);
  });

  menu.addEventListener("beforetoggle", (event: Event) => {
    if ((event as ToggleEvent).newState === "open") {
      placePopover(menu, button);
    }
  });
  window.addEventListener("resize", () => {
    if (menu.matches(":popover-open")) {
      placePopover(menu, button);
    }
  });
}
