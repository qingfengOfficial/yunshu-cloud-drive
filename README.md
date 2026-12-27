**简体中文** | [English](README.en.md)

![云枢网盘 · 官网宣传页](docs/assets/yunshu-promo-real.png)

# 云枢网盘 · Yunshu Drive

**Yunshu Drive** 是一套开源、零依赖、可自托管的私有云盘与个人云存储服务，使用 Node.js 编写。同一套后端与单文件前端拆成「账户空间版」与「公共投递版」两个版本，覆盖文件管理、传输中心 3.0、全文检索、访客分享、文档工作台、协作治理、通知审批、安全中心与离线 PWA。

- **账户空间版**：必须登录；管理员 / 成员独立空间、配额、角色权限、回收站、分享、WebDAV 2.0、审批、通知、审计与安全中心。
- **公共投递版**：匿名上传 / 下载的公共空间；不开放后台、导出、WebDAV、账户模块与远程下载。
- **零依赖**：只需要 Node.js ≥ 18，不需要数据库、Redis 或 npm install；前端单文件 `index.html`（59 段内联脚本）与官网单文件 `landing.html`。
- **一键运行**：`start-account.sh` / `start-public.sh` / `start-both.sh` 启动双版本，`ensure-up.sh` 健康检查并恢复服务。
- **官网宣传页**：两版公开托管单文件 `landing.html`，支持中英文切换、桌面与手机适配、打印级纸本档案美学与零外链。

当前版本：**v2.2.0 主题工坊版（E145，2026-12-27）** 把主题升级为四套独立设计语言——**纸本档案 / 拂晓（Fluent 2）/ 液态玻璃 / 印刷粗野**：不是换配色，版式、字体、圆角、边框、阴影、密度与动效一起换；主题工坊用 4 张布局预览卡选设计语言、8 张纸色卡（纸本 / 夜读 / 青瓷 / 蓝晒 / 秋藏 / 紫檀 / 月白 / 松烟）调纸本色并支持跟随系统，悬停即可实时预览、方向键与键盘可用、设置抽屉同步同一入口；延续 v2.1.0 星桥版的 MCP 双向支持（云枢作为 MCP 服务端与客户端）；**v2.0.0 最终版** 是 2026-12-19 的 **E88 发布打包名**（功能基线 E88，Apache-2.0 许可证），**不代表功能冻结**。E88 发布后仓库仍持续维护迭代，当前源码已包含 E92–E95 维护修复（登录页原生长按粘贴、真实用量数据、跨设备布局/弹层/限流修复、移动端右键菜单与英文界面修复），以及 E96–E98 的文档可信度纠偏、仓库命名与治理/安全加固（公开 CI、`SECURITY.md`、`CONTRIBUTING.md`、安全专项自测、两个版本副本一致性检查），再到 E99 的登录验证码防重放、敏感操作密码复核限速、文件配额/隔离字段防篡改与 API 默认禁缓存，E100 的公共投递版账户模块隔离修复、写操作禁用 URL 查询串令牌与隔离文件写入保护，E101 的真实数据口径统一（旧版 `kind:file` 有效类型还原、存储/后台/保险箱用量同口径、真实分享统计、清理仍会渲染的假协作者与假演示字段），E102 的全站真实数据巡检与浏览器 CI 回归（分享访客页不再误请求账户接口、缺省提取码不误计限流、新增桌面/移动全站巡检与 GitHub Actions 浏览器回归），以及 E103 的备份恢复演练与全量 CI 分片（整库导出/导入补齐多空间元数据与保险箱密文、修复邮箱成员备份校验与客户端中断导致的审计回调崩溃、新增恢复/损坏备份拒绝/并发写入基准自测、CI 改为 4 分片运行 `tests/` 全部脚本），以及 E104 的后台整库导入二次确认（明确整库替换不可撤销、建议先导出，取消不发请求）与恢复后行为端到端自测（只读令牌作用域、WebDAV、TOTP 恢复码、权限 403、导出 no-store 与损坏备份失败不刷新），并修正导出说明的英文译文，再到 E105 的整库导入哈希完整性校验（按 hashIndex 校验暂存文件 SHA-256，拒绝同大小篡改/伪造索引的备份），以及 E106 的备份校验清单（导出为每个归档文件记录 SHA-256 与大小，导入校验清单并保持无清单旧备份兼容，用于发现传输损坏/误改而非数字签名），E107 的整库导入后成员会话撤销（导入替换账户/角色/密码后撤销全部非管理员成员会话，保留当前管理员会话，并在会话校验中清理已不存在/被禁用账户的孤儿会话），E108 的整库导入后运行时任务清理（导入成功后清空旧下载快照任务及 payload、打包任务、断点上传 manifest/分片、WebDAV 锁与远端下载运行标记，避免恢复后仍能访问旧数据快照或残留旧任务），以及 E109 的反向代理可信来源 CSRF 适配（新增 `trustedOrigins` 配置，允许公网 Origin/Referer 与内部 Host 不一致的 Cookie 写请求，未配置来源仍拒绝），再到 E110 上传/下载链路全面排障（Range `bytes=-0` 与 0 字节文件不再误报 404/200、回收站中的文件/文件夹/历史版本/压缩包预览不可下载且禁止上传/秒传/版本恢复、内容替换后清理旧缩略图），以及 E111 前端并发冲突与反向代理上传下载复核（秒传/分片初始化补 `If-Match` 冲突保护与 `409 UPLOAD_CONFLICT` 刷新重试、元数据同步携带 `If-Match` 并回写 `etag`/`revision`、处理 `SYNC_CONFLICT` 冲突副本、清理本地运行时字段泄漏，并在本地真实 HTTP 反向代理改写 Host + 公网 Origin 下验证分片续传/冲突保护/Range 下载），以及 E112 待重试/暂停上传本地文件保留（增量拉取合并远端新元数据时保留同一 DB 对象、本地 `blob:` 待传 URL 与 `_e16Ctl`/`_uploadId` 等运行时上传状态，冲突刷新后无需重建 Blob 直接重试即上传本地新内容，暂停上传期间远端改名解除暂停可直接续传完成），以及 E113 上传失败恢复与完成后本地态收尾（可重试网络/5xx 失败保留占位与 E43 IndexedDB 快照，失败队列项留在原位置提供「重试」或刷新后自动续传；永久性失败同步清理快照；上传成功后释放本地 `blob:` URL 与恢复标记，远端更新内容后拉取直接读到新内容），以及 E114 回收站祖先隔离与下载快照失效（文件夹移入回收站后，未级联标记的后代子项按祖先链在内容/下载/预览/缩略图/版本/上传/秒传/在线编辑/分享/搜索/AI/打包/下载任务入口统一拦截，恢复父文件夹后恢复访问；已有下载快照在源进入回收站或永久删除后立即取消并删除 payload），以及 E115 队列跨重启与恢复一致性（下载 ack 生命周期收口：pause 后旧凭据失效、DELETE 走统一取消并清 pendingRanges/.tmp、failed 旧 ack 不可复活、retry 清空旧 pending；下载任务跨真实进程重启保持 ready/Range，preparing 崩溃自动重建，启动加载剔除不存在 owner 的遗留任务与 payload；整库导入清理活动下载流时旧 close/finish 回调不再重建 download-jobs.json；删除成员账户时清理其下载任务/快照、断点上传 manifest/分片与打包任务，管理员队列不受影响），以及 E116 分享/投递权限失效联动（投递分享禁止读取目标文件夹已有文件内容，下载改投递后旧内容链接失效；成员停用后其下载/投递分享立即失效、重新启用恢复，删除成员时清理其全部分享与统计且旧投递不可写入；嵌套目录/文件分享的 JSON path 与 ZIP 条目不再泄露共享根之外的祖先目录名；分享打包在锁内复核 live 状态，并发暂停/撤销不会继续输出 ZIP），以及 E117 分享在线编辑隔离与限速（隔离文件经分享编辑 PUT 返回 409 `FILE_QUARANTINED`，不再可绕过隔离写回；分享在线编辑与文件隔离后均清理旧缩略图；分享在线编辑按 IP 30 次/分钟限速），以及 E118 下载入口直链与保存框回退（文件行“下载”按钮直接走原文件直链 `/files/:id/content?download=1` 触发浏览器下载，不再只加入队列；下载任务面板“下载 / 继续”在保存对话框不可用或被拦截时自动回退普通下载），以及 E119 上传完成回执与过期会话静默旧内容修复（上传合并成功后保留 24 小时 completed 回执，取消/过期会话再调 complete 返回 410 `UPLOAD_SESSION_EXPIRED`，不再凭目标已有旧内容返回 200 recovered；已完成会话拒绝继续 PUT 分片并返回 409 `UPLOAD_COMPLETED`，成功后元数据又变化时旧 complete 重试返回 409 `UPLOAD_CONFLICT`），以及 E120 隔离文件下载快照失效与新建下载拦截（文件被隔离后立即取消引用它的既有下载任务并删除 payload，`/downloads` 懒清理同样拦截隔离文件；隔离后新建单文件或包含隔离子项的文件夹下载任务返回 409 `FILE_QUARANTINED`），以及 E121 文件夹与批量 ZIP 打包下载隔离文件拦截（`/zip` POST/GET 与 `/files/:id/download` 文件夹在选中隔离文件或文件夹内含隔离子文件时返回 409 `FILE_QUARANTINED`，不再静默省略或输出空 ZIP；ZIP 任务创建后子文件才隔离时 GET 复核同样 409 并使任务失效），以及 E122 隔离文件预览与历史版本内容拦截（隔离文件的 `/files/:id/preview`、`/files/:id/versions/:vid/content`（GET/HEAD）与 `/versions/diff` 统一返回 409 `FILE_QUARANTINED`，不再返回空预览、历史版本字节或历史版本 diff 文本，版本列表元数据保留供恢复后查阅），以及 E123 隔离文件缩略图写入、搜索与新建分享拦截（隔离文件 `PUT /files/:id/thumb` 返回 409 `FILE_QUARANTINED` 且不落盘 `.thumb`/不改 `_rev`；`GET /search` 不再返回隔离文件（含名称/路径/正文与 `includeTrashed=1`），`/search/stats` 不计入隔离文件，隔离时立即清理已有搜索索引条目且 reindex 不再索引；`POST /shares` 选中隔离文件、含隔离子项的文件夹或更新已有分享加入隔离文件返回 409 `FILE_QUARANTINED`），以及 E124 UI 动效全面升级（独立 E124 覆盖层：列表/网格 240ms 入场与首波前 8 项非均匀错峰、搜索浮层 180ms 从右上展开、右键菜单原点跟随点击点、桌面抽屉与移动侧栏统一 360ms `--ease-drawer`/遮罩 200ms 淡入、按钮与标签统一 0.97 按压 100ms 按下/160ms 松开、目录进入/返回方向 View Transition、粗指针 hover 位移清零、官网按压与卡片 hover 修复、reduced-motion/`data-anim=off` 降级；新增 `tests/e124-motion-polish-check.py` 4 组并附 `animation-plans/` 审计/计划/审查）；以及 E125 动效连续性增强（Toast 过渡化、视图方向过渡、侧栏标记连续性、触屏按压、官网工作流/FAQ 收紧；新增 `tests/e125-motion-continuity-check.py` 4 组与 `animation-plans/002-...md`），以及 E126 可打断手势与性能/无障碍收口（修复移动详情抽屉拖动/收起丢失水平居中基准的 195px 跳动与关闭中重抓旧定时器抢关；快捷面板由 keyframes 改为可打断 transition 并加入 1:1 下拉、scrim 联动、速度/距离关闭、关闭中重抓与按钮 .97 按压；补 reduced transparency/contrast/data-anim=off 覆盖；新增 `tests/e126-interruptible-motion-check.py` 5 组与 `animation-plans/003-...md`）；以及 E130 的 MCP 双向支持（新增 `mcp.js`/`mcp-client.js`、Streamable HTTP 端点 `POST /mcp`、stdio 桥接 `node mcp.js`、29 个工具、外部 HTTP/stdio MCP 客户端管理 API 与网页「MCP 接入」面板；`tests/e130-mcp-check.py` 10/10、`tests/e130-mcp-ui-check.py` 6/6；v2.1.0 星桥版以 E130 为功能基线）；E131–E137 为同版本 MCP 增强与收尾（外部资源/提示词、白名单、面板 UI、检索、调用辅助、配置导出/全部测试/提示词补全与动效打磨），E138 增加 MCP 调用预设与搜索，E139 增加多主题装帧（纸本/夜读/青瓷/蓝晒/秋藏/紫檀 + 跟随系统），E140 工具区重构，E141 导航壳重构（按 UI Moments + Mochi 规范重做侧栏 / 顶栏 / 底栏），E142 新建文件夹闭环（应用内对话框替代原生 prompt、重名校验、任意视图创建后自动定位），E143 官网作为主页 + 登录浮层，E145 主题工坊（四套独立设计语言 + 纸本 8 纸色，取代被否决的 E144 纸色展厅），最新维护记录见 [`CHANGELOG.md`](CHANGELOG.md)。E88 发布说明见 [云枢网盘 v2.0.0 最终版发布说明](docs/云枢网盘-v2.0.0-最终版发布说明.pdf)；GitHub Release v2.0.0 提供 E88 源码包与发布说明 PDF；早期 GitHub Release **v1.1.0** 对应 E57 基线。下文功能描述是当前源码实现范围，测试范围与局限见「项目自测与验证边界」。

