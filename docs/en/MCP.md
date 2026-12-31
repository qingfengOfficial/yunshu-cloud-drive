# Yunshu Drive MCP Support

> Applies to v2.5.0 Editorial Edition. MCP (Model Context Protocol) lets external AI clients read and write Yunshu files, and lets Yunshu consume external MCP tools, resources, and prompts. The implementation lives in `mcp.js` and `mcp-client.js` with **zero new dependencies** — only Node.js ≥ 18 is required. For a step-by-step client setup walkthrough, see the [Agent Operations & Setup Guide](Agent-Setup.md).

## Two directions

| Direction | Meaning | Entry point |
|---|---|---|
| **Yunshu as an MCP server** | External AI clients such as Claude Desktop, Cursor, Cherry Studio, and Cline call Yunshu capabilities over MCP | HTTP: `POST /mcp` (Streamable HTTP); stdio: `node mcp.js` |
| **Yunshu as an MCP client** | Yunshu connects to external MCP servers (HTTP or stdio child process), tests and calls them from the **MCP Access** panel, or proxies them through `yunshu_call_external_tool` | Sidebar **MCP Access**; APIs `/mcp-servers`, `/mcp-tools` |

**Edition boundary**: MCP is available only in the Account Workspace Edition. The Public Delivery Edition does not expose `/mcp`, `/mcp/info`, `/mcp-servers`, `/mcp-tools`, or the MCP panel.

## Before you start

1. Service URL: local default `http://127.0.0.1:8088`; use your HTTPS domain in production (for example `https://drive.example.com`).
2. Credentials: the `token` in `config.json` (admin master token, all tools), or an app-specific password `ys_...` created under **Settings → Transfer & connectivity → Manage app passwords & transfer → App passwords & transfer** (covers files, sharing, AI search and storage overview tools; limited by `read` / `write` scopes; shown once).
3. Basic connectivity check:

```bash
curl -s http://127.0.0.1:8088/health | python3 -m json.tool
curl -s -H "Authorization: Bearer <ACCESS_TOKEN>" http://127.0.0.1:8088/mcp/info | python3 -m json.tool
```

4. Web panel: sign in and open **MCP Access** in the sidebar. The server section provides **Copy HTTP config** and **Copy stdio config**. With `injectToken:false` or a cookie-only session, the copied config contains the `<访问令牌>` placeholder and you must replace it with the `token` from `config.json`.
5. Reverse proxy: allow POST to `/mcp`, a request body limit of at least 24 MiB, long enough timeouts, and no caching or rewriting of the `Authorization` header. See [Configuration Guide](CONFIGURATION.md) and [Deployment Guide](DEPLOYMENT.md).

## Yunshu as an MCP server

### 1. HTTP Streamable MCP (recommended)

Endpoint: `https://your-host/mcp` (local `http://127.0.0.1:8088/mcp`).

- Protocol: JSON-RPC 2.0. Supported methods: `initialize`, `notifications/initialized`, `ping`, `tools/list`, `tools/call`, `resources/list`, `resources/templates/list`, `resources/read`, `prompts/list`, `prompts/get`, `completion/complete`, `logging/setLevel`.
- Auth: `Authorization: Bearer <access token>` (`Bearer` is case-insensitive and extra spaces are tolerated). `X-API-Key: <access token>`, `X-Yunshu-Token: <access token>` or a bare `Authorization: <access token>` also work. **AI clients that accept only a single URL** can use `https://your-host/mcp?token=<access token>` (works for `POST`; `?key=<access token>` is also accepted). After signing in as an administrator, click **Copy direct URL (with token)** in the **MCP Access** panel to generate it automatically. App-specific passwords cover files, sharing, AI search and storage overview tools within their `read` / `write` scopes (admin console, external MCP and token management still require the admin token or an admin session); same-origin login cookies work with Origin / Referer CSRF validation for writes.
- A token in the URL can appear in browser history, proxy logs, or client logs; use it only over HTTPS or a trusted LAN, prefer a scoped app password for read/file-only use, and revoke it in **App passwords** if leaked. Unauthenticated `/mcp` requests return `401` with a hint listing the supported auth methods; unauthenticated `/mcp` has its own rate-limit bucket of 600 requests/minute per source and no longer consumes login/WebDAV failure quota (other endpoints remain at 8/minute).
- Protocol version negotiation: `2025-06-18`, `2025-03-26`, `2024-11-05`; unknown or missing values fall back to `2025-06-18`.
- Request format: `POST /mcp`; `Content-Type: application/json` is recommended (missing or `text/plain` is also parsed as JSON instead of returning 415), `Accept: application/json, text/event-stream`. If a client declares only `Accept: text/event-stream`, the server replies with `text/event-stream` (`event: message` + `data: <JSON-RPC result>`); when JSON is also accepted, the reply stays JSON. Request body limit is 24 MiB.
- `initialize` responses include `Mcp-Session-Id`, which clients may send on later requests. Notifications return `202`; `GET /mcp` returns `405` (no standalone SSE stream; per-request SSE on POST is described above); `DELETE /mcp` returns `204`.

