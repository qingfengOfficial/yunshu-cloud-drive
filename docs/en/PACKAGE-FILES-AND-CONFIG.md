[简体中文](../源码包文件与配置说明.md) | **English**

# Yunshu Drive · Source Package Files and Configuration

This guide covers **v2.6.0 Intuitive Edition** (feature baseline E173, Node.js ≥ 18, zero npm dependencies): the layout of the source package, required vs. optional files, `package.json` and startup methods, `config.json` fields, dual-edition settings, and troubleshooting when a hosting platform (such as WorkBuddy) misclassifies the repository as a static site. For deeper configuration details see [`CONFIGURATION.md`](CONFIGURATION.md); for server deployment see [`DEPLOYMENT.md`](DEPLOYMENT.md).

## 1. Top-level layout

The package keeps a flat root layout: `server.js` and the start scripts live at the root, while `账户空间版/` (account edition) and `公共投递版/` (public edition) are self-contained runnable copies.

| Path | Type | Purpose |
|---|---|---|
| `server.js` | Required | Node.js backend and static hosting (API, auth/roles, files, shares, MCP, `/health`, etc.) |
| `index.html` | Required with `serveStatic: true` | Single-file front-end app |
| `landing.html` | Optional | Marketing landing page served at `/landing.html` |
| `sw.js` | Optional | PWA service worker (offline cache and shell) |
| `mcp.js`, `mcp-client.js` | Optional | MCP server and client helper; the drive runs without MCP |
| `package.json` | Required by platforms / optional locally | Declares Node ≥ 18 and `npm start` → `node server.js`; lets hosting platforms detect a Node app instead of a static site |
| `VERSION` | Version marker | Current version (`2.6.0`) |
| `config.json` | Account-edition config | Sanitized sample tracked at the root (`token` empty); first run generates a random token and writes it back (if read-only, it applies to this run and is printed to the log) |
| `config.public.json` | Public-edition config | Public delivery edition sample, `accessMode: "public"` |
| `config.example.account.json`, `config.example.public.json` | Release-package samples | Provided in the release zip; copy to `config.json` / `config.public.json` on first deployment |
| `start.sh` | Root start script | Checks Node ≥ 18, then `exec node server.js` using the default root `config.json` |
| `start-account.sh` | Root start script | Sets `YUNSHU_CONFIG=$PWD/config.json` and starts the account edition (default 8088) |
| `start-public.sh` | Root start script | Sets `YUNSHU_CONFIG=$PWD/config.public.json` and starts the public edition (default 8089) |
| `start-both.sh` | Root start script | Starts both editions (their data directories must differ) |
| `一键部署.sh`, `一键部署-手机.sh` | Deployment scripts | Generates/reuses a token, writes both edition configs, starts services in the background and runs health checks; supports `status` / `stop` / `restart` / `token` |
| `ensure-up.sh`, `restore-service.sh` | Ops helpers | Process restart / systemd recovery helpers used with one-click deployment |
| `账户空间版/` | Edition copy | Ships `server.js`, `index.html`, `landing.html`, `sw.js`, `mcp*.js`, `start.sh`, `config.json`, `package.json`, `README.md`; defaults to 8088 / `./data` |
| `公共投递版/` | Edition copy | Same file set; its `config.json` is public mode; defaults to 8089 / `./data-public` |
| `README.md` / `README.en.md`, `README-双版本.md` / `.en.md`, `双版本说明.md` / `.en.md`, `邮件验证码配置.md` / `.en.md` | Docs | Entry READMEs, dual-edition differences, email verification-code setup |
| `docs/` | Docs and samples | Configuration/deployment guides, MCP/Agent docs, `docs/deploy/` proxy and systemd/supervisor samples, screenshot assets |
| `tests/`, `animation-plans/`, `.github/` | Dev optional | Self-tests, motion notes, GitHub Actions and Issue/PR templates; not needed at runtime |
| `tools/e42-data-guard.js` | Ops optional | Data verification, backup and restore tool (does not include `config.json`; migrate config separately) |
| `PACKAGE_MANIFEST.txt`, `SHA256SUMS.txt`, `manifest.json` | Checksums | Repository/release file hashes, version and packaging metadata |

### Runtime directories (excluded from the release package; never commit)

