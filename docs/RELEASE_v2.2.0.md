# 云枢网盘 v2.2.0 主题工坊版发布说明（E145 + E146–E148 维护增强，2026-12-27）

**版本：** v2.2.0「主题工坊 / Theme Studio」 · **功能基线：** E145 · **发布日：** 2026-12-27
**上一版本：** v2.1.0 星桥版（功能基线 E130，已封版） · **许可：** Apache-2.0

> 本版把主题从「换配色」升级为 **四套独立设计语言**，取代此前被否决的 E144 八套纸色展厅。仅前端 `index.html`、`landing.html`、元数据/文档、测试与发布包变更；不改任何后端接口、数据格式或权限语义。文中测试数字均为项目自测，**不是第三方审计或生产级保证**。

## 维护增强（E146–E148，同版本重打包，2026-12-27）

> 在 v2.2.0 主题工坊版（E145 功能基线）之上追加三批同版本维护增强，并据此重打源码包：**不升版本号**（`VERSION` / `RELEASE` 元数据仍为 2.2.0 / E145 / 主题工坊 / 2026-12-27），不改任何后端接口、数据格式、权限或配额，不新增内联脚本（仍 59 段）。以下测试均为项目自测，不是第三方审计。

- **E146 · 次级面板四套设计语言：** 独立 `<style id="e146-panels-style">` 把拂晓 / 液态玻璃 / 印刷粗野延伸到分享管理、审批中心、回收站、通知中心、投递收集、传输中心 3.0、MCP 接入、后台管理、批量打标、版本记录、详情抽屉、右键菜单、个人菜单与命令面板；顺手修复 E145 两处选择器误写（`.e130-panel`→`.e130-card`、`.e86-panel`→`.e86-card`）；≤760px 全屏面板贴边、MCP 底部抽屉按皮肤圆角。`tests/e146-secondary-panels-check.py` 4/4。
- **E147 · 剩余独立业务模块皮肤补齐：** 独立 `<style id="e147-remaining-style">` 覆盖团队空间 E70、智能查阅 E72、远程链接下载 E75、私人保险箱 E76、系统自检 E67、在线文档编辑器 E64 + 导出菜单 E65、分享在线编辑 E66、复制兜底 E56 与存储清理助手 E62 storage；拂晓 8px 弹层 / 4px 控件 / 下划线页签，液态玻璃 26px 玻璃弹层 + blur、18px 卡片、999px 胶囊、22px 导出菜单与 26px 左上圆角存储抽屉，印刷粗野 0 圆角、2–2.5px 硬边、`7px 7px 0` 硬投影、酸黄主按钮与等宽字体；≤760px 弹层宽 `calc(100vw - 16px)`（在线文档编辑器保持整屏契约）、玻璃 24px 圆角、存储抽屉全宽单列。`tests/e147-remaining-modules-check.py` 4/4。
- **E148 · 动效与过渡增强层：** 独立 `<style id="e148-motion-style">` 补齐四皮肤节奏 token、主题切换材质形变（底色/文字/边框/圆角/阴影过渡，`.sidebar` 保留 0.36s transform 首位；液态玻璃 0→28px 260ms、印刷粗野 28→0 150ms）、既有 E70/E83/E84/E65 弹层只换节奏不改 keyframes 名（纸本 E70 保持 300ms，拂晓 200 / 玻璃 300 / 粗野 130ms）、E67 遮罩淡入 + 桌面卡片 `e148DialogIn`（手机禁用卡片动画保住纸本精确全屏与 E147 玻璃内缩形态）、E62 存储清理抽屉 transition + `@starting-style` 从右滑入（320/260/340/160ms，可打断）、E146/E147 控件按压与释放回弹（纸本 .97+1px / 拂晓 .98 / 玻璃 .95 / 印刷粗野 translate(2px,2px)），以及 reduced-motion / `data-anim=off` 全降级（`.e65-menu` 单独 `transition:none` 拿到 `0s`）。`tests/e148-motion-check.py` 11/11；相关回归 18 个套件 135/135 组通过（E124/E125/E126/E145/E146/E147/E65/E66/E67/E70/E72/E75/E76/E83/E84/E62/E64/E56，E65 修复后复跑 10/10）。
- **文档与同步：** 双语 `CHANGELOG.md` / `CHANGELOG.en.md`、`README.md` / `README.en.md`、`docs/README.md` 已加入 E146–E148 条目；`node tools/editions.js --check` 三版逐字节一致；`E60` 10/10、`E96` 5/5、`E88` 4/4 通过。

