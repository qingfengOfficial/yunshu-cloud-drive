# Yunshu Drive MCP Support (E130 + E131 + E132 + E133 + E134 + E135 + E136 + E137 enhancements)

> Applies to v2.1.0 Star Bridge source maintenance through E137. Zero new dependencies: Node.js ≥ 18 only. Implementation lives in `mcp.js` and `mcp-client.js`.

## Two directions

- **Yunshu as an MCP server**: external AI clients connect over **Streamable HTTP** (`POST /mcp`) or the **stdio bridge** (`node mcp.js --url <url> --token <token>`). Tools cover files (list/get/search/read/write/versions/move/rename/star/trash/restore/delete), shares (create/list/get/delete), local AI search/ask/summary, admin stats/users/audit, downloads, and proxying to external MCP tools, resources and prompts (33 tools total). Resources `yunshu://file/<id>`, `yunshu://folder/<id>` (E131, `root` for the root folder), resource templates, prompts `summarize_file` / `find_file` / `share_file`, and `completion/complete` (file ids by id/name prefix, `days` for `share_file`) are also exposed.
- **Yunshu as an MCP client**: administrators configure external HTTP or stdio MCP servers under **MCP Access** in the sidebar (or `/mcp-servers` APIs), test them, cache tool/resource/prompt lists, call tools, edit or enable/disable servers, set an `allowedTools` allowlist (empty = all), and import Claude/Cursor-style `mcpServers` JSON. Since E132 the panel can also browse and read external resources, browse prompts and fetch them with JSON arguments, and inspect the latest 20 tool calls (tool, ok/failed, ms, error summary; arguments and result bodies are not stored). Since E133 each external server also supports `allowedResources` (URI allowlist, empty = all, trailing `*` = prefix wildcard) and `allowedPrompts` (prompt-name allowlist, empty = all); resource/prompt lists, reads, gets, argument completion and aggregate endpoints enforce them (`403 MCP_RESOURCE_NOT_ALLOWED` / `403 MCP_PROMPT_NOT_ALLOWED`), disabled servers return `409 MCP_SERVER_DISABLED`, and resource templates (`resources/templates/list`) plus prompt argument completion (`completion/complete`) are proxied.

## HTTP MCP endpoint

- URL: `https://your-host/mcp` (local `http://127.0.0.1:8088/mcp`).
- Auth: `Authorization: Bearer <access token>`; app passwords are limited to file APIs according to their read/write scopes; same-origin login cookies work for browser-based calls with CSRF checks.
- Protocol versions: `2025-06-18`, `2025-03-26`, `2024-11-05`. Notifications return `202`; `GET /mcp` returns `405`; `DELETE /mcp` returns `204`.
- Supported methods: `initialize`, `notifications/initialized`, `ping`, `tools/list`, `tools/call`, `resources/list`, `resources/templates/list`, `resources/read`, `prompts/list`, `prompts/get`, `completion/complete`, `logging/setLevel`. `serverInfo.version` and the external client version are `2.1.0`.

```json
{
  "mcpServers": {
    "yunshu-drive": {
      "type": "http",
      "url": "http://127.0.0.1:8088/mcp",
      "headers": { "Authorization": "Bearer YOUR_TOKEN" }
    }
  }
}
```

## stdio bridge

```bash
node mcp.js --url http://127.0.0.1:8088 --token YOUR_TOKEN
# or: node mcp.js --config /path/to/config.json
```

Environment variables `YUNSHU_URL`, `YUNSHU_TOKEN`, `YUNSHU_CONFIG` are supported. stdout carries only newline-delimited JSON-RPC; logs go to stderr.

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

## External MCP client APIs (admin only)

