// SPDX-License-Identifier: AGPL-3.0-or-later

/**
 * Places a dropdown menu (a popover) below its button, towards the side of the
 * page with more room.
 */
export const placePopover = (popover: HTMLElement, anchor: HTMLElement): void => {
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