Minimal connectivity check (list tools):

```bash
# Option 1: Authorization header
curl -s http://127.0.0.1:8088/mcp \
  -H "Authorization: Bearer <ACCESS_TOKEN>" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}'

# Option 2: direct URL with token (for AI clients that accept only one URL)
curl -s "http://127.0.0.1:8088/mcp?token=<ACCESS_TOKEN>" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}'
```

Client config example (for `mcpServers` clients supporting HTTP and custom headers):

```json
{
  "mcpServers": {
    "yunshu-drive": {
      "type": "http",
      "url": "http://127.0.0.1:8088/mcp",
      "headers": {
        "Authorization": "Bearer YOUR_TOKEN"
      }
    }
  }
}
```

> If your client accepts only one URL and cannot send custom headers, use `http://127.0.0.1:8088/mcp?token=YOUR_TOKEN` (or copy the direct URL from the panel). If your client does not support `headers` or only supports stdio, use the stdio bridge below. Field names vary slightly between clients (for example `url`, `type`, or `serverUrl`); follow your client's current documentation.

### 2. stdio bridge (works for desktop clients)

`mcp.js` is also a stdio MCP server that forwards newline-delimited JSON-RPC from stdin/stdout to the Yunshu REST API:

```bash
node mcp.js --url http://127.0.0.1:8088 --token YOUR_TOKEN
# or read config.json (when mcp.js and the server are on the same machine):
node mcp.js --config /path/to/config.json
```

Environment variables `YUNSHU_URL`, `YUNSHU_TOKEN`, and `YUNSHU_CONFIG` are supported. When no URL is given and `--config` is not passed, it tries `config.json` in the current working directory and defaults to `http://127.0.0.1:8787`; it exits with status 2 when no token is available. Logs go to stderr only; stdout carries JSON-RPC only.

Desktop client example:

```json
{
  "mcpServers": {
    "yunshu-drive": {
      "command": "node",
      "args": ["/abs/path/yunshu/mcp.js", "--url", "http://127.0.0.1:8088", "--token", "YOUR_TOKEN"]
    }
  }
}
```

- Prefer an absolute path for `node` — GUI clients often have a `PATH` without nvm or Homebrew Node.
- For better hygiene, pass the token through the client's environment (`YUNSHU_TOKEN`) instead of command arguments, which may be visible in process lists.
- When Yunshu runs on a NAS, in Docker, or on a remote server and the client machine has neither Node nor `mcp.js`, use the remote HTTP endpoint.

### 3. Tools (34)

You no longer need string searches or guessed IDs to find and manage files: every path is rooted at `/` (for example `/Projects/Design/spec.md`), including folders with spaces or non-ASCII names. Start with `yunshu_list_files` passing `path`, or call `yunshu_tree` to see the hierarchy at a glance; when unsure where a file lives, use `yunshu_search_files` with structured filters (scope path, kind, extension, tag, glob, modified time, size, starred, shared) — `query` may be empty. Write, folder creation, move, rename, batch actions, and share creation accept `path` / `paths` / `parent_path`, so you do not have to look up file IDs first.

