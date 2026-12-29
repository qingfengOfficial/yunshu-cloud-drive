# 云枢网盘 v2.3.0 触感版发布说明（2026-12-30）

> 本版以 **E156** 为功能基线，在 v2.2.0「主题工坊」四套独立设计语言之上补齐触感交互层，并放宽 MCP 与 API 的 AI 接入限制。仅前端 `index.html`、`landing.html`、MCP 接入兼容、版本元数据 / 文档、测试与发布包变更；不改数据格式、数据库结构或存储布局。文中测试数字均为项目自测，**不是第三方审计、渗透测试或生产级保证**。

## 一、版本与定位

- **版本**：v2.3.0 触感版
- **功能基线**：E156；版本元数据为 `2.3.0 / E156 / 触感 / 2026-12-30`
- **运行要求**：Node.js ≥ 18，零 npm 依赖，无需数据库 / Redis / 构建步骤
- **升级方式**：替换 `server.js`、`index.html`、`landing.html`、`sw.js`、`mcp.js`、`mcp-client.js` 与文档即可；原有 `config.json`、`data/`、`data-public/` 与双版本目录结构保持不变

## 二、主题工坊与四套设计语言

- 四套独立设计语言整体切换：**纸本档案 / 拂晓（Fluent 2）/ 液态玻璃 / 印刷粗野**，版式、字体、圆角、边框、阴影、密度与动效一起变化，不是换配色。
- 纸本下保留 8 套纸色（纸本 / 夜读 / 青瓷 / 蓝晒 / 秋藏 / 紫檀 / 月白 / 松烟）+ 跟随系统；主题工坊提供 4 张布局预览式皮肤卡与 8 张纸色卡，悬停 / 聚焦只预览、点击才应用，方向键 / Home / End 循环，设置抽屉与调阅台同源。
- 四套皮肤覆盖全部次级面板与独立业务模块：分享管理、审批、回收站、通知、投递收集、传输中心、MCP 接入、后台、详情抽屉、右键菜单、团队空间、智能查阅、远程下载、私人保险箱、系统自检、在线文档编辑器与导出菜单、存储清理助手等。

## 三、触感与动效增强

- **磁吸主按钮**：顶栏「上传」、空态「上传文件」与官网首屏主 CTA / 导航 CTA 接入磁吸牵引（半径 140、刚度 260、阻尼 20，最大位移 8px / 10px），只改 `translate`，离开后弹簧回位；触屏、`prefers-reduced-motion` 与 `data-anim=off` 自动关闭。
- **键盘焦点光环**：按钮 / 链接 / 可聚焦控件在 2px outline 外叠加皮肤色柔光；印刷粗野使用硬边偏移阴影。
- **景深与光斑**：空态卷宗支持指针 3D 倾斜（±6°）、悬停放大与皮肤色径向追光；网格卡片悬停光斑取各皮肤 `--seal` 着色（纸本暖杏、液态玻璃冷青）。
- **触感收尾层**：文件行与侧栏存储卡指针追光、按压缩放回弹、图标悬停微放大、主按钮扫光与存储仪表顶部反光；印刷粗野保持硬边语言并关闭扫光。
- **选择控件滑块**：分段控件 `.seg`、胶囊组 `.pills`、帮助设置页签 `.help-tabs` 的激活底色使用 FLIP 滑块（240ms，仅过渡 `transform`）；面板整块重绘后从旧选中项 / 当前视觉位置续滑，中途改选不跳回；帮助页签内容带方向性入场。降级时拆除滑块并恢复原生激活底色。
- 内联脚本保持 **59 段**；全部动效只用 `transform / opacity` 等合成属性，不引入 `transition: all`。

## 四、MCP 与 AI 接入放宽

- **鉴权头兼容**：`/mcp` 与其他 API 支持 `Authorization: Bearer <令牌>`（`Bearer` 大小写不敏感、容忍多空格）、裸令牌 `Authorization`、`X-API-Key`、`X-Yunshu-Token`，并保留 `?token=` / `?key=` 直连地址；内部 loopback 调用统一归一为 `Bearer`。
- **请求与响应**：`POST /mcp` 缺失 `Content-Type` 或使用 `text/plain` 也按 JSON 解析（不再 415）；只声明 `Accept: text/event-stream` 时返回单次 SSE 事件（`event: message` + `data: <JSON-RPC 结果>`），同时声明 JSON 时仍返回 JSON；`GET /mcp` 405 与 `DELETE /mcp` 204 不变。
- **未认证限流分桶**：`/mcp` 使用独立的 600 次/分钟桶，不再占用登录 / WebDAV 的 8 次/分钟失败额度；401 提示列出 Bearer、`X-API-Key` 与 `?token=`。
- **应用专用密码作用域**：覆盖文件、分享、AI 检索 / 问答与存储概览；只读作用域允许 `POST /ai/search`、`POST /ai/ask` 以及分享 / 存储只读查询，仍不能写入或创建分享；管理后台、外部 MCP 工具、令牌管理与整库导入导出仍仅管理员令牌 / 会话可用。
- 面板说明、应用密码提示及中英文 MCP / Agent 指南同步更新。