## 一、四套独立设计语言（不是换色）

| 皮肤 | 名称 | 形态特征（计算样式实测） |
| --- | --- | --- |
| `paper` | 纸本档案 Paper Ledger | 宋体标题 / 发丝细线 / 印章红 / 账簿行距；下挂 8 套纸色 |
| `fluent` | 拂晓 Fluent 2 | Segoe 字栈、白/灰层次、4px 小圆角、1px 细线、252px 侧栏右边线、32px 方角顶栏按钮、下划线页签、46px 紧凑行、8px 弹层圆角、顶栏 56px |
| `glass` | 液态玻璃 Liquid Glass | 深空极光底、236px 浮动胶囊侧栏（28px 圆角 + blur）、58px 浮起胶囊顶栏（24px 圆角 + blur）、999px 胶囊导航/按钮/搜索、54px 半透明玻璃卡行（18px 圆角 + inset 高光）、30px 毛玻璃弹层、渐变胶囊上传按钮、弹簧缓动 |
| `brutal` | 印刷粗野 Print Brutal | Archivo 字体、2px 硬边框、硬偏移阴影（`3px 3px 0` / `8px 8px 0`）、直角侧栏与 64px 顶栏、0px 圆角按钮 34px 高（上传 2px 边 + `2px 2px 0`）、直角搜索框、酸黄 `oklch(0.87 0.165 98)` 高亮、IBM Plex Mono 标签、56px 行、2px 表头底线 |

- `YS_THEME_LIST`：8 套纸色全部标记 `skin:'paper'`，新增 `fluent` / `glass` / `brutal` 三套皮肤条目。
- `applyTheme` 同时写 `data-theme` 与 `data-skin`；非纸本皮肤隐藏顶栏明暗切换 `#themeBtn`（拂晓/粗野为浅色、液态玻璃为深色，按签名外观实现）。
- 纸本色记忆：`state.paperTone` 写入 `prefs.paperTone`，从拂晓/玻璃/粗野点回纸本卡会回到上次纸色（默认月白或上次选择）。
- 月白 `moonwhite` 与松烟 `pinecoal` 的完整 token 块补回，纸本 8 色仍可独立切换。

## 二、主题工坊（`#themePop.e145-studio`）

- **桌面：** 视口 ≥900px 且高度 ≥560px 时为 980px 居中模态 + 全屏遮罩 `#thScrim.e145-scrim`（`left/top 50%` + `translate(-50%,-50%)`，覆盖旧右对齐样本册定位）。
- **移动 / 矮屏：** ≤899px 或高度 <560px 时为底部单栏弹层 `.e145-sheet`（`max-height` 内滚，320px 宽可用）。
- **左栏（实时预览）：** `#esPv` 迷你网盘预览随皮肤切换结构、轮廓与底色；下方名称 / 英文名 / 明暗标签、特征胶囊、设计手记 `NOTE_DESC` 与快捷键提示。
- **右栏（选择区）：**
  - 4 张固定配色布局缩略图皮肤卡 `.es-skin[data-es-opt][data-es-kind="skin"]`（`.es-thumb[data-thumb="paper|fluent|glass|brutal"]` 画出侧栏、顶栏、行、按钮的布局差异）；
  - 纸本色块 8 张 `.es-tone`（`data-es-kind="tone"`）；
  - 跟随系统行 `system:system`。
