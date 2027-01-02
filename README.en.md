[简体中文](README.md) | **English**

![Yunshu Drive · official landing page](docs/assets/yunshu-promo-real.png)

# Yunshu Drive

**Yunshu Drive** is an open-source, zero-dependency, self-hosted private cloud drive and personal cloud storage server written in Node.js. The same backend and single-file frontend ship as two editions — Account Workspace and Public Delivery — covering file management, Transfer Center 3.0, full-text search, guest sharing, an online document studio, collaboration, approvals, notifications, security, and an offline PWA.

- **Account Workspace Edition**: login required; separate admin/member spaces, quotas, role permissions, recycle bin, sharing, WebDAV 2.0, approvals, notifications, audit, and security center.
- **Public Delivery Edition**: an anonymous upload/download public space; no admin console, export, WebDAV, account modules, or remote downloads.
- **Zero dependencies**: only Node.js ≥ 18 required; no database, Redis, or npm install. The frontend is a single `index.html` (59 inline scripts) and the landing page is a single `landing.html`.
- **Run in one command**: `start-account.sh` / `start-public.sh` / `start-both.sh` for both editions, and `ensure-up.sh` to health-check and restore the local service.
- **Official landing page**: publicly hosted single-file `landing.html` for both editions, with Chinese/English switching, desktop/mobile adaptation, paper-archive aesthetics, and zero external resources.

Current version: **v2.6.0 Intuitive Edition (feature baseline E173, 2027-01-02)**. Building on the v2.5.0 Editorial Edition's grouped sidebar, editorial file list, four independent design languages — **Paper Ledger / Fluent (Fluent 2) / Liquid Glass / Print Brutal** — tactile interactions and bidirectional MCP, it adds 209 FeelCurve interaction and motion enhancements in multiple batches: Theme Studio Sound Lab (disc scrub, turntable animation, waveform seek, mute memory, decibel meter), Storage Organize Lab (spring rope, search suggest, drag reorder, kanban card, gantt schedule, cart updates, verification code input), Help Scrollytelling Lab (scroll refraction, scroll image zoom, path drawing, scroll story) and Share Access & Unboxing Lab (verification code, copy confirmation, scissors and gift box reveal), plus slider drag focus, component configure parameters, boundary scroll chaining and focus rings. Fixes the global file-list Arrow shortcut hijacking drawer/overlay scrolling, sliders losing Arrow-key focus after drag, gantt and spring-rope endpoint mismatches, cart focus loss at limit, and more. The dual-edition structure, four design languages, demo and recording modes, bidirectional MCP, WebDAV 2.0, Transfer Center 3.0, Review Desk 2.0, and security governance remain included.

**v2.0.0 Final** is the historical release-package name from 2026-12-19 (E88, Apache-2.0 license), **not a feature freeze**; the current source includes later maintenance fixes and security hardening. See [`CHANGELOG.en.md`](CHANGELOG.en.md) and the [v2.6.0 Intuitive Edition release notes](docs/RELEASE_v2.6.0.md) for the current summary; the legacy v2.0.0 Final notes are archived in the [Final release notes (PDF)](docs/云枢网盘-v2.0.0-最终版发布说明.pdf). Feature descriptions below cover the current source; see "Self-tests and verification boundaries" for test scope and limitations.

## Features

