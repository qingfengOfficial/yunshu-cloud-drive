[简体中文](../RELEASE_v1.1.0.md) | **English**

# Yunshu Drive v1.1.0

v1.1.0 is the E57 final acceptance release. Following v1.0.3 (E52), it covers iterations E53–E57, completing the visitor flow, Share Page 2.0, activity ledger, Review Desk, Clipboard 2.0, marketing landing page, and the account page's “Archive Entrance” redesign, and is repackaged according to the existing dual-edition repository conventions.

## Key Changes

### Access and Accounts
- **Account page “Archive Entrance”**: the logged-out gate now uses two columns (dark brand panel + paper-style login card); password show/hide toggle, sliding base for the four-mode login tabs, submit loading spinner, and error messages; a single-column brand title on mobile, with dark mode and `prefers-reduced-motion` support.
- **Visitor flow (E53)**: `GET /s/:slug` continues to return JSON for API clients; browser navigation receives a 302 to `/?share=<slug>` while preserving `code`; expired/revoked links lead to a human-readable explanation page.
- **Visitor Share Page 2.0 (E54)**: search and type filtering, streaming download of the full package as ZIP (`GET /s/:slug/zip`, retaining permission/extraction code/rate-limit boundaries), and retry on failed loads.

### Files and Operations
- **Clipboard 2.0 (E56)**: the file view's `paste` event handles both internal and system clipboards uniformly; the internal clipboard persists and syncs across tabs; supports system file/screenshot uploads and plain-text `.txt` paste; `copyText` fallback and manual copy panel; fixed the image thumbnail race condition.
- **Activity ledger (E49)**: per-account isolated operation log (metadata for files, shares, messages, versions, etc.), `GET/DELETE /activity`, real timeline in the details drawer; the Public Delivery Edition neither records nor exposes the ledger.
- **Review Desk (E55)**: `⌘/Ctrl+K` paper-style overlay with instant local archive search, command filtering, keyboard navigation, and focus restoration; bottom-docked drawer on mobile; Toast hover-pause and circular reveal for color/theme ViewTransition.

### Interface, Website, and Deployment
- **Marketing landing page `landing.html` (E56/E57)**: single file with no external links; sticky header and mobile menu, three-line hero headline, interface mockups, keyword marquee, workflow tabs, capability cards, dual-edition section, deployment commands, FAQ, and CTA; E57 adds a reading progress bar, sticky state, hero pointer parallax, staggered workflow entrance animations, capability card glows, FAQ fade-in, and reduced-motion fallback.
- **Public website routes for both editions**: `/landing.html`, `/landing`, and `/site` (gzip/brotli, ETag/304, security headers, no token injection).
- **Repository and deployment**: retains `账户空间版/`, `公共投递版/`, `一键部署.sh`, `一键部署-手机.sh`, and legacy documentation; the root directory and both edition directories are synchronized with the E57 code, startup scripts, sanitized configuration, and acceptance tests; `PACKAGE_MANIFEST.txt` provides file-by-file verification.

## Compatibility

- Data directories and configuration formats are compatible with v1.0.3; the two editions must still use different `dataDir` values (Account Edition: `./data`; Public Edition: `./data-public`).
- The `GET /s/:slug` API contract is preserved; direct browser visits to share links now use a 302 redirect to the share page.
- The Public Delivery Edition still does not expose the admin panel, export, or WebDAV; `/activity` returns 404 in the Public Edition.
- Legacy deployments can replace `server.js`, `index.html`, and `landing.html` and then restart; deployments using `一键部署.sh` only need to restart via the script included in the package.

## Acceptance

- E57 account page **7/7**, E57 website motion effects **6/6**;
- Regression: E48 **15/15**, E55 **10/10**, E56 Clipboard UI **9/9**, E56 Website **12/12**, E49 Backend **12/12**, E47 **20/20**;
- `node --check server.js`, the 25 inline script blocks in `index.html` compile, and `node tools/e42-data-guard.js verify ./data` reports no issues;
- `一键部署.sh` was tested from an extracted release archive for starting both editions, health checks, `status`, and `stop`;
- See `docs/en/releases/E57账号页与官网动效.md` and `docs/en/validation/E57_FINAL_VALIDATION.txt` for detailed records.

## Assets

- `yunshu-drive-v1.1.0.zip`
- See the Release page and `PACKAGE_MANIFEST.txt` for size and SHA-256.
