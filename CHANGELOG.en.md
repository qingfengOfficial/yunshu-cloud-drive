[简体中文](CHANGELOG.md) | **English**

# Changelog

> This repository keeps only the current-version summary instead of historical phase logs; see Git history for earlier commits.

## v2.3.0 Tactile Edition (E156, 2026-12-30)

Building on the four independent design languages and eight Paper tones of v2.2.0 Theme Studio, this release adds the tactile interaction layer, relaxes MCP / AI access, and finishes a layout and legibility pass.

### Tactile interactions and motion
- Magnetic pull on the top-bar Upload button, the empty-state Upload button and the landing primary / nav CTAs (max travel 8px / 10px), springing back on leave and disabled on touch devices and reduced-motion / `data-anim=off`.
- Keyboard focus halo (`body.kbd`): a skin-tinted glow outside the 2px outline; Print Brutal uses a hard offset shadow.
- Empty-state folio tilts ±6° with pointer spotlight in the skin accent; grid tile spotlights use each skin's `--seal` tint; file rows, sidebar storage card and gauge top get spotlight / glint / press-and-release feedback.
- Segmented controls, pill groups and help tabs use a FLIP active-fill glider (240ms) with interruptible motion and position hand-off after panel repaint; fallbacks remove the glider and restore the native active fill.
- Motion uses only compositor-friendly properties such as `transform` / `opacity`, respects `prefers-reduced-motion` and `data-anim=off`, and keeps 59 inline scripts.

### MCP and AI access
- Case-insensitive `Bearer` with extra spaces tolerated; bare-token `Authorization`, `X-API-Key` and `X-Yunshu-Token` supported; `?token=` / `?key=` kept.
- `POST /mcp` accepts missing Content-Type or `text/plain`; an `Accept: text/event-stream`-only client receives a single SSE event, while JSON-accepting clients still receive JSON.
- Unauthenticated `/mcp` has its own 600 requests/minute bucket; app passwords cover files, sharing, AI search / ask and storage overview; the admin console, external MCP servers, token management and whole-site import/export remain admin-only.
- Bilingual panel notes, the MCP guide and the Agent setup guide are synchronised.

### Experience, contrast and dual editions
- New-folder and WebDAV timestamps use full UTC ISO strings; relative dates are decided by calendar day, removing mismatches between "Today / Yesterday" and "This week".
- Mobile touch targets are 44px, the toolbar is compressed to two rows, 320px titles no longer clip, and the tag strip fades; mobile storage stats use three columns; secondary text contrast in light themes is raised.
- Internal phase codes are no longer exposed in the UI or landing page; the mobile landing stamp no longer covers the subtitle and header buttons are 44px.
- Account Workspace, Public Delivery and the single-file site stay in sync; Public Delivery continues to disable admin, export, WebDAV, account modules and MCP.

### Author-run self-tests, not a third-party audit
- Covered locally: four tactile suites (magnetic 4/4, depth 4/4, finish 4/4, glide 6/6), MCP access relaxation 7/7, security regressions, theme and motion regressions, dual-edition and release-package parity.
- All numbers are author-run local automated test results, **not a third-party audit, penetration test or production load test**; see "Self-tests and verification boundaries" in the README for scope and limits.

### Compatibility and boundaries
- Data format, database schema and storage layout are unchanged; upgrade from v2.2.0 / v2.1.0 / v2.0.0 by replacing program files.
- MCP stays Streamable HTTP (`/mcp`) plus the stdio bridge; external MCP and public deployments need HTTPS reverse-proxy configuration, backups and your own validation.