## 功能

- **账号页与个人中心**：未登录双栏「档案馆入口」、密码可见切换、四模式登录标签、Passkey 无密码登录、TOTP 双因素与恢复码、设备会话与安全通知；个人档案卡、收藏、标签、版本记录与私人保险箱。
- **文件、卷宗与媒体**：卷宗摘要、照片瀑布流、媒体中心（月份时间线、图片/视频筛选、缩放灯箱）、相册回忆全屏幻灯片；图片 / 视频 / 音频 / Markdown / 文本 / ZIP 目录先预览再下载。
- **传输中心 3.0**：统一面板聚合上传队列、`/downloads` 下载任务与 `/remote` 远程任务；实时吞吐数字与 32 次采样 SVG 折线、近 7 日统计与传输历史；账户级策略保存上传并发（1–6 路）、平均限速、下载并发（1–4 路）与远程默认连接（1/2/4 路），保存后同步上传、下载分片并发与远程新建任务。支持断点续传、Range、同名冲突处理与暂停/继续/取消/重试。
- **远程下载 2.0**：后台队列、1–4 路并发 Range 分段、暂停恢复、平均限速、定时启动、失败自动重试与归档子文件夹；内置 SSRF 防护与内容变化重下。
- **搜索与调阅台 2.0**：名称 / 路径 / 正文统一检索、作用域跟随视图与持久化全文索引；`⌘/Ctrl+K` 调阅台聚合文件、分享、留言、审批、通知与回收站，支持作用域胶囊、正文摘要高亮、最近使用与模块指令；本地 TF-IDF 智能查阅提供提取式摘要与原文问答。
- **访客分享与投递**：文件分享、投递收集 2.0、访问上限、提取码、有效期、访客留言与回复、整包 ZIP 流式下载；访客可在线编辑文本并处理版本冲突；分享管理中心支持暂停/恢复、续期、改提取码、事件统计与撤销。
- **协作与治理**：通知中心 2.0（筛选、搜索、批量已读/删除、深链跳转）、文件审批中心（1–5 人顺序审批、催办、撤销、过期）、团队空间（用户组、共享库、文件锁）、流转账本与审计中心（筛选、分页、CSV 导出）；回收站 2.0 提供到期倒计时、冲突恢复与彻底清理。
- **在线文档与协同**：在线 Markdown / 文本文档创作与编辑、模板、大纲、查找替换、导出 HTML/打印；协同房间显示在线成员、光标行号与远端更新提醒，保存自动生成历史版本，版本时光机支持备注、标签、锁定与任意版本对比。
- **MCP 双向支持（v2.1.0 / E130）**：云枢作为 MCP 服务端（Streamable HTTP `POST /mcp` 与 stdio 桥接 `node mcp.js`，33 个工具 + Resources/Prompts/资源模板/completion（E131 增加 folder 资源与外部资源/提示词代理，E132 增加网页浏览外部资源/提示词与最近 20 次调用历史，E133 增加资源/提示词白名单与资源模板/参数补全，E134 按 UI 设计技能增强面板视觉与交互），复用现有鉴权/权限/配额/隔离/回收站规则），同时作为 MCP 客户端在「MCP 接入」面板配置、测试、调用外部 HTTP/stdio MCP 服务器；管理外部服务器仅管理员可用，应用专用密码受原有作用域限制。详见 [MCP 支持指南](docs/MCP支持.md)。
- **传输内核与 WebDAV 2.0**：应用专用密码 / API 令牌（`ys_` 一次性展示、SHA-256 存储、作用域读写与撤销）、WebDAV 配额与并发分片上传、Range 下载、秒传去重与数据守护（verify / backup / restore）。
- **安全与可靠性**：AES-256-GCM 私人保险箱、管理员诊断中心、空间完整性检查、原子落盘、共享数据库写锁、上传提交恢复；共享含提取码、访问计数与防缓存响应头。
- **动效、适配与离线**：E83 全局微交互与弹窗入场、E85 调阅台动效；`prefers-reduced-motion` 与 `data-anim=off` 降级；手机 390×844 与横屏布局；离线 PWA 缓存外壳与离线状态条；列表/网格；E145 主题工坊（四套独立设计语言：纸本档案 / 拂晓 Fluent 2 / 液态玻璃 / 印刷粗野，纸色、字体、圆角、边框、阴影、密度与动效一起换；纸本下挂 8 纸色 + 跟随系统；4 张布局预览式皮肤卡 + 8 张纸色卡，悬停/聚焦只预览、点击才应用，方向键/Home/End 循环，设置抽屉与调阅台同源；参考 UI Moments 与 mochi-compose，粗野/玻璃/拂晓各有独立形态而非换色）；E140 工具区按 Mochi 规范重构（类型 Chip 横滑渐隐、排序/视图胶囊分段、标签裸行、手机两行工具轨与底部选中托盘）；E141 导航壳按 UI Moments + Mochi 规范重做（44px 胶囊侧栏项与贴底用量卡、悬浮圆角手机抽屉、62px 桌面顶栏 + 36px 胶囊搜索/按钮、手机两行 38px 网格顶栏、底栏 48×28 胶囊指示块）。

## 功能展示

| 官网宣传页 | 账号页「档案馆入口」 |
|:---:|:---:|
| ![官网宣传页：纸本档案美学与能力地图](docs/assets/showcase-landing.png) | ![账号页：双栏品牌栏与纸本登录卡](docs/assets/showcase-account.png) |
| 中英文切换、指针视差、能力地图与双版本对比。 | 深色品牌栏、档案叠页插画与四模式滑动标签。 |

| 传输中心 3.0 | 传输策略 |
|:---:|:---:|
| ![传输中心：统一任务、实时吞吐与 7 日统计](docs/assets/showcase-transfer.png) | ![传输策略：上传并发、限速、下载并发与远程默认连接](docs/assets/showcase-transfer-policy.png) |
| 聚合上传、下载与远程任务，实时吞吐折线与近 7 日统计。 | 账户级策略保存后同步上传配置、下载分片与远程默认连接。 |

| 调阅台 2.0 | 通知中心 2.0 |
|:---:|:---:|
| ![调阅台：全局聚合检索与作用域胶囊](docs/assets/showcase-palette.png) | ![通知中心：筛选统计与批量管理](docs/assets/showcase-notifications.png) |
| 聚合文件、分享、留言、审批、通知与回收站，支持最近使用。 | 6 项统计、类型筛选、搜索、全部已读与深链跳转。 |

| 剪贴板 2.0 | 手机端与公共投递版 |
|:---:|:---:|
| ![剪贴板：粘贴文本自动生成 txt 文件](docs/assets/showcase-clipboard.png) | ![公共投递版：传输中心仅本机策略与上传任务](docs/assets/showcase-public.png) |
| 系统文件/截图/文本粘贴上传，内部剪贴板跨标签同步。 | 手机 390×844 适配；公共版保持本机策略与匿名投递边界。 |

## 双版本

| 能力 | 账户空间版 | 公共投递版 |
|---|---|---|
| 登录 | 必须登录 | 匿名，无需账号 |
| 空间 | 管理员 / 成员独立空间 | 单一公共空间 |
| 后台 / 导出 / WebDAV | 支持 | 不开放 |
| 传输中心 | 上传 + 下载 + 远程任务、账户级策略、统计 | 仅本机策略与上传任务，`/transfer/*` 返回 404 |
| 安全与治理 | Passkey / TOTP / 保险箱 / 审批 / 通知 / 审计 / 回收站 2.0 | 不开放 |
| 官网宣传页 | `/landing.html`、`/landing`、`/site` | 同左 |
| 默认端口 | 8088 | 8089 |
| 默认数据目录 | `./data` | `./data-public` |

两个版本必须使用不同的 `dataDir`。

## 快速开始

### 从仓库根目录直接运行（当前源码推荐）

> 从源码包首次运行时，先把 `config.example.account.json` 复制为 `config.json`、`config.example.public.json` 复制为 `config.public.json`（仓库根目录已带脱敏后的同名配置，可跳过）。完整字段见 [配置指南](docs/配置指南.md)，systemd/supervisor/Nginx 示例见 [部署指南](docs/部署指南.md)。

```bash
# 账户空间版（默认 8088，配置文件 config.json，数据目录 ./data）
bash start-account.sh

# 公共投递版（默认 8089，配置文件 config.public.json，数据目录 ./data-public）
bash start-public.sh

# 同时启动两版
bash start-both.sh

# 检查并在需要时恢复本机服务
bash ensure-up.sh
```

