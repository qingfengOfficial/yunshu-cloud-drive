[简体中文](../RELEASE_v2.0.0.md) | **English**

# Yunshu Drive v2.0.0 Final (E88)

v2.0.0 is the Final release of Yunshu Drive with feature baseline **E88** (cumulative E20–E88), edition `Final`, codename "档案馆" (Archive). It completes the E78–E86 backend/frontend enhancements after v1.2.0 (E77), the E87 docs and landing sync, and the E88 Final release wrap-up. The zero-dependency single-file architecture is preserved: Node.js ≥ 18 is enough—no database, Redis, or build step.

## Highlights

### Transfer and file foundation (E78–E79)
- **Transfer kernel and WebDAV 2.0 (E78):** app-specific passwords / API tokens (`ys_` shown once, SHA-256 stored, scoped read/write and revocation), WebDAV quotas with concurrent multipart uploads, Range downloads, instant deduplication, and the data guard (verify / backup / restore).
- **File capabilities (E79):** Passkey passwordless sign-in, Remote Downloads 2.0, Drop Collection 2.0, and Version Time Machine 2.0.

### Governance and security (E80–E82, E84)
- **Sharing, comments, and audit (E80):** Share Hub pause/resume, renewal, extraction-code changes, event stats, and revocation; Comment Center and replies; Audit Center filters, pagination, rotated logs, and CSV export with formula-injection protection.
- **File approvals (E81):** 1–5 step sequential approvals, comments, reminders, cancellation, rejection, expiry, and notification/activity/audit integration.
- **Trash 2.0 (E82):** expiry countdown, three conflict-restore modes, folder-tree purge, and retention explanation.
- **Notification Center 2.0 (E84):** six stats, type filter, search, batch mark-read/delete, deep links, and full-screen mobile layout.

### Search and experience (E83, E85)
- **Global search and Review Desk 2.0 (E85):** `⌘/Ctrl+K` aggregates files, shares, comments, approvals, notifications, and trash; scope chips, body-snippet highlighting, recent items, and module commands.
- **UI Motion 2.0 (E83):** dialog entrances, view pulse, scroll shadows, and grid spotlight, with full `prefers-reduced-motion` and `data-anim=off` fallback.

### Transfer Center 3.0 and Final release (E86–E88)
- **Transfer Center 3.0 (E86):** unified upload, download, and remote task view; live throughput number and sampled chart, 7-day stats, and transfer history; account-level upload concurrency (1–6), average rate limit, download concurrency (1–4), and remote default connection policy; the public edition keeps local policy and upload tasks only.
- **Docs and landing sync (E87):** bilingual READMEs and dual-edition docs rewritten, 11 real UI showcase images added, and landing hero, capability map, dual-edition list, and FAQ aligned to E86 with Chinese/English switching.
- **Final release (E88):** `/health` adds read-only `release` metadata (`version:2.0.0`, `baseline:E88`, `edition:Final`, `codename:档案馆`, `releasedAt:2026-12-19`); landing marks v2.0 Final and adds a Final FAQ; a 6-page release-notes PDF and a Final source package with per-file SHA-256 are produced.

## Compatibility and upgrade

- Existing `/health` fields and `version:8` stay unchanged; `release` is additive and E88 requires no data migration.
- Back up config and data, update `server.js`, `index.html`, `landing.html`, and `sw.js`, restart the service, then check `release.version=2.0.0` and `baseline=E88` via `curl -s http://127.0.0.1:8088/health`.
- The account and public editions must use separate `dataDir` values; the public edition keeps admin, export, WebDAV, account modules, `/transfer/*`, and remote downloads disabled.
- The landing page stays free of external URLs/resources; config samples in the package clear tokens, API keys, and email fields.

## Validation

- E88 Final **4/4**; regressions E87 **4/4**, E56 **12/12**, E57 **6/6**, E86 **4/4**, E78 **13/13**, E79 Remote Downloads 2.0 **8/8**, E85 **3/3**, E83 **4/4**, E84 **4/4**, E55 **10/10 (no 429)**.
- `node --check server.js` passes; all 52 inline scripts in `index.html` compile via `new Function` with 0 errors; `node tools/e42-data-guard.js verify ./data` and `./data-public` return `issues: []`.
- Production 8088 / 8089 `/health`, `/landing.html`, `/landing`, and `/site` checks pass; desktop and mobile 390×844 screenshots show no horizontal overflow.

## Assets

- GitHub Release `v2.0.0` assets: `yunshu-drive-v2.0.0-final-<sha8>.zip`, its `.sha256` checksum file, and the release-notes PDF (`云枢网盘-v2.0.0-最终版发布说明.pdf`).
- The source package includes root server/frontend/landing/sw.js, start scripts, `tools/`, `tests/`, `docs/` (11 showcase images and the PDF), bilingual READMEs/dual-edition docs/CHANGELOG, and licenses, plus in-package `RELEASE_NOTES.md`, `manifest.json`, and `SHA256SUMS.txt`; production configs, data, logs, backups, and task directories are excluded.
- The repository also keeps `一键部署.sh`, `一键部署-手机.sh`, and the `账户空间版/` / `公共投递版/` per-edition deploy scripts; the Final source package includes only the root `start-*.sh` / `ensure-up.sh` scripts.

## Boundaries

- The Public Delivery Edition is anonymous—do not store sensitive material there; real Resend, Turnstile, and external tunnel speed need target-environment validation.
- Application-layer space isolation is not disk encryption; a lost private-vault master password cannot be recovered.
- The Final release does not include native desktop/mobile sync clients, external object-storage adapters (S3/OSS/COS/OneDrive), BT/FTP/S3 downloads, video transcoding, or AI subtitles.
- Market comparison cites public materials (Quark Drive Help Center, Aliyun Drive / Aliyun Help Center, CAICT personal cloud report, Nextcloud, Cloudreve, Tencent Cloud Developer Community) and copies no code or assets; see the release-notes PDF.