| Group | Tools | Description |
|---|---|---|
| Discovery and read | `yunshu_list_files` | Browse direct children by `path` (such as `/` or `/Projects/Design`) or `folder_id`; returns `folder`, `path`, `breadcrumbs`, full item `path`, `childCount`, and pagination `hasMore`; supports `kind` / `ext` / `name_contains` / starred / trash / time / size filters, `recursive` (with `relative_path`), and sorting |
| | `yunshu_get_file` | Get details by ID, `path`, or name, including full path, breadcrumbs, parent folder, folder child counts and preview; duplicate names return `candidates` instead of guessing |
| | `yunshu_search_files` | Search names, paths, and indexed content with `type:` `tag:` `is:` `size:` syntax; also filter by scope (`path` / `folder_id`), `kind` / `ext` / `tag` / `glob` / name / path / starred / shared / modified time / size and sort results; `query` may be empty (for example, recent images) |
| | `yunshu_tree` | Directory tree view (folders first) with `path`, `depth` (1–6, default 3), `max_nodes`, `include_files`, and file filters `kind` / `ext` / `name_contains` / starred (folders always remain for navigation) |
| | `yunshu_read_file` | Read by ID, `path`, or name; UTF-8 text or base64 binary, default 256 KiB, up to 4 MiB |
| | `yunshu_file_versions` | List version history by ID or `path` |
| | `yunshu_restore_version` | Restore a version by ID or `path` |
| | `yunshu_storage_overview` | Storage usage, quota, real host disk availability, and item stats |
| Write and manage | `yunshu_create_folder` | Create a folder with `name` + `parent` (default `root`), `name` + `parent_path`, or a full `path`; `create_parents: true` creates missing ancestors |
| | `yunshu_write_file` | Write a file (UTF-8/base64, ≤ 16 MiB per call): overwrite by `id`, create/overwrite by full `path` (with optional `create_parents`), or create by `name` + `parent` / `parent_path` (same-name file is overwritten; same-name folder returns a conflict) |
| | `yunshu_move_items` | Move 1–200 items by `ids` or `paths` to `parent` (ID) or `parent_path` (folder path); conflict policy `rename` / `skip` / `overwrite` |
| | `yunshu_rename_item` | Rename by `id`, `path`, or name (use `id` / `path` when names collide) |
| | `yunshu_star_items` | Star / unstar items by `ids` or `paths` |
| | `yunshu_trash_items` | Move items to trash by `ids` or `paths` (restorable) |
| | `yunshu_restore_items` | Restore items from trash by `ids` or `paths` |
| | `yunshu_delete_items` | Permanently delete by `ids` or `paths`; requires `confirm: true` (moves to trash, deletes, and checks for failed items) |
| Shares | `yunshu_create_share` | Create/update a share by `ids` or `paths` (permission `view`/`download`/`edit`/`drop`, access code, expiry, access limit, comments, drop limits, etc.) |
| | `yunshu_list_shares` | List shares in this space |
| | `yunshu_get_share` | Share config, stats, and recent events |
| | `yunshu_delete_share` | Revoke a share |
| Local AI | `yunshu_ai_search` / `yunshu_ai_ask` / `yunshu_ai_summary` | Local TF-IDF search, extractive Q&A, and summaries; no external model |
| Admin | `yunshu_admin_stats` / `yunshu_admin_users` / `yunshu_admin_audit` | Stats, users, audit log (admin only) |
| | `yunshu_list_downloads` | Download / transfer queue |
| External MCP | `yunshu_list_external_tools` / `yunshu_call_external_tool` | List / call configured external MCP tools (admin only; allowlist and disabled state apply) |
| | `yunshu_list_external_resources` / `yunshu_read_external_resource` | List / read external MCP resources (admin only, disabled state applies) |
| | `yunshu_list_external_prompts` / `yunshu_get_external_prompt` | List / get external MCP prompts (admin only, disabled state applies) |
| Advanced | `yunshu_api_request` | Admin escape hatch for internal REST APIs (JSON); blocks `/mcp`, `/auth`, `/dav` |

All tools carry MCP annotations (`readOnlyHint` / `destructiveHint` / `openWorldHint`); `tools/list` is paginated.

### 4. Resources, prompts, and completions

- **Resources**: `yunshu://file/<id>` (lists non-trashed files; reads return text or a base64 blob) and `yunshu://folder/<id>` (lists direct children; `root` is the root folder).
- **Resource templates**: `resources/templates/list` returns file and folder URI templates.
- **Prompts**: `summarize_file` (`id`), `find_file` (`query`), `share_file` (`id`, `days`).
- **Argument completion**: `completion/complete` completes file IDs by ID / filename prefix and `share_file.days` with 1 / 3 / 7 / 30.

### 5. Permissions and security boundaries

