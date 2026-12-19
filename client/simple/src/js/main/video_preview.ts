// SPDX-License-Identifier: AGPL-3.0-or-later

/**
 * Preview of video results: while the mouse rests on the thumbnail, the short
 * clip of the video (``data-preview`` of the thumbnail link, a URL of the image
 * proxy) plays muted over the thumbnail, or an animated image is shown
 * (``data-preview-type="image"``, e.g. the moving thumbnails of YouTube).  No
 * preview on touch screens: they have no hover, a tap opens the video.
 */

import { listen } from "../toolkit.ts";

const HOVER_DELAY = 300;

let current: HTMLAnchorElement | null = null;
let timer: number | undefined;

const stopPreview = (): void => {
  window.clearTimeout(timer);
  current?.querySelector(".thumbnail_preview")?.remove();
  current = null;
};

const createClip = (): HTMLVideoElement => {
  const video = document.createElement("video");
  video.muted = true;
  video.loop = true;
  video.playsInline = true;
  video.autoplay = true;
  video.addEventListener("playing", () => video.classList.add("ready"), { once: true });
  return video;
};

const createAnimatedImage = (): HTMLImageElement => {
  const image = document.createElement("img");
  image.alt = "";
  image.addEventListener("load", () => image.classList.add("ready"), { once: true });
  return image;
};

const showPreview = (link: HTMLAnchorElement, src: string): void => {
  const preview = link.dataset.previewType === "image" ? createAnimatedImage() : createClip();
  preview.className = "thumbnail_preview";
  preview.setAttribute("aria-hidden", "true");
  // shown when it is ready, the thumbnail stays if the preview fails
  preview.addEventListener("error", () => preview.remove(), { once: true });
  preview.src = src;
  link.append(preview);
};

listen("pointerover", document, (event: PointerEvent) => {
  if (event.pointerType === "touch") return;

  const link = (event.target as Element | null)?.closest<HTMLAnchorElement>("a.thumbnail_link[data-preview]") ?? null;
  if (link === current) return;

  stopPreview();
  const src = link?.dataset.preview;
  if (!(link && src)) return;

  current = link;
  timer = window.setTimeout(() => showPreview(link, src), HOVER_DELAY);
});

listen("pointerout", document, (event: PointerEvent) => {
  // the pointer has left the window
  if (!event.relatedTarget) stopPreview();
});
