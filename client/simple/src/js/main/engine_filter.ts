// SPDX-License-Identifier: AGPL-3.0-or-later

/**
 * Filter of the results by the engines that found them: a dropdown menu at
 * the end of the search filters (``#engine_filter``).  An unticked engine
 * hides its results without a new search or reload of the page; a result
 * stays visible as long as one of its engines is ticked, the names of its
 * unticked engines are hidden in the result.  The results of pages loaded
 * later (infinite scroll) are filtered as well, and their engines are added
 * to the menu.
 *
 * The unticked engines are remembered in the cookie ``engine_filter_hidden``
 * (engine names separated by commas): the server renders the next results
 * pages with their results hidden, until the user ticks the engine again.
 *
 * The menu is a popover: it is not clipped by the (scrollable) filter bar,
 * and the browser closes it on a click outside of it, on a click on its
 * button and on Escape.
 */

import { listen } from "../toolkit.ts";
import { getCookie, setCookie } from "../util/cookie.ts";

const HIDDEN_COOKIE = "engine_filter_hidden";

const button = document.querySelector<HTMLButtonElement>("#engine_filter .engine-filter-button");
const menu = document.getElementById("engine_filter_menu");
const urls = document.getElementById("urls");
const list = menu?.querySelector<HTMLUListElement>("ul");
const allBox = menu?.querySelector<HTMLInputElement>(".engine-filter-all input");
const hiddenLabel = menu?.querySelector<HTMLElement>(".engine-filter-hidden");

const rememberedHidden = (): string[] => (getCookie(HIDDEN_COOKIE) ?? "").split(",").filter(Boolean);

// engines that are not in the menu of this page stay hidden
const rememberHidden = (boxes: HTMLInputElement[]): void => {
  const inMenu = new Set(boxes.map((box) => box.value));
  const hidden = rememberedHidden().filter((engine) => !inMenu.has(engine));
  hidden.push(...boxes.filter((box) => !box.checked).map((box) => box.value));
  setCookie(HIDDEN_COOKIE, hidden.join(","));
};

const resultEngines = (result: HTMLElement): string[] => (result.dataset.engines ?? "").split(",").filter(Boolean);

const results = (container: HTMLElement): HTMLElement[] =>
  Array.from(container.querySelectorAll<HTMLElement>("article.result[data-engines]"));

const engineBoxes = (container: HTMLUListElement): HTMLInputElement[] =>
  Array.from(container.querySelectorAll<HTMLInputElement>("input[value]"));

const addEngine = (container: HTMLUListElement, engine: string): HTMLInputElement | undefined => {
  const template = container.querySelector<HTMLLIElement>("li:has(input[value])");
  const item = template?.cloneNode(true) as HTMLLIElement | undefined;
  const box = item?.querySelector<HTMLInputElement>("input");
  const name = item?.querySelector<HTMLElement>(".engine-name");
  if (!(item && box && name)) return undefined;

  box.value = engine;
  box.checked = !rememberedHidden().includes(engine);
  name.textContent = engine;
  container.append(item);
  return box;
};

const updateCounts = (container: HTMLUListElement, resultsContainer: HTMLElement): void => {
  const counts = new Map<string, number>();
  for (const result of results(resultsContainer)) {
    for (const engine of resultEngines(result)) {
      counts.set(engine, (counts.get(engine) ?? 0) + 1);
    }
  }

  const boxes = new Map(engineBoxes(container).map((box) => [box.value, box]));
  for (const [engine, count] of counts) {
    const box = boxes.get(engine) ?? addEngine(container, engine);
    const label = box?.closest("label")?.querySelector<HTMLElement>(".result-count");
    if (label) {
      label.textContent = String(count);
    }
  }
};

const applyFilter = (container: HTMLUListElement, resultsContainer: HTMLElement): void => {
  const boxes = engineBoxes(container);
  const shown = new Set(boxes.filter((box) => box.checked).map((box) => box.value));

  let hidden = 0;
  for (const result of results(resultsContainer)) {
    result.hidden = !resultEngines(result).some((engine) => shown.has(engine));
    if (result.hidden) hidden += 1;

    for (const name of result.querySelectorAll<HTMLElement>(".engines > span, .result-engines > bdi")) {
      name.hidden = !shown.has(name.textContent ?? "");
    }
  }

  const all = shown.size === boxes.length;
  if (allBox) {
    allBox.checked = all;
    allBox.indeterminate = shown.size > 0 && !all;
  }
  if (button) {
    button.textContent = all ? (button.dataset.all ?? "") : `${button.dataset.label}: ${shown.size}/${boxes.length}`;
  }
  if (hiddenLabel) {
    hiddenLabel.hidden = hidden === 0;
    hiddenLabel.textContent = `${hidden} ${hiddenLabel.dataset.text ?? ""}`;
  }
};

// The menu opens below its button, towards the side with more room.
const placeMenu = (popover: HTMLElement, anchor: HTMLElement): void => {
  const rect = anchor.getBoundingClientRect();
  const viewport = document.documentElement.clientWidth;
  popover.style.top = `${rect.bottom + window.scrollY + 2}px`;
  popover.style.minWidth = `${rect.width}px`;
  if (rect.left + rect.width / 2 > viewport / 2) {
    popover.style.left = "auto";
    popover.style.right = `${viewport - rect.right - window.scrollX}px`;
  } else {
    popover.style.left = `${rect.left + window.scrollX}px`;
    popover.style.right = "auto";
  }
};

if (button && menu && list && urls) {
  listen("change", list, (event: Event) => {
    if (allBox && event.target === allBox) {
      for (const box of engineBoxes(list)) {
        box.checked = allBox.checked;
      }
    }
    rememberHidden(engineBoxes(list));
    applyFilter(list, urls);
  });

  menu.addEventListener("beforetoggle", (event: Event) => {
    if ((event as ToggleEvent).newState === "open") {
      placeMenu(menu, button);
    }
  });
  window.addEventListener("resize", () => {
    if (menu.matches(":popover-open")) {
      placeMenu(menu, button);
    }
  });
  // the button moves when the filter bar is scrolled
  button.closest(".search_filters")?.addEventListener("scroll", () => menu.hidePopover());

  new MutationObserver(() => {
    updateCounts(list, urls);
    applyFilter(list, urls);
  }).observe(urls, { childList: true });

  // the server renders the remembered state, the browser may restore other
  // ticks when the page is loaded from the history
  applyFilter(list, urls);
}
