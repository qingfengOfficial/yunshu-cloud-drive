**简体中文** | [English](CHANGELOG.en.md)

# 云枢网盘更新公告与版本记录（E20–E95，含 E96–E148 维护）

> 本文件合并 E20 至 E148 的阶段公告。各阶段技术变更、测试范围与限制见下文及 `docs/releases/`。文中测试数字均为项目自测，非第三方审计或生产级保证。

## E148 · 动效与过渡增强层：四皮肤节奏、主题材质形变、缺失入场与按压缩放（v2.2.0 维护增强，已随 v2.2.0 同版本重打包发布）

> 属于 **v2.2.0 主题工坊版** 的维护增强（功能基线 E145，`VERSION` / `RELEASE` 元数据不变）。仅前端 CSS 覆盖层与测试/文档变更：不改任何 JS 状态机、不改后端接口/数据格式，不新增脚本（仍 59 段内联脚本）。**已随 v2.2.0 同版本重打包并更新 GitHub Release（源码包见 GitHub Release v2.2.0 资产页），版本号与 RELEASE 元数据保持 2.2.0 / E145。** CI 复核修复：E146 静态契约改为从 `index.html` 的 E145 样式块校验（不再依赖未入库的 `.tasks` 源文件）；`prefers-reduced-motion` 下按压过渡时长由 `.01ms` 改为 `0s`，使 E134 MCP 面板既有「`0s` 或 `none`」断言与 E148 降级同时成立。

- **样式层（`<style id="e148-motion-style">`，位于真实 `</head>` 前且晚于 E147）：** 源文件 `.tasks/e148-motion/e148-motion.css`（约 18.4KB），由 `.tasks/e148-motion/build.py` 从 `index.before-e148.html` 幂等重建并断言 59 段脚本；只动 `transform` / `opacity` / `scale` / 颜色 / 圆角 / 阴影，不使用 `transition: all` 与 `will-change`。
- **四皮肤节奏 token：** 纸本 `press 100 / release 160 / fast 140 / pop 200 / modal 240 / sheet 320 / theme 240ms`、按压缩放 `.97` + 下移 1px；拂晓 `90/150/130/170/200/260/220ms`、`.98`；液态玻璃 `110/200/150/220/300/340/260ms`、`.95`、无下移；印刷粗野 `70/100/100/110/130/160/150ms`、缩放保持 1 改为 `translate(2px,2px)` 与去阴影。抽屉统一 `cubic-bezier(.32,.72,0,1)`，各皮肤曲线独立。
- **主题切换材质形变：** `body` / `.topbar` / `.content` 与各弹层外壳列表加入 `background-color, color, border-color, border-radius, box-shadow` 过渡；`.sidebar` 把 `transform var(--dur-sheet, 360ms) var(--ease-drawer, …)` 放在首位，保留 E124 手机侧栏抽屉 0.36s 契约；刻意排除 `.e130-card` / `.e64-card` / `.pf-pop` / `.e55-cmd-panel` / `.e49-paper` 等已由 E145/E146/E147 精确控制圆角的元素。实测液态玻璃 0→28px 圆角 260ms、印刷粗野 28→0 150ms（WAAPI 定帧）。
- **既有弹层只换节奏不改名：** E70 团队空间保留 `e83ModalIn` 动画名，纸本保持原 300ms 不改，拂晓 200ms、液态玻璃 300ms、印刷粗野 130ms；E83/E84 弹层与 E65 三点菜单（保留 `e65MenuIn` 名）同步换皮肤节奏，遮罩同步；不改 keyframes 名以保住既有回归断言。
- **补齐缺失入场：** ① 系统自检 E67：遮罩 `.e67-scrim` 淡入 `e148FadeIn`（四皮肤 240/200/300/130ms）；卡片 `.e67-card` **仅在桌面 ≥761px** 用 `e148DialogIn`（起始 `opacity:0` + 下沉 10/8/16/6px + 缩放 .985/.99/.96/1），手机端禁用卡片动画以保住 E67 纸本「卡片宽高精确等于视口」契约，同时不改变 E147 玻璃/拂晓/粗野手机卡片 `calc(100vw - 16px)`、24px 圆角、92dvh 的形态。② 存储清理抽屉 E62：遮罩 220ms 淡入；`.e62-storage-panel` 改用 CSS transition（transform/opacity/颜色/圆角/阴影，transform 纸本 320 / 拂晓 260 / 玻璃 340 / 粗野 160ms，opacity 220ms）+ `@starting-style` 从右侧滑入，首次打开（元素懒创建）与二次打开均可真正滑入并可被快速再次打开打断，落位 `opacity:1` / `transform:none`。
- **按压缩放反馈：** 为 E146/E147 覆盖的关闭钮、按钮、`.e65-menu-item`、`.e62-storage-panel button` 等统一显式 `transition-property`（不碰 E124 的 `.btn` 与 E65/E67 等未列元素）；纸本 `translateY(1px) scale(.97)`、拂晓 `.98`、液态玻璃 `.95`、印刷粗野 `translate(2px,2px); scale:1; box-shadow:none`；按下时长 100/90/110/70ms、释放回弹 160/150/200/100ms。
- **降级：** `prefers-reduced-motion: reduce` 下既有弹层保持 `animation-name:none`（E70/E72/E66/E147 既有契约），E67 卡片/遮罩与 E62 遮罩 `animation:none`，`.e62-storage-panel` 立即可见（`opacity:1; transform:none; transition:none`），主题形变与按压缩放关闭；`:root[data-anim="off"]` 下对应 transition/animation 全部关闭、存储抽屉立即可见、按压复位。修正过一处选择器分组缺陷：`data-anim=off` 块内裸写的 `.e62-storage-panel` 等选择器曾无条件丢失 transition，已全部补上 `:root[data-anim="off"]` 前缀。
- **测试：** 新增 `tests/e148-motion-check.py` **11/11 组通过**：静态契约（单例/真实 head/晚于 E147/59 段脚本/无 `transition:all` 与 `will-change`/降级与 token 齐全）；四皮肤 token 与侧栏 `transform 0.36s` / `--ease-drawer` 保留且新增圆角/阴影/底色过渡；主题材质形变 WAAPI 定帧 0→28px 与 28→0 及 260ms/150ms 时长；E70 四皮肤动画名与时长；E67 桌面四皮肤入场与落位；E62 存储抽屉首次/二次滑入与玻璃 26px 圆角；按压缩放/释放 CSSTransition；reduced-motion 降级；`data-anim=off` 降级；390×844 手机（纸本 E67 仍精确全屏且无入场动画、玻璃 E67 按 E147 内缩形态无动画、遮罩仍淡入、E62 抽屉 340ms 滑入全宽无溢出、E70 300ms）；0 console / page error。说明：无头 Chromium 的 rAF/墙钟抖动大，中途形态统一用 Web Animations API `getAnimations()` → `pause()` → `currentTime = t` 定帧采样。本次实拍截图见 `.tasks/e148-motion/shots/e148-*.png`（四皮肤 E70/E67、纸本/玻璃存储抽屉、手机纸本/玻璃 E67 与玻璃存储抽屉）。
- **回归：** E124 4/4、E125 4/4、E126 5/5、E145 20/20、E146 4/4、E147 4/4、E65 10/10（首轮回归发现 reduced-motion 下 `.e65-menu` 过渡时长被分成 `1e-05s` 导致 9/10，已改为单独 `transition:none` 后重跑 10/10）、E66 12/12、E67 4/4、E70 5/5、E72 7/7、E75 8/8、E76 6/6、E83 4/4、E84 4/4、E62 10/10、E64 15/15、E56 9/9，共 18 个相关套件 **135/135 组** 全部通过（E65 为修复后复跑结果，其余为连续回归结果）；日志见 `.tasks/e148-motion/regression.log`。
- **边界：** 仅前端视觉/动效表现层，不改任何业务逻辑、权限、配额或接口；不升版本号、不改 `landing.html` 与服务端；未在真实微信/企业微信 WebView 实测 `@starting-style`、`dvh` 与 `backdrop-filter`，以 Chromium 1440×900、390×844 实测为准；项目自测不是第三方审计。

## E147 · 剩余业务模块纳入四套设计语言（v2.2.0 维护增强，已随 v2.2.0 同版本重打包发布）

> 属于 **v2.2.0 主题工坊版** 的维护增强（功能基线 E145，`VERSION` / `RELEASE` 元数据不变）。仅前端样式层与测试/文档变更：不改 JS 状态机、不改后端接口/数据格式，不新增脚本（仍 59 段内联脚本）。**已随 v2.2.0 同版本重打包并更新 GitHub Release（源码包见 GitHub Release v2.2.0 资产页），版本号与 RELEASE 元数据保持 2.2.0 / E145。**

- **缺口定位：** E145 覆盖主界面外壳、E146 覆盖分享/审批/回收站/通知/传输/MCP 等次级面板后，仍有独立业务弹层停留在纸本圆角/默认按钮：团队空间 E70、智能查阅 E72、远程链接下载 E75、私人保险箱 E76、系统自检 E67、在线文档编辑器 E64 + 导出菜单 E65、分享在线编辑 E66、复制兜底 E56、存储清理助手 E62 storage。
- **E147 样式层（`<style id="e147-remaining-style">`，位于真实 `</head>` 前且晚于 E146）：** 仅作用于 `fluent` / `glass` / `brutal`，纸本基线不变。覆盖 8 个居中弹层外壳 `.e70-card` `.e72-card` `.e75-card` `.e76-card` `.e67-card` `.e64-card` `.e66-se-card` `.e56-cfb-card` 与侧边抽屉 `.e62-storage-panel`，统一处理头部/标题/关闭钮、页脚、主按钮/危险按钮、输入框/select/textarea、统计与卡片块、空态、状态胶囊、标签与 chip、编辑器工具栏/预览区与导出菜单 `.e65-menu`。
  - **拂晓 Fluent：** 8px 弹层 / 4px 控件与输入框 / 1px 细线 / 下划线页签（团队空间）/ 主按钮 seal 蓝 / 轻投影；存储抽屉左侧 1px 线。
  - **液态玻璃 Liquid Glass：** 26px 弹层 + `backdrop-filter: blur(30px) saturate(170%)`、玻璃卡片 18px、999px 胶囊按钮/关闭钮/标签/页签、14px 输入框；存储抽屉左上 26px 圆角 + 毛玻璃；编辑器实时预览与分区玻璃层。
  - **印刷粗野 Print Brutal：** 0 圆角、2–2.5px 墨色硬边、弹层 7px 7px 0 硬投影、卡片 2–3px 偏移、按钮 2px 墨框 + 2px 偏移 + 等宽字体、酸黄激活页签/胶囊/主按钮、存储抽屉左侧 2.5px 硬边 + `-7px` 硬投影。
- **手机与降级：** ≤760px 弹层宽度 `calc(100vw - 16px)`、最大高度 92dvh，玻璃 24px 圆角；编辑器全屏高度、单栏化，存储清理抽屉与卡片单列；保留 `data-anim=off` / `prefers-reduced-motion` 降级；无 `transition: all` / `will-change`。
- **测试：** 新增 `tests/e147-remaining-modules-check.py` **4/4 通过**：静态契约（单例/真实 head/晚于 E146/59 段脚本/无 typo 选择器/三皮肤 token）；1440×900 三皮肤下 E72 / E70 / E75 / E76 / E67 / E62 存储抽屉 / E64 编辑器 / E65 导出菜单的 computed style 结构与组件形态；390×844 团队空间宽度与圆角、存储抽屉全宽、无横向溢出；0 console / page error。实拍截图见 `.tasks/e147-remaining/shots/e147-*.png`。
- **边界：** 仅前端视觉表现层，不改团队/智能查阅/远程下载/保险箱/自检/编辑器/存储清理的业务逻辑与权限；未在真实微信/企业微信 WebView 实测 `backdrop-filter` 与 `oklch()`，以 Chromium 1440×900、390×844 实测为准；项目自测不是第三方审计。

## E146 · 次级面板与弹层四套设计语言深化（v2.2.0 维护增强，已随 v2.2.0 同版本重打包发布）

> 属于 **v2.2.0 主题工坊版** 的维护增强（功能基线 E145，`VERSION` / `RELEASE` 元数据不变）。仅前端样式层与测试/文档变更：不改任何 JS 状态机、后端接口或数据格式，不新增脚本（仍 59 段内联脚本），并修正两处 E145 类名选择器误写。**已随 v2.2.0 同版本重打包并更新 GitHub Release（源码包见 GitHub Release v2.2.0 资产页），版本号与 RELEASE 元数据保持 2.2.0 / E145。**

- **缺口定位：** E145 的四套设计语言只覆盖主界面外壳，分享管理、审批中心、回收站、通知中心、投递收集、传输中心 3.0、MCP 接入、后台管理、批量打标、版本记录、文件详情抽屉、右键菜单、个人菜单、命令面板等次级面板/弹层仍是纸本的 18px 圆角与通用控件样式。
- **E145 选择器修复：** `.e130-panel` → `.e130-card`（MCP 接入外壳，原类名不存在）、`.e86-panel` → `.e86-card`（传输中心 3.0 外壳，原选择器只命中内部 section）；E145 皮肤层与 E146 均使用真实 DOM 类名，玻璃大字距/粗野窗框可落到外壳上。
- **E146 三皮肤覆盖（`<style id="e146-panels-style">`，位于真实 `</head>` 前且晚于 E145）：** 仅针对 `fluent` / `glass` / `brutal`，纸本保持不变。覆盖面板外壳 `.e80-modal` `.e81-modal` `.e82-modal` `.e84-modal` `.e79c-modal` `.e79v-modal` `.e78-card` `.e62-modal` `.e17-sheet` 与 `.e130-card` `.e86-card`，以及头部/标题/关闭按钮、统计卡、页签、chip/seg、按钮、输入框/select/textarea、卡片行、空态、页脚、代码块；另补 `#drawerQA button`（详情抽屉操作条）、`#ctx` 右键菜单、抽屉 `.mini-btn/.icon-btn`、`pf-pop` / `.e49-paper` / `.e55-cmd-panel` 与 `e130-badge` / `e130-status` / `e134-pill` / `e137-chip`。
  - **拂晓 Fluent：** 8px 面板 / 4px 控件 / 1px 细线 / 轻投影 / 下划线页签（`.e80-tab.is-on` 底边 seal 2px）/ 4px chip 与按钮、输入框。
  - **液态玻璃 Liquid Glass：** 26px 面板、玻璃层 + `backdrop-filter: blur(30px) saturate(170%)`、18px 统计卡、999px 胶囊 chip/按钮/关闭圆钮、14px 输入框、16px 列表行、激活 chip 用 `var(--seal)` 底 + 深色字。
  - **印刷粗野 Print Brutal：** 0 圆角、2–2.5px 墨色硬边框、面板 7px 7px 0 硬投影、统计卡 3px 3px 0、按钮 2px 墨框 + 2px 偏移 + 等宽字体、直角白底输入框、激活页签/chip/分段用酸黄 `var(--gold)`。
- **手机与动效：** ≤760px 全屏面板贴边直角，`.e130-card` 保持底部抽屉并按皮肤圆角（玻璃 24px / 粗野 0 / 拂晓 8px）；沿用 E145 token 与 `data-anim=off` / `prefers-reduced-motion` 降级；全层无 `transition: all` 与 `will-change`。
- **测试：** 新增 `tests/e146-secondary-panels-check.py` **4/4 通过**：① 静态契约（单例、真实 head、晚于 E145、59 段脚本、无 `transition:all`/`will-change`、E145 选择器修复）；② 桌面 1440×900 三皮肤下 MCP / 分享管理 / 通知中心 / 回收站 / 审批 / 传输中心 / 详情抽屉操作条 / 右键菜单的 computed style 结构差异；③ 手机 390×844：MCP 底部抽屉皮肤圆角、分享中心全屏贴边、无横向溢出；④ 全程 0 console / page error。三皮肤 19 张本次实拍截图见 `.tasks/e146-panels/shots/e146-*.png`。
- **回归：** E145 20/20、E139 5/5、E134 8/8、E142 19/19、E80 分享中心 4/4、E84 通知中心 4/4、E86 传输中心 4/4、E81 审批 4/4、E82 回收站 5/5、E60 i18n 10/10、E96 文档可信度 5/5 全部通过；`tools/editions.js --check` 三版一致。
- **边界：** 仅次级面板视觉表现层，不改权限/配额/分享/MCP 行为；未改 `landing.html` 与服务端；未在真实微信/企业微信 WebView 实测 `backdrop-filter` 与 `oklch()`，以 Chromium 1440×900、390×844 实测为准；项目自测不是第三方审计。

## E145 · v2.2.0 主题工坊版：四套独立设计语言 + 纸本 8 纸色（布局预览式主题卡、悬停预览、设置与调阅台同源）（2026-12-27）

> 新版本 **v2.2.0 主题工坊版**（功能基线 E145；v2.1.0 星桥版已封版）。取代被否决的 E144「八套纸色展厅」：主题不再是换配色，而是四套独立设计语言。仅前端 `index.html`、`landing.html`、元数据/文档、测试与发布包变更；不改任何后端接口、数据格式或权限语义。测试为项目自测，**不是第三方审计**。

- **四套设计语言（不是换色）：** `paper` 纸本档案（宋体 / 发丝细线 / 印章红 / 8 纸色变体）、`fluent` 拂晓（Fluent 2：Segoe 字栈、白/灰层次、4px 小圆角、1px 细线、32px 方角按钮、下划线页签、46px 紧凑行）、`glass` 液态玻璃（深空极光、浮动胶囊侧栏/顶栏、backdrop blur、18–30px 大圆角、54px 玻璃卡行、渐变胶囊按钮、弹簧缓动）、`brutal` 印刷粗野（Archivo 字体、2px 硬边框、硬偏移阴影、直角、酸黄/橙、等宽标签、56px 行）；`YS_THEME_LIST` 8 套纸色全部标记 `skin:'paper'`，新增 3 套皮肤条目；`applyTheme` 写入 `data-skin`，非纸本隐藏 `#themeBtn`。
- **主题工坊（`#themePop.e145-studio`）：** 桌面 980px 居中模态 + 遮罩（≤899px 或高度 <560px 为底部单栏弹层 `.e145-sheet`）；左栏实时预览（`#esPv` 按皮肤切换结构/轮廓/底色）、名称/英文/明暗、特征胶囊、设计手记与快捷键；右栏 4 张固定配色布局缩略图皮肤卡（`.es-skin` + `.es-thumb[data-thumb]`）、纸本色块（8 张 `.es-tone`）、跟随系统行。
- **交互：** 悬停/聚焦只预览（`__E145.currentPreview()`），移出回退当前主题；点击/Enter 应用且不关闭；方向键 / Home / End 循环并同步预览；Tab 圈内；Esc / 遮罩 / × 关闭并归还焦点；可打断；`prefers-reduced-motion` 与 `data-anim=off` 关闭过渡。
- **顺带修复 E142 抽屉慢拖误关：** 手机新建文件夹底部抽屉松手判定改为 `performance.now() - lastT > 90ms` 时把速度归零（与 E62 快捷面板一致），慢拖 60px 后停顿再松手稳定回弹，不再因最后一次 pointermove 的瞬时速度误判快速轻扫而关闭。
- **纸本色与记忆：** 月白/松烟 token 补回；`state.paperTone` 写入 `persist`（`prefs.paperTone`），从非纸本切回纸本卡回上次纸色；跟随系统在纸本/夜读间随 OS 明暗解析。
- **同步与文案：** 设置抽屉「外观主题」改为 4 张皮肤卡（P/F/G/B）+ 8 纸色 + 跟随系统（`MutationObserver` 在抽屉重写后同步 checked）；顶栏 `#themePickerBtn` title/aria 改为「主题工坊」（英文 Theme studio）；调阅台 `theme-binding` 中文 / 英文字段改为四套设计语言，输入「拂晓 / 液态玻璃 / 印刷粗野」可直接应用，「主题工坊」打开工坊；暴露 `window.__E145`；`__E139` 状态机保留。
- **对比度实测（canvas sRGB）：** 纸本 8 色 ink/paper 14.89–16.25，拂晓 15.88、液态玻璃 17.27、印刷粗野 17.05；所有主题其余关键文字 ≥4.5（最低 rosewood toastlink 4.66、dark btnfg/seal 4.55）。
- **测试：** 新增 `tests/e145-theme-studio-check.py` **20/20**（静态契约、默认态与 API、11 主题对比度/元数据、桌面工坊结构与初始焦点、悬停/聚焦预览、拂晓/玻璃/粗野 computed style 结构差异、纸本色与记忆、跟随系统、设置同步、键盘与关闭、持久化、顶栏文案、调阅台、英文、1024×768、390×844/320×568 移动、reduced-motion/data-anim、0 报错）；`tests/e139-theme-check.py` 改为 E145 时代纸本回归 **5/5**；`tests/e144-theme-gallery-check.py` 改为迁移守卫 **4/4**。另将 `tests/e57-account-motion-check.py` 四标签滑块断言由固定 380ms 等待改为等待滑块与激活标签对齐（≤1.5px），消除 CI 并发负载下的时序抖动。
- **版本与文档：** `server.js` `RELEASE` = `version:'2.2.0', baseline:'E145', codename:'主题工坊', releasedAt:'2026-12-27'`；`VERSION`=2.2.0；`mcp.js` / `mcp-client.js` 版本 2.2.0；重写 `docs/RELEASE_v2.2.0.md`；`landing.html`、README、CHANGELOG、docs 索引与 MCP 指南同步 v2.2.0 主题工坊版/E145；`tests/e88-final-release-check.py` 同步新版本与 `yunshu-drive-v2.2.0-*.zip`。
- **发布状态：** 三版 `index.html` / `landing.html` / `server.js` / `sw.js` / `mcp.js` / `mcp-client.js` 经 `tools/editions.js --check` 同步（59 段内联脚本）；源码包与 GitHub Release 见 `docs/releases/README.md`。
- **边界：** 仅前端主题表现层，不改权限/配额/分享/MCP 行为；主题偏好只存本机 `localStorage`；四套皮肤按签名外观实现（纸本 8 色含明暗 + 跟随系统，拂晓/粗野为浅色、液态玻璃为深色）；未在真实微信/企业微信 WebView 实测 `oklch()`、`dvh` 与 `backdrop-filter`，以 Chromium 1440×900、1024×768、390×844、320×568 实测为准。

## E143 · 官网做主页 + 登录浮层：入口与排版收口（2026-12-27）

> 属于 **v2.1.0 星桥版** 的维护增强（功能基线仍为 E130，RELEASE 元数据不变）。仅前端 `index.html`、`landing.html`、三版同步副本、测试与文档变更；不改 `/` 路由、`/?share=` 分享链接、`/landing` 静态零注入契约与任何后端接口/数据格式。

- **官网做主页：** 未登录访问 `/` 时新增 `e143-home-style` / `e143-home-script`（内联脚本 57→58）以整屏 `iframe#e143HomeFrame`（`/landing?embed=home&lang=…`，z-index 480）作为主页背景，E57 登录门禁退到其上的浮层（z-index 500）；已登录、公共投递版、分享页等无门禁路径零副作用。
- **浮层排版：** 桌面（≥861px）为 1020px 居中弹窗：保留 E57 左深色品牌栏（紧凑化 32px 内边距、188px 档案插画）与右登录卡（420px 宽）；手机（≤860px）为贴底底部抽屉：全宽、24px 上圆角 + 顶部把手、露出官网顶部 48–56px、保留 `.e57-pane-top` 品牌条/返回官网/语言按钮与 `.e57-mhero` 标语；E57 的 DOM、动画名与表单 ID 全部保留。
- **开关闭环与可访问性：** 点「返回官网」/ Esc / 点遮罩关闭浮层并进入浏览（app 与背景 iframe 用 `inert` 隔离、关闭时后台节点不进入 Tab 序），Esc 在提交忙碌时不会误关；浏览态可完整滚动官网，官网内所有 `a[href="/"]` 在嵌入模式下改为 `postMessage({type:'ys-home-login'})` 再唤起浮层；焦点约束在浮层内，再唤起优先回到上次输入框或邮箱框。
- **语言双向同步：** 门禁 `.e57-lang` 切换会通知 landing 同步 `setLang`；landing 内 `#langToggle` 切换会通知父窗口调用 `YunshuI18n.setLang`，门禁按钮、返回官网文案（返回官网 ↔ Back to site）与 iframe 语言保持双向一致。
- **官网入口收口：** `landing.html` 新增 `e143-landing-script` 与手机顶栏可见胶囊（独立官网「进入」、嵌入主页「登录」，≤860px 显示、≤360px 进一步收紧），桌面 CTA 保持「进入云枢网盘」，嵌入模式改为「登录工作台」；全部 `href="/"` 与零 `fetch`/外链/资源请求契约保持不变（`#langToggle`、`#menuToggle`、`.f-card=8` 与 E56/E87/E88 断言通过）。
- **守卫修复：** 登录门禁 / 官网浏览期间 `window focus` 不再匿名请求 `/notifications?limit=1`，消除回到页面时的 401/429 与控制台报错。
- **Toast 排版：** `.toasts` 改为宽度自适应并限制 `calc(100vw - 24px)`，`.toast` 允许长文案断行但操作按钮不收缩、不换行；手机 390 实测「已创建文件夹「移动端资料」 打开」单行居中。
- **测试：** 新增 `tests/e143-home-login-check.py` **11/11**（静态契约与 58 段脚本编译；桌面 1440 官网背景 + 1020px 弹窗几何/inert；返回官网/Esc/遮罩/官网 CTA 闭环与焦点约束；中英双向同步；浮层内登录 → 工作台零残留；独立官网桌面与 390/320 顶栏入口胶囊；手机 390 底部抽屉与浏览；320×568 / 844×390 短视口可滚动登录；手机 Toast 单行；暗色主题 / reduced-motion / data-anim=off；分享页零副作用；全程 0 console/pageerror/4xx）。回归：E142 19/19、E141 14/14、E140 12/12、E139 16/16、E138 9/9、E126 5/5、E125 4/4、E124 4/4（单独）、E94 8/8、E87 4/4、E83 4/4、E60 10/10、E57 7/7、E56 12/12；E83/E124–E126/E138–E142 的脚本数断言 57→58。
- **发布状态：** `index.html` / `landing.html` 已同步 `账户空间版/`、`公共投递版/` 并通过 `tools/editions.js --check`（58 段内联脚本）；已随 E139–E143 一并重新打包并推送 GitHub、更新 `v2.1.0` Release 资产（源码包 `yunshu-drive-v2.1.0-<sha8>.zip`，见 `docs/releases/README.md`）；截图见 `.tasks/e143-home/shots/e143-*.png`。
- **边界：** 仅在 E17 门禁出现时激活，不改变任何服务端路由与响应；官网仍为单文件自包含、无任何网络请求；未在真实微信 / 企业微信 WebView 中实测 iframe 与 `inert`，以 Chromium 桌面 1440×900、手机 390×844 / 320×568、横屏 844×390 实测为准。

## E142 · 新建文件夹闭环：应用内对话框、重名校验与任意视图定位（2026-12-26）

> 属于 **v2.1.0 星桥版** 的维护增强（功能基线仍为 E130，RELEASE 元数据不变）。仅前端 `index.html`、测试与文档变更，无后端接口/数据格式变化。针对「网盘缺少创建文件夹功能」反馈，排查出旧 `newFolder()` 依赖原生 `prompt()`（在 iframe / WebView 等内嵌预览里可能被拦截而静默失效），且不校验空名与重名、在收藏/回收站等视图创建后仍停留在原视图而看不到新文件夹；E142 改为应用内对话框并补齐创建闭环。

- **应用内对话框：** 新增 `<style id="e142-new-folder-style">` 与 `<script id="e142-new-folder-script">`（内联脚本 56→57）；`window.newFolder` 接管所有既有入口（顶栏按钮、空态、右键菜单、调阅台 `new-folder`），全程不再调用原生 `prompt()`。桌面为 440px 居中卡片；手机 ≤760px 为底部抽屉（全宽贴底、24px 上圆角、把手、安全区 padding、输入 16px 防缩放）。支持遮罩 / Esc / 取消关闭、焦点圈定与还原、IME 组合输入 Enter 不误提交。
- **入口语义：** 顶栏 `#newFolderBtn` 图标由通用加号改为文件夹加号 `#e142-i-folder-plus` 并补 `title`；动态渲染的 `[data-act="newfolder"]` 入口由 `MutationObserver` 同步替换图标；桌面保留「新建文件夹」文字，手机 38px 文件夹加号按钮在 390 / 360 / 320 宽均可见。
- **校验与默认名：** 实时校验空名、`/` `\` 等控制字符、`.` / `..`、超过 255 字符，以及同目录下同名项目（文件夹与文件都算重名）；错误内联显示并禁用提交，不发送请求。打开时输入框自动聚焦并全选「新建文件夹」；重名时自动建议「新建文件夹 2」。
- **任意视图与创建后定位：** 收藏 / 最近 / 回收站等非文件视图打开时明确显示「保存到：我的文件」；创建后自动切回文件视图并跳到目标目录，搜索与筛选状态自动清空，新文件夹行 / 卡片高亮（`e142-fresh`）并滚动聚焦，Toast 带「打开」动作；子目录创建显示完整路径（如「我的文件 / 季度资料」），`parent` 正确并停留原地。
- **失败与权限：** 账号版直连 `POST /files` 并同步 `e10Snap`，只发一次请求；父目录不存在（409）、登录过期（401）、只读（403）与网络失败均保留对话框并显示内联原因，不落本地脏数据，可直接改名重试；只读成员入口隐藏，脚本直接调用 `__E142.open()` 也被拦截并提示「只读成员不能执行此操作」。
- **动效与降级：** 仅 CSS transition，无 keyframes、无 `transition: all`、无 `will-change`；手机抽屉拖拽 1:1 跟手、遮罩联动、松手回弹、过阈值或快速轻扫关闭、拖回阈值内不误关，开合中途可打断；`prefers-reduced-motion` 与 `:root[data-anim="off"]` 下过渡为 0s 并即时关闭。六套主题均取主题纸底与墨色，标题、输入框、主按钮对比度实测 ≥ 4.5；中英双语跟随 `ys:langchange`。
- **测试：** 新增 `tests/e142-new-folder-check.py` **19/19**（静态契约与 57 段脚本编译、入口与图标、桌面对话框、校验、根目录与子目录创建、重名与自动递增、任意视图与搜索态定位、键盘焦点 / IME / 可打断、409 失败恢复、手机 390 抽屉与拖拽手势、390 / 320 创建、六主题对比度、双语、reduced-motion / `data-anim=off`、只读、0 console/page error、0 原生 dialog）。回归 E141 **14/14**、E140 **12/12**、E139 **16/16**、E138 **9/9**、E126 **5/5**、E125 **4/4**、E124 **4/4**（单独运行；与 E83 并行时因 900ms 入场计时出现一次时序抖动，重跑通过）、E83 **4/4**；旧测试内联脚本断言 56→57（E83、E124–E126、E138–E141）。
- **发布状态：** `index.html` 已同步 `账户空间版/`、`公共投递版/` 并通过 `tools/editions.js --check`（57 段内联脚本）；已随 E143 收尾一并重新打包并更新 `v2.1.0` Release 资产（2026-12-27）；截图见 `.tasks/e142-new-folder/shots/e142-*.png`。均为项目自测，不是第三方审计。
- **边界：** 未改后端接口与数据格式；重名校验在前端对话框内完成，直接调 API 仍按服务端原行为允许同名项（MCP `create_folder` 自带重名检查）。未在真实微信 / 企业微信 WebView 中实测，改用「全程 0 原生 dialog 事件 + 应用内表单可用」验证 prompt 拦截场景。

## E141 · 导航壳重构：按 UI Moments + Mochi 规范重做侧栏、顶栏与底栏（2026-12-26）

> 属于 **v2.1.0 星桥版** 的维护增强（功能基线仍为 E130，RELEASE 元数据不变）。仅前端 `index.html`、测试与文档变更，无后端接口/数据格式变化。本轮按用户指定真正对照 Web 交互图鉴仓库 `/home/user/refs/ui-moments`（guanmo-ai/ui-moments，本地与远端 HEAD `a82d469`）的 Fluent Drawer / Navigation Rail / Tab Bar / Search Box 模式，并继续沿用 `/home/user/refs/mochi-compose` 的几何与克制原则，重做导航壳（侧栏 / 顶栏 / 底栏）；新增 `<style id="e141-nav-shell-style">` 与 `<script id="e141-nav-shell-script">`（内联脚本 55→56）。测试为项目自测，**不是第三方审计**。

- **侧栏（MochiSidebar 胶囊项）：** 去掉右侧 1px 描边与品牌区底线；导航项由 38px / 6px 圆角 / 左侧 3px 红条改为 **44px 高全圆胶囊**（左右各内缩 10px、水平内边距 14px），选中改为 `ink 8%` tonal 填充 + 600 字重，取消 `::before` 左侧红条，图标选中态用 `--seal-text`；分组小标题 16px/24px/6px 内边距；品牌印章 36px / 11px 圆角。底部「存储空间」改 20px 顶部圆角 tonal 卡并 `position: sticky; bottom: 0` 贴底（92% 纸面二 + 8% 墨，不透明覆盖滚动内容），不再像旧版那样被长导航挤到首屏之外；修复后台管理注入的 `#adminNavBtn{width:100%}` 在胶囊内缩后造成的 10px 横向溢出（`#sidebar .nav-item` 统一 `width: calc(100% - 20px)`）。
- **手机抽屉（UI Moments / Fluent Drawer 浮层）：** ≤940px 时侧栏由贴边直角抽屉改为 **悬浮圆角抽屉**：上下左各内缩 8px、宽 `min(320px, calc(100vw - 56px))`（390 宽实测 320px，320 宽实测 264px）、24px 圆角、沿用浮层阴影；关闭态位移改为 `translateX(calc(-100% - 14px))` 保证 8px 外边距下不露边；抽屉内边距底部归零让用量卡贴齐圆角底边。
- **桌面顶栏（62px 紧凑条）：** 高度 81→**62px**，去掉底边线；搜索框改 36px 全圆角 tonal 胶囊（`ink 6.5%`、无下划线、聚焦时切换为纸面底 + 2px 印泥 22% 光环、右侧 `/` 键帽改无边框小圆块），1440 宽搜索框从 174px 放宽到 240px；顶栏按钮统一 36px 高胶囊：「新建文件夹 / 新建文档 / 文件夹」为 tonal 胶囊（去描边），「上传」保留 `--seal` 实底主色胶囊，语言按钮改 36px 胶囊，图标按钮统一 36px 圆形；保留 1440 英文眉标 `ARCHIVE INDEX` 并下移 `::before` 到顶栏内完整可见；≤1360 / 1320 / 1180 依次收起「文件夹 / 新建文件夹 / 新建文档」文字并压成 36px 圆钮，≤1320 隐藏帮助入口，1024 宽实测 62px、无溢出。
- **手机顶栏（两行 38px 网格）：** ≤760px 由旧的 flex 换行乱排（390 高 110px、360 / 320 高 154px）改为 **6 列 CSS Grid**（列 `38px minmax(0,1fr) 38px 38px 38px 38px`）：第一行 `menu / crumbs / 新建文件夹 / 新建文档 / 上传 / 头像`，第二行 `搜索（跨前两列）/ EN / 通知 / 主题明暗 / 主题装帧`；所有顶栏圆钮统一 38px（头像 36px）并补 `min-height: 38px` 抵消旧层 42px/40px 最小高度，第二行 EN、通知、主题、样本册统一 tonal 圆底；标题单行不裁切；≤350px 恢复此前被旧规则隐藏的「+ 新建文件夹」；390 / 360 / 320 实测高 97 / 96 / 96px（较旧版 -13 / -58 / -58px），三档均无重叠、无越界、无横向滚动，EN 下 `My files` 完整且眉标不渲染。
- **手机底栏（MochiTabBar 胶囊指示块）：** 去掉 1px 顶边线，改 60px 高 + 细顶部投影 + 94% 纸面底；选中项不再整块 `--seal-wash` 铺底，改为图标下 **48×28px 全圆胶囊指示块**（`::before` 绝对定位 `top: 5px; left: 50%; translate: -50% 0`，`ink 8%` 填充），仅选中项填充、选中图标用 `--seal-text`、文字 600 字重；按钮最小高度 52px、16px 圆角；切页时指示块与 `aria-current` 跟随。
- **脚本与无障碍：** 新增 `e141-nav-shell-script` 在初始化与侧栏/底栏 class 变化（`MutationObserver`）时同步当前页 `aria-current="page"`，并导出 `window.__E141`（`syncAria()`、`state()` 返回顶栏行/列、侧栏宽度圆角、当前导航 44px 胶囊与 `aria-current`）；保留既有底栏与 E137 的 `aria-current` 写入不冲突。
- **动效与降级：** 导航胶囊只过渡 `background-color / color / scale`（按压 `scale .985`），底栏指示块只过渡 `background-color`，搜索框过渡背景与聚焦光环；均用 CSS transition，无新增 keyframes、无 `transition: all`、无 `will-change`；`prefers-reduced-motion` 与 `:root[data-anim="off"]` 下过渡全部关闭且按压缩放归 1。
- **测试：** 新增 `tests/e141-nav-shell-check.py` **14/14**（静态 token 与 57 段脚本、桌面 1440 顶栏/按钮/搜索、桌面侧栏胶囊与切视图 aria 同步、1024 紧凑、手机 390 两行网格与逐行对齐/无重叠、390 英文 `My files`、360/320 三档、悬浮抽屉 390/320 与点导航收起、底栏 48×28 指示块居中与切页、六主题回归、`data-anim=off`、reduced-motion、全程 0 pageerror/0 console error）。回归：E140 12/12、E139 16/16、E94 8/8、E95 5/5、E125 4/4、E124 4/4、E83 4/4、E126 5/5、E138 9/9；内联脚本数断言 55→56（E83、E124–E126、E138、E139、E140）。截图在 `.tasks/e141-nav-shell/shots/e141-*.png`。
- **实测差异（同一种子数据、Chromium）：** 桌面顶栏 81→62px（-19px），1440 搜索框 240×36 全圆胶囊、侧栏选中项 38px/6px→44px/999px；手机顶栏 390 110→97px、360 154→96px、320 154→96px 且 320 恢复「+」；手机抽屉 272×全高直角→ 390 宽 320×828 / 320 宽 264×552 的 8px 内缩 24px 圆角浮层；底栏高度 59→60px 但去掉顶边线并改图标胶囊指示块。
- **边界：** UI Moments 是 Web 交互图鉴仓库，本轮只借用其 Drawer / Navigation Rail / Tab Bar / Search 的交互模式与层级语言，未照搬其黑色图鉴配色；Mochi 是 Android Compose 设计体系，仍只借几何与原则，未引入任何外部依赖；只改导航壳（侧栏 / 顶栏 / 底栏），未改工具区（E140）、列表列宽、后端与分享/登录页；E139/E140/E141 均**尚未**重新打包或推送 GitHub。

