[简体中文](../RELEASE_v1.2.0.md) | **English**

# Yunshu Drive v1.2.0

v1.2.0 is the E77 final acceptance release. Building on v1.1.0 (E57) and the E60 bilingual baseline, it ships E61–E77: an online document studio and collaboration rooms, a media center and photo memories slideshow, team spaces, enterprise security, a private encrypted vault, remote URL downloads, local smart lookup, an offline PWA shell, an admin diagnostics center, and guest collaboration. Root, `账户空间版/`, and `公共投递版/` stay in sync following the established dual-edition repository conventions.

## Highlights

### Documents and collaboration
- **Online document studio (E64 / E65):** create and edit text/Markdown files with drafts, `Ctrl/⌘+S`, live Markdown preview, ETag conflict prompts, and save-a-copy; six templates, H1–H4 outline, find/replace, export source/HTML, and printing.
- **Document collaboration rooms (E74):** same-account presence and cursor line numbers on text files, 1.5-second polling sync; clean editors auto-load the latest revision, while unsaved local edits keep their text and show a remote-update banner.
- **Guest editing and notification center (E66):** `edit` share permission with an optional login gate and ETag conflict protection for guest edits; top-bar notification bell, unread badge, 25-second polling, and an offline queue.

### Media, teams, and local intelligence
- **Media center and memories slideshow (E71 / E77):** monthly timeline, photo/video filters, and a zoomable lightbox; the full-screen Play memories slideshow supports autoplay, progress bar, pause, shuffle, interval selection, keyboard `←/→/Space/Esc`, mobile swipe, Ken Burns motion, and reduced-motion fallback.
- **Team spaces (E70):** user groups, shared libraries with `viewer/editor/manager` roles, file references, and 30-minute file locks (409 on conflict).
- **Local smart lookup (E72):** zero-external-model local TF-IDF full-text search, extractive summaries, and source-grounded Q&A.

### Security, privacy, and operations
- **Enterprise security (E73):** zero-dependency RFC 6238 TOTP two-factor authentication, eight one-time recovery codes, and admin announcements (info/warn/critical).
- **Private vault (E76):** `scrypt`-derived KEK + AES-256-GCM encryption for filenames and content, with ciphertext under `data/vault/` (directory 0700, files 0600); unlock tokens live only in memory with a 10-minute sliding expiry and are revoked on lock, passphrase change, or restart; vault items stay out of normal search and local AI indexes.
- **Remote URL downloads (E75):** up to two concurrent HTTP/HTTPS fetches, hop-by-hop redirect validation blocking private, loopback, link-local, and cloud metadata addresses; progress, cancel, retry, size/quota checks, and notification plus file commit on completion.
- **Admin diagnostics center (E67):** aggregates database, integrity, orphan blob, disk, recent error, and request-ID data, and can quarantine damaged records without touching healthy data.
- **Reliability and offline (E69):** a static-shell Service Worker (`sw.js`) opens cached pages and the landing page offline, with an offline status bar and 503 offline page; no user data or API responses are cached.

### Core experience
- **Batch workflows, drawer, real previews, and read-only members (E61):** three-way conflict policy for batch actions, undo and failed-item retry, sticky tabs, real share list, multi-format previews, and UI plus server enforcement for read-only members.
- **Tags, version policy, gestures, and storage cleanup (E62):** manual/auto tags, multi-tag filtering and batch tagging; version notes/diff/preview/retention policy/prune; mobile swipe and pull-to-refresh, pinch zoom in the lightbox; storage type mix, duplicate-file and version-usage cleanup assistant.
- **Account center and dossier motion (E63 / E68):** recent activity, security status, and sign-out; desktop anchored popover and mobile bottom sheet; drawer page slide-in and staggered dossier entrance.
- **Bilingual docs and UI (E60 baseline):** Chinese/English web switch, inline dictionary, and cross-linked bilingual documentation.

## Compatibility

- Data directories and configuration remain compatible with v1.1.0; new fields are filled automatically by `normalizeDatabase()`.
- Redeploy `server.js`, `index.html`, `landing.html`, and `sw.js` for v1.2.0; `一键部署.sh` is updated accordingly.
- The Public Delivery Edition still omits the admin console, export, audit, and WebDAV; private vault, team spaces, admin diagnostics, and TOTP are account-edition features.
- The new `data/vault/` directory is included in `tools/e42-data-guard.js` backup/restore while preserving 0700/0600 permissions.

## Validation

- E77 **8/8**, E76 **6/6**, E75 **8/8**, E74 **6/6**;
- E73 **10/10**, E72 **7/7**, E71 **7/7**, E70 **5/5**, E69 **8/8**, E68 **4/4**, E67 **4/4**, E66 **12/12**, E65 **10/10**, E64 **15/15**, E63 **12/12**, E62 **10/10**, E61 **14/14**, E60 **10/10**;
- `node --check server.js`, `node --check sw.js`, and all 42 inline scripts in `index.html` compile; production `data-guard verify` reports no issues;
- Extracting `yunshu-drive-v1.2.0.zip` and running `一键部署.sh` verified startup of both editions, health checks, `status`, and `stop`;
- See `docs/releases/E77_v1.2.0.md` and `docs/validation/E77_FINAL_VALIDATION.txt` for details.

## Assets

- `yunshu-drive-v1.2.0.zip` (top-level `云枢网盘-双版本/`, containing root, `账户空间版/`, `公共投递版/`, `sw.js`, `docs/`, `tests/`, `tools/`, and `PACKAGE_MANIFEST.txt`)
- Size and SHA-256 are listed on the Release page and in `PACKAGE_MANIFEST.txt`.