## 五、体验细节与双版本

- 新建文件夹写入完整 UTC ISO 时间戳；WebDAV 创建 / 覆盖 / 复制 / 移动使用完整 ISO 时间。
- 相对日期按自然日判定（今天 / 昨天 / 周几），「本周」改为「近 7 天」；按修改时间排序时文件夹与文件按真实时间混排，消除重复日期分组。
- 手机触控目标统一到 44px，手机工具栏压缩为两行（131px → 104px），320px 小屏标题完整不裁切，标签条改为渐隐遮罩；手机存储统计卡三列并排。
- 浅色主题次级文字对比度提升（侧栏卡 4.99:1、纸面 6.31:1）；官网手机端印章不遮挡副标题，头部按钮 44px；界面与官网不暴露内部阶段编号。
- 双版本结构保持不变：账户空间版（8088）具备完整账户 / 后台 / WebDAV / MCP，公共投递版（8089）保持匿名投递边界，不开放后台 / 导出 / WebDAV / 账户模块 / MCP。
- 三版 `server.js` / `index.html` / `landing.html` / `sw.js` 与三份 `mcp.js` 逐字节一致；9 张官网展示图随文档分发。

## 六、验收范围与证据

- 协议与安全：`tests/mcp-relax-check.py` 7/7、`tests/mcp-url-token-check.py` 6/6、`tests/e130-mcp-check.py` 10/10、`tests/e130-mcp-ui-check.py` 6/6、`tests/e88-final-release-check.py` 4/4、`tests/e100-security-check.py` 44/44、`tests/e98-security-check.py` 46/46。
- 触感与主题：`tests/feel-magnetic-check.py` 4/4、`tests/feel-depth-check.py` 4/4、`tests/feel-finish-check.py` 4/4、`tests/feel-pick-check.py` 6/6；主题工坊、次级面板、剩余模块与动效回归套件通过。
- 传输与双版本：`tests/e78-transfer-check.py` 13/13、`tests/e96-readme-credibility-check.py` 5/5、`tests/e87-docs-landing-check.py` 通过、`tests/e60-i18n-check.py` 通过。
- 浏览器验证：1440×900 桌面、390×844 手机与 844×390 横屏无横向溢出、0 console / page error、无外部请求；动效在 `prefers-reduced-motion` 与 `data-anim=off` 下降级。

## 七、文档与源码包

- 中英文 README、CHANGELOG、SECURITY、配置 / 部署指南、MCP / Agent 指南均已同步 v2.3.0。
- GitHub Release 资产：`yunshu-drive-v2.3.0-<sha8>.zip` 与 `.sha256`；源码包内 `manifest.json` 记录版本、文件清单、SHA-256，包内 `SHA256SUMS.txt` 与工作副本逐文件对版。
- 源码包排除 `config.json`、`config.public.json`、`data/`、`data-public/`、`logs/`、`e42-backups/`、`deploy/`、`.tasks/`、`docs/releases/` 等生产与历史文件；配置样例中的令牌与密钥字段为空。

## 八、兼容与边界

- 数据格式、数据库版本与存储目录不变；从 v2.2.0 / v2.1.0 / v2.0.0 升级只需替换程序文件并重启。
- 本项目未经第三方安全审计、渗透测试、长稳压测或完整真机矩阵验证；`tests/` 通过数量仅代表对应脚本覆盖场景。
- 协同编辑是轻量在线协作提醒，不是 CRDT/OT 合并；Passkey / TOTP / Resend / Turnstile 依赖实际部署配置；外部 MCP 与公网部署请按自身环境验证并备份。
- 公共投递版是匿名空间，拿到地址的人可上传、重命名与删除公共文件，请勿存放敏感资料；公网部署必须使用 HTTPS 反向代理。