## E140 · 工具区重构：按 Mochi 规范重做筛选、排序、视图与标签条（2026-12-26）

> 属于 **v2.1.0 星桥版** 的维护增强（功能基线仍为 E130，RELEASE 元数据不变）。仅前端 `index.html`、测试与文档变更，无后端接口/数据格式变化。本轮针对「工具区只改颜色」的反馈，按 `/home/user/refs/mochi-compose` 的布局与组件规范重做工具区结构：新增 `<style id="e140-toolbar-style">` 与 `<script id="e140-toolbar-script">`（内联脚本 54→55）；测试为项目自测，**不是第三方审计**。

- **去掉工具卡片层：** 工具条回到纸面画布（`--paper`），去掉整条淡色带与底边线、去掉旧「筛选」伪标题；标签筛选拆掉 `--paper-2` 描边卡片，改成与工具轨同族的裸行（标签小字 + 30px tonal 标签胶囊 + 行尾「批量打标 / 管理标签」）。手机端标签条由 3 行换行（390 宽实测高 155px）压成 1 行横滑（约 50px）。
- **类型筛选（MochiChipGroup）：** 6 枚类型胶囊单行不折行，未选为 `ink 7.5%` tonal 填充、无描边；选中改为主色 `--seal` 实底 + `--btn-fg` 文字（实测 6 套主题对比度 4.55–6.74），高 34px；1440 / 390 / 360 宽度下六枚完整显示，1024 与 320 宽改为横滑，脚本按 `scrollWidth/clientWidth` 只在真能继续滑的一侧加渐隐遮罩（`is-scrollable / is-fade-start / is-fade-end`，对应 MochiChipGroup 的 fade mask）。
- **排序与视图（MochiSegmentedControl）：** 三项排序改为 36px 胶囊分段（手机 40px）：轨道为 `--paper` 混 `ink 9%`，滑块用 `::before` 做 `translateX` 滑动（0 / 100% / 200%，由 `:has(.sort-btn.is-on)` 驱动）；密度按钮改为同语言的圆形 tonal 按钮（36 / 40px，≤360px 隐藏让位）；视图切换拆除边框与分隔线，改两段胶囊分段，保留 E55 的 `::before` 滑块 transform 钩子。修复旧规则在手机端完全隐藏排序、以及小屏隐藏「大小」两项的缺口，320 宽三项排序齐全。
- **手机两行工具轨：** ≤760px 时 `#normalTools` 换行为两行：第一行六枚类型 Chip（390 / 360 恰好一屏，320 横滑渐隐），第二行「排序分段（弹性铺满）+ 密度圆钮 + 视图分段」；同时修正旧层 `display:flex !important` 导致多选时顶部工具轨仍残留的问题——`body.has-selection:not(:has(.is-dragging))` 时收起工具轨；拖拽中的 `.row/.tile.is-dragging` 期间保持工具轨占位，避免选择态在 dragstart 同帧塌陷造成拖拽中布局位移（Chromium 会卡住拖拽会话）。
- **多选操作条：** 桌面改为 44px 内联 tonal 托盘（圆角 14px、34px 胶囊动作）；手机改为底部浮动托盘（左右与底部内缩 8px、圆角 20px、42px 胶囊动作、操作可横向滑动），保留 E83 `e83BarDown` 入场与 E94 的触达/无溢出指标。390 宽实测：操作组 x=16、宽 358、可滑（506>358）、末项可完整滚出。
- **无障碍与降级：** 脚本为 `#chips`、`#sorts` 补 `role="group"` 与中英 `aria-label`（跟随 `ys:langchange`），并补标签条/视图切换分组名；`prefers-reduced-motion` 与 `:root[data-anim="off"]` 下 Chip/滑块过渡停止、滑块状态瞬切。`window.__E140` 暴露 `refresh()` 与 `state()`（chips/tagChips 的滚动几何、当前排序与视图）。
- **测试：** 新增 `tests/e140-toolbar-check.py` **12/12**（静态 token、桌面 1440 几何/对比度、排序 0→1→2 列与视图滑块、桌面选中托盘、1024 渐隐、手机 390 两行工具轨与标签单行横滑、手机选中浮层指标、320 三段排序齐全、6 套主题对比度、EN aria、reduced-motion、全程 0 error）。回归 E83 4/4、E55 10/10、E62 10/10、E94 8/8、E95 5/5、E102 5/5、E124 4/4、E125 4/4、E126 5/5、E138 9/9、E139 16/16。内联脚本数断言 54→55（E83、E124–E126、E138、E139）。
- **实测差异（同一种子数据、Chromium）：** 桌面 1440 工具条高 62→54px；手机 390 控件区（工具条 + 标签条）62+155=217 → 102+50=152px（-65px，约 -30%）；手机 320 为 213→150px，且排序由 0 段变为 3 段齐全。截图见 `.tasks/e140-toolbar/shots/`。
- **边界：** Mochi 是 Android Compose 设计体系，本轮只借用其几何、层次、组件语义与动效原则做 Web 适配，未引入其 Kotlin 库或依赖；只改工具区（类型筛选 / 排序 / 密度 / 视图 / 标签筛选 / 多选条），未改顶栏、搜索框、列表列宽与后端；排序选中项由 500 改 600 字重会让分段轨道宽约 5px（换排序项时轻微位移）；分享页 / 登录页未逐主题重新截图；**尚未**重新打包或推送 GitHub。

## E139 · 多主题装帧：六套纸色与跟随系统（2026-12-26）

> 属于 **v2.1.0 星桥版** 的维护增强（功能基线仍为 E130，RELEASE 元数据不变）。仅前端 `index.html`、测试与文档变更，无后端接口/数据格式变化；测试为项目自测，**不是第三方审计或无障碍认证**。

- **主题 token：** 在既有 `light` 纸本、`dark` 夜读之外新增 `celadon` 青瓷、`cyanotype` 蓝晒、`autumn` 秋藏、`rosewood` 紫檀 4 套主题（共 6 套）；每套完整覆盖纸/纸面二/纸面三、墨/次级/三级、线、印泥/印文/深印/印底/按钮字、Toast、遮罩、纸纹噪声、松绿/金/靛/紫与三档阴影。新增 `data-scheme`（light/dark）把明暗结构与具体纸色解耦，`html[data-scheme="dark"]{color-scheme:dark}`，`.ficon` 改由主题色混色，`.ledger-brief`/`.folder-brief` 暗色覆盖改按 `data-scheme`。
- **对比度（Chromium 实测，canvas 转 sRGB 后按 WCAG 相对亮度计算）：** 6 套主题正文/纸 14.89–16.25、正文/纸面二 13.31–15.45、次级/纸 7.81–9.35、三级/纸 5.05–6.54（纸面二 4.72–5.78）、印文/纸 4.94–10.10、按钮字/印 4.55–6.74、Toast 正文/链接 ≥ 13.45 / 4.66；全部满足正文 ≥ 10、其余关键文字对比 ≥ 4.5（为脚本计算值，不替代人工验收）。
- **顶栏「主题装帧」样本册：** 新增调色盘按钮 `#themePickerBtn`（图标 `i-palette`）与 `#themePop` 弹层：6 张迷你卷宗样本卡（各自纸色不随当前主题串色）+「跟随系统」行 + 当前主题注记。桌面为与按钮右对齐的 popover（右侧对齐、顶部 10px、宽 `min(414px, 100vw - 24px)`，1024×768 完整入视口并可内部滚动）；`max-width:640px` 或 `max-height:520px` 时改为底部弹层（左右/底部 10px、20px 圆角、顶部把手、限高 `min(86dvh,760px)`、遮罩、触屏提示「点上方空白收起」）。点击样本卡即时换肤且**不关闭**弹层，便于连续对比；选中状态用 `aria-checked`，按钮 `aria-expanded`。
- **交互与无障碍：** 方向键在样本卡间循环、Tab 圈在弹层内；Esc / 关闭按钮 / 点遮罩 / 点外关闭并归还焦点，点外关闭不拦截原点击（穿透）；开启途中 Esc 再开、连续点击不卡死；`prefers-reduced-motion` 与 `:root[data-anim="off"]` 关闭全部过渡与位移。`window.__E139` 暴露 `open/close/toggle/isOpen/setTheme/resolve/meta/labels`。
- **偏好、持久化与兼容：** `state.theme` 支持 `system` + 6 套 id；`ysResolveTheme` 解析 system 并实时响应系统深浅色；`applyTheme` 写入 `data-theme`/`data-scheme`/`data-theme-pref` 并同步 `meta[name="theme-color"]`（纸本 `#faf9f5`、夜读 `#11151b`、青瓷 `#eff9f2`、蓝晒 `#001c32`、秋藏 `#fcf4e3`、紫檀 `#24140f`）。`persist` 只保存主题偏好到本机 `localStorage['yunshu.drive.v1'].prefs`，新增 `lastLight`/`lastDark`：顶栏月亮/太阳按钮仍是一键浅/暗切换，并会回到上一次选过的明/暗主题；旧 `light`/`dark` 与缺省偏好自动兼容。
- **设置页与调阅台：** 设置「外观主题」改为与样本册同源的 7 卡网格（6 主题 + 跟随系统），点击即换肤并提示「已切换到「X」主题」，设置面板保持打开；调阅台新增 `theme-binding` 指令「主题装帧：换一种纸色」，输入「青瓷 / 蓝晒 / 秋藏 / 紫檀 / 跟随系统」等主题名直接应用，输入「主题装帧」打开样本册；原 `theme` 指令保持浅/暗切换，E56 的 ViewTransition 圆形揭示保持不变。
- **英语与窄桌面：** 样本册文案、跟随系统、主题注记、按钮 aria/title 提供英文，`data-ys-no-i18n` 防止半翻译并监听 `ys:langchange` 重建；英文主题注记不截断。761–1024px 顶栏收紧间距并隐藏活动流入口与同步圆点，加入调色盘按钮后 761–1100px 各档无横向溢出、1024×768 不挤压头像。
- **测试：** 新增 `tests/e139-theme-check.py` **16/16**（静态 token、默认 system、6 主题对比度、样本册几何/焦点、点击不关闭、键盘与点外穿透、可打断、设置页、调阅台指令、刷新/旧偏好/跟随系统、英语不截断、1024 顶栏、移动 390×844 与 390×667、reduced-motion/data-anim、全程 0 console/page error）；回归 E56 9/9、E83 4/4、E55 10/10、E102 5/5、E138 9/9。旧测试的内联脚本数断言由 53 更新为 54（E83、E124–E126、E138；E139 新增 `e139-theme-script`）。
- **边界：** 主题偏好只保存在本机，不随账户跨设备同步；分享访客页与登录页复用全局 token，本轮未逐主题截图回归（默认纸本已由 E102/E56 覆盖）；主题仅影响视觉，不改变权限与数据；`window.__E130.version` 保持 `E138`；未新增后端接口、未改动两个版本目录的服务端逻辑、未发 GitHub Release。

## E138 · MCP 调用预设：命名参数模板、历史预设标注与搜索（2026-12-26）

> 属于 **v2.1.0 星桥版** 的维护增强（功能基线仍为 E130，RELEASE 元数据不变）。新增 3 个管理员接口、每台服务器持久化的 `toolPresets` 与前端样式/脚本；测试为项目自测，**不是第三方安全审计**。本轮已重新打包并推送 GitHub、更新 `v2.1.0` Release 资产（新源码包见 `docs/releases/README.md`）。

- **调用预设数据与接口：** 每台外部 MCP 服务器新增 `toolPresets: [{id,name,tool,args,createdAt,updatedAt}]`（每台最多 30 个，参数 ≤ 64 KiB），写入 `data/db.json` 原服务器记录；`mcpServerView` 返回 `toolPresets` 与 `toolPresetCount`。新增 `GET /mcp-servers/:id/presets`、`POST /mcp-servers/:id/presets`（`{id?,name,tool,args}` 新建或按 id 更新）与 `DELETE /mcp-servers/:id/presets/:pid`（管理员；未认证 401、普通成员 403、缺失服务器 404 `MCP_SERVER_NOT_FOUND`、缺失预设 404 `MCP_PRESET_NOT_FOUND`）。校验：名称去控制字符/合并空白/≤60 字符、不区分大小写唯一（重名 409 `MCP_PRESET_NAME_TAKEN`）、参数必须是 JSON 对象且序列化 ≤64 KiB（非法 400 `MCP_PRESET_INVALID`）、工具必须通过该服务器 `allowedTools` 白名单（否则 403 `MCP_TOOL_NOT_ALLOWED`）、超过 30 个 409 `MCP_PRESET_LIMIT`；写审计 `MCP_PRESET_SAVE` / `MCP_PRESET_DELETE`。编辑/停用/启用服务器保留预设；删除服务器随之移除；导出配置（E137）不携带预设，保持 `mcpServers` 对 Claude/Cursor 的兼容性。
- **搜索与调用历史：** `GET /mcp-servers?q=` 搜索范围加入预设名称与工具名；`POST /mcp-servers/:id/call` 支持可选 `presetId`，仅当命中该服务器预设且工具名一致时，在 `recentCalls` 记录 `preset` 名称（仍不保存参数与结果正文）；`GET /mcp-servers/:id/calls?q=` 可匹配预设名；清空调用历史保留预设。
- **面板调用预设条：** 「MCP 接入」调用面板顶部新增「调用预设」条：`<select>`（名称 · 工具）＋「应用」/「保存当前…」/「删除」；无预设时显示说明；服务卡片统计胶囊显示「预设 N」。保存当前展开内联名称输入框（自动聚焦，maxlength 60），提交前本地按 JSON 对象校验参数，空名/JSON 语法/同名/后端错误在 `#e138PresetErr`（`role=alert`）内联显示并保留表单；成功后刷新服务器视图、选中新预设并关闭保存框。应用预设切换工具、参数 JSON 与 Schema 面板，清空旧校验/结果并重渲染；预设工具不在当前允许列表时拒绝并提示、不切换工具。删除使用 `window.confirm` 二次确认，成功后自动回退选中剩余首项。调用时仅当当前参数与所选预设深比较（键排序后 JSON 相等）一致才携带 `presetId`，手动改参后不再标注预设；最近调用表在错误/代码前显示预设小标签。
- **样式与降级：** `index.html` 新增 `<style id="e138-mcp-style">`（未新增 `<script>`，仍 53 段内联脚本）：纸签式预设条与保存框、`@starting-style` 保存框淡入、按钮 0.97 按压、`:focus-visible`、hover 仅精细指针；≤640px 预设条换行、下拉 36px、按钮 34px、保存框单列且输入/按钮 36px；`prefers-reduced-motion`、`prefers-reduced-transparency`、`prefers-contrast: more`、`:root[data-anim="off"]` 全覆盖，新增样式无 `transition: all`、无 `will-change`。
- **版本与兼容：** `window.__E130.version` 更新为 `E138`，页脚更新为 E138；新增 `__E130.savePreset / applyPreset / deletePreset` 调试入口，`state()` 暴露 `toolPresets`/`toolPresetCount`、调用预设态与 `recentCalls[].preset`；E131–E137 UI 版本断言放宽接受 `E138`，原测试其余契约不变。
- **测试：** 新增 `tests/e138-mcp-presets-check.py` 6/6（权限与校验、CRUD 与同名 409、保留/持久化/导出不含预设、搜索与调用历史预设标注、删除与 30 个上限）与 `tests/e138-mcp-ui-check.py` 9/9（令牌、预设条首开、保存/空名/非法 JSON/同名/取消、应用与历史/搜索、白名单拦截、删除确认与回退、桌面与 390×844 移动端、reduced-motion、0 console/page error）；回归 E130–E137 全部 API/UI 测试通过。均为项目自测，不是第三方安全审计。
- **边界：** 预设参数可能包含敏感值（如令牌、路径），保存在 `data/db.json`，请按敏感数据保护备份，且**不会**随导出配置导出；预设只用于网页面板复用参数，不改变服务端白名单/停用/调用校验；本轮已重新打包并发布，E88 打包一致性校验在打包后通过。

## E137 · MCP 收尾版：配置导出、全部测试、调用清空、提示词补全与动效/交互打磨（2026-12-26）

> 属于 **v2.1.0 星桥版** 的维护增强（功能基线仍为 E130，RELEASE 元数据不变）。新增 2 个管理员接口、扩展 1 个检索字段与前端样式/脚本；测试为项目自测，**不是第三方安全审计**。

- **配置导出与回导：** 新增 `GET /mcp-servers/export`（管理员；未认证 401），输出 `{ok,version:1,exportedAt,count,mcpServers:{名称:{transport,enabled,timeoutMs,url/headers 或 command/args/env/cwd,allowedTools,allowedResources,allowedPrompts}}}`（含请求头/环境变量原值，便于完整往返；同名冲突追加 `-2` 后缀作防御），写审计 `MCP_SERVERS_EXPORT`；导出结果可直接交给 `POST /mcp-servers/import` 再导入。网页面板新增「导出配置」按钮下载 `yunshu-mcp-servers.json`。
- **清空调用历史：** 新增 `DELETE /mcp-servers/:id/calls`（管理员），清空该服务器 `recentCalls` 并写审计 `MCP_CALLS_CLEAR`，返回 `{ok,cleared,server}`；缺失服务器 404 `MCP_SERVER_NOT_FOUND`。最近调用面板检查头新增「清空调用」按钮（`window.confirm` 二次确认）。
- **批量测试与检索扩展：** 网页面板新增「测试全部」按钮，逐个调用 `POST /mcp-servers/:id/test` 并汇总成功/失败/已停用数量（执行期间禁用单台测试、导出与测试全部）；`GET /mcp-servers?q=` 搜索范围扩展加入 `allowedResources`、`allowedPrompts` 与 `serverInfo.name`。
- **提示词参数补全与嵌套 Schema：** 提示词面板新增「补全」入口：选择参数、输入当前值、调用 `POST /mcp-servers/:id/completion` 获取建议 chips，点击回填并写入参数 JSON；E136 Schema 面板补充分组数组 `items` 类型与嵌套对象字段摘要。
- **UI/动效与手势：** `index.html` 新增 `<style id="e137-mcp-style">`：弹层改可打断 CSS transition（scrim 淡入淡出、桌面卡片 `translateY(10px) scale(.98)`→原位 240ms `cubic-bezier(.23,1,.32,1)`、移动 `translateY(26px)`；关闭中 `pointer-events:none`、重开取消旧定时器、焦点立即归还、230ms 后 hidden）；卡片错峰入场（0/30/55/75/90/105/120ms `e137CardIn` 220ms backwards）；卡片左侧状态色条（已连接绿/失败印泥红/停用灰）；按钮/芯片 0.97 按压；390px 移动端 34/36px 触控高度与补全行单列；移动底部弹层头部 1:1 下拉（pointer capture、仅写 `translate3d`、8px 起拖、上拉 0.16 rubber-band、scrim 透明度联动、速度 0.55 或距离 `max(64,min(140,h*.26))` 关闭、关闭 200ms 清理、未达阈值 240ms 回弹）；Tab 焦点陷阱（`checkVisibility` 过滤关闭的 `<details>`）；`prefers-reduced-transparency`、`prefers-contrast: more`、`prefers-reduced-motion`、`:root[data-anim="off"]` 全覆盖，新增层无 `transition: all`、无常驻 `will-change`。
- **缺陷修复：** 重渲染（如复制、校验）保留表单草稿与 `#e130Body.scrollTop`；重开面板重置筛选/选中/提示/测试态/编辑态/草稿/拖拽内联样式；`loadData` 在数据未变时跳过重渲染以免打断入场错峰；删除/停用/数据更新时清理失效的检查、调用与测试中状态；工具结果复制改用截断前提取的完整文本（原文仍显示 6000 字符上限）；切换服务器检查时重置调用筛选与补全状态；移除 `onInput` 重复死分支；补齐 `landing.html` 英文词典中的 `<meta name="description">` 条目（英文态描述含 self-hosted cloud drive，E60 10/10）。
- **测试：** 新增 `tests/e137-mcp-export-check.py` 5/5（扩展搜索字段、清空调用及 404/401、导出结构与鉴权、改名再导入完整还原与重复导入跳过）、`tests/e137-mcp-ui-check.py` 14/14（弹层状态类/错峰与重开取消定时器、焦点陷阱、草稿与滚动保持、提示词补全、嵌套 Schema 与大结果全文、清空调用、测试全部汇总、导出下载、重开重置、reduced-motion、390×844 移动端与拖拽回弹/关闭、0 console/page error）；E131–E136 UI 版本断言放宽接受 `E137`；将 E83/E85/E86/E124–E126 测试中的内联脚本数断言由 52 更新为 53（E130 新增 `e130-mcp-script` 后遗留）；全量 97 个测试脚本在本机复跑通过（e88 在打包后校验）。
- **边界：** `window.__E130.version` 更新为 `E137`；导出文件包含外部服务器请求头/环境变量中的密钥，请按敏感文件保管；清空调用历史不可恢复；测试全部与移动端下拉为前端交互，不改变服务端调用语义；`server.js` RELEASE 元数据仍为 `version:2.1.0 / baseline:E130`。

## E136 · MCP 工具调用辅助：Schema 参数模板、校验与结果视图（2026-12-26）

> 属于 **v2.1.0 星桥版** 的维护增强（功能基线仍为 E130，RELEASE 元数据不变）。仅前端样式/脚本与测试变更，无后端接口/数据格式变化；测试为项目自测，**不是第三方安全审计**。

- **参数说明与模板：** 调用工具面板读取 `rec.tools[].inputSchema`，展示字段名、类型、必填 ★/可选、描述、默认值、枚举值与数值范围（`.e136-schema` 独立滚动）；按默认值/枚举首项/类型生成 JSON 参数模板；打开面板或切换工具时仅在参数未被手动修改时自动套用新模板，手动修改过的参数保留并显示提示；「填入模板」可随时覆盖并聚焦参数框；无 Schema 或空属性工具模板为 `{}` 并显示说明。
- **调用前本地校验：** 在 JSON 对象解析之外校验必填字段、类型（string/number/integer/boolean/array/object/null）、enum、minimum/maximum、minLength/maxLength；校验不通过时显示 `role=alert` 的错误列表（`#e136ArgsError`），**不发送上游请求**；继续输入时清掉旧的校验提示；JSON 语法错误仍写入 `state().call.error` 以兼容 E130 旧测试。
- **结果视图与复制：** 提取 MCP 结果 `content[type=text]` 文本并按行合并为默认「文本内容」视图，可切换「原始 JSON」；无文本内容（如结构化对象结果）时只显示原始 JSON 且不出现切换按钮；成功/失败状态胶囊；「复制结果」复制当前视图内容（Clipboard API，失败时退回隐藏 textarea + `execCommand`），成功后按钮变为「已复制」。
- **测试：** 新增 `tests/e136-mcp-ui-check.py` 8/8（Schema 字段/必填/描述/枚举/默认、自动模板与填入模板、JSON 语法/必填/类型/枚举/最大值拦截且不请求上游、合法调用结果文本视图、复制文本/原始 JSON 与切回、切换工具保留手动参数/无 Schema 回退/isError 失败、390×844 无溢出与 34px 触控高度、0 console/page error）；E131～E135 UI 版本断言放宽至接受 `E136`；回归 E130 6/6、E131 5/5、E132 6/6、E133 6/6、E134 8/8、E135 7/7、E135 API 6/6、E130 API 10/10、E96 5/5、E88 4/4。
- **边界：** `window.__E130.version` 更新为 `E136`；校验为前端辅助，不改变服务端调用语义（服务端仍把 `arguments` 原样转发给外部 MCP）；`server.js` RELEASE 元数据仍为 `version:2.1.0 / baseline:E130`。

## E135 · MCP 面板检索筛选与聚合 API 查询（2026-12-26）

> 属于 **v2.1.0 星桥版** 的维护增强（功能基线仍为 E130，RELEASE 元数据不变）。仅新增只读查询参数与只读端点，不改存储格式、权限、白名单语义或 MCP 工具集；测试为项目自测，**不是第三方安全审计**。

- **服务器检索：** `GET /mcp-servers` 支持 `q`（忽略大小写匹配名称、传输方式、URL、stdio 命令与参数、最近错误、缓存工具名、白名单工具，去空白并限 100 字符）与 `status=all|enabled|disabled|connected|error|idle`；响应新增 `matched`、`query`、`status`，原 `servers` 字段保持兼容；非法 `status` 返回 `400 MCP_FILTER_INVALID`。
- **聚合检索：** `GET /mcp-tools` 与 `/mcp-tools/resources|prompts|resource-templates` 支持 `q` 与既有 `server_id`，按工具名/描述、资源 URI/标题/描述/MIME、提示词名/描述/参数名、模板 URI/名称过滤，并返回 `unfilteredTools` / `unfilteredResources` / `unfilteredPrompts` / `unfilteredResourceTemplates` 原始计数；白名单先于检索执行，被拦项不会通过 `q` 泄露。
- **最近调用检索：** 新增 `GET /mcp-servers/:id/calls?q=&status=all|ok|failed`，`q` 匹配工具名、错误码与错误摘要，返回 `calls`、`total`、`matched`、`query`、`status`；非法 `status` 返回 `400 MCP_FILTER_INVALID`，缺失服务器 `404 MCP_SERVER_NOT_FOUND`。
- **网页面板：** 外部工具区新增检索工具栏（搜索框、5 个带计数的状态胶囊、`显示 X / 共 Y 个服务器`、无结果空态与清除筛选）；`/` 快捷键聚焦搜索；重新打开面板重置筛选；最近调用面板新增搜索与全部/成功/失败筛选；输入触发重渲染时保留焦点与滚动位置；移动端 390×844 换行不溢出；隐藏原生 `type=search` 清除按钮避免与自定义清除按钮重复。
- **测试：** 新增 `tests/e135-mcp-search-check.py` 6/6 与 `tests/e135-mcp-ui-check.py` 7/7（1440×900 与 390×844 截图、0 console/page error）；E131/E132/E133/E134 UI 版本断言放宽至接受 `E135`；回归 E130 10/10 + 6/6、E131 5/5 + 5/5、E132 4/4 + 6/6、E133 5/5 + 6/6、E134 8/8、E96 5/5、E88 4/4。
- **边界：** `window.__E130.version` 更新为 `E135`；`server.js` 的 v2.1.0 星桥版 RELEASE 元数据仍为 `version:2.1.0 / baseline:E130`；检索为纯读取，不改变任何写接口与鉴权规则。

## E134 · MCP 面板 UI 设计增强（2026-12-26）

> 属于 **v2.1.0 星桥版** 的维护增强（功能基线仍为 E130，RELEASE 元数据不变）。仅前端样式/脚本与测试变更，无后端接口/数据格式变更；测试为项目自测，**不是第三方安全审计**。

- **设计方向：** 按 `doubao-ui-design` / `frontend-design` / `emil-design-eng` 技能，在保留云枢暖纸、墨色、印泥红与宋体标题的品牌体系上强化层级：品牌标 + 标题区、粘性分区跳转条（云枢服务端/外部工具计数、已连接/已停用概览、滚动联动）、服务器卡片头像与统计胶囊、主操作/查看分组、可见标签表单与权限白名单分组、内嵌资源/提示词/调用历史/调用面板、状态提示条。
- **交互与动效：** 按钮统一 `scale(.97)` 按压与 `ease-out` 过渡、hover 仅在 `(hover:hover) and (pointer:fine)` 生效、`:focus-visible` 印泥红描边、`prefers-reduced-motion` 关闭弹窗动画与过渡、移动端底部弹层加拖拽把手与 34px 触控高度；调用历史表头修正重复列并包横向滚动容器；「添加服务器」滚动定位避开粘性条并聚焦名称输入框。
- **修复：** `.e130-body` 网格子项此前因 `.e134-section` 使用 `overflow:hidden` 被压扁裁剪、长表单无法滚动；改为 `min-height:0` + `align-content:start` + `grid-auto-rows:max-content` 并移除分区 `overflow:hidden`，面板恢复内部滚动。
- **测试：** 新增 `tests/e134-mcp-ui-check.py` 8/8（设计 Token、品牌头与分区跳转、可见标签表单与卡片、资源/提示词检查面板、调用与历史、reduced-motion、390×844 移动端、0 console/page error，输出 1440×900 与 390×844 截图）；E131/E132/E133 UI 版本断言放宽至接受 `E134`；回归 E130 10/10 + 6/6、E131 5/5 + 5/5、E132 4/4 + 6/6、E133 5/5 + 6/6、E96 5/5、E88 4/4。
- **边界：** `window.__E130.version` 更新为 `E134`；`server.js` 的 v2.1.0 星桥版 RELEASE 元数据、MCP 工具/接口/数据格式均未改动；视觉增强不改变权限与白名单语义。

## E133 · MCP 增强：资源/提示词白名单、资源模板与参数补全（2026-12-26）

> 属于 **v2.1.0 星桥版** 的维护增强（功能基线仍为 E130，RELEASE 元数据不变）。以下测试均为项目自测，**不是第三方安全审计**。

- **细粒度白名单：** 外部 MCP 服务器新增 `allowedResources`（资源 URI，留空=全部，支持 `*` 结尾前缀通配）与 `allowedPrompts`（提示词名称，留空=全部）；`normalizeServerInput` 支持数组或逗号/换行字符串并去重、上限 200；编辑/导入保留。`toolAllowed` 之外新增 `resourceAllowed` / `promptAllowed`。
- **权限执行：** `/mcp-servers/:id/resources` 与 `/mcp-tools/resources` 按白名单过滤并返回 `blocked`；`resources/read` 未授权返回 `403 MCP_RESOURCE_NOT_ALLOWED`；`/prompts` 与 `/mcp-tools/prompts` 同理过滤；`prompts/get` 与 `completion` 未授权返回 `403 MCP_PROMPT_NOT_ALLOWED`；停用服务器访问资源/模板/提示词/补全接口统一返回 `409 MCP_SERVER_DISABLED`。
- **资源模板与补全：** 新增 `GET /mcp-servers/:id/resource-templates`（实时 `resources/templates/list`）与 `GET /mcp-tools/resource-templates` 聚合；`/test` 缓存 `resourceTemplates` 与 `resourceTemplateCount`；新增 `POST /mcp-servers/:id/completion`（`{name, argument, value}` 代理 `completion/complete`，`ref/prompt`）；`mcp-client.js` 新增 `listResourceTemplatesVia` / `completeVia` / `listServerResourceTemplates` / `completeServerArgument` 及连接方法。
- **网页「MCP 接入」：** 表单新增「允许读取的资源 URI」「允许获取的提示词名称」输入，编辑回填；卡片显示资源/提示词白名单计数；资源浏览面板展示外部服务器声明的资源模板；`window.__E130.version` 更新为 `E133`。
- **测试：** 新增 `tests/e133-mcp-allowlist-check.py` 5/5、`tests/e133-mcp-ui-check.py` 6/6；回归 E130 10/10 + 6/6、E131 5/5 + 5/5、E132 4/4 + 6/6、E96 5/5、E88 4/4。
- **边界：** 白名单只做 URI/名称字符串匹配（不做内容级检查）；资源模板只作结构展示，不因模板放行任意读取；不代理资源级补全；外部资源/提示词内容仍不持久化。

## E132 · MCP 增强：外部资源/提示词浏览与最近调用历史（2026-12-26）

> 属于 **v2.1.0 星桥版** 的维护增强（功能基线仍为 E130，RELEASE 元数据不变）。以下测试均为项目自测，**不是第三方安全审计**。

- **调用历史：** 外部 MCP 每次工具调用（成功、工具返回 `isError`、上游异常、白名单拦截 `MCP_TOOL_NOT_ALLOWED`、停用拦截 `MCP_SERVER_DISABLED`）都会写入服务器记录 `recentCalls`，保留最近 20 条摘要（`at` 时间、`tool`、`ok`、`ms`、`code`、`error`），最新在前；不保存调用参数与结果正文，编辑/停用/启用服务器保留历史。
- **API：** `GET /mcp-servers` 每项返回 `recentCalls`；`POST /mcp-servers/:id/call` 在解析工具名后先校验停用/白名单并记录拦截，再执行并在返回前记录成功/失败摘要。
- **网页「MCP 接入」：** 服务器卡片新增「资源 N」「提示词 N」「最近调用 N」按钮；资源面板实时拉取 `resources/list` 并读取单个资源（文本或二进制占位），提示词面板实时拉取 `prompts/list`、填写 JSON 参数获取提示词消息，最近调用面板展示工具名/成功失败/耗时/错误摘要；工具调用完成后自动刷新服务器列表；`window.__E130.version` 更新为 `E132`。
- **测试：** 新增 `tests/e132-mcp-browse-check.py` 4/4、`tests/e132-mcp-ui-check.py` 6/6；回归 E130 10/10 + 6/6、E131 5/5 + 5/5、E96 5/5、E88 4/4。
- **边界：** 调用历史仅保存摘要，不记录完整参数与结果；外部资源/提示词内容仍不写入云枢数据库；`recentCalls` 上限 20 条，更早记录自动淘汰。

## E131 · MCP 增强：资源模板 / completion / 外部资源与提示词 / 白名单 / 停用与编辑（2026-12-26）

> 属于 **v2.1.0 星桥版** 的维护增强（功能基线仍为 E130，RELEASE 元数据不变）。以下测试均为项目自测，**不是第三方安全审计**。

- **版本与协议一致性：** `mcp.js` 的 `SERVER_VERSION` 与 `mcp-client.js` 的 `CLIENT_INFO.version` 修正为 `2.1.0`；`initialize` 能力增加 `completions: {}`。
- **资源与补全：** 新增 `resources/templates/list`（`yunshu://file/{id}`、`yunshu://folder/{id}`）；`resources/read` 支持 `yunshu://folder/<id>`（返回最多 500 个直接子项 JSON，`root` 表示根目录，不存在或已回收返回错误）；实现 `completion/complete`（`summarize_file`/`share_file` 的 `id` 参数按 id/文件名前缀匹配最多 20 个文件 id 并返回 total/hasMore；`share_file` 的 `days` 返回 1/3/7/30）。
- **工具增至 33 个：** 新增 `yunshu_list_external_resources`、`yunshu_read_external_resource`、`yunshu_list_external_prompts`、`yunshu_get_external_prompt`，通过内部 REST API 代理读取外部 MCP 资源与提示词（仅管理员）。
- **外部 MCP 客户端增强：** 工具列表分页并保留 `annotations`/`outputSchema`；`testServer` 在对方声明 `resources`/`prompts` 能力时读取并缓存资源与提示词；新增 `listServerResources`/`readServerResource`/`listServerPrompts`/`getServerPrompt` 辅助；`normalizeServerInput` 支持 `allowedTools`（数组或逗号分隔，上限 200）与 `toolAllowed()`。
- **管理 API：** `PATCH /mcp-servers/:id` 切换 `enabled`；`GET /mcp-servers/:id/resources`、`POST /mcp-servers/:id/resources/read`、`GET /mcp-servers/:id/prompts`、`POST /mcp-servers/:id/prompts/get`；`GET /mcp-tools` 只聚合启用服务器且白名单允许的工具，并返回 `blocked` 数；新增 `GET /mcp-tools/resources`、`GET /mcp-tools/prompts`（支持 `server_id` 过滤）。白名单外调用返回 `403 MCP_TOOL_NOT_ALLOWED`，停用服务器调用返回 `409 MCP_SERVER_DISABLED`；导入 `mcpServers` 保留 `allowedTools`。
- **网页「MCP 接入」：** 服务器卡片显示工具/资源/提示词/白名单计数与「已停用」标记；新增「编辑」（回填名称、传输、URL/命令、请求头/环境变量、超时与白名单，保存后自动重测且不产生重复项）、「停用/启用」；调用下拉只列出白名单允许的工具，停用服务器的调用按钮禁用；`window.__E130.version` 更新为 `E131`。
- **测试：** 新增 `tests/e131-mcp-enhance-check.py` 5/5（版本/33 工具/模板、folder+completion、分页+注解、外部资源/提示词与代理工具、白名单/停用/编辑/导入、viewer 403）；新增 `tests/e131-mcp-ui-check.py` 5/5（白名单与能力计数、编辑回填/改名不重复、停用/启用、调用下拉过滤、390×844 与 0 console/page error）。回归 E130 10/10、E130 UI 6/6、E96 5/5、E88 4/4。
- **边界：** 外部资源/提示词只做列出与读取代理，不缓存内容进云枢数据库；不实现 `resources/subscribe`、sampling、elicitation 等扩展；`completion/complete` 只覆盖内置 3 个 Prompt 的上述参数。

## E130 · v2.1.0 星桥版：MCP 双向支持（服务端 + 客户端 + 网页面板）（2026-12-26）

> 版本说明：**v2.1.0 星桥版** 是 E130 的新版本打包名，以 E130 为功能基线；`v2.0.0 最终版` 仍是 E88 发布打包名与历史记录。以下测试均为项目自测，**不是第三方安全审计、渗透测试报告或生产认证**。

- **版本与包名：** `server.js` 的 `RELEASE` 更新为 `version:'2.1.0', baseline:'E130', codename:'星桥', releasedAt:'2026-12-26'`；新增 `docs/MCP支持.md`、`docs/en/MCP.md`、`docs/RELEASE_v2.1.0.md`；官网 `landing.html` 与 README/CHANGELOG 同步 v2.1.0 星桥版叙事并保留 v2.0.0 最终版/E88 历史。
- **云枢作为 MCP 服务端：** 新增零依赖 `mcp.js`，在 `server.js` 挂载 `POST /mcp`（JSON-RPC 2.0 / Streamable HTTP，协议版本 `2025-06-18`/`2025-03-26`/`2024-11-05`）、`GET /mcp/info`、`DELETE /mcp`（204）与 `GET /mcp`（405）；提供 29 个工具（文件列表/详情/搜索/读取/写入/版本/还原/移动/重命名/收藏/回收站/永久删除确认、分享创建/列表/详情/删除、本地 AI 检索/问答/摘要、管理员统计/用户/审计、下载队列、外部 MCP 工具代理、通用 API 逃生舱）、`yunshu://file/<id>` Resources 与 3 个 Prompts；另提供 `node mcp.js --url ... --token ...` stdio 桥接（逐行 JSON-RPC，日志只写 stderr）。工具通过内部 loopback 调用既有 REST API，复用现有鉴权、配额、回收站、隔离文件、版本、审计与资源规则；支持 Bearer 访问令牌、应用专用密码（受 read/write 作用域与既有文件 API 根限制）和同源登录会话（内部调用自动构造同源 Origin 通过 CSRF）。
- **云枢作为 MCP 客户端：** 新增零依赖 `mcp-client.js`（Streamable HTTP 客户端兼容 JSON/SSE 响应、回传 `Mcp-Session-Id` / `MCP-Protocol-Version`；stdio 子进程 `shell:false`、20 秒默认超时）；`server.js` 新增 `/mcp-servers`（列表/新增更新/导入/删除/测试/工具/调用）与 `/mcp-tools` 聚合接口，仅管理员可用；配置存储在 `data/db.json` 的 `mcpServers`；`POST /mcp` 的 `yunshu_list_external_tools` / `yunshu_call_external_tool` 可代理调用已接入的外部工具。
- **网页「MCP 接入」面板：** `index.html` 新增 E130 样式与脚本注入（左侧导航入口，隐藏于公共投递版），支持查看端点与 29 个工具、复制端点 / HTTP 配置 / stdio 配置、添加外部 HTTP/stdio MCP 服务器并自动测试拉取工具、调用工具（JSON 参数校验与结果展示）、导入 `mcpServers` JSON、删除确认；390×844 下渲染为底部弹层且无横向溢出。
- **鉴权与边界：** `/mcp` 未登录返回 401；viewer/只读成员仅可读工具，写工具被拒绝；只读应用令牌 POST `/mcp` 可读不可写；应用令牌不能管理 `/mcp-servers`；普通成员不能管理外部 MCP；`yunshu_api_request` 禁止访问 `/mcp`、`/auth`、`/dav`，永久删除必须 `confirm:true`。公共投递版不开放 MCP 端点与面板。
- **测试：** 新增 `tests/e130-mcp-check.py`（10/10 组）覆盖 HTTP MCP 协议握手、错误码、资源与提示词、文件读写/覆盖/二进制/版本/资源、移动/重命名/收藏/分享/撤销、回收站/永久删除确认、管理员工具与通用 API 边界、会话 CSRF 与只读令牌、stdio 桥接、外部 HTTP/stdio MCP 客户端、导入/聚合/删除与鉴权错误；新增 `tests/e130-mcp-ui-check.py`（6/6 组）用 Playwright 验证导航入口、端点与工具清单、复制端点、添加并自动测试外部 HTTP MCP、工具调用与非法参数、导入与删除、390×844 布局及 0 console/page error。CI 新增脚本自动纳入 `tests/` 分片。
- **验证范围：** 仅本地 headless Chromium 与 Node 实测；外部 MCP 兼容性仅覆盖标准 Streamable HTTP 与按行 JSON-RPC 的 stdio，未验证旧版独立 SSE 传输与真实第三方 MCP 服务器生态；stdio 子进程能力会执行管理员配置的本机命令，需只配置可信服务器。

