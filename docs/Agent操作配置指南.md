# 云枢网盘 · Agent 操作配置指南

> 适用版本：v2.5.0 编排版（Node.js ≥ 18，零新增依赖）。本指南说明如何把外部 AI Agent 接到云枢网盘（MCP 服务端），以及如何通过云枢接入外部 MCP 服务器并安全操作。协议细节、完整工具清单与接口说明见 [MCP 支持指南](MCP支持.md)。

## 一、接入方式怎么选

| 场景 | 推荐方式 | 说明 |
|---|---|---|
| Agent 在另一台机器 / 手机 / 云端，或客户端支持 Streamable HTTP | **HTTP 端点** `POST /mcp` | 推荐。无需在客户端机器安装 Node 或复制 `mcp.js`，适合远程云枢、NAS、Docker 部署 |
| 客户端只支持 stdio，或 Agent 与云枢在同一台机器 | **stdio 桥接** `node mcp.js` | 由客户端拉起本地进程，再转发到云枢 REST API |
| 想让 Agent 使用其他 MCP 工具（搜索、数据库、外部 API） | 云枢 **MCP 接入 → 外部工具** | 先在网页面板配置外部服务器与白名单，再由管理员通过 `yunshu_list_external_tools` / `yunshu_call_external_tool` 调用 |
| 只做文档问答 / 检索，不希望 Agent 写入 | 应用专用密码（仅 `read` 作用域） | 最小权限；写操作会被拒绝 |

> 不要把管理员总令牌拼进 URL、发到公开页面、写进仓库或截图；不要在公共投递版寻找 MCP（公共投递版不开放 MCP）。

## 二、配置前准备

### 1. 服务地址

| 部署方式 | 地址示例 |
|---|---|
| 本机账户空间版（默认） | `http://127.0.0.1:8088` |
| 局域网 / NAS | `http://192.168.x.x:8088` 或 `http://nas.local:8088` |
| 公网 HTTPS 反向代理 | `https://drive.example.com` |

- 客户端运行在**另一台设备**时，配置里不能写 `127.0.0.1`（它指向客户端自己），要写云枢所在机器可达的 IP 或域名。
- 反向代理需要放行 `/mcp` 的 POST、请求体上限至少 24 MiB，并设置足够长的读取超时；WebSocket 不是必需。
- 若客户端是浏览器内运行的网页应用且直连跨域地址，可能还需要在 `config.json` 配置 `origin` 允许该来源；桌面客户端与 CLI Agent 一般在后台直连，不受浏览器 CORS 限制。

### 2. 选择访问令牌

| 令牌类型 | 怎么获取 | 能做什么 |
|---|---|---|
| 管理员访问令牌 | `config.json` 的 `token`（首次启动自动生成；也可在启动日志查看） | 全部 34 个工具：文件、分享、AI、管理、外部 MCP |
| 应用专用密码 `ys_...` | 登录网页 → 打开设置面板 → 点「管理应用密码与传输」→「应用密码与传输」→「创建应用专用密码」→ 按需勾选 **API 只读** 或 **API 读写（含只读）**（不需要 WebDAV 时不要勾 WebDAV） | 文件、分享、AI 检索与问答、存储概览工具；按 `read` / `write` 作用域限制；管理后台、外部 MCP 与令牌管理会返回上游 403 |

要点：

- **应用专用密码明文只在创建时显示一次**，请立即复制到密码管理器或客户端凭据配置；页面只保存 SHA-256 哈希。
- 不再使用时立即在同一个面板撤销，撤销后旧密钥立即失效。
- 所有令牌都是账户级凭据，不要用登录密码代替；不要把令牌发给不可信的 Agent 或第三方提示词平台。
- 需要 Agent 只读检索时，创建只勾选「API 只读」的应用密码（可读文件、分享列表、存储概览，也可调用 AI 搜索/问答）；需要写文件或创建分享时再勾选「API 读写（含只读）」。管理员工具（用户管理、审计、外部 MCP 等）只能使用管理员访问令牌。

