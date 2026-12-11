// SPDX-License-Identifier: AGPL-3.0-or-later

/**
 * Truncate long result descriptions (preference ``result_truncation``).  The
 * text after ``result_truncation_limit`` characters is hidden, a button after
 * the visible text shows / hides the rest.
 */

import { listen, settings } from "../toolkit.ts";

const limit = settings.result_truncation_limit ?? 330;

// nothing is hidden if the rest is shorter than this
const MIN_HIDDEN_LENGTH = 20;

// a cut is moved to the end of the word, if the word ends within this range
const MAX_WORD_END_DISTANCE = 20;
const WHITESPACE = /\s/;

const TOGGLE_ICON = `<svg width="14" height="8" viewBox="0 0 14 8" aria-hidden="true">
<rect width="14" height="8" rx="1.5" ry="1.5"/>
<circle cx="3.5" cy="4" r="1.1"/><circle cx="7" cy="4" r="1.1"/><circle cx="10.5" cy="4" r="1.1"/>
</svg>`;

/** Returns the text node and the offset in it where the description is cut. */
const findCut = (element: HTMLElement): [Text, number] | undefined => {
  const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
  let count = 0;

  for (let node = walker.nextNode() as Text | null; node; node = walker.nextNode() as Text | null) {
    const text = node.data;
    if (count + text.length > limit) {
      const offset = limit - count;
      const wordEnd = text.slice(offset).search(WHITESPACE);
      if (wordEnd >= 0 && wordEnd < MAX_WORD_END_DISTANCE) {
        return [node, offset + wordEnd];
      }
      return [node, offset];
    }
    count += text.length;
  }
  return undefined;
};

const truncate = (element: HTMLElement): void => {
  if (element.dataset.truncated) return;
  element.dataset.truncated = "1";

  const text = element.textContent ?? "";
  if (text.length < limit + MIN_HIDDEN_LENGTH) return;

  const cut = findCut(element);
  if (!cut) return;

  // move everything after the cut into a hidden element, partially selected
  // elements (e.g. a highlighted word) are split
  const range = document.createRange();
  range.setStart(cut[0], cut[1]);
  range.setEndAfter(element.lastChild as Node);

  const hidden = document.createElement("span");
  hidden.className = "content-hidden";
  hidden.append(range.extractContents());

  const button = document.createElement("button");
  button.type = "button";
  button.className = "btn-toggle-content";
  button.setAttribute("aria-expanded", "false");
  button.setAttribute("aria-label", settings.translations?.show_full_text ?? "");
  button.innerHTML = TOGGLE_ICON;

  element.append(hidden, button);
};

const truncateResults = (root: ParentNode): void => {
  for (const content of root.querySelectorAll<HTMLElement>("article.result .content")) {
    truncate(content);
  }
};

truncateResults(document);

// results appended by the infinite scroll plugin
const urls = document.getElementById("urls");
if (urls) {
  new MutationObserver(() => truncateResults(urls)).observe(urls, { childList: true });
}

listen("click", ".btn-toggle-content", function (this: HTMLButtonElement) {
  const expanded = this.getAttribute("aria-expanded") !== "true";
  this.setAttribute("aria-expanded", String(expanded));
  this.parentElement?.classList.toggle("content-expanded", expanded);
});