## E126 · 可打断手势与性能/无障碍收口：抽屉居中基准、面板 1:1 下拉与关闭中重抓（2026-12-24）

> 版本说明：`v2.0.0 最终版` 仍是 E88 发布打包名，并不意味着功能冻结；当前源码维护到 E126。以下测试均为项目自测，**不是第三方审计、渗透测试报告或生产认证**。

- **背景与审计：** 用户勾选 `interrupt-ui` / `gestures` / `animate-expo` / `animation-performance` / `apple-design` / `animate` 六个技能；先读技能并审计 `index.html` / `landing.html`，`animate-expo` 为 React Native/Expo 专用、本项目为原生单文件 Web 不套用，其余五个落地。输出 `animation-plans/003-interruptible-gestures-and-performance.md`（interrupt-ui Where/Interrupted/Fix 表、手势状态机、animation-performance Finding 表、Before/After 审查表，Verdict: Approve）。
- **E48 移动详情抽屉：** 修复拖动直接写 `translate3d(0,0,0)` 覆盖 CSS `translate(-50%,0)` 导致抽屉水平跳 195px 的根因；`currentPos()` 用 `DOMMatrixReadOnly` 读 presentation x/y，拖/回弹/关闭全程保留 `baseX`；引入 `settle` 会话 + `cancelSettle()` / `startSettle()`，关闭中再次抓住会取消旧 timer/listener、从当前 y 继续、回拉保持打开；结束清理 inline 后与 CSS 居中目标一致无跳动。
- **E62 快捷面板：** `animation:none!important` + transition 260/180ms 入场（`@starting-style`）+ `is-closing` 退场，220ms 后 hidden 并清 inline；`window.__E62.resumeSwipe()` 可中断关闭；E126 IIFE 实现 1:1 下拉跟手（直接写 `transform`，不读布局属性）、scrim opacity 进度联动、上拉 rubber-band `-14px`（×.16）、90ms 速度窗口（`vy=.7*prev+.3*inst`）、关闭阈值 `max(64,min(140,h*.28))` 或 `vy>.55 && dy>22`（140–200ms 按速度）；关闭中 scrim `pointer-events:none` 背景可穿透，`.e62-sheet` 保持 `pointer-events:auto` 可重抓；按钮 `:active scale(.97)` 100ms 按下/160ms 松开；`touch-action:none`。
- **降级与无障碍：** E62 reduced-motion 仅 160ms 线性 opacity 且关闭即时 hidden，`data-anim=off` 0s/无 transform/即时关闭；官网新增 `prefers-reduced-transparency: reduce`（header 实色纸面、去 backdrop）、`prefers-contrast: more`（header 底边、`.f-card:not(.ink)` 加强、`.f-card.ink` 保留亮边）、reduced-motion header 无过渡；E126 覆盖层无 `transition: all`、无新增外链或库。
- **新增 E126 自测：** `tests/e126-interruptible-motion-check.py`（5/5 组）：A 静态契约（样式零外链、inline script 仍 52 且可编译、无 `transition: all`、无障碍规则）；B 移动抽屉（1:1 跟手/无 x 跳动、关闭中 25ms 重抓不跳 0、420ms 旧 timer 不抢关、回拉恢复）；C 快捷面板（transition 驱动、1:1 40px+scrim 联动、按钮 .97、快甩关闭 closing 穿透、关闭中重抓、220ms hidden 清 inline）；D reduced-motion/data-anim=off 与官网 CDP 模拟 reduced transparency + contrast + reduced-motion；E 零 console error/pageerror/外部请求。连续 **5/5**；回归 E48 **15/15**、E125 **4/4**、E124 **4/4**。
- **验证边界：** 本地 headless Chromium 与计算样式/内联脚本编译为实测；中端手机 120Hz 真机帧时序与触控手感未录屏，属【不确定】可选差距；不改后端、不改 DOM 结构。

## E125 · 动效连续性增强：Toast 过渡化、视图方向过渡、侧栏标记与官网节奏收紧（2026-12-24）

> 版本说明：`v2.0.0 最终版` 仍是 E88 发布打包名，并不意味着功能冻结；当前源码维护到 E126。以下测试均为项目自测，**不是第三方审计、渗透测试报告或生产认证**。

- **背景与审计：** 在 E124 基础上按 `ask-emil` → `improve-animations` / `find-animation-opportunities` / `choreograph` / `review-animations` 做第二轮打磨，输出 `animation-plans/002-state-continuity-and-interruptible-feedback.md`（6 项发现、5 条拒绝项，Verdict: Approve），不改 E124 已拒绝项。
- **主应用 E125：** Toast 从 `toastIn/toastOut` keyframes 改为 CSS `transition` + `@starting-style`（200ms/220ms 入场，`is-out` 160ms 同侧缩短退出，可中断重定向；reduced-motion 仅保留 160ms opacity）；修正 E124 `rowIn` 的 `animation-fill-mode: both` 在动画结束后以 `transform:none` 压住 `.tile:hover`/`:active` 的问题（改 `backwards`，恢复卡片 hover 抬升）；包装 `goView` 按侧栏顺序设置 `e125-view-down/up`，旧视图 130ms、新视图 220ms 纵向方向 View Transition，并清除残留 `e124-nav-*`；通用列表过渡收紧为 130/220ms；侧栏激活标记改常驻 `::before` 并做 180ms/160ms 连续过渡；粗指针网格 `:active` `scale(.985)`/100ms、行按下背景 `--paper-3`；`prefers-reduced-motion` 与 `data-anim=off` 关闭位移与 View Transition。
- **官网 E125：** 工作流面板去掉父级位移，仅保留 140ms opacity 交叉淡入；子项保留 `e57ItemIn` 名称，收紧为 240ms + `0/20/40/55/68/78ms` 非均匀错峰；进度条 620ms/60ms；FAQ 保留 `e57FaqIn` 名称，收紧为 240ms/40ms + 高度 300ms，补问题色变 180ms 与加号 0.92/100ms 按压；reduced-motion / `data-anim=off` 全部无位移。
- **新增 E125 自测：** `tests/e125-motion-continuity-check.py`（4/4 组）：A 静态契约（样式零外链、inline script 数仍 52、全部可编译）；B 桌面（Toast transition/中断/连发、侧栏标记过渡、视图 down/up 方向与通用 220ms VT、残留 e124 清理、网格 hover 恢复）；C 触屏/降级（粗指针按压与无粘滞 hover、reduced-motion/data-anim=off 无位移/无 VT）；D 官网（工作流 240ms/78ms、FAQ 240ms/40ms、降级）。连续 3 次 **4/4**；回归 E124 4/4、E57 6/6、E55 10/10、E68 4/4、E48、E83 4/4。
- **CI 与边界：** 新脚本成为 `tests/` 第 80 个脚本，自动进入 4 分片 `full-regression` 矩阵。仅修改 `index.html`、`landing.html`、新增测试、`animation-plans/` 与文档；未修改 `server.js` 后端、权限/隔离逻辑、既有动画名与降级契约；不新增依赖/外链。测试为隔离临时目录、随机端口与真实 `node server.js` 进程的本地自测。

## E124 · UI 动效全面升级：Emil 动效审计、编排、触感与无障碍门控（2026-12-23）

> 版本说明：`v2.0.0 最终版` 仍是 E88 发布打包名，并不意味着功能冻结；当前源码维护到 E126。以下测试均为项目自测，**不是第三方审计、渗透测试报告或生产认证**。

- **背景与审计：** 按 `ask-emil` 路由到 `improve-animations` / `find-animation-opportunities` / `choreograph` / `review-animations`，对主应用 `index.html` 与官网 `landing.html` 做只读审计，输出 `animation-plans/README.md`（8 项发现、4 条采纳机会、4 条拒绝项）与 `animation-plans/001-motion-choreography-and-tactility.md`（自包含计划 + Before/After 审查表与 Verdict: Approve）。采用独立覆盖层，不改既有 E48/E55/E56/E57/E68/E83 动画名与降级契约，不新增依赖或外链，不改后端。
- **主应用 E124 动效层：** 列表/网格 `rowIn` 保持名称、时长由 500ms 收紧到 `240ms var(--ease)`；首屏首波（1500ms 窗口）由 JS 给条目加 `e124-item-enter` 并覆写模板 inline `animation-delay`，前 8 项按 `0/30/55/75/90/105/120/130ms` 非均匀错峰、其余 130ms；搜索浮层 `e124PopIn` `180ms var(--ease)` 从 `top right` 以 `scale(.96)+translateY(-4px)` 展开；右键菜单 `transform-origin` 按钳制后的 `left/top` 计算点击点相对坐标；桌面抽屉改为 `transform var(--dur-sheet) var(--ease-drawer), opacity 200ms var(--ease)`，≤940px 侧栏同曲线、遮罩常驻 `opacity 200ms` 收放；`.btn/.pill/.chip/.avatar/.crumbs button/.ctx button/.search-pop .sp-item` 等统一 `scale:.97` 按压，按下 100ms / 松开 160ms（不覆盖既有定位 transform）；目录 View Transition 区分 `html.e124-nav-fwd/back`，新视图分别从右/左 `14px` 进入、旧视图 `8px` 退出，旧 `140ms` 新 `240ms var(--ease)`，方向类保留 1600ms 覆盖异步加载；`@media (hover:none),(pointer:coarse)` 清零所有 hover 位移/旋转/扫光，reduced-motion 与 `data-anim=off` 禁用新动效并保留可用性。
- **官网 E124 动效层：** 补齐 `.btn/.lang-toggle/.flow-tab` 按压 `scale:.97`（100ms/160ms）；粗指针关闭卡片/图标 hover 位移、关闭卡片抬升与按钮扫光；修复 `.js .reveal.is-in` 高优先级 `transform:none` 压掉 `.f-card:hover` 抬升的既有问题，细指针下 `.js .f-card.reveal.is-in:hover{ transform:translateY(-3px) }`，reduced-motion 与 `data-anim=off` 高优先级归零。
- **新增 E124 自测：** `tests/e124-motion-polish-check.py`（4/4 组）：A 静态契约（E124 样式零外链、inline script 总数仍 52、全部可编译）；B 桌面（240ms + 8 项非均匀错峰、按钮按压 0.97 / 100ms、搜索浮层 `e124PopIn` 180ms top-right 原点、右键菜单原点跟随点击点并钳制、进入/返回方向 VT 类与动画、抽屉 360ms/`--ease-drawer`）；C 触屏与降级（粗指针 hover 无位移、侧栏 360ms 与遮罩 200ms、reduced-motion/`data-anim=off` 无位移动效且仍可用）；D 官网（细指针卡片 hover 抬升、按压 0.97、粗指针卡片/图标/扫光归零、reduced-motion 降级）。改后连续 3 次 **4/4**；回归 E48 **15/15**、E57-landing **6/6**、E68 **4/4**、E83 通过。
- **CI 与边界：** 新脚本成为 `tests/` 第 79 个脚本，自动进入 4 分片 `full-regression` 矩阵。仅修改 `index.html`、`landing.html`、新增测试与 `animation-plans/` 文档；未修改 `server.js`、后端接口、权限/隔离逻辑或既有测试契约；测试为隔离临时目录 + 随机端口 + 真实 `node server.js` 的本地自测。

## E123 · 隔离文件缩略图写入、搜索与新建分享拦截：thumb PUT、search 与 POST /shares 统一 409 FILE_QUARANTINED（2026-12-23）

> 版本说明：`v2.0.0 最终版` 仍是 E88 发布打包名，并不意味着功能冻结；当前源码维护到 E126。以下测试均为项目自测，**不是第三方审计、渗透测试报告或生产认证**。

- **问题与根因：** ① `PUT /files/:id/thumb` 只检查属主与回收站，文件隔离后仍可写入 `.thumb`、改 `hasThumb` 并 bump `_rev`（E100 写入保护与 E117 隔离清缩略图遗漏的写路径）。② `GET /search` 只过滤属主与回收站，隔离文件仍可按名称/路径/正文命中返回；`/search/stats` 的 `eligibleTextFiles` 仍计入隔离文件，搜索索引同步 `doSyncSearchIndex` 对隔离文件仍尝试读取 blob（改名失败残留在原路径时会把隔离内容重新写入索引）。③ `POST /shares` 只过滤属主与回收站，隔离文件或含隔离子项的文件夹仍可新建/更新进分享，访客侧只能得到 409 或静默跳过，创建侧应直接拒绝。
- **修复：** ① thumb PUT 在回收站检查后增加 `rec.quarantine` 检查返回 409 `FILE_QUARANTINED`。② `/search` 结果循环跳过 `it.quarantine`（含 `includeTrashed=1`）；`doSyncSearchIndex` 对隔离文件跳过并删除已有索引条目；`/search/stats` 的 eligible 计数排除隔离文件；诊断隔离成功后若属主已有搜索索引文件，立即 `syncSearchIndex(o)` 清理。③ `POST /shares` 在 ids 过滤后用 `treeHasQuarantine(id, ownerId)` 检查选中项，命中返回 409 `FILE_QUARANTINED`，不创建也不更新已有分享。
- **新增 E123 自测：** `tests/e123-quarantine-thumb-search-share-check.py`（3/3 组）：① 健康文件 PUT thumb 204 且可读；隔离文件 PUT thumb 409 `FILE_QUARANTINED`、不生成 `.thumb`、`hasThumb` 保持 false、`_rev` 不变。② 隔离文件不出现在名称/正文/`includeTrashed=1` 搜索结果；`/search/stats` 仅计健康文件；reindex 后 `docs` 不含隔离文件；健康文件内容搜索与摘要正常。③ 隔离文件、含隔离子项文件夹新建分享以及已有分享更新加入隔离文件均 409 `FILE_QUARANTINED`；健康分享创建与访客读取内容正常。改前 **0/3**，改后连续 3 次 **3/3**；E122 4/4、E121 4/4、E120 4/4、E117 5/5、E80 4/4、E82 5/5、E47 20/20、E99 48/48、E100 44/44 回归通过。
- **CI：** 新脚本成为 `tests/` 第 78 个脚本，自动进入 4 分片 `full-regression` 矩阵；本阶段修改 `server.js` 的 thumb PUT、搜索索引同步/统计/结果过滤、诊断隔离后的索引清理与 `POST /shares` 隔离检查。
- **自测与边界：** 使用隔离临时目录、随机端口与真实 `node server.js` 进程。未改变缩略图格式与上传校验、搜索语法/分页/索引格式、已有分享在文件隔离后的访问语义（访客读取仍由 serveBlob 返回 409 / ZIP 不输出隔离文件）、回收站与版本逻辑；不代替第三方安全审计。

## E122 · 隔离文件预览与历史版本内容拦截：preview、versions content 与 versions diff 返回 409 FILE_QUARANTINED（2026-12-23）

> 版本说明：`v2.0.0 最终版` 仍是 E88 发布打包名，并不意味着功能冻结；当前源码维护到 E126。以下测试均为项目自测，**不是第三方审计、渗透测试报告或生产认证**。

- **问题与根因：** ① `/files/:id/preview` 只检查属主与回收站，未检查 `quarantine`，隔离后返回 200 空文本或指向 409 内容的 `contentUrl`，而不是明确的 409 `FILE_QUARANTINED`。② `/files/:id/versions/:vid/content` 只检查属主/回收站与版本文件存在性，文件被隔离后仍可直接下载隔离前的历史版本字节（GET/HEAD 均 200）。③ `/files/:id/versions/diff` 同样未检查隔离，两个历史版本之间仍可返回 diff 文本；隔离本应阻断文件内容的所有读取路径，与 E120/E121 下载、ZIP 隔离语义不一致。
- **修复：** 在 `/files/:id/preview`、`/files/:id/versions/diff`、`/files/:id/versions/:vid/content`（GET/HEAD）入口统一检查 `quarantine`，命中返回 409 `{error:'文件已被隔离，请从备份恢复后再使用', code:'FILE_QUARANTINED'}`；版本列表元数据接口保持可读但只返回元数据，版本恢复保持既有 409，不删除历史版本数据，便于备份恢复后继续查阅。
- **新增 E122 自测：** `tests/e122-quarantine-preview-versions-check.py`（4/4 组）：① 隔离文件历史版本 GET/HEAD 返回 409 `FILE_QUARANTINED`，响应不含旧版本字节；② 隔离文件两个历史版本 diff 返回 409 `FILE_QUARANTINED`，不泄露 diff 文本；③ 隔离文件文本/媒体预览返回 409，不返回空文本或 contentUrl；④ 健康文件预览、历史版本下载与 diff 正常，隔离文件版本列表元数据 200（无正文）且恢复保持 409。改前 **1/4**，改后连续 3 次 **4/4**；E120 4/4、E121 4/4、E117 5/5、E110 5/5、E62 10/10、E64 15/15、E67 4/4 回归通过。
- **CI：** 新脚本成为 `tests/` 第 77 个脚本，自动进入 4 分片 `full-regression` 矩阵；本阶段修改 `server.js` 的 preview、versions diff 与 versions content 三处隔离检查。
- **自测与边界：** 使用隔离临时目录、随机端口与真实 `node server.js` 进程。未改变版本快照生成/裁剪/恢复逻辑、版本列表字段格式、分享访客与下载队列/ZIP 逻辑；仅覆盖隔离文件的内容读取路径，不代替第三方安全审计。

## E121 · 文件夹与批量 ZIP 打包下载隔离文件拦截：/zip 与 /files/:id/download 返回 409 FILE_QUARANTINED（2026-12-23）

> 版本说明：`v2.0.0 最终版` 仍是 E88 发布打包名，并不意味着功能冻结；当前源码维护到 E121。以下测试均为项目自测，**不是第三方审计、渗透测试报告或生产认证**。

- **问题与根因：** ① `POST /zip` 只过滤属主与回收站，未检查隔离文件；`GET /zip/:zipId` 与 `/files/:id/download` 文件夹直链使用 `collectTree`，隔离文件 blob 已被改名为 `.corrupt-*`，`fs.existsSync` 不成立而被静默跳过。结果是选中隔离文件得到 201 后 404“没有可打包内容”，或含隔离子文件的文件夹输出缺少该文件的 ZIP，与 E120 下载队列统一返回 409 `FILE_QUARANTINED` 的语义不一致。② `POST /zip` 创建任务后、GET 输出前子文件被隔离时没有 live 复核。
- **修复：** ① 新增 `treeHasQuarantine(rootId, ownerId)` 递归检查文件夹子树（带 seen 防环，跳过无属主/回收站/不存在项）。② `POST /zip` 对过滤后的 ids 逐项调用 `treeHasQuarantine`，命中返回 409 `FILE_QUARANTINED`，不写入 zipJobs。③ `GET /zip/:zipId` 在构建 entries 前复核，命中时删除该 zipJob 并持久化后返回 409 `FILE_QUARANTINED`，不输出 ZIP 字节；遍历 jobs ids 时补充 `itemOwnedBy` 过滤。④ `/files/:id/download` 在文件夹打包（含 HEAD）前调用 `treeHasQuarantine`，命中返回 409 `FILE_QUARANTINED`。
- **新增 E121 自测：** `tests/e121-zip-quarantine-check.py`（4/4 组）：① 隔离文件、隔离+健康混合选择、含隔离子文件的文件夹 POST /zip 均返回 409 `FILE_QUARANTINED`；② 创建 ZIP 任务后隔离子文件，GET 返回 409 `FILE_QUARANTINED`、响应非 ZIP 且不含文件名/内容，再次 GET 返回 404 任务已失效；③ 含隔离子文件的文件夹 `/files/:id/download`（含 Range 请求）返回 409；④ 健康文件夹与健康批量选择 `/zip`（含 POST→GET）与 `/files/:id/download` 返回完整 ZIP 条目和字节，单文件健康下载正常。改前 **1/4**，改后连续 3 次 **4/4**；E120 4/4、E114 4/4、E116 5/5、E110 5/5、E118 3/3、E86 4/4 回归通过。
- **CI：** 新脚本成为 `tests/` 第 76 个脚本，自动进入 4 分片 `full-regression` 矩阵；本阶段修改 `server.js` 的 `treeHasQuarantine` 与 `/zip`、`/files/:id/download` 隔离检查。
- **自测与边界：** 使用隔离临时目录、随机端口与真实 `node server.js` 进程；仅覆盖账号空间 `/zip` 与 `/files/:id/download`，未改变分享访客 ZIP 的隐藏语义（分享仍不会输出隔离文件内容）、正常 ZIP 输出格式与回收站行为。仍为作者自测，不构成第三方审计或生产级保证。

## E120 · 隔离文件下载快照失效与新建下载拦截：隔离后旧快照取消删 payload，新建下载 409 FILE_QUARANTINED（2026-12-23）

> 版本说明：`v2.0.0 最终版` 仍是 E88 发布打包名，并不意味着功能冻结；当前源码维护到 E120。以下测试均为项目自测，**不是第三方审计、渗透测试报告或生产认证**。

- **问题与根因：** ① `downloadJobSourcesBlocked` 只检查属主、回收站与祖先链，未检查 `it.quarantine`；文件在隔离前生成的 ready 下载快照仍可经 `/downloads/:id/content` 完整下载，`/downloads` 懒清理也不会取消它。② `/diagnostics/quarantine` 隔离文件后未调用 `invalidateDownloadJobsForIds`，旧任务与 payload 继续占用缓存且可能输出已判定损坏的内容。③ `buildDownloadPlan` 未对隔离文件返回 `FILE_QUARANTINED`：单文件或文件夹内隔离子项会走到“文件内容不存在”的通用 409，新建下载任务没有统一隔离错误码。
- **修复：** ① `downloadJobSourcesBlocked` 增加 `it.quarantine`，`GET/POST /downloads` 的懒清理会取消旧任务并删除 payload，`/downloads/:id/content` 返回 409。② 诊断隔离成功后按属主分组调用 `invalidateDownloadJobsForIds(o, ids)`，立即取消引用这些文件的单文件/文件夹 ZIP 下载任务、销毁活动输出并删除 payload，不影响无关健康文件任务。③ `buildDownloadPlan` 的 `addFile` 对 `it.quarantine` 抛 409 并带 `apiCode:'FILE_QUARANTINED'`，`POST /downloads` 错误响应返回 `code:'FILE_QUARANTINED'`，不创建任务。
- **新增 E120 自测：** `tests/e120-quarantine-download-snapshot-check.py`（4/4 组）：① 单文件 ready 快照文件被隔离后旧任务变为 cancelled、payload 删除、content 返回 409 且不泄露旧字节，同时健康文件任务保持 ready 且字节正确；② 包含子文件的文件夹 ZIP 快照在子文件隔离后取消并删 payload、content 409；③ 隔离后新建单文件下载任务返回 409 `FILE_QUARANTINED` 且任务数不增加；④ 隔离后新建包含隔离子文件的文件夹下载任务返回 409 `FILE_QUARANTINED` 且不建任务。改前 **0/4**，改后连续 3 次 **4/4**；E67 4/4、E114 4/4、E115 5/5、E117 5/5、E118 3/3、E119 5/5 回归通过。
- **CI：** 新脚本成为 `tests/` 第 75 个脚本，自动进入 4 分片 `full-regression` 矩阵；本阶段修改 `server.js` 下载计划/源校验与诊断隔离清理。
- **自测与边界：** 使用隔离临时目录、随机端口与真实 `node server.js` 进程；仅覆盖隔离文件既有快照与新建任务，未改变正常文件下载/Range/暂停续传、备份恢复后解除隔离规则与回收站语义。仍为作者自测，不构成第三方审计或生产级保证。

## E119 · 上传完成回执与过期会话静默旧内容修复：取消/过期上传不再返回 200 recovered（2026-12-23）

> 版本说明：`v2.0.0 最终版` 仍是 E88 发布打包名，并不意味着功能冻结；当前源码维护到 E119。以下测试均为项目自测，**不是第三方审计、渗透测试报告或生产认证**。

- **问题与根因：** ① `POST /uploads/:id/complete` 在上传清单缺失（上传会话被 DELETE 取消、超过 10 分钟 TTL 被清理、进程重启或清单丢失）时，只要目标文件原本已有内容且 blob 存在，就直接返回 200 `{recovered:true, size, revision, etag}`；覆盖上传旧文件时，客户端会把旧内容误判为新上传成功，造成静默数据丢失。② 合并成功后原清单被删除，导致无法区分“成功提交后的幂等重试”与“从未提交的过期会话”；同时已完成上传无法拒绝继续 PUT 分片，完成后文件元数据又被修改时旧 complete 重试也返回 200 旧快照。③ completed 若只是留在清单里，还会被配额预留错误计入。
- **修复：** ① 合并成功后保留 `.upload.json` 为 completed 回执 24 小时，记录 `committedRevision`/`committedSize`/`committedHash`，仍删除分片；`getUploadMeta` 对 completed 回执使用 24 小时 TTL。② `complete` 遇到 completed 回执且当前 revision 与回执一致、文件内容存在时返回 200 `recovered`；回执不匹配（完成后又被修改）返回 409 `UPLOAD_CONFLICT` 并带当前 `current`；无会话一律返回 410 `UPLOAD_SESSION_EXPIRED`，移除“目标已有内容即 recovered 200”的回退。③ 已完成会话的 `PUT /uploads/:id/parts/:n` 返回 409 `UPLOAD_COMPLETED` 且不改内容；上传初始化不把 completed 回执视为可续传；`reservedBytesFor` 不计 completed 回执。
- **新增 E119 自测：** `tests/e119-upload-complete-receipt-check.py`（5/5 组）：① 已有内容文件发起新上传后被 DELETE 取消，complete 返回 410 `UPLOAD_SESSION_EXPIRED`，旧内容与修订号不变；② 上传清单 `touched` 回拨超过 10 分钟触发过期清理，complete 返回 410，清单被删、旧内容与修订号不变；③ 成功 complete 后立即重复 complete 返回 200 `recovered` 且 size/revision/etag 与当前一致，已完成会话 PUT 分片返回 409 `UPLOAD_COMPLETED` 且内容/修订号不变；④ 完成后再次上传得到 `resumed:false` 新会话，可正常覆盖并保留历史版本；⑤ 完成后重命名导致元数据变化，旧 complete 重试返回 409 `UPLOAD_CONFLICT` 且内容不变。改前 **1/5**（第 1/2/3/5 组命中缺陷），改后连续 3 次 **5/5**；E110 5/5、E111 4/4、E112 2/2、E113 4/4、E115 5/5、E100 44/44、E114 4/4、E116 5/5、E117 5/5、E118 3/3、E86 4/4 回归通过。
- **CI：** 新脚本成为 `tests/` 第 74 个脚本，自动进入 4 分片 `full-regression` 矩阵；本阶段修改 `server.js` 上传清单与 complete/parts/init/配额预留逻辑。
- **自测与边界：** 使用隔离临时目录、随机端口与真实 `node server.js` 进程；completed 回执保留 24 小时，超过 24 小时后重试 complete 返回 410，需要客户端刷新确认；未改变配额计算公式、版本快照策略与前端上传交互。仍为作者自测，不构成第三方审计或生产级保证。

## E118 · 下载入口直链与保存框回退：文件行下载直接触发原文件下载，面板保存框不可用自动回退（2026-12-23）

> 版本说明：`v2.0.0 最终版` 仍是 E88 发布打包名，并不意味着功能冻结；当前源码维护到 E118。以下测试均为项目自测，**不是第三方审计、渗透测试报告或生产认证**。

- **问题与根因：** ① E30 下载队列层把 `e10Download` 覆盖为 `add([id], item.name)`，文件行“下载”按钮、右键菜单等 `[data-download]` 入口只把文件加入队列，不再直接触发下载，用户必须再打开“传输队列”面板点“下载 / 继续”。② 面板 `startDownload()` 用 `'showSaveFilePicker' in window` 判定能力，且 `showSaveFilePicker()` 的异常落入外层 `catch` 只提示“下载暂停”；在手机浏览器、内嵌浏览器或保存框被拦截（`SecurityError`/`NotAllowedError` 等）时没有回退普通下载，点击像无响应。③ `showSaveFilePicker` 属性存在但非函数（`undefined`）时也会被误判为可用后调用失败。
- **修复：** ① E30 的 `e10Download` 覆盖恢复调用 `originalDownload(id)`（文件行按钮直接走 `/files/:id/content?download=1` 触发浏览器下载；文件夹仍走 E12 打包下载）；批量多选下载队列入口保持原样。② `startDownload()` 改用 `typeof window.showSaveFilePicker !== 'function'` 判定，picker 调用单独 `try/catch`：用户取消（`AbortError`）直接返回，其余不可用/被拦截异常立即 `openNative(job)` 回退普通直链下载（`/downloads/:id/content`）；`writeChunks` 阶段的网络/断点异常仍按原语义提示暂停可续传。
- **新增 E118 自测：** `tests/e118-download-fallback-check.py`（Playwright 真实浏览器 **3/3 组**）：① 登录账户页文件行 `button[data-download]` 点击触发浏览器下载，URL 为 `/files/:id/content?...&download=1`，下载字节一致且无 `POST /downloads`；② 模拟 `showSaveFilePicker` 不可用，打开传输队列点“下载 / 继续”触发 `/downloads/:id/content` 普通下载且字节一致；③ 模拟 `showSaveFilePicker` 抛 `SecurityError`，同样自动回退普通下载且无暂停提示/无 POST。改前 **0/3**（三组均因只入队或未回退失败），改后连续 3 次 **3/3**；`node --check server.js` 通过；E117 5/5、E86 4/4、E61 14/14 回归通过。
- **CI：** 新脚本成为 `tests/` 第 73 个脚本，自动进入 4 分片 `full-regression` 矩阵；本阶段未改后端 `server.js`。
- **自测与边界：** 测试为隔离临时目录、随机端口与 headless Chromium 上的浏览器自测，未覆盖所有真实手机厂商浏览器/内置 WebView 差异；仍为作者自测，不构成第三方兼容性认证或生产级保证。

## E117 · 分享在线编辑隔离与限速：禁止写回隔离文件、清理旧缩略图、30 次/分钟限速（2026-12-22）

> 版本说明：`v2.0.0 最终版` 仍是 E88 发布打包名，并不意味着功能冻结；当前源码维护到 E117。以下测试均为项目自测，**不是第三方审计、渗透测试报告或生产认证**。

- **问题与根因：** ① 分享在线编辑 `PUT /s/:slug/content/:id` 在锁内只检查文件类型与 `rec.trashed`，漏检 `rec.quarantine`；而属主编辑、WebDAV PUT、秒传与上传完成均拒绝隔离文件，导致持有编辑分享的访客可把新内容写回被隔离文件（写回 blob 且不生成版本），绕过 E99 隔离保护。② 分享编辑成功后只更新 `size/hasContent/mime/modified/_rev`，未调用 `dropThumbOnContentChange()`，旧 `.thumb` 与 `pub().hasThumb` 继续存在并返回；`/diagnostics/quarantine` 隔离损坏文件时只移走 blob，也不清理旧缩略图，`/files/:id/thumb` 未检查 `rec.quarantine`，隔离后仍可能返回旧图。③ 分享在线编辑没有按 IP 限速，匿名访客可高频写入触发版本快照、活动与通知刷屏并占用磁盘 I/O（留言已有 30 次/分钟限速）。
- **修复：** ① 分享编辑在 DB 锁内发现 `rec.quarantine` 时终止流程并返回 409 `FILE_QUARANTINED`，不写临时文件/blob、不生成版本，隔离标记与损坏备份保持原状。② 分享编辑覆盖内容成功后调用 `dropThumbOnContentChange(id, rec)` 删除旧 `.thumb` 并清除 `hasThumb`；隔离循环中对被隔离文件同样调用该函数；`GET /files/:id/thumb` 对 `rec.quarantine` 返回 404。③ 新增 `shareEditHits` 按客户端 IP 限制分享编辑 30 次/分钟，超限返回 429 `EDIT_RATE_LIMITED`（在读取请求体前拒绝，不改动文件），复用 5 分钟定时清理过期键。
- **新增 E117 自测：** `tests/e117-share-edit-boundary-check.py`（**5/5 组**）：① 隔离文件经分享编辑返回 409 `FILE_QUARANTINED`，blob 未被重建、损坏备份仍在、无版本生成、隔离标记保留、属主读取仍 409；② 分享编辑成功后旧缩略图文件删除、GET thumb 404、`hasThumb=false`、版本快照保留旧内容；隔离损坏文件同样清理缩略图且 GET thumb 404；③ 独立服务上 30 次分享编辑成功，第 31 次 429 `EDIT_RATE_LIMITED` 且内容保持第 30 次结果；④ If-Match 冲突 409/匹配 ETag 成功、父目录入回收站编辑 404 且不写入、恢复后可编辑、暂停 410、恢复后成功；⑤ 评论访客留言/属主回复/公开页同步/跨属主 404，投递上限 409 `DROP_FULL`、成员不能删除他人提交、属主移除后进回收站并释放份数、可继续上传、重复移除幂等。改前备份 **2/5**（仅第 4、5 组契约通过，前 3 组复现缺陷），修复后连续 3 次 **5/5**；`node --check server.js` 通过；E116 5/5、E115 5/5、E100 44/44、E66 12/12、E80 留言 3/3、E54 10/10、E79 5/5、E82 5/5、E47 20/20 回归通过。
- **CI：** 新脚本成为 `tests/` 第 72 个脚本，自动进入 4 分片 `full-regression` 矩阵。
- **自测与边界：** 测试为隔离临时目录与随机端口上的 API 自测，未做浏览器端分享编辑 UI 巡检或独立渗透审计；未改变隔离文件历史版本与既有下载快照的可读语义、前端 `index.html`、数据库结构及评论/投递 API 字段；仍为作者自测，不构成第三方安全审计或生产级保证。

## E116 · 分享/投递链接权限失效联动：投递禁读已有内容、成员停用/删除即失效、ZIP 路径相对化与锁内复核（2026-12-22）

> 版本说明：`v2.0.0 最终版` 仍是 E88 发布打包名，并不意味着功能冻结；当前源码维护到 E116。以下测试均为项目自测，**不是第三方审计、渗透测试报告或生产认证**。

- **问题与根因：** ① 投递（drop）分享只应接收文件，但 `/s/:slug/content/:id` 只要求 id 在 `shareItems()` 中，而 `shareItems()` 会递归包含接收文件夹内已有文件（下载分享改投递后旧分享 slug 与文件 id 仍保留），访客可直接读取目标文件夹内已有文件内容。② `shareValid()` 只检查暂停与过期，不检查属主账户是否仍存在/启用；成员被停用或删除后其下载/投递分享仍公开可用，删除后旧投递上传仍会写入已删除账户的目录。③ `sharePath()` 一直回溯到根目录，嵌套文件夹/文件分享的 JSON `path` 与 ZIP 条目会带出共享根之外的私有祖先目录名。④ 分享 ZIP 在锁内记录下载事件时若分享已暂停/撤销只 `return` 出回调，外层仍继续 `writeHead` 输出 ZIP。⑤ 公开内容路由未接纳 HEAD，合法分享 HEAD 被落到鉴权分支返回 401。
- **修复：** ① `shareValid()` 增加 `shareOwnerValid()` 校验属主账户存在且 `enabled !== false`（`shareStatus()` 同步）；成员停用后其分享即刻 404，重新启用恢复；删除成员时新增 `purgeOwnerShares()` 清理其分享与 `shareStats`，旧投递无法再写入。② 分享内容路由在方法处理前拦截 `perm === 'drop'`，GET/HEAD 返回 403 `DROP_NO_CONTENT`；公开内容路由补入 HEAD（仅 `/s/:slug/content/:id`），合法下载分享 HEAD 正常返回头、无正文。③ `sharePath(it, ownerId, roots)` 以分享根 ids 为停止边界，嵌套文件夹/文件分享的 path 与 ZIP 条目只保留共享根内相对路径。④ ZIP 的 `withDbWriteLock` 回调返回 `zipGone` 状态（missing/paused/gone/forbidden），外层在写出响应头前按暂停 410、转投递 403、失效 404 终止。
- **新增 E116 自测：** `tests/e116-share-permission-check.py`（**5/5 组**）：① 暂停/改提取码/文件移出/移入回收站/撤销后，旧分享页、内容（含 HEAD）、ZIP、留言入口立即失效，移回/恢复/新码按预期恢复；② 投递分享拒绝读取已有文件与目标文件夹内容（403 `DROP_NO_CONTENT`），下载改投递后旧内容链接失效，投递上传仍 201 写入；③ 成员停用后其下载/投递分享与投递上传立即 404，重新启用恢复；④ 成员删除后 `/admin/shares` 不再列出、`db.shares` 清理、公开页/内容/旧投递上传 404 且不写入已删除账户目录；⑤ 嵌套目录/文件分享的 JSON path 与 ZIP 条目不含共享根之外的祖先目录名。改前备份 **1/5**（仅暂停/改码/移出/回收站/撤销回归通过，其余 4 组复现缺陷），修复后连续多次 **5/5**；`node --check server.js` 通过；E115 5/5、E114 4/4、E80 4/4、E54 10/10、E79 5/5、E82 5/5、E47 20/20 回归通过。
- **CI：** 新脚本成为 `tests/` 第 71 个脚本，自动进入 4 分片 `full-regression` 矩阵。
- **自测与边界：** 测试为隔离临时目录与随机端口上的 API 自测，未做浏览器端分享 UI 巡检或独立渗透审计；maxAccess 仍按“打开分享页”计数，本次未改其语义；仍为作者自测，不构成第三方安全审计或生产级保证。

