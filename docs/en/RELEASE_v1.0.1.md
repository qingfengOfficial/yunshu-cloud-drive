[简体中文](../RELEASE_v1.0.1.md) | **English**

# Yunshu Drive v1.0.1

v1.0.1 is the mobile and documentation revision of v1.0.0, and includes E47 · Search 3.1 and E46 · Search 3.0 enhancements.

## Search 3.1

- The search box now includes `role="search"`, `aria-controls`, `name`, `maxlength`, and `enterkeyhint`; the keyboard focus ring is 2px cinnabar and is no longer overridden by base styles.
- Fixed content hits without a snippet being mistakenly labeled "path hit", multi-word query snippets being empty, and pagination offset being clamped to 5000 causing duplicate pages.
- The server recognizes `type:` / `tag:` / `owner:` / `is:` / `size:` syntax; `type:代码 云枢` no longer returns 0 from remote; filter terms do not participate in body-text search.
- At 390px, snippet buttons are 44px; when path hits are hidden, the empty state explains why; light/dark snippet text contrast both exceed AA 4.5:1.

## Search 3.0

- Server `/search` supports pagination and returns the real total; name/path hits no longer re-read the body text, and only content-hit candidates read the first 512 KB of text.
- The frontend adds "Load more", showing "Showing X of N items"; path hits can be collapsed with one click; content hits continue to show snippets.
- Fixed directly opening `#/photos` being reset to the files view by startup routing; photo view statistics and in-photo search are available.
- 130 content hits were tested with pagination as 100 + 30; at 390px the snippet bar and buttons have no horizontal overflow.

## Fixes

- Added `一键部署-手机.sh`: Android / Termux can start the account edition and public edition, automatically reads existing ports and tokens, checks port occupancy before startup, and supports `status / restart / stop / token`.
- Clarified mobile capability boundaries: Android can use Termux as an experimental server; iPhone / iPad cannot run the Node server and can only act as clients.
- Device tutorials now include Termux installation, extraction, LAN access, sleep keep-alive, port conflicts, and FAQ.
- Added promotional images at the top of `docs/en/features.md` and `docs/en/device-setup.md`, displayed directly in Markdown.
- Promotional images changed to real product UI screenshots, no longer using AI illustrations.
- `config.json` in the installation package is reset to an empty token and default ports 8088 / 8089, carrying no test tokens or test data.

## UI Enhancements

- E48: The account edition sidebar adds a profile card and Personal Center; administrators / members go directly to the admin overview and Security Center respectively; at 390px a bottom drawer is used; not injected in the public-delivery edition.
- E49: The account edition "My Files" root directory adds a front-matter summary, summarizing the full repository's registered count, used space, last-seven-day change bar-line chart, and folder / shared / recycle bin statistics; it automatically collapses in search, filtering, multi-select, the details drawer, and subdirectories.
- E50: After entering a folder, adds a "Folder Records" header showing item count at this level, capacity, last modification, type breakdown, today's changes, and sharing status; the folder name becomes the top bar's main title, and the top bar item count statistics automatically hide when the summary appears.
- E51: Recent, Favorites, Shared, Recycle Bin, and Tag views uniformly add a "View Dossier" showing current composition, capacity, last modification, and view-specific facts; empty views retain their original empty state.

## Verification

- The one-click deployment script was tested after extraction from the archive: startup, administrator login, `status`, `restart`, and `stop` all passed.
- `一键部署-手机.sh` was verified on Linux by simulating the Termux flow: custom port startup, login, status, restart, stop, and port-conflict blocking all passed.
- Real-device Termux on phones is still recommended to be checked item by item according to the tutorial; power-saving policies from different manufacturers may affect background survival.

## Assets

- `yunshu-drive-v1.0.1.zip`
- SHA-256 and size are available on the Release page and in `PACKAGE_MANIFEST.txt`.