默认地址：

- 账户空间版：`http://127.0.0.1:8088/`（官网 `/landing.html`）
- 公共投递版：`http://127.0.0.1:8089/`（官网 `/landing.html`）

管理员账号 `admin`，访问令牌由首次启动自动生成并写入配置文件。首次登录后可在后台配置成员与配额、邮件验证码、Turnstile、公告、诊断与回收站保留期。GitHub 仓库与最终版源码包均包含 `一键部署.sh` / `一键部署-手机.sh` 与 `账户空间版/`、`公共投递版/` 分目录部署目录；也可直接使用根目录 `start-*.sh` / `ensure-up.sh` 启动脚本。

## 设备端

- **Windows**：在 Git Bash 中运行 `bash start-account.sh` / `start-public.sh`；或 PowerShell 手动设置 `YUNSHU_CONFIG` 后运行 `node server.js`。
- **macOS / Linux**：Node.js ≥ 18，直接运行启动脚本；可配合 systemd、supervisor 或反向代理部署。
- **NAS / Docker**：Node 22 镜像分别挂载账户版 / 公共版目录，两版使用独立配置与数据目录。
- **Android**：Termux 可实验性作为服务端，需要 Node.js ≥ 18；手机休眠可能中断服务。
- **iPhone / iPad**：不能运行 Node 服务端，可作为浏览器 / PWA / WebDAV 客户端。
- **手机 / 平板客户端**：浏览器访问或添加到主屏幕；账户版可用 WebDAV 客户端挂载。

## 项目自测与验证边界

> 以下为作者在本地环境运行 `tests/` 脚本得到的自测结果（命令可复现），**不是第三方复现、独立安全审计、生产压力测试或完整真机兼容性认证**；通过数量只说明对应脚本覆盖的场景通过，不能推导出所有并发、异常、真实发信/人机校验或设备场景都已验证。

