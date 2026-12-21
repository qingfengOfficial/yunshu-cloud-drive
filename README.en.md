[简体中文](README.md) | **English**

![Yunshu Drive · official landing page](docs/assets/yunshu-promo-real.png)

# Yunshu Drive

**Yunshu Drive** is an open-source, zero-dependency, self-hosted private cloud drive and personal cloud storage server written in Node.js. The same backend and single-file frontend ship as two editions — Account Workspace and Public Delivery — covering file management, Transfer Center 3.0, full-text search, guest sharing, an online document studio, collaboration, approvals, notifications, security, and an offline PWA.

- **Account Workspace Edition**: login required; separate admin/member spaces, quotas, role permissions, recycle bin, sharing, WebDAV 2.0, approvals, notifications, audit, and security center.
- **Public Delivery Edition**: an anonymous upload/download public space; no admin console, export, WebDAV, account modules, or remote downloads.
- **Zero dependencies**: only Node.js ≥ 18 required; no database, Redis, or npm install. The frontend is a single `index.html` (52 inline scripts) and the landing page is a single `landing.html`.
- **Run in one command**: `start-account.sh` / `start-public.sh` / `start-both.sh` for both editions, and `ensure-up.sh` to health-check and restore the local service.
- **Official landing page**: publicly hosted single-file `landing.html` for both editions, with Chinese/English switching, desktop/mobile adaptation, paper-archive aesthetics, and zero external resources.

Current version: **v2.0.0 Final** is the **E88 release-package name** from 2026-12-19 (feature baseline E88, Apache-2.0 license), **not a feature freeze**. The repository has continued maintenance fixes after E88; current source includes E92–E95 fixes (native long-press paste on login, real backend usage statistics, cross-device layout/overlay/pre-login rate-limit fixes, and mobile context-menu/English UI fixes), plus E96–E98 documentation credibility corrections, repository naming, and governance/security hardening (public CI, `SECURITY.md`, `CONTRIBUTING.md`, dedicated security self-tests, and edition-copy consistency checks), followed by E99 hardening: TOTP login replay protection, rate limits on password re-checks for sensitive actions, file quota/quarantine metadata integrity, and `Cache-Control: no-store` by default for API responses; E100 adds public-drop module isolation fixes, disables URL query tokens for write operations, and blocks writes to quarantined files; E101 unifies real-data accounting (effective types for legacy `kind:file` items, one usage total across storage/admin/vault, real active-share counts, and removal of demo collaborators/search hints still reachable in the UI); E102 adds full-site real-data checks and browser CI regression (the share-visitor page no longer calls account APIs, missing access-code requests no longer count toward rate limits, and GitHub Actions now runs desktop/mobile browser regression); E103 adds backup/restore drills and full-suite CI sharding (whole-site export/import now carries all space metadata and vault ciphertext, fixes email-based member accounts in backup validation and an audit callback crash when a client disconnects, adds restore/corrupt-backup rejection/concurrent-write benchmark self-tests, and runs every `tests/` script in four CI shards), plus E104 import-safety confirmation in the admin UI (explicit whole-database replacement warning, export-first guidance, no request on cancel) and post-restore behavior end-to-end checks (read-only token scopes, WebDAV, TOTP recovery codes, 403 boundaries, export `no-store`, and corrupt-backup failure without reload), with corrected English export-description copy, E105 whole-database import hash integrity checks (verify staged file SHA-256 against `hashIndex`, rejecting same-size tampering or forged index entries), E106 backup checksum manifests (export records SHA-256 and size for every archive entry, import verifies the manifest while keeping legacy backups without one compatible — for detecting transfer corruption/accidental modification, not a digital signature), E107 member session revocation after whole-database import (after replacing accounts/roles/passwords all non-admin member sessions are revoked while the current admin session stays valid, and orphaned/disabled-account sessions are dropped during session lookup), E108 runtime task cleanup after whole-database import (after import older download snapshots and payloads, zip jobs, resumable-upload manifests/parts, WebDAV locks and remote-download run markers are cleared so old data snapshots or stale tasks cannot survive a restore), and E109 CSRF trusted origins for reverse proxies (new `trustedOrigins` config lets cookie-authenticated writes pass when the public Origin/Referer host differs from an internal Host header, while unlisted origins are still rejected), and E110 upload/download pipeline hardening (Range `bytes=-0` and zero-byte files no longer return misleading 404/200, trashed files/folders/versions/archive previews are not downloadable and reject uploads/dedup/version restore, and stale thumbnails are cleared when content is replaced). See [`CHANGELOG.en.md`](CHANGELOG.en.md) for the latest maintenance notes. The [Yunshu Drive v2.0.0 Final release notes](docs/云枢网盘-v2.0.0-最终版发布说明.pdf) document the E88 release; GitHub Release v2.0.0 provides the E88 source package and PDF; the earlier GitHub Release **v1.1.0** corresponds to the E57 baseline. Feature descriptions below cover the current source implementation; see "Self-tests and verification boundaries" for test scope and limitations.

