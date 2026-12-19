[简体中文](README-双版本.md) | **English**

# Yunshu Drive · Dual-Edition Deployment

The same `server.js` / `index.html` codebase is switched into two independent editions via `accessMode`. The two editions must use different `dataDir` values; otherwise, the public edition will see account-edition files.

| | Public Delivery Edition | Account Space Edition |
|---|---|---|
| Login | Not required | Login required |
| Upload / Download | Available directly | Available after login |
| Data ownership | `public` public space | `admin` or individual member accounts |
| Default port | 8089 | 8088 |
| Data directory | `./data-public` | `./data` (each member has an independent space with a separately calculated quota) |
| Admin console / Export | Unavailable (403) | Available to administrators |
| WebDAV | Not enabled | Retained |
| Configuration file | `config.public.json` | `config.json` |

## Startup

```bash
# Public edition (no account required)
bash start-public.sh

# Account edition (login required)
bash start-account.sh

# Start both
bash start-both.sh
```

On first startup, if `token` in the configuration is empty, the server generates an access token and writes it back to the corresponding configuration file. The initial administrator for the account edition uses:

- Username: `admin` (or the configured `adminEmail`)
- Password: the `token` in the configuration file

After login, an "Admin" button appears in the top bar and "Admin Management" appears in the sidebar. The admin overview includes current account usage, recent files, member accounts, space allocation, email and verification codes, configuration summary, and operation audit log, and provides access to member account management. Member accounts log in with email + password or an email verification code; after login, they see only their own files, usage, and quota. Administrators can see only members' usage and quotas and do not read member file contents.

The account edition login page uses the E57 "Archive Entrance" two-column design (single-column with a brand title on mobile), retaining a password visibility toggle, four-mode sliding tabs, and a loading state. "Email Verification Code / Reset Password / Create Account" are shown according to actual server capabilities. When no email service is configured, only password login is retained, and admin configuration hints are not shown to regular users. Administrators log in to the admin console → "Email & Verification Codes", enter the Resend API Key, verified sender address, and optional Cloudflare Turnstile; after saving, a test email can be sent directly. Email verification code login does not require Turnstile; once configured, human verification is enforced. Self-service registration requires email service, Turnstile, and the registration switch to all be enabled. The administrator email can be left blank; if provided, administrator password login must use that email + access token.

The member settings panel retains only their own Security Center, WebDAV personal credentials, and space usage. "Backend Connection", "Data Migration", and "Email & Verification Codes" are administrator configurations and do not appear in member or public-edition user areas.

The admin "Storage & Recycle Bin" section allows setting recycle bin retention days (0 means no automatic cleanup). "Space Integrity" displays aggregated check results for owner, parent, share, and hash indexes, without displaying member file contents. At upload start, quota is reserved based on the declared file size; resuming the same upload does not reserve quota again, and canceling an upload releases the reservation. Administrators still cannot directly open member files by file id.

Starting with E43, shares can set an access count limit (returns 410 when reached). The admin "Share Links" section can view the owner, permissions, access count, and validity period of shares site-wide, and force-disable them. The share panel adds a "Delivery" permission: it can bind only one folder; visitors can only upload and cannot see existing content; the single-file limit is 64MB. The upload queue supports pause/resume/cancel; after a refresh or re-login, unfinished tasks are restored from IndexedDB and chunks already confirmed by the server are reused. Markdown can be rendered in details and full-screen preview.

Starting with E44, the recycle bin uses a separate `trashedAt` field to record the time of entry, with legacy data automatically falling back to `modified`. The admin "Storage & Recycle Bin" can preview the number of roots, entries, files, and bytes for expired cleanup and can clean up immediately (secondary confirmation required). Cleanup and the hourly automatic cleanup use the same function; when retention days is 0, neither the preview nor manual cleanup deletes anything.

## Official Website Landing Page

When `serveStatic` is enabled (default `true`), both editions publicly host the same single-file official website landing page, without injecting a token, requiring login, or reading any data directory:

- `/landing.html`, `/landing`, and `/site` all return the official website landing page;
- The page is single-file and self-contained (inline CSS/JS, zero external font/image/script requests), with gzip/brotli, ETag/304, and basic security response headers;
- Accessible on desktop and mobile at 390×844, with support for `prefers-reduced-motion`; E57 adds a top-bar reading progress indicator and sticky state, fine-pointer hero parallax, staggered workflow entrance, pointer spotlight on capability cards, and FAQ answer fade-in;
- The "Official Website Landing Page" entry in the drive app sidebar points to `/landing.html`, and the main button on the official website points to `/` to enter the current edition.

## E78–E86 Dual-Edition Differences

| Capability | Account Workspace Edition | Public Delivery Edition |
|---|---|---|
| Transfer Center 3.0 | Upload queue + download queue + remote jobs, account policy (upload lanes/speed limit, download lanes, default remote lanes), 7-day stats, and live throughput | Local policy and uploads only; `/transfer/*` returns 404 and no remote/download requests are made |
| Remote Downloads 2.0 | 1–4 parallel Range connections, pause/resume, speed limit, schedule, retries, and archiving | Not available |
| Security center | Passkey passwordless sign-in, TOTP two-factor with recovery codes, app-specific passwords / API tokens, AES-256-GCM private vault | Not available |
| Collaboration and governance | Share hub, comment replies, Notification Center 2.0, file approvals, team spaces, Audit Center, Trash 2.0 | Only public share/drop pages and guest comments; no admin governance or account audit |
| Documents and smart review | Online document studio, collaboration rooms, Version Time Machine, local TF-IDF Smart Review | Account document library and Smart Review not available |
| Offline PWA | Installable, caches static shell and shows offline status | Same (static shell only; no account data cached) |

Account-edition `WebDAV 2.0` supports username + app-specific password, quota properties, Range downloads, and account isolation; the public edition does not expose WebDAV. All account-module `/health` features are `false` in public mode.

## Public Edition Boundaries

- Anyone with the URL can upload, download, rename, move, and delete files in the public space; do not place sensitive materials there.
- Data in the public and account editions is completely separate; the public edition cannot read `data/`, and the account edition does not automatically read `data-public/`.
- The public edition does not provide accounts, members, Security Center, admin statistics, export/import, WebDAV, Transfer Center policy APIs (`/transfer/*` returns 404), remote downloads, the download queue, or approvals/notifications/audit/trash centers, and does not display any administrator configuration fields.
- If both URLs are to be exposed externally at the same time, configure a separate tunnel or reverse proxy for 8088 and 8089; if only one port is mapped, the other can only be accessed on the internal network.

## Data Guard

```bash
node tools/e42-data-guard.js verify ./data
node tools/e42-data-guard.js backup ./data /path/to/backups
# Restore after stopping the service; --yes must be specified explicitly
node tools/e42-data-guard.js restore <备份目录> ./data --yes
```

## Verification

```bash
# Public edition: anonymously readable and uploadable
curl -s http://127.0.0.1:8089/health
curl -s http://127.0.0.1:8089/me

# Account edition: anonymous requests must return 401
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8088/me
```

## Open Source License

This project is licensed under the [Apache License 2.0](LICENSE). See [NOTICE](NOTICE) for copyright notices.
