# Windows 11: bring the Docker deployment up to date

Instructions for **Claude Code on Windows 11**. The user runs this fork
(`ghcr.io/seriousconcept1134/searxng-enhanced:latest`) on Windows with Docker
Desktop, in a deployment folder that started as a clone of
[searxng-docker](https://github.com/searxng/searxng-docker). The same setup on
the user's Linux machine was updated in December 2026; this file describes that
state. Bring the Windows folder to the same state.

What changed on Linux (the Windows setup most likely has none of it yet):

- **FlareSolverr** (new service `flaresolverr`): a real browser that passes the
  JavaScript challenges of Etymonline, PyPI, Bandcamp and Startpage.
- **Volume `searxng-cache`** for `/var/cache/searxng`: the browser's cookies
  survive a recreated container.
- **Old CSS mounts removed**: mounts of `size_adjustment.min.css*` over
  `sxng-ltr.min.css*` override the new theme and break the layout.
- **`SEARXNG_CONTACT_URL`** environment variable.
- **Site names** of the results (from Brave and Google CSE) are remembered in
  `/var/cache/searxng/site_names.db` (`ui.site_names.db_url`), in the volume
  `searxng-cache`.
- **`settings.yml`**: browser solver; Google web/images/news/videos/scholar
  disabled (Google blocks scraping; "google cse", "google cse images" and
  "google cse videos" replace them, enabled by default); Bing web switched
  off (Bing serves unrelated results or a CAPTCHA to SearXNG; Bing images,
  news and videos stay); engine routing through WARP, ProtonVPN or direct;
  PyPI, ecosyste.ms and Startpage active.

Added on Windows on 2026-12-19, **the Linux machine needs it too** (see
[Linux (podman)](#linux-podman)):

- **WARP failover**: WARP's health check tests websites outside Cloudflare
  (the tunnel can pass Cloudflare's own sites while all others time out).
  `warp-watchdog` (new service, script `warp-watchdog.sh`) restarts WARP when
  the check fails; `proxy-failover` (new service, glider) is SearXNG's default
  route: WARP while it passes the check, else ProtonVPN (gluetun), else a
  direct connection, back to WARP when it passes again.

## Rules

1. Ask the user for the deployment folder if it is not obvious (the folder with
   `docker-compose.yaml` and `searxng\settings.yml`).
2. **Secrets**: never print, copy or change `server.secret_key` in
   `settings.yml` or the ProtonVPN WireGuard key (in `.env`, e.g.
   `PROTON_PRIVATE_KEY`). Mask them when showing files. Never use the Linux
   machine's keys: one WireGuard key must not be used by two machines.
3. **Keep the Windows machine's own values**: `TZ`, `SEARXNG_BASE_URL` /
   `SEARXNG_HOSTNAME`, published ports, the `.env` file, and services that are
   not in the reference below (e.g. `caddy`).
4. Back up every file before changing it, next to it, e.g.
   `docker-compose.yaml.pre-flaresolverr.bak`.
5. If the Windows setup has no `warp-proxy` or no `gluetun` service, stop and
   ask the user: the engine routing below depends on both.
6. Show the user the planned changes (a diff of both files) and wait for an OK
   before writing them. Ask again before `docker compose up` (it restarts the
   user's search engine).
7. Use PowerShell; call `curl.exe` (in Windows PowerShell 5 `curl` is an alias
   of `Invoke-WebRequest`).

## 1. Inspect

```powershell
docker compose version          # Compose v2 is required
docker compose ps
docker compose config --services
```

Read `docker-compose.yaml`, `.env` (names only, values masked) and
`searxng\settings.yml` (secret masked) and compare them with the references
below.

## 2. `docker-compose.yaml`

Make it match this reference. Replace every `<keep ...>` with the value of the
existing Windows file; keep services that are not listed here unchanged.

```yaml
services:
  redis:
    image: valkey/valkey:8-alpine
    container_name: searxng-redis
    restart: unless-stopped
    command: valkey-server --save "" --appendonly no  # keep persistence off
    networks:
      - searxng-net
    logging:
      driver: "json-file"
      options:
        max-size: "1m"
        max-file: "1"

  warp-proxy:
    image: ghcr.io/mon-ius/docker-warp-socks:v8
    container_name: searxng-warp
    restart: unless-stopped
    environment:
      # pins the IPv4 endpoint (for hosts without IPv6)
      - WARP_SERVER=162.159.192.1
    networks:
      - searxng-net
    # Healthy when a website outside Cloudflare is reachable through WARP: the
    # tunnel can pass Cloudflare's own sites while all others time out
    # (2026-12-19).  warp-watchdog restarts WARP when it is unhealthy.
    healthcheck:
      test:
        - CMD-SHELL
        - >-
          curl -fsS -o /dev/null -m 8 -x socks5h://localhost:9091 http://www.msftconnecttest.com/connecttest.txt
          || curl -fsS -o /dev/null -m 8 -x socks5h://localhost:9091 https://connectivitycheck.gstatic.com/generate_204
      interval: 30s
      timeout: 20s
      retries: 3
      start_period: 60s

  proxy-failover:
    # The default route of SearXNG (settings.yml: outgoing.proxies): WARP while
    # it passes the check, else ProtonVPN (gluetun), else a direct connection;
    # back to WARP when it passes the check again.  Checks every 30 sec.
    image: nadoo/glider:latest
    container_name: searxng-proxy-failover
    restart: unless-stopped
    depends_on:
      - warp-proxy
      - gluetun
    command:
      - -listen
      - socks5://:9091
      - -forward
      - socks5://warp-proxy:9091#priority=300
      - -forward
      - http://gluetun:8888#priority=200
      - -forward
      - direct://#priority=100
      - -strategy
      - ha
      - -check
      - http://www.msftconnecttest.com/connecttest.txt#expect=200
      - -checkinterval
      - "30"
      - -checktimeout
      - "10"
    networks:
      - searxng-net
    logging:
      driver: "json-file"
      options:
        max-size: "1m"
        max-file: "1"

  warp-watchdog:
    # restarts WARP when its health check fails, see warp-watchdog.sh
    image: docker:cli
    container_name: searxng-warp-watchdog
    restart: unless-stopped
    init: true
    network_mode: none
    entrypoint: ["sh", "/warp-watchdog.sh"]
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock
      - ./warp-watchdog.sh:/warp-watchdog.sh:ro
    logging:
      driver: "json-file"
      options:
        max-size: "1m"
        max-file: "1"

  gluetun:
    image: qmcgaw/gluetun:latest
    container_name: searxng-gluetun
    cap_add:
      - NET_ADMIN
    devices:
      - /dev/net/tun:/dev/net/tun
    environment:
      - VPN_SERVICE_PROVIDER=protonvpn
      - VPN_TYPE=wireguard
      - WIREGUARD_PRIVATE_KEY=${PROTON_PRIVATE_KEY}   # <keep the Windows reference to its key>
      - FREE_ONLY=on          # restrict to free-tier servers only
      # Free tier: United States, Netherlands, Mexico, Canada, Poland,
      # Romania, Singapore, Switzerland, Japan
      - SERVER_COUNTRIES=Poland,Romania,Switzerland,Netherlands
      - HTTPPROXY=on
      - HTTPPROXY_STEALTH=on  # strips X-Forwarded-For headers
      - HTTPPROXY_LOG=on
      - HTTPPROXY_LISTENING_ADDRESS=:8888
      - TZ=<keep the Windows value>
      # DO NOT set UPDATER_PERIOD, it breaks the free-tier server lists
    networks:
      - searxng-net
    restart: unless-stopped

  flaresolverr:
    # real browser that passes JavaScript challenges for some engines
    # (settings.yml: outgoing.browser_solver), only reachable in searxng-net
    image: ghcr.io/flaresolverr/flaresolverr:latest
    container_name: searxng-flaresolverr
    restart: unless-stopped
    environment:
      - LOG_LEVEL=info
      - TZ=<same value as in the gluetun service>
    shm_size: 1gb
    mem_limit: 1536m
    networks:
      - searxng-net
    logging:
      driver: "json-file"
      options:
        max-size: "1m"
        max-file: "1"

  searxng:
    image: ghcr.io/seriousconcept1134/searxng-enhanced:latest
    container_name: searxng
    restart: unless-stopped
    depends_on:
      redis:
        condition: service_started
      # not WARP: SearXNG has to start while WARP is down
      proxy-failover:
        condition: service_started
      flaresolverr:
        condition: service_started
    ports:
      - "<keep the Windows value, Linux: 127.0.0.1:8080:8080>"
    environment:
      - SEARXNG_BASE_URL=<keep the Windows value>
      - SEARXNG_SETTINGS_PATH=/etc/searxng/settings.yml
      - SEARXNG_DEBUG=1
      - SEARXNG_CONTACT_URL=https://github.com/SeriousConcept1134/searxng-enhanced/issues
    entrypoint:
      - sh
      - -c
      - |
        rm -f /usr/local/searxng/searx/engines/__pycache__/*.pyc
        rm -f /usr/local/searxng/searx/network/__pycache__/*.pyc
        exec /usr/local/searxng/entrypoint.sh
    volumes:
      - ./searxng:/etc/searxng:ro
      # data that outlives the container (cookies of the browser solver)
      - searxng-cache:/var/cache/searxng
      # NO mounts into /usr/local/searxng (old CSS, engine patches or a custom
      # logo: the logo is an SVG in the image, the theme styles recolor it)
    networks:
      - searxng-net

networks:
  searxng-net:
    driver: bridge

volumes:
  searxng-cache:
```

### `warp-watchdog.sh`

Create it next to `docker-compose.yaml`, with **LF line endings** (`sh` fails
on CRLF). Check in the deployment folder, the result must be `False`:

```powershell
[IO.File]::ReadAllText("$PWD\warp-watchdog.sh").Contains([char]13)
```

The script:

```sh
#!/bin/sh
# Restarts the WARP container when its health check fails: no website outside
# Cloudflare is reachable through WARP (docker-compose.yaml, warp-proxy).  A
# restart registers a new WARP device and builds a new tunnel.  After a restart
# that did not help, the next one waits twice as long (5 min, 10 min .. 2 h),
# so Cloudflare's registration service is not flooded.  Meanwhile the traffic
# goes through the fallback routes of proxy-failover.

CONTAINER="${WARP_CONTAINER:-searxng-warp}"
CHECK_INTERVAL="${CHECK_INTERVAL:-30}"
MIN_WAIT="${MIN_WAIT:-300}"
MAX_WAIT="${MAX_WAIT:-7200}"

log() {
    echo "$(date -u '+%Y-%m-%d %H:%M:%S') $*"
}

wait_time=$MIN_WAIT
log "watching $CONTAINER"
while true; do
    sleep "$CHECK_INTERVAL"
    status=$(docker inspect --format '{{.State.Health.Status}}' "$CONTAINER" 2>/dev/null)
    case "$status" in
        healthy)
            wait_time=$MIN_WAIT
            ;;
        unhealthy)
            log "$CONTAINER is unhealthy, restarting it"
            if docker restart "$CONTAINER" >/dev/null; then
                log "$CONTAINER restarted, next check in ${wait_time}s"
            else
                log "restart of $CONTAINER failed"
            fi
            sleep "$wait_time"
            wait_time=$((wait_time * 2))
            [ "$wait_time" -gt "$MAX_WAIT" ] && wait_time=$MAX_WAIT
            ;;
    esac
done
```

## 3. `searxng\settings.yml`

Make it match this reference; keep the existing `secret_key` line unchanged.

```yaml
# see https://docs.searxng.org/admin/settings/settings.html#settings-use-default-settings
use_default_settings: true
server:
  # base_url is defined in the SEARXNG_BASE_URL environment variable
  secret_key: <keep the existing line, never print it>
  limiter: false  # enable this when running the instance for a public usage on the internet
  image_proxy: true
valkey:
  url: redis://redis:6379/0

ui:
  # names of the sites above the URL of the results (from Brave, Google CSE),
  # in the volume searxng-cache: they survive a recreated container
  site_names:
    db_url: /var/cache/searxng/site_names.db

outgoing:
  # FlareSolverr (docker-compose service "flaresolverr"): a real browser passes
  # the JavaScript challenges of etymonline, pypi, bandcamp and startpage
  browser_solver:
    url: http://flaresolverr:8191/v1
    # in the volume searxng-cache: the cookies survive a recreated container
    db_url: /var/cache/searxng/browser_solver.db
  proxies:
    all://:
      # WARP, else ProtonVPN, else direct (docker-compose.yaml: proxy-failover)
      - socks5h://proxy-failover:9091
  request_timeout: 15.0

general:
  # Debug mode, only for development. Is overwritten by ${SEARXNG_DEBUG}
  debug: false

search:
  # ban time in seconds after engine errors
  ban_time_on_fail: 5
  # max ban time in seconds after engine errors
  max_ban_time_on_fail: 5
  suspended_times:
    SearxEngineAccessDenied: 60
    SearxEngineCaptcha: 60
    SearxEngineTooManyRequests: 20
    cf_SearxEngineCaptcha: 60
    cf_SearxEngineAccessDenied: 60
    recaptcha_SearxEngineCaptcha: 60

engines:
  - name: brave
    engine: brave
    disabled: false
    retries: 0
    timeout: 5.0
    proxies:
      http:
        - http://gluetun:8888
      https:
        - http://gluetun:8888

  # Google blocks scraping (JavaScript challenge / HTTP 403, upstream issue
  # #6835); Google results come from "google cse", "google cse images" and
  # "google cse videos", which are enabled by default.
  - name: google
    disabled: true

  - name: google videos
    disabled: true

  - name: google images
    disabled: true

  - name: google news
    disabled: true

  - name: google scholar
    disabled: true

  # Bing web serves unrelated results, an empty page or a CAPTCHA to SearXNG
  # (also to browser sessions of the browser solver); bing images, news and
  # videos work
  - name: bing
    inactive: true

  - name: yandex
    engine: yandex
    disabled: false
    retries: 0
    timeout: 3.0
    proxies:
      http:
        - http://gluetun:8888
      https:
        - http://gluetun:8888

  - name: duckduckgo
    engine: duckduckgo
    shortcut: ddg

  - name: duckduckgo images
    engine: duckduckgo_extra
    categories: [images]
    ddg_category: images
    shortcut: ddi

  - name: duckduckgo videos
    engine: duckduckgo_extra
    categories: [videos]
    ddg_category: videos
    shortcut: ddv

  - name: duckduckgo news
    engine: duckduckgo_extra
    categories: [news]
    ddg_category: news
    shortcut: ddn

  # blocked when routed through WARP, work through ProtonVPN (gluetun)

  - name: stackoverflow
    proxies:
      http:
        - http://gluetun:8888
      https:
        - http://gluetun:8888

  - name: askubuntu
    proxies:
      http:
        - http://gluetun:8888
      https:
        - http://gluetun:8888

  - name: superuser
    proxies:
      http:
        - http://gluetun:8888
      https:
        - http://gluetun:8888

  - name: unsplash
    proxies:
      http:
        - http://gluetun:8888
      https:
        - http://gluetun:8888

  - name: bing videos
    proxies:
      http:
        - http://gluetun:8888
      https:
        - http://gluetun:8888

  # the browser solver does not pass Bandcamp's challenge through WARP
  - name: bandcamp
    proxies:
      http:
        - http://gluetun:8888
      https:
        - http://gluetun:8888

  # blocked through WARP and ProtonVPN: direct connection (home IP)
  - name: picjumbo
    proxies: {}

  - name: pinterest
    proxies: {}

  # pypi.org works again with the browser solver; ecosyste.ms looks up packages
  # by name in all registries (PyPI included)
  - name: ecosystems
    inactive: false
    contact_email: "132124125+SeriousConcept1134@users.noreply.github.com"

  # works with the browser solver (~2 sec per search, 4-6 sec when the browser
  # has to pass Startpage's check again)
  - name: startpage
    inactive: false
```

Other files in `searxng\` (`limiter.toml`, `favicons.toml`) stay as they are.

## 4. Deploy (after the user's OK)

```powershell
# note the current image, it is removed after the new one works
$old = docker image inspect ghcr.io/seriousconcept1134/searxng-enhanced:latest --format '{{.Id}}'
docker compose pull
docker compose up -d
docker compose ps
docker logs searxng-flaresolverr --tail 5   # expect "Test successful!" and "Serving on ..."
docker logs searxng 2>&1 | Select-String -Pattern 'SearXNG|ERROR|Listening' | Select-Object -First 5
```

Compose v2 recreates containers whose image or configuration changed (no
`--force-recreate` needed). The `searxng` log shows the version, e.g.
`SearXNG <date>-<commit>` of the latest commit of `dev`.

## 5. Verify

```powershell
function Test-Search($q) {
  $sw = [Diagnostics.Stopwatch]::StartNew()
  # use the published port of the Windows setup
  $html = (curl.exe -s --data-urlencode "q=$q" http://127.0.0.1:8080/search) -join "`n"
  "{0,-18} results={1,-3} {2} ms" -f $q, ([regex]::Matches($html, '<article class="result')).Count, $sw.ElapsedMilliseconds
}
'!et house', '!pypi flask', '!bc radiohead', '!sp solar energy', 'climate change' |
  ForEach-Object { Test-Search $_ }
```

Expected on Linux:

| Search | First time | Later |
|---|---|---|
| `!et house` (Etymonline) | 0 results: the browser visit (up to 40 s through WARP) is longer than the engine timeout, it finishes in the background | ~8 results, < 1 s |
| `!pypi flask` | same as Etymonline | ~20 results, < 1 s |
| `!bc radiohead` (Bandcamp) | ~18 results, ~13 s | ~18 results, ~1 s |
| `!sp solar energy` (Startpage) | ~10 results, ~5 s (starts the browser) | ~10 results, ~2 s; 4–6 s when Startpage asks the browser to pass its check again |
| `climate change` | ~55–65 results (10 from Startpage), 2–6 s | same |

Wait a minute after the first round and run it again. Then check that the
cookies survive a recreated container:

```powershell
docker compose up -d --force-recreate searxng
'!et fox', '!pypi requests', '!bc portishead' | ForEach-Object { Test-Search $_ }   # all fast, with results
```

Check the WARP failover:

```powershell
docker inspect searxng-warp --format '{{.State.Health.Status}}'   # healthy (after ~1 min)
docker logs searxng-warp-watchdog                                  # "watching searxng-warp"
# the route of the default proxy: warp=on is WARP, warp=off is the fallback
docker exec searxng-warp curl -s -x socks5h://proxy-failover:9091 https://cloudflare.com/cdn-cgi/trace | Select-String '^warp='
```

Also open the instance in the browser: the theme (theme style menu, video
grid, results-per-page selector) must look right after a hard refresh
(Ctrl+F5).

## 6. Clean up (the user does not keep rollback images)

```powershell
docker rmi $old                       # the replaced image
docker volume ls -f dangling=true     # an old anonymous volume of /var/cache/searxng may be listed
```

Remove dangling volumes only after showing them to the user and getting an OK.
Remove the `*.bak` files only if the user asks.

## Linux (podman)

The Linux machine runs rootless podman with podman-compose. `warp-watchdog`
uses the Docker API through a socket; there it is podman's socket:

```bash
systemctl --user enable --now podman.socket   # without --now if Podman Desktop
                                              # already provides the socket
```

In `docker-compose.yaml` the service `warp-watchdog` mounts the directory of the
socket instead of `/var/run/docker.sock` (a mounted socket file is dead when the
socket is recreated); `1000` is the user's UID (`id -u`):

```yaml
    security_opt:
      - label=disable
    environment:
      - DOCKER_HOST=unix:///run/podman/podman.sock
    volumes:
      - /run/user/1000/podman:/run/podman
      - ./warp-watchdog.sh:/warp-watchdog.sh:ro
```

Images need their full names (`docker.io/nadoo/glider:latest`,
`docker.io/library/docker:cli`).

Podman does not remove a container other containers depend on.  To recreate
`warp-proxy`, remove its dependents first (the data of `searxng` is in the
volume `searxng-cache`):

```bash
podman rm -f searxng searxng-proxy-failover
podman-compose up -d --force-recreate --no-deps warp-proxy
podman-compose up -d --no-deps proxy-failover
podman-compose up -d --no-deps searxng
```

Podman runs the health checks with systemd timers: check that
`podman inspect --format '{{.State.Health.Status}}' searxng-warp` shows
`healthy` after a minute, and `podman logs searxng-warp-watchdog`.

The video previews of `!av` (short clips over the thumbnails) are loaded from
SearXNG's image proxy. If Caddy sends a Content-Security-Policy with
`default-src 'none'` (the `Caddyfile` of searxng-docker), add
`media-src 'self'` to it, else the browser refuses to play the clips. Both
machines send no Content-Security-Policy: their Caddy is a separate project
(`caddy-proxy`) that only proxies.

## Troubleshooting

- **A solver engine never returns results** and the FlareSolverr log shows
  `Timeout after 60.0 seconds`: the challenge is not passed through that
  route. Route the engine through gluetun (like `bandcamp` above).
- **FlareSolverr is killed / very slow**: Docker Desktop's WSL2 VM gets half of
  the RAM by default; FlareSolverr needs up to ~1.5 GB. Raise `memory=` in
  `%UserProfile%\.wslconfig` if needed.
- **Layout broken, old styles**: a leftover mount into
  `/usr/local/searxng/searx/static/`; remove it (a custom logo too).
- **An engine stays empty after errors**: engines are suspended for up to 60 s
  after an error (`search.suspended_times`); wait and retry.
- **WARP is down**: `searxng-warp` is `unhealthy`, the searches go through
  ProtonVPN meanwhile (`proxy-failover`). `warp-watchdog` restarts WARP (its
  log shows the restarts), after a restart that did not help it waits longer
  (5 min .. 2 h). If WARP stays down after several restarts, see the next
  entry.
- **The engines routed through WARP time out** (DuckDuckGo, Wikipedia, Google
  CSE ..) while ProtonVPN works, and the `searxng-warp` log shows
  `dns: lookup failed .. context deadline exceeded`: the WARP endpoint gets no
  tunnel from this network. Pin another endpoint in `warp-proxy` and recreate
  the container (`docker compose up -d --no-deps --force-recreate warp-proxy`).
  Endpoints that worked on Windows (2026-12): `WARP_SERVER=188.114.97.1`, or
  `WARP_SERVER=162.159.192.1` with `WARP_PORT=500`; `162.159.192.1` on the
  default port 2408 did not.

## Future updates

Code changes come with the image: `docker compose pull` and
`docker compose up -d`. If the Linux configuration changes again, this file is
updated in the repository.