- E89–E91 文档与 GitHub 发布整理；E92/E93 登录页原生长按粘贴（不新增粘贴按钮）与真实后端用量统计；E94 跨设备布局/弹层/登录前匿名限流/同目录移动修复（**8/8**）；E95 移动端右键菜单、英文顶栏/抽屉/卷宗签条/多选单复数修复（**5/5**）。
- E96 文档可信度纠偏（版本叙事、自测边界、非第三方审计声明，**5/5**）；E97 仓库改名保留旧链接重定向；E98 治理与安全加固：公开 CI（语法检查 + 副本一致性 + 启动/登录/上传冒烟）、安全专项自测（WebDAV/分享提取码/Passkey/远程下载 SSRF 与 DNS 重绑定/上传路径穿越）、远程下载连接阶段固定 DNS 校验结果、Passkey 配置来源白名单后不再信任请求头推导来源；评估见 [`docs/REFACTOR_ASSESSMENT.md`](docs/REFACTOR_ASSESSMENT.md)。
- E99 安全增强（项目自测 **48/48**）：TOTP 登录验证码防重放（持久化已用时间步，同一步长重放返回 `TOTP_REPLAY`）；邮箱换绑、禁用 TOTP 的密码复核与保险箱改主密码失败限速；API 响应默认 `Cache-Control: no-store`；文件元数据同步不能改写 `quarantine` 等只读字段或已有内容文件的 `size`（防止绕过配额/解除隔离）；WebDAV 新建文件 ID 改用密码学随机数。均为项目自测，不是第三方安全审计。
- E100 全面检查增强（项目自测 **44/44**，E52 浏览器验收 **9/9**）：修复公共投递版 `pub()` 失效导致误注入审批/回收站导航并请求账户接口（E52 公共版 console 0 错误）；写操作不再接受 `?token=`（全局仅 GET/HEAD/OPTIONS，WebDAV 另含 PROPFIND，前端导入改用 Authorization 头）；隔离文件拒绝在线编辑、上传会话/分片/合并、秒传 dedup、WebDAV PUT/COPY/MOVE 覆盖并统一返回 `409 FILE_QUARANTINED`；补充只读/读写 API 令牌作用域回归。均为项目自测，不是第三方安全审计。
- E145 主题工坊（v2.2.0 主题工坊版，项目自测 **20/20 组**）：把主题从「换纸色」升级为四套独立设计语言——**纸本档案**（宋体标题 / 发丝细线 / 印章红 / 账簿行距，保留 8 套纸色：纸本、夜读、青瓷、蓝晒、秋藏、紫檀、月白、松烟）、**拂晓 Fluent**（Segoe 字栈、白/灰层次、4px 圆角、1px 细线、32px 方角按钮、下划线页签、46px 紧凑行）、**液态玻璃 Liquid Glass**（深空极光、浮动胶囊侧栏与顶栏、backdrop blur、18–30px 大圆角、54px 玻璃卡行、渐变胶囊按钮、弹簧缓动）与**印刷粗野 Print Brutal**（Archivo 字体、2px 硬边框、硬偏移阴影、直角、酸黄/橙高对比、等宽标签、56px 行）；`#themePop` 改为 980px 居中「主题工坊」模态（≤899px 或矮屏为底部单栏弹层），左栏实时预览与特征胶囊 / 设计手记，右栏 4 张固定配色布局缩略图皮肤卡 + 纸本色块（8 色）+ 跟随系统；悬停/聚焦只预览、点击才应用（不关闭），方向键 / Home / End 循环，Tab 圈内，Esc / 遮罩 / × 关闭并归还焦点；设置抽屉同步 4 皮肤 + 8 纸色 + 跟随系统；非纸本皮肤隐藏顶栏明暗切换；顶栏 `title`/aria 改为「主题工坊」；保留 E139 状态机、`__E139` API 与 `prefs.paperTone` 记忆；调阅台 `theme-binding` 中文 / 英文字段更新为四套设计语言；月白 / 松烟 token 补回；仅前端变更，59 段脚本不变；新增 `tests/e145-theme-studio-check.py` 20/20，E139 回归 5/5，E144 迁移守卫 4/4；均为项目自测，不是第三方审计。
- E143 官网做主页 + 登录浮层（v2.1.0 星桥版维护，项目自测 **11/11 组**）：未登录访问 `/` 时以 `/landing?embed=home` 全屏 iframe 作为主页背景，E57 登录门禁改为其上浮层（桌面 1020px 居中弹窗、手机 ≤860px 底部抽屉露官网顶栏 24px 上圆角）；「返回官网」/Esc/遮罩关闭并可完整浏览官网，点击官网 CTA 再唤起；中英语言双向同步；`landing.html` 手机顶栏新增可见入口胶囊且仍单文件零外部请求；修复门禁期间 focus 匿名请求 `/notifications` 的 401，并修正手机 Toast 宽度使「打开」不再竖排。
- E142 新建文件夹闭环（v2.1.0 星桥版维护，项目自测 **19/19 组**）：顶栏新建入口由通用加号改为文件夹加号，`newFolder` 接管顶栏 / 空态 / 右键 / 调阅台全部入口并改为应用内对话框（不再调用原生 `prompt()`，在 iframe / WebView 等内嵌预览中也能用）；桌面 440px 卡片、手机可拖拽关闭的底部抽屉；实时校验空名、`/` `\`、`.`/`..`、超长与同目录重名（含文件），冲突自动建议「新建文件夹 2」；收藏 / 回收站等视图明确保存到「我的文件」，创建后自动跳转、清空搜索筛选、高亮并聚焦新文件夹，Toast 带「打开」；父目录不存在 / 登录过期 / 只读 / 网络失败保留表单内联提示且不落本地数据，改名即可重试；六主题对比度 ≥4.5、中英双语、只读拦截、`prefers-reduced-motion` 与 `data-anim=off` 降级；新增 `tests/e142-new-folder-check.py` 19/19。
- E141 导航壳重构（v2.1.0 星桥版维护，项目自测 **14/14 组**）：按 Web 交互图鉴仓库 `guanmo-ai/ui-moments` 的 Fluent Drawer / Navigation Rail / Tab Bar / Search 模式，并结合 `mochi-compose` 几何重做侧栏、顶栏与底栏——侧栏去右边框/品牌底线，导航项 38px/6px→44px 全圆胶囊 + 10px 内缩 + `ink 8%` tonal 选中（去左红条），存储空间改 20px 顶圆角 tonal 卡 sticky 贴底，修复 `#adminNavBtn{width:100%}` 10px 溢出；≤940px 抽屉改 8px 内缩悬浮圆角浮层（`min(320px,100vw-56px)`、24px 圆角，390 宽 320×828、320 宽 264×552）；桌面顶栏 81→62px，搜索 36px 全圆胶囊、新建/上传 36px tonal/主色胶囊、图标圆钮 36px，保留并完整显示 `ARCHIVE INDEX` 眉标，1024 宽收起标签不溢出；≤760px 顶栏改 6 列两行 38px 网格（第一行 menu/标题/新建/文档/上传/头像，第二行 搜索/EN/通知/主题/样本册，全部 tonal 圆钮），高 390 110→97px、360/320 154→96px，320 恢复「+新建文件夹」，英文 `My files` 完整不裁切；底栏去顶边线，选中改 48×28px `ink 8%` 全圆胶囊指示块居中图标（仅选中项填充，图标 `--seal-text`），高度 60px；脚本同步 `aria-current` 并暴露 `window.__E141`（`syncAria/state`），reduced-motion 与 `data-anim=off` 关过渡。新增 `tests/e141-nav-shell-check.py` 14/14，回归 E140 12/12、E139 16/16、E94 8/8、E95 5/5、E125 4/4、E124 4/4、E83 4/4、E126 5/5、E138 9/9；旧测试内联脚本数断言 55→56；无后端接口变化；E139/E140/E141 尚未重新打包推送。均为项目自测，不是第三方审计。
- E140 工具区重构（v2.1.0 星桥版维护，项目自测 **12/12 组**）：按 Mochi 参考库重做筛选 / 排序 / 视图 / 标签筛选 / 多选条——类型筛选改为单行 MochiChipGroup（选中主色实底、越界渐隐），排序与视图改为胶囊分段滑块（手机补齐三段排序并修复小屏隐藏「大小」），标签筛选拆掉工具卡片改为 30px 裸行横滑，手机工具轨两行、多选改为底部浮动托盘并修掉多选时工具轨残留；新增 `tests/e140-toolbar-check.py` 12/12，回归 E83 / E55 / E62 / E94 / E95 / E102 / E124–E126 / E138 / E139，内联脚本 54→55；尚未重新打包推送。
- E139 多主题装帧（v2.1.0 星桥版维护，项目自测 **16/16 组**）：新增 `celadon` 青瓷 / `cyanotype` 蓝晒 / `autumn` 秋藏 / `rosewood` 紫檀四套主题，与既有 `light` 纸本 / `dark` 夜读组成六套纸色 + `system` 跟随系统；新增 `data-scheme` 解耦明暗结构；顶栏调色盘按钮 `#themePickerBtn` 打开「主题装帧」样本册 `#themePop`（6 张迷你卷宗样本卡 + 跟随系统，桌面右对齐 popover、≤640px 或高 ≤520px 为底部弹层，点卡即时换肤且不关闭，方向键/Tab 圈内、Esc/点外关闭并归还焦点，点外穿透，可打断，reduced-motion/`data-anim=off` 全关），设置「外观主题」改为同源 7 卡网格，调阅台新增 `theme-binding`（输入主题名直接应用、输入「主题装帧」打开样本册）；`persist` 新增 `lastLight`/`lastDark` 记忆上次明/暗主题，旧 `light`/`dark`/缺省偏好兼容，`meta[name=theme-color]` 随纸色更新；761–1024px 顶栏收紧间距并让出活动流入口与同步圆点；6 套对比度实测正文/纸 14.89–16.25、关键文字 ≥ 4.5；新增 `tests/e139-theme-check.py` 16/16，回归 E56 9/9、E83 4/4、E55 10/10、E102 5/5、E138 9/9；旧测试内联脚本数断言 53→54；`window.__E130.version` 保持 `E138`，无后端接口变化。均为项目自测，不是第三方审计。
- E138 MCP 调用预设（v2.1.0 星桥版维护，项目自测 **6/6 组 + 9/9 组**）：每台外部 MCP 服务器可保存最多 30 个命名调用预设（工具 + JSON 参数），新增 `GET/POST /mcp-servers/:id/presets` 与 `DELETE /mcp-servers/:id/presets/:pid`（管理员；名称规范化/≤60 字符/不区分大小写唯一、参数须 JSON 对象且 ≤64 KiB、工具须通过 `allowedTools`、写审计 `MCP_PRESET_SAVE`/`MCP_PRESET_DELETE`；编辑/停用服务器保留预设，导出配置不含预设）；`POST /mcp-servers/:id/call` 支持可选 `presetId`，命中时在 `recentCalls` 标注 `preset` 名称（仅名称不记录参数，人工改参数后不标注），调用历史与服务器 `q` 搜索可匹配预设名。「MCP 接入」调用面板新增「调用预设」条（下拉 + 应用/保存当前/删除）：保存当前内联名称输入、本地 JSON 校验、空名/同名/后端错误内联显示；应用切换工具/参数/Schema 并清空旧结果，工具不在允许列表时拒绝并提示；删除需 `window.confirm` 且回退选中首项；服务卡片显示「预设 N」。新增 `<style id="e138-mcp-style">`：纸签式预设条、0.97 按压、`@starting-style` 保存框淡入、focus-visible、hover 仅精细指针、≤640px 换行与 34/36px 触控、保存框单列、reduced-motion/透明度/高对比/`data-anim=off` 全覆盖，无 `transition: all`/`will-change`。新增 `tests/e138-mcp-presets-check.py` 6/6 与 `tests/e138-mcp-ui-check.py` 9/9（桌面/390×844 截图、0 console/page error）；E131–E137 UI 版本断言接受 E138；`window.__E130.version` 为 `E138`，未新增内联脚本（仍 53 段）。已重新打包并推送 GitHub、更新 `v2.1.0` Release 资产（见 `docs/releases/`）；均为项目自测，不是第三方安全审计。
- E137 MCP 收尾版（v2.1.0 星桥版维护，项目自测 **5/5 组 + 14/14 组**）：新增 `GET /mcp-servers/export`（管理员，导出可被 `/mcp-servers/import` 直接回导的 `mcpServers` JSON，含请求头/环境变量，审计 `MCP_SERVERS_EXPORT`）与 `DELETE /mcp-servers/:id/calls`（清空最近调用，审计 `MCP_CALLS_CLEAR`），`GET /mcp-servers?q=` 搜索扩展匹配资源/提示词白名单与 `serverInfo.name`；面板新增「导出配置」下载 `yunshu-mcp-servers.json`、「测试全部」逐台测试并汇总成功/失败/已停用、「清空调用」二次确认、提示词参数补全（选参数/填当前值/建议 chips 回填参数 JSON），Schema 面板补数组 `items` 类型与嵌套对象字段摘要。UI/动效：弹层改可打断 CSS transition（240ms `cubic-bezier(.23,1,.32,1)`、关闭中穿透、重开取消旧定时器）、卡片 0–120ms 错峰入场、状态色条、0.97 按压、移动底部弹层头部 1:1 下拉（速度/距离关闭、scrim 联动、回弹）、Tab 焦点陷阱与移动端 34px 触控高度；修复重渲染丢表单草稿/滚动位置、失效检查状态残留、复制前截断与 landing 英文 meta description 翻译等问题，更新 E83/E85/E86/E124–E126 测试的内联脚本数断言（52→53，E130 遗留）并完成全量 97 个测试脚本本机回归；新增 `tests/e137-mcp-export-check.py` 5/5、`tests/e137-mcp-ui-check.py` 14/14，附 `animation-plans/004-mcp-panel-motion-and-gestures.md`；均为项目自测，不是第三方安全审计。
- E136 MCP 工具调用辅助（v2.1.0 星桥版维护，项目自测 **8/8 组**）：调用工具面板按工具 `inputSchema` 展示参数说明（字段名、类型、必填 ★/可选标记、描述、默认值、枚举值、数值范围，独立滚动区）并自动生成 JSON 参数模板（默认值优先、枚举取首项、数值取 0 或最小值、布尔 false、数组 []、嵌套对象递归）；打开调用面板或切换工具时，若参数未被手动修改则自动套用新工具模板，手动修改过的参数会保留并提示，也可点「填入模板」随时覆盖（聚焦参数框）。调用前本地校验：JSON 对象语法、必填字段、类型（string/number/integer/boolean/array/object/null）、enum、minimum/maximum、minLength/maxLength；不通过时显示 `role=alert` 错误列表且不请求上游，继续输入时清除旧校验错误（JSON 语法错误仍写在 `state().call.error` 以兼容旧测试）。调用结果默认提取 MCP `content[type=text]` 文本并按行合并展示，可切换「原始 JSON」并复制当前视图内容（Clipboard API + 兜底，显示「已复制」）；无文本内容时仅展示原始 JSON，isError 结果显示失败胶囊与错误文本。新增 `tests/e136-mcp-ui-check.py` 8/8（Schema 面板/自动模板、模板按钮、5 类校验拦截、内容视图、复制与原始 JSON、切换工具保留手动参数/无 Schema 回退/isError 失败、390×844 无溢出与 34px 触控高度、0 console/page error）；E131～E135 UI 版本断言接受 E136；回归 E130 6/6、E131 5/5、E132 6/6、E133 6/6、E134 8/8、E135 7/7、E135 API 6/6、E130 API 10/10、E96 5/5、E88 4/4。仅前端样式/脚本与测试变更，无后端接口/数据格式变化；`window.__E130.version` 更新为 `E136`；均为项目自测，不是第三方安全审计。
- E135 MCP 检索与筛选（v2.1.0 星桥版维护，项目自测 **6/6 组 + 7/7 组**）：管理 API 新增向后兼容的检索筛选——`GET /mcp-servers?q=&status=all|enabled|disabled|connected|error|idle`（`q` 匹配名称/传输/URL/命令/参数/最近错误/缓存工具名/白名单工具），`GET /mcp-tools?q=&server_id=` 与 `/mcp-tools/resources|prompts|resource-templates?q=&server_id=` 按名称/描述/URI/模板/参数名过滤并返回 `unfiltered*` 原始计数（白名单先于检索，不泄露被拦项），新增 `GET /mcp-servers/:id/calls?q=&status=all|ok|failed`；非法 `status` 返回 400 `MCP_FILTER_INVALID`，缺失服务器 404。「MCP 接入」面板新增服务器搜索框（支持 `/` 快捷键聚焦）、5 个带计数的状态筛选胶囊（全部/已连接/连接失败/未测试/已停用、`aria-pressed`、`role=status` 计数）、无结果空态与一键清除；最近调用面板新增工具/错误摘要搜索与全部/成功/失败筛选；重渲染保留输入焦点与滚动位置，移动端 390×844 工具栏换行不溢出，隐藏原生搜索清除按钮避免双 ×。新增 `tests/e135-mcp-search-check.py` 6/6 与 `tests/e135-mcp-ui-check.py` 7/7（1440×900 与 390×844 截图、0 console/page error）；旧 E131～E134 UI 版本断言接受 E135；回归 E130 10/10 + 6/6、E131 5/5 + 5/5、E132 4/4 + 6/6、E133 5/5 + 6/6、E134 8/8、E96 5/5、E88 4/4。仅新增只读查询参数与只读端点，不改存储格式、权限、白名单语义或 MCP 工具集；`window.__E130.version` 更新为 `E135`；均为项目自测，不是第三方安全审计。
- E134 MCP 面板 UI 设计增强（v2.1.0 星桥版维护，项目自测 **8/8 组**）：按 `doubao-ui-design` / `frontend-design` / `emil-design-eng` 技能打磨「MCP 接入」面板——印泥红品牌标 + 宋体标题层级、粘性分区跳转条（云枢服务端/外部工具计数、已连接/已停用概览、滚动联动）、服务器卡片头像/统计胶囊/主操作与查看分组、表单可见标签与权限白名单分组、资源模板/提示词/调用历史/调用工具内嵌卡片、状态提示条；交互上统一按钮 `scale(.97)` 按压、`ease-out` 过渡、仅支持 hover 的设备启用 hover、键盘 `focus-visible`、`prefers-reduced-motion` 降级，移动端底部弹层加拖拽把手与触控高度；同时修复 `.e130-body` 网格子项 `overflow:hidden` 导致长表单被裁剪无法滚动的问题。新增 `tests/e134-mcp-ui-check.py` 8/8（1440×900 与 390×844 截图、reduced-motion 上下文），旧 E131/E132/E133 UI 版本断言放宽至接受 E134；回归 E130 10/10 + 6/6、E131 5/5 + 5/5、E132 4/4 + 6/6、E133 5/5 + 6/6、E96 5/5、E88 4/4。仅前端样式/脚本与测试变更，无后端接口/数据格式变更；均为项目自测，不是第三方安全审计。
- E133 MCP 增强（v2.1.0 星桥版维护，项目自测 **5/5 组 + 6/6 组**）：外部服务器新增 `allowedResources`（资源 URI 白名单，支持 `*` 结尾前缀通配，留空=全部）与 `allowedPrompts`（提示词名称白名单，留空=全部），规范化去重上限 200、编辑/导入保留；资源/提示词列表、读取/获取/补全、`/mcp-tools/resources|prompts` 聚合应用白名单并返回 `blocked`，未授权返回 403 `MCP_RESOURCE_NOT_ALLOWED`/`MCP_PROMPT_NOT_ALLOWED`，停用统一 409；新增 `GET /mcp-servers/:id/resource-templates`（`resources/templates/list`）、`POST /mcp-servers/:id/completion`（`completion/complete` 提示词参数补全）、`GET /mcp-tools/resource-templates`，测试缓存 `resourceTemplates`；网页表单新增资源/提示词白名单输入与编辑回填，卡片显示资源/提示词白名单计数，资源浏览面板展示资源模板。新增 `tests/e133-mcp-allowlist-check.py` 5/5 与 `tests/e133-mcp-ui-check.py` 6/6（0 console/page error），回归 E130 10/10 + 6/6、E131 5/5 + 5/5、E132 4/4 + 6/6、E96 5/5；均为项目自测，不是第三方安全审计。
- E132 MCP 增强（v2.1.0 星桥版维护，项目自测 **4/4 组 + 6/6 组**）：外部 MCP 每次工具调用（成功/工具 `isError`/上游异常/白名单拦截/停用拦截）在服务器记录 `recentCalls` 中保留最近 20 条摘要（时间、工具名、成功与否、耗时 ms、错误码/摘要，不保存参数与结果正文，编辑/停用保留历史）；`GET /mcp-servers` 返回 `recentCalls`，调用后网页自动刷新；「MCP 接入」面板新增资源/提示词/最近调用按钮，可展开浏览实时资源并读取内容、浏览提示词并填写 JSON 参数获取消息、查看最近调用表格。新增 `tests/e132-mcp-browse-check.py` 4/4 与 `tests/e132-mcp-ui-check.py` 6/6（0 console/page error），回归 E130 10/10 + 6/6、E131 5/5 + 5/5、E96 5/5；均为项目自测，不是第三方安全审计。
- E131 MCP 增强（v2.1.0 星桥版维护，项目自测 **5/5 组 + 5/5 组**）：修正 MCP `serverInfo.version` 与外部客户端版本为 2.1.0；`initialize` 增加 `completions` 能力；新增 `resources/templates/list`（`yunshu://file/{id}`、`yunshu://folder/{id}`）与 `yunshu://folder/<id>` 资源读取（`root` 表示根目录）；补全 `completion/complete`（按 id/文件名前缀补全文件 id，`share_file` 的 days 给出 1/3/7/30）；工具总数 29 → 33，新增 `yunshu_list_external_resources`、`yunshu_read_external_resource`、`yunshu_list_external_prompts`、`yunshu_get_external_prompt`；外部 MCP 客户端支持分页工具（并保留 annotations/outputSchema）、`resources/list`、`resources/read`、`prompts/list`、`prompts/get`，测试时缓存 capabilities/resources/prompts；外部服务器新增 `allowedTools` 白名单（空=全部）、`PATCH /mcp-servers/:id` 停用/启用、`GET /mcp-tools/resources`、`GET /mcp-tools/prompts`、`/mcp-servers/:id/resources|prompts` 系列接口，白名单外调用返回 403 `MCP_TOOL_NOT_ALLOWED`、停用调用返回 409 `MCP_SERVER_DISABLED`；网页「MCP 接入」新增编辑回填/自动重测、停用/启用、白名单输入、工具/资源/提示词计数与调用下拉过滤。新增 `tests/e131-mcp-enhance-check.py` 5/5 与 `tests/e131-mcp-ui-check.py` 5/5（0 console/page error），回归 E130 10/10、E96 5/5。均为项目自测，不是第三方安全审计。
- E130 MCP 双向支持作为 v2.1.0 星桥版（项目自测 **10/10 组 + 6/6 组**）：新增 `mcp.js`（零依赖 MCP 核心 + stdio 服务端 + HTTP Streamable 处理）与 `mcp-client.js`（HTTP/stdio 外部客户端），`server.js` 挂载 `POST /mcp`、`/mcp/info`、`/mcp-servers`、`/mcp-tools`，`index.html` 新增「MCP 接入」面板（服务端端点/复制配置/外部服务器添加、测试、调用、导入、删除、移动端底部弹层）。覆盖协议握手与错误码、文件读写/覆盖/二进制/版本/资源、移动/重命名/收藏、分享与撤销、回收站/永久删除确认、管理员与通用 API 边界、会话 CSRF、只读应用令牌、stdio 桥接、外部 HTTP/stdio 客户端、鉴权失败；新增 `tests/e130-mcp-check.py` 10/10 与 `tests/e130-mcp-ui-check.py` 6/6（0 console/page error）。均为项目自测，不是第三方安全审计。
- E126 可打断手势与性能/无障碍收口（项目自测 **5/5 组**，CI 全量脚本 81 个）：按 `interrupt-ui` / `gestures` / `animation-performance` / `apple-design` / `animate` 五个适用技能（`animate-expo` 为 RN 专用未套用）修复 E48 移动详情抽屉拖动直接写 `translate3d(0,0,0)` 覆盖 `translate(-50%)` 导致水平跳 195px、以及关闭中重抓后旧 settle 定时器仍关抽屉的问题（改读取 presentation x/y、全程保留 `baseX`、`settle` 会话可取消）；E62 快捷面板 `animation:none` + transition 入场/退场（220ms 后 hidden），1:1 下拉跟手、scrim 进度联动、上拉 rubber-band、90ms 速度窗口与 64–140px 距离阈值、关闭中 scrim `pointer-events:none` 而 sheet 可重抓、按钮 `.97`/100ms 按压；补齐 `prefers-reduced-transparency`、`prefers-contrast: more`（含保留 ink 深卡亮边）、reduced-motion 160ms opacity-only 与 `data-anim=off` 即时关闭；`tests/e126-interruptible-motion-check.py` 5 组 + `animation-plans/003-...md`（Verdict: Approve）。
- E125 动效连续性增强（项目自测 **4/4 组**，CI 全量脚本 80 个）：把 Toast 从 keyframes 改为可中断 CSS transition（`@starting-style` 入场 + 同侧 160ms 更短退出）；修正 E124 `rowIn` 的 forwards 终态锁死 `.tile:hover`/`:active` 的问题（改 `backwards`）；顶层侧栏视图切换按顺序补 130/220ms 方向 View Transition 并清理残留 E124 方向类；侧栏激活标记连续过渡；粗指针网格/行按压反馈（0.985 / 背景色）；官网工作流切换收紧为 140ms 容器淡入 + 240ms/0–78ms 子项错峰，FAQ 240ms/40ms + 300ms 高度；`tests/e125-motion-continuity-check.py` 4 组 + `animation-plans/002-...md`（Verdict: Approve）。
- E124 UI 动效全面升级（项目自测 **4/4 组**，CI 全量脚本 79 个）：按 Emil 动效技能完成只读审计、机会筛选、编排与审查（`animation-plans/`，Verdict: Approve），新增独立 E124 样式/脚本覆盖层：列表/网格 `rowIn` 收紧到 `240ms var(--ease)` 且首波前 8 项非均匀错峰（`0/30/55/75/90/105/120/130ms`，其余 130ms）；搜索浮层 `e124PopIn` 180ms 从右上角以 `scale(.96)` 展开；右键菜单 `transform-origin` 按钳制后的点击点计算；桌面抽屉与 ≤940px 移动侧栏统一 360ms `--ease-drawer`，移动遮罩 200ms 淡入淡出；按钮/胶囊/头像/面包屑/菜单项/搜索项统一 `scale:.97` 按压（按下 100ms、松开 160ms）；目录进入/返回使用方向 View Transition（新视图右/左 14px，旧视图 8px，140ms/240ms）；粗指针所有 hover 位移/旋转/扫光归零，reduced-motion 与 `data-anim=off` 禁用新动效；官网补齐按压、粗指针门控并修复 `.js .reveal.is-in` 压掉 `.f-card:hover` 抬升。新增 `tests/e124-motion-polish-check.py` 4 组（静态契约、桌面交互、触屏与降级、官网），改后连续 3 次 **4/4**；E48 **15/15**、E57-landing **6/6**、E68 **4/4**、E83 回归通过；未改后端与既有动效契约。
- E123 隔离文件缩略图写入、搜索与新建分享拦截（项目自测 **3/3 组**，CI 全量脚本 78 个）：隔离文件 `PUT /files/:id/thumb` 返回 409 `FILE_QUARANTINED`，不生成 `.thumb`、`hasThumb` 保持 false、`_rev` 不变；`GET /search` 不返回隔离文件（名称/路径/正文与 `includeTrashed=1` 均不命中），`/search/stats` 的 `eligibleTextFiles` 不计入隔离文件，隔离时若已有持久化索引立即同步清理该文件正文条目，`POST /search/reindex` 不再索引隔离文件；`POST /shares` 新建分享选中隔离文件或含隔离子项的文件夹、或更新已有分享加入隔离文件均返回 409 `FILE_QUARANTINED` 且不创建/不改写分享；健康文件缩略图、搜索摘要与访客读取分享保持正常。新增 `tests/e123-quarantine-thumb-search-share-check.py` 3 组；改前 **0/3**、改后连续 3 次 **3/3**；E122 4/4、E121 4/4、E120 4/4、E117 5/5、E80 4/4、E82 5/5、E47 20/20、E99 48/48、E100 44/44 回归通过。
- E122 隔离文件预览与历史版本内容拦截（项目自测 **4/4 组**，CI 全量脚本 77 个）：隔离文件的 `/files/:id/preview`（含文本/媒体预览）、`/files/:id/versions/:vid/content`（GET/HEAD）与 `/files/:id/versions/diff` 统一返回 409 `FILE_QUARANTINED`，不再返回 200 空文本/失效 contentUrl、历史版本字节或两个历史版本之间的 diff 文本；版本列表元数据仍可读（不含正文），恢复仍保持 409，以便从备份恢复后查阅历史版本。新增 `tests/e122-quarantine-preview-versions-check.py` 4 组；改前 **1/4**、改后连续 3 次 **4/4**；E120 4/4、E121 4/4、E117 5/5、E110 5/5、E62 10/10、E64 15/15、E67 4/4 回归通过。
- E121 文件夹与批量 ZIP 打包下载隔离文件拦截（项目自测 **4/4 组**，CI 全量脚本 76 个）：新增 `treeHasQuarantine(rootId, ownerId)` 递归判定文件夹子树隔离状态；`POST /zip` 选中隔离文件、混合选择或含隔离子项的文件夹返回 409 `FILE_QUARANTINED` 且不创建任务；`GET /zip/:zipId` 在输出前复核，若创建后子文件才隔离则返回 409 并删除该 zip 任务；`/files/:id/download` 文件夹直链同样在打包前返回 409，不再输出省略隔离文件的 ZIP；健康文件夹与健康批量 ZIP 仍完整输出。新增 `tests/e121-zip-quarantine-check.py` 4 组（POST 隔离/混合/文件夹拦截、ZIP 任务后置隔离 GET 409+任务失效、文件夹直链 409、健康 ZIP 完整）；改前 **1/4**、改后连续 3 次 **4/4**；E120 4/4、E114 4/4、E116 5/5、E110 5/5、E118 3/3、E86 4/4 回归通过。
- E120 隔离文件下载快照失效与新建下载拦截（项目自测 **4/4 组**，CI 全量脚本 75 个）：`downloadJobSourcesBlocked` 增加 `it.quarantine` 判定，隔离后 `/downloads` 懒清理取消引用隔离文件的旧任务并删除 payload，`/downloads/:id/content` 返回 409 不再输出隔离前快照字节；诊断隔离接口成功后按属主调用 `invalidateDownloadJobsForIds` 立即取消旧任务并清 payload；`buildDownloadPlan` 对隔离文件（含文件夹内隔离子项）返回 409 `FILE_QUARANTINED`，新建下载任务不创建。新增 `tests/e120-quarantine-download-snapshot-check.py` 4 组（单文件快照失效且不误伤健康任务、文件夹 ZIP 快照失效、新建单文件任务 409、新建文件夹任务 409）；改前 **0/4**、改后连续 3 次 **4/4**；E67 4/4、E114 4/4、E115 5/5、E117 5/5、E118 3/3、E119 5/5 回归通过。
- E119 上传完成回执与过期会话静默旧内容修复（项目自测 **5/5 组**，CI 全量脚本 74 个）：`POST /uploads/:id/complete` 在活动上传会话被 DELETE 取消、超时清理或丢失且目标文件已有旧内容时，不再回退返回 200 `recovered` 把旧内容当新上传成功；合并成功后保留 24 小时 completed 回执（`committedRevision`/`committedSize`/`committedHash`），仅当回执与当前 revision/内容匹配时对重复 complete 返回 200 `recovered`，否则 409 `UPLOAD_CONFLICT`；无会话返回 410 `UPLOAD_SESSION_EXPIRED`；已完成会话拒绝 PUT 分片并返回 409 `UPLOAD_COMPLETED`；上传初始化不把 completed 回执视为可续传，配额预留不重复计算已完成回执。新增 `tests/e119-upload-complete-receipt-check.py` 5 组（取消后 complete 410/旧内容不变、超时后 complete 410/旧内容不变、幂等重试 200 与分片 409、完成后新上传 resumed=false 且保留旧版本、完成后元数据变化旧 complete 409）；改前 **1/5**、改后连续 3 次 **5/5**；E110 5/5、E111 4/4、E112 2/2、E113 4/4、E115 5/5、E100 44/44、E114 4/4、E116 5/5、E117 5/5、E118 3/3、E86 4/4 回归通过。
- E118 下载入口直链与保存框回退（项目自测 **3/3 组**，CI 全量脚本 73 个）：E30 对 `e10Download` 的覆盖不再把文件行“下载”改成仅入队，而是继续调用原文件直链 `/files/:id/content?download=1` 触发浏览器下载；下载任务面板“下载 / 继续”在 `showSaveFilePicker` 不可用（非函数）或调用抛 `SecurityError` 等非 `AbortError` 异常时自动 `openNative` 回退普通直链下载，用户主动取消保存框仍保持取消。新增 `tests/e118-download-fallback-check.py` Playwright 3 组：文件行直链下载且不 POST `/downloads`、picker API 不可用回退、picker 抛 `SecurityError` 回退；改前 **0/3**、改后连续 3 次 **3/3**；E117 5/5、E86 4/4、E61 14/14 回归通过。
- E117 分享在线编辑隔离与限速（项目自测 **5/5 组**，CI 全量脚本 72 个）：`PUT /s/:slug/content/:id` 在锁内检查 `rec.quarantine`，隔离文件返回 409 `FILE_QUARANTINED`，不写回 blob、不生成版本；分享编辑覆盖内容后调用 `dropThumbOnContentChange()` 清理旧缩略图（`hasThumb=false`、GET thumb 404），隔离文件时同样删除旧缩略图且缩略图路由拒绝隔离文件；新增 `shareEditHits` 按 IP 限速 30 次/分钟（第 31 次返回 429 `EDIT_RATE_LIMITED` 且不改变内容），定时清理过期键。新增 `tests/e117-share-edit-boundary-check.py` 覆盖隔离编辑阻断、缩略图清理、限速、If-Match/回收站父目录/暂停恢复与评论回复/投递台账边界；改前 **2/5**、改后连续 3 次 **5/5**；`node --check server.js` 通过；E116 5/5、E115 5/5、E100 44/44、E66 12/12、E80 留言 3/3、E54 10/10、E79 5/5、E82 5/5、E47 20/20 回归通过。
- E116 分享/投递权限失效联动（项目自测 **5/5 组**，CI 全量脚本 71 个）：`shareValid()` 统一校验属主账户存在且未停用，成员停用后其下载/投递分享立即 404、重新启用恢复，删除成员时 `purgeOwnerShares()` 清理其分享与统计且旧投递不再写入已删除账户目录；投递分享的 `/s/:slug/content/:id`（GET/HEAD）返回 403 `DROP_NO_CONTENT`，下载分享改为投递后旧内容链接同步失效；`sharePath()` 只保留共享根内相对路径，嵌套目录/文件分享的 JSON path 与 ZIP 条目不再泄露私有祖先目录名；分享打包在锁内复核 live 状态，并发暂停/撤销/改投递不再继续输出 ZIP；分享内容路由补齐 HEAD。新增 `tests/e116-share-permission-check.py` 覆盖暂停/改码/移出/回收站/撤销即时失效、投递内容隔离、成员停用恢复与删除清理、嵌套路径相对化；改前 **1/5**、改后连续多次 **5/5**；`node --check server.js` 通过；E115 5/5、E114 4/4、E80 4/4、E54 10/10、E79 5/5、E82 5/5、E47 20/20 回归通过。
- E115 队列跨重启与恢复一致性（项目自测 **5/5 组**，CI 全量脚本 70 个）：断点上传在真实进程重启后重新初始化返回 `resumed` 与已校验分片 `received`，补齐分片合并内容一致；下载队列记录 owner 合法性，启动加载时剔除不存在账户的遗留任务与 payload，`preparing` 崩溃自动重新生成快照，`downloading` 重启回落 `ready` 保持原校验值与 Range；统一取消路径 `cancelDownloadJobForSource()` + `removeDownloadPayload()` 清理 payload/.tmp，`pause` 清空待确认区间、`DELETE` 取消后旧 ack 409、`failed` 状态旧 ack 不能把任务改回 `ready`、`retry` 清空旧 pendingRanges；活动下载流响应回调通过 `saveDownloadJobsForJob()` 校验任务仍在队列中，整库导入清空队列后旧流 close/finish 不再重建 `download-jobs.json`；删除成员账户调用 `cleanupOwnerRuntimeState()` 清理其下载任务/payload、断点上传 manifest/分片与 zip 任务，管理员与其他成员队列不受影响。新增 `tests/e115-queue-restart-consistency-check.py` 覆盖上传跨重启、下载跨重启与孤儿清理、ack 生命周期、活动下载流下整库导入、成员删除隔离清理；修复前 **1/5**（仅上传重启通过，其余 4 组修复点失败）、修复后连续 3 次 **5/5**；`node --check server.js` 通过；E114 4/4、E113 4/4、E112 2/2、E111 4/4、E110 5/5、E109 4/4、E108 4/4、E82 5/5、E47 20/20 回归通过。
- E114 回收站祖先隔离与下载快照失效（项目自测 **4/4 组**，CI 全量脚本 69 个）：保留 E82「文件夹进回收站不级联改写子项 trashed」语义，新增 `trashAncestorBlocked()`/`trashBlocked()` 按祖先链拦截回收站子树中的后代：子文件按 id 直链的 content/download/preview/thumb/版本列表与版本内容/版本 diff/秒传/分片上传/上传完成/在线编辑/版本恢复/缩略图上传/重命名/移动/新建子项/批量 move 与 rename/收集移除均被拒绝（GET 404，写入 409 `IN_TRASH`）；分享列表与访客内容/打包、搜索默认结果、AI 摘要、压缩包预览、打包任务、下载任务创建、审批创建与共享库读取均跳过或拒绝隐藏子项；恢复父文件夹后子项访问恢复。下载快照新增 `downloadJobSourcesBlocked()`/`pruneInvalidDownloadJobs()`/`invalidateDownloadJobsForIds()`：文件夹或子文件移入回收站、批量覆盖、收集移除、永久删除或 `deleteTree` 递归删除时，引用该源的下载任务立即标记 `cancelled`、销毁活动响应、删除 payload 与临时文件；`/downloads` 入口懒清理旧版本遗留的失效快照，恢复父文件夹不会复活旧任务。新增 `tests/e114-trash-descendant-snapshot-check.py` 覆盖祖先隔离与恢复、分享隔离、搜索/AI/打包/下载创建/批量移动拦截、下载快照回收站与永久删除失效；改前备份 **0/4**、修复后连续 3 次 **4/4**，E113 4/4、E112 2/2、E111 4/4、E110 5/5、E109 4/4、E104 3/3、E82、E61 14/14、E53 9/9、E81 4/4、E64 15/15、E74 6/6、E47 20/20 回归通过。
- E113 上传失败恢复与完成后本地态收尾（项目自测 **4/4 组**，CI 全量脚本 68 个）：可重试网络/5xx/429 失败保留新建上传占位、本地 DB 项、`blob:` URL 与 E43 IndexedDB 快照，失败队列项保留并提供「重试」按钮，解除故障后同一对象直接续传或刷新页面自动恢复；永久性 400 失败删除占位时同步清理快照；上传成功后通过 `e16FinalizeLocal()` 把 `blobUrl` 切回服务端内容地址并清除 `_e43Restored`/`_e16Paused`/`_uploadId`，避免远端更新后继续显示旧本地 Blob，秒传与分片完成均清理 E43 快照；启动恢复若发现当前页面已持有同一任务的上传控制态或活跃队列项则跳过，避免重复队列项与同文件并发上传。新增 `tests/e113-upload-recovery-lifecycle-check.py` 覆盖完成态远端更新、同页重试、刷新恢复与永久失败清理；改前 **0/4**、改后连续 3 次 **4/4**，E112 2/2、E111 4/4、E110 5/5、E109 4/4、E104 3/3 回归通过。
- E112 待重试/暂停上传本地文件保留（项目自测 **2/2 组**，CI 全量脚本 67 个）：`e10Pull` 合并服务端新元数据时，对仍持有 `blob:` 本地待传 URL、未完成上传控制态 `_e16Ctl` 或 E43 恢复标记的本地项，保留同一 DB 对象、`blobUrl` 与运行时字段并用服务端字段合并更新，不再整体替换导致待重试上传丢本地文件、改传服务端旧内容或暂停上传丢失控制态；E16 上传 `finally` 标记 `ctl.done`。新增 `tests/e112-pending-upload-pull-check.py` 覆盖：① 秒传/上传 409 刷新后再拉取，同一对象/blobUrl/`_e16Ctl` 保留，不重建 Blob 直接重试成功且内容为本地新 Blob、etag/revision/size 回写；② 暂停上传期间远端改名+e10Pull 后对象/blobUrl/`_e16Paused` 保留，解除暂停用合并后的新 etag 直接续传完成且无冲突副本。改前 **0/2**、改后连续 3 次 **2/2**，E111 4/4、E110 5/5、E109 4/4、E104 3/3 回归通过。
- E111 前端并发冲突与反向代理上传下载复核（项目自测 **4/4 组**，CI 全量脚本 66 个）：`POST /uploads/check` 支持 `If-Match`，陈旧 ETag 返回 `409 UPLOAD_CONFLICT` 并附 `current`，秒传成功响应回传 `etag`/`revision` 与 `ETag` 头；前端 E16 同步 PATCH 与上传/秒传初始化携带 `If-Match`，回写 `etag`/`revision`，处理 `SYNC_CONFLICT`（刷新当前版本并保留冲突副本）与 `UPLOAD_CONFLICT`（刷新版本信息、不覆盖云端内容、保留占位并可重试），成功上传/秒传回写 `hasContent`/`size`/`modified`；`e10Clean` 不再把 `_e16Ctl`/`_uploadId` 等运行时字段带入同步载荷与快照，消除上传期间误触发 PATCH 冲突副本。新增 `tests/e111-upload-sync-proxy-check.py` 覆盖秒传 If-Match 冲突与响应一致性、浏览器端连续改名/冲突副本/etag 回写、秒传与 1.1MiB 分片冲突刷新重试及元数据回写、真实本地 HTTP 反向代理（Host 改写 + 公网 Origin + `trustedOrigins`）下 2MiB+ 文件 5 片续传/冲突保护/206 Range/HEAD/完整 SHA 下载；改前 1/4、改后连续多次 4/4，E110/E109/E104 回归通过。
- E110 上传/下载链路全面排障（项目自测 **5/5 组**，CI 全量脚本 65 个）：修复 `serveBlob()` 对 `Range: bytes=-0` 生成 start>end 非法区间导致误报 404/200、空文件任意 Range 未返回 416；`GET /files/:id/download`、文件夹 ZIP、历史版本内容与 `/files/:id/zip` 压缩包预览均拒绝已进回收站项目（404）；回收站中的文件禁止分片上传初始化/分片/合并、秒传与版本恢复（409 `IN_TRASH`）；上传覆盖、秒传、版本恢复、在线编辑与 WebDAV PUT 替换内容后清除旧缩略图。新增 `tests/e110-upload-download-check.py` 覆盖 Range/条件请求/0 字节文件、分片续传/篡改/指纹/覆盖版本、回收站边界、秒传与缩略图、下载快照队列。
- E109 反向代理可信来源 CSRF 适配（项目自测 **4/4 组**，CI 全量脚本 64 个）：新增 `trustedOrigins` 配置（字符串数组，可写完整 URL 或裸主机名；环境变量 `YUNSHU_TRUSTED_ORIGINS` 逗号分隔）；Cookie 会话写请求的 Origin/Referer 主机与请求 Host 或可信来源之一匹配即通过，未列入来源仍返回 403，不信任任意 `X-Forwarded-Host`。用于反向代理改写 Host 头的部署（例如公网域名转发到内部端口）：在 `config.json` 增加 `"trustedOrigins": ["https://你的公网域名"]` 后重启。新增 `tests/e109-csrf-trusted-origins-check.py`：未配置时复现 403 origin mismatch、配置后 POST/PATCH 成功、恶意 Origin/`Origin:null`+跨站仍 403、仅 Referer/多来源/裸主机名与 env 配置生效。
- E108 整库导入后运行时任务清理（项目自测 **4/4 组**，CI 全量脚本 64 个）：`POST /import` 成功后新增 `cleanupImportRuntimeState()`，删除旧断点上传的 `*.upload.json`/`*.part.*` 并清空 `uploads`；销毁活动下载响应、标记旧任务取消、删除 `tmp/download-*.payload` 与 `download-jobs.json`；清空 `zipJobs` 与 `zip-jobs.json`；清空 `davLocks` 并持久化；标记远端下载控制块中止并销毁请求；清空 `e62DupCache`；响应返回 `clearedRuntime` 计数。新增 `tests/e108-import-runtime-state-check.py`：导入前生成下载快照、打包任务与断点上传，导入后旧下载内容 404 且 payload/清单删除、旧上传 manifest/分片删除且 complete 404、旧 zip 任务 404、仅恢复文件可列出并可重新生成下载读回正确内容。
- E107 整库导入后成员会话撤销（项目自测 **4/4 组**，CI 全量脚本 64 个）：`POST /import` 整库替换成功后调用新增的 `revokeNonAdminSessions()` 撤销 `auth-state.json` 中全部非管理员成员会话（响应返回 `revokedSessions` 计数，当前管理员会话保留），避免被删除账户的旧会话继续访问孤儿空间，或成员被降级后仍沿用登录时快照的旧角色；`sessionOf()` 同步清理账户已不存在或被禁用的孤儿会话。新增 `tests/e107-import-session-revoke-check.py`：隔离临时服务验证导入删除旧成员后旧会话 401 且备份内成员可用备份密码重新登录、管理员会话仍有效可列文件与导出、同 userId 从 editor 降级为 viewer 后旧会话 401 且重新登录为 viewer 写入返回 403、已删除账户旧凭据与错误密码均无法登录。
- E106 备份校验清单与版本内容校验（项目自测 **4/4 组**，CI 全量脚本 64 个）：`GET /export` 新增 `backup-manifest.json`，异步记录 `db.json`、`blobs/*`、`versions/*`、`vault/*` 每个归档文件的大小与 SHA-256；`POST /import` 识别并校验清单，缺清单文件、清单外多余归档文件、大小或哈希不一致均 400 并清理暂存；无清单的旧备份仍走原有结构/大小/hashIndex 校验。新增 `tests/e106-backup-manifest-check.py`：核对真实导出清单覆盖范围与逐文件哈希、同大小篡改历史版本 blob 与篡改 db.json 被拒绝且目标不变、缺清单文件/清单外多余文件被拒绝、带清单合法备份恢复当前内容与历史版本、无清单旧备份兼容导入且清单不会作为用户文件出现。清单用于发现传输损坏或误改，不是数字签名或防伪造认证；均为项目自测，不是第三方审计。
- E105 整库导入哈希完整性校验（项目自测 **4/4 组**，CI 全量脚本 64 个）：`POST /import` 在移动暂存文件前按 `hashIndex` 对每个已索引文件计算 SHA-256，内容与索引不一致或无法读取时返回 400 并清理暂存，跨空间前缀条目继续丢弃。新增 `tests/e105-import-integrity-check.py`：同大小篡改 blob、伪造 hashIndex 的备份均被 400 拒绝且目标文件和哈希索引不变；合法真实导出备份导入后哈希索引保留、同内容秒传仍命中；伪造其他成员空间前缀的哈希条目被丢弃，恢复的管理员文件不会被成员空间秒传命中。均为项目自测，不是第三方审计。
- E104 后台导入安全确认与恢复后行为回归（项目自测 **3/3 组**，CI 全量脚本 60 个）：后台「导入数据」选中备份文件后先弹出确认，说明将整库替换所有成员空间的文件、历史版本、账户、分享、保险箱与业务数据且不可撤销、建议先导出当前备份；取消不发任何 `/import` 请求，确认后才上传。英文界面确认文案与导出说明英文译文同步修正。新增 `tests/e104-restore-ux-behavior-check.py`：真实导出 zip 经后台 UI 取消/确认导入并验证 toast、自动刷新与恢复数据；恢复后验证只读 API 令牌可读不可写且不能列令牌/后台空间、DAV 应用密码 `PROPFIND /dav/` 207 并读取恢复文件、TOTP 成员用恢复码登录且恢复码余量保留、管理员导出响应 `Cache-Control: no-store`、普通成员与只读令牌导出/导入均 403；损坏备份经 UI 导入提示失败、不自动刷新且当前数据保持不变。均为项目自测，不是第三方审计。
- E103 备份恢复与全量 CI 分片增强（项目自测 **4/4 组**，CI 改为 4 分片矩阵运行 `tests/` 下全部 `.py/.js` 脚本）：`GET /export` 补齐 `vault/` 保险箱密文，`POST /import` 用 `normalizeDatabase()` 保留原备份中的标签、活动记录、通知、团队组、共享库、审批、分享统计/策略、TOTP/Passkey/API 令牌等全部元数据，并按备份结构校验/整体替换保险箱密文（旧备份无保险箱字段时保留本机保险箱）；修复导入校验拒绝邮箱型成员账户、以及客户端中途断开时 `res.once('finish')` 访问空 `req.socket` 导致 Node 进程崩溃的问题。新增 `tests/e103-backup-restore-concurrency-check.py`：用真实 API 种子（成员/文件夹/文件/版本/回收站/分享留言/团队库/审批/通知/标签/保险箱）→ 后台设置面板真实下载导出 zip → 全新服务导入 → 逐项核对元数据、内容 SHA、版本、保险箱解锁与重启持久化；验证缺 blob、缺保险箱密文、夹带未引用密文、损坏保险箱元数据、非 zip、截断 zip 均被 400 拒绝且目标现有数据/保险箱不受损；并做 8 线程 × 10 个 16 KB 文件的并发上传基准（同时并发读取，80/80 成功、内容/DB 完整、0 读取错误，本机实测约 3.6–3.8 文件/秒、p50 约 2 秒——仅为单机当前环境观测，不是生产压测结论）。`.github/workflows/ci.yml` 的 `browser-regression` 升级为 4 分片 `full-regression` 矩阵，按模 4 不重不漏运行 `tests/` 下全部脚本（E106 起为 61 个）（安装 Playwright 1.64.1 + pdfplumber 0.11.9）。均为项目自测，不是第三方审计。
- E102 全站巡检补强（项目自测 **5/5 组**，CI 以独立 `browser-regression` 任务运行真实浏览器回归）：修复 `?share=` 分享访客页在 E86 `publicMode86()` 中被当作已登录页面而请求 `/transfer/policy` 产生 401 的问题；修复带提取码分享页的前置无码请求被计入 IP 限流导致连续打开多个加密分享被 429 误拦的问题；新增 `tests/e102-all-panels-check.py` 用真实 API 种子数据在桌面与 390×844 移动端逐项巡检 19 个导航与关键弹层（0 console/page error、0 4xx/5xx、0 意外写入、无横向溢出、内容与真实数据一致），并断言分享访客页/公共投递版不请求账户接口；`tests/e93-real-data-check.py` 路径改为相对，CI 新增 Playwright Chromium 浏览器回归任务运行 E48/E52/E53/E61/E62/E93/E94/E95/E101/E102。均为项目自测，不是第三方审计。
- E101 真实数据全量核查（项目自测 **3/3 组**，CI 以静态+API 模式运行）：服务端统一旧版 `kind:file` 条目的有效类型（扩展名 + MIME），`/files`、`/storage/overview`、`/admin/stats`、自动标签共用同一口径；`/storage/overview` 新增保险箱占用，`/admin/stats` 的已用量包含历史版本/回收站/保险箱并单列差额；后台空间/成员区分活跃文件与文件夹数量；前端卷首/卷宗/视图“已分享”改读真实 `/shares` 活跃分享，分享面板移除假协作者、搜索提示移除假用户名；修复旧版 `kind:file` 图片/文档带规范化类型更新时被误判为修改类型的问题。均为项目自测，不是第三方审计。
- E86 传输中心 3.0：**4/4**；回归 E78 **13/13**、E79 远程下载 2.0 **8/8**、E85 **3/3**、E83 **4/4**、E84 **4/4**、E55 **10/10 且无 429**。
- E85 调阅台 2.0：**3/3**；E84 通知中心 2.0：**4/4**；E83 界面动效 2.0：**4/4**；E82 回收站 2.0：**5/5**；E81 文件审批中心：**4/4**。
- E80 分享治理 / 留言回复 / 审计中心：**4/4 + 3/3 + 4/4**；E79 Passkey / 远程下载 2.0 / 投递收集 2.0 / 版本时光机 2.0：**3/3 + 8/8 + 5/5 + 5/5**。
- E78 传输内核与 WebDAV 2.0：**13/13**；E75 远程下载：**8/8**；E62 日志：**4/4**；E56 官网托管：**12/12**；E57 官网动效：**6/6**。
- E87 文档与官网同步：**4/4**（README 本地链接/展示图全部可达、官网中英文切换、手机 390×844 与公共版边界、reduced-motion）。
- E88 v2.0.0 最终版：**4/4**（`/health` release 元数据、最终版官网标识与 FAQ、发布说明 PDF 与源码包逐文件哈希对版）；回归 E87 **4/4**、E56 **12/12**、E57 **6/6**。
- `index.html` 59 段内联脚本 `new Function` 编译 0 错误；`node --check server.js` 通过；`node tools/e42-data-guard.js verify ./data` 返回 `issues: []`。

