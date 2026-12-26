# 云枢网盘 v2.1.0 星桥版发布说明（E130 基线 + E131–E138 MCP 增强 + E139 主题装帧 + E140 工具区重构 + E141 导航壳重构 + E142 新建文件夹闭环 + E143 官网主页与登录浮层）

- 发布日期：2026-12-26
- 功能基线：E130（E131、E132、E133、E134、E135、E136、E137、E138 为同版本 MCP 维护增强，E139 为同版本多主题装帧维护增强，E140 为同版本工具区 UI 重构维护增强，E141 为同版本导航壳（侧栏/顶栏/底栏）UI 重构维护增强，E142 为同版本新建文件夹闭环维护增强；E138 已打包并更新 GitHub Release 资产；E139/E140/E141/E142/E143 已随 2026-12-27 本轮收尾一并重新打包并更新 GitHub Release 资产）
- 源码包：`yunshu-drive-v2.1.0-<sha8>.zip`（构建后生成，见 `docs/releases/`）
- 发布元数据（`/health` → `release`）：`{"name":"Yunshu Drive","edition":"Final","version":"2.1.0","baseline":"E130","codename":"星桥","releasedAt":"2026-12-26"}`

## 本版重点：MCP 双向支持（E130）+ MCP 增强（E131–E138）+ 多主题装帧（E139）+ 工具区重构（E140）+ 导航壳重构（E141）+ 新建文件夹闭环（E142）+ 官网主页与登录浮层（E143）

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

### E143 维护增强（2026-12-27，已重新打包并发布）

- **官网做主页 + 登录浮层：** 未登录访问 `/` 时新增 `e143-home-style` / `e143-home-script`（内联脚本 57→58），以 `/landing?embed=home&lang=…` 的全屏 iframe 铺底，E57 门禁退为浮层（桌面 ≥861px 为 1020px 居中弹窗，保留左品牌栏与 420px 登录卡；手机 ≤860px 为贴底抽屉，全宽、24px 上圆角、露出官网顶部 48–56px）；全部门禁 DOM、动画名与表单 ID 保留，E57 7/7 通过。
- **浏览与再唤起闭环：** 「返回官网」/ Esc / 点遮罩关闭浮层（app 与背景 iframe `inert` 隔离，焦点不进入后台）；浏览态官网所有 `a[href="/"]` 通过 `postMessage({type:'ys-home-login'})` 再唤起浮层；再唤起焦点回输入框/邮箱，Tab 焦点约束在浮层内；提交忙碌时 Esc 不误关。
- **双向语言同步：** 门禁 `.e57-lang` ↔ landing `#langToggle` 双向同步，返回链接「返回官网 ↔ Back to site」与 CTA「登录工作台 ↔ Sign in」跟随；landing 仍零 `fetch` / 零外部请求。
- **入口与排版：** `landing.html` 手机 ≤860px 顶栏新增可见入口胶囊（独立「进入」/ 嵌入「登录」，≤360px 收紧）、桌面保持「进入云枢网盘」，全部 `href="/"` 不变；`.toasts` 宽度自适应，手机 390「已创建文件夹「移动端资料」 打开」不再折行。
- **焦点守卫修复：** 门禁/官网浏览期间 `window focus` 不再匿名请求 `/notifications?limit=1`（消除 401/429）。
- **测试与同步：** 新增 `tests/e143-home-login-check.py` 11/11；回归 E142 19/19、E141 14/14、E140 12/12、E139 16/16、E138 9/9、E126 5/5、E125 4/4、E124 4/4（单独）、E94 8/8、E87 4/4、E83 4/4、E60 10/10、E57 7/7、E56 12/12；旧脚本数断言 57→58；三份 `index.html` 与 `landing.html` 已同步（58 段脚本）；已随 E139–E143 一并重新打包为 `yunshu-drive-v2.1.0-<sha8>.zip` 并推送 GitHub，更新 `v2.1.0` Release 资产（见 `docs/releases/README.md`）。

### E142 维护增强（2026-12-26，已随 E143 收尾一并重新打包并发布）