## Features

- **Account page and profile**: two-column "Archive Entrance" login, password visibility toggle, four login-mode tabs, Passkey passwordless sign-in, TOTP two-factor with recovery codes, device sessions, and security alerts; profile card, favorites, tags, version history, and a private vault.
- **Files, dossiers, and media**: dossier summaries, photo masonry, Media Center (month timeline, image/video filters, zoomable lightbox), and full-screen memory slideshows; preview images, video, audio, Markdown, text, and ZIP listings before downloading.
- **Transfer Center 3.0**: a unified panel combining the upload queue, `/downloads` jobs, and `/remote` jobs; live throughput with a 32-sample SVG sparkline, 7-day stats, and transfer history; per-account policy stores upload lanes (1–6), average speed limit, download lanes (1–4), and default remote lanes (1/2/4), syncing upload settings, download chunk lanes, and new remote jobs immediately. Supports resumable uploads, Range, conflict handling, and pause/resume/cancel/retry.
- **Remote Downloads 2.0**: background queue, 1–4 parallel Range connections, pause/resume, average speed limit, scheduled start, automatic retries, and subfolder archiving; includes SSRF protection and re-download when source content changes.
- **Search and Review Desk 2.0**: unified name/path/content search, view-scoped persistent full-text index; `⌘/Ctrl+K` Review Desk aggregates files, shares, comments, approvals, notifications, and trash with scope chips, snippet highlights, recents, and module commands; local TF-IDF Smart Review adds extractive summaries and source-grounded Q&A.
- **Guest sharing and drop collection**: file shares, Drop Collection 2.0, visit limits, access codes, expiry, guest comments and replies, streamed whole-package ZIP downloads; guests can edit text online with conflict handling; Share Hub supports pause/resume, renewal, access-code edits, event stats, and revocation.
- **Collaboration and governance**: Notification Center 2.0 (filters, search, bulk read/delete, deep links), File Approvals (1–5 sequential reviewers, reminders, cancel, expiry), Team Spaces (groups, shared libraries, file locks), Activity Ledger, and Audit Center (filters, pagination, CSV export); Trash 2.0 adds retention countdowns, conflict recovery, and permanent purge.
- **Online documents and collaboration**: create/edit Markdown and text documents, templates, outline, find/replace, HTML export/print; collaboration rooms show online members, cursor lines, and remote-update notices; saves create history versions, and Version Time Machine adds notes, tags, pinning, and arbitrary version diffs.
- **Transfer kernel and WebDAV 2.0**: app-specific passwords / API tokens (`ys_` shown once, SHA-256 at rest, scoped read/write and revocation), WebDAV quotas and concurrent chunked uploads, Range downloads, instant dedup, and data guard (verify/backup/restore).
- **Security and reliability**: AES-256-GCM private vault, admin diagnostics center, space integrity checks, atomic writes, shared DB write locks, and upload commit recovery; share responses carry access codes, visit counters, and no-store headers.
- **Motion, adaptation, and offline**: E83 global micro-interactions and dialog entrances, E85 Review Desk motion; `prefers-reduced-motion` and `data-anim=off` degradation; mobile 390×844 and landscape layouts; offline PWA cached shell and status bar; list/grid and dark Night Reading themes.