## 边界

- 本项目未经第三方安全审计、渗透测试、长稳压测或完整真实设备矩阵验证；`tests/` 中的项目自测不等于生产级安全保证或 SLA。
- 功能项多不等于成熟度等同于商业网盘：协同编辑是轻量在线协作提醒，不是 CRDT/OT 冲突合并；Passkey / TOTP / Resend / Turnstile 依赖实际部署配置（本地测试使用 stub / 本地源站），启用前请按自身环境验证；升级或公开部署前请备份并自行复核。
- 对外发布请放在 HTTPS 反向代理之后；不要直接暴露明文端口。
- 公共投递版是匿名的：拿到地址的人可以上传、重命名、删除公共空间文件，不要放敏感资料。
- 公共版不开放 `/transfer/*`、远程下载、下载队列、账户模块、后台、导出与 WebDAV；传输中心仅本机保存策略并只显示上传任务。
- 真实 Resend 发信、线上 Turnstile 与外部隧道速度需要在各自环境配置后验证；本地测试使用 stub / 本地源站。
- 应用层空间隔离不等于磁盘加密；管理员仍拥有服务器文件系统权限。私人保险箱单独使用 AES-256-GCM 静态加密，但主密码丢失无法恢复。整库导出/导入是管理员级单机备份恢复：包含账户、全部空间文件/历史版本/保险箱密文与业务元数据，不包含 `config.json` 系统配置、运行日志与会话状态；导入是整库替换，恢复前请先自行留存当前导出。
- 剪贴板仅在用户主动粘贴事件中读取系统剪贴板内容，不后台读取；纯文本粘贴生成 `.txt` 不做扩展名解析。
- 当前源码未实现 FTP / S3 / BT、原生桌面/手机同步客户端或跨设备传输队列同步；最终版 v2.0.0 聚焦单机自托管场景；GitHub Release v2.0.0 与 `docs/releases/` 提供同一份最终版源码包与发布说明 PDF。

