// SPDX-License-Identifier: AGPL-3.0-or-later

/**
 * Grid view of video results and the size slider of video and image results.
 * The changes are applied without a page reload and stored in the
 * preferences (cookies): ``video_grid``, ``video_grid_size`` and
 * ``image_grid_size``.
 */

import { listen } from "../toolkit.ts";
import { setCookie } from "../util/cookie.ts";

const results = document.getElementById("results");
const gridToggle = document.querySelector<HTMLInputElement>("input#video_grid");
const gridSize = document.querySelector<HTMLInputElement>("input#grid_size");
const gridSizeFilter = document.getElementById("grid_size_filter");

if (gridToggle) {
  listen("change", gridToggle, () => {
    results?.classList.toggle("video-grid", gridToggle.checked);
    if (gridSizeFilter) {
      gridSizeFilter.hidden = !gridToggle.checked;
    }
    setCookie("video_grid", gridToggle.checked ? "1" : "0");
  });
}

if (gridSize) {
  const { preference, cssVar } = gridSize.dataset;

  if (cssVar) {
    listen("input", gridSize, () => {
      results?.style.setProperty(cssVar, `${gridSize.value}px`);
    });
  }

  if (preference) {
    listen("change", gridSize, () => setCookie(preference, gridSize.value));
  }
}
