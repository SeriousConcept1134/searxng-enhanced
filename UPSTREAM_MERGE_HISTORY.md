# Upstream Merge History (SearXNG Dev Branch)

This document tracks how upstream changes from `searxng/searxng` (master) are
brought into the `dev` branch of this fork.

---

## 2026-12-26: Merge of upstream master `34c191342`

Upstream had 20 new commits since `8394d4f5b`.  They were merged into `dev` with
a merge commit: no conflicts, git merged `searx/settings.yml` and
`searx/enginelib/__init__.py` (the only files changed on both sides).

| Upstream commits | Notes |
| :--- | :--- |
| `2396f9f9c`, `06c57d66c` Python packages | curl_cffi 0.17.1, pyyaml 6.0.5, markdown-it-py 4.4.0: recreate `local/py3` (`./manage pyenv.install`) and pull the dev image. |
| `3d7dbb6a3` remove the engine `command` | Security (remote command execution); the fork does not use it. |
| `f1f69fe65`, `a2522c85b`, `3293be4ab`, `65d37f292`, `d8ac114e2`, `83df62b08`, `9d6818d9a`, `351ea65e1` engine fixes | yahoo, keenable, seznam, duckduckgo weather, wttr, exaapi, tiger. |
| `7338ddb46`, `34c191342` new engines | parallelapi and yioop, both inactive. |
| `8a0c3b7db` xpath: impersonated browser | Used by torch. |
| `bb5d8579f` cache: no "-" and "." in table names | The caches of the fork use valid names. |
| `f37dc91c1` Sec-Fetch headers | Only with the limiter. |
| `5dededd83`, `b034a411c` GitHub actions | Lockfile of upstream's workflows; `fork-container.yml` keeps its pinned SHAs. |
| `d370bd309`, `d32e8c0b9` | Contributing guide, watch script of the client. |

Tested with the new packages: unit tests, linters and searches through the
proxies of the production (Google CSE, Yandex, Brave, Yahoo, YouTube, Pinterest,
Kickass, GitHub, Stack Overflow, Bing images, Wikipedia ..).

---

## 2026-12-16: Merge of upstream master `8394d4f5b`

Upstream had 1 new commit since `24d2ed53d`.  It was merged into `dev` with a
merge commit (`git merge --no-ff upstream/master`): no conflicts, the fork
changes other functions of `searx/utils.py` (Anubis headers, embedded stream
URLs).  The unit tests (with the 5 new ones of upstream) pass on the merge.