| Path | Purpose |
|---|---|
| `data/`, `data-public/` | Account/public runtime data (files, database, snapshots). **The two editions must use different directories** |
| `logs/` | One-click deployment logs and PIDs |
| `e42-backups/`, `deploy/` | Local backups and private deployment files (frpc binaries/internal addresses; never in a public package) |
| `.tasks/`, `docs/releases/` | Local task output and historical release zips; excluded from packaging |
| `config.account.json` | Personal local configuration; not part of the source package |

## 2. Required vs. optional files

| Scenario | Minimum files | Notes |
|---|---|---|
| Account edition (single) | `server.js`, `index.html`, `config.json` (or copy of `config.example.account.json`), `package.json` (hosted platforms) | Missing `sw.js`, `mcp*.js` or `landing.html` does not break core drive features |
| Public delivery edition | `server.js`, `index.html`, `config.public.json` (or copy of `config.example.public.json`), `package.json` | Uses its own `dataDir` (default `./data-public`) |
| Both editions | All root files plus both configs | Use `bash start-both.sh` or `bash 一键部署.sh` |
| Hosted platform (WorkBuddy / PaaS) | Required files above plus **`package.json` in the entry directory** | The platform detects Node via `package.json`; provided at the root and in both edition directories |
| API only | `server.js`, `package.json` | Set `serveStatic: false`; configure `origin` and `trustedOrigins` for a separately hosted front-end |

> `dataDir` in `config.json` is resolved relative to the directory containing `server.js`. It is an application quota, not total host disk capacity. Real disk capacity is returned live by `/me` and `/storage/overview` in the `disk` field.

## 3. Startup and `package.json`

`package.json` provides the following entry point (no `dependencies`; no `npm install` required to start):

```json
{
  "main": "server.js",
  "scripts": { "start": "node server.js" },
  "engines": { "node": ">=18" }
}
```

- **Hosted platforms / local**: run `npm start` or `node server.js` in the entry directory. `server.js` reads `config.json` next to itself; the port comes from `config.json` (`port`, sample 8088) unless the platform injects `PORT`, which takes precedence.
- **Account edition**: `bash start-account.sh` (equivalent to `YUNSHU_CONFIG=$PWD/config.json node server.js`, default 8088).
- **Public edition**: `bash start-public.sh` (equivalent to `YUNSHU_CONFIG=$PWD/config.public.json node server.js`, default 8089).
- **Both editions**: `bash start-both.sh` or `bash 一键部署.sh`.
- **Deploying an edition directory standalone**: `cd 账户空间版 && npm start` (or `bash start.sh`); same for `公共投递版/`. Each reads its own `config.json` and resolves its data directory relative to itself.
- You can also run `YUNSHU_CONFIG=/absolute/path/config.json npm start`; environment variables apply only to the current process and are never written back to JSON.
- Without a config file, `server.js` generates defaults (port **8787**, data directory `./data`); copy a sample or use the edition start scripts for 8088/8089.

### Hosting requirements (WorkBuddy, etc.)

1. **Choose Node / Web Service as the publish type, not Static Site.** Only when the entry directory has `package.json` will the platform launch a Node process and route `/health`, `/files`, `/auth/*` and other dynamic endpoints.
2. Set the start command to `npm start` (or `node server.js`); leave the build command empty. No dependencies need installing (if the platform runs `npm install` anyway, zero dependencies finishes instantly).
3. If the platform injects `PORT`, the server listens on it automatically (default host `0.0.0.0`); no need to edit `config.json`'s port.
4. When `token` is empty in the account `config.json`, the first run generates a random token and tries to write it back; on a read-only filesystem it is printed in the startup log. You can also fix it via the `YUNSHU_TOKEN` environment variable.
5. `data/` must be writable. Ephemeral/serverless filesystems lose data on restart; mount a persistent volume for real use.
6. Verify `GET /health` returns **HTTP 200 JSON** with `ok`, `release.version=2.6.0` and `release.baseline=E173`. A static page/404 or the front-end banner "当前离线 · 已缓存的页面仍可浏览" means a static file server is still in front; revisit step 1 and check `package.json` and the runtime type.
7. The WorkBuddy gateway requires the entry URL to carry `?sharecode=...` (or an existing `__wb_rsc` cookie); the front-end preserves it in share links automatically. It is unrelated to `config.json`.

