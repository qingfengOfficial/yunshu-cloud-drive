[简体中文](README.md) | **English**

![Yunshu Drive · v1.1.0 official landing page](docs/assets/yunshu-promo-real.png)

# Yunshu Drive

**Yunshu Drive** is an open-source, zero-dependency, self-hosted private cloud drive and personal cloud storage server written in Node.js. It ships as a dual-edition product — an account workspace edition and a public dropbox / delivery edition — with WebDAV, file sharing, full-text search, clipboard upload, an activity ledger, a command palette, a responsive landing page, and one-click deployment for Linux, macOS, Windows, NAS, homelab, and Android Termux.

An out-of-the-box dual-edition private cloud drive: the same Node.js backend and single-page frontend, split into an Account Workspace Edition and a Public Delivery Edition. Use it as a self-hosted private cloud drive, personal cloud drive, home NAS file server, or small-team file delivery site.

- **Account Workspace Edition**: login required; separate admin / member spaces, quotas, recycle bin, sharing, WebDAV, and auditing.
- **Public Delivery Edition**: an anonymous upload / download public space; no admin console, export, or WebDAV.
- **Zero dependencies**: only Node.js ≥ 18 required; no database or Redis needed.
- **One-click deployment**: generates the admin token, writes configuration, starts both editions, runs health checks, and prints login information.
- **Official landing page**: single-file `landing.html` publicly hosted for both editions, with a paper archive aesthetic, zero external links, and desktop and mobile adaptation.

Current version: **v1.1.0** (Apache-2.0 license; the feature baseline is the E57 final acceptance, covering the E53–E57 account page, official landing page, Clipboard 2.0, Guest Share Page 2.0, Activity Ledger, and Command Palette).

## Features

- **Account page "Archive Entrance"**: two-column design when logged out (dark brand column + paper login card); password show/hide toggle, sliding indicator for the four login-mode tabs, submit loading state and error fade-in; single-column brand heading on mobile; dark mode and reduced-motion support.
- **Official landing page**: top-bar reading progress bar and sticky state, fine-pointer 3D parallax in the hero, staggered workflow entrance, pointer spotlight on capability cards and subtle icon rotation, FAQ answer fade-in; publicly hosted on three routes `/landing.html`, `/landing`, and `/site` (gzip/brotli, ETag/304, security headers, no token injection).
- **Clipboard 2.0**: `Ctrl/Cmd+V` in file view supports both the internal clipboard and the system clipboard; system files/screenshots upload to the current folder, and plain text generates a `.txt`; the internal clipboard persists and syncs across tabs; copy-failure fallback and manual copy panel; input fields and share pages do not intercept normal pasting.
- **Activity Ledger**: per-account isolated operation log (metadata for files, shares, messages, versions, and so on), `GET/DELETE /activity`, category/search/pagination/per-item viewing; real timeline in the detail drawer; the public edition neither records nor exposes the ledger.
- **Guest Share Page 2.0**: file sharing, delivery links, access limits, extraction codes; search and type filtering when there are ≥5 items, streaming ZIP download of the whole package (`GET /s/:slug/zip`); failed loads can be retried; direct browser navigation to `/s/:slug` redirects to the share page and preserves `code`.
- **Command Palette and motion**: `⌘/Ctrl+K` paper overlay, instant local archive search, command filtering, keyboard navigation, and focus restoration; bottom-docked drawer on mobile; toast hover pause and countdown progress line; theme-toggle ViewTransition circular reveal and back-to-top scroll progress ring.
- **Search and files**: unified search by name / path / content, scope follows the view, content snippets and pagination; upload queue pause / resume / cancel, refresh recovery, resumable upload, and Range downloads; online ZIP preview, photo lightbox, and version history.
- **Dossiers and personal main interface**: root-directory volume-opening summary, folder dossiers, view dossiers, and mobile dossier tabs; paper-style open-book empty state; personal profile card and personal center.
- **Admin and security**: members, space allocation, recycle bin retention period and immediate purge, read-only space integrity check, share overview and forced sign-out, email verification codes and Turnstile configuration, secure sessions; WebDAV is available only in the account edition.

## Feature Showcase

| Account Page "Archive Entrance" | Official Landing Page |
|:---:|:---:|
| ![Account page: two-column brand column and paper login card](docs/assets/showcase-account.png) | ![Official landing page: hero and interface demo](docs/assets/showcase-landing.png) |
| Dark brand column, stacked archive-page illustration, paper login card, and four-mode sliding tabs. | Paper archive aesthetic, reading progress bar, pointer parallax, and workflow tabs. |

| Clipboard 2.0 | Command Palette ⌘K |
|:---:|:---:|
| ![Clipboard: pasting text automatically generates a txt file](docs/assets/showcase-clipboard.png) | ![Command Palette: instant search of local archives and commands](docs/assets/showcase-palette.png) |
| System file/screenshot/text paste upload, internal clipboard persistence, and cross-tab sync. | Command palette local archive search, command filtering, keyboard navigation, and mobile bottom-docked drawer. |

| Mobile Account Page | Mobile Landing Page and Command Palette |
|:---:|:---:|
| ![Mobile account page: single-column brand heading and login card](docs/assets/showcase-account-mobile.png) | ![Mobile landing page and command palette](docs/assets/showcase-mobile-palette.png) |
| 390×844 single-column layout, compliant touch targets, no horizontal overflow. | Mobile brand landing page and bottom-docked command palette, with automatic reduced-motion fallback. |

### Public Delivery Edition

Upload, download, and organize the public space without an account; no admin console, export, or WebDAV.

![Public Delivery Edition: anonymous upload, download, and public space](docs/assets/showcase-public.png)

## Dual Editions