## E115 · 队列跨重启与恢复一致性：下载 ack 生命周期、活动流下整库导入与成员删除运行时清理（2026-12-22）

> 版本说明：`v2.0.0 最终版` 仍是 E88 发布打包名，并不意味着功能冻结；当前源码维护到 E115。以下测试均为项目自测，**不是第三方审计、渗透测试报告或生产认证**。

- **问题与根因：** ① 下载任务的 pending ack 区间在 `DELETE` 取消、暂停、失败与 `retry` 后没有统一清理，`PATCH action=ack` 又不校验任务状态与凭据归属生命周期：拿旧 `X-Download-Ack-Token` 可以把已取消/失败/已暂停的任务改回 `ready` 或写入虚假已下载字节；`DELETE /downloads/:id` 也绕过了 E114 的统一取消逻辑，不清 `pendingRanges` 与 `.tmp`。② 整库导入的 `cleanupImportRuntimeState()` 虽然会删除 `download-jobs.json` 并销毁活动响应，但旧下载流的 `finish`/`close` 回调随后仍无条件调用 `saveDownloadJobs()`，把空清单 `{}` 重新写回磁盘，破坏导入后“运行时任务已清空”的保证。③ 成员账户删除只撤销会话与令牌，该成员的下载快照、断点上传 manifest/分片、打包任务仍留在磁盘占空间；服务启动加载下载队列时也不校验任务 owner 是否仍存在，离线恢复后孤儿任务与 payload 会残留到 7 天过期。④ 下载队列缺少真实进程重启与 preparing 崩溃重建的回归覆盖。
- **修复：** ① 新增 `removeDownloadPayload()` 统一删除 payload 与 `.tmp`；`DELETE` 改走 `cancelDownloadJobForSource()`；`pause` 清空 `pendingRanges`；`ack` 拒绝 `queued/preparing/paused/cancelled/failed` 状态（取消/失败任务返回 409，不再复活）；`retry` 清空旧 `pendingRanges` 与残留 payload。② 新增 `saveDownloadJobsForJob()`，仅当任务仍是当前 `downloadJobs` 中的同一对象时才落盘；`serveDownloadPayload()` 的 `finish`/`detach` 回调在整库导入或过期清理移除任务后不再改状态或重建 `download-jobs.json`；`preparing` 完成后也确认任务仍在队列，否则删除快照，避免过期清理产生孤儿 payload。③ `loadDownloadJobs()` 启动校验 `admin` 或 `db.users[ownerId]`，剔除不存在 owner 的遗留任务与 payload；新增 `cleanupOwnerRuntimeState(ownerId)` 在管理员删除成员时清理该成员的下载任务/payload、断点上传 manifest/分片/原子临时文件与 zip 任务，且不影响管理员与其他成员。④ 新增 `tests/e115-queue-restart-consistency-check.py`（**5/5 组**）：① 断点上传跨真实进程重启 resumed/received 正确并完成内容校验；② 下载任务跨重启保持 ready/校验值/Range、模拟 preparing 崩溃重建、不存在 owner 孤儿任务与 payload 加载清理；③ pause/DELETE/failed/retry 的 ack 生命周期；④ 8MiB 活动下载流未读完时执行整库导入，旧流断开、旧 payload/断点上传清除、`download-jobs.json` 不被旧 close 回调重建、导入后新任务正常；⑤ 删除成员账户清理其下载任务/payload/断点上传，管理员队列保留。修复前 **1/5**（仅上传重启通过，其余 4 组修复点失败）、修复后连续 3 次 **5/5**；`node --check server.js` 通过；E114 4/4、E113 4/4、E112 2/2、E111 4/4、E110 5/5、E109 4/4、E108 4/4、E82 5/5、E47 20/20 回归通过。
- **CI：** 新脚本成为 `tests/` 第 70 个脚本，自动进入 4 分片 `full-regression` 矩阵。
- **自测与边界：** 测试为隔离临时目录与随机端口上的 API/真实进程重启自测，未做多进程集群队列、公网网关或独立渗透审计；仍为作者自测，不构成第三方安全审计或生产级保证。

## E114 · 回收站祖先隔离与下载快照失效：父文件夹入回收站后子项直链/分享/搜索/下载/上传统一拦截，源删除后下载快照即时取消（2026-12-22）

> 版本说明：`v2.0.0 最终版` 仍是 E88 发布打包名，并不意味着功能冻结；当前源码维护到 E114。以下测试均为项目自测，**不是第三方审计、渗透测试报告或生产认证**。

- **问题与根因：** E82 将文件夹移入回收站时只标记文件夹自身 `trashed=true`，有意不级联改写子项标记以保持恢复与同步语义；但内容读取、上传、编辑、版本、分享、搜索、AI、打包、批量移动和下载任务等路径长期只检查项目自身的 `trashed`，因此直接按子文件 id 访问仍可下载/预览/编辑/上传/秒传/创建新版本或通过分享、搜索、AI 摘要、压缩包预览、下载快照读出内容，批量 `move`/`rename` 或 `POST /files` 同步还能把子项移出回收站子树。另一个缺口是 E30 下载队列把源文件快照保存在 `download-jobs.json` 与 `tmp/download-<id>.payload`（TTL 7 天），`/downloads/:id/content` 仅检查任务归属/状态/payload 是否存在，不检查源项目当前是否仍在回收站或已删除；把源移入回收站或彻底删除后，快照仍可下载且 payload 保留到过期。
- **修复：** ① 新增 `trashAncestorBlocked(it, ownerId)` 与 `trashBlocked(it, ownerId)`：沿 `parent` 链校验祖先归属、存在与 `trashed`，并带循环保护；`parentIsValid()` 同时拒绝父文件夹在回收站祖先链下的新建/移动/复制。② 在 `files/:id` 内容/下载/预览/缩略图/版本列表/版本内容/版本 diff/版本恢复/在线编辑/上传初始化/分片/合并/秒传、PATCH 元数据（阻止重命名/移动/改 trashed 状态）、POST `/files` 同步更新、缩略图上传、批量 `move`/`rename`、收集移除、分享列表 `shareItems()`/创建分享/投递目标上传、访客分享内容/打包、默认搜索、AI 语料与摘要、压缩包预览/打包任务、审批创建、共享库添加/读取、`e81ItemLive` 中统一使用祖先链判定；GET 读取返回 404，写入返回 409 `IN_TRASH`，错误信息标明先还原父文件夹。保留 E82 的批量 `trash` 与恢复语义，不级联改写子项 `trashed`。③ 新增 `downloadJobSourcesBlocked()`、`pruneInvalidDownloadJobs(ownerId)`、`invalidateDownloadJobsForIds(ownerId, ids)` 与 `cancelDownloadJobForSource()`：PATCH 入回收站、批量 overwrite 替换、批量 trash、收集移除、`POST /files` 入回收站与 `deleteTree` 递归删除时按 `e82Tree()` 子树立即取消引用该源的下载任务、销毁活动响应、清空待确认区间、删除 payload 与 `.tmp`；`/downloads` 入口懒清理旧版本遗留的失效任务（已取消标签保留，不复活）。
- **新增 E114 自测：** `tests/e114-trash-descendant-snapshot-check.py`（**4/4 组**）覆盖：① 祖父文件夹入回收站后，未级联标记的子文件按 id 直链的 content/download/preview/thumb/版本/版本 diff/上传初始化/分片/合并/秒传/在线编辑/版本恢复/缩略图上传/重命名/移动/新建子项/POST 同步/批量移动与重命名全部被拒，子项 `trashed` 标记保持未改写；恢复父文件夹后访问恢复。② 已有子文件分享、访客内容与打包、新建分享、文件夹分享下的嵌套回收站文件夹均不再暴露内容。③ 搜索、AI 摘要、压缩包预览、打包任务、下载任务创建与批量移动均跳过或拒绝隐藏子项，恢复后恢复。④ 文件夹快照在父文件夹入回收站、子文件直接入回收站、单文件永久删除、父文件夹永久删除四种场景下均立即变为 `cancelled`、payload 被删除、content 返回 409 `DOWNLOAD_NOT_READY`，恢复父文件夹不复活旧任务且新任务可用。改前备份 **0/4**、修复后连续 3 次 **4/4**；`node --check server.js` 通过；E113 4/4、E112 2/2、E111 4/4、E110 5/5、E109 4/4、E104 3/3、E82 5/5、E61 14/14、E53 9/9、E81 4/4、E64 15/15、E74 6/6、E47 20/20 回归通过。
- **CI：** 新脚本成为 `tests/` 第 69 个脚本，自动进入 4 分片 `full-regression` 矩阵。
- **自测与边界：** 测试为隔离临时目录与随机端口上的 API 自测，未做浏览器端 E82 回收站界面回归、真实公网网关或独立渗透审计；未级联改写子项 `trashed` 是刻意保留的 E82 数据语义，因此依赖祖先链判定的入口需继续保持 `trashBlocked` 调用。仍需项目自测而非第三方安全审计。

## E113 · 上传失败恢复与完成后本地态收尾：可重试失败保留占位/快照与队列重试，完成释放本地 Blob（2026-12-22）

> 版本说明：`v2.0.0 最终版` 仍是 E88 发布打包名，并不意味着功能冻结；当前源码维护到 E113。以下测试均为项目自测，**不是第三方审计、渗透测试报告或生产认证**。

- **问题与根因：** ① 新建文件上传遇到可重试的 5xx/网络失败时，catch 会删除服务端占位与本地 DB 记录，但 IndexedDB 仍保留待传文件；刷新后 E43 找不到对应占位就丢弃快照，文件被静默遗忘。同时失败队列项被移除，提示“请重试”却没有重试入口。② 上传成功后本地对象仍保留 `blob:` URL 与 `_e43Restored` 标记，E112 `e14KeepLocalPending` 会一直把它当成本地待传对象；若另一设备更新同一文件，`e10Pull` 虽合并新元数据却继续保留旧本地 `blobUrl`，预览/下载读到旧内容。③ 秒传成功与分片完成路径未统一清理 E43 快照，永久失败删除占位时也未同步清理 IndexedDB 快照。
- **修复：** 可重试失败（网络/408/429/5xx）保留服务端占位、本地 DB 项、`blob:` URL 与 E43 快照；失败队列项保留并把按钮改为「重试」，点击后以同一对象重新 `e10Upload`，成功后自动退场。永久性失败（非 409 的 4xx）仍删除占位并同步调用 `e43ForgetUpload`。新增 `e16FinalizeLocal()`：上传成功后把 `blobUrl` 切回服务端内容地址、清除 `_e43Restored`/`_e16Paused`/`_uploadId`/`_e16Cancelled`，并延迟回收旧 `blob:` URL；秒传与分片完成统一清理 E43 快照，`finally` 继续标记 `ctl.done`。启动时的 `e43RestoreUploads` 若发现当前页面已为同一记录建立上传控制态或活跃队列项则跳过，避免慢启动环境中恢复定时器与刚发起的新上传并发，产生重复队列项与同文件并发上传。
- **新增 E113 自测：** `tests/e113-upload-recovery-lifecycle-check.py`（**4/4 组**）覆盖：① 完成上传后释放本地 blob/恢复标记，另一设备更新同一文件内容后 `e10Pull` 读到远端新内容；② 分片 PUT 模拟 500，保留占位/DB/快照/失败队列项，解除故障点击「重试」成功且队列退场；③ 可重试失败后刷新页面，E43 IndexedDB 自动恢复同一占位并续传完整内容、清理快照；④ 上传初始化模拟 400 永久失败，删除占位与本地记录并清理快照。改前备份 **0/4**、修复后连续 3 次 **4/4**；E112 2/2、E111 4/4、E110 5/5、E109 4/4、E104 3/3 回归通过（E104 首轮遇到一次页面刷新期间 `document.body` 瞬时为空的自测抖动，单跑 3/3 通过）。首轮 GitHub CI 在较慢启动环境下复现了恢复定时器与新上传并发导致的重复队列项（E113 第 2 组严格模式点击命中「重试」与「暂停」两个队列项），补充上述归属跳过逻辑并在测试中断言同名队列项唯一，后续连续两轮 4/4 通过。
- **CI：** 新脚本成为 `tests/` 第 68 个脚本，自动进入 4 分片 `full-regression` 矩阵。
- **自测与边界：** 测试通过 Playwright 路由拦截模拟 5xx/400 与 IndexedDB 读取，未模拟真实浏览器存储配额不足/隐私模式；仍为源码与项目自测，不是第三方安全审计。

## E112 · 待重试/暂停上传本地文件保留：增量拉取合并时保持同一对象与 blobUrl/_e16Ctl（2026-12-22）

> 版本说明：`v2.0.0 最终版` 仍是 E88 发布打包名，并不意味着功能冻结；当前源码维护到 E112。以下测试均为项目自测，**不是第三方审计、渗透测试报告或生产认证**。

- **问题与根因：** E14 增量拉取 `e10Pull` 收到服务端变更项后用服务端对象整体替换 `DB[i]`；若本地项正处于上传冲突刷新后待重试、暂停中或 E43 刷新恢复状态，会丢失本地 `blobUrl`（`blob:` URL）与 `_e16Ctl`/`_uploadId`/`_e16Paused` 等运行时字段。重试时可能改传服务端旧内容（`blobUrl` 已被替换为内容地址）或暂停上传失去控制态而卡住。
- **修复：** 新增 `e14KeepLocalPending()` 与 `e14MergePulled()`：对持有 `blob:` 本地待传 URL、未完成且未取消的上传控制态（`_e16Ctl` 且非 `cancelled/done`）或 `_e43Restored` 标记的旧对象，用 `Object.assign` 合并服务端新元数据（name/etag/revision 等）并保留旧对象身份、`blobUrl` 与全部 `_` 运行时字段；普通项仍用服务端对象并绑定内容 URL。`reset:true` 权威替换分支在清空 DB 前先保存旧对象映射，同样保留待传对象。E16 `e10Upload` 在 `finally` 设置 `ctl.done=true`，使完成/失败后的控制态不再被误判为“活跃上传”。
- **新增 E112 自测：** `tests/e112-pending-upload-pull-check.py`（**2/2 组**）覆盖：① 浏览器给目标挂本地 Blob，服务端改名使上传 409 刷新，再改名并显式 `e10Pull`；断言同一 DB 对象、`blobUrl` 仍为 `blob:`、`_e16Ctl` 仍在、name/etag 已合并；不重建 Blob 直接重试成功，下载内容 SHA 等于本地新 Blob（而非服务端旧内容），etag/revision/size 回写且无额外冲突副本。② 浏览器挂本地 Blob 并 `_e16Paused=true` 开始上传，待停在暂停门后服务端改名并 `e10Pull`；断言同一对象/blobUrl/暂停标志/`_e16Ctl.paused` 保留，解除暂停后使用合并的新 etag 直接续传完成，内容 SHA 正确且无冲突副本。改前备份 **0/2**、修复后连续 3 次 **2/2**；E111 4/4、E110 5/5、E109 4/4、E104 3/3 回归通过。
- **CI：** 新脚本成为 `tests/` 第 67 个脚本，自动进入 4 分片 `full-regression` 矩阵。
- **自测与边界：** E112 **2/2**、E111 **4/4**、E110 **5/5**、E109 **4/4**、E104 **3/3** 通过。测试覆盖内存对象身份与 blobUrl 保留；刷新页面后的待传文件仍依赖 E43 IndexedDB 恢复，本次未新增 IndexedDB 配额/隐私模式专项测试；仍为源码与项目自测，不是第三方安全审计。

## E111 · 前端并发冲突与反向代理上传下载复核：秒传/上传 If-Match、ETag 回写与运行时字段隔离（2026-12-22）

> 版本说明：`v2.0.0 最终版` 仍是 E88 发布打包名，并不意味着功能冻结；当前源码维护到 E111。以下测试均为项目自测，**不是第三方审计、渗透测试报告或生产认证**。

- **秒传冲突保护：** `POST /uploads/check` 在所有权/回收站/隔离检查后、哈希查找前校验 `If-Match`；陈旧 ETag 返回 `409`、`code: UPLOAD_CONFLICT` 与 `current`，不再直接硬链接覆盖目标内容。秒传成功响应补充 `etag`、`revision` 与 `ETag` 响应头；无 `If-Match` 的旧客户端保持兼容。
- **前端错误载荷：** E14 `e10Fetch` 对非 2xx 响应克隆并解析 JSON 到 `err.data`，同时保留 `e10Status` 与 `err.status`，使 E16 能识别 `SYNC_CONFLICT` / `UPLOAD_CONFLICT`（普通错误消息仍为 `HTTP x`，兼容既有逻辑）。
- **元数据同步：** E16 `e10Sync` 的 `PATCH /files/:id` 携带 `If-Match`；新增 `e16ApplySaved()` 在创建、PATCH、404 后补建成功时回写 `etag`/`revision`。`SYNC_CONFLICT` 时用服务端 `current` 刷新本地项、把 `conflictCopy` 加入数据库与快照并提示；413 分支修复 `splice(-1,1)` 误删，普通 4xx 仅在该项仍存在时刷新快照。
- **上传/秒传冲突与回写：** E16 `e10Upload` 的秒传探测和分片上传初始化均携带 `If-Match`；秒传探测的 409/413/401 直接抛出，不降级成普通上传掩盖冲突；秒传与分片完成成功回写 `etag`/`revision`/`hasContent`/`size`/`modified` 并更新本地快照；`409 UPLOAD_CONFLICT` 用 `current` 刷新版本信息、保持本地待传内容并可重试，不删除服务端记录或新建占位，提示「云端文件已被其他设备修改，已刷新版本信息，请确认后重试」。
- **运行时字段隔离：** `e10Clean` 剔除 `blobUrl` 及全部以 `_` 开头的本地运行时字段（如 `_e16Ctl`、`_uploadId`、`_e16Paused`），避免定时拉取/渲染/持久化与上传并发时把运行时变化当成元数据 diff，触发带旧 `name`/`etag` 的假 PATCH 并产生冲突副本。
- **新增 E111 自测：** `tests/e111-upload-sync-proxy-check.py`（**4/4 组**）覆盖：① 直连隔离服务的秒传 `If-Match` 冲突/新鲜秒传 etag 一致性/旧客户端兼容/分片初始化冲突；② 浏览器端连续改名与 etag 回写、服务端先改导致 `SYNC_CONFLICT` 冲突副本；③ 浏览器端秒传与 1.1MiB（3×512KiB）分片上传的陈旧 `If-Match` 冲突刷新、重试成功、内容 SHA 与元数据回写、上传后立即改名不产生额外冲突副本、服务端无下划线运行时字段泄漏；④ 真实本地 HTTP 反向代理（后端 Host 改写为内部地址、请求携带公网 `Origin`/`Referer`/`Sec-Fetch-Site`、后端配置 `trustedOrigins`）登录/创建/改名、2MiB+12345 字节文件 5 片上传、陈旧 If-Match 409、传 0/1 片后重新 init 返回 `resumed:true`/`received:[0,1]` 后续传完成、`Range: bytes=1048576-2097151` 返回 206 精确字节与 `Content-Range`、HEAD 长度与完整下载 SHA 一致。改前备份 1/4、修复后连续多次 4/4；E110 5/5、E109 4/4、E104 3/3 回归通过。
- **CI：** 新脚本成为 `tests/` 第 66 个脚本，自动进入 4 分片 `full-regression` 矩阵。
- **自测与边界：** E111 **4/4**、E110 **5/5**、E109 **4/4**、E104 **3/3** 通过。反向代理组使用本地真实 HTTP 代理模拟 Host 改写与公网 Origin，不等同于真实公网网关/WAF 全链路；本次仍为源码与项目自测层面的并发/反代复核，不是第三方安全审计。

## E110 · 上传/下载链路全面排障：Range/空文件 416、回收站下载隔离、上传目标拦截与旧缩略图清理（2026-12-21）

> 版本说明：`v2.0.0 最终版` 仍是 E88 发布打包名，并不意味着功能冻结；当前源码维护到 E110。以下测试均为项目自测，**不是第三方审计、渗透测试报告或生产认证**。

- **Range 与空文件：** `serveBlob()` 修复 `Range: bytes=-0` 计算出 `start>end` 非法区间并误走流式异常（此前可能返回 404 或 200 空响应），空文件的任意字节区间统一返回 416 `Content-Range: bytes */0`；`/files/:id/download` 与 `/downloads/:id/content` 的 Range/HEAD 语义保持一致，多区间与畸形语法按 RFC 忽略并返回完整 200。
- **回收站下载隔离：** `GET/HEAD /files/:id/download`（文件与文件夹 ZIP）、`/files/:id/versions/:vid/content`、`/files/:id/zip`（压缩包预览与条目下载）均拒绝 `trashed` 项目并返回 404；已删历史版本不可恢复（409 `IN_TRASH`）；不再出现「回收站里的文件仍能用直链下载」或「已删文件夹仍能打出完整 ZIP」。
- **上传目标拦截：** 已进回收站的文件拒绝 `POST /files/:id/uploads`、分片 `PUT /uploads/:id/parts/:n`、`POST /uploads/:id/complete`、`POST /uploads/check` 秒传与版本恢复，统一返回 409 `code: IN_TRASH`；上传进行中移入回收站同样拦截，不会把内容写回已删除项目。
- **旧缩略图清理：** 上传覆盖、秒传、版本恢复、在线文本编辑与 WebDAV PUT 替换内容后删除旧 `blobs/<id>.thumb`，避免列表/详情继续展示上一版图片缩略图。
- **新增 E110 自测：** `tests/e110-upload-download-check.py`（**5/5 组**）覆盖 Range/HEAD/If-None-Match/If-Range/0 字节文件、分片续传/缺片/分片篡改/覆盖版本、已删文件/文件夹/历史版本/压缩包预览与上传/秒传/版本恢复拦截、秒传命中与缩略图失效、下载快照队列 ack/暂停/恢复/取消与 0 字节任务；同一测试对修复前代码为 1/5、修复后 5/5。
- **CI：** 新脚本成为 `tests/` 第 65 个脚本，自动进入 4 分片 `full-regression` 矩阵。
- **自测与边界：** E110 **5/5**、E109 **4/4**、E108 **4/4**、E107 **4/4**、E106 **4/4**、E105 **4/4**、E104 **3/3**、E103 **4/4**、E99 **48/48**、E98 **46/46**、E82 **5/5**、E78 **13/13**、E71 **7/7**、E47 **20/20** 通过；重建发布包并替换 Release 资产、推送 main、生产重载后只读探针通过。本次为源码与项目自测层面的链路排障，不是第三方安全审计；新建文件夹时仅标记文件夹进入回收站、不级联标记子项仍沿用既有 E82 语义。

## E109 · 反向代理可信来源 CSRF 适配：新增 trustedOrigins，修复改写 Host 后 Cookie 写请求 403（2026-12-21）

> 版本说明：`v2.0.0 最终版` 仍是 E88 发布打包名，并不意味着功能冻结；当前源码维护到 E109。以下测试均为项目自测，**不是第三方审计、渗透测试报告或生产认证**。

- **问题：** 反向代理把公网请求的 `Host` 改写成内部地址，但浏览器 `Origin`/`Referer` 仍为公网域名（例如 `https://*.app.workbuddy.host`），原 CSRF 校验只比较 `Origin.host === Host`，导致 Cookie 会话写请求返回 403 `{"error":"CSRF: origin mismatch"}`。
- **修复：** 新增 `CFG.trustedOrigins`（默认 `[]`）与 `YUNSHU_TRUSTED_ORIGINS` 环境变量（逗号分隔）；`csrfTrustedHosts()` 合并请求 Host 与可信来源主机（支持完整 URL 或裸主机名，仅接受 http/https），`csrfSourceState()` 统一判定 Origin/Referer 与 Host/可信来源，`authCsrfAllowed()` 和 Cookie 写中间件共用。仍保留 `origin mismatch` / `missing same-origin context` 错误区分，不信任任意 `X-Forwarded-Host`。
- **部署方式：** 在反向代理部署的 `config.json` 增加 `"trustedOrigins": ["https://你的公网域名"]` 后重启；其他同源/令牌/WebDAV 校验不变。
- **新增 E109 自测：** `tests/e109-csrf-trusted-origins-check.py`（**4/4 组**）验证未配置时 403、配置后公网 Origin 的 POST/PATCH 写成功、恶意 Origin/`Origin:null`+跨站仍 403、无来源+same-origin 兼容、仅 Referer、多来源、裸主机名与 env 配置生效。
- **CI：** 新脚本成为 `tests/` 第 64 个脚本，自动进入 4 分片 `full-regression` 矩阵。
- **自测与边界：** E109 **4/4**、E108 **4/4**、E107 **4/4**、E106 **4/4**、E105 **4/4** 等通过；重建发布包并替换 Release 资产、推送 main、生产重载后只读探针通过。可信来源必须显式配置，不能靠请求头自动推导，否则直连部署可被绕过。

## E108 · 整库导入后清理运行时任务与缓存：旧下载快照/打包/断点上传不再跨恢复残留（2026-12-21）

> 版本说明：`v2.0.0 最终版` 仍是 E88 发布打包名，并不意味着功能冻结；当前源码维护到 E108。以下测试均为项目自测，**不是第三方审计、渗透测试报告或生产认证**。

- **运行时清理：** `POST /import` 提交成功后调用新增 `cleanupImportRuntimeState()`：删除 TMP 中全部 `*.upload.json` 及对应 `*.part.*` 分片并清空 `uploads`；标记旧下载任务取消、销毁活动下载响应、删除 `tmp/download-*.payload` 与 `download-jobs.json` 并清空 `downloadJobs`；清空 `zipJobs` 与 `zip-jobs.json`；清空并持久化 `davLocks`；标记运行中远端下载控制块中止并销毁请求；清空 `e62DupCache`。响应新增 `clearedRuntime` 计数。
- **修复问题：** 此前整库导入只替换 db/blobs/versions/vault 并清空内存保险箱，旧下载快照仍可通过原 job id 读出旧库文件内容，旧打包任务与断点上传临时文件也继续残留并可能跨恢复续传。
- **新增 E108 自测：** `tests/e108-import-runtime-state-check.py`（**4/4 组**）隔离临时服务验证：导入前生成 ready 下载快照并确认能读到旧内容，导入后旧下载任务 404 且 payload 与 `download-jobs.json` 删除；断点上传 manifest/分片删除且旧 complete 404；旧 zip job 404 且 `zip-jobs.json` 删除；导入后仅列出恢复文件、无上传临时残留，恢复文件可新建下载并读回正确内容。
- **CI：** 新脚本成为 `tests/` 第 63 个脚本，自动进入 4 分片 `full-regression` 矩阵。
- **自测与边界：** E108 **4/4**、E107 **4/4**、E106 **4/4**、E105 **4/4**、E104 **3/3**、E103 **4/4** 通过；重建发布包并替换 Release 资产、推送 main、生产重载后只读探针通过。正在进行的网络传输会被中止，需要重新发起；导入成功后的旧会话撤销仍按 E107 执行。

## E107 · 整库导入后成员会话撤销：防止旧会话沿用旧角色或访问孤儿空间（2026-12-21）

> 版本说明：`v2.0.0 最终版` 仍是 E88 发布打包名，并不意味着功能冻结；当前源码维护到 E107。以下测试均为项目自测，**不是第三方审计、渗透测试报告或生产认证**。

- **会话失效：** `POST /import` 整库替换成功后调用新增 `revokeNonAdminSessions()`，撤销 `auth-state.json` 中全部非管理员成员会话（保留当前管理员会话），响应新增 `revokedSessions` 计数。此前导入只清空内存保险箱解锁状态，旧成员 cookie 会保留登录时写入的 `record.role` 快照，且被删除成员仍能通过会话校验。
- **孤儿会话清理：** `sessionOf()` 对 `userId` 非 `admin` 且 `db.users[userId]` 不存在或 `enabled === false` 的会话直接删除并返回未登录，作为账户删除/禁用后的第二道防线。
- **新增 E107 自测：** `tests/e107-import-session-revoke-check.py`（**4/4 组**）隔离临时服务验证：导入替换账户后旧成员会话 401、备份内成员可用备份密码登录、`revokedSessions=1`；导入后管理员会话仍可列文件并导出；同 userId 从 editor 恢复为 viewer（旧备份格式无清单变体）后旧会话 401、重新登录角色为 viewer 且写入 403；被删除账户旧凭据与错误密码均 401，旧会话不能导出。
- **CI：** 新脚本成为 `tests/` 第 62 个脚本，自动进入 4 分片 `full-regression` 矩阵。
- **自测与边界：** E107 **4/4**、E106 **4/4**、E105 **4/4**、E104 **3/3**、E103 **4/4** 通过；重建发布包并替换 Release 资产、推送 main、生产重载后只读探针通过。导入仍不会改变配置文件中的管理员 token/密码；成员需用备份内凭据重新登录。

## E106 · 备份校验清单与版本内容校验：导出记录归档文件 SHA-256/大小、导入校验清单、旧备份兼容（2026-12-21）

> 版本说明：`v2.0.0 最终版` 仍是 E88 发布打包名，并不意味着功能冻结；当前源码维护到 E106。以下测试均为项目自测，**不是第三方审计、渗透测试报告或生产认证**。

- **导出校验清单：** `GET /export` 在打包前异步计算 `db.json`、`blobs/*`（含缩略图）、`versions/*`、`vault/*` 每个归档文件的大小与 SHA-256，写入 `backup-manifest.json`（`version:1`、`algorithm:'sha256'`、`files` 映射）并作为最后一个归档条目导出。清单用于发现备份传输损坏或误改，不是数字签名，不防能重算清单的恶意伪造。
- **导入校验清单：** `POST /import` 识别 `backup-manifest.json`；格式无效、清单条目越界、缺少清单中的文件、文件大小或 SHA-256 不一致、归档中存在清单外文件均返回 400 并清理暂存；旧备份没有清单时跳过清单校验，继续走原有大小/结构/`hashIndex` 校验。`backup-manifest.json` 不会被当成用户文件导入。
- **新增 E106 自测：** `tests/e106-backup-manifest-check.py`（**4/4 组**）真实上传并更新文件产生历史版本 → 导出 zip 核对清单覆盖 `db.json`/`blobs`/`versions` 且逐文件大小与 SHA-256 一致（历史版本 blob 为 v1、当前 blob 为 v2）；同大小翻转历史版本首字节、篡改 `db.json`、缺清单 blob、清单删去 blob 但归档仍带该文件均被 400 拒绝且目标哨兵不变；带清单合法备份导入 200 并恢复当前内容与历史版本内容；去掉清单的旧备份仍导入成功，且 `backup-manifest.json` 不出现在文件列表。
- **兼容调整：** E103 损坏备份用例与 E105 哈希索引用例在构造变体时显式去掉清单，分别验证旧备份结构错误与 `hashIndex` 校验层。
- **CI：** 新脚本成为 `tests/` 第 61 个脚本，自动进入 4 分片 `full-regression` 矩阵。
- **自测与边界：** E106 **4/4**、E105 **4/4**、E104 **3/3**、E103 **4/4** 等回归通过；重建发布包并替换 Release 资产、推送 main、生产重载后只读探针通过。清单是完整性校验而非签名认证；旧备份无清单仍按原有规则恢复。

## E105 · 整库导入哈希完整性校验：拒绝同大小篡改/伪造索引备份，验证跨空间秒传隔离（2026-12-21）

> 版本说明：`v2.0.0 最终版` 仍是 E88 发布打包名，并不意味着功能冻结；当前源码维护到 E105。以下测试均为项目自测，**不是第三方审计、渗透测试报告或生产认证**。

- **导入 SHA-256 校验：** `POST /import` 在把暂存文件移入恢复目录前，遍历备份 `hashIndex` 中指向有效文件的条目（只处理前缀与文件空间一致的条目），用 `hashFileSync()` 计算暂存 blob 的 SHA-256，与索引哈希不一致或读取失败返回 400「备份文件内容与哈希索引不一致/无法校验」并清理暂存；目标现有数据不变。修复前导入只校验文件大小与配额，同大小篡改内容或伪造 `hashIndex` 会被静默接受，后续秒传还可能复用错误内容。
- **新增 E105 自测：** `tests/e105-import-integrity-check.py`（**4/4 组**）真实上传并等待服务端哈希索引落盘 → `GET /export` 导出 zip → 重建变体：同大小翻转 blob 首字节、伪造 `hashIndex` 为另一内容哈希、伪造其他成员空间前缀。断言前两类导入 400 且目标哨兵文件/条目/哈希索引不变；合法备份导入 200、恢复内容一致、`hashIndex` 保留且同内容 `/uploads/check` 秒传命中；跨空间前缀被丢弃，管理员文件不会被成员空间秒传命中。
- **CI：** 新脚本成为 `tests/` 第 60 个脚本，自动进入 4 分片 `full-regression` 矩阵。
- **自测与边界：** E105 **4/4**、E104 **3/3**、E103 **4/4** 等回归通过；重建发布包并替换 Release 资产、推送 main、生产重载后只读探针通过。没有 `hashIndex` 条目的旧备份/未建索引文件只做原有大小与结构校验；历史版本内容没有存储哈希，不在本次校验范围；测试为单机隔离环境自测。

## E104 · 后台导入安全确认与恢复后行为回归：整库替换二次确认、英文译文修正、恢复后令牌/DAV/TOTP/权限端到端自测（2026-12-21）

> 版本说明：`v2.0.0 最终版` 仍是 E88 发布打包名，并不意味着功能冻结；当前源码维护到 E104。以下测试均为项目自测，**不是第三方审计、渗透测试报告或生产认证**。

- **导入二次确认：** 后台「导入数据」选中 zip 后不再直接上传；先弹出确认，明确「导入是整库替换：将覆盖当前所有成员空间的文件、历史版本、账户、分享、保险箱与业务数据，且不可撤销。建议先点击「导出数据」留存当前备份」。取消不发任何 `/import` 请求，确认后才上传；英文界面经 `window.YunshuI18n` 取对应英文确认文案（仅在英文模式翻译，中文界面保持中文）。
- **英文译文修正：** `index.html` 词典中整站导出说明的英文由旧的“当前账户”口径改为 whole-site backup（every member space / all files / version history / vault ciphertext）。
- **新增 E104 自测：** `tests/e104-restore-ux-behavior-check.py`（**3/3 组**）用真实 API 种子（管理员 + TOTP 邮箱成员、文件、只读与 DAV 应用令牌、恢复码）导出 zip，经后台 UI 文件选择器真实导入：取消确认断言 0 次 `/import` 请求且目标哨兵文件不变；确认后断言 1 次 `/import`、导入完成 toast、自动刷新展示恢复文件、无控制台/页面错误或 4xx；恢复后验证只读令牌可 `GET /files` 但写与列令牌/后台空间 403、DAV `PROPFIND /dav/` 207 并读取恢复文件、TOTP 成员无验证码 401 且用导出前保存的恢复码登录 200、恢复码余量保持、管理员 `/export` 响应 `no-store`/`nosniff`/attachment 且普通成员与只读令牌 403；再经 UI 导入删去一个 blob 的损坏 zip，断言失败 toast、不自动刷新、数据不变、无控制台/页面错误。
- **CI：** 新增脚本成为 `tests/` 第 59 个脚本，自动进入 4 分片 `full-regression` 矩阵。
- **自测与边界：** E104 **3/3**、E60 **10/10**、E103 **4/4** 等回归通过；重建发布包并替换 Release 资产、推送 main、生产重载后只读探针通过。导入确认是浏览器端 `confirm` 提示，不是服务端新增审批流；自动化覆盖 Chromium 桌面视口，不冒充真机矩阵。

## E103 · 备份恢复与全量 CI 分片增强：整库元数据/保险箱恢复、断开连接崩溃修复、恢复演练与并发写入基准（2026-12-21）

> 版本说明：`v2.0.0 最终版` 仍是 E88 发布打包名，并不意味着功能冻结；当前源码维护到 E103。以下测试均为项目自测，**不是第三方审计、渗透测试报告或生产认证**。

- **整库导出/导入补齐：** `GET /export` 在 `db.json`、`blobs/`、`versions/` 之外新增 `vault/` 保险箱密文（只导出密文，不导出明文）；`POST /import` 改为以 `normalizeDatabase(parsed)` 保留备份中的标签元数据、活动/流转账、通知、用户组、共享库、审批、公告、TOTP/Passkey/API 令牌、分享统计与传输策略/事件等全部顶层元数据，不再只恢复文件与分享。导入前校验保险箱结构与密文一一对应（缺密文、重复密文、未引用密文、损坏元数据均 400 拒绝），提交时与 blobs/versions 一起原子换入并支持失败回滚，成功后撤销内存中的旧保险箱会话；旧版不含保险箱字段的备份仍保留本机现有保险箱。
- **备份校验/稳定性修复：** 修复导入校验用 `validAccountName()` 拒绝邮箱型成员用户名（含 `@`）导致带真实邮箱成员的备份无法导入的问题；修复客户端中途断开（如截断上传/导入）时 `res.once('finish')` 异步审计回调读取空 `req.socket.remoteAddress` 导致 Node 进程崩溃的问题，统一改为对 `req.socket` 判空。
- **新增 E103 自测：** `tests/e103-backup-restore-concurrency-check.py`（**4/4 组**）用真实 API 种子（管理员与邮箱成员两个空间、文件夹、文本/PNG 文件、历史版本及备注/标签、回收站、分享与留言、团队组/共享库、审批、通知、流转账、保险箱密文）→ Playwright 在后台偏好设置点击「导出数据」下载真实 zip → 在全新服务整库导入 → 逐项校验文件/内容 SHA/版本/回收站/分享留言/团队库/审批/通知/成员登录/保险箱解锁；重启服务后再次校验持久化。缺失 blob、缺失保险箱密文、夹带未引用密文、损坏保险箱元数据、非 zip 与截断 zip 六类损坏备份均被 400 拒绝且目标现有文件、内容与保险箱元数据不变。并发基准为 8 线程 × 10 个 16 KB 文件上传同时并发读取：80/80 成功、内容哈希与 `db.json` 一致、读取全 200；本机实测约 3.6–3.8 文件/秒、p50 约 2 秒（单机当前磁盘/fsync 条件观测，**不是生产压力测试结论**）。
- **CI 全量分片：** `.github/workflows/ci.yml` 将 `browser-regression` 升级为 `full-regression` 4 分片矩阵（`fail-fast: false`），按排序后模 4 不重不漏选取 `tests/` 下全部 58 个 `.py/.js` 脚本串行执行；安装 `playwright==1.64.1` 与 `pdfplumber==0.11.9` 并把 Chromium 链接到 `/usr/local/bin/chromium`，单分片超时 60 分钟；原 `smoke-and-security` 任务保留。为使全量套件能在干净仓库检出中运行，E60 支持 `E60_GH_MIRROR` 并在本机历史镜像缺失时仅校验仓库内实际存在的成对文档，E88 在无 `docs/releases` 发布包时跳过外部包哈希对版（本地有包仍逐文件核对），E101 UI 用例在点击后台入口前显式等待异步注入的 `#adminNavBtn`；E80 审计分页测试固定过滤 `status=success&method=PATCH`，避免审计查询自身的 GET 记录导致翻页期间总数/页码漂移的偶发失败。
- **自测与边界：** E103 **4/4** 通过；相关回归 E76 **6/6**、E99 **48/48**、E100 **44/44**、E101 **3/3**、E102 **5/5**、E96 **5/5** 通过；重建发布包并替换 Release 资产、重载生产只读验证。导出/导入是管理员级整库备份恢复，不包含 `config.json` 系统配置、运行日志与会话状态；导入为整库替换，未修改生产 `data/`，未做第三方审计。

