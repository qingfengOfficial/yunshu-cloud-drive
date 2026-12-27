# 云枢网盘 MCP 支持指南（E130 + E131 + E132 + E133 + E134 + E135 + E136 + E137 + E138 增强）

> 适用版本：v2.2.0 主题工坊版（源码维护到 E145；MCP 能力自 E130 起，E131–E138 为同版本增强）。MCP（Model Context Protocol）让外部 AI 客户端读写云枢文件，也能让云枢接入外部 MCP 工具、资源与提示词。实现位于根目录 `mcp.js` 与 `mcp-client.js`，**零新增依赖**，只需要 Node.js ≥ 18。

## 一、两种方向

| 方向 | 含义 | 入口 |
|---|---|---|
| 云枢作为 **MCP 服务端** | Claude Desktop、Cursor、Cherry Studio 等外部 AI 客户端通过 MCP 调用云枢能力 | HTTP：`POST /mcp`（Streamable HTTP）；stdio：`node mcp.js` |
| 云枢作为 **MCP 客户端** | 云枢接入外部 MCP 服务器（HTTP 或 stdio 子进程），在网页「MCP 接入」面板测试/调用，也可以被服务端工具 `yunshu_call_external_tool` 代理调用 | 网页左侧「MCP 接入」；API `/mcp-servers`、`/mcp-tools` |

## 二、云枢作为 MCP 服务端

### 1. HTTP Streamable MCP（推荐）

端点：`https://你的云枢域名/mcp`（本地 `http://127.0.0.1:8088/mcp`）。

- 协议：JSON-RPC 2.0，支持 `initialize`、`notifications/initialized`、`ping`、`tools/list`、`tools/call`、`resources/list`、`resources/templates/list`、`resources/read`、`prompts/list`、`prompts/get`、`completion/complete`、`logging/setLevel`。
- 鉴权：请求头 `Authorization: Bearer <访问令牌>`（`config.json` 的 `token`）。也支持应用专用密码（仅文件 API，受其 `read`/`write` 作用域限制）和同源登录会话（Cookie 写操作需同源 `Origin`/`Referer`，防 CSRF）。
- 协议版本协商：支持 `2025-06-18`、`2025-03-26`、`2024-11-05`。
- `initialize` 响应带 `Mcp-Session-Id`；客户端可在后续请求原样回传。通知消息返回 `202`；`GET /mcp` 返回 `405`（不提供独立 SSE 推送流），`DELETE /mcp` 返回 `204`。

客户端配置示例（Claude Desktop / Cursor 等支持 `mcpServers` 的客户端）：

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

> 若客户端不支持 `headers`，请改用下面的 stdio 桥接。网页「MCP 接入」面板提供「复制 HTTP 配置」按钮，会自动填入当前地址与网页注入的访问令牌。

### 2. stdio 桥接（桌面客户端通用）

`mcp.js` 同时是一个 stdio MCP 服务端，把标准输入输出上的 JSON-RPC 转发到云枢 REST API：

```bash
node mcp.js --url http://127.0.0.1:8088 --token 你的访问令牌
# 或读取 config.json：
node mcp.js --config /path/to/config.json
```

也支持环境变量 `YUNSHU_URL`、`YUNSHU_TOKEN`、`YUNSHU_CONFIG`。未显式指定时，会尝试读取当前工作目录的 `config.json`。启动日志只写到 stderr，stdout 只输出 JSON-RPC。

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

### 3. 工具清单（33 个）