### 3. 验证云枢可达

```bash
curl -s http://127.0.0.1:8088/health | python3 -m json.tool
curl -s -H "Authorization: Bearer <访问令牌>" http://127.0.0.1:8088/mcp/info | python3 -m json.tool
```

`/mcp/info` 正常时会返回 `endpoint: "/mcp"`、`toolCount: 34` 与工具描述；若返回 401，先检查令牌；若连接失败，先确认服务与端口。

### 4. 客户端运行环境

- **Node.js**：stdio 方式需要 Node.js ≥ 18。用 `node -v` 确认版本，用 `which node`（macOS / Linux / Git Bash）或 `where node`（Windows PowerShell / CMD）取得绝对路径。
- **`mcp.js` 路径**：stdio 方式需要云枢源码目录中的 `mcp.js`（例如 `/opt/yunshu/mcp.js`）。客户端在远端时，优先改用 HTTP 端点，不必把源码复制过去。
- **JSON 配置**：所有客户端配置都是 JSON，注意不要有多余逗号、不要使用单引号；Windows 路径中的反斜杠要写成 `\\`。
- **改完配置后重启客户端**（或按客户端提示 Reload MCP Servers），然后确认工具列表里出现 `yunshu_*` 工具。

## 三、复制即用的接入模板

### 模板 A：HTTP（推荐）

```json
{
  "mcpServers": {
    "yunshu-drive": {
      "type": "http",
      "url": "https://drive.example.com/mcp",
      "headers": {
        "Authorization": "Bearer 你的访问令牌"
      }
    }
  }
}
```

- 本地调试把 `url` 换成 `http://127.0.0.1:8088/mcp`。
- 不同客户端对 HTTP 字段的命名可能不同（常见为 `type: "http"` + `url` + `headers`，部分版本使用 `serverUrl` 或 UI 表单）；如果客户端不支持 `headers`，请改用模板 C 的直连地址或模板 B 的 stdio 桥接。
- 网页「MCP 接入 → 云枢服务端 → 复制 HTTP 配置 / 复制直连地址（含令牌）」会在管理员登录状态下自动填入令牌（含账号模式，无需手工去找 `config.json`）。若 `injectToken:false`（不向页面注入令牌）或令牌为空，请从「应用密码」创建并复制；账号模式下登录管理员后，面板会通过 `/mcp/info` 获取令牌并自动填入，直连地址也支持手动拼接 `?token=你的访问令牌`。

### 模板 C：单地址直连（只接受一个 URL 的 AI 客户端）

适用于只能填写 MCP 地址、不能自定义请求头的 AI 客户端/网页对话框：

```text
https://drive.example.com/mcp?token=你的访问令牌
```

- 登录管理员账号后，在网盘「MCP 接入 → 云枢服务端」点击「复制直连地址（含令牌）」即可直接得到这一整条地址，粘贴给 AI 即可使用。
- 本地调试：`http://127.0.0.1:8088/mcp?token=你的访问令牌`。
- 令牌会出现在 URL 中，可能被浏览器历史、代理或客户端日志记录：请只在 HTTPS 或可信内网使用；只读/文件类场景优先使用受 `read`/`write` 作用域限制的应用专用密码，泄露后立即在「应用密码」撤销。
- 带令牌的 URL 支持 `POST /mcp`（`?key=` 也可）；直接打开链接看到 `405` 属正常（该端点只接受 POST，说明地址与令牌已被识别）。

### 模板 B：stdio（通过环境变量传令牌）

```json
{
  "mcpServers": {
    "yunshu-drive": {
      "command": "/usr/local/bin/node",
      "args": ["/opt/yunshu/mcp.js"],
      "env": {
        "YUNSHU_URL": "http://127.0.0.1:8088",
        "YUNSHU_TOKEN": "你的访问令牌"
      }
    }
  }
}
```

等价写法（把参数写在 `args` 里，便于排查）：