## E102 · 全站巡检补强：真实数据导航/弹层巡检、分享访客页 401 修复、提取码限流误伤修复与浏览器 CI 回归（2026-12-21）

> 版本说明：`v2.0.0 最终版` 仍是 E88 发布打包名，不代表功能冻结；当前源码维护到 E103。以下测试均为项目自测，**不是第三方审计、渗透测试报告或生产认证**。

- **分享访客页 401 修复：** E86 的 `publicMode86()` 只识别公共投递版，未识别 `?share=<slug>` 只读分享访客页；访客页触发 `ys:auth` 后会以无会话身份请求 `GET /transfer/policy`，产生 401 与浏览器控制台错误。现同时识别 `location.search` 中的 `share` 参数，访客页不再请求账户接口；E48、E53 回归通过。
- **分享提取码限流误伤修复：** 打开带提取码的分享页时，前端会先发一次不带 `code` 的 `GET /s/:slug` 以展示输入提取码界面；原逻辑把这次正常前置请求也计为失败并计入同一出口 IP 的失败次数，连续打开多个加密分享达到阈值后会把后续正常分享误拦为 429（E54 `share2-small` 受此影响）。现仅对实际携带非空 `code` 的错误请求计数，未携带 `code` 仍返回 401 但不再累计。
- **新增 E102 全站巡检：** `tests/e102-all-panels-check.py`（**5/5 组**）通过真实 API 写入文件、文件夹、收藏、回收站、三类真实分享、留言、投递提交、审批、团队/共享库、通知、流转账、传输事件与远程下载种子，在桌面端逐项打开 19 个导航与关键顶栏弹层，在 390×844 移动端展开抽屉逐项打开 19 个导航，断言 0 console/page error、0 4xx/5xx、0 意外写请求、无横向溢出，且面板展示与真实种子数据一致；同时验证分享访客页不请求账户接口并展示真实留言、公共投递版仅可见「我的文件」且不请求账户接口。
- **CI 浏览器回归：** `.github/workflows/ci.yml` 新增 `browser-regression` 任务（Python 3.12 + Playwright 1.64.1 Chromium，`--with-deps` 安装并将 Chromium 链接到 `/usr/local/bin/chromium`），串行运行 E48/E52/E53/E61/E62/E93/E94/E95/E101/E102 共 10 个真实浏览器套件；`tests/e93-real-data-check.py` 的 `ROOT` 改为相对 `__file__`，适配 GitHub Actions checkout 路径。
- **自测与边界：** E102 **5/5**；修复后单独复跑 E48、E53、E54、E86 通过；全量 57 个脚本串行回归结果见 `.tasks/e102-check-gaps/`；重建发布包并替换 Release 资产、重载生产并只读验证。未修改生产 `data/`，未做第三方审计。

## E101 · 真实数据全量核查：有效类型统一、存储/后台/保险箱同口径与真实分享统计（2026-12-20）

> 版本说明：`v2.0.0 最终版` 仍是 E88 发布打包名，不代表功能冻结；当前源码维护到 E101。以下测试均为项目自测，**不是第三方审计、渗透测试报告或生产认证**。

- **旧版类型还原：** 历史上传/导入把大量图片、代码、压缩包都记成 `kind:'file'`，导致存储助手与后台类型构成把它们全归为“其他/文件”。服务端新增 `effectiveKindOf()`（扩展名 + MIME，与前端 `kindFromName` 对齐），`/files`、`/storage/overview`、`/admin/stats` 与 E62 自动标签使用同一有效类型；生产实测原“其他 203 个”还原为代码 64 个、压缩包 8 个、其他 3 个、图片 130 个，自动标签补齐“图片/代码/压缩包”。
- **用量口径统一：** `/admin/stats` 的已用量改与 `/me.used`、`/storage/overview.used` 同为 `used()`（含历史版本、回收站与保险箱）；后台类型构成按有效类型汇总，并单列“版本/保险箱”差额；`/storage/overview` 新增 `vaultBytes`，存储清理助手显示“保险箱占用”；后台空间分配与成员账户列表分离显示活跃文件数与文件夹数。
- **真实分享与去假字段：** 卷首、文件夹卷宗、收藏/标签/最近/回收站视图的“已分享”改读真实 `/shares` 活跃分享缓存，不再读取服务端从未写入的演示 `shared` 字段；后台“分享给我”（恒为 0）改为“已分享项目”（去重真实分享条目）；文件分享面板移除硬编码假协作者“林清/周越”，改为真实口径的分享范围说明；搜索提示移除 `owner:林清`。
- **兼容修复：** 旧版 `kind:'file'` 条目被前端识别为图片/代码后再进行收藏、重命名等 PATCH 时会因 `kind` 不可变被误拒 409；现允许提交有效类型并在更新时落地规范化类型，真正改类型仍返回 409。
- **自测与边界：** 新增 `tests/e101-real-data-audit.py`（种子库验证 `/me`、`/storage/overview`、`/admin/stats`、`/admin/spaces` 与真实页面，**3/3 组**；CI 以 `E101_API_ONLY=1` 跑静态+API），同轮回归 E93 **7/7**、E62 **10/10**、E52 **9/9**、E61 **14/14**、E94 **8/8**、E95 **5/5**、E99 **48/48**、E100 **44/44**；重建发布包并替换 Release 资产，重载生产账户版/公共版并只读探测。未修改生产 `data/` 数据，未做第三方审计。

## E100 · 全面检查增强：公共投递版前端隔离修复、写操作禁用 URL 令牌与隔离文件写入保护（2026-12-20）

> 版本说明：`v2.0.0 最终版` 仍是 E88 发布打包名，不代表功能冻结；当前源码维护到 E100。以下测试均为项目自测，**不是第三方审计、渗透测试报告或生产认证**。

- **公共投递版前端隔离修复：** `index.html` 六个账户模块内的 `pub()` 原先检测未暴露到全局的 `publicMode` 函数，导致公共投递版恒判为非公共模式，E81 审批中心、E82 回收站模块继续注入导航并请求 `/approvals`、`/trash`（服务端返回 404，E52 浏览器控制台报错）。现改为直接读取 `<html data-yunshu-public="1">` 与 `YUNSHU_BOOT.publicMode`，公共版不再注入审批/回收站导航、不请求账户接口；E52 公共版验收转绿（**9/9**，浏览器错误 0），并新增公共版导航/请求断言。
- **写操作禁用 URL 查询串令牌：** 全局鉴权（`GET/HEAD/OPTIONS` 之外）与 WebDAV 鉴权（`GET/HEAD/OPTIONS/PROPFIND` 之外）不再接受 `?token=`，写操作必须通过 `Authorization: Bearer` 或 WebDAV `Basic` 请求头；`POST /import` 前端改为 `Authorization` 头。只读下载、缩略图、导出、ZIP 等 `?token=` 链接保持可用，降低令牌落入访问日志/Referer 后被用于写入的风险。
- **隔离文件写入保护：** `quarantine` 文件除禁止读取外，现同时拒绝 `PUT /files/:id/content`、`POST /files/:id/uploads`、`PUT /uploads/:id/parts/:n`、`POST /uploads/check` 秒传覆盖、`POST /uploads/:id/complete`、WebDAV `PUT` 覆盖与 `COPY` 源/目标及 `MOVE` 覆盖目标，统一返回 `409 FILE_QUARANTINED`，避免隔离状态被无效写入或 dedup/WebDAV 覆盖消耗。
- **自测与边界：** 新增 `tests/e100-security-check.py`（Python 标准库 + Node，**44/44**）覆盖查询串令牌读写边界、隔离文件全部写入入口、只读/读写 API 令牌作用域与 `/tokens` 管理拒绝、前端静态约束；在 E99 旧版 `server.js` 上基线为 26 通过/18 失败。CI 增加该脚本；同轮回归 E52 **9/9**、E99 **48/48**、E98 **46/46**、CI 冒烟 **14/14**、E81/E82/E95/E96 等通过；重建发布包并替换 Release 资产。未做第三方审计。

## E99 · 安全增强：TOTP 防重放、敏感操作密码限速与文件配额/隔离字段防篡改（2026-12-20）

> 版本说明：`v2.0.0 最终版` 仍是 E88 发布打包名，不代表功能冻结；当前源码维护到 E99。以下测试均为项目自测，**不是第三方审计、渗透测试报告或生产认证**。

- **TOTP 登录防重放：** `verifyTotp` 改为返回命中的时间步，启用的 TOTP 记录新增持久化 `lastUsedStep`；登录成功后同一步长及更早验证码被拒绝并返回 `401 TOTP_REPLAY`，下一个时间步仍可正常登录；启用 TOTP 本身不消耗登录步长，避免启用后立即登录被误拒。禁用 TOTP 同样不接受已用于登录的旧时间步。
- **敏感操作密码复核限速：** 邮箱换绑发送/确认验证码、禁用 TOTP 的当前密码校验失败按账号/IP 持久化计数（8 次失败后 5 分钟内返回 `429 PASSWORD_ACTION_LIMITED`），避免持有会话者高速爆破密码；保险箱 `/vault/passphrase` 改为复用 `/vault/unlock` 的 `vaultFails` 限流（6 次/分钟后返回 `429 VAULT_TOO_MANY_ATTEMPTS`）。
- **文件元数据防篡改：** `PATCH /files/:id` 与旧式 `POST /files` 更新剥离 `quarantine`、`hasContent`、`hasThumb`、`autoTags`、`versions`、`davProps` 等服务端只读字段，不能注入版本或解除隔离标记；已有内容或被隔离的文件 `size` 被服务端冻结（客户端传 0 或伪造值会被忽略），防止通过缩小 `size` 绕过配额或修改隔离文件大小。
- **其他加固与自测：** API/认证响应默认附加 `Cache-Control: no-store`（静态页、下载、缩略图等路由仍由自身 `writeHead` 覆盖）；`davNewId` 改用 `crypto.randomBytes(5)`；新增 `tests/e99-security-check.py`（Python 标准库 + Node，**48/48**）并纳入公开 CI；该脚本在 E98 旧版 `server.js` 上可实测 TOTP 重放成功、敏感操作无限速、`quarantine`/`size` 可篡改、缺少 `no-store` 与 WebDAV ID 可预测等失败项。同轮回归 E98 46/46、CI 冒烟 14/14、E73 10/10、E76 6/6、E78 13/13、E79 远程下载 8/8、E95/E96 等通过；未改前端单文件与接口契约，未做第三方审计。

## E96–E98 · 文档纠偏、仓库命名与治理/安全加固（2026-12-20）

> 版本说明：`v2.0.0 最终版` 仍是 E88 发布打包名，不代表功能冻结；当前源码维护到 E98。E98 的 CI 与安全脚本均为项目自测，**不是第三方审计、渗透测试报告或生产认证**。

- **E98 治理包：** 新增 `.github/workflows/ci.yml`（Node 22：`node --check`、`node tools/editions.js --check`、`node tests/ci-smoke.js`、`python3 tests/e98-security-check.py`；不改旧 `release-v1.yml`）；新增 `SECURITY.md`（私密漏洞披露、范围与边界）、`CONTRIBUTING.md`、`.github/ISSUE_TEMPLATE/bug_report.yml` / `feature_request.yml` / `config.yml` 与 `.github/pull_request_template.md`；`tests/ci-smoke.js` 仅用 Node 内置模块启动临时服务，验证健康检查、未登录拦截、令牌登录、文件创建、分片上传/合并、下载校验与删除（**14/14**）。
- **E98 安全专项自测与加固：** 新增 `tests/e98-security-check.py`（Python 标准库 + Node，**46/46**），覆盖 WebDAV 未认证/编码路径穿越/跨站与越界 Destination/正常读写移动、Passkey 伪造 `X-Forwarded-Host` 与白名单来源、远程下载私网/云元数据/`file://`/DNS 重绑定/重定向拦截与白名单正常下载、上传 id 与文件名路径穿越、分享提取码错误拒绝与先限速后验码。修复两处实测问题：① 远程下载将校验通过的 DNS 结果固定到实际连接 `lookup`（`remoteGuardedLookup`），关闭“校验后重新解析”的 DNS 重绑定窗口（修复前用预加载 DNS stub 可实测命中本地敏感源站，修复后 0 命中）；② Passkey 配置 `webauthnOrigins` 白名单后只接受白名单来源，不再并入 Host / `X-Forwarded-Host` 推导来源（修复前伪造头可绕过，修复后返回 `PASSKEY_BAD_ORIGIN`）；新增可选配置默认项 `webauthnRpId` / `webauthnOrigins`。
- **E98 结构治理：** 新增 `tools/editions.js --check/--sync`，以根目录 `server.js/index.html/landing.html/sw.js` 为唯一规范源，校验/同步 `账户空间版/`、`公共投递版/` 同名副本逐字节一致，并纳入 CI；新增 [`docs/REFACTOR_ASSESSMENT.md`](docs/REFACTOR_ASSESSMENT.md) 评估不对 `server.js`/`index.html` 做一次性大拆分，给出按需渐进抽取与后续前端构建化触发条件。发布包纳入 `SECURITY.md`、`CONTRIBUTING.md`、`tools/editions.js` 与评估文档并重建、逐文件哈希对版。
- **E97：** GitHub 仓库改名 `qingfengOfficial/yunshu-drive` → `qingfengOfficial/yunshu-cloud-drive`，旧地址 301 重定向，同步 remote、发布/校验脚本与入口文档。
- **E96：** README/CHANGELOG 版本叙事与可信度纠偏：保留 `v2.0.0 最终版` 作为 E88 打包名并明确非功能冻结，将「已验证」改为「项目自测与验证边界」，补充非第三方复现/独立安全审计/生产压测声明；新增 E96 回归 **5/5**。

## E89–E95 · E88 发布后的维护更新（2026-12-20）

> 版本说明：`v2.0.0 最终版` / `E88` 是 2026-12-19 的发布打包名，并不意味着功能冻结；此后仓库继续维护，当前源码已到 E95。以下测试数字为项目自测，不是第三方复现、安全审计或压力测试结论。

- **E95：** 修复短屏右键菜单越界且无法内部滚动、英文手机顶栏被 `ARCHIVE INDEX` 伪元素挤压、英文窄屏抽屉快捷按钮裁字、英文卷宗签条残留中文与右侧截断、英文多选 `Selected 1 items` 单复数；新增 E95 回归 5/5，E94 8/8、E92 4/4、E93 7/7、E60 10/10、E57 7/7、E62 10/10 与 E88 4/4 通过。
- **E94：** 修复桌面/平板顶栏标题被压成「我…」、选中态统计胶囊挤出头像、存储清理助手底部被裁、传输胶囊压住右键菜单/个人中心、横屏个人中心退出不可达、手机多选条布局异常、登录前匿名请求触发 401/429、同目录移动误触发批量浮层；E94 回归 8/8。
- **E92–E93：** 登录页保留浏览器原生长按粘贴（不新增粘贴按钮）、移除登录流程全局 contextmenu 拦截；侧栏/个人中心/存储助手等统计改为 `/me.used` 真实后端口径或占位，不写死假数字。
- **E89–E91：** GitHub 仓库/Release 同步、README/Release 文案与分类搜索关键词整理、脱敏配置检查。
- **边界：** 本阶段未改 `server.js` 接口契约与库结构版本；未做第三方安全审计/压力测试；搜索关键词仅用于检索，不代表与竞品等价或生产级可靠。

## E88 · v2.0.0 最终版发布：版本元数据、最终版官网、发布说明 PDF 与源码包（2026-12-19）

- **版本元数据：** `server.js` 新增只读常量 `RELEASE = {name:'Yunshu Drive', edition:'Final', version:'2.0.0', baseline:'E88', codename:'档案馆', releasedAt:'2026-12-19'}`，`/health` 公开返回 `release` 字段（两版一致；`version:8` 库结构版本保持不变），顶部接口契约同步注释；部署方可用 `/health` 直接核对最终版版本与基线。
- **官网最终版标识：** `landing.html` meta 描述、首屏标签与首屏事实更新为「v2.0 最终版 · E88」，双版本脚注加最终版标识，FAQ 追加「v2.0 最终版包含哪些内容？」说明交付物与边界；中英 `DICT` 同步到 300 条，英文模式无中文残留，保持零外部 URL/资源与 E56/E57 既有选择器、标签数、卡片数不变。
- **文档与发布说明：** `README.md` / `README.en.md` 当前版本改为 v2.0.0 最终版（功能基线 E88），补充最终版 PDF 链接、E88 验证行与边界；生成 `docs/云枢网盘-v2.0.0-最终版发布说明.pdf`（6 页，覆盖最终版摘要、核心能力、市场对标与取舍、验证/交付/升级、公开资料引用：夸克网盘、阿里云盘、阿里云帮助中心、中国信通院个人云盘报告、Nextcloud、Cloudreve、腾讯云开发者社区）；`CHANGELOG` 中英文追加本条。
- **源码包交付：** `docs/releases/` 下生成干净文件名 `yunshu-drive-v2.0.0-final-<sha8>.zip`，含服务端/前端/官网/sw.js、部署脚本、tools、tests、docs（含 11 张展示图与 PDF）、双语 README/双版本文档/CHANGELOG、许可证，以及包内 `RELEASE_NOTES.md`、`manifest.json`、`SHA256SUMS.txt`；排除生产 `data/`、`config.json`、备份、日志、`.tasks`、`.tmp`，包内每个文件哈希与工作副本逐一一致，测试关闭前核对 zip 哈希与 `SHA256SUMS.txt`。
- **验证与边界：** 新增 `tests/e88-final-release-check.py` **4/4**（release 元数据与两版 `/health`、官网最终版标识/FAQ/中英文切换/手机 390×844、README/CHANGELOG/发布说明 PDF、源码包逐文件 SHA-256 与敏感文件排除）；回归 E87 **4/4**、E56 **12/12**、E57 **6/6** 通过；线上 8088/8089 `/health` 与官网路由校验、数据守护 `verify` 与索引体检通过。未改 `index.html`、`sw.js`、生产配置/启动脚本与既有数据；不包含原生同步客户端、外部对象存储适配、BT/FTP/S3；GitHub Release v2.0.0 提供最终版源码包与发布说明 PDF。

## E87 · 文档与官网门面同步 3.0：E86 功能基线、可用链接与双语能力地图（2026-12-19）

- **README 与双版本文档同步：** `README.md` / `README.en.md` 从 E57/v1.1.0 基线重写为 E86 源码功能基线（并说明 E87 为文档与官网同步，v1.1.0 为早期 Release 打包版本）：功能列表覆盖账号页与个人中心、文件/卷宗/媒体、传输中心 3.0、远程下载 2.0、搜索与调阅台 2.0、访客分享与投递收集 2.0、通知中心 2.0、文件审批、团队空间、审计中心、回收站 2.0、在线文档与协同、WebDAV 2.0、私人保险箱、Passkey/TOTP、离线 PWA 与数据守护；更新双版本对照表（公共版 `/transfer/*` 404、仅本机策略与上传任务）、快速开始（`start-account.sh` / `start-public.sh` / `start-both.sh` / `ensure-up.sh`，移除当前副本不存在的 `一键部署.sh` 与 `docs/en/*` 断链）、已验证结果（E86 4/4 与 E55–E85 回归、E87 4/4）与边界说明。`README-双版本.md` / `README-双版本.en.md` 新增「E78–E86 双版本差异」对照表并更新公共版边界；`双版本说明.en.md` 重写为当前源码启动方式、WebDAV 2.0、治理安全与公共版边界，修正指向不存在中文文件的链接。
- **展示图与断链修复：** 新建 `docs/assets/` 并放入 11 张真实界面截图（`yunshu-promo-real.png`、`showcase-landing.png`、`showcase-account.png`、`showcase-account-mobile.png`、`showcase-clipboard.png`、`showcase-palette.png`、`showcase-mobile-palette.png`、`showcase-transfer.png`、`showcase-transfer-policy.png`、`showcase-notifications.png`、`showcase-public.png`），均为本轮/近期验收截图；README 与双版本文档中的全部本地链接和图片经脚本检查可达，原 `docs/功能介绍.md`、`docs/设备端配置教程.md`、`docs/en/*`、`docs/releases/*` 等缺失链接改为现有 `CHANGELOG*.md`、验收记录与 `tests/` 目录。
- **官网宣传页同步：** `landing.html` 首屏事实、能力地图 8 张卡片、双版本列表、FAQ 与 meta/footer 描述同步到 E86 功能（传输中心 3.0、调阅台 2.0、分享治理、智能查阅、媒体中心与离线 PWA、治理协作、Passkey/TOTP/WebDAV 2.0/私人保险箱）；补全 `DICT` 中英映射到 293 条，`#langToggle` 切换英文后能力区与双版本区无中文残留、切回中文正常恢复；保持单文件自包含、零外部 URL/脚本/样式/图片请求，保留 E56/E57 测试依赖的 4 个工作流标签、8 张能力卡、部署命令切换、FAQ 手风琴与滚动动效。
- **验证与边界：** 未改 `server.js`、`index.html`、`sw.js` 与生产数据/配置/启动脚本。新增 `tests/e87-docs-landing-check.py` **4/4**（文档本地链接/展示图与 E86 关键字静态校验；桌面官网中英文切换与 FAQ/双版本；手机 390×844 与公共版 `/site` 无溢出、菜单/EN 切换、不含令牌；reduced-motion 与展示图检查；0 console/pageerror、0 外部请求）；回归 `tests/e56-landing-check.py` **12/12**、`tests/e57-landing-motion-check.py` **6/6** 通过；产出 8 张本轮官网截图（`.tasks/e87-docs-landing`）。保持零依赖单文件架构，不伪造新版本 Release 资产、不自动发布 GitHub Release。

## E86 · 传输中心 3.0：统一任务面板、账户级策略与传输统计（2026-12-19）

- **后端与持久化：** `server.js` 新增 `db.transferPolicies` 与 `db.transferEvents`（启动与规范库自动补全）。新增仅账户版可用的 `GET/PUT /transfer/policy`：策略默认 `{lanes:2, limitMBps:0, downloadLanes:2, remoteLanes:2}`，按 `ownerId` 隔离保存；PUT 严格校验上传并发 1–6 路、限速 0/0.5/1/2/5/10 MB/s、下载并发 1–4 路、远程默认连接 1/2/4 路（与 E75/E79 现有选项一致），非法值返回 400（`TRANSFER_BAD_*`），保存写入 `TRANSFER_POLICY` 审计，只读成员 403。新增 `POST /transfer/events` 记录 `upload/download/remote` 的类型、名称、大小、耗时与 `done/failed/canceled` 结果（名称清理控制字符并截断 200 字、单账户最多保留 2000 条），只读成员可记录自己的传输事件但不获得文件写权限；新增 `GET /transfer/stats?days=1..30` 返回 `summary{total,done,failed,canceled,bytes,avgSpeedMBps,byType}`、按日 `series` 与 `recent`，严格按账户隔离，不记录链接、令牌或文件内容。`/health` features 增补 `transferCenter:true, transferPolicy:!PUBLIC_MODE, transferStats:!PUBLIC_MODE`；公共版 `/transfer/*` 一律 404。新建远程任务未显式提供 `connections` 时，默认连接数读取账户策略（显式值仍按 1–4 裁剪）。
- **前端传输中心：** `index.html` 在 E84 样式前注入独立 `e86-transfer-style/e86-transfer-script`（内联脚本 51→52）；侧栏新增「传输中心」入口（带活跃任务角标）与队列头部「传输中心」按钮。弹窗使用 `window.__E86` 调试接口（`open/close/refresh/savePolicy/policy/downloadLanes/noteDownloadLive/recordEvent/stats/state`），聚合三类任务：上传队列 DOM（暂停/继续/取消）、`/downloads` 队列（暂停/继续/取消/重试）、`/remote` 远程任务（暂停/继续/取消/重试/移除），提供「全部暂停 / 全部继续 / 清理已结束」、类型筛选胶囊、任务状态与进度条；每 1.2 秒采样活跃任务字节计算平滑实时吞吐并绘制最近 32 次采样的 SVG 曲线；任务从活动进入完成/失败/取消时自动落一条传输事件，上传完成任务由队列移除观察器捕获并记录。
- **账户级策略生效：** 弹窗内提供上传并发、平均限速、下载并发、远程默认连接四个下拉框，保存后 `PUT /transfer/policy` 持久化并立即同步：`__E78.setTransfer` 与 `localStorage['yunshu.transfer']` 更新上传并发/限速；`window.__E86.downloadLanes()` 供 E30 下载队列读取 1–4 路分片并发；E75 新建远程任务的连接数下拉跟随 `remoteLanes`（用户手动改过后不覆盖）；E30 活跃下载实时速率与字节通过 `noteDownloadLive` 汇入统一吞吐采样。公共版策略仅保存到本机并提示「仅本机」；`/downloads` 与 `/remote` 不请求，只聚合上传任务与本地历史。
- **统计与界面：** 弹窗展示近 7 日任务数、成功率、传输量、平均速率、7 日柱状分布与最近传输记录（服务端账户事件 + 本机事件去重合并）；支持中英文切换（监听 `ys:langchange`）、深色主题、`prefers-reduced-motion` 与 `:root[data-anim="off"]` 降级、Esc/遮罩关闭、Tab 焦点循环；手机 390×844 全屏单列、无横向溢出。`tests/e83-ui-motion-check.py` 与 `tests/e85-palette2-check.py` 仅将内联脚本数断言由 51 更新为 52。
- **验证与边界：** `node --check server.js` 通过；`index.html` 52 段内联脚本 `new Function` 编译 0 错误，E86 块 0 外链。新增 `tests/e86-transfer-center-check.py` **4/4**，覆盖静态/health features、策略默认值与校验/隔离/只读/审计、事件与 7 日统计聚合/只读事件豁免/远程默认连接策略、桌面 UI 聚合任务/吞吐采样/筛选/策略同步 E78 与 E75 及下载并发 getter/远程与下载任务动作/清理已结束/上传完成进入历史/截图、英文与 reduced-motion/手机 390×844/公共版本机边界与 0 console/pageerror、0 外部请求；产出 6 张本轮截图（`.tasks/e86-transfer-center`）。回归 `tests/e78-transfer-check.py` **13/13**、`tests/e79-remote2-check.py` **8/8**、`tests/e85-palette2-check.py` **3/3**、`tests/e83-ui-motion-check.py` **4/4**、`tests/e84-notif-center-check.py` **4/4**、`tests/e55-polish-check.py` **10/10**（沿用基线：无 429，退出码 1 来自既有 8 条 401/404 探测噪声）。保持零依赖单文件架构，不引入 npm/CDN/外链或外链资源；不改既有上传/下载协议、WebDAV/令牌、生产数据/配置/启动脚本；不实现 FTP/S3/BT，不自动发布 GitHub Release。

## E85 · 调阅台 2.0：全局聚合搜索、作用域与最近使用（2026-12-19）

- **为什么是升级 E55 而不是再做一个面板：** 检查现有功能后发现 `⌘/Ctrl+K` 已被 E55「调阅台」占用（本地档案 + 指令 + 全盘搜索转交），再新建命令面板会冲突、重复入口。本次将 `index.html` 中 E55 调阅台脚本原地升级为 2.0，保留 `#e55Cmdk/#e55CmdInput/#e55CmdList/.e55-cmd-row` 与 `window.E55Palette` 全部 E55 接口、原有 10 项回归行为；未新增 `<script>` 标签（内联脚本仍 51 段），仅在 E55 脚本前追加 `<style id="e85-palette-style">`。
- **作用域与聚合检索：** 面板头部下方新增 4 个作用域胶囊「全部 / 文件 / 事务 / 指令」及数量角标、最近使用「清除最近」；输入关键词后 180ms 防抖并发调用既有同源 API（`/search`、`/shares`、`/comments?q=`、`/approvals` 的 `all` 或 `mine+todo`、`/trash?q=`、`/notifications?q=`），结果追加在本地文件/指令/全盘搜索转交之后，分组为全盘检索、分享、留言、审批、通知、回收站；对文件名命中与全盘检索重复项按 id 去重；命中文本使用 `<mark class="e85-hl">` 高亮；最多缓存 30 组查询，公共版不发起聚合请求。请求携带会话 Cookie 与既有 `E10.token`（兼容旧令牌模式）。
- **结果跳转：** 分享 → E80 分享管理中心并聚焦对应 slug；留言 → E80 留言标签对应分享；审批 → E81 审批中心对应卡片；通知 → E84 通知中心；回收站 → E82 回收站中心；正文/路径命中文件 → 打开文件详情（本地库无该文件时回退到全盘搜索）。打开前关闭面板并解除主应用 `inert`。新增 6 条模块指令：打开分享管理中心、打开访客留言中心、打开审批中心、打开回收站中心、打开通知中心、打开审计中心（仅账户版且对应入口/API 可用时显示；审计仅管理员）。
- **最近使用与无障碍：** 执行文件、指令或事务结果后写入 `localStorage['yunshu.e85.recent.v1']`（最多 8 条，同项去重前置），空查询时以「最近使用」分组置顶，可一键清除。保留 E55 的 Combobox/活动项 `aria-activedescendant`、方向键/回车/Esc/遮罩/Tab 焦点循环与焦点归还；作用域按钮设置 `tabindex="-1"` 不改变原 Tab 顺序；新增 `window.__E85`（`open/close/setScope/state/clearRecents/refresh/runAt`）调试接口。
- **英文与适配：** 作用域、占位符、分组标题、标签、页脚与模块指令均按 `YunshuI18n.lang` 原位切换中英文，并监听 `ys:langchange` 重绘；弹窗与行沿用 E83 动效体系并新增 `e85Spin` 加载指示，`prefers-reduced-motion` 与 `:root[data-anim="off"]` 下禁用行入场、面板过渡与 spinner；手机 390×844 底部抽屉保留贴底满宽，作用域条自动换行不溢出；公共版仅保留基础上传/新建文件夹指令与全盘搜索转交，不出现账户模块指令或异步事务结果。
- **后端与验证：** `server.js` 仅在 `/health` features 增补 `palette2:true, paletteGlobal:!PUBLIC_MODE`，无新路由、无数据迁移。新增 `tests/e85-palette2-check.py` **3/3** 通过（静态/特性开关/六个既有数据源命中；桌面聚合、作用域过滤、内容命中打开详情、5 类事务深链、最近使用持久化与清除；英文、减弱动效、手机 390×844、公共版边界，0 console/pageerror、0 外部请求），新增 7 张本轮截图（`.tasks/e85-palette2`）。回归 `tests/e55-polish-check.py` **10/10**（与改前基线输出一致：退出码 1 来自测试脚本原有的 8 条 401/404 网络探测噪声，本次无新增 429）、`tests/e83-ui-motion-check.py` **4/4**（脚本数仍为 51，未改断言）、`tests/e84-notif-center-check.py` **4/4**、`tests/e82-trash-check.py` **5/5**、`tests/e81-approvals-check.py` **4/4**。保持零依赖、无外链、不自动发布 GitHub Release。

## E84 · 通知中心 2.0：可筛选检索、批量管理与深链跳转（2026-12-19）

- **后端与持久化：** `server.js` 在 E66 通知路由上向后兼容扩展 `GET /notifications`：新增 `status=all|unread|read`、`type=all|comment|share_edit|share_access|remote|approval|drop|share`（`share_access` 同时匹配旧 `share`）、`q` 关键词（对来源、文件名、分享名等做小写包含匹配，截断 160 字符）、`limit`（1–100，默认 30）与 `offset`；返回 `items/total/offset/limit/hasMore/unread/counts{total,unread,read,byType}`，其中 `total` 为筛选后数量，`unread` 与 `counts` 为当前账户全量口径；无筛选旧调用仍兼容原 `limit/items/total/unread` 形状。非法状态/类型返回 400 `NOTIF_STATUS_INVALID`/`NOTIF_TYPE_INVALID`。新增 `POST /notifications/delete`：要求 JSON（否则 415），支持 `{ids:[...]}`（1–500 条，否则 400 `NOTIF_DELETE_INVALID`）、`{mode:'read'}` 删除当前账户已读通知、`{mode:'all',confirm:true}` 删除全部（缺少 confirm 返回 400 `NOTIF_CONFIRM_REQUIRED`）；仅作用于当前 `ownerId` 的通知作用域，返回 `removed/remaining/unread` 并持久化。只读角色的既有写操作豁免扩展到 `notifications/read|delete`，标志已读/删除自己的通知不提升为文件写权限；`/health` features 增补 `notifCenter/notifManage`，公共版均为 `false`，且公共版 `POST /notifications/delete` 返回 404。
- **前端通知中心：** `index.html` 在 `ys-i18n-engine` 前注入独立的 `e84-notif-style/e84-notif-script`（不修改 E66 既有通知脚本逻辑）：侧栏新增「通知中心」入口与未读角标；弹窗内含标题与副标题、刷新/关闭、6 个可点击统计卡（全部/未读/留言/审批/投递/分享访问）、7 个类型筛选胶囊、260ms 防抖搜索框、全部/未读/已读分段、全部标为已读、删除已读（二次确认）、当前结果元信息、加载更多、骨架屏、空态与提示条；列表行展示未读红点/红条、类型图标与标签、来源/文件名/时间，并提供逐条「标为已读」「删除」与点击打开；操作后同步侧栏角标与 E66 铃铛未读。E66 旧弹层底部追加「查看全部通知 →」入口，由观察器在 E66 重绘后自动补回。
- **深链与动效：** 点击通知按类型跳转：审批通知打开 E81 审批中心并聚焦对应卡片；留言通知打开 E80 留言中心对应分享；文件通知打开 E61/E79 文件详情；其余分享通知打开 E80 分享管理中心；打开前若未读则先标为已读。弹窗与列表采用 `e84ScrimIn/e84ModalIn/e84RowIn/e84StatIn/e84Shimmer` 等动效，`prefers-reduced-motion` 与 `:root[data-anim="off"]` 下禁用动画与悬停位移；支持中英文切换、深色主题与手机 390×844 全屏（统计 3 列、类型胶囊横向滚动、无横向溢出）；`window.__E84` 暴露 `version/open/close/refresh/state()` 调试状态。
- **验证与边界：** `node --check server.js` 通过；`index.html` 全部 51 段内联脚本 `new Function` 编译 0 错误，E84 块 0 外链。新增 `tests/e84-notif-center-check.py` **4/4**，覆盖静态检查与查询/筛选/分页/统计 API、已读/删除/隔离/只读成员/参数校验/公共版隔离、桌面 UI 入口/筛选搜索/分页/操作/E66 同步，以及深链/英文/reduced-motion/手机 390×844 与 8 张本轮截图（`.tasks/e84-notification-center`）。回归 `tests/e66-collab-check.py` **12/12**、`tests/e83-ui-motion-check.py` **4/4**、`tests/e82-trash-check.py` **5/5**、`tests/e81-approvals-check.py` **4/4**、`tests/e61-upgrades-check.py` **14/14** 通过；其中 E83 测试仅将内联脚本数硬编码期望由 50 更新为 51 以匹配 E84 新增脚本块，其余断言未改。保持零依赖单文件架构，不改生产数据/配置/启动脚本，不自动发布 GitHub Release。

## E83 · 界面动效 2.0：全局微交互、弹窗入场与回收站动效精修（2026-12-19）

- **独立动效增强层：** `index.html` 在 `ys-i18n-engine` 前追加纯前端 `e83-ui-style/e83-ui-script`（不修改后端与既有模块逻辑，零依赖/零外链）。为 E70–E82 系列弹窗统一增加遮罩 `e83ScrimIn` 与面板 `e83ModalIn` 入场动画；侧栏激活竖线 `e83MarkIn`、激活图标 `e83IconPop`；导航/筛选/视图切换触发 `#content.e83-view-enter` 脉冲并自动清理；搜索框聚焦光环；顶栏在 `#scroll` 滚动后增加 `.main.e83-scrolled` 阴影、回顶还原；选择栏 `e83BarDown` 入场；网格卡片指针跟随暖色光晕（`--e83-mx/--e83-my` 与 `::after`）；标签、排序箭头、视图切换与晚期模块按钮按压/悬停反馈及键盘焦点环。
- **E82 回收站动效：** 摘要卡 `e83StatIn` 与列表行 `e83RowIn` 错峰入场，仅对新进入的列表项播放，勾选重绘不重复闪烁；倒计时进度条 `e83BarGrow` 生长；冲突面板/消息条/批量条 `e83PopIn` 弹出；列表行悬停轻抬升与阴影；E82 按钮按压缩放；重开弹窗通过观察 `hidden` 重置入场状态。
- **降级与适配：** `prefers-reduced-motion: reduce` 与 `:root[data-anim="off"]` 下关闭新增动画/过渡/悬停位移并隐藏光晕，JS 不写入入场类；`window.__E83` 暴露只读 `version/keyframes/state()` 供验收与排查；手机 390×844 无横向溢出，深色主题下光晕与阴影正常。
- **验证与边界：** `node --check server.js` 通过，`index.html` 全部 50 段内联脚本 `new Function` 编译 0 错误、E83 块 0 外链；新增 `tests/e83-ui-motion-check.py` **4/4**，覆盖静态校验、桌面主界面微交互、E81/E82 弹窗入场与 E82 摘要/行错峰/进度条/悬停/冲突弹出/按压、reduced-motion 与 `data-anim=off` 降级、手机 390×844 与 6 张本轮截图（`.tasks/e83-ui-motion`：桌面列表、网格光晕、回收站、冲突面板、深色网格、手机）。回归 `tests/e82-trash-check.py` **5/5**、`tests/e61-upgrades-check.py` **14/14**、`tests/e81-approvals-check.py` **4/4**、`tests/e80-sharehub-check.py` **4/4**、`tests/e68-polish-check.py` **4/4** 通过；`tests/e56-clipboard-ui-check.py` 存在与本次无关的历史用例失败（剪贴板同目录计数、未登录角标 401）。保持零依赖单文件架构，不改 `server.js`、生产数据/配置/启动脚本，不自动发布 GitHub Release。

## E82 · 回收站治理中心 2.0：期限倒计时、筛选排序、冲突恢复与彻底清理（2026-12-19）