| 分类 | 工具 | 说明 |
|---|---|---|
| 文件读取 | `yunshu_list_files` | 列出文件/文件夹，可按父目录、类型、收藏、回收站过滤与分页 |
| | `yunshu_get_file` | 按 ID 或名称查看元数据 |
| | `yunshu_search_files` | 搜索文件名/路径/正文，支持 `type:` `tag:` `is:` 语法 |
| | `yunshu_read_file` | 按 ID 或名称读取内容；文本返回 UTF-8，二进制返回 base64，默认最多 256 KiB，上限 4 MiB |
| | `yunshu_file_versions` | 查看历史版本 |
| | `yunshu_restore_version` | 还原历史版本 |
| | `yunshu_storage_overview` | 查看当前空间用量、配额与项目统计 |
| 文件写入 | `yunshu_create_folder` | 新建文件夹 |
| | `yunshu_write_file` | 新建或覆盖写入文件（UTF-8/base64，单次 ≤ 16 MiB） |
| | `yunshu_move_items` | 批量移动，冲突策略 rename/skip/overwrite |
| | `yunshu_rename_item` | 重命名 |
| | `yunshu_star_items` | 批量收藏/取消收藏 |
| | `yunshu_trash_items` | 批量移入回收站 |
| | `yunshu_restore_items` | 从回收站还原 |
| | `yunshu_delete_items` | 永久删除，必须传 `confirm: true` |
| 分享 | `yunshu_create_share` | 创建/更新分享（权限、提取码、有效期、访问上限、留言开关、投递上限等） |
| | `yunshu_list_shares` | 列出当前空间的分享 |
| | `yunshu_get_share` | 查看单个分享配置、统计与最近事件 |
| | `yunshu_delete_share` | 撤销分享 |
| 本地智能查阅 | `yunshu_ai_search` / `yunshu_ai_ask` / `yunshu_ai_summary` | 复用 E72 本地 TF-IDF 检索、原文问答与摘要，不调用外部模型 |
| 管理 | `yunshu_admin_stats` / `yunshu_admin_users` / `yunshu_admin_audit` | 空间统计、用户列表、审计查询（仅管理员） |
| | `yunshu_list_downloads` | 下载/传输队列 |
| 外部 MCP | `yunshu_list_external_tools` / `yunshu_call_external_tool` | 列出/调用云枢已接入的外部 MCP 工具（仅管理员；受白名单与停用状态约束） |
| | `yunshu_list_external_resources` / `yunshu_read_external_resource` | 列出/读取外部 MCP 服务器的资源（仅管理员，受停用状态约束） |
| | `yunshu_list_external_prompts` / `yunshu_get_external_prompt` | 列出/获取外部 MCP 服务器的提示词（仅管理员，受停用状态约束） |
| 高级 | `yunshu_api_request` | 管理员逃生舱：直接调用云枢内部 REST API（JSON），覆盖未单独封装的接口；禁止访问 `/mcp`、`/auth`、`/dav` |

另有 MCP **Resources**：`yunshu://file/<id>`（列出未回收站文件，读取返回文本或 base64 blob）、`yunshu://folder/<id>`（E131：列文件夹直接子项，`root` 表示根目录），以及资源模板 `resources/templates/list`。**Prompts**：`summarize_file`、`find_file`、`share_file`；E131 补全 `completion/complete`（文件 id 可按 id/文件名前缀补全，`share_file.days` 给出 1/3/7/30）。

### 4. 权限与安全边界

| 调用身份 | 可做的事 |
|---|---|
| 管理员访问令牌（`token`）或管理员登录会话 | 全部工具（文件、分享、AI、管理、外部 MCP） |
| 应用专用密码（`ys_...`） | 通过 `/mcp` 调用文件 API 相关工具；管理/分享/外部 MCP 工具会收到上游 403；只读作用域不能写入 |
| 普通成员 / 只读成员会话 | 可以调用读取工具；写工具由原有角色权限拒绝（`viewer` 只读） |
| 未登录 | `401 unauthorized` |

其他安全约定：

- `/mcp` 工具执行全部通过内部 loopback 调用现有 REST API（携带调用者原始令牌或 Cookie，并自动构造同源 `Origin` 以通过会话 CSRF 校验），因此**复用现有配额、回收站、隔离文件、审批、版本与审计规则**，不绕过业务校验。
- 隔离文件、回收站中的项目由既有 API 拦截，MCP 不提供绕过入口。
- 管理外部 MCP 服务器（`/mcp-servers`、`/mcp-tools` 及资源/提示词接口）仅管理员可用；stdio 配置可以启动本机命令，请只配置可信服务器。
- E131：每台外部服务器可配置 `allowedTools` 白名单（空数组=全部）；`/mcp-tools`、`/mcp-tools/resources`、`/mcp-tools/prompts` 只聚合启用中的服务器；调用不在白名单内的工具返回 `403 MCP_TOOL_NOT_ALLOWED`，停用服务器调用返回 `409 MCP_SERVER_DISABLED`。
- 外部 MCP 配置保存在 `data/db.json` 的 `mcpServers` 字段（按账户归属存储），HTTP 请求头与 stdio 环境变量可能包含令牌，请注意备份文件权限（默认 `0600`）。
- E132：每次外部工具调用（成功、工具返回 `isError`、上游异常、白名单拦截、停用拦截）都会在该服务器记录的 `recentCalls` 中保留最近 20 条摘要（时间、工具名、是否成功、耗时 ms、错误码/错误摘要）；**不保存调用参数与结果正文**，编辑/停用服务器不会清空记录。
- E133：每台外部服务器增加 `allowedResources`（资源 URI 白名单，留空=全部；条目以 `*` 结尾时按前缀匹配，例如 `yunshu://file/*`）与 `allowedPrompts`（提示词名称白名单，留空=全部）。资源列表/读取、提示词列表/获取/参数补全、聚合接口都会应用白名单；被拦截的读取返回 `403 MCP_RESOURCE_NOT_ALLOWED`，提示词获取/补全返回 `403 MCP_PROMPT_NOT_ALLOWED`；停用服务器访问资源/模板/提示词/补全接口统一返回 `409 MCP_SERVER_DISABLED`。
- 公共投递版不开放 MCP 端点与面板。