## 文档

- [配置指南](docs/配置指南.md)
- [部署指南](docs/部署指南.md)
- [文档索引](docs/README.md)
- [双版本部署说明](README-双版本.md)
- [最终版发布说明（PDF）](docs/云枢网盘-v2.0.0-最终版发布说明.pdf)
- [v2.2.0 主题工坊版发布说明](docs/RELEASE_v2.2.0.md)
- [v2.0.0 发布说明](docs/RELEASE_v2.0.0.md)
- [更新日志（E20–E145）](CHANGELOG.md)
- [安全策略与漏洞披露](SECURITY.md)
- [贡献指南](CONTRIBUTING.md)
- [结构治理评估（E98）](docs/REFACTOR_ASSESSMENT.md)
- [官网宣传页源码](landing.html)
- [验收测试目录](tests/)

## 常见搜索与适用场景

> 说明：以下搜索场景与关键词仅用于检索和说明已实现的功能范围，**不代表与任何竞品等价、兼容或性能对比背书**；其中“替代”仅指轻量自托管选型参考，请以当前源码、`tests/` 与边界说明为准。

- **自建私有云盘 / 自托管网盘 / 开源个人网盘**：账户空间版 + 公共投递版，Node.js ≥ 18 单机即可运行，适合家庭 NAS、homelab、小团队文件服务器。
- **Node.js 零依赖网盘 / 无数据库文件服务器 / 轻量网盘**：不需要 npm install、数据库、Redis 或前端构建；单文件前端 `index.html` + 单文件后端 `server.js`。
- **WebDAV 网盘 / WebDAV 文件服务器**：账户版支持 WebDAV 2.0、应用专用密码 / API 令牌、配额、并发分片上传与 Range 下载，可挂载到 Windows、macOS、Android 或 NAS 客户端。
- **大文件分享 / 大文件传输 / 访客上传 / 投递箱 / 局域网文件共享**：支持断点续传、上传队列、提取码、有效期、访问上限、访客留言回复、投递收集 2.0 与整包 ZIP 流式下载。
- **Nextcloud / Seafile / Cloudreve / 阿里云盘 / Google Drive / Dropbox 的轻量自托管替代选型**：云枢聚焦零依赖单机自托管、单文件前端与双版本治理；不提供原生桌面/手机同步客户端、S3/OSS/COS/OneDrive 多云存储适配或 BT 下载，选型前请核对边界。
- **带审批、审计、回收站、通知、版本历史的团队网盘**：1–5 人顺序文件审批、审计中心、回收站 2.0、通知中心 2.0、团队空间、版本时光机 2.0 与流转账本。
- **中文界面 / 中英文切换 / 离线 PWA / 手机适配的私有云盘**：桌面与手机 390×844 布局、六套主题装帧（纸本 / 夜读 / 青瓷 / 蓝晒 / 秋藏 / 紫檀）与跟随系统、离线 PWA 静态外壳与全局中英文切换。

