# 安全策略 / Security Policy

## 支持范围 / Supported versions

- **当前主线：** GitHub `main` 分支（当前含 E98 治理与安全加固、E99 安全增强、E100 全面检查增强、E101 真实数据口径统一、E102 全站巡检/浏览器 CI 回归、E103 备份恢复/全量 CI 分片、E104 导入确认/恢复后行为回归、E105 导入哈希完整性校验、E106 备份校验清单、E107 导入后成员会话撤销、E108 导入后运行时任务清理、E109 反向代理可信来源 CSRF 适配、E110 上传/下载链路全面排障与 E111 前端并发冲突/反向代理上传下载复核与 E112 待重试/暂停上传本地文件保留与 E113 上传失败恢复/完成后本地态收尾、E114 回收站祖先隔离与下载快照失效、E115 队列跨重启与恢复一致性、E116 分享/投递链接权限失效联动、E117 分享在线编辑隔离与限速、E118 下载入口直链与保存框回退、E119 上传完成回执与过期会话静默旧内容修复、E120 隔离文件下载快照失效与新建下载拦截、E121 文件夹与批量 ZIP 打包下载隔离文件拦截、E122 隔离文件预览与历史版本内容拦截、E123 隔离文件缩略图写入、搜索与新建分享拦截、E124 UI 动效全面升级/触屏与 reduced-motion 无障碍门控、E125 动效连续性增强、E126 可打断手势与 reduced transparency/contrast 无障碍收口），是唯一接受安全修复的源码版本。
- **发布包：** GitHub Release `v2.0.0` 对应 E88 打包基线；后续修复（含 E92–E126）只在 `main` 与后续发布包中提供。旧版本请先升级到最新 `main` 再复测问题。
- **部署形态：** 单机自托管（Node.js ≥ 18、JSON/磁盘数据目录）；不包含集群/多租户高可用方案。

## 报告漏洞 / Reporting a vulnerability

请**不要**在公开 Issue 中披露可直接利用的漏洞细节、真实令牌、Cookie、用户文件或服务器数据。

- 首选：GitHub 仓库 **Security → Report a vulnerability**（私密 Security Advisory）：
  <https://github.com/qingfengOfficial/yunshu-cloud-drive/security/advisories/new>
- 报告建议包含：
  1. 受影响版本/提交（`git rev-parse HEAD` 或 Release 标签）与部署方式（是否经反向代理、是否开启 HTTPS、关键配置字段，注意脱敏）；
  2. 复现步骤或最小 PoC（不要使用他人数据，不要做破坏性/持久化测试）；
  3. 影响判断（读/写/越权/SSRF/拒绝服务等）与可能的修复方向；
  4. 是否已公开或计划公开。

维护者为个人开发者，会尽量查看并确认有效报告，但**不提供商业 SLA、漏洞赏金或保密承诺之外的补偿**。修复与披露节奏由维护者与报告者协商；在修复发布前请避免公开细节。

## 安全模型与已知边界

- 认证：管理员访问令牌、账户密码（scrypt 哈希）、会话语 Cookie、API/WebDAV 应用专用密码（只存哈希、可限作用域/过期/撤销）、Passkey（WebAuthn）、TOTP。
- 防护：同源 CSRF 校验、登录/分享/WebDAV 失败限流、上传路径净化、WebDAV Destination 同源与 `/dav` 作用域限制、远程下载私网/环回/元数据地址拦截与重定向逐跳校验、请求阶段固定 DNS 解析结果（E98，关闭重绑定窗口）、配置 WebAuthn 来源白名单时只信白名单（E98）；TOTP 登录验证码防重放与已用时间步持久化、邮箱换绑/禁用 TOTP 密码复核限速、保险箱改主密码复用尝试限流、API 响应默认 `Cache-Control: no-store`、文件元数据同步不可改写隔离状态/服务端只读字段/已有内容文件大小、WebDAV 新建文件 ID 使用密码学随机数（E99）；写操作不再接受 URL `?token=`（仅只读方法允许查询串令牌，写操作需 Authorization/Basic 请求头）、隔离文件拒绝在线编辑/上传/dedup/complete/WebDAV 覆盖、公共投递版账户模块不再请求审批/回收站接口（E100）；整库导入导出补齐全部顶层业务元数据与保险箱密文（仅密文）、导入前校验保险箱结构与密文一一对应并支持失败回滚、修复客户端中途断开时审计回调读取空 `req.socket` 导致的进程崩溃，以及邮箱型成员账户备份校验（E103）；后台整库导入增加浏览器端不可撤销二次确认、取消不发请求，并端到端验证恢复后 API 令牌作用域、DAV、TOTP 恢复码与成员/只读令牌导出导入 403（E104）；整库导入按 `hashIndex` 校验暂存 blob 的 SHA-256，拒绝同大小篡改与伪造索引的备份，伪造跨空间前缀哈希条目被丢弃（E105）；导出备份新增 `backup-manifest.json` 记录每个归档文件大小与 SHA-256，导入校验清单并拒绝缺失/多余/大小或哈希不一致（旧备份无清单保持兼容；清单用于完整性检查，不是数字签名）（E106）。
- **不是安全保证：** 仓库内 `tests/` 与 GitHub Actions 只是项目自测（含 `tests/e98-security-check.py`、`tests/e99-security-check.py`、`tests/e100-security-check.py`、`tests/e101-real-data-audit.py`、`tests/e102-all-panels-check.py`、`tests/e103-backup-restore-concurrency-check.py`），**不是第三方审计、渗透测试报告或生产级安全认证**。
- 部署方责任：公网部署必须置于 HTTPS 反向代理之后；关闭 `injectToken`（公开部署）；妥善保护 `config.json` 与 `data/`；为账号启用强密码/2FA/Passkey；按需设置 `origin`、`trustedOrigins`（反向代理改写 Host 时显式列出公网来源）、`webauthnRpId`、`webauthnOrigins`；定期备份并做恢复演练。
- 不在范围内（仅举例）：反向代理/操作系统/Node.js 本身的漏洞、管理员将明文端口直接暴露公网、`injectToken: true` 导致令牌下发到页面的风险、第三方邮件/人机校验服务（Resend/Turnstile）的漏洞、社会工程、物理访问、未授权压力测试/拒绝服务、以及已明确标注为轻量/stub 实现的协同编辑（非 CRDT/OT）或未配置的第三方集成。
- 善意测试请只针对**你自己部署的实例**，避免读取/修改/删除他人数据，避免持久化后门或大规模扫描；测试结束后清理测试数据。