## 4. Configuration files and samples

| File | Used by | Tracked | Notes |
|---|---|---|---|
| `config.json` | Root `server.js` / `start-account.sh` / `npm start` | Sanitized sample at root | Account-edition runtime config; put real secrets only in the deployment environment |
| `config.public.json` | `start-public.sh` / `start-both.sh` public instance | Sanitized sample at root | Public-edition runtime config |
| `config.example.account.json`, `config.example.public.json` | First run from the release zip | Generated for releases | Derived from sanitized configs; copy to runtime names before start |
| `账户空间版/config.json`, `公共投递版/config.json` | Edition-directory startup | Yes (sanitized, empty `token`, `injectToken: false`) | Read when deploying an edition directory standalone |

Before first start:

```bash
cp config.example.account.json config.json        # needed from the release zip; optional in the repo root
cp config.example.public.json config.public.json
python3 -m json.tool config.json >/dev/null
bash start-account.sh
```

Restart the relevant process after editing JSON. Never commit real `token`, `emailApiKey` or `turnstileSecretKey` values.

## 5. `config.json` reference

### 5.1 Basics and network

| Field | Default | Description |
|---|---|---|
| `port` | `8787` | Listen port; samples use 8088/8089; `PORT` env overrides |
| `host` | `0.0.0.0` | Listen address; use `127.0.0.1` behind Nginx/Caddy; `HOST` overrides |
| `indexFile` | `index.html` | Front-end entry file served by the backend |
| `dataDir` | `./data` | Data directory resolved relative to `server.js`; account and public editions must differ |
| `serveStatic` | `true` | Serve `index.html` and the landing page; set `false` for API-only |
| `origin` | `*` | Allowed CORS origin; set the public origin in production, e.g. `https://drive.example.com` |
| `injectToken` | `true` | Inject a token into hosted pages; set `false` for public deployment |
| `trustedOrigins` | `[]` | External trusted origins when a reverse proxy rewrites Host; full URLs or bare hostnames (HTTPS assumed) |
| `webauthnRpId` | `""` | Fixed RP ID for Passkeys (usually `drive.example.com`); derived from request origin if empty |
| `webauthnOrigins` | `[]` | Allowed full origins for Passkeys, e.g. `["https://drive.example.com"]` |

### 5.2 Account, session and security

| Field | Default | Description |
|---|---|---|
| `token` | `""` | Admin access token; auto-generated and written back when empty; **never use a weak fixed value**; also the admin login password |
| `accessMode` | `account` | `account` requires login with per-account isolation; `public` is a no-login public space |
| `adminUser` | `admin` | Legacy-compatible admin username |
| `adminEmail` | `""` | Admin email; once set, admin logs in with email + access token |
| `allowLegacyUsernameLogin` | `false` | Temporarily allow legacy username login during migration; disable afterwards |
| `sessionHours` | `168` | Session lifetime in hours |
| `maxSessionsPerAccount` | `25` | Maximum active device sessions per account (1–100) |
| `registrationEnabled` | `false` | Self-registration switch; requires both email service and Turnstile to enable |

### 5.3 Storage, transfer and trash

| Field | Default | Description |
|---|---|---|
| `quotaGB` | `10` | Application quota in GB; not host disk capacity; public sample commonly uses `100` |
| `maxFileGB` | `2` | Single-file limit in GB |
| `zipLimitGB` | `4` | Single ZIP archive limit in GB (ZIP format caps at 4GB) |
| `downloadCacheGB` | `8` | Persistent download snapshot cache limit in GB |
| `trashRetentionDays` | `30` | Trash retention days; `0` disables automatic cleanup |
| `versionMaxCount` | `5` | Historical versions kept per file; `0` disables history (max 50) |
| `textPreviewMaxBytes` | `524288` | Text online preview read limit in bytes |
| `searchIndexMaxBytes` | `2097152` | Full-text index read limit per file in bytes (default 2MB) |
| `activityMaxEntries` | `300` | Maximum activity/transfer ledger entries per account (10–2000) |
| `remoteFetchAllowedHosts` | `[]` | Allowlisted hosts for remote fetch; private/loopback addresses blocked by default; add only for tests/intranet |
| `publicName` | `公共空间` | Public mode display name; account sample uses `云枢 · 账户空间`, public sample uses `云枢 · 公共投递`; `YUNSHU_PUBLIC_NAME` overrides |
| `publicOwner` | `public` | Public-mode data owner identifier; usually left unchanged |

