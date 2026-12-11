// SPDX-License-Identifier: AGPL-3.0-or-later

/**
 * Light / dark theme toggle in the top navigation.
 *
 * Switches between the light style and the user's preferred dark style
 * (``dark`` or ``black``) without reloading the page.  The selection is
 * persisted in the ``simple_style`` cookie (the preference used by the
 * server) and the preferred dark style in ``preferred_dark_style``.
 */

import { listen } from "../toolkit.ts";
import { getCookie, setCookie } from "../util/cookie.ts";

type Style = "auto" | "light" | "dark" | "black";
type DarkStyle = "dark" | "black";

const STYLES: Style[] = ["auto", "light", "dark", "black"];

const html = document.documentElement;
const toggle = document.getElementById("theme-toggle");

const isDarkStyle = (style: string | undefined): style is DarkStyle => style === "dark" || style === "black";

const currentStyle = (): Style => STYLES.find((style) => html.classList.contains(`theme-${style}`)) ?? "auto";

const effectiveIsDark = (style: Style): boolean =>
  style === "auto" ? window.matchMedia("(prefers-color-scheme: dark)").matches : isDarkStyle(style);

const preferredDarkStyle = (style: Style): DarkStyle => {
  if (isDarkStyle(style)) return style;
  const cookie = getCookie("preferred_dark_style");
  return isDarkStyle(cookie) ? cookie : "dark";
};

const updateToggle = (element: HTMLElement, isDark: boolean, preferredDark: DarkStyle): void => {
  element.classList.toggle("is-dark", isDark);
  const label = element.querySelector("span");
  if (label) {
    // the label names the style a click switches to
    let key = "textLight";
    if (!isDark) {
      key = preferredDark === "black" ? "textBlack" : "textDark";
    }
    label.textContent = element.dataset[key] ?? "";
  }
};

if (toggle) {
  // With the "auto" style the server can't know the browser's color scheme,
  // so sync the toggle with the scheme that is actually displayed.
  const style = currentStyle();
  updateToggle(toggle, effectiveIsDark(style), preferredDarkStyle(style));

  listen("click", toggle, (event: MouseEvent) => {
    event.preventDefault();

    const style = currentStyle();
    const preferredDark = preferredDarkStyle(style);
    const newStyle: Style = effectiveIsDark(style) ? "light" : preferredDark;

    for (const name of STYLES) {
      html.classList.remove(`theme-${name}`);
    }
    html.classList.add(`theme-${newStyle}`);

    updateToggle(toggle, isDarkStyle(newStyle), preferredDark);
    setCookie("simple_style", newStyle);
    setCookie("preferred_dark_style", preferredDark);
  });
}
