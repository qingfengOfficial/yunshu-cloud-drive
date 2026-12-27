**简体中文** | [English](README.en.md)

![云枢网盘 · 官网宣传页](docs/assets/yunshu-promo-real.png)

# 云枢网盘 · Yunshu Drive

**Yunshu Drive** 是一套开源、零依赖、可自托管的私有云盘与个人云存储服务，使用 Node.js 编写。同一套后端与单文件前端拆成「账户空间版」与「公共投递版」两个版本，覆盖文件管理、传输中心 3.0、全文检索、访客分享、文档工作台、协作治理、通知审批、安全中心与离线 PWA。

- **账户空间版**：必须登录；管理员 / 成员独立空间、配额、角色权限、回收站、分享、WebDAV 2.0、审批、通知、审计与安全中心。
- **公共投递版**：匿名上传 / 下载的公共空间；不开放后台、导出、WebDAV、账户模块与远程下载。
- **零依赖**：只需要 Node.js ≥ 18，不需要数据库、Redis 或 npm install；前端单文件 `index.html`（59 段内联脚本）与官网单文件 `landing.html`。
- **一键运行**：`start-account.sh` / `start-public.sh` / `start-both.sh` 启动双版本，`ensure-up.sh` 健康检查并恢复服务。
- **官网宣传页**：两版公开托管单文件 `landing.html`，支持中英文切换、桌面与手机适配、打印级纸本档案美学与零外链。

当前版本：**v2.2.0 主题工坊版（功能基线 E145，2026-12-27）**。主题升级为四套独立设计语言——**纸本档案 / 拂晓（Fluent 2）/ 液态玻璃 / 印刷粗野**：不只换配色，版式、字体、圆角、边框、阴影、密度与动效一起切换。主题工坊提供 4 张布局预览卡与纸本 8 纸色（含跟随系统），悬停预览、点击应用，设置抽屉与调阅台同源；四套设计语言已覆盖全部次级面板与独立业务模块，并叠加动效与过渡增强层（皮肤节奏 token、主题切换材质形变、缺失入场与按压缩放回弹，支持 `prefers-reduced-motion` / `data-anim=off` 降级）。MCP 双向支持、WebDAV 2.0、传输中心、协作与安全治理能力延续。

**v2.0.0 最终版**是 2026-12-19 的历史发布打包名（E88，Apache-2.0 许可证），**不代表功能冻结**；当前源码已包含之后的维护修复与安全加固，最新摘要见 [`CHANGELOG.md`](CHANGELOG.md) 与 [v2.2.0 发布说明](docs/RELEASE_v2.2.0.md)。历史 v2.0.0 最终版说明见 [最终版发布说明（PDF）](docs/云枢网盘-v2.0.0-最终版发布说明.pdf)。下文功能描述对应当前源码实现范围，测试范围与局限见「项目自测与验证边界」。

## 功能