## Feature Showcase

| Official Landing Page | Account Page "Archive Entrance" |
|:---:|:---:|
| ![Official landing page: paper-archive aesthetic and capability map](docs/assets/showcase-landing.png) | ![Account page: two-column brand column and paper login card](docs/assets/showcase-account.png) |
| Chinese/English switching, pointer parallax, capability map, and dual-edition comparison. | Dark brand column, stacked archive illustration, and four sliding login tabs. |

| Transfer Center 3.0 | Transfer Policy |
|:---:|:---:|
| ![Transfer Center: unified tasks, live throughput, and 7-day stats](docs/assets/showcase-transfer.png) | ![Transfer policy: upload lanes, speed limit, download lanes, and default remote lanes](docs/assets/showcase-transfer-policy.png) |
| Combines upload, download, and remote jobs with a live throughput sparkline and 7-day stats. | Account policy syncs upload settings, download chunk lanes, and default remote lanes when saved. |

| Review Desk 2.0 | Notification Center 2.0 |
|:---:|:---:|
| ![Review Desk: global aggregate search and scope chips](docs/assets/showcase-palette.png) | ![Notification Center: filter stats and bulk management](docs/assets/showcase-notifications.png) |
| Aggregates files, shares, comments, approvals, notifications, and trash with recents. | Six stat cards, type filters, search, mark-all-read, and deep links. |

| Clipboard 2.0 | Mobile and Public Delivery Edition |
|:---:|:---:|
| ![Clipboard: pasting text automatically generates a txt file](docs/assets/showcase-clipboard.png) | ![Public Delivery Edition: Transfer Center keeps only local policy and uploads](docs/assets/showcase-public.png) |
| System file/screenshot/text paste upload with cross-tab internal clipboard. | Mobile 390×844 adaptation; public edition keeps local policy and anonymous drop boundaries. |

## Dual Editions

| Capability | Account Workspace Edition | Public Delivery Edition |
|---|---|---|
| Login | Login required | Anonymous, no account needed |
| Spaces | Separate admin/member spaces | Single public space |
| Admin console / export / WebDAV | Supported | Not available |
| Transfer Center | Uploads + downloads + remote jobs, account policy, stats | Local policy and uploads only; `/transfer/*` returns 404 |
| Security and governance | Passkey / TOTP / vault / approvals / notifications / audit / Trash 2.0 | Not available |
| Official landing page | `/landing.html`, `/landing`, `/site` | Same |
| Default port | 8088 | 8089 |
| Default data directory | `./data` | `./data-public` |

The two editions must use different `dataDir` values.

## Quick Start

### Run Directly from the Repository Root (recommended for current source)

```bash
# Account Workspace Edition (default 8088, config.json, data directory ./data)
bash start-account.sh

# Public Delivery Edition (default 8089, config.public.json, data directory ./data-public)
bash start-public.sh

# Start both editions
bash start-both.sh

# Health-check and restore the local service if needed
bash ensure-up.sh
```

Default URLs:

- Account Workspace Edition: `http://127.0.0.1:8088/` (landing page at `/landing.html`)
- Public Delivery Edition: `http://127.0.0.1:8089/` (landing page at `/landing.html`)

The admin username is `admin`; the access token is generated on first start and written into the config file. After first login, configure members/quotas, email verification codes, Turnstile, announcements, diagnostics, and trash retention in the admin console. The GitHub repository also keeps `一键部署.sh` / `一键部署-手机.sh` and the `账户空间版/` / `公共投递版/` per-edition directories; the current final source package includes the root `start-*.sh` / `ensure-up.sh` scripts only.

## Device Platforms

- **Windows**: run `bash start-account.sh` / `start-public.sh` in Git Bash, or set `YUNSHU_CONFIG` and run `node server.js` in PowerShell.
- **macOS / Linux**: Node.js ≥ 18, run the start scripts directly; deploy with systemd, supervisor, or a reverse proxy.
- **NAS / Docker**: Node 22 image with separate mounts and configs/data directories for account and public editions.
- **Android**: Termux can experimentally act as the server (Node.js ≥ 18); phone sleep may interrupt the service.
- **iPhone / iPad**: cannot run a Node server; works as a browser / PWA / WebDAV client.
- **Mobile / tablet clients**: access via browser or add to the home screen; the account edition works with WebDAV clients.

