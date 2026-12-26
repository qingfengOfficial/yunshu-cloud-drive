# 云枢网盘 v2.1.0 星桥版发布说明（E130 + E131 + E132 + E133 + E134 + E135 + E136 + E137 + E138 增强）

- 发布日期：2026-12-26
- 功能基线：E130（E131、E132、E133、E134、E135、E136、E137、E138 为同版本维护增强；E138 已打包并更新 GitHub Release 资产）
- 源码包：`yunshu-drive-v2.1.0-<sha8>.zip`（构建后生成，见 `docs/releases/`）
- 发布元数据（`/health` → `release`）：`{"name":"Yunshu Drive","edition":"Final","version":"2.1.0","baseline":"E130","codename":"星桥","releasedAt":"2026-12-26"}`

## 本版重点：MCP 双向支持（E130）+ MCP 增强（E131/E132/E133/E134/E135/E136/E137/E138）

**云枢作为 MCP 服务端**

- Streamable HTTP 端点 `POST /mcp`（JSON-RPC 2.0），支持协议版本 `2025-06-18`、`2025-03-26`、`2024-11-05`。
- stdio 桥接：`node mcp.js --url <地址> --token <访问令牌>`（或 `--config config.json`），适合桌面 AI 客户端。
- 29 个工具：文件列表/详情/搜索/读取/写入/历史版本/还原/移动/重命名/收藏/回收站/永久删除确认；分享创建/列表/详情/撤销；本地 AI 检索/问答/摘要；管理员统计/用户/审计；下载队列；外部 MCP 工具代理；通用 API 请求（管理员）。
- MCP Resources：`yunshu://file/<id>`；Prompts：`summarize_file`、`find_file`、`share_file`。
- 工具执行走内部 loopback 调用现有 REST API，保留原有鉴权、配额、回收站、隔离文件、版本、审计与资源规则；支持访问令牌、受限应用专用密码与同源登录会话。

**云枢作为 MCP 客户端**

- 网页左侧新增 **「MCP 接入」** 面板：查看服务端端点与 29 个工具、复制端点/HTTP 配置/stdio 配置；添加外部 HTTP 或 stdio MCP 服务器并自动测试、拉取工具、调用工具、导入 `mcpServers` JSON、删除服务器。
- 管理接口：`GET/POST /mcp-servers`、`POST /mcp-servers/import`、`DELETE /mcp-servers/:id`、`POST /mcp-servers/:id/test`、`GET /mcp-servers/:id/tools`、`POST /mcp-servers/:id/call`、`GET /mcp-tools`（仅管理员）。
- 外部配置保存在 `data/db.json` 的 `mcpServers`；HTTP 客户端兼容 JSON 与 SSE 响应并回传 `Mcp-Session-Id` / `MCP-Protocol-Version`；stdio 子进程以 `shell:false` 启动，默认 20 秒超时。
- `POST /mcp` 还提供 `yunshu_list_external_tools` / `yunshu_call_external_tool`，让外部 AI 客户端可以代理调用云枢接入的外部 MCP 工具。

### E131 维护增强（同日）

- **协议：** `serverInfo.version` / 外部客户端版本修正为 `2.1.0`；`initialize` 增加 `completions` 能力；新增 `resources/templates/list`（`yunshu://file/{id}`、`yunshu://folder/{id}`）与 `yunshu://folder/<id>` 资源读取（`root` 为根目录）；实现 `completion/complete`（按 id/文件名前缀补全文件 id；`share_file.days` 给出 1/3/7/30）。
- **工具 29 → 33：** 新增 `yunshu_list_external_resources`、`yunshu_read_external_resource`、`yunshu_list_external_prompts`、`yunshu_get_external_prompt`。
- **外部 MCP：** 工具分页并保留 `annotations`/`outputSchema`；测试时缓存 `capabilities/resources/prompts`；新增 `allowedTools` 白名单（空=全部）、`PATCH /mcp-servers/:id` 停用/启用、`/mcp-servers/:id/resources|prompts` 与 `/mcp-tools/resources|prompts` 路由；白名单外 `403 MCP_TOOL_NOT_ALLOWED`，停用 `409 MCP_SERVER_DISABLED`。
- **网页面板：** 支持编辑回填并自动重测（不重复）、停用/启用、白名单输入、工具/资源/提示词/白名单计数；调用下拉只显示白名单工具。
- **测试：** 新增 `tests/e131-mcp-enhance-check.py` 5/5、`tests/e131-mcp-ui-check.py` 5/5；回归 E130 10/10、E130 UI 6/6、E96 5/5、E88 4/4。
- **文档：** `docs/MCP支持.md`、`docs/en/MCP.md`、README/CHANGELOG 中英文同步 E131。