| Method & path | Purpose |
|---|---|
| `GET /mcp/info` | Server endpoint, protocol versions, tool descriptors, stdio hint |
| `GET/POST /mcp-servers` | List or create/update external MCP servers (supports `allowedTools`; list items include `recentCalls` since E132; GET supports `?q=` and `?status=all\|enabled\|disabled\|connected\|error\|idle` since E135; since E137 `q` also matches `allowedResources`, `allowedPrompts` and `serverInfo.name`) |
| `GET /mcp-servers/export` | Export all external MCP configs as a re-importable `mcpServers` JSON (admin, E137; includes raw headers/env, audited `MCP_SERVERS_EXPORT`) |
| `PATCH /mcp-servers/:id` | `{enabled:true|false}` to enable/disable a server (E131) |
| `POST /mcp-servers/import` | Import `mcpServers` JSON |
| `DELETE /mcp-servers/:id` | Remove a server |
| `DELETE /mcp-servers/:id/calls` | Clear a server's recent-call history (admin, E137; audited `MCP_CALLS_CLEAR`, missing server 404 `MCP_SERVER_NOT_FOUND`) |
| `POST /mcp-servers/:id/test` | Initialize, test, fetch tools (paginated) and cache capabilities/resources/prompts |
| `GET /mcp-servers/:id/tools` | Fetch tools without saving |
| `GET /mcp-servers/:id/resources`, `POST /mcp-servers/:id/resources/read` | List/read external resources (E131; filtered/enforced by `allowedResources` since E133, 403 `MCP_RESOURCE_NOT_ALLOWED`) |
| `GET /mcp-servers/:id/resource-templates` | List external resource templates via `resources/templates/list` (E133) |
| `GET /mcp-servers/:id/prompts`, `POST /mcp-servers/:id/prompts/get` | List/get external prompts (E131; filtered/enforced by `allowedPrompts` since E133, 403 `MCP_PROMPT_NOT_ALLOWED`) |
| `POST /mcp-servers/:id/completion` | Proxy prompt argument completion via `completion/complete` (`{name, argument, value}`, E133, subject to `allowedPrompts`) |
| `POST /mcp-servers/:id/call` | Call `{tool, arguments}`; records `recentCalls` for ok/error/blocked/disabled attempts (E132) |
| `GET /mcp-servers/:id/calls` | Read recent calls with optional `?q=` (tool/error code/error summary) and `?status=all\|ok\|failed`; returns `calls`/`total`/`matched`/`query`/`status`; invalid status 400, missing server 404 (E135) |
| `GET /mcp-tools` | Aggregate allowlisted tools from enabled servers (optional `q`, `server_id`, returns `unfilteredTools` since E135) |
| `GET /mcp-tools/resources`, `GET /mcp-tools/prompts` | Aggregate resources/prompts from enabled servers (optional `server_id`, E131; filtered by allowlists with `blocked` counts since E133; optional `q` and `unfilteredResources`/`unfilteredPrompts` since E135) |
| `GET /mcp-tools/resource-templates` | Aggregate resource templates from enabled servers (optional `server_id`, E133; optional `q` and `unfilteredResourceTemplates` since E135) |