## Self-tests and verification boundaries

> The figures below are author-run local automated checks (`tests/` scripts are reproducible). They are **not third-party reproduction, an independent security audit, production load testing, or a full real-device compatibility certification**; passing counts mean the scenarios covered by those scripts passed, not that every concurrency, failure, real email/Turnstile, or device scenario is verified.

- E89–E91 documentation and GitHub release housekeeping; E92/E93 native long-press paste on login (no added paste button) and real backend usage data; E94 cross-device layout/overlay/pre-login rate-limit/same-folder move fixes (**8/8**); E95 mobile context menu, English topbar/drawer/dossier strip/plural unit fixes (**5/5**).
- E96 documentation credibility corrections (version narrative, self-test boundaries, non-third-party-audit statement, **5/5**); E97 repository rename preserving old-link redirects; E98 governance/security hardening: public CI (syntax checks + edition-copy consistency + startup/login/upload smoke), dedicated security self-tests (WebDAV, share access codes, Passkey, remote-download SSRF and DNS rebinding, upload path traversal), DNS lookup pinned at connection time for remote downloads, and Passkey origin allowlists no longer trust request-derived origins; assessment in [`docs/REFACTOR_ASSESSMENT.md`](docs/REFACTOR_ASSESSMENT.md).
- E99 security hardening (author-run self-tests **48/48**): TOTP login code replay protection (persisted used time step; replaying the same step returns `TOTP_REPLAY`); failure rate limits for password re-checks on email change / TOTP disable and for vault master-passphrase changes; `Cache-Control: no-store` by default on API responses; file metadata sync can no longer rewrite read-only fields such as `quarantine` or shrink `size` on files with content (preventing quota and quarantine bypasses); WebDAV-created file IDs now use cryptographically secure random bytes. These are author-run self-tests, not a third-party security audit.
- E100 full audit hardening (author-run self-tests **44/44**, E52 browser checks **9/9**): fixed `pub()` in the public drop edition so Approvals/Trash modules no longer inject navigation or call account endpoints (zero public-mode console errors); write methods no longer accept `?token=` (global GET/HEAD/OPTIONS only; WebDAV also PROPFIND; frontend import uses an Authorization header); quarantined files reject online edits, upload session/parts/complete, dedup, WebDAV PUT/COPY/MOVE overwrites with `409 FILE_QUARANTINED`; added read-only/read-write API token scope regressions. Author-run self-tests, not a third-party security audit.
- E110 upload/download pipeline hardening (author-run self-tests **5/5 groups**; 65 scripts in full CI): fixed `serveBlob()` producing an invalid start>end stream range for `Range: bytes=-0` (misreported as 404/200) and missing 416 for any Range on zero-byte files; `GET /files/:id/download`, folder ZIP downloads, version content and `/files/:id/zip` archive previews now reject trashed items (404); trashed files reject upload init/parts/complete, dedup and version restore (409 `IN_TRASH`); replacing content via upload/dedup/version restore/text edit/WebDAV PUT clears the stale thumbnail. Added `tests/e110-upload-download-check.py` covering Range/conditional requests/zero-byte files, chunked resume/tamper/fingerprint/overwrite versions, trash boundaries, dedup and thumbnails, and the download snapshot queue.
- E109 CSRF trusted origins for reverse proxies (author-run self-tests **4/4 groups**; 64 scripts in full CI): new `trustedOrigins` config (array of full URLs or bare hostnames; env `YUNSHU_TRUSTED_ORIGINS` comma-separated); cookie-session write requests pass when the Origin/Referer host matches the request Host or one trusted origin, while unlisted origins still get 403 and arbitrary `X-Forwarded-Host` is never trusted. For deployments where a reverse proxy rewrites Host (public domain forwarding to an internal port), add `"trustedOrigins": ["https://your-public-domain"]` to `config.json` and restart. Added `tests/e109-csrf-trusted-origins-check.py`: reproduces 403 origin mismatch without config, POST/PATCH success after config, rejects malicious origins / `Origin:null` + cross-site, and covers Referer-only, multiple origins, bare hostname and env config.
- E108 runtime task cleanup after whole-database import (author-run self-tests **4/4 groups**; 64 scripts in full CI): after a successful `POST /import`, the new `cleanupImportRuntimeState()` deletes legacy resumable-upload `*.upload.json`/`*.part.*` files and clears `uploads`; destroys active download responses, marks old jobs cancelled, removes `tmp/download-*.payload` and `download-jobs.json`; clears `zipJobs` and `zip-jobs.json`; clears and persists empty `davLocks`; marks remote-download controllers aborted and destroys their requests; clears `e62DupCache`; and returns `clearedRuntime` counts. Added `tests/e108-import-runtime-state-check.py`: before import it creates a ready download snapshot, a zip job and an in-progress upload; after import the old download content returns 404 with payload/manifest deleted, old upload manifest/parts are gone and complete returns 404, the old zip job returns 404, and only the restored file is listed and can be downloaded with the correct content.
- E107 member session revocation after whole-database import (author-run self-tests **4/4 groups**; 64 scripts in full CI): after a successful whole-database replacement, `POST /import` calls the new `revokeNonAdminSessions()` to revoke every non-admin member session in `auth-state.json` (the response returns the `revokedSessions` count and the current admin session is kept), preventing a deleted account's old session from reaching an orphaned space or a demoted member from retaining the role snapshot taken at login; `sessionOf()` also drops orphaned sessions whose account no longer exists or is disabled. Added `tests/e107-import-session-revoke-check.py`: isolated temporary servers verify that importing removes an old member and makes its old session return 401 while a restored member logs in with the backup password, the admin session still lists files and exports, demoting the same userId from editor to viewer invalidates the old session and a fresh login is viewer with writes returning 403, and removed-account old credentials or a wrong password cannot log in.
- E106 backup checksum manifest and version content verification (author-run self-tests **4/4 groups**; 64 scripts in full CI): `GET /export` adds `backup-manifest.json`, asynchronously recording each archived file's size and SHA-256 for `db.json`, `blobs/*`, `versions/*`, and `vault/*`; `POST /import` recognizes and verifies the manifest, returning 400 with staging cleanup for missing listed files, unlisted extra archived files, or size/hash mismatches; legacy backups without a manifest still use the existing structure/size/hashIndex checks. Added `tests/e106-backup-manifest-check.py`: verifies the real export manifest covers every archive entry with matching hashes; same-size tampered historical-version blob and tampered db.json are rejected while target data stays intact; missing listed files and unlisted extra files are rejected; a valid manifest backup restores current content and historical versions; a legacy backup without a manifest still imports and the manifest never appears as a user file. The manifest detects transfer corruption or accidental edits; it is not a digital signature or authenticity guarantee. Author-run self-tests, not a third-party audit.
- E105 whole-database import hash integrity checks (author-run self-tests **4/4 groups**; 64 scripts in full CI): `POST /import` now computes SHA-256 for every indexed file and compares it with `hashIndex` before moving staged files; a mismatch or unreadable file returns 400 and cleans up staging, while cross-space prefix entries remain discarded. Added `tests/e105-import-integrity-check.py`: same-size blob tampering and forged `hashIndex` backups are rejected with 400 while target files and hash index stay unchanged; a valid real exported backup imports with its hash index preserved and instant-upload dedup still hits; forged entries for another member space are discarded so a restored admin file is not deduped inside the member space. Author-run self-tests, not a third-party audit.
- E104 admin import safety confirmation and post-restore behavior regression (author-run self-tests **3/3 groups**; 60 scripts in full CI): after choosing a backup file, the admin "Import data" action asks for confirmation explaining that importing replaces every member space's files, version history, accounts, shares, vault and business data and cannot be undone, and recommends exporting a backup first; cancel sends no `/import` request and only confirm uploads. English confirm text and the English export-description translation are fixed. Added `tests/e104-restore-ux-behavior-check.py`: real exported zip imported through the admin UI with cancel/confirm, toast, auto-refresh and restored data checks; after restore, a read-only API token can read but not write files and cannot list tokens/admin spaces, a DAV app password `PROPFIND /dav/` returns 207 and reads the restored file, a TOTP member signs in with a recovery code with the remaining count preserved, admin export responses carry `Cache-Control: no-store`, and ordinary members/read-only tokens get 403 on export/import; a corrupt backup imported via the UI shows a failure toast, does not reload, and leaves current data intact. Author-run self-tests, not a third-party audit.
- E103 backup/restore and full-suite CI sharding hardening (author-run self-tests **4/4 groups**, CI now runs every `.py/.js` script under `tests/` in a 4-shard matrix): `GET /export` now includes `vault/` ciphertext, and `POST /import` uses `normalizeDatabase()` so tag metadata, activity, notifications, groups, shared libraries, approvals, share stats/policies, TOTP/Passkey/API tokens and other metadata in the backup are preserved; vault metadata/ciphertext are validated and replaced as one unit (legacy backups without vault fields keep the local vault). Fixed backup validation rejecting email-based member accounts, and fixed an audit `res.once('finish')` callback crashing Node when a client disconnects and `req.socket` is null. Added `tests/e103-backup-restore-concurrency-check.py`: seeds real API data (members, folders, files, versions, trash, share comments, teams, approvals, notifications, tags, vault) → downloads a real export zip from the admin settings panel → imports into a fresh server → verifies metadata, content SHA, versions, vault unlock and persistence after restart; rejects backups missing blobs, missing vault ciphertext, carrying orphan vault ciphertext, with malformed vault metadata, non-zip data, or truncated zips with HTTP 400 while keeping existing data and vault intact; and runs an 8-thread × 10 upload benchmark with 16 KB files alongside concurrent reads (80/80 succeeded, content/DB intact, 0 read errors; observed about 3.6–3.8 files/s and p50 around 2 s on this single-node environment — an observation, not a production load-test conclusion). `.github/workflows/ci.yml` replaces `browser-regression` with a 4-shard `full-regression` matrix that runs all scripts under `tests/` disjointly (61 since E106) by modulo 4 (installs Playwright 1.64.1 + pdfplumber 0.11.9). Author-run self-tests, not a third-party audit.
- E102 full-site audit hardening (author-run self-tests **5/5 groups**, CI runs it in a dedicated `browser-regression` job): fixed the `?share=` visitor page being treated as an authenticated page by E86 `publicMode86()` and requesting `/transfer/policy` (401 console error); fixed preliminary requests without `code` on protected share pages being counted toward the per-IP rate limit and causing false 429 responses after several protected shares; added `tests/e102-all-panels-check.py`, which seeds real API data and checks all 19 desktop navigation entries and key overlays plus all 19 mobile-drawer entries at 390×844 (0 console/page errors, 0 4xx/5xx, 0 unexpected writes, no horizontal overflow, content matching real data), and asserts the share-visitor page and public drop edition make no account API requests; made `ROOT` relative in `tests/e93-real-data-check.py`; CI adds a Playwright Chromium browser-regression job for E48/E52/E53/E61/E62/E93/E94/E95/E101/E102. Author-run self-tests, not a third-party audit.
- E101 real-data audit (author-run self-tests **3/3 groups**, CI runs the static + API portion): server resolves effective types for legacy `kind:file` items from extension + MIME so `/files`, `/storage/overview`, `/admin/stats`, and auto-tags share one definition; `/storage/overview` adds vault usage, and `/admin/stats` counts versions, trash, and vault in `used` with a labeled residual row; admin space/member rows separate active files and folders; frontend ledger/dossier/view “shared” counts read real active `/shares` records, the share panel drops demo collaborators, and the search hint drops a demo username; legacy `kind:file` images/code can be updated with their normalized kind without a false immutable-kind 409. Author-run self-tests, not a third-party audit.
- E86 Transfer Center 3.0: **4/4**; regressions E78 **13/13**, E79 Remote Downloads 2.0 **8/8**, E85 **3/3**, E83 **4/4**, E84 **4/4**, E55 **10/10 with no 429**.
- E85 Review Desk 2.0: **3/3**; E84 Notification Center 2.0: **4/4**; E83 UI Motion 2.0: **4/4**; E82 Trash 2.0: **5/5**; E81 Approvals: **4/4**.
- E80 Share Hub / comments / Audit Center: **4/4 + 3/3 + 4/4**; E79 Passkey / Remote Downloads 2.0 / Drop Collection 2.0 / Version Time Machine 2.0: **3/3 + 8/8 + 5/5 + 5/5**.
- E78 transfer kernel and WebDAV 2.0: **13/13**; E75 remote downloads: **8/8**; E62 log: **4/4**; E56 landing hosting: **12/12**; E57 landing motion: **6/6**.
- E87 docs and landing sync: **4/4** (all README local links/showcase images reachable, landing Chinese/English toggle, mobile 390×844 and public boundary, reduced-motion).
- E88 v2.0.0 Final: **4/4** (`/health` release metadata, Final landing identity and FAQ, release-notes PDF and source package per-file hash verification); regressions E87 **4/4**, E56 **12/12**, E57 **6/6**.
- All 52 inline scripts in `index.html` compile via `new Function` with 0 errors; `node --check server.js` passes; `node tools/e42-data-guard.js verify ./data` returns `issues: []`.