| Caller | Allowed |
|---|---|
| Admin access token (`token` in `config.json`) or admin session | All tools (files, shares, AI, admin, external MCP) |
| App-specific password (`ys_...`) | File, sharing, AI search/ask and storage overview tools work; admin tools, external MCP tools and token management still receive upstream 403; read-only scope cannot write or create shares |
| Regular / read-only member session | Read tools work; write tools follow existing role permissions (`viewer` is read-only) |
| Unauthenticated | `401 unauthorized` |

Other security conventions:

- All `/mcp` tool executions call the existing REST API through internal loopback using the caller's original token or cookie (with a same-origin `Origin` header for CSRF validation). Quotas, trash, quarantine, approvals, versions, and audit rules therefore apply exactly as on the web UI.
- Quarantined items and trash items are blocked by existing API rules; MCP exposes no bypass.
- Managing external MCP servers (`/mcp-servers`, `/mcp-tools`, resources/prompts) is admin-only. stdio configs can spawn local processes — configure trusted servers only.
- External servers support `allowedTools` (empty array = all), `allowedResources` (empty = all; a trailing `*` is a prefix wildcard), and `allowedPrompts` (empty = all). Allowlists apply to list, read, call, and aggregate endpoints: blocked tools return `403 MCP_TOOL_NOT_ALLOWED`, resources return `403 MCP_RESOURCE_NOT_ALLOWED`, prompts return `403 MCP_PROMPT_NOT_ALLOWED`; disabled servers return `409 MCP_SERVER_DISABLED`.
- External server configs live in `data/db.json` under `mcpServers` (per owner). HTTP headers, stdio env vars, and preset arguments may contain secrets — protect backups (file mode defaults to `0600`).
- Every external tool call (success, tool `isError`, upstream error, allowlist block, disabled block) appends a summary to the server's `recentCalls` (last 20 entries: time, tool, ok, duration ms, error code/summary, and preset name when matched). **Arguments and result bodies are never stored**; editing or disabling a server preserves history.
- Each external server can store up to 30 named call presets (`toolPresets`; names are case-insensitive unique, args must be a JSON object ≤ 64 KiB, tools must pass `allowedTools`). Config export (`mcpServers`) excludes presets; deleting a server removes its presets.
- External resources and prompts are fetched live and shown only temporarily in the web panel; nothing is cached in the database. Resource templates are structural hints and do not grant read access. Prompt argument completion proxies `ref/prompt` + one `argument` only; resource completion is not proxied.
- The Public Delivery Edition does not expose MCP endpoints or panels.

### 6. Limits and notes

- Storage capacity: `yunshu_storage_overview` returns `overview.used` (current space usage), `overview.quota` (the configured account quota), and `overview.disk` (live `totalBytes`, `usedBytes`, and `freeBytes` from the filesystem hosting the data directory). Report capacity or free space only from the live response; never assume a fixed capacity or reuse example values from the docs (such as 2TB). `quota` limits uploads; `disk` reflects real host headroom.
- `yunshu_write_file`: up to ~16 MiB per call; use the web UI or chunked REST upload for larger files.
- Path rules: `/`, `root`, and `~` all mean the root folder; paths match segment by segment (a unique case-insensitive match also resolves), duplicate same-name folders along a path return `409` with candidates, and `/` is forbidden in item names.
- Kind filters: `kind: "doc"` covers `doc` / `pdf` / `sheet` / `slide` plus `md` / `txt` (which Yunshu classifies as `code`); `kind: "file"` means all non-folders; `kind: "other"` covers files outside documents, images, video, and audio.
- Structured search: with `query`, `yunshu_search_files` pages through Yunshu `/search` (at most the first 1000 hits) and applies scope/filter checks locally, reporting `scanned` / `scan_total` / `scan_truncated`; without `query`, it filters full metadata directly. `glob` with `/` matches the full path (`/Projects/**/*.md`); without `/` it matches the file name (`*.md`). Time values accept ISO dates and `7d` / `24h` / `30m` / `2w`; sizes accept `10MB` / `1.5GB` / `500KB`.
- Directory tree: `yunshu_tree` caps `depth` at 6 and `max_nodes` at 2000; when capped, `truncated: true` and you can narrow `path` or `depth`.
- `yunshu_read_file`: default 256 KiB, adjustable up to 4 MiB; truncated reads set `truncated: true`.
- Tool result text beyond 48000 characters is truncated with a hint to narrow the query.
- `GET /mcp` does not provide a standalone SSE stream (returns 405); legacy SSE-only MCP transport (`/sse` + message URL) is not supported.
- The stdio bridge speaks newline-delimited JSON-RPC. External MCP tests/calls use one-shot connections and do not keep child processes alive; stdio servers run with `shell:false` and a default 20 s timeout.
- `resources/subscribe`, sampling, elicitation, and resource completion are not implemented.
- Front-end parameter validation in the call panel is advisory; the server forwards submitted arguments to the upstream server as-is.

