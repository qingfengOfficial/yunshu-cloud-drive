# 云枢网盘 MCP 支持指南

> 适用版本：v2.4.0 演示版。MCP（模型上下文协议）让外部 AI 客户端读写云枢文件，也能让云枢接入外部 MCP 工具、资源与提示词。实现位于根目录 `mcp.js` 与 `mcp-client.js`，**零新增依赖**，只需要 Node.js ≥ 18。想让 AI Agent 按步骤接入并开始操作文件，请同时阅读 [Agent 操作配置指南](Agent操作配置指南.md)。

## 一、两种方向

| 方向 | 含义 | 入口 |
|---|---|---|
| 云枢作为 **MCP 服务端** | Claude Desktop、Cursor、Cherry Studio、Cline 等外部 AI 客户端通过 MCP 调用云枢能力 | HTTP：`POST /mcp`（Streamable HTTP）；stdio：`node mcp.js` |
| 云枢作为 **MCP 客户端** | 云枢接入外部 MCP 服务器（HTTP 或 stdio 子进程），在网页「MCP 接入」面板测试与调用，也可以通过服务端工具 `yunshu_call_external_tool` 代理调用 | 网页左侧「MCP 接入」；API `/mcp-servers`、`/mcp-tools` |

**版本边界**：MCP 仅账户空间版开放。公共投递版不开放 `/mcp`、`/mcp/info`、`/mcp-servers`、`/mcp-tools` 与网页 MCP 面板。

## 二、使用前检查

1. 服务地址：本地默认 `http://127.0.0.1:8088`，公网使用你的 HTTPS 域名（例如 `https://drive.example.com`）。
2. 访问令牌：`config.json` 中的 `token`（管理员总令牌，可调用全部工具），或在「设置 → 传输与互联 → 管理应用密码与传输」创建的应用专用密码 `ys_...`（覆盖文件、分享、AI 检索与存储概览工具，按 `read` / `write` 作用域受限，明文只显示一次）。
3. 基础连通性：

```bash
curl -s http://127.0.0.1:8088/health | python3 -m json.tool
curl -s -H "Authorization: Bearer <访问令牌>" http://127.0.0.1:8088/mcp/info | python3 -m json.tool
```

4. 网页面板：登录后打开左侧 **「MCP 接入」**，在「云枢服务端」区可复制 HTTP 配置或 stdio 配置。若 `injectToken:false` 或使用纯 Cookie 登录，复制结果里的令牌是占位符 `<访问令牌>`，需要手动替换为 `config.json` 的 `token`。
5. 反向代理：确认 `/mcp` 的 POST 请求可到达源站、请求体上限不低于 24 MiB、代理超时足够长，并且不要缓存或改写 `Authorization` 请求头。完整代理配置见 [配置指南](配置指南.md) 与 [部署指南](部署指南.md)。

## 三、云枢作为 MCP 服务端

### 1. 流式 HTTP 接入（推荐）

端点：`https://你的云枢域名/mcp`（本地 `http://127.0.0.1:8088/mcp`）。

- 协议：JSON-RPC 2.0，支持 `initialize`、`notifications/initialized`、`ping`、`tools/list`、`tools/call`、`resources/list`、`resources/templates/list`、`resources/read`、`prompts/list`、`prompts/get`、`completion/complete`、`logging/setLevel`。
- 鉴权：请求头 `Authorization: Bearer <访问令牌>`（`Bearer` 大小写不敏感、容忍多余空格）；也接受 `X-API-Key: <访问令牌>`、`X-Yunshu-Token: <访问令牌>` 或裸令牌 `Authorization: <访问令牌>`。**只支持填一个地址的 AI 客户端**可直接使用带令牌的直连地址 `https://你的云枢域名/mcp?token=<访问令牌>`（`POST` 同样有效，也接受 `?key=<访问令牌>`）；在网盘「MCP 接入」面板登录管理员账号后点击「复制直连地址（含令牌）」即可一键生成，无需手工拼接。也支持应用专用密码（覆盖文件、分享、AI 检索与存储概览工具，受其 `read` / `write` 作用域限制；管理后台、外部 MCP 与令牌管理仍需管理员令牌/会话）和同源登录会话（Cookie 写操作需同源 `Origin` / `Referer` 校验，防 CSRF）。
- URL 令牌会把令牌带入地址栏、代理或客户端日志；请只在 HTTPS 或可信内网使用，优先给只读/文件类用途创建受作用域限制的应用专用密码，泄露后立即在「应用密码」中撤销。`/mcp` 未认证时返回 `401` 并附带兼容鉴权方式提示；未认证 `/mcp` 使用独立限流桶，同一来源上限放宽到 600 次/分钟，且不会消耗登录/WebDAV 的失败额度（其它接口仍为 8 次/分钟）。
- 协议版本协商：支持 `2025-06-18`、`2025-03-26`、`2024-11-05`；未指定或不在列表内时回退到 `2025-06-18`。
- 请求格式：`POST /mcp`，推荐 `Content-Type: application/json`（缺失或 `text/plain` 也按 JSON 解析，不再返回 415），`Accept: application/json, text/event-stream`；若客户端只声明 `Accept: text/event-stream`，服务端会返回 `text/event-stream` 响应（`event: message` + `data: <JSON-RPC 结果>`）；同时声明 JSON 时仍返回 JSON。单次请求体上限 24 MiB。
- `initialize` 响应会带 `Mcp-Session-Id`，客户端可在后续请求原样回传；通知消息返回 `202`；`GET /mcp` 返回 `405`（不提供独立长连接 SSE 推送流；单次 POST 的 SSE 响应见上），`DELETE /mcp` 返回 `204`。