## 自动化检查

公开仓库的 `.github/workflows/ci.yml` 会运行：

- `node --check server.js`（及两个版本目录的同名核心文件语法检查）；
- `node tools/editions.js --check`（根目录与 `账户空间版/`、`公共投递版/` 核心副本逐字节一致）；
- `node tests/ci-smoke.js`（启动、登录、上传/下载/删除冒烟）；
- `python3 tests/e98-security-check.py`（WebDAV、分享提取码、Passkey、远程下载 SSRF/重绑定/重定向、上传路径穿越专项自测）；
- `python3 tests/e99-security-check.py`（TOTP 重放拦截、敏感操作密码限速、文件配额/隔离字段防篡改、API 默认禁缓存与 WebDAV ID 随机性专项自测）；
- `python3 tests/e100-security-check.py`（写操作禁用 URL 查询串令牌、隔离文件写入/秒传/WebDAV 覆盖拦截、API 令牌作用域与前端静态约束专项自测）。
- `E101_API_ONLY=1 python3 tests/e101-real-data-audit.py`（真实数据口径回归：有效类型统一、存储/后台/保险箱用量一致、真实分享统计与演示字段清理的静态/API 部分）；
- `full-regression` 4 分片矩阵任务：安装 Playwright 1.64.1 Chromium 与 pdfplumber 0.11.9，按排序后模 4 不重不漏运行 `tests/` 下全部 78 个 `.py/.js` 脚本（含 E103 整库备份恢复演练、损坏备份拒绝、后台导出入口与并发写入基准，E104 后台导入确认/取消无请求、恢复后令牌/DAV/TOTP/权限与损坏备份失败不刷新，E105 导入哈希完整性/同大小篡改拒绝/伪造跨空间哈希前缀隔离，E106 导出校验清单覆盖与篡改/缺失/多余文件拒绝，E107 整库导入后撤销非管理员成员会话、保留管理员会话、清理孤儿/禁用账户会话并拒绝旧角色写入，E108 导入后清理旧下载快照/打包任务/断点上传/DAV 锁与远端运行标记，E109 反向代理可信来源 CSRF 适配（显式 `trustedOrigins`/`YUNSHU_TRUSTED_ORIGINS`，不信任 X-Forwarded-Host），E110 上传/下载链路排障（Range `bytes=-0` 与 0 字节文件 416、回收站项目下载/上传/秒传/版本恢复拦截、内容替换后清理旧缩略图），E111 前端并发冲突与反向代理上传下载复核（秒传/分片上传初始化 `If-Match` 冲突保护与 `409 UPLOAD_CONFLICT` 刷新重试、元数据同步 `If-Match` 与 `etag`/`revision` 回写、`SYNC_CONFLICT` 冲突副本、剔除 `_` 运行时字段；真实本地 HTTP 反向代理 Host 改写 + 公网 Origin 下分片续传/Range 下载），E112 待重试/暂停上传本地文件保留（增量拉取合并服务端元数据时保留同一 DB 对象/`blobUrl`/`_e16Ctl`/`_uploadId`，冲突刷新后无需重建 Blob 直接重试、暂停上传期间远端改名后解除暂停直接续传），E113 上传失败恢复与完成后本地态收尾（可重试 5xx/网络失败保留占位、DB 项与 E43 快照并支持队列重试或刷新续传，永久失败清理快照，上传成功后释放本地 `blob:` URL/恢复标记并让远端更新在新拉取中生效），E114 回收站祖先隔离与下载快照失效（文件夹进回收站不级联标记子项，但所有内容/下载/预览/缩略图/版本/上传/秒传/编辑/分享/搜索/AI/打包/下载任务/审批/共享库入口按祖先链 `trashBlocked` 拦截，恢复父文件夹后恢复；下载快照在源进回收站、覆盖、收集移除或永久删除时立即取消并删除 payload，`/downloads` 懒清理旧失效任务），E115 队列跨重启与恢复一致性（下载 ack 生命周期与 `removeDownloadPayload`/`cancelDownloadJobForSource` 清理，pause/DELETE/failed/retry 后旧凭据不可复活；跨重启保持 ready/Range、preparing 崩溃重建、启动剔除不存在 owner 的孤儿任务；活动下载流 close/finish 经 `saveDownloadJobsForJob` 守卫不重建 `download-jobs.json`；删除成员调用 `cleanupOwnerRuntimeState` 清理下载任务/payload、断点上传与 zip 任务），E116 分享/投递链接权限失效联动（`shareValid` 校验属主存在且未停用，成员停用/删除即失效，删除时 `purgeOwnerShares` 清理分享与统计；投递分享 `/s/:slug/content/:id` 返回 403 `DROP_NO_CONTENT` 不暴露已有文件，下载改投递后旧内容链接失效；嵌套分享 path 与 ZIP 条目相对共享根，不泄露私有祖先目录；ZIP 锁内复核 live 状态），E117 分享在线编辑隔离与限速（分享编辑 `PUT /s/:slug/content/:id` 锁内拒绝 `quarantine` 文件并返回 409 `FILE_QUARANTINED`，不写回/不生成版本；分享编辑与隔离均调用 `dropThumbOnContentChange` 清理旧缩略图，thumb 路由拒绝隔离文件；分享在线编辑按 IP 30 次/分钟限速，超限 429 `EDIT_RATE_LIMITED` 且不修改内容），E118 下载入口直链与保存框回退（E30 不再把文件行下载按钮覆盖为仅入队，继续走 `/files/:id/content?download=1` 直接下载；下载任务面板 `showSaveFilePicker` 不存在或抛非 `AbortError` 异常时自动回退普通下载），E119 上传完成回执与过期会话静默旧内容修复（合并成功保留 24 小时 completed 回执；取消/过期会话 complete 返回 410 `UPLOAD_SESSION_EXPIRED` 不再凭旧内容返回 200 recovered；已完成会话拒绝 PUT 分片 409 `UPLOAD_COMPLETED`；完成后元数据变化旧 complete 重试 409 `UPLOAD_CONFLICT`；配额预留不计 completed 回执），E120 隔离文件下载快照失效与新建下载拦截（`downloadJobSourcesBlocked` 检查 `it.quarantine`；诊断隔离后按属主立即 `invalidateDownloadJobsForIds` 取消旧单文件/文件夹 ZIP 快照并删 payload；隔离后新建单文件或含隔离子项的文件夹下载任务返回 409 `FILE_QUARANTINED`），E121 文件夹与批量 ZIP 打包下载隔离文件拦截（`treeHasQuarantine` 递归检查；`/zip` POST 选中隔离/混合/含隔离子项文件夹返回 409 `FILE_QUARANTINED` 不建任务；`GET /zip` 复核命中 409 并删除任务；`/files/:id/download` 文件夹直链命中 409 不输出 ZIP），E122 隔离文件预览与历史版本内容拦截（`/files/:id/preview`、`/files/:id/versions/:vid/content`（GET/HEAD）与 `/files/:id/versions/diff` 命中隔离统一返回 409 `FILE_QUARANTINED`，不返回空预览/失效 contentUrl、历史版本字节或历史 diff 文本；版本列表元数据保留且恢复仍 409），E123 隔离文件缩略图写入、搜索与新建分享拦截（隔离文件 `PUT /files/:id/thumb` 返回 409 `FILE_QUARANTINED` 且不写 `.thumb`/不改 `_rev`；`GET /search` 不返回隔离文件（含 `includeTrashed=1`），`/search/stats` 不计入，隔离时清理已有索引条目且 reindex 跳过；`POST /shares` 选中隔离文件或含隔离子项文件夹、或更新分享加入隔离文件返回 409 `FILE_QUARANTINED`），以及桌面/移动全站巡检、分享访客页与公共投递版请求隔离、保险箱/安全/发布校验）。

这些结果只说明对应自动化场景通过，不代表所有部署、并发或恶意场景都已覆盖。