```json
{
  "mcpServers": {
    "yunshu-drive": {
      "command": "node",
      "args": [
        "/opt/yunshu/mcp.js",
        "--url", "http://127.0.0.1:8088",
        "--token", "你的访问令牌"
      ]
    }
  }
}
```

- `command` 推荐使用 Node 绝对路径：macOS 常见 `/opt/homebrew/bin/node` 或 `~/.nvm/versions/node/v22.x.x/bin/node`，Linux 常见 `/usr/bin/node` 或 `/usr/local/bin/node`；Windows 使用 `C:\\Program Files\\nodejs\\node.exe`（JSON 中写双反斜杠）。
- `mcp.js` 也支持 `--config /path/to/config.json`（仅当云枢服务在同一台机器且客户端有权限读取该文件时）；支持环境变量 `YUNSHU_URL`、`YUNSHU_TOKEN`、`YUNSHU_CONFIG`。
- 推荐用 `env` 传令牌，避免进程列表暴露；stderr 只输出启动日志，stdout 只输出 JSON-RPC 协议内容。
- 如果客户端不支持在 `mcpServers` 项里设置 `env`，可使用 `args` 写法，或查看客户端文档的对应字段。

## 四、常见客户端配置位置

> 客户端菜单名称与配置路径会随版本变化，以下为常见入口；最可靠的方式是用客户端的「Edit Config / 打开配置文件」按钮定位实际文件。保存后重启或刷新 MCP 连接。

| 客户端 | 常见入口 | 推荐模板 | 备注 |
|---|---|---|---|
| Claude Desktop | Settings → Developer → Edit Config，打开 `claude_desktop_config.json`（macOS `~/Library/Application Support/Claude/`，Windows `%APPDATA%\Claude\`） | 先试模板 A；版本不识别 HTTP 时用模板 B | 在顶层 `mcpServers` 中加入 `yunshu-drive`，重启应用；以 Edit Config 打开的实际路径为准 |
| Cursor | Settings → MCP / Tools & MCP → Add new MCP server；或编辑 `~/.cursor/mcp.json`、项目 `.cursor/mcp.json` | 支持远程 HTTP 的版本用模板 A，否则模板 B | 字段名随版本略有差异；配置后确认 MCP 面板显示工具列表 |
| Cline / Roo Code（VS Code） | 扩展侧栏 MCP Servers → Configure MCP Servers | 粘贴模板 A 或模板 B | 粘贴到 `mcpServers` 对象中；如果扩展版本只接受 stdio，使用模板 B |
| Cherry Studio | 设置 → MCP 服务器 → 添加服务器 | HTTP 类型用模板 A，stdio 类型用模板 B | 分别填写 URL + 请求头，或命令 + 参数 + 环境变量 |
| Claude Code / Codex CLI 等 CLI Agent | 客户端自带的 `mcp add` 命令或配置文件 | 模板 A 或模板 B | 具体命令参数以客户端 `--help` 为准；配置后运行工具列表命令确认 |
| 自研 Agent / MCP SDK | 直接实现 MCP 客户端 | HTTP：POST `/mcp`，`Authorization: Bearer ...`；stdio：启动 `node /opt/yunshu/mcp.js` | 协议版本 `2025-06-18` / `2025-03-26` / `2024-11-05`；通知返回 202，GET `/mcp` 返回 405 属正常 |

> 如果客户端提示「找不到命令 node」：把 `command` 改成 `which node` 的绝对路径；如果提示 JSON 解析失败：检查逗号、引号与 Windows 路径转义。

## 五、给 Agent 的系统提示词模板

将下面内容放入 Agent 的系统提示词或项目规则中，可以减少误删、误覆盖和令牌泄露：

```text
你是云枢网盘操作助手，通过已连接的 yunshu_* MCP 工具完成用户请求。