| Capability | Account Workspace Edition | Public Delivery Edition |
|---|---|---|
| Login | Login required | Anonymous, no account needed |
| Spaces | Separate admin / member spaces | Single public space |
| Admin console / export / WebDAV | Supported | Not available |
| Official landing page | `/landing.html`, `/landing`, `/site` | Same as left |
| Default port | 8088 | 8089 |
| Default data directory | `./data` | `./data-public` |

The two editions must use different `dataDir` values.

## Quick Start

### Option 1: Download the Release and Deploy in One Click (Recommended)

Download the asset `yunshu-drive-v1.1.0.zip` from GitHub Releases, extract it, and run:

```bash
unzip yunshu-drive-v1.1.0.zip
cd 云枢网盘-双版本
bash 一键部署.sh
```

Default ports:

- Account Workspace Edition: `http://127.0.0.1:8088/` (landing page at `/landing.html`)
- Public Delivery Edition: `http://127.0.0.1:8089/` (landing page at `/landing.html`)

The admin account is `admin`; the token is generated automatically and printed, and also written to `运行信息.txt` (permissions 0600). After the first login, you can change email / human verification and other settings in the admin console.

If a port is in use:

```bash
bash 一键部署.sh --account-port 8098 --public-port 8099
```

On root + systemd environments, you can install it to start on boot:

```bash
sudo bash 一键部署.sh --systemd
```

Daily management:

```bash
bash 一键部署.sh status
bash 一键部署.sh restart
bash 一键部署.sh stop
bash 一键部署.sh token
```

### Option 2: Run Directly from the Repository Root

```bash
# Account Workspace Edition (default 8088, config file config.json, data directory ./data)
bash start-account.sh

# Public Delivery Edition (default 8089, config file config.public.json, data directory ./data-public)
bash start-public.sh

# Start both editions at once
bash start-both.sh
```

You can also enter `账户空间版/` or `公共投递版/` and run `bash start.sh` in each.

## Device Platforms

- **Windows**: one-click deployment with Git Bash; or manually run `node server.js` in PowerShell.
- **macOS**: install Node 22 with Homebrew, then run `bash 一键部署.sh`.
- **Linux**: Node ≥ 18, one-click deployment; root + systemd enables start on boot.
- **NAS / Docker**: Node 22 image with the account edition / public edition directories mounted separately.
- **Android**: Termux can experimentally act as the server; run `bash 一键部署-手机.sh`, requires Node ≥ 18, and phone sleep may interrupt the service.
- **iPhone / iPad**: cannot run a Node server; can only act as a browser / WebDAV client.
- **Mobile / tablet clients**: access via browser, or add to the home screen; the account edition works with WebDAV clients.

> Phones are not a platform where "download an app and you can deploy". Android requires Termux; iOS can only access an existing server. For full steps, see **[Device Configuration Guide](docs/en/device-setup.md)**.

## Verified

- E57 account page: **7/7** (desktop two-column/keyboard order, password visibility toggle, error message and loading-state reset, admin login, mobile 390×844, dark mode, reduced-motion, four tabs and mobile four tabs, zero pageerror)
- E57 landing page motion: **6/6** (scroll progress bar/sticky state, pointer parallax bi-directional tilt and return to zero, staggered workflow entrance, capability card spotlight/icon, FAQ fade-in, mobile, reduced-motion, zero external requests/4xx/errors)
- E56 clipboard UI: **9/9**; E56 landing page hosting: **12/12**
- E55 Command Palette/motion: **10/10**; E54 Share Page 2.0: **10/10**; E53 guest flow: **9/9**; E52 dossiers and empty states: **9/9**
- E49 backend: **12/12**; E49 UI: **8/8**; E48 motion: **15/15**; E47: **20/20**
- 25 inline scripts compile; `node tools/e42-data-guard.js verify ./data` returns `issues: []`
- One-click deployment has been tested by extracting the release archive: startup, health check, `status`, and `stop` pass.

## Limitations

- When exposing it externally, place it behind an HTTPS reverse proxy; do not expose it bare.
- The Public Delivery Edition is anonymous: anyone with the address can upload, rename, and delete files in the public space, so do not store sensitive material there.
- Real Resend email delivery, live Turnstile, ChmlFrp tunnel speed, and physical-disk tenant isolation have not been verified in the release package; E57 tests verify human-verification script mounting with a local stub.
- Application-layer space isolation is not the same as disk encryption; administrators still have access to the server file system.
- The clipboard reads system clipboard content only during an explicit user paste event, never in the background; plain-text paste generates a `.txt` without extension parsing.

## Documentation

- [Dual-Edition Deployment](README-双版本.en.md)
- [Feature Introduction](docs/en/features.md)
- [Device Configuration Guide](docs/en/device-setup.md)
- [v1.1.0 Release Notes](docs/en/RELEASE_v1.1.0.md)
- [E57 Account Page and Landing Page Motion](docs/en/releases/E57账号页与官网动效.md)
- [E57 Final Acceptance](docs/en/validation/E57_FINAL_VALIDATION.txt)
- [v1.0.3 Release Notes](docs/en/RELEASE_v1.0.3.md)

## Keywords / Search keywords

private cloud drive, self-hosted cloud drive, open-source cloud drive, personal cloud drive, home NAS file server, Node.js cloud drive, WebDAV cloud drive, dual-edition cloud drive, zero dependencies, one-click private cloud deployment, file sharing, clipboard paste upload, full-text search, activity ledger, command palette, official landing page.

self-hosted cloud drive, private cloud storage, personal cloud server, Node.js file server, WebDAV file server, open-source cloud storage, file sharing, file manager, NAS alternative, homelab file storage, zero-dependency, one-click deploy, clipboard upload, single-page web app.

## Open Source License

This project uses the [Apache License 2.0](LICENSE). See [NOTICE](NOTICE) for copyright notices.
