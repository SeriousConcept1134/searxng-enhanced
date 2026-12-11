// SPDX-License-Identifier: AGPL-3.0-or-later

// same lifetime as the preference cookies set by the server (COOKIE_MAX_AGE)
const COOKIE_MAX_AGE = 60 * 60 * 24 * 365 * 5;

export const getCookie = (name: string): string | undefined => {
  for (const cookie of document.cookie.split("; ")) {
    const [key, ...value] = cookie.split("=");
    if (key === name) return decodeURIComponent(value.join("="));
  }
  return undefined;
};

export const setCookie = (name: string, value: string): void => {
  // biome-ignore lint/suspicious/noDocumentCookie: the Cookie Store API is not supported by all browsers
  document.cookie = `${name}=${encodeURIComponent(value)}; max-age=${COOKIE_MAX_AGE}; path=/; SameSite=Lax`;
};