## 关键词 / Search keywords

**中文关键词（按场景分类）**

- **产品与部署**：私有云盘、自托管网盘、自建网盘、开源网盘、开源私有云、个人网盘、个人云盘、家庭 NAS、NAS 网盘、homelab 文件存储、局域网文件共享、文件服务器、本地部署、数据自主、零依赖网盘、无数据库网盘、Node.js 网盘、Node.js 文件服务器、轻量网盘、双版本网盘、私有云、Apache-2.0 开源协议。
- **传输与分享**：WebDAV 网盘、WebDAV 文件服务器、WebDAV 2.0、大文件传输、大文件分享、文件分享链接、提取码分享、有效期分享、访客上传、投递箱、投递收集、访客留言、断点续传、上传队列、下载队列、远程下载、传输中心、实时吞吐、传输限速、上传并发、分片上传、Range 下载、秒传去重、整包 ZIP 下载。
- **安全与治理**：文件审批、顺序审批、通知中心、审计中心、流转账本、回收站、版本历史、版本对比、版本时光机、团队空间、共享库、文件锁、Passkey、无密码登录、TOTP 双因素、两步验证、应用专用密码、API 令牌、私人保险箱、AES-256-GCM、scrypt、数据守护、备份恢复、完整性检查、管理员诊断。
- **文档与体验**：在线文档、Markdown 编辑器、协同编辑、文档模板、媒体中心、照片灯箱、回忆幻灯片、调阅台、全局搜索、⌘K、中英文切换、中文界面、暗色夜读、离线 PWA、PWA、响应式布局、手机适配、纸本档案美学、官网宣传页。
- **替代选型（轻量自托管参考，非等价）**：Nextcloud 轻量替代、Seafile 替代、Cloudreve 替代、ownCloud 替代、阿里云盘替代、百度网盘替代、Google Drive 替代、Dropbox 替代。
- **边界说明**：不含原生桌面/手机同步客户端、S3/OSS/COS/OneDrive 多云存储适配、BT/FTP/S3 下载或视频转码；关键词仅描述已实现能力与适用选型。