### 5. 限制与说明

- 单次 `yunshu_write_file` 上限约 16 MiB；更大的文件请使用网页或 REST 分片上传。
- `yunshu_read_file` 默认读取前 256 KiB，可通过 `max_bytes` 调至 4 MiB；超出会标记 `truncated: true`。
- HTTP 端点不提供独立 SSE 推送流（`GET /mcp` 返回 405），但接受并返回标准 JSON-RPC；只支持 Streamable HTTP（旧版 SSE 传输的 `/sse` + message URL 模式不支持）。
- stdout MCP 桥接按行 JSON-RPC 通信；每次外部 MCP 测试/调用使用一次性连接，不常驻子进程。
- E131 资源/提示词代理仅转发列出与读取，不把外部资源缓存进云枢数据库；`resources/subscribe`、sampling、elicitation 等扩展未实现。
- E132 外部资源/提示词默认从实时接口读取（`GET /mcp-servers/:id/resources|prompts`），读取内容只在网页临时展示，不写入数据库；最近调用历史仅保存摘要且上限 20 条。
- E133 外部资源模板通过 `resources/templates/list` 读取，仅作为结构提示，不展开模板读取任意资源；提示词参数补全通过 `completion/complete` 代理（`ref/prompt` + 单个 `argument`），不代理资源补全；白名单只匹配名称/URI 字符串，不做内容级检查。
- E138：每台外部 MCP 服务器新增命名调用预设 `toolPresets`（最多 30 个，参数 ≤64 KiB，名称不区分大小写唯一，工具须通过 `allowedTools`），通过 `GET/POST /mcp-servers/:id/presets` 与 `DELETE /mcp-servers/:id/presets/:pid` 管理并写审计；`POST /mcp-servers/:id/call` 支持可选 `presetId`，命中时只在 `recentCalls` 记录 `preset` 名称（仍不保存参数/结果正文）；导出配置不携带预设（保持对 Claude/Cursor 兼容）；`window.__E130.version` 为 `E138`，已重新打包并推送 GitHub、更新 `v2.1.0` Release 资产。
- E137：新增 `GET /mcp-servers/export`（导出可被 `POST /mcp-servers/import` 直接回导的 `mcpServers` JSON，含 headers/env 原值，请按敏感文件保管）与 `DELETE /mcp-servers/:id/calls`（清空最近调用，不可恢复）；`/mcp-servers?q=` 新增匹配 `allowedResources`/`allowedPrompts`/`serverInfo.name`；网页面板新增导出配置、测试全部、清空调用、提示词参数补全与嵌套 Schema 摘要，并完成弹层可打断过渡、卡片错峰、状态色条、移动端下拉手势与焦点陷阱；`window.__E130.version` 为 `E137`。
- E136 为「调用工具」面板增加前端调用辅助：按 `inputSchema` 展示参数说明并生成参数模板、调用前本地校验（必填/类型/枚举/范围/长度，不通过不发请求）、结果文本内容/原始 JSON 切换与复制；不改变任何后端接口、调用语义或数据格式；`window.__E130.version` 为 `E136`。
- E135 为管理 API 增加只读检索/筛选参数：`GET /mcp-servers?q=&status=`、`GET /mcp-tools?q=&server_id=`、`/mcp-tools/resources|prompts|resource-templates?q=&server_id=` 与新增 `GET /mcp-servers/:id/calls?q=&status=all|ok|failed`；非法 `status` 返回 `400 MCP_FILTER_INVALID`；筛选不改变任何写接口、权限或白名单语义；`window.__E130.version` 为 `E135`。
- E134 仅增强「MCP 接入」面板的视觉与交互（品牌头、粘性分区跳转、卡片层级、可见标签表单、内嵌检查/调用面板、按压与 reduced-motion 降级、移动端底部弹层），不改变任何 MCP 接口、白名单语义或数据格式。