## Yunshu as an MCP client (external MCP tools)

Entry: **MCP Access** in the left sidebar → **External tools** (or **Connect external MCP server**). Full functionality is available to administrators.

### 1. Web panel

1. Open **MCP Access → Connect external MCP server**.
2. Add a server: name, transport (HTTP / stdio), URL or command and args, optional headers / env JSON, timeout, and optional allowlists for tools, resource URIs, and prompt names (comma-separated; empty = all; resource URIs support a trailing `*` prefix wildcard).
3. Saving connects and tests immediately, fetches the tool list with pagination, and shows tool/resource/prompt counts plus **Connected / Connection failed** status.
4. Click **Call tool**: the dropdown lists only allowlisted tools (disabled servers disable the button), then enter JSON arguments and run.
5. Each server supports **Edit** (prefilled form, auto-retest on save without duplicates) and **Disable / Enable**.
6. **Import mcpServers JSON** accepts Claude / Cursor-style configs (same-name servers skipped, invalid entries counted, `allowedTools` preserved); **Export config** downloads `yunshu-mcp-servers.json`, re-importable and containing raw headers/env values — treat it as a secret.
7. When resource/prompt counts are non-zero, **Resources N** and **Prompts N** buttons browse external resources (text or binary placeholder), resource templates (`uriTemplate`, name, description, MIME), and prompts (JSON arguments → messages). The prompt panel also supports selecting an argument, entering a value, and applying completion suggestions back into the arguments JSON.
8. **Recent calls N** expands the latest 20 calls with tool, ok/failed, duration, error summary, and preset chip; search by tool / preset / error summary and filter All / OK / Failed; **Clear calls** is irreversible.
9. The call panel renders parameter help from `inputSchema` (field, type, required ★/optional, description, default, enum, range, array `items`, nested object summaries) and generates a JSON template. Templates auto-apply when the user has not edited arguments for the current tool; manual edits are kept with a hint, and **Fill template** overwrites them. Local validation checks JSON object syntax, required fields, types, enums, ranges/lengths before sending; invalid calls never reach the upstream server. Results default to extracted text with a **Raw JSON** toggle and copy action.
10. The **Call presets** bar selects a saved preset (name · tool) and **Apply** switches tool, arguments JSON, and schema; **Save current…** opens an inline name field (local JSON validation; inline empty/duplicate/invalid/backend errors); **Delete** asks for confirmation and falls back to the first remaining preset. Server cards show **Presets N**. A call is tagged with the preset name only when the submitted arguments match the selected preset.
11. The external tools toolbar provides search (server name, URL, stdio command/args, cached tool names; `/` focuses the search box), five counted status chips (All / Connected / Failed / Untested / Disabled), a **Showing X / Y servers** counter, an empty state with **Clear filters**, and **Test all** (reconnects each server and summarizes OK / failed / disabled). Reopening the panel resets filters.
12. The panel follows the four design languages (brand header, sticky section jump bar, card hierarchy, visible-labeled form, inset inspect/call panels, press and reduced-motion fallbacks). On mobile it becomes a bottom sheet with a drag handle, pull-to-dismiss / spring-back, and a focus trap.

### 2. Supported external transports

- **HTTP (Streamable HTTP)**: POST JSON-RPC to the configured URL with `Accept: application/json, text/event-stream`; parses JSON and SSE response bodies; forwards `Mcp-Session-Id` and `MCP-Protocol-Version`; supports custom headers such as `Authorization`.
- **stdio**: spawns a local MCP process with `child_process.spawn(command, args, { shell:false })`, speaks newline-delimited JSON-RPC, supports `args`, `cwd`, `env`; default timeout 20 seconds; terminates the child process afterwards.

### 3. REST APIs

