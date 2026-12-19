[简体中文](../功能介绍.md) | **English**
> Historical document: for v2.0.0 Final features and delivery, see [README.en.md](../../README.en.md) and [Release Notes](RELEASE_v2.0.0.md).


![Yunshu Drive · Dual-Edition Private Cloud Drive](../assets/yunshu-promo-real.png)

# Yunshu Drive Feature Guide

Yunshu Drive is a self-hostable, dual-edition private cloud drive: the same Node.js backend and single-page frontend, split into an "Account Space Edition" and a "Public Delivery Edition". No database, Redis, or extra build tools are required; Node.js ≥ 18 is enough to run it.

## Dual-Edition Positioning

| Capability | Account Space Edition | Public Delivery Edition |
|---|---|---|
| Login | Login required | Anonymous, no account needed |
| Space | Separate spaces for admins / members | Single public space |
| Quota | Calculated per member | Public quota |
| Admin panel | Full admin panel | Not available |
| Export / Audit | Supported | Not available |
| WebDAV | Supported | Not available |
| Default port | 8088 | 8089 |
| Default data directory | `./data` | `./data-public` |

The two editions must use different `dataDir` values; do not point their data directories to the same location.

## Account Space Edition

- Admin and member accounts; members only see their own space.
- Independent quotas, file counts, recycle bin, and version history.
- The recycle bin uses a separate `trashedAt`; supports previewing the reclaimable item count / bytes in the admin panel, and immediate cleanup after confirmation.
- File sharing, submission links, access limits, extraction codes, admin share overview, and forced offline.
- WebDAV, mountable as a local disk or usable with rclone sync.
- Upload pause / resume / cancel, recovery after refresh, server-confirmed transfer speed, resumable uploads, and Range downloads.
- Search 3.1: search by name / path / text content; results never cross the current view; content hits show excerpts, path hits label their source and can be collapsed; supports `type:`, `tag:`, `owner:`, `is:`, `size:`; supports paginated loading, true total counts, and writing search terms to the URL; the search box has a visible focus ring, mobile buttons are 44px, and path hits show a clear empty state when hidden.
- Personal home: the sidebar profile card and personal center show account, role, email, space usage, and file / folder / recycle bin statistics; admins can jump straight to the admin overview, and members to the security center.
- Page-top summary: in the Account Edition's "My Files" root directory, shows the total number of registered items in the library, a bar/line chart of changes over the last seven days, and folder / shared / recycle bin statistics; it automatically collapses when searching, filtering, multi-selecting, or opening details, so it does not interrupt the current task.
- Folder dossier: after entering a folder, shows the item count, capacity, last change, type composition, today's changes, and share status for that level; the folder name becomes the main top-bar title, while the root directory remains a clickable breadcrumb.
- View dossiers: Recent, Favorites, Shared, Recycle Bin, and Tag views uniformly show current composition, capacity, last change, and corresponding factual statistics; empty views keep their original empty state.
- Admin panel: members, quotas, recycle bin, audit, email verification codes, Turnstile, secure sessions.
- Optional email verification code registration, password recovery, and new-device login alerts.

## New Capabilities (E61–E77)

- **Online documents and collaboration:** create/edit text and Markdown, live preview, draft recovery, ETag conflict protection, templates, outline, find/replace, export, and printing; same-account text files show online members and line numbers with 1.5-second polling sync and a remote-update banner.
- **Media center:** monthly timeline for photos/videos, filters, and a zoomable lightbox; the full-screen Play memories slideshow supports a progress bar, autoplay, pause, shuffle, interval selection, keyboard and mobile swipe, Ken Burns motion, and reduced-motion fallback.
- **Team spaces:** user groups, shared libraries, role grants, and file locks.
- **Enterprise security:** TOTP two-factor authentication, one-time recovery codes, and admin announcements.
- **Private vault:** `scrypt` + AES-256-GCM encrypts filenames and content; ciphertext lives in `data/vault/`, unlock sessions stay in memory only, the vault is locked by default, and the master passphrase can be changed.
- **Remote URL downloads:** background queue fetches HTTP/HTTPS links with progress, cancel, retry, commit plus notification, and built-in SSRF/size/quota checks.
- **Local smart lookup:** local TF-IDF full-text search, extractive summaries, and source-grounded Q&A with no external model.
- **Offline and diagnostics:** the `sw.js` static shell opens cached pages offline; the admin diagnostics center aggregates integrity/disk/errors and can quarantine damaged files.
- **Other enhancements:** guest online editing and notification center, batch conflict policies and undo, tags and version retention policies, storage cleanup assistant, mobile gestures, account-center recent activity, bilingual switching, and dossier motion.


## Public Delivery Edition

- Open and immediately upload, download, rename, and delete files in the public space.
- Admin panel, export, audit, and WebDAV are not available.
- Suitable for temporary file collection, event submissions, and intranet file transfer.
- Do not put sensitive data in the anonymous space; anyone who has the address can operate on public files.

## Feature Showcase

| File Management | Search 3.1 |
|:---:|:---:|
| ![File management: list, grid, tags, and transfer queue](../assets/showcase-files.png) | ![Search 3.1: unified search across names, paths, and content](../assets/showcase-search.png) |
| File list, grid view, tag filtering, and transfer queue in the Account Space. | Unified search across name / path / content; content excerpts, collapsible path hits, and paginated loading. |

| Admin Panel | Mobile |
|:---:|:---:|
| ![Admin panel: storage, members, recycle bin, and share governance](../assets/showcase-admin.png) | ![Mobile: file list and bottom navigation](../assets/showcase-mobile.png) |
| Centralized management of storage usage, member accounts, recycle bin, sharing, and secure sessions. | 390px phone layout: file list, search, upload, and bottom navigation. |

### Public Delivery Edition

![Public Delivery Edition: anonymous upload, download, and public space](../assets/showcase-public.png)

Upload, download, and organize the public space without an account; admin panel, export, and WebDAV are not available.

## Technology and Experience

- Zero-dependency Node.js backend, single file `server.js`.
- Single-page frontend, responsive on desktop and mobile.
- Chunked uploads / instant upload / compressed packaging / text and media preview.
- Paper-archive visual style; consistent design across login, files, and admin pages.
- One-click deployment script automatically generates the admin token, writes the config, starts both editions, runs health checks, and prints login information.

## Use Cases

- Home NAS, personal servers, company intranet file sites.
- Small teams sharing materials with space allocated per member.
- Event submissions, temporary delivery, and external collaboration file collection.
- Desktop / mobile workflows that need WebDAV mounting.

## Boundaries

- For public exposure, place it behind an HTTPS reverse proxy; do not expose it directly.
- Application-layer space isolation is not disk encryption; admins still have server filesystem permissions.
- Search returns at most 100 results per request; you can continue loading the next page; content search only reads the first 512 KB of text files and skips binary / non-text files; the latter part of large files and Office binary content are outside search scope.
- A forgotten private-vault passphrase cannot be recovered; remote URL downloads offer no BT/magnet or external extraction; local smart lookup calls no external model; document collaboration syncs by polling rather than character-level OT.
- The offline PWA caches only the static shell, never user files, shared content, or API responses.
- Real Resend email delivery, ChmlFrp tunnel speed, physical disk tenant isolation, and long-term stability tests have not been verified within the release package.
- The Public Delivery Edition is an anonymous space; do not put sensitive data in it.
