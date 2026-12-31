[简体中文](CHANGELOG.md) | **English**

# Changelog

> This repository keeps only the current-version summary instead of historical phase logs; see Git history for earlier commits.

## v2.5.0 Editorial Edition (E159, 2026-12-31)

Building on the demo and recording modes, four independent design languages (Paper Ledger / Fluent / Liquid Glass / Print Brutal), tactile interactions and bidirectional MCP of v2.4 Demo Edition, this release redesigns the sidebar and file list and fixes cross-skin layout and demo-mode presentation issues.

### Editorial layout redesign
- The sidebar is grouped into Primary, Collaboration & Governance, and Transfer & Access, with consistent touch heights in the desktop two-column grid and the mobile single column; the landing-page link and command palette are folded into fixed quick pills at the top; when scrolled to the bottom the nav fades and reveals the footer tags and usage card.
- Desktop gains a library summary strip (folders / shared / trash) and an editorial list: 60px Paper Ledger rows, 36px icons and a sticky table header; photo view keeps desktop 32px / mobile 14px margins; grid view re-typesets card hierarchy.
- Fits viewports from 1440×900 down to 320×568 with no horizontal overflow.

### Tactile, motion and interaction polish
- Toasts support swipe-to-dismiss left or right (dismiss on threshold or fast flick, rubber-band damping at the edge), with a close button, action button and Undo while keeping readable durations.
- The Review Desk focus row becomes a full-row tonal highlight instead of a one-sided decorative bar; mobile topbar new-folder / new-document buttons become quiet transparent outlines (still 44px) while upload stays a solid primary action.
- Sidebar scroll fade, press-scale feedback and `prefers-reduced-motion` / `data-anim=off` fallbacks remain.

### Cross-skin and demo-mode fixes
- Fixes wrapped or vertically stacked group labels in Fluent / Liquid Glass / Print Brutal sidebars; all four skins now show single-line labels at 36px desktop / 44px mobile, with ellipsis plus a `title` tooltip for long English labels.
- File-row hover uses a neutral tint while the selected row uses a vermilion bar, soft tint and bold deep-vermilion filename, so hover and selection no longer compete.
- Escape closes Help & Settings, share settings, move, storage assistant and batch-rename drawers layer by layer before clearing the selection.
- In demo mode (`?demo=1`), Team Spaces, Share Hub, Approvals, Trash Center, Notifications, Transfer Ledger, Smart Search, MCP, Remote Fetch, Drop Collection and the storage assistant no longer expose the internal "demo mode isolated network requests" error; they show neutral notes or clean empty states, and toasts read "Demo mode · not connected to the server; this action will not be saved".

### Dual editions and docs
- Root, Account Space and Public Delivery editions keep the same `server.js`, `index.html`, `landing.html`, `sw.js`, `mcp.js` and `mcp-client.js`; Chinese/English README, CHANGELOG, landing FAQ and release notes are synchronised to v2.5.0.
- Adds `tests/e159-layout-polish-check.py` (56 checks) covering cross-skin sidebars, hover vs selected, Escape and demo-mode fallback.

### Author-run self-tests, not a third-party audit
- Local checks cover: layout and interaction 56/56, navigation shell 14/14, new folder 19/19, mobile interactions 12/12, Theme Studio 20/20 groups, motion 11/11, tactile 4/4 + 4/4 + 4/4 + 6/6 groups, demo/recording isolation 10/10, download entry points 5/5, MCP access relaxation 7/7, plus release-package regressions.
- All numbers are author-run local automated results, **not a third-party audit, penetration test or production load test**; scope and limits are described in README "Self-tests and verification boundaries".

### Compatibility and boundaries
- Data format, database schema and storage layout are unchanged; upgrade from v2.4.0 / v2.3.0 / v2.2.0 / v2.1.0 / v2.0.0 by replacing program files.
- Demo and recording modes use frontend sample data only and do not connect to the backend; production deployments still follow the dual-edition guide, use an HTTPS reverse proxy and tighten access boundaries.