### 5.4 Email verification codes and Turnstile (account edition)

| Field | Default | Description |
|---|---|---|
| `emailProvider` | `resend` | Email provider; currently Resend HTTP API |
| `emailApiKey` | `""` | Resend API Key (write-only; never commit) |
| `emailFrom` | `""` | Resend-verified sender, e.g. `Yunshu <noreply@example.com>` |
| `turnstileSiteKey` | `""` | Cloudflare Turnstile Site Key |
| `turnstileSecretKey` | `""` | Cloudflare Turnstile Secret Key (write-only) |
| `turnstileVerifyUrl` | `https://challenges.cloudflare.com/turnstile/v0/siteverify` | Turnstile verify endpoint; usually unchanged |

Admins can configure these in the "邮件与验证码" admin panel; saving writes `config.json` with mode `0600` and secrets are never echoed. Verification codes are 6 digits, valid for 10 minutes, max 5 attempts, single-use; send interval 60 seconds, 4/hour per mailbox, 8/hour per IP. Without an email service the send endpoint returns 503. `registrationEnabled` requires both email service and Turnstile. See [`邮件验证码配置.en.md`](../../邮件验证码配置.en.md).

## 6. Dual-edition configuration

| Item | Account edition `config.json` | Public edition `config.public.json` |
|---|---|---|
| Start script | `bash start-account.sh` or `npm start` | `bash start-public.sh` |
| Default port | `8088` | `8089` |
| Default data dir | `./data` | `./data-public` |
| `accessMode` | `account` | `public` |
| `publicName` | `云枢 · 账户空间` | `云枢 · 公共投递` |
| `quotaGB` (sample) | `10` | `100` |
| Login | Required, per-account isolation | No login; anyone with the URL can read/write the public space |
| Disabled features | — | Accounts/admin, WebDAV, remote fetch, `/transfer/*`, etc. |

The two editions must use different `dataDir` values, otherwise the public edition may expose account files. Keep separate random `token` values. Behind an HTTPS reverse proxy: set `host` to `127.0.0.1`, `injectToken: false`, `origin` to the public origin, and add `trustedOrigins` if the proxy preserves the Host. See [`../deploy/nginx-yunshu.conf.example`](../deploy/nginx-yunshu.conf.example) and [`../deploy/README.md`](../deploy/README.md). For more differences see [`README-双版本.en.md`](../../README-双版本.en.md).

## 7. Environment variable overrides

These variables override JSON fields after `loadConfig()` for the current process only and are never written back:

| Variable | Overrides |
|---|---|
| `YUNSHU_CONFIG` | Config file path (default `config.json` next to `server.js`) |
| `PORT` | `port` (takes precedence when a platform injects it) |
| `HOST` | `host` |
| `YUNSHU_TOKEN` | `token` (non-empty string; explicit empty string is rejected and a random token is used) |
| `QUOTA_GB` | `quotaGB` |
| `MAX_FILE_GB` | `maxFileGB` |
| `ORIGIN` | `origin` |
| `DATA_DIR` | `dataDir` |
| `YUNSHU_ADMIN_USER` | `adminUser` |
| `YUNSHU_ADMIN_EMAIL` | `adminEmail` |
| `YUNSHU_ALLOW_LEGACY_USERNAME_LOGIN` | `allowLegacyUsernameLogin` (only string `true` enables) |
| `YUNSHU_SESSION_HOURS` | `sessionHours` |
| `YUNSHU_MAX_SESSIONS` | `maxSessionsPerAccount` |
| `YUNSHU_ACCESS_MODE` | `accessMode` (`account` / `public`) |
| `YUNSHU_PUBLIC_NAME` | `publicName` |
| `YUNSHU_INDEX_FILE` | `indexFile` |
| `YUNSHU_SEARCH_INDEX_MAX_BYTES` | `searchIndexMaxBytes` |
| `YUNSHU_ACTIVITY_MAX_ENTRIES` | `activityMaxEntries` |
| `YUNSHU_TRUSTED_ORIGINS` | `trustedOrigins` (comma-separated) |