## Limitations

- This project has not undergone a third-party security audit, penetration test, long-running stress test, or full real-device matrix validation; project self-tests in `tests/` are not a production security guarantee or SLA.
- Many features do not equal commercial-product maturity: collaboration editing is lightweight online presence/update notification, not CRDT/OT conflict merging; Passkey / TOTP / Resend / Turnstile depend on deployment configuration (local tests use stubs / local origin servers). Validate in your own environment and back up before deployment.
- Expose externally behind an HTTPS reverse proxy; do not expose plain HTTP ports directly.
- The Public Delivery Edition is anonymous: anyone with the URL can upload, rename, and delete files in the public space, so do not store sensitive material there.
- The public edition does not expose `/transfer/*`, remote downloads, the download queue, account modules, admin console, export, or WebDAV; its Transfer Center keeps policy locally and shows uploads only.
- Real Resend delivery, live Turnstile, and external tunnel speed require environment-specific configuration; local tests use stubs / local origin servers.
- Application-layer space isolation is not disk encryption; administrators still have server filesystem access. The private vault uses AES-256-GCM at rest separately, but a lost master password cannot be recovered. Whole-site export/import is an administrator-level single-node backup/restore: it includes accounts, all space files/version history/vault ciphertext and business metadata, but not `config.json` system settings, runtime logs, or session state; import replaces the whole database, so keep your own export before restoring.
- The clipboard reads system clipboard content only during an explicit user paste event, never in the background; plain-text paste generates a `.txt` without extension parsing.
- Current source does not implement FTP / S3 / BT, native desktop/mobile sync clients, or cross-device transfer queue sync; the v2.0.0 Final focuses on single-node self-hosting; GitHub Release v2.0.0 and `docs/releases/` provide the same final source package and release-notes PDF.

