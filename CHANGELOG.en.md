[简体中文](CHANGELOG.md) | **English**

# Changelog

> This repository keeps only the current-version summary; earlier phase-by-phase records are no longer distributed here. All test figures are author-run self-tests, not a third-party audit or production guarantee.

## v2.2.0 Theme Studio Edition (2026-12-27, feature baseline E145)

### Theme Studio

- Four independent design languages: **Paper Ledger / Fluent (Fluent 2) / Liquid Glass / Print Brutal** — layout, typography, radii, borders, shadows, density and motion change together; it is not a recolour.
- Paper Ledger includes eight paper tones plus Follow system. The 980px Theme Studio modal offers four layout-preview skin cards and eight tone chips; hover/focus previews only and click applies, with the same entry in Settings and the Review Desk.
- The four design languages cover every secondary panel and overlay (Share Hub, Approvals, Trash, Notifications, Drop Collection, Transfer Center, MCP Access, Admin, detail drawer, context menu, and more).
- Remaining standalone feature modules are covered: Team Space, Smart Review, Remote Downloads, Private Vault, Diagnostics, the online document editor and export menu, share online editing, clipboard fallback, and the storage cleanup assistant.

### Motion and transitions

- Per-skin rhythm tokens and theme-switch material morphing (background, text, border, radius and shadow transitions).
- Existing overlays keep their keyframe names while adopting skin rhythm; missing entrances are added, press-and-release feedback is unified, and all of it degrades under `prefers-reduced-motion` and `data-anim=off`.

### Compatibility and boundaries

- Version metadata remains v2.2.0 / E145; no backend API, data format, permission or quota change, and inline scripts remain at 59.
- See [`docs/RELEASE_v2.2.0.md`](docs/RELEASE_v2.2.0.md) for details. All tests are author-run self-tests, not a third-party audit; see README for the complete boundaries.