- **Account page and profile**: two-column "Archive Entrance" login, password visibility toggle, four login-mode tabs, Passkey passwordless sign-in, TOTP two-factor with recovery codes, device sessions, and security alerts; profile card, favorites, tags, version history, and a private vault.
- **Files, dossiers, and media**: dossier summaries, photo masonry, Media Center (month timeline, image/video filters, zoomable lightbox), and full-screen memory slideshows; preview images, video, audio, Markdown, text, and ZIP listings before downloading.
- **Transfer Center 3.0**: a unified panel combining the upload queue, `/downloads` jobs, and `/remote` jobs; live throughput with a 32-sample SVG sparkline, 7-day stats, and transfer history; per-account policy stores upload lanes (1–6), average speed limit, download lanes (1–4), and default remote lanes (1/2/4), syncing upload settings, download chunk lanes, and new remote jobs immediately. Supports resumable uploads, Range, conflict handling, and pause/resume/cancel/retry.
- **Remote Downloads 2.0**: background queue, 1–4 parallel Range connections, pause/resume, average speed limit, scheduled start, automatic retries, and subfolder archiving; includes SSRF protection and re-download when source content changes.
- **Search and Review Desk 2.0**: unified name/path/content search, view-scoped persistent full-text index; `⌘/Ctrl+K` Review Desk aggregates files, shares, comments, approvals, notifications, and trash with scope chips, snippet highlights, recents, and module commands; local TF-IDF Smart Review adds extractive summaries and source-grounded Q&A.
- **Guest sharing and drop collection**: file shares, Drop Collection 2.0, visit limits, access codes, expiry, guest comments and replies, streamed whole-package ZIP downloads; guests can edit text online with conflict handling; Share Hub supports pause/resume, renewal, access-code edits, event stats, and revocation.
- **Collaboration and governance**: Notification Center 2.0 (filters, search, bulk read/delete, deep links), File Approvals (1–5 sequential reviewers, reminders, cancel, expiry), Team Spaces (groups, shared libraries, file locks), Activity Ledger, and Audit Center (filters, pagination, CSV export); Trash 2.0 adds retention countdowns, conflict recovery, and permanent purge.
- **Online documents and collaboration**: create/edit Markdown and text documents, templates, outline, find/replace, HTML export/print; collaboration rooms show online members, cursor lines, and remote-update notices; saves create history versions, and Version Time Machine adds notes, tags, pinning, and arbitrary version diffs.
- **Bidirectional MCP support**: Yunshu acts as an MCP server (Streamable HTTP `POST /mcp` and stdio bridge `node mcp.js`, 34 tools + Resources/Prompts/resource templates/argument completion), reusing existing auth, permission, quota, quarantine and trash rules; it also acts as an MCP client through the **MCP Access** panel to configure, test and call external HTTP/stdio MCP servers, with tool/resource/prompt allowlists, recent call history and named call presets. App passwords cover files, sharing, AI search and storage overview tools; managing external servers is admin-only. See [MCP guide](docs/en/MCP.md).
- **Transfer kernel and WebDAV 2.0**: app-specific passwords / API tokens (`ys_` shown once, SHA-256 at rest, scoped read/write and revocation), WebDAV quotas and concurrent chunked uploads, Range downloads, instant dedup, and data guard (verify/backup/restore).
- **Security and reliability**: AES-256-GCM private vault, admin diagnostics center, space integrity checks, atomic writes, shared DB write locks, and upload commit recovery; share responses carry access codes, visit counters, and no-store headers.
- **Motion, adaptation, and offline**: global micro-interactions and dialog entrances, interruptible transitions and press-and-release feedback; `prefers-reduced-motion` and `data-anim=off` degradation; mobile 390×844 and landscape layouts; offline PWA cached shell and status bar; list/grid views. Theme Studio provides four independent design languages (Paper Ledger / Fluent 2 / Liquid Glass / Print Brutal), eight paper tones plus Follow system under Paper Ledger, four layout-preview skin cards and eight tone chips, hover/focus preview that never applies, click to apply, Arrow / Home / End cycling, and the same options in Settings and the Review Desk.

## Feature Showcase

| Official Landing Page | Account Page "Archive Entrance" |
|:---:|:---:|
| ![Official landing page: paper-archive aesthetic and capability map](docs/assets/showcase-landing.png) | ![Account page: archive entrance overlay and paper login card](docs/assets/showcase-account.png) |
| Chinese/English switching, pointer parallax, capability map, and dual-edition comparison. | Archive entrance overlay, dark brand column, and four sliding login tabs. |

| Theme Studio · Paper Ledger (default) | Theme Studio · Fluent Dawn |
|:---:|:---:|
| ![Theme Studio: Paper Ledger selected](docs/assets/showcase-theme-paper.png) | ![Theme Studio: Fluent selected](docs/assets/showcase-theme-fluent.png) |
| Warm paper, cinnabar accents, Songti titles, and hairline rules; eight paper tones plus Follow system. | Sans-serif geometry, 4px corners, white ground, and underline tabs. |