### E132 维护增强（同日）

- **调用历史：** 外部工具调用（成功/工具 `isError`/上游异常/白名单拦截/停用拦截）在服务器记录 `recentCalls` 中保留最近 20 条摘要（时间、工具名、`ok`、`ms`、错误码/摘要，最新在前，不保存参数与结果正文）；编辑/停用保留历史。
- **网页「MCP 接入」：** 卡片新增「资源 N」「提示词 N」「最近调用 N」；可浏览并读取外部资源、浏览提示词并带 JSON 参数获取消息、查看最近调用表格；调用工具后自动刷新服务器列表。
- **测试：** 新增 `tests/e132-mcp-browse-check.py` 4/4、`tests/e132-mcp-ui-check.py` 6/6；回归 E130 10/10 + 6/6、E131 5/5 + 5/5、E96 5/5、E88 4/4。
- **文档：** `docs/MCP支持.md`、`docs/en/MCP.md`、README/CHANGELOG 中英文同步 E132。

### E133 维护增强（同日）

- **细粒度白名单：** 新增 `allowedResources`（URI，支持 `*` 结尾前缀通配）与 `allowedPrompts`（提示词名），留空=全部；列表/读取/获取/补全/聚合统一过滤，未授权 403 `MCP_RESOURCE_NOT_ALLOWED` / `MCP_PROMPT_NOT_ALLOWED`，停用 409 `MCP_SERVER_DISABLED`。
- **资源模板与参数补全：** 新增 `GET /mcp-servers/:id/resource-templates`、`GET /mcp-tools/resource-templates`、`POST /mcp-servers/:id/completion`；`/test` 缓存 `resourceTemplates`；网页表单支持资源/提示词白名单编辑回填，资源浏览展示资源模板。
- **测试：** 新增 `tests/e133-mcp-allowlist-check.py` 5/5、`tests/e133-mcp-ui-check.py` 6/6；回归 E130 10/10 + 6/6、E131 5/5 + 5/5、E132 4/4 + 6/6、E96 5/5、E88 4/4。
- **文档：** `docs/MCP支持.md`、`docs/en/MCP.md`、README/CHANGELOG 中英文同步 E133。

### E134 维护增强（同日）

- **UI 设计增强：** 按 `doubao-ui-design` / `frontend-design` / `emil-design-eng` 技能重构「MCP 接入」面板视觉与交互：品牌标与宋体标题层级、粘性分区跳转条（计数/已连接概览/滚动联动）、服务器卡片头像与统计胶囊、主操作/查看分组、可见标签表单与白名单分组、内嵌检查/调用面板、状态提示条、按钮 `scale(.97)` 按压与 `ease-out`、仅 hover 设备 hover、`:focus-visible`、`prefers-reduced-motion`、移动端底部弹层拖拽把手与触控高度。
- **修复：** `.e130-body` 网格子项 `overflow:hidden` 导致长表单裁剪无法滚动；改为 `min-height:0` + `align-content:start` + `grid-auto-rows:max-content` 并移除分区 `overflow:hidden`，面板恢复内部滚动；「添加服务器」滚动避让粘性条并聚焦名称输入框。
- **测试：** 新增 `tests/e134-mcp-ui-check.py` 8/8；E131/E132/E133 UI 版本断言接受 E134；回归 E130 10/10 + 6/6、E131 5/5 + 5/5、E132 4/4 + 6/6、E133 5/5 + 6/6、E96 5/5、E88 4/4。
- **文档：** `docs/MCP支持.md`、`docs/en/MCP.md`、README/CHANGELOG 中英文同步 E134。