## Documentation

- [Dual-Edition Deployment](README-双版本.en.md)
- [Dual-Edition Notes](双版本说明.en.md)
- [Final Release Notes (PDF)](docs/云枢网盘-v2.0.0-最终版发布说明.pdf)
- [v2.0.0 Release Notes](docs/en/RELEASE_v2.0.0.md)
- [Changelog (E20–E110)](CHANGELOG.en.md)
- [Security Policy](SECURITY.md)
- [Contributing Guide](CONTRIBUTING.md)
- [Structure Governance Assessment (E98)](docs/REFACTOR_ASSESSMENT.md)
- [Landing Page Source](landing.html)
- [Validation Tests](tests/)

## Common searches and use cases

> Note: the search scenarios and keywords below are only for discoverability and describing implemented scope; they are **not a claim of equivalence, compatibility, or performance comparison with any competitor**. "Alternative" means a lightweight self-hosted evaluation reference only; rely on the current source, `tests/`, and the limitations above.

- **Self-hosted cloud drive / private cloud storage / open-source personal cloud**: Account Workspace + Public Delivery editions on a single Node.js ≥ 18 process—suitable for home NAS, homelab, and small-team file servers.
- **Zero-dependency Node.js cloud drive / file server without a database**: no npm install, database, Redis, or frontend build; single-file `index.html` frontend and `server.js` backend.
- **WebDAV server / WebDAV cloud drive**: the account edition supports WebDAV 2.0, app-specific passwords / API tokens, quotas, concurrent multipart uploads, and Range downloads for Windows, macOS, Android, or NAS clients.
- **Large file transfer / large file sharing / guest upload / drop box / LAN file sharing**: resumable uploads, upload queue, extraction codes, expiry, access limits, guest comments and replies, Drop Collection 2.0, and streaming ZIP downloads.
- **Lightweight self-hosted alternative evaluation for Nextcloud / Seafile / Cloudreve / Google Drive / Dropbox**: Yunshu focuses on zero-dependency single-node self-hosting, a single-file frontend, and dual-edition governance; it does not provide native desktop/mobile sync clients, S3/OSS/COS/OneDrive storage adapters, or BT downloads—check the boundaries before choosing.
- **Team cloud drive with approvals, audit, trash, notifications, and version history**: 1–5 step file approvals, Audit Center, Trash 2.0, Notification Center 2.0, Team Spaces, Version Time Machine 2.0, and activity ledger.
- **Chinese interface / Chinese-English switch / offline PWA / mobile-ready private cloud**: desktop and mobile 390×844 layouts, dark reading theme, offline PWA shell, and site-wide Chinese/English switching.