## 三、云枢作为 MCP 客户端（接入外部 MCP 工具）

入口：登录后左侧导航 **「MCP 接入」**（E130，E131/E132/E133/E135/E136/E137/E138 功能增强，E134/E137/E138 UI 设计增强）。管理员可见完整功能。

### 1. 网页面板

1. 打开「MCP 接入」→「接入外部 MCP 工具」。
2. 添加服务器：填写名称、传输方式（HTTP / stdio）、URL 或启动命令与参数、可选请求头/环境变量 JSON、超时，以及可选的「允许调用的工具」「允许读取的资源 URI」「允许获取的提示词名称」白名单（逗号分隔，留空=全部；资源 URI 支持 `*` 结尾前缀通配，E133）。
3. 保存后自动连接并测试，分页拉取工具列表，并展示工具/资源/提示词计数（E131）；状态显示「连接正常 / 连接失败」。
4. 点击「调用工具」，下拉只列出白名单允许的工具（服务器停用时按钮不可用），填写 JSON 参数并执行。
5. 每台服务器支持「编辑」（回填表单、保存后自动重测，不产生重复项）与「停用/启用」（E131）。
6. 也可以通过「导入 mcpServers JSON」粘贴 Claude/Cursor 风格配置批量导入（同名跳过、非法条目计数，保留 `allowedTools`）。
7. E132：服务器卡片在资源/提示词计数非零时显示「资源 N」「提示词 N」按钮，点击即可浏览外部资源并「读取」内容（展示文本或二进制占位），或浏览外部提示词、填写 JSON 参数「获取提示词」并查看返回消息；有调用记录时显示「最近调用 N」，可展开查看最近 20 次工具调用的工具名、成功/失败、耗时与错误摘要。
8. E133：资源浏览面板同时展示外部服务器声明的「资源模板」（`uriTemplate`、名称、说明、MIME）；服务器卡片附加显示「资源白名单 N」「提示词白名单 N」；表单支持编辑回填资源/提示词白名单，保存重测后列表过滤结果同步更新。
9. E134：弹窗顶部新增粘性分区跳转条（「云枢服务端 / 外部工具」计数、已连接/已停用概览，随滚动联动），服务器卡片按「头像 + 名称/状态 + 统计胶囊 + 操作分组」组织，表单每个输入框带可见标签并分组权限白名单，资源/提示词/调用历史/工具调用面板为内嵌卡片；移动端为带拖拽把手的底部弹层。面板正文支持内部滚动（长表单不再被裁剪），「添加服务器」会自动滚动到表单并聚焦名称输入框。
10. E135：外部工具区顶部新增检索工具栏——搜索服务器名、URL、stdio 命令/参数与缓存工具名；5 个带计数的状态胶囊（全部/已连接/连接失败/未测试/已停用）可单独筛选；右侧显示「显示 X / 共 Y 个服务器」；无匹配时显示空态与「清除筛选」；按 `/` 可快速聚焦搜索框，重新打开面板会重置筛选。最近调用面板新增工具名/错误摘要搜索与「全部/成功/失败」筛选，并提供空态清除。
11. E136：调用工具面板读取工具 `inputSchema` 展示参数说明（字段、类型、必填 ★/可选、描述、默认值、枚举、范围）并生成 JSON 参数模板；打开面板或切换工具时未手动改过参数会自动套用新模板，手动改过会保留并提示，可点「填入模板」覆盖。执行前本地校验 JSON 对象语法、必填、类型、枚举与范围/长度，不通过时显示 `role=alert` 错误且不请求外部服务器。调用结果默认展示提取的文本内容，可切换「原始 JSON」并复制当前视图；无文本结果仅显示原始 JSON。
12. E137：工具区工具栏新增「导出配置」（下载 `yunshu-mcp-servers.json`，可再导入）与「测试全部」（逐台测试并汇总成功/失败/已停用）；最近调用面板新增「清空调用」；提示词面板新增「补全」（选参数、填当前值、点建议回填参数 JSON）；Schema 面板补充数组 `items` 类型与嵌套对象字段摘要；移动端底部弹层可按住头部下拉跟手关闭/回弹，弹层关闭中不挡背景点击，重开取消旧关闭定时器，Tab 焦点在弹层内循环。
13. E138：调用面板顶部新增「调用预设」条——下拉选择已保存预设（名称 · 工具）后「应用」可切换工具、参数 JSON 与 Schema；「保存当前…」展开内联名称输入框（本地校验 JSON 对象，空名/非法 JSON/同名/后端错误内联显示）；「删除」二次确认后移除并回退选中剩余首项；服务卡片显示「预设 N」。调用时仅当当前参数与所选预设参数一致才在最近调用记录标注预设名，最近调用表显示预设小标签，服务器/调用搜索可匹配预设名。