### E135 维护增强（同日）

- **服务器检索：** `GET /mcp-servers` 支持 `q`（名称/传输/URL/stdio 命令与参数/最近错误/缓存工具名/白名单工具，忽略大小写）与 `status=all|enabled|disabled|connected|error|idle`；响应新增 `matched`/`query`/`status`；非法 `status` 返回 `400 MCP_FILTER_INVALID`。
- **聚合检索：** `GET /mcp-tools`、`/mcp-tools/resources|prompts|resource-templates` 支持 `q`+`server_id`，按名称/描述/URI/模板/参数名过滤并返回 `unfiltered*` 原始计数；白名单先于检索，不泄露被拦项。
- **调用检索：** 新增 `GET /mcp-servers/:id/calls?q=&status=all|ok|failed`，`q` 匹配工具名/错误码/错误摘要；非法 `status` 400，缺失服务器 404。
- **网页面板：** 新增服务器搜索框（`/` 聚焦）、5 个带计数状态胶囊（全部/已连接/连接失败/未测试/已停用）、`显示 X / 共 Y 个服务器` 计数、空态清除；最近调用面板新增搜索与全部/成功/失败筛选；重渲染保留焦点与滚动位置；移动端 390×844 不溢出；隐藏原生搜索清除按钮避免双 ×。
- **测试：** 新增 `tests/e135-mcp-search-check.py` 6/6、`tests/e135-mcp-ui-check.py` 7/7；E131～E134 UI 版本断言接受 E135；回归 E130 10/10 + 6/6、E131 5/5 + 5/5、E132 4/4 + 6/6、E133 5/5 + 6/6、E134 8/8、E96 5/5、E88 4/4。
- **文档：** `docs/MCP支持.md`、`docs/en/MCP.md`、README/CHANGELOG 中英文同步 E135。

### E136 维护增强（同日）

- **Schema 参数说明与模板：** 调用面板读取工具 `inputSchema`，显示字段名/类型/必填 ★/可选/描述/默认值/枚举/数值范围；按默认值、枚举首项、类型自动生成 JSON 参数模板；打开面板或切换工具时未手动修改则自动套用新模板，手动修改的参数保留并提示，可点「填入模板」覆盖并聚焦参数框；无 Schema 工具回退 `{}` 与说明。
- **调用前本地校验：** 校验 JSON 对象语法、必填、类型（string/number/integer/boolean/array/object/null）、enum、minimum/maximum、minLength/maxLength；不通过显示 `role=alert` 错误列表且不请求上游；输入时清除旧校验错误；JSON 语法错误仍保留在 `state().call.error`。
- **结果视图与复制：** 提取 MCP `content[type=text]` 文本默认展示，可切换「原始 JSON」；无文本结果只显示原始 JSON；成功/失败状态胶囊；「复制结果」复制当前视图（Clipboard API + 兜底）并反馈「已复制」。
- **测试：** 新增 `tests/e136-mcp-ui-check.py` 8/8；E131～E135 UI 版本断言接受 E136；回归 E130 6/6、E131 5/5、E132 6/6、E133 6/6、E134 8/8、E135 7/7、E135 API 6/6、E130 API 10/10、E96 5/5、E88 4/4。
- **文档：** `docs/MCP支持.md`、`docs/en/MCP.md`、README/CHANGELOG 中英文同步 E136。

### E138 维护增强（同日，已重新打包并发布）