最小连通性验证（列出工具）：

```bash
# 方式一：请求头
curl -s http://127.0.0.1:8088/mcp \
  -H "Authorization: Bearer <访问令牌>" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}'

# 方式二：直连地址带令牌（适合只能填一个 URL 的 AI 客户端）
curl -s "http://127.0.0.1:8088/mcp?token=<访问令牌>" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}'
```

客户端配置示例（支持 HTTP 与自定义请求头的 `mcpServers` 客户端）：

```json
{
  "mcpServers": {
    "yunshu-drive": {
      "type": "http",
      "url": "http://127.0.0.1:8088/mcp",
      "headers": {
        "Authorization": "Bearer 你的访问令牌"
      }
    }
  }
}
```

> 若客户端支持 URL，只接受一个地址、不能设置请求头，可直接填 `http://127.0.0.1:8088/mcp?token=你的访问令牌`（或从面板复制直连地址）。若客户端不支持 `headers` 或只支持 stdio，请使用下面的 stdio 桥接。不同客户端的字段名可能略有差异（例如 `url`、`type`、`serverUrl` 等），以客户端当前版本文档为准。

### 2. stdio 桥接（桌面客户端通用）

`mcp.js` 同时是一个 stdio MCP 服务端，把标准输入输出上的按行 JSON-RPC 转发到云枢 REST API：

```bash
node mcp.js --url http://127.0.0.1:8088 --token 你的访问令牌
# 或读取 config.json（适用于 mcp.js 与本机服务同机部署）：
node mcp.js --config /path/to/config.json
```

也支持环境变量 `YUNSHU_URL`、`YUNSHU_TOKEN`、`YUNSHU_CONFIG`。未显式指定 URL 且未传 `--config` 时，会尝试读取当前工作目录的 `config.json`，并默认连接 `http://127.0.0.1:8787`；未提供令牌时进程以状态码 2 退出。启动日志只写到 stderr，stdout 只输出 JSON-RPC。

桌面客户端配置示例：

```json
{
  "mcpServers": {
    "yunshu-drive": {
      "command": "node",
      "args": ["/绝对路径/yunshu/mcp.js", "--url", "http://127.0.0.1:8088", "--token", "你的访问令牌"]
    }
  }
}
```

- `command` 建议填 Node 的绝对路径（GUI 客户端的 `PATH` 往往不含 nvm / Homebrew 的 Node）。
- 更安全的做法是通过客户端的环境变量配置传入 `YUNSHU_TOKEN`，把令牌放在命令参数之外；共享机器上避免把令牌暴露在进程列表里。
- 云枢部署在 NAS、Docker 或远端服务器时，客户端所在机器没有 `mcp.js` / Node 时，优先使用远程 HTTP 端点。

### 3. 工具清单（34 个）

找文件和管文件不必只靠字符串搜索或猜 ID：所有路径都以根目录 `/` 为基准（例如 `/项目/设计/方案.md`），带空格或中文的目录名同样适用。推荐流程是先用 `yunshu_list_files` 传 `path` 浏览目录，或用 `yunshu_tree` 一次看清层级结构；不确定位置时再用 `yunshu_search_files` 按目录范围、类型、扩展名、标签、通配符、修改时间、大小等结构化条件筛选。写入、建目录、移动、重命名、批量操作与创建分享都支持 `path` / `paths` / `parent_path`，不需要先记住文件 ID。