### 2. 支持的外部传输

- **HTTP（Streamable HTTP）**：向配置 URL POST JSON-RPC，`Accept: application/json, text/event-stream`；兼容 JSON 与 SSE 两种响应体；回传 `Mcp-Session-Id` 与 `MCP-Protocol-Version`；可配置 `Authorization` 等请求头。
- **stdio**：使用 `child_process.spawn(command, args, { shell:false })` 启动本地 MCP 进程，按行 JSON-RPC 通信，可配置 `args`、`cwd`、`env`；默认 20 秒超时，结束后自动终止子进程。

### 3. REST API

| 方法与路径 | 说明 |
|---|---|
| `GET /mcp/info` | 服务端端点信息、协议版本、工具清单与 stdio 提示（需登录） |
| `POST /mcp` | MCP JSON-RPC Streamable HTTP 端点（需令牌/应用密码/会话） |
| `DELETE /mcp` | 结束会话（返回 204） |
| `GET /mcp-servers` | 列出已配置的外部 MCP 服务器（管理员；E132 起每项包含 `recentCalls` 最近调用摘要；E135 支持 `?q=` 搜索与 `?status=all\|enabled\|disabled\|connected\|error\|idle` 筛选，非法 status 返回 400 `MCP_FILTER_INVALID`；E137 `q` 还匹配 `allowedResources`/`allowedPrompts`/`serverInfo.name`；E138 `q` 还匹配预设名称/工具名，每项包含 `toolPresets` 与 `toolPresetCount`） |
| `GET /mcp-servers/export` | 导出全部外部 MCP 服务器配置为可直接回导的 `mcpServers` JSON（管理员，E137；含 headers/env 原值，审计 `MCP_SERVERS_EXPORT`） |
| `POST /mcp-servers` | 新增或更新（带 `id`）外部 MCP 服务器（管理员；支持 `allowedTools` 白名单） |
| `PATCH /mcp-servers/:id` | `{enabled:true|false}` 停用/启用外部 MCP 服务器（管理员，E131） |
| `POST /mcp-servers/import` | 导入 `mcpServers` 风格 JSON（管理员） |
| `DELETE /mcp-servers/:id` | 删除外部 MCP 服务器（管理员） |
| `DELETE /mcp-servers/:id/calls` | 清空该服务器最近调用历史（管理员，E137；审计 `MCP_CALLS_CLEAR`，缺失服务器 404 `MCP_SERVER_NOT_FOUND`） |
| `POST /mcp-servers/:id/test` | 初始化并测试连接、分页拉取工具列表，并缓存 capabilities/resources/prompts 与状态（管理员） |
| `GET /mcp-servers/:id/tools` | 实时拉取工具列表（管理员） |
| `GET /mcp-servers/:id/resources` / `POST /mcp-servers/:id/resources/read` | 列出/读取外部 MCP 资源（管理员，E131；E133 按 `allowedResources` 过滤，读取未授权返回 403 `MCP_RESOURCE_NOT_ALLOWED`） |
| `GET /mcp-servers/:id/resource-templates` | 实时列出外部 MCP 资源模板 `resources/templates/list`（管理员，E133） |
| `GET /mcp-servers/:id/prompts` / `POST /mcp-servers/:id/prompts/get` | 列出/获取外部 MCP 提示词（管理员，E131；E133 按 `allowedPrompts` 过滤，获取未授权返回 403 `MCP_PROMPT_NOT_ALLOWED`） |
| `POST /mcp-servers/:id/completion` | `{name, argument, value}` 代理提示词参数补全 `completion/complete`（管理员，E133；受 `allowedPrompts` 约束） |
| `POST /mcp-servers/:id/call` | `{tool, arguments, presetId?}` 调用外部工具（管理员；E132 记录 `recentCalls`，成功/失败/拦截均记录；E138 当可选 `presetId` 命中该服务器预设且工具名一致时，在记录中写入 `preset` 名称，仍不保存参数/结果正文） |
| `GET /mcp-servers/:id/calls` | 读取最近调用并可选筛选：`?q=` 匹配工具名/预设名/错误码/错误摘要，`?status=all\|ok\|failed`（管理员，E135；E138 起 `q` 也匹配 `preset`；返回 `calls`/`total`/`matched`/`query`/`status`，非法 status 400，缺失服务器 404） |
| `GET /mcp-servers/:id/presets` | 列出该服务器的调用预设并返回服务器视图（管理员，E138；`{ok,presets,count,server}`） |
| `POST /mcp-servers/:id/presets` | 新建或按 `id` 更新调用预设 `{id?,name,tool,args}`（管理员，E138；名称 1–60 字符、不区分大小写唯一 409 `MCP_PRESET_NAME_TAKEN`；`args` 须 JSON 对象且 ≤64 KiB，非法 400 `MCP_PRESET_INVALID`；工具不在 `allowedTools` 403 `MCP_TOOL_NOT_ALLOWED`；超过 30 个 409 `MCP_PRESET_LIMIT`；更新不存在 404 `MCP_PRESET_NOT_FOUND`；审计 `MCP_PRESET_SAVE`） |
| `DELETE /mcp-servers/:id/presets/:pid` | 删除调用预设（管理员，E138；审计 `MCP_PRESET_DELETE`，返回 `{ok,deleted,presets,count,server}`，不存在 404 `MCP_PRESET_NOT_FOUND`） |
| `GET /mcp-tools` | 聚合所有启用服务器中白名单允许的工具清单（管理员；E135 支持 `?q=` 按工具名/描述过滤与 `?server_id=` 限定服务器，返回 `unfilteredTools`/`query`/`serverId`） |
| `GET /mcp-tools/resources` / `GET /mcp-tools/prompts` | 聚合所有启用服务器的资源/提示词（可用 `?server_id=` 过滤，管理员，E131；E133 应用资源/提示词白名单并返回 `blocked`；E135 支持 `?q=` 按名称/URI/描述/参数名过滤并返回 `unfilteredResources`/`unfilteredPrompts`，白名单先于检索） |
| `GET /mcp-tools/resource-templates` | 聚合所有启用服务器的资源模板（可用 `?server_id=` 过滤，管理员，E133；E135 支持 `?q=` 按模板 URI/名称/描述过滤并返回 `unfilteredResourceTemplates`） |