- **问题定位：** 网盘并非没有创建能力，旧 `newFolder()` 依赖原生 `prompt()`（内嵌预览 / WebView 可能拦截后静默失效），不校验空名与重名，且在收藏 / 回收站等视图创建后仍停留原视图，用户看不到新文件夹，体感就是「缺少创建文件夹功能」。
- **应用内对话框：** 新增 `e142-new-folder-style` 与 `e142-new-folder-script`（内联脚本 56→57），`window.newFolder` 接管顶栏 / 空态 / 右键 / 调阅台全部入口；桌面 440px 居中卡片，手机 ≤760px 底部抽屉（全宽贴底、24px 上圆角、把手、安全区、输入 16px）；遮罩 / Esc / 取消关闭，焦点圈定与还原，IME 组合 Enter 不误提交。
- **入口语义：** `#newFolderBtn` 改文件夹加号 `#e142-i-folder-plus` 并补 `title`，动态 `[data-act="newfolder"]` 入口由 `MutationObserver` 同步图标；桌面保留「新建文件夹」文字，手机 38px 文件夹加号按钮在 390 / 360 / 320 均可见。
- **校验与默认名：** 实时校验空名、`/` `\` 等控制字符、`.` / `..`、超 255 字符与同目录重名（含文件）；内联报错并禁用提交、不发请求；默认全选「新建文件夹」，重名自动建议「新建文件夹 2」。
- **任意视图定位：** 收藏 / 最近 / 回收站打开时显示「保存到：我的文件」，创建后自动切回文件视图、跳到目标目录、清空搜索筛选、高亮并聚焦新文件夹，Toast 带「打开」；子目录显示完整路径并原地停留。
- **失败与权限：** 账号版直连 `POST /files` 一次并同步 `e10Snap`；409 父目录不存在 / 401 / 403 / 网络失败保留对话框并内联报错、不落本地数据、可重试；只读成员入口隐藏且脚本调用被拦截。
- **动效与降级：** 仅 CSS transition，无 keyframes / `transition: all` / `will-change`；手机抽屉跟手拖拽、遮罩联动、回弹、距离或速度关闭、可打断；六主题对比度 ≥4.5、中英双语、`prefers-reduced-motion` 与 `data-anim=off` 即时关闭。
- **测试与同步：** 新增 `tests/e142-new-folder-check.py` 19/19；回归 E141 14/14、E140 12/12、E139 16/16、E138 9/9、E126 5/5、E125 4/4、E124 4/4（单独运行）、E83 4/4；旧测试脚本数断言 56→57；三份 `index.html` 已同步并通过 `tools/editions.js --check`（57 段脚本）；已随 E143 收尾一并重新打包并更新 GitHub Release 资产（2026-12-27）。

### E141 维护增强（2026-12-26，已随 E143 收尾一并重新打包并发布）

- **参考与范围：** 先核对 Web 交互图鉴仓库 `guanmo-ai/ui-moments`（本地镜像与远端 HEAD 一致 `a82d469`）的 Fluent Drawer / Navigation Rail / Tab Bar / Search 交互模式，再结合 `mochi-compose` 几何重做导航壳；只改前端 `index.html`，新增 `e141-nav-shell-style` / `e141-nav-shell-script`（内联脚本 55→56），无后端接口变化。
- **侧栏：** 去右边框/品牌底线；导航项 38px/6px/左红条 → 44px 全圆胶囊 + 10px 内缩 + `ink 8%` tonal 选中（600 字重、图标 `--seal-text`、去 `::before` 左条）；分组标题 16/24/6px；品牌印章 36px/11px 圆角；存储空间改 20px 顶圆角 tonal 卡 `sticky bottom:0` 贴底；`#sidebar .nav-item` 统一 `calc(100% - 20px)` 修复后台注入 `#adminNavBtn{width:100%}` 的 10px 横向溢出。
- **手机悬浮抽屉：** ≤940px 上下左内缩 8px、宽 `min(320px, 100vw - 56px)`、24px 圆角、浮层阴影；390 宽实测 320×828、320 宽 264×552；关闭位移 `translateX(calc(-100% - 14px))`；抽屉底部内边距归零让用量卡贴合圆角底边。
- **桌面顶栏：** 81→62px、去底边线；搜索 36px 全圆 tonal 胶囊（聚焦纸面底 + 2px 印泥 22% 光环，1440 宽 174→240px）；新建文件夹/新建文档/文件夹为 36px tonal 胶囊，上传为 `--seal` 实底胶囊，语言 36px 胶囊，图标圆钮 36px；英文眉标 `ARCHIVE INDEX` 下移到顶栏内完整可见；≤1360/1320/1180 依次收起标签成 36px 圆钮，≤1320 隐藏帮助，1024 宽 62px 无溢出。
- **手机两行顶栏：** ≤760px 改 6 列两行 38px 网格：第一行 menu/标题/新建/文档/上传/头像，第二行 搜索(跨两列)/EN/通知/主题/样本册；圆钮 38px（头像 36px）并补 `min-height:38px`，EN/通知/主题/样本册统一 tonal 圆底；≤350px 恢复「+ 新建文件夹」；高 390 110→97px、360/320 154→96px，三档无重叠/越界/横向滚动，EN `My files` 完整。
- **手机底栏：** 去 1px 顶边线，改 60px + 细顶影 + 94% 纸底；选中项不再整块铺底，改图标下 48×28px `ink 8%` 全圆胶囊指示块（`top:5px; left:50%; translate:-50% 0`，仅选中项填充，图标 `--seal-text`，文字 600），按钮 16px 圆角 / 52px 最小高；切页指示块与 `aria-current` 跟随。
- **脚本、动效与降级：** `window.__E141` 暴露 `syncAria()/state()`，用 `MutationObserver` 同步侧栏/底栏 `aria-current`；只过渡背景/颜色/缩放（按压缩放 .985）与指示块背景，无 keyframes、无 `transition:all`、无 `will-change`；`prefers-reduced-motion` 与 `data-anim=off` 关过渡并把按压缩放归 1。
- **测试：** 新增 `tests/e141-nav-shell-check.py` 14/14；回归 E140 12/12、E139 16/16、E94 8/8、E95 5/5、E125 4/4、E124 4/4、E83 4/4、E126 5/5、E138 9/9；旧测试内联脚本数断言 55→56（E83、E124–E126、E138、E139、E140）。截图见 `.tasks/e141-nav-shell/shots/e141-*.png`。
- **发布状态：** `index.html` 已同步 `账户空间版/`、`公共投递版/` 并通过 `tools/editions.js --check`；已随 E143 收尾一并重新打包并更新 GitHub Release 资产（2026-12-27）；均为项目自测，不是第三方审计。