## 8. Hosted deployment checklist

1. **Entry files**: `package.json` exists at the repo root (or in the deployed edition directory) with `scripts.start` set to `node server.js`.
2. **Runtime type**: choose Node.js / Web Service, not Static Site; the platform port comes from its `PORT` variable (or an agreed port).
3. **Initial config**: root `config.json` ships sanitized defaults; override in the deployment environment and never commit real tokens.
4. **Writable paths**: `dataDir` (default `./data`) and the `config.json` location must be writable; on read-only filesystems use `YUNSHU_TOKEN` and `DATA_DIR`.
5. **Health check**: `curl -s https://<your-domain>/health` returns JSON with `release.version=2.6.0` and `release.baseline=E173`.
6. **Page check**: login gate/file page works and the banner "当前离线 · 已缓存的页面仍可浏览" is gone; browser devtools shows `/health` as 200.
7. **Public security**: HTTPS terminates at the proxy; `host` binds loopback/internal only; `injectToken: false`; set `origin`, `trustedOrigins`, `webauthnRpId`, `webauthnOrigins` as needed.

## 9. Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| "当前离线 · 已缓存的页面仍可浏览" banner and `/health` 404 | Platform treats the repo as a static site and runs a static file server, so dynamic endpoints never start | Ensure `package.json` exists in the entry directory, switch the runtime type to Node, set start command to `npm start` or `node server.js`, and redeploy |
| Slow first load briefly shows "当前离线" (offline) or never recovers | Older front-end gave the initial probe a fixed 1.8 s timeout and never retried after it fired | Current source waits 10 s, silently retries once, then keeps probing with 1.5/3/5/8/12 s backoff and hides the bar automatically on success; the Retry button probes immediately without reloading. Hard-refresh or update to the latest code if you still see the old behavior |
| Service runs on 8787 instead of 8088/8089 | Samples were not copied and `node server.js` fell back to defaults | Copy `config.example.account.json` / `config.example.public.json` to the script filenames, or use `start-account.sh` / `start-public.sh` |
| Admin password unknown / login fails | Empty `token` generated on first run and written back; read-only FS only printed it in logs | Read the token from startup logs or `config.json`, or preset `YUNSHU_TOKEN` |
| Config edits have no effect | Process not restarted, or env override wins | Restart the process; env vars have higher priority than JSON |
| Service fails to start after JSON edit | Invalid JSON syntax | Validate with `python3 -m json.tool config.json >/dev/null` |
| Sending verification code returns 503 | Resend email service not configured | Configure `emailProvider`, `emailApiKey`, `emailFrom` and verify the sender domain |
| POST/write requests return CSRF origin mismatch behind a proxy | Proxy rewrites Host so Origin ≠ Host | Set `trustedOrigins` to the public origin, or forward `Host $host` |
| WorkBuddy new window shows 403 "链接不完整" | Entry URL missing `?sharecode=...` | Open the full app entry with `sharecode`; in-app share links already keep it |
| Public edition shows account files | Both editions share one `dataDir` | Set `./data` and `./data-public` separately and restart |

## 10. Packaging and release checks

- Confirm `version` in the root, `账户空间版/`, and `公共投递版/` `package.json` files matches `VERSION`, and that copies of `index.html`, `server.js`, `sw.js`, `mcp*.js` have identical hashes.
- Check relative doc links; run `python3 tests/e60-i18n-check.py`, `python3 tests/e87-docs-landing-check.py`, `python3 tests/e96-readme-credibility-check.py`, `python3 tests/e160-offline-probe-recovery-check.py`; for releases also run `python3 tests/e88-final-release-check.py`.
- A release zip must include `package.json`, current docs and `config.example.*.json`, `RELEASE_NOTES.md`, `SHA256SUMS.txt`, `manifest.json`, and exclude `config.json`, `config.public.json`, `data/`, `data-public/`, `logs/`, `deploy/`, `e42-backups/`, `.tasks/`, `docs/releases/`.
- To update an already published version, cut a new patch version instead of replacing same-named Release assets (avoids CDN cache issues).