## 四、常见问题

- **外部客户端连不上 `/mcp`**：确认使用 `Authorization: Bearer <token>`；确认账户空间版已启动且不是公共投递版；反向代理需允许 `/mcp` 的 POST 与较大的请求体（单次写入最多约 16 MiB，服务端 MCP 请求体上限 24 MiB）。
- **复制 HTTP 配置里令牌是占位符**：页面没有注入访问令牌（如 `injectToken:false` 或会话 Cookie 登录），请手动把 `<访问令牌>` 替换为 `config.json` 的 `token`。
- **外部 MCP 测试失败**：先看面板上的错误信息；HTTP 检查 URL、网络可达性与请求头（如 Authorization）；stdio 检查 `command` 是否在服务进程 PATH 中、参数与环境变量是否正确、子进程是否输出日志到 stderr。
- **工具调用提示「工具未在允许列表中」**：编辑该服务器清空白名单，或把工具名加入「允许调用的工具」后保存重测；停用状态需先启用。
- **资源/提示词计数为 0**：外部服务器 `initialize` 时未声明 `resources`/`prompts` 能力，或对应方法返回错误；工具不受影响。
- **最近调用里出现失败但工具本身正常**：卡片会区分「失败」行与错误摘要；`MCP_TOOL_NOT_ALLOWED` 表示白名单拦截，`MCP_SERVER_DISABLED` 表示服务器已停用，`MCP_TOOL_ERROR` 表示外部工具返回了 `isError`，`MCP_CALL_FAILED` 表示网络/协议错误。
- **资源/提示词列表为空但服务器有数据**：检查 `allowedResources` / `allowedPrompts` 是否过于严格；资源白名单精确匹配 URI，只有以 `*` 结尾才按前缀匹配，可编辑服务器清空或调整白名单后保存重测。
- **资源模板为空**：外部服务器未实现 `resources/templates/list`（或未声明 `resources` 能力）时模板列表为空，不影响资源本身；资源读取返回 `403 MCP_RESOURCE_NOT_ALLOWED` / 提示词返回 `403 MCP_PROMPT_NOT_ALLOWED` 时表示被本地白名单拦截，而非上游错误。
- **面板里找不到某台服务器或某条调用**：确认搜索框已清空、状态胶囊切回「全部」；`/` 可快速聚焦服务器搜索框；重新打开面板也会重置筛选。状态筛选按本地缓存的最近测试结果划分（未测试/已连接/连接失败/已停用）。
- **测试全部/导出配置在哪**：位于「外部工具」区工具栏。测试全部会逐台重新连接，耗时取决于服务器数量与超时；执行期间单台测试与导出按钮暂时禁用。导出文件包含请求头/环境变量原值，请勿随意分享。
- **调用历史清空后能否恢复**：不能，`DELETE /mcp-servers/:id/calls` 直接清空该服务器 `recentCalls`；服务器配置、工具缓存与调用预设不受影响。
- **调用预设保存失败**：检查名称是否为空/超过 60 字符/与已有预设同名（不区分大小写）、参数是否为合法 JSON 对象且不超过 64 KiB、工具是否在「允许调用的工具」白名单内、该服务器预设是否已达 30 个上限；错误会内联显示在保存框下方。
- **调用预设会保存/导出到哪里**：预设保存在 `data/db.json` 对应服务器记录的 `toolPresets` 中（参数可能含令牌/路径等敏感值，请保护备份）；E137「导出配置」只导出 `mcpServers` 连接配置，不含预设，导入新服务器也不会带入预设。删除服务器会一并移除其预设。
- **调用按钮没有反应并出现参数校验提示**：E136 会在本地先按工具的 `inputSchema` 校验必填、类型、枚举与范围/长度，请按提示修正；「填入模板」可以恢复由 Schema 生成的示例。校验仅在前端辅助，不会改变服务端转发给外部 MCP 的参数。
- **管理工具调用返回 403**：使用了应用专用密码或普通成员会话；改用管理员访问令牌或管理员会话。
- **写入超限**：单次写入 ≤ 16 MiB；大文件使用网页/REST 分片上传。

