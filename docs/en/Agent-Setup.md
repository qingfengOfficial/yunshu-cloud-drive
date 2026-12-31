# Yunshu Drive · Agent Operations & Setup Guide

> Applies to v2.5.0 Editorial Edition (Node.js ≥ 18, zero new dependencies). This guide explains how to connect an external AI agent to Yunshu Drive (MCP server) and how to safely use Yunshu to reach external MCP servers. For protocol details, the complete tool table, and REST APIs, see the [MCP Support Guide](MCP.md).

## 1. Choose an integration path

| Scenario | Recommended path | Notes |
|---|---|---|
| Agent runs on another machine / phone / cloud, or the client supports Streamable HTTP | **HTTP endpoint** `POST /mcp` | Recommended. No Node or `mcp.js` needed on the client machine; works for remote Yunshu, NAS, and Docker deployments |
| The client only supports stdio, or the agent and Yunshu share one machine | **stdio bridge** `node mcp.js` | The client spawns a local process that forwards to the Yunshu REST API |
| The agent should use other MCP tools (search, database, external APIs) | Yunshu **MCP Access → External tools** | Configure the external server and allowlists in the web panel, then let an admin call `yunshu_list_external_tools` / `yunshu_call_external_tool` |
| Document Q&A / retrieval only; no writes | App-specific password with `read` scope only | Least privilege; write attempts are rejected |

> Never put the admin master token in a URL, a public page, a repository, or a screenshot. Do not look for MCP in the Public Delivery Edition — it is not available there.

## 2. Before you configure

### 2.1 Service URL

| Deployment | Example URL |
|---|---|
| Local Account Workspace Edition (default) | `http://127.0.0.1:8088` |
| LAN / NAS | `http://192.168.x.x:8088` or `http://nas.local:8088` |
| Public HTTPS reverse proxy | `https://drive.example.com` |

- When the client runs on **another device**, do not use `127.0.0.1` (it points to the client itself); use an IP or domain reachable from the client.
- The reverse proxy must allow POST to `/mcp`, a body limit of at least 24 MiB, and long read timeouts. WebSocket is not required.
- If a browser-based web client connects cross-origin, you may need to allow its origin via `origin` in `config.json`; desktop clients and CLI agents usually connect server-side and are not subject to browser CORS.

### 2.2 Choose a credential

| Credential | Where to get it | Capabilities |
|---|---|---|
| Admin access token | `token` in `config.json` (generated on first start; also printed in startup logs) | All 34 tools: files, shares, AI, admin, external MCP |
| App-specific password `ys_...` | Sign in to the web UI → open Settings → **Manage app passwords & transfer** → **App passwords & transfer** → **Create app password** → select **API read-only** or **API read & write** as needed (leave WebDAV unchecked if unused) | Files, sharing, AI search/ask and storage overview tools; limited by `read` / `write` scope; admin console, external MCP and token management receive upstream 403 |

- **The app-specific password is shown in plaintext only once**; copy it into a password manager or client credential config immediately. Only its SHA-256 hash is stored.
- Revoke unused passwords in the same panel; revocation takes effect immediately.
- All credentials are account-level. Do not use the login password instead, and never send tokens to untrusted agents or third-party prompt platforms.
- For read-only retrieval, create an app password with **API read-only** (it can read files and share lists, view storage overview, and call AI search/ask); add **API read & write** only when the agent must write files or create shares. Admin tools (user management, audit, external MCP, etc.) require the admin access token.

### 2.3 Verify connectivity

```bash
curl -s http://127.0.0.1:8088/health | python3 -m json.tool
curl -s -H "Authorization: Bearer <ACCESS_TOKEN>" http://127.0.0.1:8088/mcp/info | python3 -m json.tool
```

A healthy `/mcp/info` returns `endpoint: "/mcp"`, `toolCount: 34`, and tool descriptors. A 401 means check the token; a connection error means check the service and port.

### 2.4 Client runtime

