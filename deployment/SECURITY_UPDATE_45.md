# Update 45 - security fixes from the Tribastion VAPT report (20 Nov 2026)

| Report finding | What changed |
|---|---|
| WAPT-01 (High) uploaded files readable without login | `/media/...` is now served by Django (`portal/media_views.py`) to **signed-in people only** (401 otherwise). Feedback screenshots are never served here. HTML and other risky types are sent as downloads, never shown inline. |
| WAPT-05 (Medium) Back button shows pages after sign-out | Every signed-in page is sent with `Cache-Control: no-store` (`portal/security_headers.py`). |
| WAPT-08 (Low) missing headers | Content-Security-Policy, Permissions-Policy (microphone stays allowed for voice search), Referrer-Policy, nosniff, Cross-Origin-Opener-Policy on every response. HSTS: see below. |
| WAPT-07 (Low) nginx version | nginx setting `server_tokens off;` (server step below). |
| WAPT-02 (Medium) public /admin/ | nginx allows `/admin/` from the office network only (server step below). |
| WAPT-03/04/06 | Already in place: sign-in lock-out, idle sign-out (Content Manager > Sign-in Security). Check the idle time is not 0. |

No database migration. Copy the files, run `collectstatic`, restart. **But the nginx step is REQUIRED**: until nginx stops serving `/media/` itself, the files stay public.

## Server steps (as root; this only touches the Vishakha One site)
1. In the Vishakha One nginx server block (see `deployment/nginx-vishakha-one.conf.example`):
   * **Remove** any `location /media/ { alias ...; }` block (that is the hole). `/media/` must fall through to `location /` (proxy to gunicorn).
   * **Add** `location /protected-media/ { internal; alias /srv/vishakha-one/media/; }`.
   * Add `server_tokens off;` (inside `http {}` it affects every site on this nginx, which is fine; inside the server block it is for this site only).
   * Add the `location /admin/ { allow <office ranges>; deny all; ... proxy_pass ...; }` block. Use your real office ranges; test from the office and from outside.
2. Add to `/srv/vishakha-one/app/.env.production`:  `VONE_MEDIA_ACCEL=/protected-media/`
3. `nginx -t && systemctl reload nginx`, then `systemctl restart vishakha-one`.

## Check (from a browser that is NOT signed in)
* `https://one.vishakha.live:8443/media/<any real file path>` gives **401**, not the file.
* `https://one.vishakha.live:8443/admin/` from outside the office gives **403**.
* Signed in: photos on New Joiners, documents and videos still open; the video seeks.
* Sign out, press Back: the login page appears, not the old page.
* `curl -sI https://one.vishakha.live:8443/accounts/login/` shows Content-Security-Policy, Permissions-Policy, Referrer-Policy, no `Server: nginx/1.x.x` version.

## If something breaks
* A page looks broken after update: set `VONE_CSP_MODE=report-only` in `.env.production`, restart; the page works again and the browser console lists what the policy blocked. `VONE_CSP_MODE=off` removes it. Tell us what it blocked and we add it.
* Files do not open (broken images): nginx `/protected-media/` alias path is wrong, or `VONE_MEDIA_ACCEL` is set but the nginx location is missing. Remove `VONE_MEDIA_ACCEL` to make Django send the files itself (works with no nginx location).

## HSTS (optional, read first)
`VONE_HSTS_SECONDS=31536000` makes browsers always use https for the host name on EVERY port. Other applications on `one.vishakha.live` (any port) that use plain http would stop working in browsers. It is therefore left off. Turn it on only after checking nothing else on that host name uses http.