操作规则：
1. 先看目录再操作：找文件优先用 yunshu_list_files 传 path 浏览目录（返回完整 path 与 breadcrumbs），需要看整体层级用 yunshu_tree，不确定位置再用 yunshu_search_files 做结构化筛选（可按 path 范围、kind、ext、tag、glob、修改时间、大小、收藏筛选）；不要只靠猜字符串搜索或编造 id。重名时以 path 或 id 消歧，yunshu_get_file 按名称返回 candidates 时先确认路径。
2. 写入前检查目标目录是否已有同名文件：yunshu_write_file 可用完整 path 新建或覆盖（缺失上级目录时显式传 create_parents:true），也可用 name + parent/parent_path；更新已知文件优先传 id。文本用 encoding=utf8，二进制用 base64；单次写入不超过 16 MiB。
3. 破坏性或不可逆操作（yunshu_delete_items、覆盖已有文件、撤销分享、还原历史版本、批量移动/移入回收站）前，先用一句话说明影响并取得用户确认；yunshu_delete_items 只有用户明确确认后才传 confirm:true。
4. 分享遵循最小权限：默认 perm=download 或 view，设置合理的 expiry_days，必要时设置 code 提取码；不要分享私人保险箱或敏感资料，撤销分享用 yunshu_delete_share。
5. 读取大文件先设置合理的 max_bytes（默认 256 KiB，最大 4 MiB）；若结果标记 truncated，要如实告知用户。
6. yunshu_api_request 仅限管理员令牌且用户明确要求时使用；不要用它访问 /mcp、/auth、/dav。
7. 不输出、不复述访问令牌；工具返回 isError 或 401/403 时如实说明原因，不假装成功。
8. 完成后简要汇报：操作了哪些文件（id、名称、路径）、结果、可选的下一步建议。
9. 存储容量与已用空间必须实时查询：调用 yunshu_storage_overview 读取 used、quota 与 disk（宿主磁盘 totalBytes/freeBytes/usedBytes），按本次返回值如实汇报；禁止写死 2TB 或套用任何示例容量，字段缺失时说明未知。
```

## 六、常用工具调用格式

| 目的 | 工具与参数示例 |
|---|---|
| 查看根目录 | `yunshu_list_files {"path":"/","limit":50}` 或 `yunshu_list_files {"folder_id":"root","limit":50}` |
| 按路径浏览目录 | `yunshu_list_files {"path":"/项目/设计","limit":100}` |
| 查看目录树 | `yunshu_tree {"path":"/","depth":3,"max_nodes":300}` |
| 递归列文件 | `yunshu_list_files {"path":"/项目","recursive":true,"kind":"file"}` |
| 只列收藏文件 | `yunshu_list_files {"path":"/","starred":true,"limit":50}` |
| 搜索文档 | `yunshu_search_files {"query":"type:doc 周报","path":"/项目","limit":20}` |
| 结构化筛选（query 可空） | `yunshu_search_files {"path":"/项目","kind":"image","modified_after":"7d","limit":20}` 或 `{"glob":"*.md","size_min":"10KB"}` |
| 按路径查看详情 | `yunshu_get_file {"path":"/项目/设计/方案.md"}` |
| 读取文本 | `yunshu_read_file {"path":"/项目/设计/方案.md","max_bytes":65536}` 或 `{"id":"<文件 id>","max_bytes":65536}` |
| 新建文件夹 | `yunshu_create_folder {"path":"/归档/子目录","create_parents":true}` 或 `{"name":"归档","parent":"root"}` |
| 写入文本文件 | `yunshu_write_file {"path":"/项目/周报.md","content":"# 周报…","encoding":"utf8","create_parents":true}` 或 `{"name":"周报.md","parent":"<文件夹 id>","content":"# 周报…","encoding":"utf8"}` |
| 覆盖已有文件 | `yunshu_write_file {"id":"<文件 id>","content":"更新后的内容","encoding":"utf8"}` 或 `{"path":"/项目/周报.md","content":"更新后的内容"}` |
| 按路径移动/重命名 | `yunshu_move_items {"paths":["/项目/旧文件.md"],"parent_path":"/归档"}`、`yunshu_rename_item {"path":"/归档/旧文件.md","name":"新文件.md"}` |
| 按路径批量操作 | `yunshu_star_items {"paths":["/项目/设计/方案.md"],"star":true}`、`yunshu_trash_items {"paths":["/项目/临时.md"]}`、`yunshu_restore_items {"paths":["/项目/临时.md"]}` |
| 创建受控分享 | `yunshu_create_share {"paths":["/项目/设计/方案.md"],"perm":"download","code":"K7QM","expiry_days":7}` 或 `{"ids":["<文件 id>"],...}` |
| 本地文档问答 | `yunshu_ai_search {"query":"部署步骤","limit":8}` 或 `yunshu_ai_ask {"question":"如何备份？"}` |
| 查看真实存储用量 | `yunshu_storage_overview {}`（读取 overview.used / overview.quota / overview.disk，按实时值回答） |
| 管理员审计查询 | `yunshu_admin_audit {"q":"MCP","limit":50}` |
| 调用外部 MCP 工具 | `yunshu_list_external_tools {}` → `yunshu_call_external_tool {"server_id":"<id>","tool":"<工具名>","arguments":{}}` |

> 写操作完成后建议再调用 `yunshu_list_files` 或 `yunshu_get_file` 验证结果；复杂操作分步执行，不要一次拼接大量未验证的参数。

## 七、典型操作流程

1. **按路径定位文件**：先 `yunshu_tree` 或 `yunshu_list_files {"path":"/项目"}` 看层级 → 进入子目录 `yunshu_list_files {"path":"/项目/设计"}` 或 `yunshu_get_file {"path":"/项目/设计/方案.md"}` → 不确定时 `yunshu_search_files` 带 `path` 范围和 `kind`/`ext`/`glob`/时间/大小条件筛选 → 确认完整路径后再读写。
2. **整理资料**：按路径浏览找到目标 → `yunshu_get_file {"path":"..."}` 确认 → `yunshu_create_folder {"path":"/归档/2026","create_parents":true}` 建目录 → `yunshu_move_items {"paths":["/项目/资料.docx"],"parent_path":"/归档/2026"}`（冲突策略默认 `rename`）→ 再按路径列目录核对。
3. **生成并归档文档**：先 `yunshu_list_files {"path":"/项目"}` 查目标目录是否已有同名文件 → 新建可直接 `yunshu_write_file {"path":"/项目/周报.md","content":"…"}`，或 `parent`/`parent_path` + `name`，更新已知文件用 `id` → 用 `yunshu_read_file {"path":"..."}` 或 `yunshu_file_versions` 确认内容与历史版本。
4. **分享文件**：确认路径或 `id` → `yunshu_create_share`（支持 `paths`；`perm`、`code`、`expiry_days`、`max_access`）→ 把分享短链与提取码一起返回 → 需要撤销时 `yunshu_delete_share`。
5. **检索与摘要**：`yunshu_ai_search` 找候选 → `yunshu_read_file` 读原文 → `yunshu_ai_summary` / `yunshu_ai_ask` 做本地抽取式总结与问答（不调用外部模型）。
6. **管理员查询**：`yunshu_admin_stats` / `yunshu_admin_users` / `yunshu_admin_audit`（必须管理员令牌）；查询性操作优先，不修改系统设置。
7. **外部工具汇聚**：先在网页「MCP 接入 → 外部工具」配置服务器与白名单，再由 Agent 调 `yunshu_list_external_tools` 获取 `server_id` 与工具名，最后 `yunshu_call_external_tool`。

## 八、权限与最小授权

| 调用身份 | 文件读取 | 文件写入 | 分享 | 管理 / 外部 MCP |
|---|---|---|---|---|
| 管理员访问令牌（`config.json` 的 `token`） | 可以 | 可以 | 可以 | 可以 |
| 应用专用密码（`read` + `write`） | 可以 | 可以 | 可以（含 AI 与存储概览） | 403 |
| 应用专用密码（仅 `read`） | 可以 | 403 | 列表/查询可以，创建/修改 403 | 403 |
| 只读成员会话（`viewer`） | 可以 | 403 | 按角色限制 | 403 |
| 未登录 / 无效令牌 | 401 | 401 | 401 | 401 |

- 外部 MCP 服务器的配置、测试、白名单与调用预设管理仅管理员可用；stdio 服务器可以启动本机命令，只配置可信来源。应用密码可调用文件、分享、AI 与存储概览，但调用外部 MCP 工具仍需管理员令牌。
- `yunshu_api_request` 是管理员逃生舱，会绕过工具封装直接访问内部 REST API；日常 Agent 不要开启此能力。
- 云枢部署在公网时，建议只给 Agent 单独创建应用专用密码并限定 `read` / `write`，定期轮换；管理员总令牌只放在可信客户端本机配置中。
- 公共投递版不提供 MCP、账户、后台与面板；不要尝试在公共版上配置 MCP。

## 九、排障清单

| 现象 | 排查 |
|---|---|
| 客户端显示连接失败 / 0 个工具 | 先单独用 `curl` 测 `/mcp/info`；检查 URL 是否 `/mcp` 结尾，鉴权可用 `Authorization: Bearer`（大小写不敏感）、`X-API-Key`、`X-Yunshu-Token` 或 `?token=`；远程地址不要写 `127.0.0.1`；反向代理是否允许 POST 与 24 MiB 请求体 |
| stdio 启动失败 / 提示找不到命令 | 用 `which node` 的绝对路径替换 `command`；确认 `mcp.js` 绝对路径存在；`node mcp.js --help` 可先在终端验证；检查 JSON 转义 |
| `401 unauthorized` | 令牌错误、已撤销或已轮换；确认 `config.json` 当前 `token`，或重新创建应用专用密码 |
| 文件写入 / 管理工具返回 `403` | 使用了只读应用密码或普通成员会话；创建带 `write` 作用域的 API 应用密码，或让管理员使用管理员通道；管理后台、外部 MCP 与令牌管理必须管理员令牌 |
| HTTP 返回 405 / SSE 报错 | `GET /mcp` 返回 405 属正常（本服务不提供独立 SSE 推送流）；客户端必须使用 Streamable HTTP POST |
| 返回 `MCP_TOOL_NOT_ALLOWED` / `MCP_SERVER_DISABLED` | 这是云枢接入外部 MCP 时的白名单与停用拦截；编辑外部服务器白名单或启用后再试 |
| 同名文件被覆盖 | `yunshu_write_file` 不带 `id` 且同目录同名会自动覆盖；提示 Agent 写入前先查同名文件，更新用 `id` |
| 大文件读取不完整 | `yunshu_read_file` 默认 256 KiB、最大 4 MiB；结果会带 `truncated: true`，改用分段或 REST 分片上传 |
| 客户端重启后配置丢失 | 确认编辑的是客户端实际加载的配置文件（用客户端 Edit Config 定位）；Windows 注意双反斜杠路径与 JSON 语法 |

## 十、验证清单

- [ ] `/health` 返回正常，`/mcp/info` 返回 `toolCount: 34` 与 `endpoint: "/mcp"`。
- [ ] 客户端工具列表出现 `yunshu_list_files`、`yunshu_read_file`、`yunshu_write_file` 等 `yunshu_*` 工具。
- [ ] 用只读工具做一次冒烟：`yunshu_storage_overview` 或 `yunshu_list_files {"folder_id":"root","limit":5}`。
- [ ] 确认令牌没有出现在客户端截图、仓库、日志或分享链接中；不需要的令牌已撤销。
- [ ] 若使用外部 MCP 工具，确认服务器状态为「连接正常」、白名单符合最小权限。

更多协议细节、全部 34 个工具的完整参数与外部 MCP 管理 API 见 [MCP 支持指南](MCP支持.md)。