- **调用预设：** 每台外部 MCP 服务器新增 `toolPresets`（最多 30 个；名称 1–60 字符、不区分大小写唯一；`args` 须 JSON 对象 ≤64 KiB；工具须通过 `allowedTools`），新增 `GET/POST /mcp-servers/:id/presets` 与 `DELETE /mcp-servers/:id/presets/:pid`（写审计 `MCP_PRESET_SAVE`/`MCP_PRESET_DELETE`）；编辑/停用保留预设，删除服务器随之移除；导出配置不携带预设。
- **历史与搜索：** `POST /mcp-servers/:id/call` 支持可选 `presetId`，仅当工具名匹配时在 `recentCalls` 记录 `preset` 名称（仍不保存参数/结果正文）；调用历史 `q` 与服务器 `q` 均可搜索预设名；面板仅在当前参数与所选预设参数深比较一致时携带 `presetId`，手动改参不再标注。
- **面板与动效：** 调用面板新增「调用预设」条（下拉 + 应用/保存当前/删除）、内联名称输入与本地 JSON 校验、空名/同名/后端错误内联显示、白名单拦截提示、删除确认与回退选中；服务卡片显示「预设 N」；最近调用表显示预设小标签。新增 `<style id="e138-mcp-style">`：纸签式预设条、`@starting-style` 保存框淡入、0.97 按压、focus-visible、≤640px 换行与 34/36px 触控、单列保存框、reduced-motion/透明度/高对比/`data-anim=off` 全覆盖，无 `transition: all`/`will-change`；未新增内联脚本（仍 53 段）。
- **测试：** 新增 `tests/e138-mcp-presets-check.py` 6/6、`tests/e138-mcp-ui-check.py` 9/9；E131–E137 UI 版本断言接受 E138；回归 E130–E137 API/UI 全部通过。
- **发布状态：** 已重新打包并推送 GitHub，更新 `v2.1.0` Release 资产；源码包为 `docs/releases/yunshu-drive-v2.1.0-<sha8>.zip`（见 `docs/releases/README.md`）。

### E137 维护增强（同日）

- **配置导出与回导：** 新增 `GET /mcp-servers/export`（管理员；未认证 401），输出含 `mcpServers` 映射（`transport`/`enabled`/`timeoutMs`/`url`/`headers` 或 `command`/`args`/`env`/`cwd`/`allowedTools`/`allowedResources`/`allowedPrompts`）的 JSON，可直接交由 `POST /mcp-servers/import` 回导；写审计 `MCP_SERVERS_EXPORT`；面板「导出配置」下载 `yunshu-mcp-servers.json`。
- **清空调用历史：** 新增 `DELETE /mcp-servers/:id/calls`（管理员，审计 `MCP_CALLS_CLEAR`，缺失服务器 404 `MCP_SERVER_NOT_FOUND`）；面板「清空调用」需二次确认。
- **批量测试与检索：** 面板「测试全部」逐台 `POST /mcp-servers/:id/test` 并汇总成功/失败/已停用（期间禁用单测/导出/测试全部）；`GET /mcp-servers?q=` 搜索范围扩展 `allowedResources`/`allowedPrompts`/`serverInfo.name`。
- **提示词补全与嵌套 Schema：** 提示词面板支持选参数/填当前值/获取 `completion/complete` 建议并点击回填参数 JSON；Schema 面板补数组 `items` 类型与嵌套对象字段摘要。
- **UI/动效与手势：** 弹层改可打断 CSS transition（240ms `cubic-bezier(.23,1,.32,1)`、关闭中穿透、重开取消旧定时器、焦点立即归还）、卡片 0–120ms 错峰入场、左侧状态色条、0.97 按压、移动底部弹层头部 1:1 下拉（速度/距离关闭、scrim 联动、回弹）、Tab 焦点陷阱、移动端 34/36px 触控高度；reduced-transparency / contrast / reduced-motion / `data-anim=off` 全覆盖。
- **缺陷修复：** 重渲染保留表单草稿与滚动位置；重开/删除/停用/切换时清理失效状态；工具结果复制使用截断前全文；`loadData` 数据未变跳过重渲染避免打断错峰。
- **测试：** 新增 `tests/e137-mcp-export-check.py` 5/5、`tests/e137-mcp-ui-check.py` 14/14；E131–E136 UI 版本断言接受 E137；将 E83/E85/E86/E124–E126 的内联脚本数断言更新为 53（E130 遗留）；修复 landing 英文 meta description 词典条目（E60 10/10）；全量 97 个测试脚本本机复跑通过（E88 打包后校验），含安全自测、动效回归与 E96。
- **文档：** `docs/MCP支持.md`、`docs/en/MCP.md`、README/CHANGELOG 中英文同步 E137，新增 `animation-plans/004-mcp-panel-motion-and-gestures.md`。

