# Yunshu Drive · Configuration Guide

Applies to the current v2.5.0 Editorial Edition source (feature baseline E159; Node.js ≥ 18, zero npm dependencies). Configuration files are JSON; restart the process after editing. Environment variables override JSON for the current process only and are never written back to disk.

## 1. Config files and minimal startup

| Edition | Start script | Default config | Default port | Default data dir | `accessMode` |
|---|---|---|---|---|---|
| Account Workspace | `bash start-account.sh` | `config.json` | 8088 | `./data` | `account` |
| Public Delivery | `bash start-public.sh` | `config.public.json` | 8089 | `./data-public` | `public` |
| Both | `bash start-both.sh` | both above | 8088 + 8089 | must be separate | per config |

First run from the source package — copy the sanitized examples to the filenames used by the scripts (the repository root already ships sanitized files with these names, so you may skip this):

```bash
cd yunshu-drive-v2.5.0-*
cp config.example.account.json config.json
cp config.example.public.json config.public.json
bash start-account.sh     # or start-public.sh / start-both.sh
```

- `start-account.sh` reads `$PWD/config.json`; `start-public.sh` reads `$PWD/config.public.json`; override with `YUNSHU_CONFIG=/absolute/path/config.json`.
- Running `node server.js` without a config generates `config.json` with a random token but defaults to port **8787** and `./data`; copy the examples first when you need 8088/8089.
- The startup log prints the URL, access token, config path, and data directory. An empty `token` is generated on first run and written back; the administrator login is `admin` (or `adminEmail`) with that token as password.
- Never commit real credentials (`token`, `emailApiKey`, `turnstileSecretKey`) to a public repository.
- Hosted platforms/containers: the entry directory ships `package.json` (`npm start` → `node server.js`, Node ≥ 18); platform-injected `PORT` / `HOST` / `DATA_DIR` / `YUNSHU_TOKEN` override JSON. The platform must run it as a Node web service, not a static site (otherwise `/health` returns 404); see [`PACKAGE-FILES-AND-CONFIG.md`](PACKAGE-FILES-AND-CONFIG.md).

## 2. Configuration reference

### 2.1 Network and runtime

| Key | Default | Description |
|---|---|---|
| `port` | `8787` | Listen port; examples use 8088 (account) and 8089 (public) |
| `host` | `0.0.0.0` | Listen address; use `127.0.0.1` behind a reverse proxy |
| `indexFile` | `index.html` | Front-end entry file |
| `dataDir` | `./data` | Data directory resolved relative to `server.js`; must differ between editions |
| `serveStatic` | `true` | Serve `index.html` and the landing page; set `false` for API-only |
| `origin` | `*` | CORS allowed origin; set to your public URL such as `https://drive.example.com` |
| `injectToken` | `true` | Inject token into hosted page; set `false` for public deployment |
| `trustedOrigins` | `[]` | External origins trusted when a reverse proxy rewrites Host, e.g. `["https://drive.example.com"]`; full URLs or bare hostnames (bare hostnames are treated as HTTPS) |
| `webauthnRpId` | `""` | Fixed Passkey RP ID (usually `drive.example.com`) |
| `webauthnOrigins` | `[]` | Passkey origin allow-list, e.g. `["https://drive.example.com"]` |

### 2.2 Accounts, sessions and security

| Key | Default | Description |
|---|---|---|
| `token` | `""` | Admin access token; empty means auto-generate and persist — never use a weak static token |
| `accessMode` | `account` | `account` requires login and isolates spaces; `public` is an anonymous shared space |
| `adminUser` | `admin` | Legacy admin login name |
| `adminEmail` | `""` | Admin email; when set, admin login requires email + access token |
| `allowLegacyUsernameLogin` | `false` | Temporary migration switch; turn off after migration |
| `sessionHours` | `168` | Login session lifetime in hours |
| `maxSessionsPerAccount` | `25` | Maximum active device sessions per account (1–100) |
| `registrationEnabled` | `false` | Self-registration switch; requires email service and Turnstile both configured |

### 2.3 Quota, transfer and trash

| Key | Default | Description |
|---|---|---|
| `quotaGB` | `10` | Configured application storage quota in GB (default `10`); this is not the host disk size. Set it to match your deployment and member allocation; restart after changing. Public delivery commonly uses `100` |
| `maxFileGB` | `2` | Single file size limit in GB |
| `zipLimitGB` | `4` | Per-ZIP limit in GB (ZIP format 4GB constraint) |
| `downloadCacheGB` | `8` | Persistent download snapshot cache limit in GB |
| `trashRetentionDays` | `30` | Trash retention days; `0` disables automatic cleanup |
| `versionMaxCount` | `5` | History versions kept per file; `0` disables history (max 50) |
| `textPreviewMaxBytes` | `524288` | Text preview read limit in bytes |
| `searchIndexMaxBytes` | `2097152` | Full-text search index read limit per file in bytes (2MB default) |