### E140 维护增强（2026-12-26，已随 E143 收尾一并重新打包并发布）

- **工具区结构重做：** 按 `/home/user/refs/mochi-compose` 的集合/分段/芯片规范，新增 `e140-toolbar-style` 与 `e140-toolbar-script`（内联脚本 54→55）：类型筛选改单行 MochiChipGroup（tonal 未选、`--seal` 实底选中、34px、越界渐隐）；排序与视图改胶囊分段滑块（排序轨道 + `::before` 滑块 0/100%/200%，保留视图 `::before` 钩子）；密度改圆形 tonal 按钮；标签筛选拆掉卡片改裸行横滑；手机两行工具轨并恢复三段排序；多选条桌面内联托盘 / 手机底部浮动托盘，`body.has-selection:not(:has(.is-dragging))` 收起旧工具轨（拖拽中保持占位，避免拖拽会话卡住；E125 手机按压用例在拖拽后清除选中适配新选中态）。
- **实测差异：** 桌面 1440 工具条高 62→54px；手机 390 控件区 62+155=217 → 102+50=152px（约 -30%）；320 宽 213→150px，排序 0→3 段；6 套主题选中 Chip 对比度 4.55–6.74。
- **测试：** 新增 `tests/e140-toolbar-check.py` 12/12；回归 E83 4/4、E55 10/10、E62 10/10、E94 8/8、E95 5/5、E102 5/5、E124 4/4、E125 4/4、E126 5/5、E138 9/9、E139 16/16；E83/E124–E126/E138/E139 内联脚本数断言 54→55。
- **发布状态：** `index.html` 已同步 `账户空间版/`、`公共投递版/` 并通过 `tools/editions.js --check`；已随 E143 收尾一并重新打包并更新 GitHub Release 资产（2026-12-27）。

### E139 维护增强（2026-12-26，已随 E143 收尾一并重新打包并发布）

- **六套主题 + 跟随系统：** 在 `light` 纸本 / `dark` 夜读之外新增 `celadon` 青瓷、`cyanotype` 蓝晒、`autumn` 秋藏、`rosewood` 紫檀，共 6 套；`system` 跟随系统深浅色并实时响应；`data-scheme` 解耦明暗结构；每套主题完整定义纸/墨/印/按钮/Toast/遮罩/阴影 token。
- **主题装帧样本册：** 顶栏新增调色盘按钮 `#themePickerBtn` 与 `#themePop` 样本册（6 张迷你卷宗样本卡 + 跟随系统 + 当前主题注记）；桌面右对齐 popover，≤640px 或高 ≤520px 为底部弹层（限高、内部滚动、遮罩、触屏关闭提示）；点卡即时换肤且不关闭弹层；方向键/Tab、Esc/点外关闭与焦点归还、可打断、减弱动效降级。
- **入口与记忆：** 设置「外观主题」改为同源 7 卡网格；调阅台新增 `theme-binding` 指令（输入「青瓷」「蓝晒」「秋藏」「紫檀」等直接应用，输入「主题装帧」打开样本册）；`persist` 记忆 `lastLight`/`lastDark`，月亮按钮仍是一键浅/暗切换；响应 `meta[name=theme-color]`；761–1024px 顶栏收紧间距并让出活动流入口与同步圆点。
- **测试：** 新增 `tests/e139-theme-check.py` 16/16（含 6 套主题对比度实测）；回归 E56 9/9、E83 4/4、E55 10/10、E102 5/5、E138 9/9；E83/E124–E126/E138 旧测试内联脚本数断言 53→54。均为项目自测，不是第三方审计。
- **发布状态：** `index.html` 已同步到 `账户空间版/` 与 `公共投递版/` 并通过 `tools/editions.js --check`；已随 E143 收尾一并重新打包并更新 GitHub Release 资产（2026-12-27）。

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