| 分类 | 工具 | 说明 |
|---|---|---|
| 文件读取与发现 | `yunshu_list_files` | 按 `path`（如 `/`、`/项目/设计`）或 `folder_id` 浏览直接子项；返回 `folder`、`path`、`breadcrumbs`、每项完整 `path`、`childCount` 与分页 `hasMore`；支持 `kind` / `ext` / `name_contains` / 收藏 / 回收站 / 时间 / 大小过滤、`recursive` 递归（附 `relative_path`）与排序 |
| | `yunshu_get_file` | 按 ID、`path` 或名称查看详情，返回完整路径、面包屑、父目录、文件夹子项计数与预览；同名项目返回 `candidates` 供消歧，不猜测 |
| | `yunshu_search_files` | 搜索文件名、路径与已索引正文，支持 `type:` `tag:` `is:` `size:` 语法；也可按目录范围（`path` / `folder_id`）、`kind` / `ext` / `tag` / `glob` / 名称 / 路径 / 收藏 / 共享 / 修改时间 / 大小过滤并排序，`query` 可留空（如找“最近 7 天修改的图片”） |
| | `yunshu_tree` | 查看目录树（文件夹优先），支持 `path`、`depth`（1–6，默认 3）、`max_nodes`、`include_files`，可按 `kind` / `ext` / `name_contains` / 收藏过滤文件（文件夹始终保留用于导航） |
| | `yunshu_read_file` | 按 ID、`path` 或名称读取内容；文本返回 UTF-8，二进制返回 base64，默认最多 256 KiB，上限 4 MiB |
| | `yunshu_file_versions` | 按 ID 或 `path` 查看历史版本 |
| | `yunshu_restore_version` | 按 ID 或 `path` 还原历史版本 |
| | `yunshu_storage_overview` | 查看当前空间用量、配额、宿主磁盘真实可用空间与项目统计 |
| 文件写入与管理 | `yunshu_create_folder` | 新建文件夹：支持 `name` + `parent`（默认 `root`）、`name` + `parent_path`，或直接传新目录的完整 `path`；`create_parents: true` 时自动补齐缺失的上级目录 |
| | `yunshu_write_file` | 写入文件（UTF-8 / base64，单次 ≤ 16 MiB）：可按 `id` 覆盖、按完整 `path` 新建/覆盖（可配 `create_parents`），或 `name` + `parent` / `parent_path` 新建（同目录同名自动覆盖，同名文件夹会报冲突） |
| | `yunshu_move_items` | 按 `ids` 或 `paths` 批量移动（1–200 项）到 `parent`（ID）或 `parent_path`（目录路径），冲突策略 `rename` / `skip` / `overwrite` |
| | `yunshu_rename_item` | 按 `id`、`path` 或名称重命名（重名时必须用 `id` / `path`） |
| | `yunshu_star_items` | 按 `ids` 或 `paths` 批量收藏 / 取消收藏 |
| | `yunshu_trash_items` | 按 `ids` 或 `paths` 批量移入回收站（可还原） |
| | `yunshu_restore_items` | 按 `ids` 或 `paths` 从回收站还原 |
| | `yunshu_delete_items` | 按 `ids` 或 `paths` 永久删除，必须传 `confirm: true`；工具会先移入回收站再永久删除并检查失败项 |
| 分享 | `yunshu_create_share` | 按 `ids` 或 `paths` 创建/更新分享（权限 `view`/`download`/`edit`/`drop`、提取码、有效期、访问上限、留言开关、投递上限等） |
| | `yunshu_list_shares` | 列出当前空间的分享 |
| | `yunshu_get_share` | 查看单个分享配置、统计与最近事件 |
| | `yunshu_delete_share` | 撤销分享 |
| 本地智能查阅 | `yunshu_ai_search` / `yunshu_ai_ask` / `yunshu_ai_summary` | 复用云枢本地 TF-IDF 检索、原文抽取式问答与摘要，不调用外部模型 |
| 管理 | `yunshu_admin_stats` / `yunshu_admin_users` / `yunshu_admin_audit` | 空间统计、用户列表、审计查询（仅管理员） |
| | `yunshu_list_downloads` | 下载 / 传输队列 |
| 外部 MCP | `yunshu_list_external_tools` / `yunshu_call_external_tool` | 列出 / 调用云枢已接入的外部 MCP 工具（仅管理员；受白名单与停用状态约束） |
| | `yunshu_list_external_resources` / `yunshu_read_external_resource` | 列出 / 读取外部 MCP 服务器的资源（仅管理员，受停用状态约束） |
| | `yunshu_list_external_prompts` / `yunshu_get_external_prompt` | 列出 / 获取外部 MCP 服务器的提示词（仅管理员，受停用状态约束） |
| 高级 | `yunshu_api_request` | 管理员逃生舱：直接调用云枢内部 REST API（JSON），覆盖未单独封装的接口；禁止访问 `/mcp`、`/auth`、`/dav` |