- **账号页与个人中心**：未登录双栏「档案馆入口」、密码可见切换、四模式登录标签、Passkey 无密码登录、TOTP 双因素与恢复码、设备会话与安全通知；个人档案卡、收藏、标签、版本记录与私人保险箱。
- **文件、卷宗与媒体**：卷宗摘要、照片瀑布流、媒体中心（月份时间线、图片/视频筛选、缩放灯箱）、相册回忆全屏幻灯片；图片 / 视频 / 音频 / Markdown / 文本 / ZIP 目录先预览再下载。
- **传输中心 3.0**：统一面板聚合上传队列、`/downloads` 下载任务与 `/remote` 远程任务；实时吞吐数字与 32 次采样 SVG 折线、近 7 日统计与传输历史；账户级策略保存上传并发（1–6 路）、平均限速、下载并发（1–4 路）与远程默认连接（1/2/4 路），保存后同步上传、下载分片并发与远程新建任务。支持断点续传、Range、同名冲突处理与暂停/继续/取消/重试。
- **远程下载 2.0**：后台队列、1–4 路并发 Range 分段、暂停恢复、平均限速、定时启动、失败自动重试与归档子文件夹；内置 SSRF 防护与内容变化重下。
- **搜索与调阅台 2.0**：名称 / 路径 / 正文统一检索、作用域跟随视图与持久化全文索引；`⌘/Ctrl+K` 调阅台聚合文件、分享、留言、审批、通知与回收站，支持作用域胶囊、正文摘要高亮、最近使用与模块指令；本地 TF-IDF 智能查阅提供提取式摘要与原文问答。
- **访客分享与投递**：文件分享、投递收集 2.0、访问上限、提取码、有效期、访客留言与回复、整包 ZIP 流式下载；访客可在线编辑文本并处理版本冲突；分享管理中心支持暂停/恢复、续期、改提取码、事件统计与撤销。
- **协作与治理**：通知中心 2.0（筛选、搜索、批量已读/删除、深链跳转）、文件审批中心（1–5 人顺序审批、催办、撤销、过期）、团队空间（用户组、共享库、文件锁）、流转账本与审计中心（筛选、分页、CSV 导出）；回收站 2.0 提供到期倒计时、冲突恢复与彻底清理。
- **在线文档与协同**：在线 Markdown / 文本文档创作与编辑、模板、大纲、查找替换、导出 HTML/打印；协同房间显示在线成员、光标行号与远端更新提醒，保存自动生成历史版本，版本时光机支持备注、标签、锁定与任意版本对比。
- **MCP 双向支持**：云枢作为 MCP 服务端（Streamable HTTP `POST /mcp` 与 stdio 桥接 `node mcp.js`，33 个工具 + Resources/Prompts/资源模板/参数补全），复用现有鉴权、权限、配额、隔离与回收站规则；同时作为 MCP 客户端，在「MCP 接入」面板配置、测试、调用外部 HTTP/stdio MCP 服务器，支持工具/资源/提示词白名单、最近调用历史与命名调用预设。管理外部服务器仅管理员可用，应用专用密码受原有作用域限制。详见 [MCP 支持指南](docs/MCP支持.md)。
- **传输内核与 WebDAV 2.0**：应用专用密码 / API 令牌（`ys_` 一次性展示、SHA-256 存储、作用域读写与撤销）、WebDAV 配额与并发分片上传、Range 下载、秒传去重与数据守护（verify / backup / restore）。
- **安全与可靠性**：AES-256-GCM 私人保险箱、管理员诊断中心、空间完整性检查、原子落盘、共享数据库写锁、上传提交恢复；共享含提取码、访问计数与防缓存响应头。
- **动效、适配与离线**：全局微交互与弹窗入场、可打断过渡与按压缩放回弹；`prefers-reduced-motion` 与 `data-anim=off` 降级；手机 390×844 与横屏布局；离线 PWA 缓存外壳与离线状态条；列表/网格视图。主题工坊支持四套独立设计语言（纸本档案 / 拂晓 Fluent 2 / 液态玻璃 / 印刷粗野），纸本下挂 8 纸色 + 跟随系统，4 张布局预览式皮肤卡 + 8 张纸色卡，悬停/聚焦只预览、点击才应用，方向键/Home/End 循环，设置抽屉与调阅台同源。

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

- 当前 v2.2.0 主题工坊版及同版本维护增强的验收覆盖：主题工坊、次级面板与剩余业务模块的四套设计语言、动效与降级、MCP 双向支持、双版本边界、发布包与三版同步；本地核心套件均通过（主题工坊 20/20 组、动效 11/11 组、次级面板 4/4 组、剩余模块 4/4 组、MCP 面板 8/8 组、发布包 4/4 组）。
- GitHub Actions 对 `tests/` 下全部 `.py/.js` 脚本按 4 分片运行，并执行语法、三版一致性、冒烟与安全自测；本仓库只保留当前版本摘要，历史阶段记录不随仓库分发。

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
- [MCP 支持指南](docs/MCP支持.md)
- [Agent 操作配置指南](docs/Agent操作配置指南.md)
- [文档索引](docs/README.md)
- [双版本部署说明](README-双版本.md)
- [更新日志](CHANGELOG.md)
- [v2.2.0 主题工坊版发布说明](docs/RELEASE_v2.2.0.md)
- [v2.0.0 最终版发布说明（历史 PDF）](docs/云枢网盘-v2.0.0-最终版发布说明.pdf)
- [安全策略与漏洞披露](SECURITY.md)
- [贡献指南](CONTRIBUTING.md)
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