Calling a tool outside `allowedTools` returns `403 MCP_TOOL_NOT_ALLOWED`; calling a disabled server returns `409 MCP_SERVER_DISABLED`. External resource/prompt proxying is read-only and does not cache content into Yunshu storage. stdio servers are spawned with `shell:false` and a default 20 s timeout; HTTP servers support Streamable HTTP responses in JSON or SSE form and forward `Mcp-Session-Id` / `MCP-Protocol-Version`. External server configuration is stored in `data/db.json` under `mcpServers` and may contain secrets in headers/env — protect backups accordingly. Since E133 resource templates are cached on test (`resourceTemplates`) and viewed live via `/mcp-servers/:id/resource-templates`; prompt argument completion is proxied through `/mcp-servers/:id/completion`. Since E135 list endpoints accept read-only search/filter parameters: `/mcp-servers?q=&status=all|enabled|disabled|connected|error|idle` (invalid status -> `400 MCP_FILTER_INVALID`), `/mcp-tools?q=&server_id=` and `/mcp-tools/resources|prompts|resource-templates?q=&server_id=` (returns `unfiltered*` original counts; allowlists run before search), plus `GET /mcp-servers/:id/calls?q=&status=all|ok|failed` (`q` matches tool/error code/error summary; missing server 404). Since E136 the call panel is a front-end assistant only: it renders parameter help and a JSON template from `inputSchema`, validates JSON/required/types/enum/min-max/length locally before sending (blocked calls never reach the upstream server), extracts `content[type=text]` result lines with a Raw JSON toggle and copies the current view; no backend API, forwarding semantics or data format changes. Since E137 config export (`GET /mcp-servers/export`, re-importable via `POST /mcp-servers/import`, raw headers/env included, audited `MCP_SERVERS_EXPORT`), call-history clearing (`DELETE /mcp-servers/:id/calls`, audited `MCP_CALLS_CLEAR`, 404 `MCP_SERVER_NOT_FOUND`), wider `q` matching (`allowedResources`, `allowedPrompts`, `serverInfo.name`), panel Test all, prompt argument completion UI, nested array `items`/object schema summaries, interruptible dialog transitions, staggered cards, mobile sheet drag-to-dismiss, a focus trap and 34/36px mobile touch targets are available.

## Limits and self-tests

- `yunshu_write_file`: up to ~16 MiB per call; larger files should use the regular chunked upload API/UI.
- `yunshu_read_file`: default 256 KiB, adjustable up to 4 MiB; binary content returned as base64.
- `GET /mcp` does not offer a standalone SSE stream; legacy SSE-only MCP transport is not supported.
- Tests: `python3 tests/e130-mcp-check.py`, `python3 tests/e130-mcp-ui-check.py`, `python3 tests/e131-mcp-enhance-check.py`, `python3 tests/e131-mcp-ui-check.py`, `python3 tests/e132-mcp-browse-check.py`, `python3 tests/e132-mcp-ui-check.py`, `python3 tests/e133-mcp-allowlist-check.py`, `python3 tests/e133-mcp-ui-check.py`, `python3 tests/e134-mcp-ui-check.py`, `python3 tests/e135-mcp-search-check.py`, `python3 tests/e135-mcp-ui-check.py`, `python3 tests/e136-mcp-ui-check.py`, `python3 tests/e137-mcp-export-check.py`, `python3 tests/e137-mcp-ui-check.py` (author self-tests, not a third-party audit). See the Chinese guide `docs/MCP支持.md` for the full tool table and security notes.
- E133 allowlists: `allowedResources` entries match an exact resource URI unless they end with `*` (prefix match); `allowedPrompts` matches exact prompt names; both are normalized to unique entries (max 200) and preserved on edit/import. Resource templates are structural hints only and do not grant read access; resource completion is not proxied.
- E137 wrap-up: the export file contains raw header/env secrets and should be stored like credentials; clearing call history is irreversible; test-all, prompt completion UI, nested schema summaries, CSS transitions, mobile drag and focus trap are front-end interactions and do not change server call semantics; `window.__E130.version` is `E137`.
- E136 call assistant: front-end only (schema hints/template, local validation, extracted text/raw result views, copy). Validation is advisory and the server still forwards arguments verbatim; `window.__E130.version` is `E136`.
- E135 search/filter: read-only query parameters and one read-only endpoint only; storage format, permissions, allowlist semantics and the MCP tool set are unchanged. The panel adds a server search box (`/` shortcut), five counted status chips, no-match empty state with clear filters, and recent-call search plus All/OK/Failed filters; re-renders keep focus and scroll position; the mobile toolbar wraps without overflow.
- E134 UI only: the MCP Access panel is polished following design skills (brand header, sticky section jump bar, card hierarchy, visible-labeled form, inset inspect/call panels, press/reduced-motion fallbacks, mobile bottom sheet). No MCP API, allowlist semantics or data format changed.
- E132 call history: `recentCalls` keeps at most 20 summaries per server (tool, ok, ms, code, error, at) in `data/db.json`; call arguments and result bodies are never stored, and editing/toggling a server preserves the history.