所有工具带 MCP 注解（`readOnlyHint` / `destructiveHint` / `openWorldHint`），`tools/list` 支持分页。

### 4. 资源、提示词与参数补全

- **资源**：`yunshu://file/<id>`（列出未回收站文件，读取返回文本或 base64 blob）、`yunshu://folder/<id>`（列出文件夹直接子项，`root` 表示根目录）。
- **资源模板**：通过 `resources/templates/list` 返回文件与文件夹 URI 模板，供客户端提示可读取的资源形态。
- **提示词**：`summarize_file`（参数 `id`）、`find_file`（参数 `query`）、`share_file`（参数 `id`、`days`）。
- **参数补全**：`completion/complete` 支持文件 `id`（按 id / 文件名前缀补全）与 `share_file.days`（给出 1 / 3 / 7 / 30）。

### 5. 权限与安全边界

| 调用身份 | 可做的事 |
|---|---|
| 管理员访问令牌（`config.json` 的 `token`）或管理员登录会话 | 全部工具（文件、分享、AI、管理、外部 MCP） |
| 应用专用密码（`ys_...`） | 文件、分享、AI 检索与问答、存储概览工具可用；管理工具、外部 MCP 工具与令牌管理仍返回上游 403；只读作用域不能写入或创建分享 |
| 普通成员 / 只读成员会话 | 可以调用读取工具；写工具由原有角色权限拒绝（`viewer` 只读） |
| 未登录 | `401 unauthorized` |

其他安全约定：

- `/mcp` 工具执行全部通过内部 loopback 调用现有 REST API（携带调用者原始令牌或 Cookie，并自动构造同源 `Origin` 以通过会话 CSRF 校验），因此**复用现有配额、回收站、隔离文件、审批、版本与审计规则**，不绕过业务校验。
- 隔离文件、回收站中的项目由既有 API 拦截，MCP 不提供绕过入口。
- 管理外部 MCP 服务器（`/mcp-servers`、`/mcp-tools` 及资源 / 提示词接口）仅管理员可用；stdio 配置可以启动本机命令，请只配置可信服务器。
- 外部服务器可配置工具白名单 `allowedTools`（空数组 = 全部）、资源 URI 白名单 `allowedResources`（留空 = 全部；条目以 `*` 结尾按前缀匹配）与提示词名称白名单 `allowedPrompts`（留空 = 全部）。白名单同时作用于列表、读取、调用与聚合接口：工具被拦截返回 `403 MCP_TOOL_NOT_ALLOWED`，资源返回 `403 MCP_RESOURCE_NOT_ALLOWED`，提示词返回 `403 MCP_PROMPT_NOT_ALLOWED`；停用服务器统一返回 `409 MCP_SERVER_DISABLED`。
- 外部 MCP 配置保存在 `data/db.json` 的 `mcpServers` 字段（按账户归属存储），HTTP 请求头、stdio 环境变量与调用预设参数可能包含令牌，请注意备份文件权限（默认 `0600`）。
- 每次外部工具调用（成功、工具返回 `isError`、上游异常、白名单拦截、停用拦截）都会在该服务器 `recentCalls` 中保留最近 20 条摘要（时间、工具名、是否成功、耗时 ms、错误码/错误摘要，以及命中时的预设名称）；**不保存调用参数与结果正文**，编辑 / 停用服务器不会清空记录。
- 每台外部服务器可保存最多 30 个命名调用预设 `toolPresets`（名称不区分大小写唯一，参数须为 JSON 对象且 ≤ 64 KiB，工具须通过 `allowedTools`）；导出配置 `mcpServers` 不包含预设，删除服务器会一并进行移除。
- 外部资源 / 提示词从实时接口读取，读取内容只在网页临时展示，不写入数据库；资源模板仅作结构提示，不展开模板读取任意资源；参数补全只代理提示词参数（`ref/prompt` + 单个 `argument`），不代理资源补全。
- 公共投递版不开放 MCP 端点与面板。

### 6. 限制与说明