- **后端与持久化：** `server.js` 新增 `GET /trash` 聚合回收站列表（仅账户版），支持 `q`（名称/原文件夹）、`kind=all|file|folder`、`filter=all|soon`、`sort=deleted_desc|deleted_asc|size_desc|name_asc` 与 `limit/offset` 分页，返回 `items{id,name,kind,isFolder,size,mime,parent,parentName,trashedAt,ageDays,expiresAt,daysLeft,expiringSoon,expired}`、`total/offset/limit/hasMore` 与 `summary{total,files,folders,bytes,expiringSoon,retentionDays,enabled}`；摘要始终统计当前账户全部回收站项，`daysLeft<=3` 标记为即将到期，`trashRetentionDays=0` 时 `enabled=false` 且到期字段为 `null`；非法筛选/排序返回 400 `TRASH_KIND_INVALID/TRASH_FILTER_INVALID/TRASH_SORT_INVALID`；跨成员与管理员之间严格按 owner 隔离。
- **彻底删除与清空：** 新增 `POST /trash/purge`（去重 `ids`、空 400 `TRASH_IDS_REQUIRED`、最多 200 项 400 `TRASH_PURGE_LIMIT`，仅可删除本人回收站项，递归统计文件夹子树 `requested/removed/items/files/bytes/failed`）与 `POST /trash/empty`（必须显式 `{confirm:true}`，否则 400 `TRASH_CONFIRM_REQUIRED`，清空当前账户全部回收站树并保留正常文件，返回 `roots/items/files/bytes`）；写操作在数据库写锁内 `save()`，写入 `TRASH_PURGE`/`TRASH_EMPTY` 审计与 `delete` 活动（不记录文件内容）；`wantsJson` 覆盖 `/trash`，`/health` features 增补 `trashCenter/trashPurge`，公共版均为 `false` 且 `/trash*` 返回 404。恢复复用 E61 `/files/batch {action:'restore'}`，同名 409 `NAME_CONFLICT` 后由前端按 `rename/skip/overwrite` 重试。
- **前端界面：** `index.html` 在 `ys-i18n-engine` 前注入 `e82-style/e82-script`：侧栏「回收站中心」入口与数量角标（退出/只读/公共版适配）、回收站管理弹窗（6 项摘要、搜索 240ms 防抖、类型/到期状态/排序筛选、刷新、清空回收站、列表行含类型/大小/来源/删除时间/剩余天数进度条与即将到期高亮、全选本页、单条/批量恢复、彻底删除确认、恢复同名冲突三态面板「保留两者（重命名）/跳过同名/覆盖同名/取消」、加载更多、空态/反馈条）；恢复/彻底删除/清空后同步调用核心文件刷新；支持中英文切换、手机 390×844 全屏无横向溢出与 `prefers-reduced-motion`。
- **验证与边界：** `node --check server.js` 通过，`index.html` 49 段内联脚本 `new Function` 编译 0 错误；新增 `tests/e82-trash-check.py` **5/5**，覆盖列表/摘要/搜索/筛选/排序/分页/参数校验/隔离/保留期关闭与即将到期、恢复冲突三态、目录树彻底删除、清空确认与子树清理、审计/活动/只读权限、公共版不暴露、Playwright 桌面冲突/即将到期/英文/清空与手机 390×844 截图（`.tasks/e82-trash`）；回归 `tests/e81-approvals-check.py` **4/4**、`tests/e61-upgrades-check.py` **14/14** 通过。保持零依赖单文件架构，不引入 npm/CDN/外链或外部模型；不修改核心自动清理周期与既有分享/回收流程，不改生产数据/配置/启动脚本，不自动发布 GitHub Release。

## E81 · 文件审批中心：顺序审批、待办提醒与审批闭环（2026-12-19）

- **后端与持久化：** `server.js` 新增 `db.approvals` 持久化（启动/规范库自动补全）；新增 `GET/POST /approvals`、`GET /approvals/reviewers`、`GET /approvals/:id`、`POST /approvals/:id/decision|cancel|remind`，仅账户版可用。成员/管理员可对本空间未回收站、非文件夹的文件发起 1–5 人顺序审批（最多 20 个文件、标题 ≤80 字、说明 ≤500 字、截止时间必须晚于当前且 ≤180 天），审批人不能是本人，且必须是已启用可写成员；列表支持 `scope=mine|todo|all`（all 仅管理员）、`status`、`q`、`limit/offset` 与 `summary{total,pending,approved,rejected,canceled,expired,todo}`。审批为当前环节审批人才能通过/驳回（意见 ≤300 字），否则 409 `APPROVAL_NOT_YOUR_TURN`；通过后推进下一环节并通知下一审批人与发起人，终审通过/驳回后闭环；发起人可撤销（仅 pending）与催办（60 秒限频，429 带 `retryAfter`）；截止时间到达后自动转 `expired` 并拒绝后续决策/撤销/催办（409 `APPROVAL_EXPIRED`）。详情仅发起人、审批人或管理员可见，其余 404/403。
- **通知、活动与审计：** 状态变化写入 E66 通知（`type:'approval'`，含 `approvalId/approvalEvent`），写入 E49 活动账本（`approval_create/decision/cancel/remind`）与操作审计（`APPROVAL_CREATE/DECISION/CANCEL/REMIND/EXPIRE`）；审计仅记录 `commentChars` 不落意见正文。`/health` features 增补 `approvals/approvalFlow`，公共版均为 `false` 且不暴露 `/approvals`。
- **前端与通知直达：** `index.html` 在 `ys-i18n-engine` 前注入 `e81-style/e81-script`：侧栏「审批中心」入口与待办徽标、审批弹窗（6 项摘要、待我审批/我发起的/管理员全部审批、搜索+状态筛选+加载更多、新建表单选择文件与按勾选顺序选择审批人、审批卡片步骤时间线与意见、通过/驳回/撤销/催办、审批动态）；E66 通知面板识别 `approval` 类型并显示文件审批文案，点击通知可直达并聚焦对应审批卡片；支持中英文切换、桌面与手机 390×844 全屏布局、减弱动效。
- **验证与边界：** `node --check server.js` 通过，`index.html` 48 段内联脚本 `new Function` 编译 0 错误；新增 `tests/e81-approvals-check.py` **4/4**，覆盖校验/审批人目录/分页筛选/详情隔离、多级顺序审批/意见/409/催办 429/撤销/驳回/过期/通知/活动/审计不落正文、公共版不暴露、UI 全流程与 7 张桌面/英文/手机截图（`.tasks/e81-approvals`）；回归 `tests/e80-sharehub-check.py` **4/4**、`tests/e70-team-check.py` **5/5**、`tests/e66-collab-check.py` **12/12** 通过。保持零依赖单文件架构，不引入 npm/CDN/外链或外部模型；不改生产数据/配置/启动脚本，不自动发布 GitHub Release。


## E80 · 分享治理与审计洞察 2.0：分享管理中心、留言回复中心与审计查询导出（2026-12-19）

- **A · 分享管理中心 2.0：** `server.js` 新增持久化 `db.shareStats`（每分享累计访问/下载/投递上传/留言计数 + 最近 200 条事件时间线，不记录 IP、令牌或正文），公开访问、单文件下载、打包下载、投递上传与留言都会更新统计；`GET /shares` 附带标题、条目数、状态（`active/paused/expired/exhausted`）与统计摘要，新增 `GET /shares/:slug/stats?limit=` 与 `PATCH /shares/:slug`，支持暂停/恢复、续期 +7/+30 天（从当前到期时间累加）、改为永久、访问上限与重置访问次数、修改/清除提取码（改码清空失败计数）、留言开关，并写入 `SHARE_MANAGE` 审计（不落提取码明文）；删除分享同步清理统计。暂停的分享在 `/s/:slug` 及其内容/留言/投递端点统一返回 410 `SHARE_PAUSED` 且不泄露文件列表，恢复后旧提取码/新提取码校验恢复；公开分享响应一律 `Cache-Control: no-store`，避免暂停页 410 被浏览器缓存导致恢复后仍显示暂停。`index.html` 注入 E80 弹窗：侧栏「分享管理」入口、6 项概览指标、按状态/关键词筛选、分享卡片统计、内联改提取码、复制/打开/暂停/恢复/续期/永久/重置/撤销与可展开事件时间线；E61 文件详情抽屉分享列表增加状态、统计摘要与「管理」按钮直达卡片，公开分享页展示暂停提示与分享者回复。
- **B · 访客留言中心 2.0：** 新增 `GET /comments` 聚合当前账户全部分享的留言，返回 `items/total/totals{comments,replied,pending}/shares` 分面，支持 `q`（访客名、正文、回复、分享标题）与 `share` 精确筛选，跨成员隔离；新增 `PATCH /shares/:slug/comments/:cid` 回复/清空回复（去控制字符、≤300 字、超长 400 `REPLY_TOO_LONG`、空回复删除回复字段），继续复用 `DELETE /shares/:slug/comments/:cid` 删除；回复保存在 `comments[].reply/repliedAt`，公开分享页 `/s/:slug` 返回并由 E12 分享页渲染 `.e12-comment-reply`；回复/删除写入活动账本与 `SHARE_COMMENT_REPLY`/`SHARE_COMMENT_DELETE` 审计且不记录回复正文。分享管理中心「访客留言」标签支持汇总、搜索空态、按分享筛选、回复、清空回复与删除，操作后同步公开页。
- **C · 审计中心 2.0：** `server.js` 新增 `readAuditAll()` 合并读取 `audit.log.2/.1/audit.log`，`auditFiltersFromQuery`/`matchAudit`/`auditQuery` 支持 `q/method/actor/owner/status/from/to` 筛选与分页，返回 `entries/total/offset/limit/hasMore/methods/actors/summary{total,byStatus}`；日期按 UTC 日界解释、非法日期或起止颠倒返回 400；`GET /admin/audit/query` 限 `limit=1..200` 与 `offset`，保留旧 `GET /admin/audit?limit=` 响应形状；新增 `GET /admin/audit/export.csv` 导出筛选结果（最多 5000 行、UTF-8 BOM、中文表头、字段引号转义、对 `= + - @` 起始单元格加前导单引号防公式注入），导出动作写入 `AUDIT_EXPORT` 且不包含令牌/Cookie；非管理员访问一律 403。`index.html` 为管理员注入「审计中心」侧栏入口与弹窗：5 项摘要卡、关键词/方法/操作者/状态/起止日期筛选、重置、非法日期提示、结果列表、加载更多与带同源 Cookie 的 CSV 下载，中英文与手机 390×844 适配。
- **验证与边界：** `node --check server.js` 通过，`index.html` 47 段内联脚本 `new Function` 编译 0 错误；新增 `tests/e80-sharehub-check.py` **4/4**、`tests/e80-comments-check.py` **3/3**、`tests/e80-audit-check.py` **4/4**，覆盖统计/暂停 410/续期/改码/成员隔离、留言聚合/回复生命周期/公开页同步、审计筛选/分页/轮转日志/CSV 注入防护/权限、桌面/英文/手机截图（`.tasks/e80-*`）；回归 E61 升级 **14/14**、E79 投递收集 2.0 **5/5**、E79 版本时光机 2.0 **5/5** 通过。保持零依赖单文件架构与旧分享/审计接口兼容，不引入 npm/CDN/外链或外部模型；不记录访客 IP/令牌/正文到分享事件或留言审计，不自动发布 GitHub Release。


## E79 · 通行密钥、远程下载 2.0、投递收集 2.0 与版本时光机 2.0（2026-12-19）

- **A · Passkey / WebAuthn 无密码登录：** `server.js` 零依赖自实现 CBOR/COSE 解析与 ES256/RS256/Ed25519 验签，新增 `/auth/passkey/login/options|verify` 与 `/auth/passkeys`（列表、注册 options/verify、改名/停用、删除），`db.passkeys` 持久化；挑战一次性、校验 origin/rpId/UP、签名计数回退拒绝、每账户最多 10 个，仅签发会话 Cookie；公共版不暴露管理端点。`index.html` 注入 `e79-passkey` 模块：登录门禁「使用通行密钥登录」、安全中心通行密钥区块、虚拟认证器注册与无密码登录，中英文与手机适配。修复未认证限速在匿名首屏 401 累计后误伤带有效 Cookie 请求导致登录后退化演示模式的问题（限速仅对未认证请求计数/拦截）。
- **B · 远程下载 2.0：** 后端支持 probe 后的 1–4 路并发 Range 分段下载、`If-Range`、源站内容变化自动重下、暂停/恢复（保留 `.part` 与断点元数据）、平均限速、定时 `scheduledAt`、失败自动重试 `autoRetry/retryAt`、归档子文件夹自动创建，以及 `POST /remote/:id/pause|resume`；取消清理临时文件，旧 E75 API 保持兼容。前端高级选项可设并发/限速/重试/定时/归档，任务卡显示完成徽标与暂停/恢复；修复限速首块未等待导致平均限速失效的问题（首块即按目标时间预约）。新增 `tests/e79-remote2-check.py` **8/8**，E75 原回归 **8/8**。
- **C · 投递收集 2.0：** 投递配置新增标题、给访客的说明、访客姓名/附言开关与必填、最多份数（0 不限）、单文件上限（受服务端上限钳制）、截止时间与关闭状态；访客上传写入 `submissions` 台账（访客名 ≤40 字、附言 ≤200 字、超长 400），校验必填姓名、关闭/截止 410 `DROP_CLOSED`、份数满 409 `DROP_FULL`、单文件 413 `DROP_TOO_LARGE`、配额不足 413 `DROP_QUOTA`；同名自动重命名，文件进入目标文件夹并写入通知与活动。所有者 `/collect` 支持汇总、更新配置、关闭/重开与移除提交（文件进回收站并释放份数），`/shares` 列表剔除 `submissions`；`index.html` 重写访客投递页与新增「投递收集」管理弹窗，并修复打开已有投递文件夹的分享面板会新建空白收集覆盖/分裂原设置的问题（先发现已有 slug 并回填）。新增 `tests/e79-collect2-check.py` **5/5**。
- **D · 文档版本时光机 2.0：** 版本元数据新增备注（≤200 字）、标签（最多 4 个、每个 ≤16 字、去重）与锁定 `pinned`；`PATCH /files/:id/versions/:vid` 支持任意部分更新，`POST /files/:id/versions/batch` 支持批量打标/锁定/解锁/删除（最多 50 项去重），`GET /files/:id/versions/diff?from=&to=` 支持任意历史版本与当前版本互比；保留策略 `trimVersions` 跳过锁定版本，还原前自动快照当前内容。`index.html` 注入 `e79-version2`：E62 版本工具条新增「版本时光机」入口，弹窗展示版本数与占用、任意版本对比（增删行）、批量管理、时间线（备注/标签/锁定/还原/删除）；修复对比上下文行类名 `.ctx` 与全局样式冲突显示成圆角药丸的问题（改用 `e79v-ctx/e79v-add/e79v-del` 作用域类名）。新增 `tests/e79-version2-check.py` **5/5**。
- **验证与边界：** `node --check server.js` 通过，`index.html` 46 段内联脚本 `new Function` 编译 0 错误；E79 四套测试共 **21/21**（Passkey 3/3、远程下载 2.0 8/8、投递收集 2.0 5/5、版本时光机 2.0 5/5），E75 远程下载回归 8/8，产出 16 张本轮桌面/英文/手机 390×844 截图于 `.tasks/e79-*`。保持零依赖单文件架构与 E70–E78 兼容，不引入 npm/CDN/外链或外部模型；不实现 BT/磁力，版本对比仅支持文本文件；不发布 GitHub Release 或替换源码包。


## E78 · 传输内核与 WebDAV 2.0：应用专用密码、配额与并发分片（2026-12-19）

- **应用专用密码 / API 令牌：** `server.js` 新增 `db.apiTokens` 与 `GET/POST /tokens`、`DELETE /tokens/:id`；密钥以 `ys_` 开头仅创建时返回一次，数据库只存 `sha256('ys-token:'+secret)` 与提示片段，列表不暴露明文或哈希。支持 `dav`（WebDAV 挂载）、`read`（API 只读）、`write`（API 读写）三类作用域与 7/30/90/365 天/永久有效期，每账户最多 20 个有效令牌；成员改密、被禁用或删除时自动撤销其令牌，撤销后 Bearer 与 WebDAV 立即返回 401。
- **API 作用域边界：** 应用令牌调用接口仅放行 `me/files/uploads/downloads/zip/search/tags` 根路径；缺 `write` 的写请求返回 403 `TOKEN_SCOPE_READ_ONLY`，越界根路径返回 403 `TOKEN_SCOPE_FORBIDDEN`，`/admin/*` 与 `/tokens` 一律禁止；同时携带 Cookie 时以应用令牌作用域为准，避免会话绕过只读限制。
- **WebDAV 2.0：** Basic 认证支持「用户名 + 应用专用密码」（`dav` 作用域且 owner 匹配）并保留成员登录密码与管理员总令牌；Bearer/查询参数同样支持 `dav` 应用令牌。根目录 PROPFIND 增加 RFC 4331 `<D:quota-used-bytes>` / `<D:quota-available-bytes>`；PUT 改用唯一临时文件并在失败时清理，避免同一路径并发覆盖；成员只读角色写入仍返回 403 `ROLE_READ_ONLY`。
- **上传内核加固：** `POST /files/:id/uploads` 支持可选 `partSize`（64 KB–64 MB）并校验分片数；分片 PUT 移出数据库写锁，读入请求体后重新读取权威 manifest 同步合并 `partHashes` 与 `touched`，修复多路并发分片丢哈希竞态；分片尺寸不符返回 400 `PART_SIZE_MISMATCH`；`/uploads/check` 增加源文件大小校验并返回 `sizeMismatch`，秒传只硬链接同大小的源文件。
- **传输与访问令牌面板：** `index.html` 注入 E78 样式/脚本，在设置「帮助与设置 → 偏好设置」增加「传输与互联」区块、上传队列标题栏增加「传输」入口；弹窗内可创建/撤销应用密码、一次性查看并复制 `ys_` 密钥与 WebDAV 连接信息，设置 1–6 路并发分片与不限速/0.5/1/2/5/10 MB/s 平均限速（写入 `localStorage['yunshu.transfer']`，刷新沿用），上传队列按并发通道数与限速器预约发送。支持中英文切换、手机单列布局与 `prefers-reduced-motion`。
- **验证与边界：** 新增 `tests/e78-transfer-check.py` **13/13** 通过，覆盖令牌创建/脱敏/哈希存储/撤销、只读与读写作用域及 Cookie 绕过、WebDAV 应用密码/配额/Range/账户隔离/CSRF/并发 PUT、3 路并发分片续传与内容 SHA-256、错片 400、秒传大小校验、真实上传 1.5 MB、并发与限速设置、英文切换、减弱动效与手机 390×844 截图；本阶段为增量加固，不改既有上传协议兼容性与存储布局，未发布 GitHub Release。


## E77 · 相册回忆幻灯片：全屏播放、进度条与减弱动效（2026-12-19）

- **全屏回忆播放：** `index.html` 新增 `e77-memory-style/script`，在 E71 媒体中心工具条注入「回忆播放」按钮；点击后以全屏层播放当前筛选出的图片，显示计数、文件名与日期，支持自动播放（3/4/5/8 秒可调，默认 4 秒）、顶部进度条、上一张/下一张、暂停/继续、随机播放与圆点跳转。
- **交互与适配：** 支持键盘 `←/→` 切换、空格暂停、`Esc` 关闭，手机端左右滑动切换；关闭后恢复页面滚动；Ken Burns 缓慢推移动效在 `prefers-reduced-motion` 与 `:root[data-anim="off"]` 下关闭，进度条改为静态满格；中英文同步，手机 390×844 全屏适配。修复切回第 0 号图层时 `S.active` 未更新的问题（`if (isNew)` 误判 0 为假）并补齐 `@keyframes e77Bar` 与默认 4 秒选项。
- **验证与边界：** 新增 `tests/e77-memory-check.py` **8/8** 通过，覆盖入口与筛选顺序、进度条真实推进、切换间隔与 3 秒自动切换并重置进度、暂停/继续、上下张与圆点、随机、键盘与 `Esc`、英文、`data-anim="off"`/减弱动效与手机左右滑动，产出 7 张本轮截图；回归 E71 灯箱。纯前端改动，不引入 npm/CDN/外链，不发布 GitHub Release 或替换源码包。


## E76 · 私人保险箱：AES-256-GCM 静态加密与内存解锁会话（2026-12-19）

- **零依赖加密后端：** `server.js` 新增 `db.vaults` 与 `data/vault/` 密文目录（目录 0700、文件 0600）；使用 `crypto.scryptSync`（N=16384, r=8, p=1）从主密码派生 KEK，随机 32 字节主密钥由口令以 AES-256-GCM 包裹；条目元数据（含文件名）与文件内容分别以主密钥 AES-256-GCM 加密；数据库只保存盐、包裹密文、IV/认证标签、大小与时间，不存明文文件名、内容或解锁令牌。提供 `GET /vault/status`、`POST /vault/setup|unlock|lock|passphrase`、`GET /vault/items`、`POST /vault/items`、`GET /vault/items/:id/download`、`DELETE /vault/items/:id`；解锁令牌仅存内存并 10 分钟滑动过期，锁定、改口令或服务重启即失效；保险箱占用计入账户配额，上传上限取 `MAX_FILE` 与 64MB 的较小值。
- **保险箱界面：** `index.html` 新增 `e76-vault-style/script`，在个人中心注入入口与模态，支持创建主密码、解锁、锁定、修改主密码、加密上传、列表、下载、确认删除；错误口令、锁定与不匹配提示清晰；中英文同步、手机 390×844 全屏适配。
- **验证与边界：** 新增 `tests/e76-vault-check.py` **6/6** 通过，覆盖创建/错误口令 401、上传下载原文一致、磁盘密文与数据库无明文、解锁令牌不落盘、普通搜索与 `/ai/search` `/ai/ask` `/ai/overview` 零泄漏、删除清理、锁定/重启后默认锁定、改口令后旧口令与旧令牌失效且既有条目仍可下载、跨成员隔离，以及前端锁定/解锁/上传/下载/改口令/删除/刷新/英文/手机，产出 8 张本轮截图；`tools/e42-data-guard.js` 的备份/恢复同步纳入 `data/vault/` 并保持目录 0700、密文 0600 权限。忘记主密码不提供后门恢复；不引入 npm/CDN/外链，不发布 GitHub Release 或替换源码包。


## E75 · 远程链接下载：后台队列、进度、取消重试与 SSRF 防护（2026-12-19）

- **远程下载后端：** `server.js` 新增 `GET/POST /remote`、`GET/DELETE /remote/:id`、`POST /remote/:id/cancel`、`POST /remote/:id/retry`；后台 worker 最多 2 并发，使用原生 `http/https` 逐跳跟随重定向并手动校验目标协议、主机与解析后的 IP，拦截私网、环回、链路本地及云元数据地址（返回 400 `REMOTE_HOST_BLOCKED`），支持 `remoteFetchAllowedHosts` 允许列表；校验单文件上限、账户剩余配额，拒绝带凭据链接与非法文件名/父目录；流式写临时文件，完成后原子入库 `db.items` 与 `blobs`（重名自动避让），写入活动账本、通知与审计；运行中任务不可删除（409 `REMOTE_ACTIVE`），取消后保持 `canceled` 且清理残留，失败可重试。
- **远程下载界面：** `index.html` 新增 `e75-remote-style/script`，侧栏注入「远程下载」入口，模态内可提交链接并查看任务卡片（状态徽标、进度条、错误原因、取消/重试/删除/打开文件）；完成后可直接打开文件详情；中英文同步、手机 390×844 全屏适配。
- **验证与边界：** 新增 `tests/e75-remote-check.py` **8/8** 通过，覆盖未登录 401、非法协议/带凭据/坏文件名/坏父目录/私网与环回/元数据地址拒绝、本地测试源站重定向抓取后 SHA-256 与入库及通知、重名避让、慢速流取消无残留、运行中删除 409、503 失败后重试成功、超单文件上限与配额不足失败均不入库、重定向至私网逐跳拦截，以及前端进度/取消/删除/重试/打开文件/英文/手机，产出 6 张本轮截图。不实现 BT/磁力与外部解压，不引入 npm/CDN/外链，不发布 GitHub Release 或替换源码包。


## E74 · 文档协同房间：在线成员、行号与远端更新提醒（2026-12-19）

- **协同房间后端：** `server.js` 新增 `GET /files/:id/collab` 与 `POST /files/:id/collab/leave`，在内存维护同账户文本文件协同房间，返回在线成员、客户端 ID、最近活动时间、光标行号与修订号；12 秒 TTL 剪枝过期成员并定时清理空房间；缺 `clientId` 返回 400 `COLLAB_CLIENT_REQUIRED`，不存在或跨账户返回 404，非文本文件返回 415，只读成员写操作返回 403。修复请求路径剪枝误删空房间导致成员互相不可见的缺陷（请求路径只清理过期成员，定时器再删除空房间）。
- **协同编辑界面：** `index.html` 在 E64 编辑器注入 `#e74Collab` 在线条与 `#e74RemoteBar` 远端更新提醒条，复用 `ys:e64-open/close/saved/reloaded` 事件与 `__E64` 内容钩子，1.5 秒轮询同步；本地无改动时自动载入远端新版本，本地有未保存改动时仅显示提醒条并保留本地文字，可选择载入最新版本或稍后处理，载入后可继续用新 ETag 保存；中英文同步、手机 390×844 适配。
- **验证与边界：** 新增 `tests/e74-collab-check.py` **6/6** 通过，覆盖参数/不存在/非文本/跨账户拒绝、双成员在线与行号、修订变化、离开移除、双页面在线 2 人与对方行号 L3、保存后另一端自动同步、本地未保存时提醒条与确认载入后保存无冲突、手机与英文，以及 E64 版本历史回归，产出 5 张本轮截图。不改变既有保存接口契约与分享编辑逻辑，不引入 npm/CDN/外链，不发布 GitHub Release 或替换源码包。


## E73 · 企业安全：TOTP 双因素认证、恢复码与管理员公告（2026-12-19）

- **TOTP 双因素（零依赖 RFC 6238）：** `server.js` 新增 `db.totp` 与 `db.announcements` 规范化；新增 `GET /security/totp`、`POST /security/totp/setup`、`POST /security/totp/enable`、`POST /security/totp/disable`。启用需先获取 32 位 Base32 密钥与 `otpauth://totp/` 链接并校验 6 位动态码，成功后一次性返回 8 个恢复码（仅存哈希、每个只能用一次）；`POST /auth/login` 在启用双因素后需携带 `totp`，缺失返回 401 `TOTP_REQUIRED`、错误返回 401 `TOTP_INVALID`（均带 `totpRequired:true`），动态码或恢复码正确后才创建会话；关闭双因素需同时校验当前密码与动态码/恢复码。
- **管理员公告：** 新增管理员专用 `GET/POST/DELETE /admin/announcements`（文本 ≤500 字、级别 `info/warn/critical`、到期时间必须晚于当前）与公开 `GET /auth/announcements`（最多 5 条未过期公告，按创建时间倒序，仅返回公开字段）；非管理员与匿名写请求返回 403。
- **前端安全中心与公告横幅：** `index.html` 新增 `e73-security-style/script`：E17 登录表单增加按需显示的「双因素验证码」输入框（`TOTP_REQUIRED`/`TOTP_INVALID` 时展开并聚焦，错误码清空，正确后登录）；个人中心注入「双因素与公告」入口，打开账号安全模态（状态徽标、密钥/otpauth 链接复制、验证码启用、恢复码一次性展示与复制、关闭表单；仅管理员显示公告发布/列表/删除）；公告横幅在登录页固定顶部悬浮、登录后嵌入主区顶部，支持关闭并写入 `sessionStorage` 记忆、60 秒与窗口聚焦刷新。中英文同步、手机 390×844 底部抽屉、`prefers-reduced-motion` 降级。
- **验证与边界：** 新增 `tests/e73-security-check.py` **10/10** 通过，覆盖 TOTP 全生命周期 API 与 UI、错误码提示、恢复码一次性消费、关闭需密码与验证码、公告校验/发布/删除/权限/浮动与内嵌横幅、非管理员、英文、手机与减弱动效，产出 8 张本轮截图；回归 E70–E72 与既有测试通过。不引入 npm/CDN/外链与外部模型，不发布 GitHub Release 或替换源码包。


## E72 · 本地智能查阅：TF-IDF 全文检索、提取式摘要与原文问答（2026-12-19）

- **本地检索后端：** `server.js` 复用既有文本搜索索引新增 `GET /ai/overview`、`POST /ai/search`、`GET /ai/summary?id=`、`POST /ai/ask`：分词支持中英文并按词频与逆文档频率打分（文件名加权），返回相关度、命中句摘要与高亮所需文本；摘要从文档句子中提取最多 3 句并给出关键词、字数与阅读时间；问答只摘录命中原文句子并附来源文件；无文本文件摘要返回空态，完全在本地计算，不调用任何外部模型。
- **智能查阅界面：** `index.html` 新增 `e72-ai-style/script`：侧栏注入「智能查阅」入口打开模态，展示文档数/已索引数/文本量与「本地 TF-IDF」徽标、热词按钮；全文检索结果卡片含相关度、类型与关键词高亮，可一键查看摘要或打开文件；问答区展示原文引用与来源按钮（跳转文件详情），无结果固定中文提示并注明不调用外部模型；中英文同步、手机 390×844 底部抽屉、`prefers-reduced-motion` 降级。
- **验证与边界：** 新增 `tests/e72-ai-check.py` **7/7** 通过，覆盖 API 检索命中/空结果/摘要/无文本空态/问答来源与无结果、UI 检索高亮/摘要/提问/来源跳转/热词、英文、手机与减弱动效，产出 6 张本轮截图；回归既有测试通过。不引入外部模型、npm/CDN/外链，不发布 GitHub Release 或替换源码包。


## E71 · 媒体中心：月份时间线、图片/视频筛选与可缩放灯箱（2026-12-19）

- **独立媒体视图：** `index.html` 新增 `e71-media-style/script`，在侧栏注入带图片/视频计数的「媒体」入口并新增独立 `media` 视图（不替换既有照片视图）；核心路由 `hashFor()/readHash()` 支持 `/media`，深链 `#/media` 可直接到达。媒体网格按月份分组并显示条目数与总大小，筛选条提供「全部 / 图片 / 视频」及计数，顶栏搜索实时过滤；图片懒加载，视频使用 `<video preload="metadata">` 首帧，缺失或无内容预览显示占位卡。
- **灯箱与适配：** 新增 `#e71Lb` 灯箱：按钮/滚轮缩放 100%–400%（双击切换、拖拽平移）、键盘 `←/→` 切换、`Esc` 关闭、`+/-/0` 缩放/复位、上一张/下一张、下载（attachment 链接）与打开详情；双语标签、手机 390×844 双列网格与底部灯箱不溢出、`prefers-reduced-motion` 禁用过渡与动画。
- **验证与边界：** 新增 `tests/e71-media-check.py` **7/7** 通过，覆盖导航与月份时间线、计数与懒加载、缺失占位、筛选与搜索、灯箱缩放/复位/键盘/下载/详情、英文、手机与深链直达、减弱动效，产出 5 张本轮截图；回归 E55 既有照片与 `#e15Lb` 灯箱未受影响。纯前端改动，不引入 npm/CDN/外链，不发布 GitHub Release 或替换源码包。


## E70 · 团队空间：用户组、共享库与文件锁（2026-12-19）

- **用户组与共享库后端：** `server.js` 的 `normalizeDatabase()` 补全 `groups/libraries/totp/announcements` 默认值，修复重载后字段丢失；新增 `GET/POST/PATCH/DELETE /groups`（管理员维护、成员/创建者可见；成员可关联账户）与 `GET/POST/PATCH/DELETE /libraries`（按用户或用户组授权 `viewer/editor/manager`，管理员自动拥有管理权限）。共享库支持添加当前空间文件引用（最多 50 项、自动去重）、移除（管理员/添加者）、下载引用内容（attachment），以及文件锁 `POST/DELETE /libraries/:id/items/:refId/lock`（默认 30 分钟、可设 1–480 分钟与备注）：只读成员不能加锁（403 `ROLE_READ_ONLY`），他人锁定时返回 409 `ITEM_LOCKED`，仅锁定者或共享库管理员可解锁，被他人锁定的项目非管理员不能移除。
- **团队空间界面：** `index.html` 新增 `e70-team-style/script`：侧栏主导航注入「团队空间」入口打开模态，含共享库列表/新建/详情（添加文件、锁 30 分钟、解锁、移除、编辑成员与角色）、用户组页签（管理员新建/编辑/删除并勾选成员，非管理员只读可见组）；中英文同步、手机 390×844、`prefers-reduced-motion` 降级。
- **验证与边界：** 新增 `tests/e70-team-check.py` **5/5** 通过，覆盖 API 与桌面 UI、共享库与加锁状态、用户组管理、英文、手机与减弱动效，产出 5 张本轮截图；回归 E66–E69、E63、E60、E55、E48、E49 UI 等通过。不引入 npm/CDN/外链，不发布 GitHub Release 或替换源码包。


## E69 · 离线 PWA：断网可开已缓存页面与离线状态条（2026-12-18）

- **Service Worker 静态外壳：** 新增根目录 `sw.js`（缓存版本 `ys-e69-v1`），仅预缓存 `/`、`/landing`、`/manifest.json`、`/icon.svg` 四项静态外壳；页面导航网络优先、失败回退缓存，图标与清单缓存优先并后台更新；其他页面导航断网时返回自带样式的 503 离线页（含「重新连接」按钮）；非 GET 与所有 API/下载请求不拦截，**不缓存任何用户数据、分享内容或 API 响应**。`server.js` 新增 `GET /sw.js`（`application/javascript; charset=utf-8`、`Cache-Control: no-cache, no-store, must-revalidate`、`Service-Worker-Allowed: /`），并精修 manifest（`id`、`display_override`、`lang`、`dir`、`categories`）。
- **离线状态条与识别：** `index.html` 新增 `e69-offline-style` 与 `e69-offline-script`，注册 `/sw.js`；同时监听 `online`/`offline`、Service Worker 的 `e69-offline`/`e69-online` 消息，并在加载时探测 `/health` 以识别「浏览器认为在线但服务端不可达」的场景。离线时底部显示双语状态条（中文/英文随 `data-ys-lang` 切换），恢复联网后短暂提示「已恢复网络连接」并自动收起；支持 390×844 手机、不溢出，`prefers-reduced-motion` 与 `data-anim="off"` 下无过渡。
- **验证与边界：** 新增 `tests/e69-pwa-check.py` **8/8** 通过，覆盖 `/sw.js` 与 manifest 契约、SW 注册激活与接管、Cache Storage 仅含 4 个外壳项（不含 `sw.js` 与 API）、真实停服后首页与官网离线打开、离线状态条、未缓存路径 503 离线页、手机断网无溢出、英文状态条与服务重启恢复；产出 6 张本轮截图。语法 `node --check server.js`、`node --check sw.js` 与 34 段内联脚本编译通过；不引入 npm/CDN/外链，不发布 GitHub Release 或替换源码包。


## E68 · 卷宗动效与官网精修（2026-12-18）

- **应用卷宗动效：** `index.html` 新增 `e68-motion-style` 与 `e68-motion-script`：打开详情抽屉时追加 `e68-drawer-enter` 播放约 320ms 的纸页滑入（手机 ≤900px 改为底部弹层透明动画），动画结束后自动清理类名；为 `.e52-strip-bars` 与 `.e52-folio` 添加错峰入场（`e68BarIn` / `e68FolioLift`），并补充卷宗条/封面卡片悬浮抬升、视图按钮与搜索框的边框/阴影/按压过渡。
- **官网精修：** `landing.html` 新增 `e68-landing-style` 与 `e68-landing-script`：滚动时通过 IntersectionObserver 为导航链接高亮当前章节（`is-current` 与 `aria-current="true"`）；桌面首屏用 `--e68-p` 驱动 `.hero-stage .stage-scene` 独立 `translate` 轻微视差；`.f-card` 增加悬浮抬升与边框变化，按钮箭头、键盘焦点环与导航下划线补齐。
- **降级与验证：** `prefers-reduced-motion` 与 `data-anim="off"` 下抽屉、卷宗条、视差与过渡全部停用；≤900px 关闭卡片抬升与视差，390×844 应用与官网无横向溢出。新增 `tests/e68-polish-check.py` **4/4** 通过并产出 4 张本轮截图；回归 E65、E64、E63、E62、E61、E60、E48、E49 UI、E57 与官网测试通过。仅改 `index.html`、`landing.html` 与中英 CHANGELOG，不引入 npm/CDN/外链，不发布 GitHub Release 或替换源码包。


## E67 · 可靠性与可观测性：管理员诊断中心（2026-12-18）

- **诊断聚合与请求追踪：** `server.js` 新增 `collectDiagnostics()`，聚合数据库、完整性检查、孤立块、上传临时文件、磁盘、近期错误等结果，输出 `ok/at/version/uptime/node/pid/memory/data/uploads/disk/checks/broken/missingBlobs/sizeMismatch/recentErrors/features`；响应新增 `X-Request-Id`；所有 `status >= 400` 的请求写入最近 40 条 `recentErrors` 环形记录；`serveBlob` 对被隔离文件返回 409 `FILE_QUARANTINED`。
- **管理员端点与隔离：** 新增 `GET /diagnostics` 与 `POST /diagnostics/quarantine {ids?}`（将损坏或缺失记录写入 `quarantine`、置 `hasContent=false`、把数据块重命名为 `<id>.corrupt-<ts>`、记录 `quarantine/reason` 活动与 `DIAGNOSTICS_QUARANTINE` 审计）；匿名与非管理员返回 403 `ADMIN_REQUIRED`。
- **诊断弹层与验证：** `index.html` 新增 `e67-diag-style/script`，仅管理员在个人中心注入 `#e67DiagBtn`；弹层展示检查状态、4 张统计卡、检查项、异常文件两段确认隔离与结果、近期错误、复制报告、中英切换与手机全屏。新增 `tests/e67-diag-check.py` **4/4** 通过并产出 5 张本轮截图；生产数据隔离仅在隔离测试库验证，未触碰生产数据；回归既有测试通过（E63 管理入口计数断言随新增入口放宽为 `>=3`），不引入 npm/CDN/外链，不发布 GitHub Release 或替换源码包。


## E66 · 协作分享与通知闭环（2026-12-18）