| Method & path | Purpose |
|---|---|
| `GET /mcp/info` | Server endpoint, protocol versions, tool descriptors, stdio hint (login required) |
| `POST /mcp` | MCP JSON-RPC Streamable HTTP endpoint (token / app password / session) |
| `DELETE /mcp` | End MCP session (204) |
| `GET /mcp-servers` | List external MCP servers (admin; each item includes `recentCalls`, `toolPresets`, `toolPresetCount`; supports `?q=` and `?status=all\|enabled\|disabled\|connected\|error\|idle`; invalid status returns 400 `MCP_FILTER_INVALID`; `q` matches name, URL, stdio command, tool names, `allowedResources`, `allowedPrompts`, `serverInfo.name`, preset names/tools) |
| `GET /mcp-servers/export` | Export all external MCP configs as re-importable `mcpServers` JSON (admin; raw headers/env included; audited `MCP_SERVERS_EXPORT`) |
| `POST /mcp-servers` | Create or update (with `id`) an external MCP server (admin; supports tool/resource/prompt allowlists) |
| `PATCH /mcp-servers/:id` | `{enabled:true\|false}` to enable/disable a server (admin) |
| `POST /mcp-servers/import` | Import `mcpServers` JSON (admin) |
| `DELETE /mcp-servers/:id` | Delete a server (admin; removes its presets too) |
| `DELETE /mcp-servers/:id/calls` | Clear recent-call history (admin; audited `MCP_CALLS_CLEAR`; 404 `MCP_SERVER_NOT_FOUND`) |
| `POST /mcp-servers/:id/test` | Initialize, test, paginate tools, and cache capabilities/resources/prompts/status (admin) |
| `GET /mcp-servers/:id/tools` | Fetch tools live (admin) |
| `GET /mcp-servers/:id/resources` / `POST /mcp-servers/:id/resources/read` | List/read external resources (admin; filtered by `allowedResources`; 403 `MCP_RESOURCE_NOT_ALLOWED`) |
| `GET /mcp-servers/:id/resource-templates` | Live `resources/templates/list` (admin) |
| `GET /mcp-servers/:id/prompts` / `POST /mcp-servers/:id/prompts/get` | List/get external prompts (admin; filtered by `allowedPrompts`; 403 `MCP_PROMPT_NOT_ALLOWED`) |
| `POST /mcp-servers/:id/completion` | `{name, argument, value}` proxies `completion/complete` for prompts (admin; subject to `allowedPrompts`) |
| `POST /mcp-servers/:id/call` | `{tool, arguments, presetId?}` calls an external tool (admin; records `recentCalls`; stores a `preset` name only when `presetId` matches the server preset and tool; arguments/results never stored) |
| `GET /mcp-servers/:id/calls` | Recent calls with optional `?q=` (tool/preset/error code/summary) and `?status=all\|ok\|failed` (admin; returns `calls`/`total`/`matched`/`query`/`status`; invalid status 400, missing server 404) |
| `GET /mcp-servers/:id/presets` | List call presets and return the server view (admin; `{ok,presets,count,server}`) |
| `POST /mcp-servers/:id/presets` | Create or update by `id` `{id?,name,tool,args}` (admin; name 1–60 chars, case-insensitive unique 409 `MCP_PRESET_NAME_TAKEN`; args JSON object ≤64 KiB else 400 `MCP_PRESET_INVALID`; tool outside `allowedTools` 403 `MCP_TOOL_NOT_ALLOWED`; 31st preset 409 `MCP_PRESET_LIMIT`; unknown update 404 `MCP_PRESET_NOT_FOUND`; audited `MCP_PRESET_SAVE`) |
| `DELETE /mcp-servers/:id/presets/:pid` | Delete a preset (admin; audited `MCP_PRESET_DELETE`; returns `{ok,deleted,presets,count,server}`; 404 `MCP_PRESET_NOT_FOUND`) |
| `GET /mcp-tools` | Aggregate allowlisted tools from enabled servers (admin; `?q=` filters tool name/description, `?server_id=` limits server; returns `unfilteredTools`/`query`/`serverId`) |
| `GET /mcp-tools/resources` / `GET /mcp-tools/prompts` | Aggregate resources/prompts from enabled servers (`?server_id=`; allowlists apply with `blocked`; `?q=` filters name/URI/description/argument names and returns `unfilteredResources`/`unfilteredPrompts`; allowlists run before search) |
| `GET /mcp-tools/resource-templates` | Aggregate resource templates from enabled servers (`?server_id=`; `?q=` filters template URI/name/description; returns `unfilteredResourceTemplates`) |