> Note: `quotaGB` is the application quota configured by the administrator; account usage and remaining quota are calculated from it. The real host filesystem total, used, and available bytes are read from the data directory's disk by the server and returned live in the `disk` field (`totalBytes`, `usedBytes`, `freeBytes`) of `/me` and `/storage/overview`. The UI shows both, and agents must quote the live values rather than assuming a fixed capacity or copying example values from the docs.
| `activityMaxEntries` | `300` | Max activity ledger entries per account (10–2000) |
| `dropClosed` / `dropMaxFiles` | per-share | Drop-share state/limits, not global configuration keys |
| `remoteFetchAllowedHosts` | `[]` | Host allow-list for remote fetch; private/loopback addresses are blocked by default |

### 2.4 Email OTP and Turnstile (account edition)

| Key | Default | Description |
|---|---|---|
| `emailProvider` | `resend` | Currently supports the Resend HTTP API |
| `emailApiKey` | `""` | Resend API key (write-only; never commit) |
| `emailFrom` | `""` | Verified sender, e.g. `Yunshu <noreply@example.com>` |
| `turnstileSiteKey` | `""` | Cloudflare Turnstile site key |
| `turnstileSecretKey` | `""` | Cloudflare Turnstile secret key (write-only) |
| `turnstileVerifyUrl` | `https://challenges.cloudflare.com/turnstile/v0/siteverify` | Turnstile verification endpoint |

Administrators can configure these under **Admin → Email & Verification Code** and send a test email; secrets are never echoed back and the config is stored with mode `0600`. Codes are 6 digits, valid 10 minutes, max 5 attempts, single-use; send interval 60s, 4/hour per email, 8/hour per IP. Registration requires both email and Turnstile. Without email configured the send endpoint fails closed with 503.

## 3. Environment variable overrides

`YUNSHU_CONFIG` selects the config path (default `config.json` next to `server.js`). Other variables override JSON at runtime only: `PORT`, `HOST`, `YUNSHU_TOKEN`, `QUOTA_GB`, `MAX_FILE_GB`, `ORIGIN`, `DATA_DIR`, `YUNSHU_ADMIN_USER`, `YUNSHU_ADMIN_EMAIL`, `YUNSHU_ALLOW_LEGACY_USERNAME_LOGIN` (`true` only), `YUNSHU_SESSION_HOURS`, `YUNSHU_MAX_SESSIONS`, `YUNSHU_ACCESS_MODE`, `YUNSHU_PUBLIC_NAME`, `YUNSHU_INDEX_FILE`, `YUNSHU_SEARCH_INDEX_MAX_BYTES`, `YUNSHU_ACTIVITY_MAX_ENTRIES`, `YUNSHU_TRUSTED_ORIGINS` (comma-separated).

## 4. Recommended dual-edition setup

- Account: `accessMode: "account"`, `port: 8088`, `dataDir: "./data"`, `publicName: "云枢 · 账户空间"`.
- Public: `accessMode: "public"`, `port: 8089`, `dataDir: "./data-public"`, `publicName: "云枢 · 公共投递"`.
- Keep `dataDir` distinct; the public edition is anonymous — do not put sensitive data there and avoid exposing 8088/8089 directly.

## 5. Public HTTPS reverse proxy checklist

1. Set `host` to `127.0.0.1`; only the proxy reaches origin ports.
2. Set `injectToken` to `false` and `origin` to the public HTTPS origin.
3. If the proxy forwards an internal Host (`127.0.0.1:8088`), add the public origin to `trustedOrigins`; if it sets `Host $host`, Origin and Host already match. Never trust arbitrary `X-Forwarded-Host`.
4. Passkey requires HTTPS plus `webauthnRpId` / `webauthnOrigins`.
5. Allow large uploads in Nginx (`client_max_body_size 0;`, disabled request buffering, long timeouts) — see [`../deploy/nginx-yunshu.conf.example`](../deploy/nginx-yunshu.conf.example) and [DEPLOYMENT.md](DEPLOYMENT.md).

Verify JSON and health:

```bash
python3 -m json.tool config.json >/dev/null
curl -s http://127.0.0.1:8088/health | python3 -m json.tool
```