- **访客在线编辑与版本冲突：** `server.js` 将公开分享路由条件扩为 GET/POST/PUT，新增 `PUT /s/:slug/content/:id?code=`：要求分享权限为 `edit`、上限 2 MiB、拦截 NUL 字节；支持 `If-Match`，旧 ETag 返回 409 `EDIT_CONFLICT` 并附 `{etag,current:{size,modified,etag}}`；写入前用 `snapshotCurrent` 生成历史版本，记录 `edit` 活动并带 `via:'share',share:slug`。公开 `GET /s/:slug` 返回 `requireLogin` 与每项 `etag`；未登录且开启 `requireLogin` 时在校验提取码前返回 401 `{code:'login-required',loginRequired:true}`。
- **通知中心：** 新增 `db.notifications` 规范化与懒初始化、`pushNotification`、`GET /notifications?limit=`、`POST /notifications/read {ids|all:true}`；访客留言、访客编辑、投递上传分别写入 `comment`/`share_edit`/`drop` 通知，并对 viewer 豁免 `POST /notifications/read` 写入门禁；`wantsJson` 包含 notifications，health features 增加 `shareEdit/shareLoginGate/notifications`。
- **前端协作与通知：** `index.html` 修复 `contentUrl` 提取码拼接缺 `?` 的既有缺陷；分享页新增访客编辑按钮与 `openShareEdit` 弹层（加载文本/ETag/保存、409 冲突展示双方字数摘要、载入最新版/仍然覆盖保存）、`renderLoginGate()` 与 `login-required` 分支；分享权限映射补充 `edit:'在线编辑'` 与 `requireLogin`；E64 冲突条增加双方字节摘要与另存副本（`stem-副本.ext`）；新增 `e66-collab-style/script` 实现顶栏铃铛/未读徽标/通知面板（未读与点击标记、全部已读、Esc、手机底部弹层、离线队列、25 秒轮询，且仅在已登录主界面轮询以避免公开页匿名 401）、个人中心通知入口、分享设置中的「在线编辑」与登录门槛；模态 z-index 提到 1000+ 以盖过 `#e12Share`。
- **验证与边界：** 新增 `tests/e66-collab-check.py` **12/12** 通过并产出 11 张本轮截图，覆盖 API 权限/版本/ETag 冲突/活动/通知/`requireLogin`、铃铛与面板、分享设置、访客登录门槛、访客编辑与冲突、E64 另存副本、英文、只读、手机 390×844、reduced-motion、零 console/pageerror/外链；回归既有测试（E48 公开页零报错、E63 管理入口计数断言放宽）。不引入 npm/CDN/外链，不发布 GitHub Release 或替换源码包。


## E65 · 在线文档工作台进阶：模板、大纲、查找替换、导出打印（2026-12-18）

- **模板库：** 新建文档弹层新增模板条，提供「空白 / 会议纪要 / 周报 / 项目说明 / 学习笔记 / 待办清单」六个模板；选择后按当前语言填充对应 Markdown 正文与默认文件名（英文界面生成英文正文与名称），并即时刷新预览与字符统计。已有输入时套用模板先弹出确认，取消则保留原文；空白模板可清空复位；编辑已有文档时模板条自动隐藏。
- **Markdown 大纲：** 预览栏新增「大纲」开关与可折叠大纲列表，按 H1–H4 自动生成并分级缩进；点击条目平滑滚动到对应标题（根据吸顶预览栏与大纲高度计算偏移），滚动时高亮当前章节；无标题或纯文本文件自动隐藏入口。
- **查找与替换：** 弹层头部新增「查找」入口并支持 `Ctrl/⌘+F`：若编辑器已选中文字会自动预填；实时显示「匹配 x / n」或无匹配，`Enter`/`Shift+Enter` 与上/下一个按钮循环跳转并选中匹配；支持替换当前处与全部替换，替换后同步 dirty 状态、实时预览与本机草稿，并提示「已替换 n 处」；`Esc` 或关闭按钮只关闭查找栏并把焦点还给编辑器，不关闭编辑弹层。
- **导出与打印：** 头部新增「导出」菜单（支持方向键/Home/End 导航、`Esc` 与点击外部关闭并归还焦点）：下载源文件保留原扩展名与原文；导出 HTML 为单文件自包含文档，内联阅读样式且对 `<script>` 等正文保持转义；打印 / 存为 PDF 先把渲染正文放入 `#e65PrintArea` 并加 `body.e65-printing`，仅打印正文，结束后清理状态并恢复页面标题。
- **双语、适配与边界：** E60 内联词典扩至 1,626 条，模板/查找/导出/大纲文案与动态计数、提示均随语言切换即时更新（含未改动模板名在切换时同步），模板正文按书写语言保留；桌面头部按钮适配、手机 ≤760px 模板条横向滚动、查找栏自动换行、导出菜单与大屏预览无横向溢出；新增控件全部键盘可达且不逃出弹层焦点陷阱；`prefers-reduced-motion` 与 `data-anim="off"` 下无动画无过渡；只读成员不安装任何 E65 控件。新增 `tests/e65-studio-check.py` **10/10** 通过（覆盖上列全部交互与导出下载内容校验），产出本轮 9 张截图。回归：E64 **15/15**、E63 **12/12**、E62 **10/10**、E61 **14/14**、E60 **10/10**、E48 **15/15**、E49 UI **8/8**、E57 **7/7**；`node --check server.js` 与 30 段内联脚本编译通过；`e42-data-guard verify ./data` 返回 `issues: []`（206 项）。仅改 `index.html` 与中英 CHANGELOG 并新增 E65 测试与截图，未改 `server.js` 与既有 API；不引入 npm/CDN/外链，未发布 GitHub Release 或替换源码包。


## E64 · 在线文档创作与编辑（2026-12-18）

- **新建与编辑：** `server.js` 新增 `POST /files/doc` 与 `PUT /files/:id/content`。顶栏新增「新建文档」入口，抽屉头部新增「编辑」按钮，仅对文本/代码类文件（txt、md、json、js、ts、css、html、yml、log、py、sh、sql、csv 等）显示；新建时自动补齐 `.md`/`.txt` 扩展名、重名自动避让（`名称 (2).md`），编辑保存先写临时文件再原子替换，并自动把旧内容快照进历史版本（沿用账号版本保留策略），同时刷新大小、MIME、修改时间与索引。
- **冲突与草稿保护：** 保存携带 `If-Match`（`<id>-<_rev>`），文件被其他设备/标签页更新时返回 `409 EDIT_CONFLICT` 并附最新内容与 ETag，弹层展示「重新载入最新版本 / 覆盖保存」选择条；编辑中内容按文档自动暂存到本机 `localStorage` 草稿，误关或刷新后重开可「恢复草稿 / 丢弃草稿」，保存成功后自动清除。回收站文件拒绝编辑（409 `IN_TRASH`），2 MiB 以上返回 413，非文本类型 415，含 NUL 字节 400；只读成员隐藏入口且服务端 403 保持。
- **编辑器体验与双语：** 满屏弹层含标题/状态点（已保存/未保存/保存中/保存冲突）、字符·行·字节统计、`Ctrl/Cmd+S` 保存、`Esc` 关闭并归还焦点、Tab 焦点陷阱、关闭前未保存确认；Markdown（标题、粗体、斜体、列表、引用、代码块、链接）实时预览，手机 ≤760px 为全屏编辑并可一键覆盖预览；桌面 200ms 入场与错峰控件动效，`prefers-reduced-motion` 与 `data-anim="off"` 降级为即时显示。E60 内联词典扩至 1,597 条，新增新建/编辑/草稿/冲突/预览状态与默认文档名、放弃确认等词条，E49/E63 活动表新增「编辑了」记录。
- **验证与边界：** 新增 `tests/e64-editor-check.py` **15/15** 通过，覆盖服务端新建/重名/配额/2MiB、自动快照/版本裁剪/409、权限与回收站/跨账户、桌面新建与已有文档编辑、草稿恢复与丢弃、冲突重载/覆盖、键盘焦点、英文、只读成员、手机 390×844、动效降级与零报错零外链，产出 10 张本轮截图。回归：E63 **12/12**、E62 **10/10**、E61 **14/14**、E60 **10/10**、E48 **15/15**、E49 UI **8/8**、E57 **7/7**；`node --check server.js` 与 29 段内联脚本编译通过；`e42-data-guard verify ./data` 返回 `issues: []`（206 项）；生产 8088/8089 已重启，`/health` 200 且首页含 `e64-editor-style`/`e64-editor-script`。仅改 `server.js`、`index.html` 与中英 CHANGELOG 并新增 E64 测试与截图；不引入 npm/CDN/外链，未发布 GitHub Release 或替换源码包。


## E63 · 个人中心增强与 UI 动效打磨（2026-12-18）

- **个人中心功能增强：** 右上角头像与侧栏档案卡打开的个人中心新增「最近动态」区，读取真实 `/activity?limit=3` 展示最近 3 条流转（动作图标、动作、项目名、时间），动态行与「查看全部」均可打开 E49 流转账；读取失败或无记录时显示温和占位，不阻断其他入口。新增「安全状态」行（按登录邮箱显示已绑定/未绑定状态点）与底部「退出登录」按钮（沿用 `handlePanel('logout')`），保留管理员「后台总览」、成员「账户安全与设备管理」、「存储分析」、「偏好设置」四个入口与只读成员视角。
- **桌面与手机动效：** 桌面浮层以右上角头像为锚点（`transform-origin: top right`），`opacity + translateY(-6px→0) + scale(.97→1)` 约 200ms 展开，收起动画结束后再 `hidden` 并支持快速反复切换中断；内部 7 组内容按 0–154ms 错峰入场，配额条 `scaleX` 揭示并带一次柔光扫过，极小用量保留 1.5% 可见条宽（文案仍为 `<1%`）；侧栏档案卡展开时箭头旋转，头像/按钮有受 `hover:hover` 门控的悬浮与按压反馈。手机 ≤640px 变为贴底弹层并显示半透明遮罩（桌面不渲染遮罩、不拦截点击），390×844 无横向溢出、内容完整可见；打开后焦点进入面板，Esc / 关闭按钮 / 外部点击 / 遮罩点击均可关闭并归还焦点；`prefers-reduced-motion` 与 `data-anim="off"` 下禁用动画并即时收起。
- **双语与验证：** E60 内联词典扩至 1,553 条，新增 E63 动态与状态文案及 `@@ 个文件` 规则；个人中心改为按当前语言直出文本，避免英文界面每 2.5 秒重绘时短暂闪回中文；最近动态与空/失败占位随语言切换即时重绘；修复无动态时占位永久停留「正在读取…」的问题。新增 `tests/e63-account-center-check.py` **12/12** 通过，覆盖桌面锚定/错峰/配额揭示、真实最近动态、流转账、四入口、退出接线、键盘焦点、快速切换、reduced-motion 与 `data-anim=off`、手机 390×844、英文切换稳定性、只读成员、动态读取失败占位与零 console/pageerror/外部请求，产出 4 张本轮截图（桌面中/英文、手机、只读成员）。回归：E60 **10/10**、E48 **15/15**、E62 **10/10**、E61 **14/14**、E49 UI **8/8**、E57 账号页 **7/7**；`node --check server.js`、28 段内联脚本编译通过；`e42-data-guard verify ./data` 返回 `issues: []`（206 项，重启前后一致）；生产 8088/8089 已重启，`/health` 200 且首页含 `e63-account-style` 与 `E48/E63` 标记。
- **边界：** 仅改 `index.html`、`CHANGELOG.md`、`CHANGELOG.en.md` 并新增 E63 测试与截图；不改 `server.js`、既有 API 契约、数据目录、`landing.html`、既有测试断言；不引入 npm/CDN/外部字体图片；未在生产数据中造测试数据；未发布 GitHub Release 或替换源码包。


## E62 · 标签与自动标记、版本高级管理、移动手势与存储清理助手（2026-12-18）

- **标签系统与自动标记（A）：** `server.js` 新增 `GET /tags`、`POST /tags/batch`（add/remove/replace，最多 200 项）、`POST /tags/meta`（颜色）与 `DELETE /tags/:name`（只移除标签引用、不删除文件）；自动标签按类型、大小（≥50MB 标「大文件」）、近 7 天修改（「近期」）、剪贴板名称及文件名/正文前 8KB 关键词生成，文件夹不打自动标签。`GET /search?q=tag:名称` 同时匹配自动与手动标签；标签按账户隔离。前端主列表新增标签筛选条（多标签 AND 组合、清除）、批量打标面板（已有标签 + 新建多个标签）、标签管理（改色、删除影响计数）与详情抽屉标签增删（自动标签只读展示）。
- **版本高级管理（B）：** 版本记录新增 `PATCH /files/:id/versions/:vid` 备注、`GET /files/:id/versions/diff` 文本差异（+新增/−删除/上下文；二进制返回 415）、`GET /files/:id/versions/:vid/content` 快照预览与下载、还原前自动保存当前快照、删除历史版本（含确认）；`GET/POST /files/:id/versions/policy`（账号级保留数量/天数策略，保存即清理）与 `POST /files/:id/versions/prune`；`GET /files/:id/versions` 返回占用字节数、策略与当前版本元数据。前端版本页签新增版本占用条、清理旧版本、保留策略面板、版本预览、对比、备注、还原与删除操作。
- **移动端手势（C）：** 列表行左滑打开快捷面板（收藏/取消收藏、分享、移入回收站；单条动作直接调用轻量接口，不再弹出批量浮层），支持顶部下拉刷新提示与刷新；灯箱图片支持双指缩放（1–5×）、放大后单指平移、双击 1↔2.2×、按钮 −/100%/+ 与 1:1 复位，并阻止双指缩放误触发灯箱滑动切换；抽屉在浮层打开、多指触摸与版本面板输入时不误触发下滑关闭。手机 390×844 应用主界面、版本页签、存储面板与灯箱均无横向溢出。
- **存储清理助手（D）：** 新增 `GET /storage/overview`，返回配额占用与百分比、按类型构成（字节与数量）、最大文件 Top、重复文件 SHA-256 分组（按浪费字节排序，单组建议保留一份）及版本占用 Top；前端存储入口打开清理助手，展示环形配额图与三张统计卡、类型构成条、最大文件列表、重复文件分组（单个移入回收站与一键清理保留一份）、版本占用列表与一键清理旧版本。只读成员（`viewer`）隐藏/拦截标签、版本与清理写操作，服务端权限校验不放松。
- **双语与验证：** `index.html` 内联词典扩至 1,545 条并补齐 E62 全部动态文案及自动标签名（`中英可点击切换`，页内切换后标签栏、抽屉标签、版本与存储面板即时重绘）；新增 `tests/e62-all-upgrades-check.py` **10/10** 通过，覆盖四项功能 API/桌面 UI/英文/只读成员/手机 390×844 无溢出/零 pageerror·console error·外部请求，并产出 19 张本轮截图（主界面、标签筛选与批量打标、抽屉标签、标签管理、版本预览/对比/策略、存储清理助手、英文存储与版本、只读桌面/手机、手机左滑/下拉刷新/存储/缩放）。回归：E61 **14/14**、E60 i18n **10/10**、E48 **15/15**、E49 UI **8/8**、E52 **9/9**、E53 **9/9**、E54 **10/10**、E55 **10/10**；`node --check server.js`、28 段内联脚本编译检查通过，`e42-data-guard verify ./data` 返回 `issues: []`（206 项、重启前后一致）；生产 8088 账户版与 8089 公共投递版已重启，`/health` 200 且首页含 `e62-upgrades-script`。
- **边界：** 不引入 npm/CDN/外部字体或图片；自动标签关键词来自文件名与正文前 8KB（未接入 OCR）；版本保留策略按账号生效；重复文件清理仅在隔离测试数据库验证，未改动生产数据；未提交 GitHub Release 或替换源码包。


## E61 · 批量闭环、详情抽屉重构、真实预览与只读审计（2026-12-18）

- **批量操作闭环（A）：** `server.js` 新增 `POST /files/batch`（`move|trash|restore|star|unstar|rename|delete`，最多 200 项，逐项回执）；同名冲突返回 `409 NAME_CONFLICT`，前端预检后提供「保留两份（自动编号）/ 跳过 / 覆盖现有」三态策略，覆盖时被替换旧项移入回收站并在回执返回 `replacedId`。批量 `delete` 仅允许回收站内条目；操作写入活动流水与 `FILES_BATCH` 审计。前端新增进度浮层、结果摘要、按批撤销与失败项重试；批量下载沿用既有 ZIP 能力。
- **详情抽屉重构（B）：** 抽屉头部下方新增吸顶页签「概览 / 版本 / 动态 / 分享」，点击平滑定位并带滚动高亮；文件夹禁用版本页签并说明原因。移除虚假的「共享给」「创建时间」占位，所有者显示真实账户；「分享」页签接入真实 `/shares` 列表，可创建、复制链接与提取码、打开及撤销。
- **真实预览与上传体验（C）：** 远端抽屉预览改用 `/files/:id/preview`，支持图片、视频、音频、PDF、文本/Markdown、CSV 表格、Office 只读文本提取与压缩包条目下载；不支持格式给出提示和原文件下载，失败态可重试。无正文的纯元数据条目继续显示占位，不发出会 404 的内容请求。上传队列新增剩余空间与待上传体积提示，超限时告警。
- **只读成员审计（D）：** `viewer` 角色在账户版进入只读模式：显示「只读成员」横幅，隐藏上传、新建、批量写操作、抽屉写操作、回收站还原、队列、分享创建/撤销与右键写操作，并在捕获阶段拦截写操作点击、删除/重命名快捷键、粘贴与拖放；服务端原有 viewer 写入 403 保持不变，预览与下载可用。
- **双语与验证：** `index.html` 内联词典扩至 1,443 条并新增 E61 动态文案；新增 `tests/e61-upgrades-check.py` **14/14** 通过，覆盖三态冲突、部分失败重试、撤销、真实分享列表、各类预览与失败重试、配额提示、英文界面、只读 UI/API 403、手机 390×844 无溢出，以及零 pageerror/console error/外部请求。回归：E60 **10/10**、E48 **15/15**、E49 UI **8/8**、E52 **9/9**、E53 **9/9**、E54 **10/10**、E55 **10/10**，`server.js` 与 27 段内联脚本语法检查通过。
- **边界：** 不引入 npm/CDN/外部字体或图片；Office 仅只读文本提取，不做版式还原或在线编辑；只读模式为界面与服务端双层限制，未改变既有角色模型与 API 契约。


## v1.1.0 · 账号页、官网宣传页与剪贴板 2.0 公开发布（2026-12-17）

- 整合 E53–E57 迭代：访客分享页 2.0 与整包下载、访客链路真人失效页、流转账本、调阅台、剪贴板 2.0、官网宣传页与账号页「档案馆入口」重设计。
- 按既有 `yunshu-drive` 双版本仓库规范同步根目录与 `账户空间版/`、`公共投递版/`，保留 `一键部署.sh`、`一键部署-手机.sh`、docs 与历史截图；新增 v1.1.0 发布说明、E57 验证记录与展示截图。
- Release 资产 `yunshu-drive-v1.1.0.zip` 含完整双版本部署目录与逐文件 `PACKAGE_MANIFEST.txt`。

## v1.0.3 · 开源协议切换为 Apache-2.0（2026-12-06）

- 新增根目录 `LICENSE` 与 `NOTICE`，项目切换为 Apache License 2.0；功能与 v1.0.2 相同。
- 此前 v1.0.0–v1.0.2 发布说明保存在 `docs/RELEASE_v1.0.*.md`。

## E57 · 账号页「档案馆入口」重设计与官网动效增强（2026-12-17）

- **账户版账号页重设计：** 将未登录时的 E17 登录门禁 `#e17Gate` 由垂直居中单卡片改为完整「档案馆入口」双栏页：左侧深色品牌栏放置印章、品牌字标、主标题「把每一份文件，安放在该在的位置。」、档案叠页与年度归档文件夹插画、「藏」印章与三项事实；右侧纸面区域为 432px 纸本登录卡（顶部朱砂短线、空间徽章、标题、表单与隐私/Cookie 提示）。保留了全部既有认证 ID、登录/邮件验证码/重置密码/创建账户四模式逻辑、管理员与成员登录契约；≤980px 切换为单列，隐藏左栏并显示手机品牌条与同款主标题，≤430px 进一步收紧间距。
- **账号页交互与动效：** 卡片、品牌文案、档案叠页、印章按序入场；密码框新增「显示/隐藏密码」按钮（`aria-pressed`/`aria-label` 同步、切换后焦点回到密码框，切换登录模式时自动复位）；登录方式标签增加滑动药丸底座，按激活按钮实测 `offsetLeft/offsetWidth` 对齐并在 `resize` 时重算；模式切换时表单轻换场；错误提示淡入；提交按钮加载态使用 `data-busy="1"` 显示旋转加载圈并保留箭头，失败或重置后清理加载态；适配暗色主题、`prefers-reduced-motion` 与 `:root[data-anim="off"]`。
- **官网宣传页 `landing.html` 动效与微交互增强：** 顶栏底部新增随页面滚动增长的朱砂到金色阅读进度条，并在滚动超过 12px 后切换吸顶阴影态（不改变顶栏高度）；首屏舞台支持精细指针设备上的轻量 3D 视线倾斜（rAF 写入 `--px/--py`，离开/取消/减弱动效时归零）；工作流面板激活时子项按 50ms 级差错峰入场；能力卡 hover 时显示跟随指针的径向光斑与图标轻旋转放大；FAQ 展开答案文字淡入；结尾 CTA 卡片 hover 微抬、主按钮扫光；手机与 `prefers-reduced-motion` 下自动禁用视差和新增动画，页面仍保持零外链、零外部请求。
- **验证：** 新增 `tests/e57-account-motion-check.py` **7/7** 通过（隔离账户服务：桌面双栏布局与卡片居中无溢出、品牌/官网链接与键盘顺序、密码可见切换、错误口令提示与加载态复位、管理员登录后刷新不再出现门禁、手机 390×844 单列与触控目标、暗色主题、reduced-motion、完整邮件配置下四标签滑块位移/宽度与字段显隐文案、手机四标签无溢出、零 pageerror，人机验证脚本由本地 stub 提供）；新增 `tests/e57-landing-motion-check.py` **6/6** 通过（滚动进度与吸顶态高度不变、三行标题不折行、首屏指针视差双向倾斜与离开归零、工作流错峰入场、能力卡光斑与图标旋转、FAQ 答案淡入、手机无溢出与触控流程、reduced-motion、零外部请求/零 4xx/零 console/pageerror）。回归：E48 **15/15**、E55 **10/10**、E56 剪贴板界面 **9/9**、E56 官网 **12/12**、`server.js` 语法检查通过、`index.html` 内联 25 段脚本可编译、`e42-data-guard verify ./data` `issues: []`；E57 账号页与官网均输出本次桌面/手机/暗色/错误/标签/悬停截图。
- **边界：** 仅修改 `index.html`、`landing.html`、文档并新增 2 个 E57 测试；不改 `server.js`、认证 API、业务数据结构与既有测试断言；不引入 npm/CDN/外部字体或图片依赖；账号页的认证提交、验证码、Turnstile 加载与登录后跳转沿用原有实现。

## E56 · 剪贴板 2.0、微交互增强与官网宣传页（2026-12-17）

- **剪贴板 2.0（修复复制/粘贴静默失效）：** 修复文件视图中 `Ctrl/Cmd+V` 被 `keydown` 提前 `preventDefault()` 后仅调用内部粘贴、当内部剪贴板为空时不响应并阻断系统粘贴的问题；改由 `paste` 事件统一处理。内部剪贴板持久化到 `localStorage`（`yunshu.clip.v2`，`{ids, mode, ts}`），启动恢复并通过 `storage` 事件跨标签页同步；复制/剪切同时向系统剪贴板写入 `YUNSHU-CLIP-V1|copy|id`、`|cut|` 标记，刷新或在无本地存储的新标签页/新配置中仍可解析标记粘贴；清空、剪切移动后同步清除持久化。
- **系统剪贴板文件、截图与文本：** `paste` 事件优先读取 `clipboardData.files/items`，将文件/截图上传到当前文件夹（同名预去重，`image.png` 等通用名自动重命名为 `剪贴板图片-YYYYMMDD-HHmmss.ext`）；纯文本自动生成 `粘贴文本-YYYYMMDD-HHmmss.txt` 上传并给出回执；在输入框/可编辑区域与访客分享页不拦截；非文件视图提示先回到文件夹；空剪贴板、已不存在/回收站条目均给出明确 Toast。修正远程模式下新图片缩略图早于 `POST /files` 上传导致 404 与缩略图缺失的竞态（延迟到记录入库后再 PUT，服务端 `hasThumb` 实测为真）。
- **复制降级与手动兜底：** `copyText` 优先 Clipboard API，非安全上下文/拒绝时走临时 `textarea + execCommand('copy')` 并恢复焦点与选区；全部失败时打开无障碍手动复制面板（`role="dialog"`、文本自动全选、`全选文字`/`关闭`、Esc/遮罩关闭并归还焦点）。
- **界面与动效增强：** 明暗主题切换接入 `ViewTransition` 圆形揭示，以最近一次指针位置为圆心（失效时回退主题按钮中心），临时取消列表命名过渡并带 820ms 安全清理兜底；`prefers-reduced-motion` 或 `data-anim="off"` 直接切换。回到顶部按钮增加随滚动更新的 `conic-gradient` 进度环，并避让桌面/手机传输队列浮钮；选择计数变化增加弹跳；列表行 hover 朱砂墨线、文件图标轻旋转、复选框弹性缩放与工具芯片按压反馈；侧栏帮助前新增「官网宣传页」入口。
- **官网宣传页 `landing.html`：** 新增单文件零外部依赖品牌页（无外链、无外部字体/图片/脚本请求），延续纸本档案视觉：sticky 导航与手机汉堡菜单、三行主标题首屏、纸本界面 mock + 深色调阅台 + 分享卡与查询词打字循环、关键词跑马灯、宣言、四步工作流标签（点击/方向键/Home/End）、8 张 bento 能力卡、深色双版本对比、部署方式终端标签与一键复制命令、FAQ 单开手风琴、朱砂结尾 CTA 与深色页脚；滚动入场与完整 `prefers-reduced-motion` 降级。`server.js` 为两版新增公开静态路由 `/landing.html`、`/landing`、`/site`（受 `serveStatic` 控制），支持 gzip/brotli、ETag/304、缓存与安全头，不注入令牌；README 与官网均可直达。
- **验证：** 新增 `tests/e56-clipboard-ui-check.py` **9/9** 通过（复制持久化与刷新粘贴、跨标签同步、系统标记跨配置粘贴、系统图片/通用文件名与纯文本上传、空/失效反馈、剪切清空、手动复制兜底、主题 ViewTransition 揭示与 reduced-motion、滚动进度环与队列避让、选择计数、官网入口、缩略图服务端入库、零 4xx/console/pageerror）；新增 `tests/e56-landing-check.py` **12/12** 通过（两版三路由 200/不注入令牌、gzip/br/304 与安全头、桌面与手机 390×844 无溢出、主标题不折行、首屏 mock 不被徽章遮挡、工作流/FAQ/部署标签与复制命令、手机菜单、reduced-motion、零外部请求与零 console/pageerror，并输出本次截图）。回归：E55 **10/10**、E54 **10/10**、E53 **9/9**、E52 **9/9**、E49 UI **8/8**、E49 后端 **12/12**、E48 **15/15**、E47 **20/20**、内联 25 段脚本可编译、`e42-data-guard verify ./data` `issues: []`；生产两版重启后 `/health` 正常、首页含 E56 标记、官网路由 200；同时修复 E49 活动流水测试中 4 位提取码夹具易与随机事件 ID 碰撞的偶发误报，以及 E48 移动抽屉快速下滑用例贴近速度阈值、回弹等待与清理定时器撞点的偶发不稳（仅调整测试夹具等待/滑动参数，不改产品与断言）。
- **边界：** 剪贴板仅处理浏览器可读的剪贴板内容与用户主动粘贴事件，不后台读取系统剪贴板；纯文本粘贴生成 `.txt` 不加扩展名解析；官网是项目内公开静态页，不包含真实凭据、内网地址或第三方品牌名；不引入 npm/CDN 依赖，既有业务 API、数据结构与既有测试断言未改。

## E55 · 界面/动效精修：调阅台、可暂停 Toast 与实测缺陷修复（2026-12-17）

- **调阅台指令面板（⌘/Ctrl+K）：** 宽屏顶栏新增命令键入口，≤1180px 从侧栏「调阅台」打开（手机侧栏可见）；继承纸本档案印章、发丝线与朱砂选中态。输入即时匹配本地未删除档案（文件名/路径，按精确命中、全名命中、前缀、收藏与文件夹加权，最多 8 条）与可用指令（上传文件、新建文件夹、切换列表/网格、收藏、最近、照片、回收站、流转账、明暗主题、后台管理、快捷键、使用说明），无本地命中时给出「在整个云盘搜索」转交项，回车后回到根目录并同步顶栏搜索框。支持 ↑/↓、Enter、Esc、Tab 焦点圈、`aria-activedescendant`、主应用 `inert` 与关闭后焦点归还；打开嵌套文件会先进入父目录再选中并打开详情抽屉；公共版自动隐藏流转账/后台管理指令，访客分享页与登录门禁不挂载，浮层层级高于既有面板。
- **调阅台动效与手机形态：** 桌面居中弹层遮罩淡入 + 面板轻落；结果行 18ms 错峰入场，活动行左侧朱砂标记与 Enter 提示滑入；≤760px 变为贴底满宽圆角抽屉，带顶部手柄、安全区页脚「点按条目调阅」与 `dvh` 高度；`prefers-reduced-motion` 与 `data-anim="off"` 关闭入场与过渡。
- **Toast 暂停与进度线：** `toast()` 支持悬停/聚焦暂停自动关闭计时与底部倒计时进度线，移出/失焦后按剩余时间继续；操作按钮点击异常也会关闭提示；Toast 层级提升至所有面板之上。
- **视图切换与缺陷修复：** 列表/网格切换按钮增加滑动底座指示；照片视图对无缩略图/无内容图片不再输出空 `src` 或请求不存在的正文，直接渲染「暂无预览」占位卡，正文加载失败时原位回退；灯箱对无内容项显示「暂无可用预览」，有效图片与视频保持正常。修复 `?share=` 分享页（含 503 失败页）触发主应用 `startViewTransition` 导致旧骨架快照短暂透底的问题；普通主页面导航过渡保持不变。
- **快捷键文案：** 帮助面板与快捷键速查同步为「`/` 聚焦搜索」「`⌘/Ctrl+K` 打开调阅台」。
- **验证：** 新增 `tests/e55-polish-check.py`（隔离账户/公共双服务 + Playwright/Chromium）**10/10** 通过：桌面打开与键盘导航、嵌套文件跳转、网格/主题指令与滑轨位移、Tab 焦点圈与焦点归还、Meta+K、全盘搜索转交、Toast 暂停与进度线、照片占位与灯箱回退（真实图片仍显示）、手机 390×844 侧栏入口与贴底抽屉无溢出、reduced-motion、普通页保留/分享失败页 0 次 ViewTransition、公共版边界、零 console/pageerror。回归：E54 **10/10**、E53 **9/9**、E52 **9/9**、E49 UI **8/8**、E49 后端 **12/12**、E48 **15/15**、E47 **20/20**、内联 24 段脚本可编译、`e42-data-guard verify ./data` `issues: []`。
- **边界：** 仅改 `index.html` 与新增 E55 测试，不改 `server.js`、API、数据结构或既有测试断言；不引入 npm/CDN 依赖；调阅台只检索本地已加载元数据，全文/内容检索仍交由全盘搜索；未做触屏手势滑动关闭调阅台。

## E54 · 访客分享页 2.0：检索、整包下载与故障重试（2026-12-17）

- **分享页检索与类型筛选：** 分享项 ≥ 5 时，E12 分享页在列表上方显示检索条：按文件名或路径即时搜索、按本次分享实际包含的类型动态生成筛选按钮（文档/文件夹/图片/视频/音频/压缩包/其他）、显示「显示 N / 共 M 项」与清除按钮；筛选只重绘结果区，不重建留言表单与预览事件。无匹配时显示「没有匹配的档案」空态并可一键清除恢复全量；按 `Esc` 可清除当前筛选。
- **整包下载（后端 + 前端）：** `server.js` 新增 `GET /s/:slug/zip`，复用既有零依赖 `zipWrite` 流式输出 ZIP（不引入压缩库、不落临时包）；沿用分享有效期、提取码与限速校验，仅 `perm=download` 可用（只读分享 403、不存在/已撤销 404、空内容 404、超 `zipLimitGB` 413）；按分享内相对路径归档，文件夹分享保留目录与嵌套子文件，跳过缺失内容并处理重名。可下载的多文件或文件夹分享在标题徽章区显示「下载全部」，带提取码分享的 ZIP 链接保留 `code`；单文件分享不显示该入口，代码保持零依赖。
- **加载失败可重试：** 分享读取失败（网络错误/5xx）的失败页增加「重新加载」按钮，点击后重新请求并恢复列表与检索条；404/410 失效页与提取码错误页不提供无意义重试。
- **移动端与细节：** 390×844 下检索框、类型筛选、结果计数与「下载全部」均可见且无横向溢出；「下载全部」按钮图标与徽章区垂直居中对齐；单文件小分享仍保持 E53 简洁形态（不渲染检索条与下载全部）。
- **验证：** 新增 `tests/e54-share2-check.py`（隔离服务 + Playwright/Chromium）**10/10** 通过，覆盖多文件 ZIP 内容/文件名/权限/提取码、文件夹嵌套路径、桌面筛选与空态、浏览器实际整包下载、只读分享无下载入口、手机无溢出、提取码分享、503 失败重试、单文件小分享保持与零 console/pageerror。回归：E53 **9/9**、E49 后端 **12/12**、E47 **20/20**、E48 **15/15**、E49 UI **8/8**、E52 **9/9**、内联 23 段脚本可编译、`e42-data-guard verify ./data` `issues: []`。
- **边界：** 既有分享 JSON 响应字段、分享/文件数据结构、`/s/:slug/content` 与留言/投递逻辑未改；E47/E48/E49/E52/E53 既有断言未改；不引入 npm 依赖；未做多 GB 分享打包压力测试。

## E53 · 访客链路与公共版边界收口（2026-12-16）

- **分享页直达修复（不破坏 API）：** `GET /s/:slug` 仍作为 JSON 内容接口保持原契约；当浏览器直接导航（`Accept` 含 `text/html`）时返回 **302** 到 `/?share=<slug>` 并保留 `code` 参数，新增 `/s/:slug/view` 同样跳转；失效/不存在/已撤销的 slug 在浏览器中进入真人失效页，不再显示原始 JSON。API 客户端（`Accept` 不含 `text/html`，含 `*/*`）仍得到与 E47/E49 相同的 JSON 200/401/404/410 响应。
- **分享页访客反馈：** 提取码错误时显示「提取码不正确，请重新输入」并清空 sessionStorage 中的错误码与输入状态；触发限流（429）显示「尝试次数过多，请稍后再试」；错误提示加 `role="alert"`。修复分享页顶部「云枢 · 网盘」徽章与全局 `.seal` 类名冲突导致的圆形挤压换行（改为 `.e12-badge.is-seal`），桌面与 390×844 手机均恢复为单行胶囊。
- **公共投递版账本边界：** 公共模式（`accessMode: public`）下 `/health` 的 `activityLedger/activityFilters/activityClear` 返回 `false`，`/activity` 的 GET/DELETE 返回 404，`recordActivity` 不再写入公共活动；E49 前端脚本在公共模式早退，不注入 `#activityNavBtn` / `#activityTopBtn` / `#e49Ledger`，打开公共文件详情也不会请求 `/activity`。账户空间版流转账入口与功能保持不变；公共版既有 `db.activity` 数据不回滚、不主动删除。
- **E48 手势测试稳定化：** `tests/e48-motion-check.py` 的 `swipe()` 在 `pointerdown` 后与 `pointerup` 前各留短暂事件处理时间（32ms / 28ms，未越过 90ms 空闲阈值），避免并发负载下首帧或末帧事件尚未落稳导致假失败；不改变任何产品行为与断言。
- **验证：** 新增 `tests/e53-visitor-check.py`（隔离账户/公共双服务 + Playwright/Chromium）**9/9** 通过，覆盖 `/s/<slug>` JSON 契约与 HTML/view 跳转、桌面分享页列表/文本预览/下载链接/留言、手机 390×844 无横向溢出、提取码错误→正确与错误码清理、失效/撤销分享、公共版 health/API/不落账/无账本 DOM 与无 `/activity` 请求、账户版账本回归、全部收集上下文 console/pageerror 为 0。回归：E48 **15/15**、E49 后端 **12/12**、E49 UI **8/8**、E47 **20/20**、E52 **9/9**、内联 23 段脚本可编译、`e42-data-guard verify ./data` `issues: []`。
- **边界：** 分享/文件/活动数据结构、既有 API 成功响应字段与既有测试断言均未改；`/s/:slug` 仅对 HTML 导航与 `/view` 做跳转，POST 留言/投递与内容下载路径不变；不改生产 config/data/frpc；测试使用隔离临时目录与随机端口。

## E52 · 卷宗设计补完：开卷空态、移动端卷宗签条与摘要可交互（2026-12-16）

- **纸本卷宗基线（E50/E51）：** 在 E49 流转账本与卷首摘要之上，补齐两套只读摘要——E50 文件夹卷宗（子文件夹内显示件数、已占容量、最后改动、类型构成条与图例、今日改动/子文件夹/已分享）与 E51 视图卷宗（最近/收藏/共享/回收站/标签视图显示标题眉题、件数、容量、类型构成与三格事实）；公开投递模式不显示任何账户卷宗。
- **开卷空态：** 新增 `#e52-dossier-style` / `#e52-dossier-script` 独立层包装 `emptyHTML()`，用开卷折页插画、眉题、主标题、说明与主行动替换通用空态。覆盖空库根目录（账户版「你的档案室，还没有第一份卷宗」：上传第一份文件/新建文件夹、三步说明、先看看流转账；公共版「投递箱还没有收到文件」：上传/新建文件夹与公共三步说明）、空文件夹（带当前文件夹名）以及最近/收藏/共享/回收站/标签空视图；搜索空态、类型筛选空态与连接失败态保留原逻辑。≤760px 隐藏折页插画改为紧凑单列。
- **移动端卷宗签条：** ≤760px（且非公共模式）在列表表头前注入 `#e52Strip`，镜像桌面卷首摘要/文件夹卷宗/视图卷宗的数据：眉题、件数/容量、近七日迷你柱图或类型构成条、辅助信息；根目录签条带「流转账」入口，打开抽屉或进入桌面宽度时隐藏。深色主题与 320px 窄屏（隐藏辅助句）适配。
- **摘要可交互：** 卷首「回收站」点击或键盘 Enter/Space 进入回收站；「已分享」打开 E49 流转账并默认选中「分享」分类（`E49Activity.open({category})` 扩展，0 条也保持分类空态）；文件夹/视图卷宗图例中的可筛类型改为 `.fb-leg-btn[data-e52-filter]` 按钮，点击或键盘触发对应类型筛选并隐藏卷宗，合并的「其他」保持只读；筛选按钮同步 `aria-pressed`。
- **可访问性与动效：** 事实链接与图例按钮有 hover/focus 可见态与 44px 级触达面积；`prefers-reduced-motion` 下关闭 E52 入场与过渡（沿用全局 0.01ms 收敛规则）。
- **验证：** 新增 `tests/e52-dossier-check.py`（隔离服务 + Playwright/Chromium）**9/9** 通过：桌面空库开卷空态、开卷直达流转账、手机 390×844 空态、空文件夹与各空视图/搜索空态不误改、回收站/分享流水交互、图例筛选与复位、手机根/文件夹/视图签条（含抽屉隐藏、深色、reduced-motion）、公共版空态与无账户入口、全部上下文 console/pageerror 为 0。回归：内联脚本 23 段编译通过、E47 **20/20**、E48 **15/15**、E49 后端 **12/12**、E49 UI **8/8**、`e42-data-guard verify ./data` `issues: []`。
- **边界：** 仅改前端 `index.html`，不改 `server.js`、API、数据模型与生产数据；空态仅替换展示层，不改搜索/筛选/加载/错误重试状态机；移动签条只读镜像桌面摘要，不新增统计口径。

