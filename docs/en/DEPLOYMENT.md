# Yunshu Drive · Deployment Guide

Applies to the current v2.5.0 Editorial Edition source (feature baseline E159). Requirements: **Node.js ≥ 18**, zero npm dependencies, no database/Redis/build step.

## 1. Source package layout

| Path | Purpose |
|---|---|
| `server.js`, `index.html`, `landing.html`, `sw.js` | Backend, single-file app front-end, landing page, PWA service worker |
| `package.json` | Node app entry declaration (`npm start` → `node server.js`, `engines.node >= 18`); present at the root and in both edition directories so hosting platforms detect a Node app |
| `start-account.sh`, `start-public.sh`, `start-both.sh` | Root start scripts for both editions |
| `一键部署.sh`, `一键部署-手机.sh`, `账户空间版/`, `公共投递版/` | Ready-to-run dual-edition directories and one-click deployment scripts |
| `config.example.account.json`, `config.example.public.json` | Sanitized config examples (copy to `config.json` / `config.public.json`) |
| `VERSION` | Release version (`2.5.0`) |
| `docs/配置指南.md` / `docs/en/CONFIGURATION.md` | Full configuration reference (Chinese / English) |
| `docs/部署指南.md` / `docs/en/DEPLOYMENT.md` | This guide (Chinese / English) |
| `docs/源码包文件与配置说明.md` / `docs/en/PACKAGE-FILES-AND-CONFIG.md` | Source package file list, required/optional files, `package.json` and startup, hosted platform (WorkBuddy) runtime requirements and troubleshooting (Chinese / English) |
| `docs/deploy/` | Placeholder Nginx / systemd / supervisor samples |
| `docs/README.md` | Documentation index |
| `tools/e42-data-guard.js` | Data verify / backup / restore tool |
| `.github/` | GitHub Actions CI, Issue and PR templates |
| `tests/`, `animation-plans/` | Project self-tests and motion audit records (optional for deployment) |

## 2. Quick start on a host

```bash
cd yunshu-drive-v2.5.0-*
cp config.example.account.json config.json
cp config.example.public.json config.public.json
bash start-account.sh    # account edition on 8088
# or bash start-public.sh (8089) / bash start-both.sh
```

You can also run `npm start` at the repository root (equivalent to `node server.js`, reading `config.json`). On hosting platforms (e.g. WorkBuddy), choose the **Node runtime** and set the start command to `npm start` or `node server.js`, not a static site; an injected `PORT` is picked up automatically.

Startup logs print the access token, config path and data directory:

```bash
curl -s http://127.0.0.1:8088/health
curl -s http://127.0.0.1:8089/health
```

Alternatively, `bash 一键部署.sh` generates/reuses an admin token, writes both edition configs under `账户空间版/` and `公共投递版/`, starts both editions and runs health checks; use `bash 一键部署.sh status|stop|restart|token|help`.

## 3. systemd (recommended for Linux servers)

Samples: [`../deploy/systemd/yunshu-account.service.example`](../deploy/systemd/yunshu-account.service.example) and [`../deploy/systemd/yunshu-public.service.example`](../deploy/systemd/yunshu-public.service.example).

1. Put the code at `/opt/yunshu`, create a `yunshu` user, and chown the config/data directories.
2. Copy samples to `/etc/systemd/system/` without the `.example` suffix and adjust `User`, `WorkingDirectory`, `ExecStart`, `ReadWritePaths`.
3. Enable and inspect:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now yunshu-account yunshu-public
sudo systemctl status yunshu-account yunshu-public
journalctl -u yunshu-account -n 50 --no-pager
```

## 4. supervisor

Use [`../deploy/supervisor-yunshu.conf.example`](../deploy/supervisor-yunshu.conf.example), replace `/opt/yunshu`, the user and Node path, then `supervisorctl reread && supervisorctl update`.

`ensure-up.sh` and `restore-service.sh` in the package target the author's platform supervisor paths; on a generic server use your own systemd/supervisor config, or borrow only the health-check logic.

## 5. Nginx HTTPS reverse proxy

See [`../deploy/nginx-yunshu.conf.example`](../deploy/nginx-yunshu.conf.example) (account 8088 and public 8089 server blocks). Key points:

- `client_max_body_size 0;` — default 1MB causes 413 on large uploads.
- `proxy_request_buffering off;` and `proxy_buffering off;` avoid buffering large files on the proxy; use long `proxy_read_timeout` / `proxy_send_timeout`.
- `proxy_set_header Host $host;` passes the public Host for CSRF origin matching; if your proxy keeps the internal Host, configure `trustedOrigins: ["https://drive.example.com"]` in the edition config.
- Set `host: 127.0.0.1`, `injectToken: false`, `origin: "https://drive.example.com"` for public deployments.
- Never expose 8088/8089 directly to the internet. Replace domain names and certificate paths before use.

## 6. Upgrade, backup and troubleshooting

- **Upgrade**: back up config/data → replace `server.js`, `index.html`, `landing.html`, `sw.js` → restart → verify `/health` (`release.version`, `baseline`).
- **Backup / restore** (stop the service first; restore requires `--yes`):

```bash
node tools/e42-data-guard.js verify ./data
node tools/e42-data-guard.js backup ./data /path/to/backups
node tools/e42-data-guard.js restore <backup-dir> ./data --yes
```

- **413 on upload**: allow larger bodies in Nginx or set `client_max_body_size 0`.
- **403 `origin mismatch`**: align `origin`, proxy `Host` header and `trustedOrigins`.
- **Wrong port/URL**: check the “config file” line in startup logs and whether you copied the example configs.
- **Passkey unavailable**: confirm HTTPS and `webauthnRpId` / `webauthnOrigins` match the domain.
- **Health check**: `curl -s http://127.0.0.1:8088/health`; logs go to systemd journal, supervisor log, or `logs/` when using `start-both.sh`.