- 存储容量口径：`yunshu_storage_overview` 返回 `overview.used`（当前空间已用）、`overview.quota`（管理员配置的账户配额）与 `overview.disk`（数据目录所在文件系统实时读取的 `totalBytes` / `usedBytes` / `freeBytes`）。回答容量、剩余空间时以本次调用返回值为准；不要假定固定容量，也不要把文档示例值（如 2TB）当成真实容量。`quota` 决定上传上限，`disk` 反映宿主机真实余量。
- 路径规则：`/`、`root`、`~` 都表示根目录；路径按 `/` 分段精确匹配，若大小写不敏感匹配到唯一项也会命中，同一路径出现多个同名目录时返回 `409` 与候选；文件名/目录名中的 `/` 由服务端禁止。
- 类型筛选：`kind: "doc"` 是文档组，包含 `doc` / `pdf` / `sheet` / `slide` 以及在云枢中按 `code` 归类的 `md` / `txt`；`kind: "file"` 表示所有非文件夹；`kind: "other"` 为文档、图片、视频、音频之外的文件。
- 结构化搜索：`yunshu_search_files` 带 `query` 时先调用云枢搜索接口并最多扫描前 1000 条命中再做本地范围/条件过滤，返回 `scanned` / `scan_total` / `scan_truncated` 说明是否截断；不带 `query` 时直接对当前空间全量元数据过滤。`glob` 含 `/` 时匹配完整路径（如 `/项目/**/*.md`），不含 `/` 时匹配文件名（如 `*.md`）；时间参数支持 ISO 日期与 `7d` / `24h` / `30m` / `2w`；大小参数支持 `10MB` / `1.5GB` / `500KB`。
- 目录树：`yunshu_tree` 的 `depth` 最大 6、`max_nodes` 最大 2000；超出时 `truncated: true`，可缩小 `path` 或 `depth` 分段查看。
- `yunshu_write_file` 单次上限约 16 MiB；更大的文件请使用网页或 REST 分片上传。
- `yunshu_read_file` 默认读取前 256 KiB，可通过 `max_bytes` 调至 4 MiB；超出会标记 `truncated: true`。
- 单次工具结果文本超过 48000 字符会截断并提示缩小查询范围。
- HTTP 端点不提供独立 SSE 推送流（`GET /mcp` 返回 405），但接受并返回标准 JSON-RPC；只支持 Streamable HTTP（旧版 SSE 传输的 `/sse` + message URL 模式不支持）。
- stdout MCP 桥接按行 JSON-RPC 通信；外部 MCP 测试 / 调用每次使用一次性连接，不常驻子进程；stdio 服务器默认 20 秒超时并以 `shell:false` 启动。
- `resources/subscribe`、sampling、elicitation 等扩展未实现；不提供资源补全。
- 网页面板只提供检索、导出、测试、清空调用与调用辅助等管理能力，前端参数校验只做本地提示，转发给外部服务器的参数仍以实际提交内容为准。

## 四、云枢作为 MCP 客户端（接入外部 MCP 工具）

入口：登录后左侧导航 **「MCP 接入」**，切换到「外部工具」区或使用「接入外部 MCP 工具」。管理员可见完整功能。

### 1. 网页面板