| Theme Studio · Liquid Glass | Theme Studio · Print Brutal |
|:---:|:---:|
| ![Theme Studio: Liquid Glass selected](docs/assets/showcase-theme-glass.png) | ![Theme Studio: Print Brutal selected](docs/assets/showcase-theme-brutal.png) |
| Deep aurora ground, floating capsules, specular outlines, and backdrop blur. | 2px hard ink borders, hard offset shadows, straight corners, and equal-width labels. |

| Transfer Center 3.0 | Transfer Policy |
|:---:|:---:|
| ![Transfer Center: unified tasks, live throughput, and 7-day stats](docs/assets/showcase-transfer.png) | ![Transfer policy: upload lanes, speed limit, download lanes, and default remote lanes](docs/assets/showcase-transfer-policy.png) |
| Combines upload, download, and remote jobs with a live throughput sparkline and 7-day stats. | Account policy syncs upload settings, download chunk lanes, and default remote lanes when saved. |

| Review Desk 2.0 | Notification Center 2.0 |
|:---:|:---:|
| ![Review Desk: global aggregate search and scope chips](docs/assets/showcase-palette.png) | ![Notification Center: filter stats and bulk management](docs/assets/showcase-notifications.png) |
| Aggregates files, shares, comments, approvals, notifications, and trash with recents. | Six stat cards, type filters, search, mark-all-read, and deep links. |

| Clipboard 2.0 | MCP Access |
|:---:|:---:|
| ![Clipboard: pasting text automatically generates a txt file](docs/assets/showcase-clipboard.png) | ![MCP Access: Yunshu MCP server and external MCP server panel](docs/assets/showcase-mcp.png) |
| System file/screenshot/text paste upload with cross-tab internal clipboard. | Built-in MCP server (34 tools, Streamable HTTP, and stdio bridge) plus external MCP server management. |

| Public Delivery Edition · Transfer Center |
|:---:|
| ![Public Delivery Edition: Transfer Center keeps only local policy and uploads](docs/assets/showcase-public.png) |
| Public edition keeps local-only policy and anonymous drop boundaries, without account data or remote downloads. |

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

> When starting from the source package for the first time, copy `config.example.account.json` to `config.json` and `config.example.public.json` to `config.public.json` (the repository root already ships sanitized files with these names, so you can skip this step). See the [Configuration Guide](docs/配置指南.md) for all fields and the [Deployment Guide](docs/部署指南.md) for systemd/supervisor/Nginx examples. On hosting platforms choose the Node runtime and set the start command to `npm start` (or `node server.js`) instead of a static site; see [Source Package Files and Configuration](docs/en/PACKAGE-FILES-AND-CONFIG.md).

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

The admin username is `admin`; the access token is generated on first start and written into the config file. After first login, configure members/quotas, email verification codes, Turnstile, announcements, diagnostics, and trash retention in the admin console. The GitHub repository also keeps `一键部署.sh` / `一键部署-手机.sh` and the `账户空间版/` / `公共投递版/` per-edition directories; both the repository and the final source package include the one-click scripts and per-edition directories alongside the root `start-*.sh` / `ensure-up.sh` scripts.

## Device Platforms

- **Windows**: run `bash start-account.sh` / `start-public.sh` in Git Bash, or set `YUNSHU_CONFIG` and run `node server.js` in PowerShell.
- **macOS / Linux**: Node.js ≥ 18, run the start scripts directly; deploy with systemd, supervisor, or a reverse proxy.
- **NAS / Docker**: Node 22 image with separate mounts and configs/data directories for account and public editions.
- **Android**: Termux can experimentally act as the server (Node.js ≥ 18); phone sleep may interrupt the service.
- **iPhone / iPad**: cannot run a Node server; works as a browser / PWA / WebDAV client.
- **Mobile / tablet clients**: access via browser or add to the home screen; the account edition works with WebDAV clients.