**English keywords (by category)**

- **Product & deployment**: self-hosted cloud drive, self-hosted cloud storage, private cloud, private cloud storage, personal cloud, personal cloud storage, open-source cloud drive, open-source file server, home NAS, NAS alternative, homelab, homelab file server, LAN file sharing, on-premise cloud, local deployment, data ownership, zero-dependency cloud drive, zero-dependency file server, no database file server, Node.js cloud drive, Node.js file server, lightweight cloud drive, dual-edition cloud drive, Apache-2.0.
- **Transfer & sharing**: WebDAV server, WebDAV cloud drive, WebDAV 2.0, large file transfer, large file sharing, file share link, extraction code, expiry link, guest upload, drop box, drop collection, guest comments, resumable upload, upload queue, download queue, remote download, transfer center, live throughput, bandwidth limit, upload concurrency, multipart upload, Range download, deduplication, streaming ZIP download.
- **Security & governance**: file approvals, sequential approvals, notification center, audit center, activity ledger, trash center, version history, version compare, version time machine, team spaces, shared library, file lock, Passkey, passwordless login, TOTP, 2FA, two-factor authentication, app-specific password, API token, private vault, AES-256-GCM, scrypt, data guard, backup restore, integrity check, admin diagnostics.
- **Docs & UX**: online documents, Markdown editor, collaborative editing, document templates, media center, photo lightbox, memories slideshow, command palette, global search, Cmd+K, Chinese/English switch, Chinese interface, dark reading mode, offline PWA, PWA, responsive layout, mobile friendly, paper-archive aesthetic, landing page.
- **Alternative evaluation (lightweight self-hosted reference, not equivalent)**: Nextcloud alternative, Seafile alternative, Cloudreve alternative, ownCloud alternative, Aliyun Drive alternative, Baidu Netdisk alternative, Google Drive alternative, Dropbox alternative.
- **Boundaries**: no native desktop/mobile sync clients, no S3/OSS/COS/OneDrive storage adapters, no BT/FTP/S3 downloads, no video transcoding; keywords describe implemented capabilities and selection scenarios only.

## 开源协议

本项目使用 [Apache License 2.0](LICENSE)。版权声明见 [NOTICE](NOTICE)。