1. 打开「MCP 接入」→「接入外部 MCP 工具」。
2. 添加服务器：填写名称、传输方式（HTTP / stdio）、URL 或启动命令与参数、可选请求头 / 环境变量 JSON、超时，以及可选的「允许调用的工具」「允许读取的资源 URI」「允许获取的提示词名称」白名单（逗号分隔，留空 = 全部；资源 URI 支持 `*` 结尾前缀通配）。
3. 保存后自动连接并测试，分页拉取工具列表，并展示工具 / 资源 / 提示词计数；状态显示「连接正常 / 连接失败」。
4. 点击「调用工具」，下拉只列出白名单允许的工具（服务器停用时按钮不可用），填写 JSON 参数并执行。
5. 每台服务器支持「编辑」（回填表单，保存后自动重测，不产生重复项）与「停用 / 启用」。
6. 支持「导入 mcpServers JSON」粘贴 Claude / Cursor 风格配置批量导入（同名跳过、非法条目计数，保留 `allowedTools`）；「导出配置」下载 `yunshu-mcp-servers.json`（可直接再导入，包含请求头 / 环境变量原值，请按敏感文件保管）。
7. 资源 / 提示词计数非零时显示「资源 N」「提示词 N」按钮：可浏览外部资源并读取内容（展示文本或二进制占位）、查看服务器声明的资源模板（`uriTemplate`、名称、说明、MIME）、浏览外部提示词并填写 JSON 参数获取消息；提示词面板还可选择参数、填写当前值并点击补全建议回填参数 JSON。
8. 有调用记录时显示「最近调用 N」，可展开查看最近 20 次工具调用的工具名、成功/失败、耗时、错误摘要与预设小标签；支持按工具名 / 预设名 / 错误摘要搜索与「全部 / 成功 / 失败」筛选，也可清空调用历史（不可恢复）。
9. 调用工具面板根据工具 `inputSchema` 展示参数说明（字段、类型、必填 ★/可选、描述、默认值、枚举、范围、数组 `items` 与嵌套对象摘要）并生成 JSON 参数模板；打开面板或切换工具时，未手动改过参数会自动套用新模板，手动改过会保留并提示，可点「填入模板」覆盖。执行前在本地校验 JSON 对象语法、必填、类型、枚举与范围 / 长度，不通过时显示提示且不请求外部服务器；调用结果默认展示提取的文本内容，可切换「原始 JSON」并复制当前视图。
10. 调用面板顶部提供「调用预设」条：下拉选择已保存预设（名称 · 工具）后「应用」可切换工具、参数 JSON 与 Schema；「保存当前…」展开内联名称输入框（本地校验 JSON 对象，空名 / 非法 JSON / 同名 / 后端错误内联显示）；「删除」二次确认后移除并回退选中剩余首项；服务器卡片显示「预设 N」。调用时仅当当前参数与所选预设参数一致才在最近调用记录标注预设名。
11. 外部工具区提供检索工具栏：搜索服务器名、URL、stdio 命令 / 参数与缓存工具名（`/` 快速聚焦搜索框）；5 个带计数的状态胶囊（全部 / 已连接 / 连接失败 / 未测试 / 已停用）可单独筛选；右侧显示「显示 X / 共 Y 个服务器」；无匹配时显示空态与「清除筛选」，重新打开面板会重置筛选。支持「测试全部」逐台重新连接并汇总成功 / 失败 / 已停用。
12. 面板采用与四套设计语言一致的外观：品牌头、粘性分区跳转、卡片层级、可见标签表单、内嵌检查 / 调用面板、按压与 reduced-motion 降级；移动端为带拖拽把手的底部弹层，支持下拉跟手关闭 / 回弹与焦点陷阱。

### 2. 支持的外部传输

- **HTTP（Streamable HTTP）**：向配置 URL POST JSON-RPC，`Accept: application/json, text/event-stream`；兼容 JSON 与 SSE 两种响应体；回传 `Mcp-Session-Id` 与 `MCP-Protocol-Version`；可配置 `Authorization` 等请求头。
- **stdio**：使用 `child_process.spawn(command, args, { shell:false })` 启动本地 MCP 进程，按行 JSON-RPC 通信，可配置 `args`、`cwd`、`env`；默认 20 秒超时，结束后自动终止子进程。

### 3. 接口（REST API）