## Self-tests and verification boundaries

> The results below are author-run local automated checks (`tests/` scripts are reproducible). They are **not third-party reproduction, an independent security audit, production load testing, or a full real-device compatibility certification**; passing counts mean the scenarios covered by those scripts passed, not that every concurrency, failure, real email/Turnstile, or device scenario is verified.

- Current v2.6.0 Intuitive Edition checks cover: multi-batch FeelCurve interaction and motion enhancements (four desktop/mobile extension labs, slider keyboard focus, configure endpoints, scroll boundaries and focus rings), four independent design languages and Theme Studio, tactile and reduced-motion fallbacks, dual-edition boundaries and byte-identical three-edition sync. This round passes E173 37/37 and cross-batch regressions 27/27, 23/23, 11/11, 19/19; existing core suites (layout and interaction 56/56, navigation shell 14/14, new folder 19/19, mobile interactions 12/12, Theme Studio 20/20 groups, motion 11/11, tactile 4/4 + 4/4 + 4/4 + 6/6 groups, demo/recording isolation 10/10, download entry points 5/5, MCP access relaxation 7/7, release check 4/4) remain covered by the full GitHub Actions test run.
- GitHub Actions runs every `.py/.js` script under `tests/` in four shards, plus syntax, three-edition parity, smoke and security self-tests. This repository keeps only the current-version summary; earlier phase-by-phase records are not distributed in the repository.

## Limitations

- This project has not undergone a third-party security audit, penetration test, long-running stress test, or full real-device matrix validation; project self-tests in `tests/` are not a production security guarantee or SLA.
- Many features do not equal commercial-product maturity: collaboration editing is lightweight online presence/update notification, not CRDT/OT conflict merging; Passkey / TOTP / Resend / Turnstile depend on deployment configuration (local tests use stubs / local origin servers). Validate in your own environment and back up before deployment.
- Expose externally behind an HTTPS reverse proxy; do not expose plain HTTP ports directly.
- The Public Delivery Edition is anonymous: anyone with the URL can upload, rename, and delete files in the public space, so do not store sensitive material there.
- The public edition does not expose `/transfer/*`, remote downloads, the download queue, account modules, admin console, export, or WebDAV; its Transfer Center keeps policy locally and shows uploads only.
- Real Resend delivery, live Turnstile, and external tunnel speed require environment-specific configuration; local tests use stubs / local origin servers.
- Application-layer space isolation is not disk encryption; administrators still have server filesystem access. The private vault uses AES-256-GCM at rest separately, but a lost master password cannot be recovered. Whole-site export/import is an administrator-level single-node backup/restore: it includes accounts, all space files/version history/vault ciphertext and business metadata, but not `config.json` system settings, runtime logs, or session state; import replaces the whole database, so keep your own export before restoring.
- The clipboard reads system clipboard content only during an explicit user paste event, never in the background; plain-text paste generates a `.txt` without extension parsing.
- Current source does not implement FTP / S3 / BT, native desktop/mobile sync clients, or cross-device transfer queue sync; the v2.0.0 Final focuses on single-node self-hosting; GitHub Releases and `docs/releases/` provide the current source package and release notes.

## Documentation

- [Configuration guide](docs/en/CONFIGURATION.md)
- [Deployment guide](docs/en/DEPLOYMENT.md)
- [Source package files & configuration](docs/en/PACKAGE-FILES-AND-CONFIG.md)
- [MCP guide](docs/en/MCP.md)
- [Agent operations & setup guide](docs/en/Agent-Setup.md)
- [Documentation index](docs/README.md)
- [Dual-edition deployment](README-双版本.en.md)
- [Changelog](CHANGELOG.en.md)
- [v2.6.0 Intuitive Edition release notes](docs/RELEASE_v2.6.0.md)
- [v2.0.0 Final release notes (legacy PDF)](docs/云枢网盘-v2.0.0-最终版发布说明.pdf)
- [Security policy](SECURITY.md)
- [Contributing](CONTRIBUTING.md)
- [Landing page source](landing.html)
- [Test suite](tests/)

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