| Upstream commit | Notes |
| :--- | :--- |
| `8394d4f5b` [fix] utils: humanize_bytes and humanize_number past the last unit (#7043) | Fixes an `IndexError` for sizes from 1024⁵ bytes and numbers from 1000⁵.  Visible: file sizes in IEC units (KiB, MiB, GiB ..), billions as `G` instead of `B` (e.g. view counts), 1000 / 1024 already shown in the next unit. |

---

## 2026-12-12: Merge of upstream master `24d2ed53d`

Upstream had 4 new commits since `810901eb5`.  They were merged into `dev` with
a merge commit (`git merge --no-ff upstream/master`): no conflicts, the fork
does not change the files of these commits.  A merge keeps the commits of the
fork (no force push, clones just pull); small upstream updates are merged this
way as long as they merge cleanly.

| Upstream commit | Notes |
| :--- | :--- |
| `24d2ed53d` [upd] web-client (simple): Bump @biomejs/biome (#7040) | Biome 2.6.10: the sources of the theme pass `npm run lint`, the built theme is unchanged. |
| `782b59810` [upd] github-actions: Bump actions/setup-node from 7.1.0 to 7.2.0 (#7039) | Upstream CI only. |
| `01a122555` [fix] engine - yandex: use documented base_url for the search endpoints | Tested through ProtonVPN (the production route of Yandex): results, no errors. |
| `48ae2d32d` [fix] engine - yandex: follow the redirect to the country specific domain | See above. |

---

## 2026-12: Re-implementation on upstream master `810901eb5`

The fork was 9 months behind upstream (663 upstream commits) and upstream had
reworked large parts the fork depends on (curl_cffi network stack, typed
Video/Image results, preferences, Google/Bing engines, container build).
Instead of rebasing the 65 commits of the fork one by one, every feature was
re-implemented as one commit on top of upstream master `810901eb5`, using the
old `dev` branch as the specification.

The old `dev` branch is preserved as tag **`dev-pre-rebase-2026-12`**.

### Ported features

| Commit | Notes |
| :--- | :--- |
| `[feat] simple theme: add a dynamic light / dark theme toggle` | Inline script moved to `main/theme.ts` (inline scripts are blocked by a `script-src 'self'` CSP). |
| `[feat] search: add results-per-page selector to video and image search` | Page stitching (`searx/search/multipaging.py`) uses the engine's `page_size`, follows next-page tokens correctly and extends the engine timeout by the number of pages. |
| `[feat] simple theme: add video grid view and grid size sliders` | Grid view and sizes are preferences (cookies, preferences URL, settings.yml defaults). |
| `[feat] simple theme: lazy load embedded videos and prevent autoplay` | Builds on upstream's YouTube referrer policy fix (Error 153). |
| `[feat] search: highlight the category of bang searches and purge bangs` | Only the bangs the server parsed are purged (no engine list in the client settings). |
| `[fix] simple theme: keep the selected category when a filter changes` | |
| `[feat] preferences: save the preferences without leaving the page` | Restores engine descriptions, enable/disable all engines and copy hash, which the old implementation had removed. |
| `[feat] simple theme: truncate long result descriptions` | Split by a DOM range; also applied to results of the infinite scroll plugin. |
| `[feat] simple theme: emphasize keywords and add a highlighting switch` | The switch is a preference. |
| `[mod] simple theme: refresh image results, thumbnails and pagination` | Adapted to upstream's new thumbnail layout. |
| `[mod] ci: build the fork's container image with container/Dockerfile` | Upstream merged the builder/dist Dockerfiles. |
| `[doc] README: replace README.rst by the README.md of the fork` | |
| `[fix] youtube_noapi: restore descriptions and fix paging` | Also fixes upstream's `KeyError: 'lengthText'` on the next page. |
| `[fix] wikicommons: show the thumbnail of video results` | |

### Not ported

| Change of the old `dev` branch | Reason |
| :--- | :--- |
| Google engines (Android GSA user agents and parsing, thumbnails, high-res YouTube thumbnails, Google News article URLs) | Upstream dropped the GSA user agents. In December 2026 both implementations fail: upstream's requests get HTTP 403 (upstream issue #6835), the GSA requests get HTTP 200 but the parser finds no results. Google needs a new fix. |
| Bing Images: removal of PUA characters | Upstream's reworked engine (internal API) no longer returns these characters. |
| Wikicommons: `iiurlwidth=250` | Wikimedia now rounds thumbnail sizes to standard widths, no more HTTP 429. |
| `gsa_useragents.txt` changes | File removed upstream. |
| Cherry-picked upstream commits (see below) | Contained in upstream master. |

---

## 2026-03-23: Cherry-picks from upstream

Local hashes refer to the old `dev` branch (tag `dev-pre-rebase-2026-12`).

**Date of Analysis**: 2026-03-23
**Status**: 11 commits analyzed. 8 merged (5 with manual conflict resolution), 3 skipped.

---

### 1. Merged Commits (Clean)

The following commits were identified as cleanly mergeable and were cherry-picked directly.

| Upstream Hash | Local Hash | Description |
| :--- | :--- | :--- |
| `6c7e9c197` | `90050d4a4` | [upd] github-actions: Bump actions/cache from 5.0.3 to 5.0.4 |
| `8ad72872b` | `7f3bd3154` | [upd] github-actions: Bump github/codeql-action from 4.32.6 to 4.33.0 |
| `c589b56d6` | `b79e11eb5` | [upd] web-client (simple): Bump the minor group |

---

### 2. Merged Commits (Conflict Resolution)

The following commits required manual intervention to preserve fork-specific enhancements.

#### [feat] Autocomplete focus/blur (`5ab3ef774`)
*   **Local Hash**: `643a01d40`
*   **Resolution**: 
    *   **Preserved**: `form?.requestSubmit()` from our fork to ensure category synchronization (e.g., staying in Videos category) remains functional.
    *   **Adopted**: Focus/Blur logic (auto-open/close) and Escape key support from upstream.
    *   **Rejected**: Upstream's `form?.submit()` which bypasses custom listeners.

#### [enh] Rework bing engine (`6521190bb`)
*   **Local Hash**: `df1b998cf`
*   **Resolution**:
    *   **Adopted**: Upstream's new shared locale logic (`mkt` parameter and header-based market settings) and updated XPath selectors for Web, News, and Video results.
    *   **Preserved**: Fork-specific sanitization in `bing_images.py` (PUA character removal) and the Zero-Width Space hack (`\u200B`) which prevents descriptions from being stripped when they match titles.

#### [upd] Bump vite in /client/simple (`3810dc9d1`)
*   **Local Hash**: `398501bc4`
*   **Resolution**:
    *   **Manual Update**: Manually updated `package.json` to version `8.0.0` and regenerated `package-lock.json`.
    *   **Asset Rebuild**: Cleaned `searx/static/themes/simple/` and ran `./manage themes.all` to generate fresh assets. This was necessary because upstream's pre-built assets conflict with our custom UI source code.

#### [fix] google: switch to using "Google App" for Android useragent (`2c1ce3b`)
*   **Local Hash**: `9738511ac`
*   **Resolution**:
    *   **Adopted**: Resolved all conflicts in `google.py` in favor of the upstream commit's version to maintain compatibility with the new Android User Agent layout.

#### [fix] google engine - don't set __Secure-ENID in the HTTP header (`c4f51aa`)
*   **Local Hash**: `c96bbfc8a`
*   **Resolution**:
    *   **Manual Application**: The header was surgically removed from our refactored `google.py` implementation.
    *   **Adopted**: Upstream's optimization to remove the redundant `__Secure-ENID` header, as the Android GSA parsing logic only requires the User-Agent.

---

### 3. Skipped Commits

The following commits were skipped because the fork contains superior or incompatible implementations.

| Upstream Hash | Description | Reasoning |
| :--- | :--- | :--- |
| `2bb8ac17c` | [fix] Youtube referrerpolicy | Fork has a more robust implementation for video player embedding and policy. |
| `4c4ed4b19` | [fix] google engine thumbnails | Fork has enhanced thumbnail extraction and multi-paging logic that supersedes this. |
| `2bf5f00e7` | [build] /static | Upstream pre-built static assets are based on master; we generate our own based on fork changes. |