| 方法与路径 | 说明 |
|---|---|
| `GET /mcp/info` | 服务端端点信息、协议版本、工具清单与 stdio 提示（需登录） |
| `POST /mcp` | MCP JSON-RPC Streamable HTTP 端点（需令牌 / 应用密码 / 会话） |
| `DELETE /mcp` | 结束会话（返回 204） |
| `GET /mcp-servers` | 列出已配置的外部 MCP 服务器（管理员；每项包含 `recentCalls` 最近调用摘要、`toolPresets` 与 `toolPresetCount`；支持 `?q=` 搜索与 `?status=all\|enabled\|disabled\|connected\|error\|idle` 筛选，非法 status 返回 400 `MCP_FILTER_INVALID`；`q` 匹配名称、URL、stdio 命令、工具名、`allowedResources`、`allowedPrompts`、`serverInfo.name` 与预设名称 / 工具名） |
| `GET /mcp-servers/export` | 导出全部外部 MCP 服务器配置为可直接回导的 `mcpServers` JSON（管理员；含 headers/env 原值，审计 `MCP_SERVERS_EXPORT`） |
| `POST /mcp-servers` | 新增或更新（带 `id`）外部 MCP 服务器（管理员；支持工具 / 资源 / 提示词白名单） |
| `PATCH /mcp-servers/:id` | `{enabled:true|false}` 停用 / 启用外部 MCP 服务器（管理员） |
| `POST /mcp-servers/import` | 导入 `mcpServers` 风格 JSON（管理员） |
| `DELETE /mcp-servers/:id` | 删除外部 MCP 服务器（管理员；同时移除其预设） |
| `DELETE /mcp-servers/:id/calls` | 清空该服务器最近调用历史（管理员；审计 `MCP_CALLS_CLEAR`，缺失服务器 404 `MCP_SERVER_NOT_FOUND`） |
| `POST /mcp-servers/:id/test` | 初始化并测试连接、分页拉取工具列表，并缓存 capabilities / resources / prompts 与状态（管理员） |
| `GET /mcp-servers/:id/tools` | 实时拉取工具列表（管理员） |
| `GET /mcp-servers/:id/resources` / `POST /mcp-servers/:id/resources/read` | 列出 / 读取外部 MCP 资源（管理员；按 `allowedResources` 过滤，读取未授权返回 403 `MCP_RESOURCE_NOT_ALLOWED`） |
| `GET /mcp-servers/:id/resource-templates` | 实时列出外部 MCP 资源模板 `resources/templates/list`（管理员） |
| `GET /mcp-servers/:id/prompts` / `POST /mcp-servers/:id/prompts/get` | 列出 / 获取外部 MCP 提示词（管理员；按 `allowedPrompts` 过滤，获取未授权返回 403 `MCP_PROMPT_NOT_ALLOWED`） |
| `POST /mcp-servers/:id/completion` | `{name, argument, value}` 代理提示词参数补全 `completion/complete`（管理员；受 `allowedPrompts` 约束） |
| `POST /mcp-servers/:id/call` | `{tool, arguments, presetId?}` 调用外部工具（管理员；记录 `recentCalls`，成功 / 失败 / 拦截均记录；当 `presetId` 命中该服务器预设且工具名一致时，在记录中写入 `preset` 名称，仍不保存参数 / 结果正文） |
| `GET /mcp-servers/:id/calls` | 读取最近调用并可选筛选：`?q=` 匹配工具名 / 预设名 / 错误码 / 错误摘要，`?status=all\|ok\|failed`（管理员；返回 `calls`/`total`/`matched`/`query`/`status`，非法 status 400，缺失服务器 404） |
| `GET /mcp-servers/:id/presets` | 列出该服务器的调用预设并返回服务器视图（管理员；`{ok,presets,count,server}`） |
| `POST /mcp-servers/:id/presets` | 新建或按 `id` 更新调用预设 `{id?,name,tool,args}`（管理员；名称 1–60 字符、不区分大小写唯一 409 `MCP_PRESET_NAME_TAKEN`；`args` 须 JSON 对象且 ≤64 KiB，非法 400 `MCP_PRESET_INVALID`；工具不在 `allowedTools` 403 `MCP_TOOL_NOT_ALLOWED`；超过 30 个 409 `MCP_PRESET_LIMIT`；更新不存在 404 `MCP_PRESET_NOT_FOUND`；审计 `MCP_PRESET_SAVE`） |
| `DELETE /mcp-servers/:id/presets/:pid` | 删除调用预设（管理员；审计 `MCP_PRESET_DELETE`，返回 `{ok,deleted,presets,count,server}`，不存在 404 `MCP_PRESET_NOT_FOUND`） |
| `GET /mcp-tools` | 聚合所有启用服务器中白名单允许的工具清单（管理员；支持 `?q=` 按工具名 / 描述过滤与 `?server_id=` 限定服务器，返回 `unfilteredTools`/`query`/`serverId`） |
| `GET /mcp-tools/resources` / `GET /mcp-tools/prompts` | 聚合所有启用服务器的资源 / 提示词（可用 `?server_id=` 过滤；应用资源 / 提示词白名单并返回 `blocked`；支持 `?q=` 按名称 / URI / 描述 / 参数名过滤并返回 `unfilteredResources` / `unfilteredPrompts`，白名单先于检索） |
| `GET /mcp-tools/resource-templates` | 聚合所有启用服务器的资源模板（可用 `?server_id=` 过滤；支持 `?q=` 按模板 URI / 名称 / 描述过滤并返回 `unfilteredResourceTemplates`） |

## 五、常见问题