## 五、自测

- `node --check server.js && node --check mcp.js && node --check mcp-client.js`
- `python3 tests/e130-mcp-check.py`：覆盖 HTTP MCP 协议、文件读写/移动/分享/回收站、管理员与逃生舱边界、会话 CSRF 与只读令牌、stdio 桥接、外部 HTTP/stdio MCP 客户端、鉴权错误。
- `python3 tests/e130-mcp-ui-check.py`：Playwright 验证导航入口、弹窗渲染与复制、添加/测试/调用/导入/删除外部 MCP、390×844 移动端布局与 0 控制台报错。
- `python3 tests/e131-mcp-enhance-check.py`（E131）：5/5 组，覆盖版本 2.2.0/33 工具、资源模板/folder/completion、分页工具与注解、外部资源/提示词读取与聚合、MCP 代理工具、白名单/停用/编辑、viewer 403。
- `python3 tests/e131-mcp-ui-check.py`（E131）：Playwright 5/5 组，覆盖白名单与能力计数、编辑回填/改名不重复、停用/启用、调用下拉过滤与移动端布局。
- `python3 tests/e132-mcp-browse-check.py`（E132）：4/4 组，覆盖资源/提示词实时列表与读取、调用历史（成功/工具错误/白名单拦截/停用拦截、编辑保留、20 条上限且最新在前）。
- `python3 tests/e132-mcp-ui-check.py`（E132）：Playwright 6/6 组，覆盖卡片「最近调用」、浏览资源并读取、提示词带 JSON 参数获取、调用历史面板、390×844 移动端与 0 控制台报错。
- `python3 tests/e133-mcp-allowlist-check.py`（E133）：5/5 组，覆盖资源模板缓存、资源/提示词白名单过滤与 403、提示词参数补全、聚合 blocked、编辑/导入规范化、停用 409。
- `python3 tests/e133-mcp-ui-check.py`（E133）：Playwright 6/6 组，覆盖资源/提示词白名单表单与计数、资源模板展示、过滤后的浏览/读取/获取、编辑回填切换、390×844 与 0 console/page error。
- `python3 tests/e134-mcp-ui-check.py`（E134）：Playwright 8/8 组，覆盖设计 Token（按压、hover 媒体查询、reduced-motion、focus-visible、无 transition:all）、品牌头与粘性分区跳转/键盘顺序、可见标签表单与卡片统计、检查面板、调用与最近调用、reduced-motion 上下文、390×844 移动端、0 console/page error；截图输出到 `.tasks/e134-mcp/`。
- `python3 tests/e135-mcp-search-check.py`（E135）：6/6 组，覆盖服务器 `q`/`status` 筛选与非法 status 400、聚合工具/资源/提示词/模板 `q` 过滤与 `unfiltered*` 计数、白名单先于检索不泄露、最近调用 `q`/`status` 与 404/400、错误令牌 401。
- `python3 tests/e135-mcp-ui-check.py`（E135）：Playwright 7/7 组，覆盖工具栏/5 个计数胶囊/role=status、实时搜索与焦点保留、状态互斥与空态清除、`/` 快捷键与重开重置、最近调用筛选/搜索、390×844 移动端无溢出、0 console/page error；截图输出到 `.tasks/e135-mcp/`。
- `python3 tests/e138-mcp-presets-check.py`（E138）：6/6 组，覆盖权限与校验（401/403/404、非法名/args、白名单外工具 403）、CRUD（规范化/同名 409/按 id 更新保留 createdAt）、停用/编辑保留与写盘持久化、导出不含预设与再导入为空、服务器/调用历史 `q` 搜索预设、`presetId` 写入历史 `preset` 标签、删除/重复删除/缺服务器 404 与 30 个上限。
- `python3 tests/e138-mcp-ui-check.py`（E138）：Playwright 9/9 组，覆盖样式/脚本 token、卡片预设计数与首开预设条、保存当前（自动聚焦/空名/非法 JSON/保存成功/同名内联错误/取消）、应用预设与 Schema/参数切换、调用历史预设 chip/搜索、手动改参数不再标注、白名单拦截、删除确认与回退、390×844 移动端触控与保存框单列、reduced-motion、0 console/page error；截图输出到 `.tasks/e138-mcp/`。
- `python3 tests/e137-mcp-export-check.py`（E137）：5/5 组，覆盖扩展搜索字段（工具名/资源 URI/提示词名）、清空调用（清空/再次为 0/404/401）、导出结构与 401、改名再导入完整还原与重复导入跳过。
- `python3 tests/e137-mcp-ui-check.py`（E137）：Playwright 14/14 组，覆盖弹层状态类/错峰/重开取消旧定时器、焦点陷阱、表单草稿与滚动保持、提示词补全、嵌套 Schema 与大结果全文、清空调用、测试全部汇总、导出下载、重开重置、reduced-motion、390×844 移动端与拖拽回弹/关闭、0 console/page error；截图输出到 `.tasks/e137-mcp/`。
- `python3 tests/e136-mcp-ui-check.py`（E136）：Playwright 8/8 组，覆盖 Schema 字段/必填/描述/枚举/默认、自动模板与填入模板、JSON 语法/必填/类型/枚举/最大值拦截且不请求上游、合法调用文本视图、复制文本/原始 JSON 与切回、切换工具保留手动参数/无 Schema 回退/isError 失败、390×844 移动端无溢出与 34px 触控高度、0 console/page error；截图输出到 `.tasks/e136-mcp/`。
- 以上均为**项目自测**，不是第三方安全审计或生产认证；外部 MCP 服务器的兼容性取决于对方实现（仅覆盖 Streamable HTTP 与按行 JSON-RPC 的 stdio）。