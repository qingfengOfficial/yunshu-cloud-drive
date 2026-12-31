[简体中文](CHANGELOG.md) | **English**

# Changelog

> This repository keeps only the current-version summary instead of historical phase logs; see Git history for earlier commits.

## v2.4.0 Demo Edition (E158, 2026-12-31)

Building on the four independent design languages, tactile interactions and MCP access of v2.3.0 Tactile Edition, this release adds a demo mode and a recording mode, and completes download-entry and mobile-interaction fixes.

### Demo mode and recording mode
- `?demo=1`: opens an isolated demo dataset without signing in, shows a demo banner at the top, and supports one-click reset, switching to recording mode, or exiting to the landing page. Demo mode never reads real account or public-space data, sends no same-origin backend requests, and never overwrites real local data or API settings.
- `?record=1` (or `?demo=1&record=1`): recording mode hides the demo banner, offline notice, sync dot and toasts, and keeps the page title as "云枢 · 网盘". Every load starts from the initial 12 root sample items; creating folders and other actions do not write to browser storage, so a reload restores the clean state.
- Demo entry points are available on the landing hero, FAQ, footer and account login gate; demo scripts are merged into the main script, keeping 59 inline scripts.

### Download and mobile interaction fixes
- Downloads from desktop file rows, detail drawer, fullscreen preview and multi-select bar now trigger the original file URL directly, and multi-select downloads skip folders automatically; mobile downloads from the detail drawer start directly.
- On mobile, all 15 sidebar entry points now auto-close the sidebar; the detail drawer uses a modal scrim and leaves no residual selection bar after closing; clearing search restores the bottom navigation; the batch action bar clears the bottom navigation.

### Dual editions and docs
- Root, Account Space and Public Delivery editions keep the same `index.html` and `landing.html`; Chinese/English README, CHANGELOG, landing FAQ and release notes are synchronised to v2.4.0.

### Author-run self-tests, not a third-party audit
- Local checks cover: demo/recording isolation 10/10, download entry points 5/5, mobile interactions 12/12, plus the existing Theme Studio, tactile, MCP, motion, security and release-package regressions.
- All numbers are author-run local automated results, **not a third-party audit, penetration test or production load test**; scope and limits are described in README "Self-tests and verification boundaries".

### Compatibility and boundaries
- Data format, database schema and storage layout are unchanged; upgrade from v2.3.0 / v2.2.0 / v2.1.0 / v2.0.0 by replacing program files.
- Demo and recording modes use frontend sample data only and do not connect to the backend; production deployments still follow the dual-edition guide, use an HTTPS reverse proxy and tighten access boundaries.