## 同时包含的既有维护

- E128：分享复制只写入纯链接，兼容旧剪贴板尾随“提取码”文本。
- E129：WorkBuddy 托管域名入口 `?sharecode=` 保留与缺失提示。
- E130–E138 文档：`docs/MCP支持.md`（English: `docs/en/MCP.md`）、`docs/README.md` 索引、README/CHANGELOG 中英文更新与官网 v2.1.0 标识。

## 升级与兼容

- 数据与配置向后兼容：无需新增配置项；首次保存外部 MCP 服务器时会在 `data/db.json` 增加 `mcpServers` 字段；E138 起服务器记录可包含 `toolPresets`（旧记录缺省视为空数组，无需迁移）。
- 升级前建议备份 `data/` 与 `data-public/`（`node tools/e42-data-guard.js backup ./data`）；更新 `server.js`、`index.html`、`landing.html`、`mcp.js`、`mcp-client.js`（以及 `账户空间版/`、`公共投递版/` 副本）。
- 访问令牌与应用专用密码沿用原有配置；`/health` 的 `release.version` 变为 `2.1.0`、`baseline` 变为 `E130`。

## 验收范围（项目自测，非第三方审计）

- `node --check server.js && node --check mcp.js && node --check mcp-client.js`
- `python3 tests/e130-mcp-check.py`：10/10 组通过（HTTP MCP 协议、文件/分享/回收站、管理员与逃生舱边界、会话 CSRF、只读应用令牌、stdio 桥接、外部 HTTP/stdio 客户端、鉴权）。
- `python3 tests/e130-mcp-ui-check.py`：6/6 组通过（面板渲染/复制、外部 HTTP MCP 添加测试调用、导入删除、390×844 布局、0 console/page error）。
- `python3 tests/e134-mcp-ui-check.py`：8/8 组通过（设计 Token、分区跳转、表单标签/卡片、资源与提示词检查、调用与历史、reduced-motion、390×844 布局、0 console/page error）。
- `python3 tests/e135-mcp-search-check.py`：6/6 组通过（服务器 q/status、聚合工具/资源/提示词/模板 q 与 unfiltered 计数、白名单先于检索、最近调用 q/status、非法筛选 400、缺失服务器 404、401 鉴权）。
- `python3 tests/e135-mcp-ui-check.py`：7/7 组通过（搜索框/状态筛选/计数、实时搜索与焦点保留、状态互斥与空态清除、`/` 快捷键与重置、最近调用筛选/搜索、390×844 移动端无溢出、0 console/page error）。
- `python3 tests/e136-mcp-ui-check.py`：8/8 组通过（Schema 参数说明与自动模板、填入模板、本地校验拦截且不请求上游、结果文本视图、复制与原始 JSON、切换工具保留手动参数/无 Schema 回退/isError 失败、390×844 移动端无溢出、0 console/page error）。
- 回归：E128 5/5、E129 5/5；完整套件见 CI 与 `tests/`。

## 边界与已知限制

- 单次 MCP 写入上限约 16 MiB；读取默认 256 KiB，最大 4 MiB。
- `GET /mcp` 不提供独立 SSE 流（返回 405），不支持旧版独立 SSE 传输；外部 MCP 兼容性取决于对方是否遵循 Streamable HTTP 或按行 JSON-RPC stdio。
- 管理外部 MCP 服务器仅管理员可用；stdio 会执行管理员配置的本机命令，请只配置可信服务器。
- 公共投递版不开放 MCP；其他边界（无原生同步客户端、无对象存储适配、私人保险箱主密码不可恢复等）沿用 v2.0.0。