- **Node.js**: the stdio path needs Node.js ≥ 18. Check `node -v`, then get the absolute path with `which node` (macOS / Linux / Git Bash) or `where node` (Windows PowerShell / CMD).
- **`mcp.js` path**: the stdio path needs `mcp.js` from the Yunshu source directory (for example `/opt/yunshu/mcp.js`). If the client is remote, prefer HTTP instead of copying the source.
- **JSON config**: no trailing commas, no single quotes; Windows backslashes must be escaped as `\\`.
- **Restart the client** (or reload MCP servers) after saving, then confirm `yunshu_*` tools appear in the tool list.

## 3. Copy-ready templates

### Template A: HTTP (recommended)

```json
{
  "mcpServers": {
    "yunshu-drive": {
      "type": "http",
      "url": "https://drive.example.com/mcp",
      "headers": {
        "Authorization": "Bearer YOUR_TOKEN"
      }
    }
  }
}
```

- For local testing use `http://127.0.0.1:8088/mcp`.
- HTTP field names vary slightly between clients (commonly `type: "http"` + `url` + `headers`; some versions use `serverUrl` or a UI form). If the client does not support `headers`, use the direct URL in Template C or the stdio bridge in Template B.
- The web UI's **MCP Access → Yunshu server → Copy HTTP config / Copy direct URL (with token)** fills in the token automatically when an administrator is signed in (including account mode, with no need to read `config.json`). If `injectToken:false` (no token injected into the page) or the token is empty, create one under **App passwords**. In account mode, a signed-in administrator receives the token via `/mcp/info` and the panel fills it automatically; a direct URL can also be assembled as `?token=YOUR_TOKEN`.

### Template C: direct URL (for single-URL AI clients)

For AI clients or chat boxes that accept only an MCP URL and cannot set headers:

```text
https://drive.example.com/mcp?token=YOUR_TOKEN
```

- Sign in as an administrator, open **MCP Access → Yunshu server**, click **Copy direct URL (with token)**, and paste the whole URL into the AI client.
- Local testing: `http://127.0.0.1:8088/mcp?token=YOUR_TOKEN`.
- The token appears in the URL and may be recorded by browser history, proxies, or client logs: use HTTPS or a trusted LAN only; for read/file-only use prefer a scoped app password; revoke leaked tokens under **App passwords**.
- The token URL works for `POST /mcp` (`?key=` is also accepted). Opening the URL directly in a browser returning `405` is expected (the endpoint only accepts POST, which also confirms the URL and token were recognized).

### Template B: stdio (token via environment)

```json
{
  "mcpServers": {
    "yunshu-drive": {
      "command": "/usr/local/bin/node",
      "args": ["/opt/yunshu/mcp.js"],
      "env": {
        "YUNSHU_URL": "http://127.0.0.1:8088",
        "YUNSHU_TOKEN": "YOUR_TOKEN"
      }
    }
  }
}
```

Equivalent argument form (handy for debugging):

```json
{
  "mcpServers": {
    "yunshu-drive": {
      "command": "node",
      "args": [
        "/opt/yunshu/mcp.js",
        "--url", "http://127.0.0.1:8088",
        "--token", "YOUR_TOKEN"
      ]
    }
  }
}
```

- Prefer an absolute `node` path: macOS `/opt/homebrew/bin/node` or `~/.nvm/versions/node/v22.x.x/bin/node`; Linux `/usr/bin/node` or `/usr/local/bin/node`; Windows `C:\\Program Files\\nodejs\\node.exe` (double backslashes in JSON).
- `mcp.js` also supports `--config /path/to/config.json` (only when Yunshu runs on the same machine and the client can read the file). Environment variables `YUNSHU_URL`, `YUNSHU_TOKEN`, and `YUNSHU_CONFIG` are supported.
- Prefer passing the token via `env` to avoid exposing it in process lists; stderr carries startup logs only, stdout carries JSON-RPC only.
- If the client does not support an `env` field under an `mcpServers` entry, use the `args` form or the client's equivalent field.

## 4. Common client config locations

> Menu labels and config paths change between versions. The reliable way is the client's **Edit Config / Open config file** action. Restart or refresh the MCP connection after saving.

