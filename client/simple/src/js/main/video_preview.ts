// SPDX-License-Identifier: AGPL-3.0-or-later

/**
 * Preview of video results: while the mouse rests on the thumbnail, the short
 * clip of the video (``data-preview`` of the thumbnail link, a URL of the image
 * proxy) plays muted over the thumbnail.  No preview on touch screens: they
 * have no hover, a tap opens the video.
 */

import { listen } from "../toolkit.ts";

const HOVER_DELAY = 300;

let current: HTMLAnchorElement | null = null;
let timer: number | undefined;

const stopPreview = (): void => {
  window.clearTimeout(timer);
  current?.querySelector("video.thumbnail_preview")?.remove();
  current = null;
};

const playPreview = (link: HTMLAnchorElement, src: string): void => {
  const video = document.createElement("video");
  video.className = "thumbnail_preview";
  video.muted = true;
  video.loop = true;
  video.playsInline = true;
  video.autoplay = true;
  video.setAttribute("aria-hidden", "true");
  // shown when the first frames have arrived, the thumbnail stays if the clip fails
  video.addEventListener("playing", () => video.classList.add("playing"), { once: true });
  video.addEventListener("error", () => video.remove(), { once: true });
  video.src = src;
  link.append(video);
};

listen("pointerover", document, (event: PointerEvent) => {
  if (event.pointerType === "touch") return;

  const link = (event.target as Element | null)?.closest<HTMLAnchorElement>("a.thumbnail_link[data-preview]") ?? null;
  if (link === current) return;

  stopPreview();
  const src = link?.dataset.preview;
  if (!(link && src)) return;

  current = link;
  timer = window.setTimeout(() => playPreview(link, src), HOVER_DELAY);
});

listen("pointerout", document, (event: PointerEvent) => {
  // the pointer has left the window
  if (!event.relatedTarget) stopPreview();
});