## E49 · 流转账本：按账户隔离的操作流水与纸本账簿面板（2026-12-16）

- **后端账本模型：** `db.json` 新增 `db.activity`（按 ownerId 分桶的对象），每账户默认保留最近 **300** 条；可通过 `activityMaxEntries` 或环境变量 `YUNSHU_ACTIVITY_MAX_ENTRIES` 调整（范围 10–2000）。入账复用现有写锁与原子落盘事务，重启后保留。
- **记录范围与隐私：** 记录文件创建/上传/重命名/移动/收藏/标签/回收站/还原/删除、分享创建/更新/撤销、留言新增/删除、历史版本还原/删除等元数据事件；由后端派生 `file/trash/share/version` 分类。**不记录文件正文、留言正文、分享提取码或令牌**；本人操作统一记为「我」，访客留言只记访客名与字数。
- **接口：** 新增 `GET /activity`（`limit` 1–100、`offset`、`category`、`q` 文件名/事件搜索、`itemId` 限定项目；返回 `items/total/hasMore/stats/maxEntries/categories`）与 `DELETE /activity`（仅清空当前账户账本并写审计）。未认证 401、非法分类或项目 ID 400；账户之间互不可见。`/health` 声明 `activityLedger/activityFilters/activityClear`。
- **前端流转账：** 侧栏「流转账」与顶栏时钟入口打开右侧纸本账簿面板（≤760px 全屏）；提供今日/近七日/累计留存三格统计、分类筛选与计数、文件名搜索（`/` 聚焦、`Esc` 清空/关闭）、日期分组、按项目限定、加载更多、空态、错误重试、清空二次确认。条目可直达对应文件详情或视图；已永久删除条目只读保留。
- **真实抽屉时间线：** 详情抽屉「活动记录」改读 `/activity?itemId=…`，显示该文件的真实流水并可一键查看「这项的全部流转」；版本记录加载恢复统一走断线重试通道（修正 E21 独立闭包访问 `e16Fetch` 报未定义的问题）。
- **视觉与可访问性：** 沿用纸本档案 token（纸面/墨色/朱砂印章），适配深色主题、390×844 手机与桌面；打开时背景 `inert`、焦点陷阱与还原；`prefers-reduced-motion` 与 `data-anim="off"` 下关闭入场与过渡。
- **验证：** 新增 `tests/e49-activity-suite.js`（隔离数据目录与随机端口）**12/12** 通过，覆盖记录完整性、筛选/搜索/分页/统计、账户隔离、清空、重启持久化、上限裁剪、隐私字段与数据守护；新增 `tests/e49-ui-check.py`（Playwright/Chromium）**8/8** 通过，覆盖桌面/手机/深色/减弱动效/清空确认/真实抽屉时间线与零 console 错误；E47 回归 **20/20**、E48 动效检查 **15/15** 通过；`e42-data-guard verify ./data` 报告 `issues: []`。
- **边界：** 账本只覆盖经由已接入 HTTP API 的文件、分享、留言与版本操作；WebDAV 客户端写入、磁盘手工改动以及未接入的批量导入不在本轮覆盖范围。账本只留最近 N 条，不是无限期审计归档；清空仅作用于当前账户。

## E48 · 动效精修：抽屉下滑关闭、分享页入场与微反馈（2026-12-16）

- **移动端详情抽屉手势：** 将原有伪元素拖动条改为真实可抓取手柄（`touch-action:none` + Pointer Capture）；拖动时抽屉始终跟手位移，顶部上拉带 14px 阻尼；松手下拉距离超过抽屉高度 20%（88–170px）或短于 26px 但速度 >0.55px/ms 即下滑关闭，否则按 `--ease-drawer` 回弹；关闭按钮与既有交互保持不变，桌面端与 >760px 抽屉不介入。
- **公开分享页入场编排：** 标题/副标题/徽章 60–140ms 错峰上升，账本与列表行 30–36ms 错峰入场，留言区与灯箱内层轻落位；发布留言后新留言从顶部柔入、留言计数脉冲强调、表单框 `focus-within` 光晕反馈、提交中禁用按钮降低不透明度。
- **搜索与队列微动效：** 搜索摘要条滑入、命中 `<mark>` 由透明背景揭示；上传队列新项轻落位、完成状态柔过渡；为工具按钮/标签/队列按钮/弹层按钮/分享按钮补 `scale(.96)` 按压缩放（130ms，保留各控件原有 transform 语义，hover 仅细指针设备）。
- **可访问性与稳定性：** 新增 `--dur-press/--dur-fast/--dur-enter/--dur-sheet/--ease-drawer` 动效 token，复用既有 `--ease`/`--ease-io`；`prefers-reduced-motion`、`data-anim="off"` 下关闭入场与拖拽手势并收敛过渡时长；修复 `startViewTransition().ready` 被跳过时的未捕获 Promise 拒绝（`Transition was skipped`）。
- **验证：** 新增 `tests/e48-motion-check.py`（Playwright/Chromium + 隔离临时服务）**15/15** 通过，覆盖移动端跟手/回弹/距离关闭/速度关闭、桌面不介入、reduced-motion 与 `data-anim=off`、分享页入场与留言反馈、搜索/队列动效、console/pageerror 零错误；`tests/e47-suite.js` **20/20** 回归通过。
- **边界：** 仍为零依赖单文件前端（无动画库、无 npm 依赖）；不改 server.js、API 或生产数据；手势仅移动端 <=760px 生效；静态截图保存在 `.tasks/e48-motion/`。

## E47 · 搜索 4.0、传输队列、分享留言与稳定性加固（2026-12-16）

- **搜索 4.0：持久化全文索引。** 按账户空间隔离保存 `data/search-index/<hash>.json`（0600），以 `_rev/size/mime` 签名做增量更新；名称与路径仍实时从数据库计算，重命名立即可搜且索引不跨空间泄漏。默认索引单文件读取上限提升至 2 MB，可通过 `searchIndexMaxBytes` 配置。
- **搜索高亮与诊断。** `/search` 结果新增 `snippetRanges`（转义后安全渲染 `<mark>`）与 `index` 统计；新增 `GET /search/stats`、`POST /search/reindex`，索引损坏时自动丢弃并全量重建，不返回 500。
- **分享协作留言。** 查看/下载分享可开启或关闭访客留言（`allowComments`，新分享默认允许，投递分享强制关闭）；`POST /s/:slug/comments` 校验提取码、纯 JSON、正文 1–500 字与 IP 限速；`GET /s/:slug` 返回留言与计数；属主可 `DELETE /shares/:slug/comments/:cid`，其他账户不可越权；审计只记元数据不落正文。
- **上传下载增强。** 公开分享页新增访客留言区（服务端原文 + 前端转义，防 XSS）；分享设置新增「访客留言 允许/关闭」开关；上传队列新增「全部暂停/全部继续」；下载队列新增「全部暂停/全部继续/清理已结束」，服务端新增 `POST /downloads/prune`（仅清理本账户 completed/cancelled/failed 任务，保留活动任务与快照）。
- **健康与安全加固。** `/health` 声明 `searchIndex/searchHighlight/shareComments/transferControls/downloadQueuePrune/searchRebuild`；新增 `tests/e47-suite.js` 隔离数据端到端验收 **20/20** 通过，覆盖搜索增量/持久化/损坏自愈、跨账户隔离、CSRF、留言鉴权/输入验证、分片续传/秒传/Range、下载队列清理、重启复用、数据守护 verify/backup/restore 与前端接入点检查。
- **边界：** 全文索引仅覆盖可判定为文本的文件且单文件默认前 2 MB；不解析图片/音视频内部文字；索引为派生数据可随时重建；不改变既有存储目录和 API 兼容字段。

## E46 · 搜索 3.0：分页、路径折叠与照片路由（2026-12-06）

- 服务端 `/search` 支持 `limit` / `offset`，返回真实 `total`、`offset`、`hasMore`；分页不再把“当前页数量”误当总数。
- 名称或路径已全量命中时不再读取正文，只有内容命中候选才读文本前 512 KB，降低路径型搜索的磁盘扫描。
- 前端摘要条新增「加载更多」：追加下一页结果并显示“已显示 X / 共 N 项”；本地结果已覆盖全部命中时不显示无效按钮。
- 路径命中可折叠：摘要条显示路径命中数，一键隐藏纯路径命中，保留名称/内容命中；再次点击恢复。
- 修复直接打开 `#/photos` 被启动路由重置为 `files` 的问题；照片视图统计、照片内搜索和路径恢复可用。
- 搜索摘要条与按钮适配 390px 手机，无横向溢出。
- 验证：130 条内容命中分页为 100 + 30；路径命中折叠后行数与计数一致；`#/photos` 直接打开保留照片视图。

## E45 · 搜索 2.0：作用域、内容命中与可恢复搜索（2026-12-06）

- 修复云端内容搜索越过当前视图的问题：收藏、分享、标签、最近使用和回收站只搜当前集合，回收站不再被 `!trashed` 系统性过滤。
- 搜索语法与内容检索解耦：`type:`、`tag:`、`owner:`、`is:`、`size:` 先解析，再决定本地过滤与远程内容检索；带筛选条件时仍可搜内容。
- 服务端搜索返回原始大小写路径、命中类型和内容摘要；跳过二进制 / 非文本文件，避免把 ZIP 当文本读出乱码。
- 前端新增搜索范围摘要条、内容命中摘要行、路径命中标识、当前视图统计、搜索中状态和 100 条上限提示。
- 搜索词写入 `?q=`，刷新、复制链接和前进后退可恢复搜索现场；`Escape` 清空搜索，空态与占位符随视图变化。
- 结果仍限制在 100 条；内容检索只覆盖文本文件前 512 KB，不做全文索引。

## E44 · 回收站生命周期、后台预览与立即清理（2026-12-05）

- 文件首次进入回收站写入独立 `trashedAt`；重复 PATCH 不重置，还原清空，客户端不能伪造。
- 自动清理改用 `trashedAt || modified`；目录命中时连同子项统计和删除，同次清理去重；旧数据兼容。
- 新增管理员 `GET /admin/trash/preview`：返回保留天数、根数、条目数、文件数、字节数，不返回文件名、路径或内部 ID。
- 新增管理员 `POST /admin/trash/sweep`：必须 `{confirm:true}`，执行同一 `sweep()` 并写审计 `TRASH_SWEEP`；保留天数为 0 时不删除。
- 后台「存储与回收站」新增「到期清理」：预览可清理、立即清理、二次确认；桌面与 390px 手机可用。
- 新增 `tests/e44-trash-lifecycle.js`：**22/22** 通过；E43 **24/24**、E42 **21/21**、E41 **28/28**、E40 **22/22**、E39 **24/24** 回归通过。
- 边界：小时级定时器未真实等待 1 小时；启动清理和手动清理已验证同一函数；未做物理磁盘擦除与跨主机 TMP 协调。

## E43 · 分享访问上限、后台分享治理与传输恢复（2026-12-05）

- 分享新增 `maxAccess` 与 `accessCount`：访问页在写锁内原子计数，达到上限返回 410；错误提取码和内容下载不计数；更新分享保留历史计数。
- 新增投递分享 `perm:"drop"`：只能绑定一个文件夹，不向访问者展示已有内容；`POST /s/:slug/upload` 校验提取码、属主、配额和 64MB 上限，同名自动改名，不覆盖原文件。
- 后台新增 `GET /admin/shares`、`DELETE /admin/shares/:slug`：全站分享总览与强制下线，写审计；成员不可访问。
- 上传队列新增暂停/继续/取消；取消会中止 XHR、删除上传会话并释放配额预留；上传速度标注为服务端确认速率。
- 新增 IndexedDB 待传快照：刷新/重登恢复未完成任务，已确认分片不重传；完成后清理快照。
- Markdown 支持标题、列表、代码块、粗体、行内代码和安全链接渲染；分享页支持文本预览；修复预览层未定义请求函数。
- 新增 `tests/e43-share-access-drop-admin.js`：**24/24** 通过；E42 **21/21**、E41 **28/28**、E40 **22/22**、E39 **24/24** 回归通过。
- 边界：投递单文件 64MB；访问次数按打开分享页计数；IndexedDB 不能跨设备恢复本地文件。

## E42 · 存储硬隔离、配额预留与回收站策略（2026-12-05）

- 新增 `GET /admin/space-audit`：检查属主缺失/未知、孤立父级、跨空间父目录、分享属主错位、裸哈希或未知属主哈希索引；只返回聚合计数，不暴露文件名或内容。
- 上传会话新增配额预留 `reservedBytes`，新上传开始即占用配额；同一上传续传不重复占额，取消上传释放预留；`DELETE /uploads/:id` 增加属主校验，不能删除其他账户会话。
- 新增 `GET/PATCH /admin/settings`：管理员可配置回收站保留天数（0–3650，0=不自动清理），策略持久化并写审计；成员仍只能看自己的回收站。
- 新增 `tools/e42-data-guard.js`：`verify` 校验空间不变量，`backup` 备份 db/认证状态/DAV 锁/审计/文件，`restore --yes` 显式恢复。
- 后台新增「存储与回收站」「空间完整性」区块，桌面和手机均可用；管理员通过 id 读取成员文件仍返回 404。
- 新增 `tests/e42-space-integrity-quota.js`：**21/21** 通过；E41 **28/28**、E40 **22/22**、E39 **24/24** 回归通过。线上数据库副本演练 67 条、60 个哈希键审计通过，原库哈希未变化。
- 边界：元数据不变量不等同于磁盘加密；回收站到期清理的时钟端到端测试和多主机 TMP 协调仍未完成。

## E41 · 个人云盘空间与管理员配置边界（2026-12-05）

- 账户版每个成员拥有独立云盘空间和配额：成员创建默认 2 GB，管理员可在成员管理行调整 0.1–1024 GB；`GET /admin/users` 返回 `used/items/quotaBytes`，新增 `GET /admin/spaces` 汇总管理员和成员的空间用量。
- 成员登录只看到自己的文件、回收站、搜索、WebDAV、分享、上传配额和用量；管理员后台只能看到成员用量与配额，不读取成员文件内容。配额调整后撤销成员旧会话，重新登录读取新配额。
- 登录页按服务端能力动态渲染：邮件服务未配置时只显示密码登录，不显示邮件验证码、重置密码、创建账户，也不显示任何“请管理员到后台配置”的提示；移除重复的邮箱验证码链接。
- 「邮件与验证码」「后端连接」「数据迁移」「空间分配」只保留在管理员后台/管理员设置；成员设置只显示账户、安全中心、WebDAV 个人凭据和空间说明。公共版用户区不显示任何管理员配置字段。
- WebDAV 按角色显示凭据：管理员用管理员账户 + 访问令牌，成员用自己的邮箱/账户名 + 登录密码。
- 移动端登录标签页保持单行/两列自适应，验证码按钮 44px；文件行与后台成员行调整为触控友好的单列/两列网格；搜索框在手机顶栏折到第二行。
- 旧数据库条目缺少 `modified` 时用 `created` 或当前时间补齐；前端非法日期显示 `—`，不再出现 `NaN月NaN日`。
- 新增 `tests/e41-personal-spaces-config.js`：**28/28** 通过；E40 **22/22**、E39 **24/24** 回归通过。浏览器实拍 1440/390px，成员配额调整端到端通过。
- 边界：真实邮件投递依赖 Resend 配置；应用层空间隔离不等同于磁盘加密；外网速度受隧道带宽与节点限流影响。

## E40 · 邮件验证码登录与可视化邮件配置（2026-12-05）

- 账户版登录页新增「邮件验证码」标签和「使用邮箱验证码登录」入口；输入已验证邮箱后获取 6 位验证码，可直接登录，无需先输入密码。
- 支持管理员邮箱验证码登录：在后台设置管理员邮箱后，管理员可用邮箱 + 验证码登录；管理员密码登录仍使用该邮箱 + 访问令牌。
- 后台新增「邮件与验证码」配置入口，支持填写 Resend API Key、发件地址、Cloudflare Turnstile Site/Secret Key、管理员邮箱和自助注册开关；配置写入 `config.json`，密钥只写不读，接口不回显完整密钥。
- 后台支持发送测试邮件，验证发件配置；API Key、Turnstile Secret、管理员邮箱变更为管理员权限操作并写入审计。
- 邮件验证码登录只要求邮件服务已配置；Turnstile 为可选加固，配置后强制校验。自助注册仍要求邮件服务、Turnstile 和 `registrationEnabled` 同时就绪。
- 验证码仍为 6 位、10 分钟有效、最多尝试 5 次、一次性消费；邮件发送按邮箱 4 次/小时、IP 8 次/小时限流，发送间隔 60 秒。
- 新增 `tests/e40-email-otp-config.js`：配置读写、密钥不回显、持久化、公开状态同步、管理员/成员验证码登录、一次性消费等 **22/22** 通过；E31 16/16、E32 6/6、E39 24/24 回归通过。
- 边界：实际投递依赖 Resend 账户与已验证发件域名；未配置 Resend 时登录页只保留密码登录，不会伪装发送成功，也不向普通用户显示后台配置提示。ChmlFrp 隧道状态不影响本地 8088/8089 验证。

## E39 · 公共投递版 / 账户空间版双模式（2026-12-05）

- 新增 `accessMode: "public" | "account"`：同一套服务端可在“免登录公共投递”和“必须登录的账户空间”之间切换，默认保持 `account`，不影响既有账户版行为。
- 公共模式下匿名请求固定映射到独立的 `public` 空间，跳过登录门禁；`/me`、`/files`、上传分片、下载、ZIP 等直接可用。公共版无法访问 `/admin`、`/export`、`/import` 和成员管理接口（统一返回 403/401）。
- 公共版使用独立 `dataDir`（默认 `./data-public`），账户版继续使用 `./data`，从数据层隔离，避免公共上传混入账户文件。
- 前端按 `window.YUNSHU_BOOT.publicMode` 收敛：不显示登录门禁、退出登录、后台入口、成员安全中心、回收站/收藏/分享侧栏和演示重置入口；顶部显示“公共投递 · 无需账号 · 上传、下载直接可用”。
- 账户版配置 `injectToken: false`，页面不再自动注入管理员令牌；未登录访问 `/me` 返回 401，必须使用管理员账号 + 访问令牌或邮箱成员账户登录。登录页增加「账户空间 · 需登录」标识。
- 账户版登录后顶栏出现「后台」按钮、侧栏出现「后台管理」，打开全屏后台界面：存储用量、最近文件、成员账户、配置摘要、操作审计，并可进入成员账户管理。
- 新增 `config.public.json`、`config.account.json`、`start-public.sh`、`start-account.sh`、`start-both.sh` 和 `README-双版本.md`；端口默认公共 8089、账户 8088。
- 已验证：公共版匿名 `/me` 200、空库 `/files` 200、匿名创建/分片上传/合并/下载内容一致，`/admin/stats` 与 `/export` 均为 403；账户版匿名 `/me` 401，管理员登录后 `/me` 200 且原 86 项数据可读；两版 `/files` 互不可见。浏览器验收公共版无登录门禁、上传按钮可用，账户版显示登录门禁。
- 边界：公共版是“共享公共空间”，不是匿名隔离的个人空间；任何访问者都能管理公共文件。公网部署仍需 HTTPS、限制上传体积并自行承担公开链接的滥用风险。两个版本要同时对外，需要两条端口映射/隧道。

## E38 · 并发下载与隧道单实例收敛（2026-12-05）

- 下载队列从单连接 8MB 顺序下载改为 **2MB 分片、2 路并发**；网络并发拉取，文件写入串行化，确认回执只在落盘成功后发送，避免“服务端已完成、本地没写进去”。
- 每个分片 60 秒超时，最多重试 3 次；单路卡死不会拖死整个任务，暂停/取消会终止所有并发请求。
- 本地 13.9MB 文件下载 1.12 秒完成，下载结果 SHA-256 与服务端源文件一致，验证并发写入没有乱序或覆盖。
- 新增 `start_frpc_once.sh` 单实例包装器：隧道健康时直接跳过；supervisor、watchdog、guard、hold_loop 统一走该入口，避免多个 frpc 客户端争抢同一隧道。
- supervisor 的 frpc 程序改为 `autorestart=unexpected`、`startretries=3`，正常跳过不再被无限重启；hold_loop 同时检查外网健康，避免本地端口波动触发重复拉起。
- 边界：ChmlFrp 免费套餐仍有 8Mbps 上限，且当前节点出现临时限流时外网会波动；并发下载只能利用可用带宽，不能突破套餐上限。

## E37 · 真实传输速度显示与慢速隧道上传修复（2026-12-05）

- 下载队列改为流式读取响应体：每 350ms 用实际到达字节数计算瞬时速率并做 EWMA，慢速隧道下不再等 8MB 分块结束才刷新；进度条、速度和剩余时间同步更新。
- 修复剩余时间参数顺序错误：此前 `etaText(total,done,bps)` 把总数当已完成数，导致永远不显示 ETA；现在正确显示「剩余 N 秒/分钟/小时」。
- 上传分片从 2MB 调整为 512KB，单片完成即回执，进度与速率来自服务端真实确认，不再用浏览器发送缓冲区估算；慢速链路单请求更短，显著降低超时与代理 404 导致的整片失败。
- 修复远程模式上传死锁：此前关闭假进度后队列条目不写入数据库，真实上传没有对象可传；现在入队即建立记录并交给同步器，队列等待真实回执后才退场。
- 分片 PUT 改用 XMLHttpRequest 以保留可观测的上传生命周期；失败仍按 5 次退避重试，失败不再显示“完成”。
- 实测：本地 13.9MB 下载限速 800KB/s 显示 `794 KB/s · 剩余 17 秒`；外网 TCP 2MB 上传 9.3 秒完成，队列依次显示 `235 KB/s`、`281 KB/s`、`348 KB/s`；外网 1.5MB 下载实测 213–761KB/s。
- 边界：外网仍受 ChmlFrp 带宽与限流影响，大文件上传耗时较长；速度是实际回执/读取字节的测量值，不是链路理论峰值。

## E36 · 数据一致性、同机并发写入与上传提交恢复（2026-11-11）

- 新增 `data/db-write.lock` 跨进程互斥写锁；同机多个 Node.js 进程执行会修改 `db.json` 的请求时先获取锁，并在持锁后重新载入最新数据库快照，避免旧内存副本覆盖其他进程已提交的数据。
- 普通请求在处理前检查 `db.json` 文件签名；文件发生变化时重新读取磁盘快照。已存在的数据库文件如果 JSON 损坏、结构不合法或在运行时意外消失，会 fail-closed，不会静默创建空数据库。
- `db.json` 保存改为唯一临时文件 + 文件 `fsync` + 原子 rename，并尝试同步父目录；`0600` 文件权限保留。启动迁移和事务恢复也在共享启动锁内进行，避免第二进程以旧快照覆盖迁移结果。
- 分片上传完成新增 `db-transaction.json` 提交日志和待提交数据库快照。恢复时只接受服务端生成的固定 pending 文件名，并通过最终 blob 的大小和 SHA-256 判断是完成元数据提交还是丢弃未提交快照；如果运行时已提交 blob 但无法完成数据库提交，则服务暂停请求并要求重启恢复，不继续接受后续请求。
- 分片 manifest 每次在共享写锁内从磁盘重新读取，不再信任进程内缓存；分片与 manifest 使用唯一临时文件、文件 `fsync` 和原子替换，避免两个进程交错写同一上传会话时丢失分片哈希。分片合并文件在提交前执行 `fsync`；上传完成后清理分片和 manifest。
- WebDAV 每次请求重新载入持久化 DAV 锁，锁状态使用唯一临时文件、原子替换和 `0600` 权限保存；同机不同进程可以看到其他进程创建和撤销的 DAV 锁。
- 后台清理、哈希索引更新及 DAV 锁过期清理统一经过共享数据库写锁，避免后台定时任务与前台请求并发覆盖数据库快照；过期分享检查改为无副作用读取。
- 新增 `tests/e36-data-consistency.js`：**29/29** 通过，实际启动两个独立 Node.js 进程共享同一数据目录，验证 24 个并发元数据写入无丢失、跨进程读取刷新、DAV 锁跨进程可见、同一上传会话跨进程交错分片且 manifest 哈希不丢失、分片上传提交、模拟 blob 提交后中断恢复、死进程锁回收、数据库 `0600` 权限与损坏数据库 fail-closed。
- 全量历史回归 E21–E36 共 **386/386** 通过；服务端与测试脚本语法、启动脚本、配置 JSON、12 段前端内联脚本均通过检查。
- **边界与取舍：** 这是同一主机/可靠本地文件系统的文件锁协调，不是 Redis、NFS/SMB 分布式锁或多主机事务。数据库写请求会串行化，分片上传请求也在共享写请求协调范围内，极高并发时吞吐可能下降。ZIP/下载作业清单仍使用自己的文件存储，本轮没有统一到 `db.json` 事务。上传两阶段恢复目前覆盖分片上传完成，不代表所有 DAV PUT、秒传、版本恢复和备份恢复都已形成统一的文件+元数据事务。目录 `fsync` 仅在文件系统支持时生效。多 GB 长稳、磁盘写满、真实断电/强杀、第三方 DAV 客户端、异地备份和多主机环境仍待验证。

## E36 源码包整理（2026-11-11）

- 统一保留 E20–E36 合并公告、完整功能/API 参考、各阶段技术报告、E29–E36 验证记录及全部自动化测试和测试 fixtures。
- 移除 `screenshots/` 中 E22/E23 历史截图：这些图片不是当前版本验收截图，也不是运行或测试依赖，避免被误认为 E36 当前 UI 验收结果。
- 保留 `SOURCE_BASE_SHA256.txt` 作为源码基线溯源信息；保留各阶段报告和验证记录，便于审计和复现。
- 本次仅整理文档与包内文件，不修改 `server.js`、`index.html`、配置示例、测试脚本或业务逻辑。
- 整理后重新执行 E21–E36 全部测试：**386/386** 通过；静态检查通过。该结果是对整理后源码的复跑，不代表新增业务能力或生产环境验收。

## E35 · 文件系统安全审计与 WebDAV 边界加固（2026-11-11）

- Cookie 会话认证下的 WebDAV 状态变更方法统一执行同源校验，覆盖 `PUT/DELETE/MKCOL/MOVE/COPY/PROPPATCH/LOCK/UNLOCK`；此前 `LOCK/UNLOCK` 未进入这条 DAV Cookie CSRF 检查，本轮补齐，拒绝不匹配 Origin/Referer 或明确 cross-site 的写请求。
- 收紧 WebDAV `MOVE/COPY` 的 `Destination`：仅允许与当前请求相同 Host、HTTP(S) 协议且位于 `/dav/...` 命名空间；拒绝跨 authority、命名空间外路径、带凭据/query/fragment 的 URL，以及畸形百分号编码。
- WebDAV 源路径和 Destination 路径均严格百分号解码；解码失败返回 400，不再把畸形编码降级为字面文件名；解码后的分隔符及非法文件名由 `validName` 拒绝。
- 对公开分享 slug、分享文件 ID、文件预览 ID、成员 ID、ZIP 任务 ID、下载任务 ID 使用严格 ID/slug 校验后再查表，避免通过 `safe()` 静默归一化外部标识符。
- 审计确认备份 ZIP 导入已采用条目白名单（仅接受 `db.json`、规定格式的 `blobs/` 与 `versions/` 路径），上传分片路径由经过 `validId` 验证的 ID 构造，相关账户归属检查保留；本轮没有对这些已具备约束的路径做无必要重写。
- E34 已有 `MOVE` 源资源锁检查，本轮通过 E35 测试再次验证未持有有效 Lock-Token 时返回 423；该检查不是 E35 新增。
- 新增 `tests/e35-filesystem-security.js`：**17/17** 通过，覆盖 DAV Cookie CSRF、LOCK/UNLOCK、MOVE 锁、Destination authority/命名空间、异常 URI 编码和严格标识符。
- 全量历史回归 E21–E35 共 **357/357** 通过。
- **边界：** 本轮是针对性代码审计和自动化回归，不等于完整渗透测试或生产验收。真实 Windows/macOS/rclone/Cyberduck WebDAV 互操作、反向代理路径改写、恶意 ZIP 模糊测试、多 GB 压力和故障恢复仍待验证；未引入 Redis/多主机共享数据事务，未解决 `db.json` 等全局多写入边界。

## E34 · 持久化会话与同机多进程认证共享（2026-11-11）

- 将登录会话从进程内存 Map 迁移至 `data/auth-state.json`，Cookie 中的 SID 仅作为 HMAC 索引查找；认证状态文件不保存原始 Cookie SID、邮箱地址或客户端原始设备 ID。
- 会话记录包含账户 ID、角色、创建时间、最近活动、固定过期时间、设备标签、IP 与 User-Agent；最近活动最多每分钟落盘一次，避免每个 API 请求都触发完整文件写入。
- 会话读写、登录、登出、单设备撤销、退出其他设备、全部设备退出、密码重置、邮箱换绑、管理员停用/改角色/重置密码/删除账户等会话撤销动作统一使用持久化状态事务，跨进程撤销可立即影响后续请求。
- 兼容 E33 `auth-state.json`：首次初始化时补齐 `sessions` 字段；继续使用本机文件锁、临时文件原子替换与 `0600` 权限。
- 新增每账户活跃会话上限，默认 25，可通过 `maxSessionsPerAccount` 或 `YUNSHU_MAX_SESSIONS` 调整，范围 1–100；超限时按最近活动时间回收最旧会话。
- 设备安全中心显示会话过期时间与持久化说明；管理员健康统计改为读取持久化会话数量。
- 新增 `tests/e34-session-persistence.js`：**24/24** 通过，覆盖服务重启恢复、同机双进程读取、跨进程撤销、登出持久化、SID/邮箱不明文保存、`0600` 文件权限、会话上限、过期清理及管理员停用撤销。
- 全量历史回归 E21–E34 共 **340/340** 通过；静态检查、测试脚本语法、启动脚本和配置 JSON 检查通过。
- **边界：** 仅验证同一主机共享可靠本地 `dataDir` 的两个 Node 进程；文件锁不等于 Redis/多主机分布式锁。业务数据库 `db.json`、WebDAV 锁、下载/ZIP 作业及部分运行态仍存在单进程或文件级限制，不能将 E34 描述为完整的多主机 active-active 网盘。真实邮件通知、浏览器实机、长时间压力和磁盘故障恢复仍需部署环境验收。管理员令牌轮换/紧急恢复尚未实现。

## E33 · 邮箱换绑、安全中心与认证状态持久化（2026-11-11）

- 将注册、登录、密码重置、邮箱换绑验证码及相关发送限流、密码登录失败计数迁移到 `data/auth-state.json`；验证码仅保存 HMAC 摘要，邮箱/IP 限流键经 HMAC 派生，不把邮箱、IP 或验证码明文写入该状态文件。
- 使用本机文件锁串行化认证状态读改写，原子替换并尽可能设置文件权限 `0600`；已实测两个 Node 进程共享同一数据目录时，同一验证码只能成功消费一次。
- 新增邮箱换绑：必须验证当前密码、旧邮箱验证码和新邮箱验证码；邮箱变更后更新账户邮箱标识，撤销该成员全部现存会话并退出当前设备。保留账户 ID 与原个人空间归属。
- 设置页新增「安全中心与设备管理」：查看当前账户在线会话、设备类型、IP、登录时间和最近活动；支持单设备撤销、退出其他设备、退出所有设备。
- 增加已知设备指纹记录与新设备登录通知；密码重置和邮箱变更后也尝试发送安全通知。通知依赖已配置的 Resend 服务，通知失败记录审计，不回滚密码/邮箱安全变更。
- 新增 `tests/e33-security-center.js`：**31/31** 通过；E21–E32 回归 285/285 通过，合计 **316/316**。
- 边界：认证状态锁仅用于同一主机/可靠共享本地文件系统；不等价于 Redis/分布式数据库。登录会话仍在单进程内存中，重启后要求重新登录；多节点部署仍需共享会话存储或可靠粘性会话。真实 Resend 邮件送达、真实浏览器交互和多主机部署尚未验收。

## E32 · 邮箱验证码登录与密码恢复（2026-11-10）

- 登录门禁增加密码登录、邮箱验证码登录、重置密码三种模式，保留邮箱注册流程。
- 增加邮箱验证码登录接口；仅向已验证且启用的成员邮箱发送验证码，登录发送前执行服务端 Turnstile 验证。
- 增加忘记密码流程：邮箱验证码确认后更新 scrypt 密码摘要，并撤销该成员全部现存会话。
- 验证码按用途隔离，10 分钟有效、60 秒冷却、每邮箱每小时最多 4 次、每 IP 每小时最多 8 次、最多尝试 5 次；发送与限流状态在 E32 基线仍为进程内存态；E33 已将验证码和相关限流状态迁移到持久化认证状态文件。
- 新增 `tests/e32-email-otp-reset.js`：6/6 通过；E21–E31 回归 279/279 通过，合计 **285/285**。
- 注意：真实 Resend 邮件送达、真实 Turnstile、公网浏览器流程尚未验收；管理员初始访问令牌恢复、邮箱换绑本人验证与设备管理已在 E33 落地；验证码/限流在同一主机共享本地数据目录时支持跨进程串行消费，但尚非多主机共享认证；管理员初始令牌恢复仍待独立设计。

## E31 · 邮箱身份验证与注册安全（2026-11-10）

- 登录页增加邮箱账户入口；新账户以邮箱作为唯一账户标识，管理员可配置管理员邮箱。
- 新增邮箱验证码注册：6 位验证码、10 分钟有效、60 秒冷却、邮箱/IP 发送频率限制、错误次数限制。
- 接入 Cloudflare Turnstile 服务端验证与 Resend 邮件发送；服务密钥未配置时注册入口关闭，服务端 fail-closed。
- 旧成员可由管理员绑定邮箱；默认关闭旧用户名登录（`allowLegacyUsernameLogin=false`），绑定后使用邮箱登录；迁移窗口可临时开启兼容开关。旧账户数据和个人空间不迁移、不重分配。
- 新增 `tests/e31-email-auth.js`：16/16 通过；E21–E30 历史回归 263/263 通过，合计 **279/279**。
- 注意：真实邮件送达、Turnstile 真实域名验证尚未在本轮环境完成；邮箱验证码登录与密码重置已在 E32 完成；邮箱换绑、设备管理和认证状态持久化已在 E33 继续实现。

## E30 · 持久化下载队列与断点续传（2026-11-10）

- 文件、文件夹和多选下载统一进入传输队列，支持查看状态、暂停、继续、重试和取消。
- 创建任务时生成稳定快照；源文件后续改名、修改或删除不影响已创建任务。
- 支持 Range / If-Range / ETag 与 8 MB 分块下载；本地写入成功后才确认区间进度，未确认分块恢复时重下。
- 任务清单和快照跨服务重启保留，并按账户隔离；默认缓存上限 8 GB、任务保留 7 天。
- 不支持 File System Access API 的浏览器降级为普通下载，不承诺网页托管的本地断点续写。
- 自动化回归：E21–E24、E29、E30 共 **263/263** 项通过。浏览器真实视口截图与多 GB 压测仍未验收。

## E29 · 增量同步安全与备份恢复一致性（2026-11-10）

- 增加账户级墓碑压缩水位；游标过期时返回完整快照，避免长期离线设备残留已删除文件。
- 备份恢复保持修订号单调递增，并为恢复后消失的资源生成删除通知。
- 修复定时同步回调捕获旧函数的问题。
- 自动化回归：**228/228** 项通过。

## E24–E28 · 私有空间、传输基础、预览与运维（2026-11-10）

- E24：实现账户独立空间隔离，覆盖文件、目录、分享、版本、上传、WebDAV、锁、搜索、同步和配额等路径。
- E25：持久化 ZIP 任务清单，保留上传续传与 ZIP 重启恢复基础；当时尚非完整离线双向同步。
- E26：支持 DOCX、PPTX、XLSX 的只读文本提取，不是原版式渲染或在线编辑。
- E27：保留响应式断点与触屏适配；真实浏览器多视口验收未完成。
- E28：增加管理员健康诊断、空间用量汇总与存储一致性检查。
- 阶段回归：E21–E24 共 **209/209** 项通过。

## E23 · 成员协作与冲突保护（2026-11-09）

- 增加 admin/editor/viewer 角色、成员密码哈希、会话撤销与只读权限。
- 增加 ETag 乐观并发控制、冲突副本与目录树冲突保护。
- 注意：E23 本身是共享工作区；账户独立空间隔离在 E24 引入。
- 阶段回归：**160/160** 项通过（E21–E23）。

## E22 · WebDAV、预览与多端 UI（2026-11-09）

- WebDAV 自定义 dead properties 持久化、DAV 锁落盘恢复。
- 增强文本/CSV/ZIP 预览与桌面、平板、手机布局。
- 阶段回归：E21–E22 共 **116/116** 项通过。

## E21 · 文件版本、搜索与条件请求（2026-11-09）

- 增加真实文件历史版本、恢复与删除；文本全文搜索。
- 增加 ETag、If-Match、If-None-Match、If-Range 条件请求和上传续传校验。
- 阶段回归：**50/50** 项通过。

## E20 · 安全与可靠性加固（2026-11-09）

- 加固会话认证、CSRF、空令牌 fail-closed、上传 manifest、分片校验与流式合并。
- 修复 WebDAV 锁、复制覆盖、目录清理、备份恢复和数据一致性边界。
- 详细报告见 `docs/releases/E20加固与回归报告.md`。

---

## 当前仍未完成 / 未验收

1. 离线双向同步守护进程、自动冲突合并与自适应后台调度。
2. Office 原版式渲染/在线编辑、PDF OCR。
3. 320/390/768/1024/1440 px 真实浏览器视觉与交互验收（容器 Chromium 导航卡住，未产出有效截图）。
4. 多 GB 长稳压力、磁盘写满、强杀恢复和多实例协调演练。
5. 异地备份、外部告警及 Windows/macOS/rclone/Cyberduck 等 WebDAV 实机互操作。
6. 多主机 active-active、NFS/SMB 分布式写入协调，以及 ZIP/下载作业清单的跨进程事务。
7. 将 WebDAV PUT、秒传、版本恢复和备份恢复统一纳入可恢复的 blob + 元数据两阶段提交。

> 测试通过仅代表报告所列自动化测试范围，不等于生产环境、多浏览器或多实例验收。