## FAQ

- **External clients cannot reach `/mcp`**: confirm `Authorization: Bearer <token>`, confirm the Account Workspace Edition is running (not Public Delivery), and ensure the reverse proxy allows POST to `/mcp` with a large body limit (up to 16 MiB write per call; 24 MiB MCP request body limit).
- **Copied HTTP config contains a placeholder token**: the page did not inject a token (`injectToken:false` or cookie session). Replace `<access token>` / `<访问令牌>` with the `token` from `config.json`.
- **External MCP test fails**: check the panel error. For HTTP, verify URL, reachability, and headers such as Authorization; for stdio, verify `command` is on the service process `PATH`, arguments and env are correct, and the child logs to stderr.
- **"Tool not in allowlist"**: clear the server allowlist or add the tool name under allowed tools and save/retest; enable a disabled server first.
- **Resource / prompt count is 0**: the external server did not declare `resources` / `prompts` capabilities during `initialize`, or the method returned an error; tools are unaffected.
- **Recent call failed even though the tool works**: the card separates failed rows and error summaries; `MCP_TOOL_NOT_ALLOWED` is an allowlist block, `MCP_SERVER_DISABLED` a disabled server, `MCP_TOOL_ERROR` an upstream `isError`, and `MCP_CALL_FAILED` a network/protocol error.
- **Resources / prompts list is empty but the server has data**: check `allowedResources` / `allowedPrompts`. Resource allowlist entries match exact URIs unless ending with `*` (prefix match). Edit the server to clear or adjust the allowlist and save/retest.
- **Resource templates are empty**: the server does not implement `resources/templates/list` (or did not declare `resources`); resources still work. `403 MCP_RESOURCE_NOT_ALLOWED` / `403 MCP_PROMPT_NOT_ALLOWED` mean a local allowlist block, not an upstream error.
- **A server or call is missing in the panel**: clear the search box and switch status chips back to All; `/` focuses the server search; reopening resets filters. Status filtering uses the cached result of the latest test (untested / connected / failed / disabled).
- **Where are Test all and Export config**: in the External tools toolbar. Test all reconnects each server and duration depends on server count and timeouts; per-server testing and export are temporarily disabled while it runs. The export contains raw headers/env values — do not share it casually.
- **Can cleared call history be recovered**: no. `DELETE /mcp-servers/:id/calls` clears `recentCalls`; server config, cached tools, and presets are unaffected.
- **Preset save fails**: check name is non-empty, ≤ 60 chars, and unique (case-insensitive); args are a valid JSON object ≤ 64 KiB; tool is within allowed tools; fewer than 30 presets exist. Errors appear inline under the save field.
- **Where are presets stored / exported**: in `data/db.json` under the server's `toolPresets` (arguments may contain secrets — protect backups). Export config only exports `mcpServers` connection settings, without presets; importing a new server brings no presets. Deleting a server removes its presets.
- **Call button does nothing / parameter validation hint**: the panel validates required fields, types, enums, ranges/lengths from `inputSchema` locally; fix the hint or use **Fill template**. Validation is front-end assistance only and does not change what the server forwards.
- **Admin or external MCP tools return 403**: app-specific passwords cover files, sharing, AI search and storage overview, but the admin console, external MCP and token management require the admin access token or an admin session.
- **Write exceeds limit**: ≤ 16 MiB per call; use the web UI or chunked REST upload for larger files.

## Self-tests

MCP self-test scripts live under `tests/` and cover the protocol handshake, file tools, external HTTP/stdio clients, allowlists and disabled servers, resources/prompts, call history and presets, import/export, search/filter, and panel interaction:

```bash
node --check server.js && node --check mcp.js && node --check mcp-client.js
python3 tests/e130-mcp-check.py
python3 tests/e130-mcp-ui-check.py
```

- These are **author-run self-tests**, not a third-party security audit or production certification. External MCP server compatibility depends on the other implementation (only Streamable HTTP and newline-delimited JSON-RPC stdio are covered).
- The full MCP UI / allowlist / preset / search / export suites are the `tests/e13*-*.py` scripts; run them like any Python script (some need Playwright Chromium).