- **外部客户端连不上 `/mcp`**：确认使用 `Authorization: Bearer <token>`；确认账户空间版已启动且不是公共投递版；反向代理需允许 `/mcp` 的 POST 与较大的请求体（单次写入最多约 16 MiB，服务端 MCP 请求体上限 24 MiB）。
- **复制 HTTP 配置里令牌是占位符**：页面没有注入访问令牌（如 `injectToken:false` 或会话 Cookie 登录），请手动把 `<访问令牌>` 替换为 `config.json` 的 `token`。
- **外部 MCP 测试失败**：先看面板上的错误信息；HTTP 检查 URL、网络可达性与请求头（如 Authorization）；stdio 检查 `command` 是否在服务进程 PATH 中、参数与环境变量是否正确、子进程是否输出日志到 stderr。
- **工具调用提示「工具未在允许列表中」**：编辑该服务器清空白名单，或把工具名加入「允许调用的工具」后保存重测；停用状态需先启用。
- **资源 / 提示词计数为 0**：外部服务器 `initialize` 时未声明 `resources` / `prompts` 能力，或对应方法返回错误；工具不受影响。
- **最近调用里出现失败但工具本身正常**：卡片会区分「失败」行与错误摘要；`MCP_TOOL_NOT_ALLOWED` 表示白名单拦截，`MCP_SERVER_DISABLED` 表示服务器已停用，`MCP_TOOL_ERROR` 表示外部工具返回了 `isError`，`MCP_CALL_FAILED` 表示网络 / 协议错误。
- **资源 / 提示词列表为空但服务器有数据**：检查 `allowedResources` / `allowedPrompts` 是否过于严格；资源白名单精确匹配 URI，只有以 `*` 结尾才按前缀匹配，可编辑服务器清空或调整白名单后保存重测。
- **资源模板为空**：外部服务器未实现 `resources/templates/list`（或未声明 `resources` 能力）时模板列表为空，不影响资源本身；资源读取返回 `403 MCP_RESOURCE_NOT_ALLOWED` / 提示词返回 `403 MCP_PROMPT_NOT_ALLOWED` 时表示被本地白名单拦截，而非上游错误。
- **面板里找不到某台服务器或某条调用**：确认搜索框已清空、状态胶囊切回「全部」；`/` 可快速聚焦服务器搜索框；重新打开面板也会重置筛选。状态筛选按本地缓存的最近测试结果划分（未测试 / 已连接 / 连接失败 / 已停用）。
- **测试全部 / 导出配置在哪**：位于「外部工具」区工具栏。测试全部会逐台重新连接，耗时取决于服务器数量与超时；执行期间单台测试与导出按钮暂时禁用。导出文件包含请求头 / 环境变量原值，请勿随意分享。
- **调用历史清空后能否恢复**：不能，`DELETE /mcp-servers/:id/calls` 直接清空该服务器 `recentCalls`；服务器配置、工具缓存与调用预设不受影响。
- **调用预设保存失败**：检查名称是否为空 / 超过 60 字符 / 与已有预设同名（不区分大小写）、参数是否为合法 JSON 对象且不超过 64 KiB、工具是否在「允许调用的工具」白名单内、该服务器预设是否已达 30 个上限；错误会内联显示在保存框下方。
- **调用预设会保存 / 导出到哪里**：预设保存在 `data/db.json` 对应服务器记录的 `toolPresets` 中（参数可能含令牌 / 路径等敏感值，请保护备份）；「导出配置」只导出 `mcpServers` 连接配置，不含预设，导入新服务器也不会带入预设。删除服务器会一并移除其预设。
- **调用按钮没有反应并出现参数校验提示**：面板会在本地先按工具的 `inputSchema` 校验必填、类型、枚举与范围 / 长度，请按提示修正；「填入模板」可以恢复由 Schema 生成的示例。校验仅在前端辅助，不会改变服务端转发给外部 MCP 的参数。
- **管理 / 外部 MCP 工具调用返回 403**：应用专用密码可覆盖文件、分享、AI 检索与存储概览，但管理后台、外部 MCP 与令牌管理只允许管理员访问令牌或管理员会话。
- **写入超限**：单次写入 ≤ 16 MiB；大文件使用网页 / REST 分片上传。

## 六、自测

MCP 相关的项目自测脚本位于 `tests/`，覆盖协议握手与工具读写、外部 HTTP/stdio 客户端、白名单与停用、资源 / 提示词、调用历史与预设、导入导出、检索筛选与面板交互：

```bash
node --check server.js && node --check mcp.js && node --check mcp-client.js
python3 tests/e130-mcp-check.py
python3 tests/e130-mcp-ui-check.py
python3 tests/mcp-url-token-check.py
python3 tests/mcp-relax-check.py
```

- 以上均为**项目自测**，不是第三方安全审计或生产认证；外部 MCP 服务器的兼容性取决于对方实现（仅覆盖 Streamable HTTP 与按行 JSON-RPC 的 stdio）。
- 完整的 MCP UI / 白名单 / 预设 / 检索 / 导出回归脚本保存在 `tests/e13*-*.py`，运行方式与普通 Python 脚本相同（部分需要 Playwright Chromium）。