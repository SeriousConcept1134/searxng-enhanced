// SPDX-License-Identifier: AGPL-3.0-or-later

/**
 * Remembers the open state of the collapsible boxes in the sidebar of the
 * results page (``<details data-sidebar="key">``).  The keys of the boxes the
 * user has opened or closed are stored in the cookies ``sidebar_open`` and
 * ``sidebar_closed`` (separated by dots); the server renders the boxes of the
 * next results pages in this state.
 */

import { getCookie, setCookie } from "../util/cookie.ts";

const keys = (cookie: string): string[] => (getCookie(cookie) ?? "").split(".").filter(Boolean);

const remember = (key: string, open: boolean): void => {
  const opened = keys("sidebar_open").filter((item) => item !== key);
  const closed = keys("sidebar_closed").filter((item) => item !== key);
  (open ? opened : closed).push(key);
  setCookie("sidebar_open", opened.join("."));
  setCookie("sidebar_closed", closed.join("."));
};

for (const details of document.querySelectorAll<HTMLDetailsElement>("details[data-sidebar]")) {
  details.addEventListener("toggle", () => {
    const { sidebar } = details.dataset;
    if (sidebar) {
      remember(sidebar, details.open);
    }
  });
}