- **交互语义：** 悬停 / 聚焦只调用预览（`__E145.preview()` / `__E145.currentPreview()`），移出回退当前已应用主题；点击或 Enter/Space 才经 `__E145.setTheme` 应用且工坊保持打开；方向键 / Home / End 循环并同步预览；Tab 圈内；Esc / 遮罩 / × 关闭并归还焦点；可打断；`prefers-reduced-motion` 与 `data-anim=off` 关闭过渡。
- **选中态语义：** 纸本态 `skin:paper` 与当前纸色同时 `aria-checked=true`；非纸本只 `skin:*`；跟随系统时只 `system:system`，`tone:light` 带 `is-resolved` 表示当前解析结果。
- **设置同步：** 设置抽屉「外观主题」同步为 4 张皮肤卡（P/F/G/B）+ 8 纸色 + 跟随系统；`MutationObserver` 在抽屉重写 innerHTML 后同步 `aria-checked`。
- **文案与入口：** 顶栏 `#themePickerBtn` 的 `title` / `aria-label` 改为「主题工坊」（英文 `Theme studio`）；调阅台 `theme-binding` 中文 / 英文字段改为四套设计语言（输入「拂晓 / 液态玻璃 / 印刷粗野」可直接应用，「主题工坊」打开工坊）；暴露 `window.__E145`，保留 `__E139` 状态机与 API。

- **顺手修复（E142）：** 手机新建文件夹底部抽屉松手判定加入 90ms 空闲速度归零（与 E62 快捷面板一致），避免慢拖后停顿松手被最后一次 pointermove 的瞬时速度误判为快速轻扫而关闭。

## 三、对比度实测（canvas sRGB，11 套主题）

| 主题 | ink / paper | 明暗 |
| --- | --- | --- |
| 纸本 light | 16.25 | 浅 |
| 夜读 dark | 15.10 | 深 |
| 青瓷 celadon | 15.14 | 浅 |
| 蓝晒 cyanotype | 15.06 | 深 |
| 秋藏 autumn | 15.57 | 浅 |
| 紫檀 rosewood | 14.89 | 深 |
| 月白 moonwhite | 15.35 | 浅 |
| 松烟 pinecoal | 15.18 | 深 |
| 拂晓 fluent | 15.88 | 浅 |
| 液态玻璃 glass | 17.27 | 深 |
| 印刷粗野 brutal | 17.05 | 浅 |

其余关键文字（ink2 / ink3 / sealtext / btnfg-seal / toast / toastlink / ink3-paper2）全部主题均 ≥4.5（最低 rosewood toastlink 4.66、dark btnfg/seal 4.55）。`meta theme-color` 随主题更新：fluent `#fcfcfc`、glass `#080d1e`、brutal `#f4efdb`，纸本 8 色沿用旧值。

## 四、升级与兼容

- 主题偏好仍只存本机 `localStorage`；旧版已存的 `light` / `dark` / `celadon` / `cyanotype` / `autumn` / `rosewood` / `moonwhite` / `pinecoal` / `system` 均映射到纸本皮肤下；旧 `theme-binding` 仍可解析。
- 不改 `VERSION`（仍 2.2.0）、`schemaVersion`（仍 8）、任何后端接口、数据格式、权限、配额、分享与 MCP 行为；内联脚本保持 59 段。

## 五、测试与验收