| Client | Typical entry | Template | Notes |
|---|---|---|---|
| Claude Desktop | Settings → Developer → Edit Config, opening `claude_desktop_config.json` (macOS `~/Library/Application Support/Claude/`, Windows `%APPDATA%\Claude\`) | Try Template A; use B if HTTP is not recognized | Add `yunshu-drive` under top-level `mcpServers`, restart the app; trust the path opened by Edit Config |
| Cursor | Settings → MCP / Tools & MCP → Add new MCP server; or edit `~/.cursor/mcp.json` / project `.cursor/mcp.json` | Template A on versions with remote HTTP support; otherwise B | Field names vary by version; confirm the MCP panel lists the tools |
| Cline / Roo Code (VS Code) | Extension sidebar → MCP Servers → Configure MCP Servers | Paste Template A or B | Paste into the `mcpServers` object; use B if the extension only accepts stdio |
| Cherry Studio | Settings → MCP servers → Add server | HTTP type: A; stdio type: B | Fill URL + headers, or command + args + env |
| Claude Code / Codex CLI and other CLI agents | Client's `mcp add` command or config file | A or B | Use the client's `--help` for exact flags; run its tool-list command after adding |
| Custom agents / MCP SDK | Implement an MCP client | HTTP: POST `/mcp` with `Authorization: Bearer ...`; stdio: spawn `node /opt/yunshu/mcp.js` | Protocol versions `2025-06-18` / `2025-03-26` / `2024-11-05`; notifications return 202 and GET `/mcp` returns 405 by design |

> "Command node not found": replace `command` with the absolute `which node` path. "Invalid JSON": check commas, quotes, and Windows escaping.

## 5. System prompt template for agents

Paste this into the agent's system prompt or project rules to reduce accidental deletion, overwrites, and token leakage:

```text
You are a Yunshu Drive operations assistant and act through the connected yunshu_* MCP tools.

Rules:
1. Look before you write: find files by browsing with yunshu_list_files using a path (returns full path and breadcrumbs), use yunshu_tree for the overall hierarchy, and use yunshu_search_files with structured filters (scope path, kind, ext, tag, glob, modified time, size, starred) when the location is unclear. Do not rely only on string search or invent IDs. Disambiguate duplicate names with path or id; if yunshu_get_file returns candidates for a name, confirm the path first.
2. Before writing, check whether a same-name file exists in the target folder: yunshu_write_file can create or overwrite by full path (pass create_parents:true to create missing ancestors) or by name + parent/parent_path; prefer id for known files. Use encoding=utf8 for text and base64 for binary; each write is limited to 16 MiB.
3. For destructive or irreversible actions (yunshu_delete_items, overwriting existing files, revoking shares, restoring versions, bulk moves/trash), explain the effect and get user confirmation first. Pass confirm:true to yunshu_delete_items only after explicit confirmation.
4. Use least-privilege shares: default to perm=download or view, set a reasonable expiry_days, and add a code when needed. Never share the private vault or sensitive data. Revoke with yunshu_delete_share.
5. For large files, set a sensible max_bytes (default 256 KiB, max 4 MiB); if the result says truncated, tell the user.
6. Use yunshu_api_request only with an admin token and an explicit user request; never use it to access /mcp, /auth, or /dav.
7. Never print or repeat access tokens. If a tool returns isError or 401/403, report the real reason instead of pretending success.
8. When done, summarize which files were affected (id, name, path), the result, and optional next steps.
9. Always query live storage data: call yunshu_storage_overview and report used, quota, and disk (host totalBytes/freeBytes/usedBytes) from the response. Never hardcode 2TB or reuse example capacities; if a field is missing, say it is unknown.
```

## 6. Common tool call formats

| Goal | Tool and argument example |
|---|---|
| List root | `yunshu_list_files {"path":"/","limit":50}` or `yunshu_list_files {"folder_id":"root","limit":50}` |
| Browse a folder by path | `yunshu_list_files {"path":"/Projects/Design","limit":100}` |
| View directory tree | `yunshu_tree {"path":"/","depth":3,"max_nodes":300}` |
| List files recursively | `yunshu_list_files {"path":"/Projects","recursive":true,"kind":"file"}` |
| List starred only | `yunshu_list_files {"path":"/","starred":true,"limit":50}` |
| Search documents | `yunshu_search_files {"query":"type:doc weekly","path":"/Projects","limit":20}` |
| Structured filter (query optional) | `yunshu_search_files {"path":"/Projects","kind":"image","modified_after":"7d","limit":20}` or `{"glob":"*.md","size_min":"10KB"}` |
| Get details by path | `yunshu_get_file {"path":"/Projects/Design/spec.md"}` |
| Read text | `yunshu_read_file {"path":"/Projects/Design/spec.md","max_bytes":65536}` or `{"id":"<file id>","max_bytes":65536}` |
| Create a folder | `yunshu_create_folder {"path":"/Archive/Sub","create_parents":true}` or `{"name":"Archive","parent":"root"}` |
| Write a text file | `yunshu_write_file {"path":"/Projects/weekly.md","content":"# Weekly…","encoding":"utf8","create_parents":true}` or `{"name":"weekly.md","parent":"<folder id>","content":"# Weekly…","encoding":"utf8"}` |
| Overwrite an existing file | `yunshu_write_file {"id":"<file id>","content":"Updated content","encoding":"utf8"}` or `{"path":"/Projects/weekly.md","content":"Updated content"}` |
| Move/rename by path | `yunshu_move_items {"paths":["/Projects/old.md"],"parent_path":"/Archive"}` and `yunshu_rename_item {"path":"/Archive/old.md","name":"new.md"}` |
| Batch actions by path | `yunshu_star_items {"paths":["/Projects/Design/spec.md"],"star":true}`, `yunshu_trash_items {"paths":["/Projects/tmp.md"]}`, `yunshu_restore_items {"paths":["/Projects/tmp.md"]}` |
| Create a controlled share | `yunshu_create_share {"paths":["/Projects/Design/spec.md"],"perm":"download","code":"K7QM","expiry_days":7}` or `{"ids":["<file id>"],...}` |
| Local document Q&A | `yunshu_ai_search {"query":"deployment steps","limit":8}` or `yunshu_ai_ask {"question":"How do backups work?"}` |
| Check live storage usage | `yunshu_storage_overview {}` (read overview.used / overview.quota / overview.disk and answer from live values) |
| Admin audit query | `yunshu_admin_audit {"q":"MCP","limit":50}` |
| Call an external MCP tool | `yunshu_list_external_tools {}` → `yunshu_call_external_tool {"server_id":"<id>","tool":"<tool name>","arguments":{}}` |

> After a write, verify with `yunshu_list_files` or `yunshu_get_file`. Run complex operations step by step rather than batching many unverified parameters.

## 7. Typical workflows

1. **Locate files by path**: use `yunshu_tree` or `yunshu_list_files {"path":"/Projects"}` to inspect the hierarchy → enter a subfolder with `yunshu_list_files {"path":"/Projects/Design"}` or `yunshu_get_file {"path":"/Projects/Design/spec.md"}` → when unsure, call `yunshu_search_files` with `path` scope and `kind`/`ext`/`glob`/time/size filters → read or write after confirming the full path.
2. **Organize files**: browse by path → confirm with `yunshu_get_file {"path":"..."}` → `yunshu_create_folder {"path":"/Archive/2026","create_parents":true}` → `yunshu_move_items {"paths":["/Projects/doc.docx"],"parent_path":"/Archive/2026"}` (default conflict policy `rename`) → list again by path to verify.
3. **Generate and archive a document**: `yunshu_list_files {"path":"/Projects"}` to check for a same-name file → create with `yunshu_write_file {"path":"/Projects/weekly.md","content":"…"}` or `parent`/`parent_path` + `name`, or update a known file with `id` → verify with `yunshu_read_file {"path":"..."}` or `yunshu_file_versions`.
4. **Share a file**: confirm the path or `id` → `yunshu_create_share` (supports `paths`; `perm`, `code`, `expiry_days`, `max_access`) → return the share link together with the access code → revoke with `yunshu_delete_share`.
5. **Search and summarize**: `yunshu_ai_search` for candidates → `yunshu_read_file` for the original text → `yunshu_ai_summary` / `yunshu_ai_ask` for local extractive summaries and Q&A (no external model).
6. **Admin queries**: `yunshu_admin_stats` / `yunshu_admin_users` / `yunshu_admin_audit` (admin token required); prefer read-only queries and avoid changing system settings.
7. **External tool hub**: configure servers and allowlists in **MCP Access → External tools**, then have the agent call `yunshu_list_external_tools` for `server_id` / tool names and `yunshu_call_external_tool`.

## 8. Permissions and least privilege

| Caller | Read files | Write files | Shares | Admin / external MCP |
|---|---|---|---|---|
| Admin access token (`token` in `config.json`) | Yes | Yes | Yes | Yes |
| App-specific password (`read` + `write`) | Yes | Yes | Upstream 403 | 403 |
| App-specific password (`read` only) | Yes | 403 | 403 | 403 |
| Read-only member session (`viewer`) | Yes | 403 | Role-limited | 403 |
| Unauthenticated / invalid token | 401 | 401 | 401 | 401 |

- Configuring, testing, allowlisting, and managing presets for external MCP servers is admin-only; stdio servers can spawn local commands — only configure trusted sources.
- `yunshu_api_request` is an admin escape hatch that bypasses tool wrappers and calls internal REST APIs directly; keep it off for everyday agents.
- On a public deployment, create a dedicated app-specific password per agent with only the needed `read` / `write` scopes and rotate it regularly; keep the admin master token only in trusted local client configs.
- The Public Delivery Edition does not provide MCP, accounts, admin, or the panel; do not try to configure MCP on it.

## 9. Troubleshooting

| Symptom | Check |
|---|---|
| Client fails to connect / shows 0 tools | Test `/mcp/info` with `curl`; verify the URL ends with `/mcp` and the Authorization header; for remote hosts do not use `127.0.0.1`; ensure the proxy allows POST and a 24 MiB body |
| stdio fails / command not found | Replace `command` with the absolute `which node` path; confirm the absolute `mcp.js` path; run `node mcp.js --help` in a terminal; check JSON escaping |
| `401 unauthorized` | Token is wrong, revoked, or rotated; check the current `token` in `config.json` or create a new app-specific password |
| File writes / admin tools return 403 | You used a read-only app password or a non-admin session; create an API app password with the `write` scope, or use the admin credential; the admin console, external MCP and token management require the admin token |
| HTTP 405 / SSE errors | `GET /mcp` returning 405 is expected (no standalone SSE stream); the client must use Streamable HTTP POST |
| `MCP_TOOL_NOT_ALLOWED` / `MCP_SERVER_DISABLED` | These are Yunshu's external MCP allowlist and disabled-server blocks; edit the allowlist or enable the server and retry |
| A same-name file was overwritten | `yunshu_write_file` without `id` auto-overwrites a same-name file in the same folder; instruct the agent to check first and update with `id` |
| Large file read is incomplete | `yunshu_read_file` reads 256 KiB by default and 4 MiB max and sets `truncated: true`; split reads or use chunked REST upload for writes |
| Config lost after restart | Edit the config file the client actually loads (use its Edit Config action); watch double-backslash paths and JSON syntax on Windows |

## 10. Verification checklist

- [ ] `/health` is OK and `/mcp/info` returns `toolCount: 34` and `endpoint: "/mcp"`.
- [ ] The client's tool list shows `yunshu_list_files`, `yunshu_read_file`, `yunshu_write_file`, and other `yunshu_*` tools.
- [ ] Run a read-only smoke call: `yunshu_storage_overview` or `yunshu_list_files {"folder_id":"root","limit":5}`.
- [ ] Confirm tokens do not appear in client screenshots, repositories, logs, or share links; revoke unused tokens.
- [ ] If using external MCP tools, confirm server status is **Connected** and allowlists follow least privilege.

For protocol details, full parameters for all 34 tools, and external MCP management APIs, see the [MCP Support Guide](MCP.md).