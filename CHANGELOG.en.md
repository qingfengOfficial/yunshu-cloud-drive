[简体中文](CHANGELOG.md) | **English**

# Changelog

> This repository keeps only the current-version summary instead of historical phase logs; see Git history for earlier commits.

## v2.6.0 Intuitive Edition (E173, 2027-01-02)

Building on the v2.5.0 Editorial Edition's grouped sidebar, editorial file list, four independent design languages (Paper Ledger / Fluent / Liquid Glass / Print Brutal), tactile interactions and bidirectional MCP, this release adds multiple batches of FeelCurve interaction and motion enhancements and completes a full interaction audit with regression fixes.

### Interaction and motion enhancements
- Adds 209 FeelCurve official-spec interactions and motion effects in total across batches (counted per batch commit), covering command palette and filters, date ranges, radial menus, slide-to-confirm, edge docks, tear-off tickets and split panes, color fans, image comparison and blinds, composable grids, spring carousels, expandable status pills, drag reordering, comment feeds, steppers, expandable cards, page slide transitions, light-pad buttons, horizontal galleries, and more.
- Theme Studio · Sound Lab: `scratch-to-play` disc scrubbing, turntable animation, `waveform-seek`, `mute-memory`, and `decibel-meter`, with official parameter endpoints and keyboard Arrow adjustment.
- Storage · Organize Lab: `spring-rope`, `search-suggest`, `drag-to-reorder`, `kanban-card`, `gantt-schedule`, `cart-updates`, and `verification-code-input`.
- Help Scrollytelling Lab: `scroll-refraction`, `scroll-image-zoom`, `scroll-path-drawing`, and `scroll-story`; changing travel distance preserves scroll progress, and reaching a scroll boundary lets the outer container continue scrolling.
- Share Access & Unboxing Lab: verification-code input, copy confirmation, scissors and gift-box reveal feedback, with `prefers-reduced-motion` fallbacks and visible focus rings preserved.

### Audit and bug fixes
- Fixes sliders losing focus after mouse drag and Arrow keys stopping working; `waveform-seek` supports 42–80px bar heights, `spring-rope` endpoints 16–60, and `gantt-schedule` corner radius 2–14.
- Adds missing `configure` parameters for four scroll components (`dispersion` / `distance` / `fade` / `start` / `radius`) and keeps state and painting in sync; `cart-updates` hands focus to the sibling minus button at limit; verification-code input keeps its focus ring when complete.
- Scroll areas now use `overscroll-behavior: auto`, so Arrow keys and wheel continue scrolling the outer container at a boundary; fixes the global file-list Arrow shortcut hijacking drawers, overlays, and controls.
- Root, Account Space and Public Delivery editions keep the same `server.js`, `index.html`, `landing.html`, `sw.js`, `mcp.js` and `mcp-client.js`; Chinese/English README, CHANGELOG, SECURITY, landing FAQ and release notes are synchronised to v2.6.0; inline scripts remain 59 segments.
- Fixes Chinese leftovers when switching between Chinese and English in per-character animations (brand heading, lead paragraph, empty-state headings), flip-card copy and dynamic `aria-label` values such as drag handles; per-character effects resume in Chinese mode while English mode stays translatable as whole sentences, and the sidebar main-nav locator no longer depends on a translated `aria-label`.

### Author-run self-tests, not a third-party audit
- Adds `tests/e173-feelcurve-motion-check.py` (37 checks) covering desktop and mobile versions of the four extension panels, slider keyboard focus, configure endpoints, scroll boundaries, verification/cart focus, and cross-batch regressions.
- This round passes: E173 37/37, plus cross-batch regressions 27/27, 23/23, 11/11, 19/19; existing core suites (layout and interaction 56/56, navigation shell 14/14, new folder 19/19, mobile interactions 12/12, Theme Studio 20/20 groups, motion 11/11, tactile 4/4 + 4/4 + 4/4 + 6/6 groups, demo/recording isolation 10/10, download entry points 5/5, MCP access relaxation 7/7, release check 4/4) remain covered by the full GitHub Actions test run.
- All numbers are author-run local automated results, **not a third-party security audit, penetration test, or production load test**; see README "Self-tests and verification boundaries" for scope and limits.

### Compatibility and boundaries
- Data format, database schema and storage layout are unchanged; upgrade from v2.5.0 / v2.4.0 / v2.3.0 / v2.2.0 / v2.1.0 / v2.0.0 by replacing program files and restarting.
- Demo and recording modes use frontend sample data only and do not connect to the backend; the Public Delivery Edition is anonymous, and public deployments must use an HTTPS reverse proxy and restrict origin.