## Keywords / Search keywords

**English keywords (by category)**

- **Product & deployment**: self-hosted cloud drive, self-hosted cloud storage, private cloud, private cloud storage, personal cloud, personal cloud storage, open-source cloud drive, open-source file server, home NAS, NAS alternative, homelab, homelab file server, LAN file sharing, on-premise cloud, local deployment, data ownership, zero-dependency cloud drive, zero-dependency file server, no database file server, Node.js cloud drive, Node.js file server, lightweight cloud drive, dual-edition cloud drive, Apache-2.0.
- **Transfer & sharing**: WebDAV server, WebDAV cloud drive, WebDAV 2.0, large file transfer, large file sharing, file share link, extraction code, expiry link, guest upload, drop box, drop collection, guest comments, resumable upload, upload queue, download queue, remote download, transfer center, live throughput, bandwidth limit, upload concurrency, multipart upload, Range download, deduplication, streaming ZIP download.
- **Security & governance**: file approvals, sequential approvals, notification center, audit center, activity ledger, trash center, version history, version compare, version time machine, team spaces, shared library, file lock, Passkey, passwordless login, TOTP, 2FA, two-factor authentication, app-specific password, API token, private vault, AES-256-GCM, scrypt, data guard, backup restore, integrity check, admin diagnostics.
- **Docs & UX**: online documents, Markdown editor, collaborative editing, document templates, media center, photo lightbox, memories slideshow, command palette, global search, Cmd+K, Chinese/English switch, Chinese interface, dark reading mode, offline PWA, PWA, responsive layout, mobile friendly, paper-archive aesthetic, landing page.
- **Alternative evaluation (lightweight self-hosted reference, not equivalent)**: Nextcloud alternative, Seafile alternative, Cloudreve alternative, ownCloud alternative, Aliyun Drive alternative, Baidu Netdisk alternative, Google Drive alternative, Dropbox alternative.
- **Boundaries**: no native desktop/mobile sync clients, no S3/OSS/COS/OneDrive storage adapters, no BT/FTP/S3 downloads, no video transcoding; keywords describe implemented capabilities and selection scenarios only.

**Chinese search keywords (中文)**: 私有云盘、自托管网盘、自建网盘、家庭 NAS、文件服务器、WebDAV 文件服务器、大文件传输、大文件分享、访客上传、投递箱、文件审批、审计中心、回收站、版本历史、私人保险箱、离线 PWA、中英文切换、Nextcloud 轻量替代、Seafile 替代、Cloudreve 替代。

## Open Source License

This project is licensed under the [Apache License 2.0](LICENSE). See [NOTICE](NOTICE) for copyright notices.