| 测试 | 结果 | 覆盖 |
| --- | --- | --- |
| `tests/e145-theme-studio-check.py` | **20/20** | 静态契约、默认态与 API、11 主题对比度/元数据、桌面工坊结构与初始焦点、悬停/聚焦预览、拂晓/玻璃/粗野计算样式结构差异、纸本色与记忆、跟随系统、设置同步、键盘与关闭、持久化、顶栏文案、调阅台、英文、1024×768、390×844/320×568 移动、reduced-motion/data-anim、0 报错 |
| `tests/e139-theme-check.py` | **5/5** | E145 时代纸本回归 |
| `tests/e144-theme-gallery-check.py` | **4/4** | E144→E145 迁移守卫 |
| `tests/e88-final-release-check.py` | **4/4** | release 元数据、官网标识（桌面/手机/公共版、中英文 FAQ7）、源码包逐文件哈希对版 |
| `tests/e96-readme-credibility-check.py` | **5/5** | README / CHANGELOG 可信度与历史记录位置 |
| `tests/e130-mcp-check.py` / `e130-mcp-ui-check.py` / `e131-mcp-enhance-check.py` / `e133-mcp-allowlist-check.py` / `e137-mcp-export-check.py` / `e138-mcp-ui-check.py` | **10/10、6/6、5/5、5/5、5/5、9/9** | 确认 MCP 双向支持与面板不受主题变更影响 |
| `tests/e140-toolbar-check.py` / `e141-nav-shell-check.py` / `e142-new-folder-check.py` / `e143-home-login-check.py` | **12/12、14/14、19/19、11/11** | 工具区、导航壳、新建文件夹、官网主页回归（E142 修复 90ms 空闲速度归零后连续 3 次 19/19） |
| `tests/e124-motion-polish-check.py` / `e125-motion-continuity-check.py` / `e126-interruptible-motion-check.py` | **4/4、4/4、5/5** | 动效、连续性、可打断手势回归（59 段内联脚本编译 0 错） |
| `tests/e83-ui-motion-check.py` / `e85-palette2-check.py` / `e86-transfer-center-check.py` | **4/4、3/3、4/4** | 历史 UI / 调色 / 传输中心回归 |
| `tests/e57-account-motion-check.py` | **7/7** | 账号页四标签滑块动效；CI 负载下把固定 380ms 等待改为等待滑块与激活标签对齐（≤1.5px），连续 2 次通过 |

**验收口径：** Chromium（Playwright）1440×900、1024×768、390×844、320×568；`0 pageerror / 0 console error / 0 4xx`；三版同步后 `node tools/editions.js --check` 通过。

## 六、截图

正式截图见 `.tasks/e145-theme-studio/shots/final-*.png`（不入源码包）：

- 主题工坊：`final-desktop-picker-paper.png`、`final-desktop-picker-fluent.png`、`final-desktop-picker-glass.png`、`final-desktop-picker-brutal.png`、`final-desktop-picker-paper-pinecoal.png`、`final-desktop-picker-en.png`
- 主界面：`final-main-fluent.png`、`final-main-glass.png`、`final-main-paper-pinecoal.png`
- 设置同步：`final-settings-paper.png`、`final-settings-fluent.png`
- 适配：`final-desktop-1024.png`、`final-mobile-390-top.png`、`final-mobile-390-bottom.png`、`final-mobile-390-fluent.png`、`final-mobile-320-bottom.png`

## 七、边界与已知限制

- 仅前端主题表现层；不改权限 / 配额 / 分享 / MCP 行为。
- 四套皮肤按签名外观实现：纸本含 8 色与跟随系统；拂晓、粗野为浅色、液态玻璃为深色，非纸本下顶栏明暗切换隐藏（回到纸本即可切换明暗与纸色）。
- 主题偏好仅本机 `localStorage`，不跨设备同步。
- 未在真实微信 / 企业微信 WebView 实测 `oklch()`、`dvh`、`backdrop-filter`，以 Chromium 实测为准。
- 参考库：UI Moments（`guanmo-ai/ui-moments`，MIT，commit `a82d469`）与 mochi-compose（`feice11/mochi-compose`）的设计原则与组件规范；本项目未复制其代码资产。
- 测试均为项目自测，不是第三方审计；完整历史见 `CHANGELOG.md` 的 E145 条目。