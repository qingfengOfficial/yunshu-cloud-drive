[简体中文](../RELEASE_v1.0.2.md) | **English**

# Yunshu Drive v1.0.2

v1.0.2 is the E52 final acceptance release. Building on the E51 view dossier, it finalizes responsive behavior, accessibility, and the boundaries of the public delivery edition, and regenerates the package manifest.

## UI Fixes

- 1024px search state: the duplicate top bar statistics are hidden, so the title is no longer squeezed and truncated; the search result count still appears in the toolbar summary.
- The search box hides the browser's native clear × and keeps only the 24px custom clear button.
- At 900 / 800px, folder dossiers allow "Last modified" to wrap instead of truncating the time.
- At 360px, filter chips and the view switcher no longer overlap.
- On mobile in the public delivery edition, the account bottom navigation is hidden while the entries required for anonymous upload / download are retained.

## Accessibility

- Added a skip link, a visually hidden `h1`, `main` landmarks, and breadcrumb `aria-current`.
- Completed the state semantics for checkboxes, select-all, filters, the view switcher, theme, and the mobile menu; select-all supports `mixed`.
- Fixed Space / Enter keyboard behavior for checkboxes; added focus rings, search status announcements, and hit areas for small controls.
- Adjusted the contrast of dark cinnabar text and primary button text to at least AA.

## Acceptance

- Covers widths 1440 / 1180 / 1024 / 900 / 800 / 760 / 430 / 390 / 360, light and dark modes, list and grid, root / folder / recent / search / multi-select / drawer / public edition.
- No horizontal overflow at any width, no script errors on page load, and health checks pass for both the account edition and the public edition.
- See `docs/en/releases/E52最终验收.md` and `docs/en/validation/E52_FINAL_VALIDATION.txt` for detailed records.

## Assets

- `yunshu-drive-v1.0.2.zip`
- Size and SHA-256 are listed in `PACKAGE_MANIFEST.txt` and on the Release page.
