# 004 · E137 MCP 面板：可打断弹层、错峰入场与移动端下拉手势

- 范围：`index.html`（`<style id="e137-mcp-style">` 与 `e130-mcp-script`）、`server.js` 两个管理员接口与检索扩展（动效之外的后端收尾见 CHANGELOG E137）
- 基线：`main 2737799`（E136 已提交未推送，v2.1.0 星桥版维护）
- 技能：`interrupt-ui`（从当前状态反向、关闭中穿透、取消旧定时器）、`gestures`（1:1 track、速度/距离阈值、上拉 rubber-band、scrim 联动、touch-action）、`animation-performance`（只动 `transform`/`opacity`、禁 `transition: all`、无常驻 `will-change`）、`review-animations`（十条标准与 Verdict）、`choreograph`（非均匀错峰）、`apple-design`（减少透明/高对比、按压即时）、`frontend-design` / `emil-design-eng`（层级与克制）、`doubao-ui-design`（设计原则/反模式）。
- 既有契约：E130–E136 MCP 功能与测试 ID、`window.__E130.version` 断言、E134 的 390×844 无溢出/34px 触控/焦点顺序、reduced-motion 上下文、E62/E48/E124–E126 动效层均保持。

## 审计发现（按杠杆排序）

| # | 严重度 | 类别 | 位置 | 问题 | 修复摘要 |
|---|---|---|---|---|---|
| 1 | HIGH | 可打断性 | `index.html:29858-29865`（E134 旧层 `e134CardIn`/`e134ScrimIn`/`e134SheetIn`） | 弹层入场用 keyframes，关闭直接 `hidden=true`；关闭中不能反向、scrim 仍挡住背景点击，重开可能与旧关闭定时器竞争 | 弹层改 CSS transition（scrim 180ms opacity；卡片 240ms `cubic-bezier(.23,1,.32,1)`，桌面 `translateY(10px) scale(.98)`→原位，移动 `translateY(26px)`）；`is-closing` 立即 `pointer-events:none` 并 180ms 退出；`open()` 清 `closeTimer`、清拖拽内联样式并重置状态；`close()` 立即归还焦点，230ms 后 hidden（reduced-motion 即时） |
| 2 | HIGH | 手势物理 | `index.html:30123-30171` | 移动端底部弹层只能点关闭/遮罩，无下拉跟手 | 头部非交互区域 pointerdown + pointer capture；8px 起拖；仅写 `translate3d(0,y,0)`；上拉阻尼 ×0.16（上限 -14px）；速度窗口 EMA 0.7/0.3；下拉进度派生 scrim 透明度；速度 >0.55 且 dy>22 或 dy>max(64,min(140,h*.26)) 关闭；关闭写 110% 200ms 后清理，未达阈值 240ms `var(--ease-drawer)` 回弹并清 transition |
| 3 | MEDIUM | 群组入场/反馈 | `index.html:29870-29887` | 服务器卡片全部同时出现；状态只靠文字胶囊；新增按钮缺少按压反馈 | 首开/切换错峰 `e137CardIn` 220ms `backwards`，延迟 0/30/55/75/90/105/120ms（n+7 起 120ms）；卡片左侧 3px 状态色条（连接绿 `#3c7a57` / 失败印泥红 / 停用灰 / 未测透明）；导出/测试全部/清空/补全/建议 chip 0.97 按压，关闭按钮 .94、搜索清除 .9 |
| 4 | MEDIUM | 重渲染丢状态（缺陷） | `index.html:30574-30631`、`30116-30122` | 复制、校验等触发重渲染时表单草稿被重建清空、`#e130Body.scrollTop` 归零；`loadData` 立即重渲染会吃掉入场错峰；删除/停用后残留失效的检查/调用/测试中状态 | `snapshotFormDraft()` 捕获表单草稿并在 `render()` 前后保存/恢复 `scrollTop`（open/编辑/取消/保存用 `draft:false`）；`loadData` 用签名比较，未变不重渲染；`enter` 仅在有点位时消费；删除/停用/数据更新清理 `inspect`/`call`/`testing`；`openInspect` 切 calls 重置筛选并初始化补全 |
| 5 | MEDIUM | 结果完整性（缺陷） | `index.html` `runToolCall` | 复制结果读取的是 6000 字符截断后的 raw，较长结果复制被截断 | 截断前用 `extractMcpText(full)` 保存 `c.contentText`，复制优先全文；raw 视图仍按 6000 字符显示，README/发布说明如实说明 |
| 6 | LOW | 无障碍/降级 | `index.html:29901-29940` | 新层需补齐 reduced-transparency / 高对比 / reduced-motion / `data-anim=off`；Tab 可移出弹层 | 三个媒体查询 + `:root[data-anim="off"]` 覆盖 transition/animation/按压；焦点陷阱过滤 `checkVisibility`（排除关闭的 `<details>` 子项）并首尾循环；390px 下工具栏/清空/补全链接 34px、运行按钮 36px、chip 34px、补全行单列 |

## 机会扫描（四类门控筛选）

| # | 位置 | 现状 | 目的 | 频次 | 采纳动作 |
|---|---|---|---|---|---|
| 1 | MCP 接入弹层 | E134 keyframes 入场、关闭瞬灭 | 可打断 + 空间连续 | 偶尔（管理员配置时） | transition + `@starting-style`（提示条/补全卡）+ `is-closing` 穿透 + 取消旧闭环定时器 |
| 2 | 服务器卡片列表 | 同时出现、状态靠文字胶囊 | 视线顺序 + 状态指示 | 打开面板/筛选 | 220ms 错峰首波（≤6 项非均匀）+ 左侧色条 |
| 3 | 移动底部弹层 | 无下拉手势 | 直接操作（底部弹层惯例） | 移动端关闭面板 | 1:1 头部下拉 + scrim 联动 + 速度/距离关闭 + 回弹 |
| 4 | 新增表单/操作按钮 | 无按压、提示条瞬显 | 即时反馈 | 偶发 | .97 按压、打印条/补全卡 `@starting-style` |

被拒绝（不新增）：列表过滤时的每卡重排动画（输入高频、会拖慢搜索）、弹层缩放弹跳/弹簧（桌面配置面板应克制）、滚动监听驱动卡片视差、常驻 `will-change`、给按钮加 hover 位移动效。

## 交互状态机（MCP 弹层）

| 状态 | 进入条件 | 视觉/样式 | 可交互性 |
|---|---|---|---|
| Closed | 初始 / 关闭结束 | `hidden`，无 `is-open`/`is-closing`/`is-dragging`，拖拽内联样式清空 | 无 |
| Opening | `open()` | 加 `is-open`；scrim opacity 0→1（180ms）；卡片 240ms 入位；首开卡片 `.e137-stagger` | 全交互；`loadData` 未变不重渲染 |
| Open | 入场结束 | 卡片 `transform:none; opacity:1` | 全部操作、Tab 在弹层内循环、Escape 关闭 |
| Closing | `close()` / 背景点击 / Escape | 移除 `is-open` 加 `is-closing`；scrim `pointer-events:none`；卡片 180ms `translateY(10px) scale(.985)` + 150ms opacity；焦点立即回到触发按钮 | 230ms 后 hidden；期间可再次 `open()`（清 `closeTimer`） |
| Dragging | ≤640px 头部非按钮 pointerdown 后移动 ≥8px | `.is-dragging`（`.e130-card{transition:none!important}`）；`translate3d(0,y,0)`；上拉 ×0.16 阻尼；scrim `rgba(24,17,10,.52*prog)` | pointer capture；`pointerup/cancel` 结束 |
| Dismissing | 松手满足速度/距离 | 移除 `is-dragging`；`S.open=false`；`is-closing`；卡片 inline 180ms 到 110% 并 opacity 0；scrim 恢复过渡淡出 | 200ms 清理后 hidden；reduced-motion/off 即时清理 |
| Snapback | 松手未达阈值 | 卡片 inline 240ms `cubic-bezier(.32,.72,0,1)` 回 `transform:''`；280ms 清 transition | 期间可再次抓住（`.is-dragging` 的 `!important` 覆盖 inline transition） |

## 可打断审计（interrupt-ui 格式）

| Where | Interrupted by | What happened | Fix |
|---|---|---|---|
| MCP 弹层入场（E134 旧 `e134CardIn`/`e134ScrimIn`/`e134SheetIn`） | 入场 30% 时点关闭/再开 | keyframes 从首帧重播；关闭瞬灭；旧关闭逻辑与重开竞争 | 全部改 transition；`open()` 清 `closeTimer` 与内联拖拽样式并重设状态；`close()` 清 `is-open` 加 `is-closing`，`open()` 可中途反向 |
| 弹层关闭中 | 点击弹层后方页面 | scrim 在 180–230ms 内仍拦截点击 | `.is-closing{pointer-events:none}` 立即穿透，230ms 后才 hidden |
| 弹层关闭中 | 立即再次打开 | 旧 `closeTimer` 可能在重开后把 `hidden=true` | `open()` 先 `clearTimeout(closeTimer)`；`finishClose` 用序号/状态校验（打开后旧回调无效） |
| 移动端下拉 | 拖到一半反向/松手/再抓 | 原无手势；若用 keyframes 不能反向 | Track 直接写 `translate3d`（无过渡），松手后才由 transition 收尾；回弹期间重抓由 `.is-dragging` 的 `transition:none!important` 立即接管 |
| 表单输入/复制触发重渲染 | 用户正在填表、滚动到表单中部 | 重渲染清空输入并跳回顶部，观察像是弹层闪一下 | `snapshotFormDraft()` + 保存/恢复 `#e130Body.scrollTop`；`loadData` 数据未变跳过重渲染 |
| 卡片错峰 | 首次加载后 `loadData` 刷新 | 立即重渲染打断错峰动画 | `prevSig` 相同跳过 `render()`；`enter` 仅在有点位时消费 |
| 结果复制（长文本） | 用户点复制 | 复制的是 6000 字符截断后的 raw | 截断前保存 `contentText` 全文，复制优先全文 |

未破坏列表：E130–E136 MCP 面板与后端接口契约；E134 的粘性跳转/表单标签/焦点顺序；E135 的焦点与滚动保持；E136 的自动模板/校验；E124–E126 动效层；无 `transition: all`；无 `scale(0)`；无 `will-change` 常驻。

## 性能审计（animation-performance 格式）

| Finding | Location | Cause | Before | After | Verified |
|---|---|---|---|---|---|
| F1 弹层只动合成属性 | `index.html:29860-29865` | 旧 keyframes 无法中途反向，且关闭无过渡 | `animation:e134CardIn/e134ScrimIn` | `transition: transform/opacity/background-color`，只写 `translateY/scale/translate3d` 与 opacity | E137 UI 测试读取 computed `transitionProperty`/`animationName` 与 `getAnimations` |
| F2 拖动期禁过渡 | `index.html:29864`、`30123-30171` | 跟手阶段若保留 transition 会拖尾 | — | `.is-dragging .e130-card{transition:none!important}`；move 只写 `transform` 与 scrim `backgroundColor`，不写父级 CSS 变量 | E137-M 小拖 34px 回弹 / 大拖 240px 关闭与内联清理 |
| F3 禁 `transition: all` | `index.html:29858-29940` | 全属性过渡会触发无关颜色/布局计算 | — | E137 新层逐属性列 transform/opacity/background-color/border-color/color | E137-A 静态断言 |
| F4 错峰不阻塞交互 | `index.html:29875-29883` | 卡片动画期间如被重渲染打断会闪烁 | 无错峰 | `e137CardIn 220ms backwards`（非 forwards，不锁终态）；仅首波 6 项非均匀延迟 ≤120ms | E137-B 检查 delay 0/0.03/0.055s 与再次打开重放 |
| F5 焦点陷阱开销 | `index.html` keydown 处理器 | 每次 Tab 查询所有可聚焦子节点，关闭 `<details>` 内按钮会误算可见 | 无陷阱 | 仅在 Tab 按下时查询，`checkVisibility({checkVisibilityCSS:true,visibilityProperty:true})` 过滤 | E137-B 正反向循环与关闭详情内的卡片内按钮排除 |
| F6 真机采样 | — | headless Chromium 无 GPU/真实触控采样 | — | 以计算样式、几何断言与 drag 事件验证；120Hz 真机帧时序/触感未验证 | 属【不确定】静默差距，不宣称已验证 |

## 编排/时长

| 元素 | 起始 | 时长 | 运动 | 说明 |
|---|---|---|---|---|
| 弹层 scrim 入场/退场 | 打开/关闭点击 | 180ms | opacity 0↔1 + background-color | `ease`；`is-closing` 立即 `pointer-events:none` |
| 弹层卡片入场 | 打开 | 240ms | `translateY(10px) scale(.98)`→none + opacity 0→1 | `cubic-bezier(.23,1,.32,1)`；移动基态 `translateY(26px)` |
| 弹层卡片退场 | 关闭 | 180ms / 150ms | `translateY(10px) scale(.985)` + opacity→0 | 230ms 后 hidden（reduced-motion 即时） |
| 卡片错峰 | 首开/重开 | 220ms + delay 0–120ms | `translateY(8px)` + opacity 0→1 | 0/30/55/75/90/105/120ms；`backwards`；reduced-motion 取消 |
| 移动端拖动 | pointermove | 实时 | `translate3d(0, dy, 0)` + scrim opacity | 1:1，无过渡；上拉 ×0.16 阻尼 |
| 移动端关闭 | 松手达阈值 | 200ms（180ms 移动 + 160ms 淡出） | 到 `translate3d(0,110%,0)` + opacity 0 | 速度 >0.55 且 dy>22，或 dy>max(64,min(140,h*.26)) |
| 移动端回弹 | 松手未达阈值 | 240ms（280ms 清 transition） | 回到 `transform:''` | `cubic-bezier(.32,.72,0,1)` |
| 按钮按压 | pointerdown | 按下 100–160ms / 松开 160ms | scale 1→.97→1（关闭 .94、清除 .9） | reduced-motion / `data-anim=off` 取消缩放 |
| 提示条/补全卡入场 | 出现 | 180ms / 200ms | `@starting-style` opacity + `translateY(-4/-6px)` | 只入场，不阻塞 |

## 实施边界与降级

- `index.html`：新增 `<style id="e137-mcp-style">`（位于 `<script id="e130-mcp-script">` 前）与 E130 脚本内 E137 增量；`window.__E130.version='E137'`；不改 DOM 结构骨架，不加外链、不引库。
- `prefers-reduced-motion: reduce`：transition none、卡片错峰 animation none、按压位移取消；关闭即时 hidden、拖动禁用。
- `:root[data-anim="off"]`：同上并让关闭/打开跳过定时器。
- `prefers-reduced-transparency: reduce`：跳转条与弹层背景去 `backdrop-filter`、改实色纸面；`prefers-contrast: more`：分区/卡片/检查面板/补全卡边框改 `--ink-2`。
- 仅 ≤640px 启用下拉手势；头部 `touch-action:none`，交互子元素（button/a/input/select/textarea）不触发拖拽。
- 后端（`server.js`）：新增 `GET /mcp-servers/export`、`DELETE /mcp-servers/:id/calls` 与 `q` 搜索字段扩展；不改前端动效契约。

## 验证

- `python3 tests/e137-mcp-ui-check.py` 14/14：CSS/脚本契约、首开状态类/错峰/重开取消定时器、焦点陷阱、表单草稿与 `scrollTop` 保持、提示词补全、嵌套 Schema 与大结果 `contentText` 全文（raw 截断）、清空调用、测试全部汇总、导出下载、重开重置、reduced-motion、390×844 几何/触控/无溢出/下拉 34px 回弹与 240px 关闭、0 console/page error。
- `python3 tests/e137-mcp-export-check.py` 5/5：扩展搜索字段、清空调用（清空/再次 0/404/401）、导出结构与鉴权、改名再导入完整还原与重复导入跳过。
- 回归：E131–E136 UI 版本断言接受 E137；全量 97 个测试脚本本机复跑通过（E88 打包后校验），含 MCP E130–E136 API/UI、安全自测、E60（landing 英文 meta description 修复后 10/10）、E96 与动效 E48/E124–E126；E83/E85/E86/E124–E126 的内联脚本数断言按现状更新为 53（E130 新增 `e130-mcp-script` 后遗留）。
- 截图：`.tasks/e137-mcp/mcp-e137-desktop-complete.png`、`mcp-e137-desktop-card.png`、`mcp-e137-desktop-nested.png`、`mcp-e137-mobile-complete.png`。
- 真机 120Hz 帧时序与触控手感未测（【不确定】），不宣称已验证。

## Review（review-animations）

| Before | After | Why |
|---|---|---|
| E134 `.e130-card{animation:e134CardIn .24s}`、`.e130-scrim{animation:e134ScrimIn .18s}`、`@keyframes e134SheetIn` | `animation:none` + `transition:transform … , opacity …`，`.is-open`/`.is-closing` 两个状态，`@starting-style` 用于提示条/补全卡 | keyframes 每次从 0 重播且不可反向；transition 可从当前值被新状态打断 |
| `close(){ S.open=false; modal.hidden=true; }` | 立即归还焦点 + 加 `is-closing`（scrim 穿透）+ 230ms 后 hidden；`open()` 清 `closeTimer` | 关闭不瞬灭、关闭中不挡后续点击、快速重开不被旧定时器抢关 |
| 移动弹层无关闭手势，只能点按钮/遮罩 | 头部 1:1 下拉（仅 transform 直写）、上拉 0.16 rubber-band、scrim 进度联动、速度 0.55 或距离阈值关闭、回弹 240ms | 底部弹层空间一致：从哪进就从哪出；release 阶段才用过渡，track 阶段无缓动 |
| 卡片同时出现；无状态侧标 | 首波 0–120ms 非均匀错峰 220ms `backwards`；左侧 3px 状态色条 | 群组入场视线有落点；状态指示不只靠颜色文字，且错峰不锁终态 |
| 按钮无按压；新层缺少减少透明/高对比/off 覆盖 | `.97/.94/.9` 按压；reduced-transparency/contrast/reduced-motion/data-anim=off 全覆盖 | 统一按压语言；系统设置下仍有可读性与降级 |
| 重渲染清空表单/滚动位置、打断错峰；复制 6000 字符截断 raw | 草稿 + `scrollTop` 保存恢复、`loadData` 未变跳过重渲染；截断前保存 `contentText` 全文 | 修掉用户可见的「输入丢失/闪回顶部/复制不全」，属于必须修的缺陷而非纯装饰 |
| 焦点可移出弹层，关闭的 `<details>` 内按钮被误算可见 | Tab/Shift+Tab 首尾循环 + `checkVisibility` 过滤 | 模态焦点约束正确；不把隐藏控件算进顺序 |

**Verdict: Approve** — 解决 E134 弹层 keyframes 不可打断与关闭瞬灭（HIGH）、补齐移动端下拉手势（HIGH），并修掉重渲染丢草稿/滚动位置与长结果复制截断等真实缺陷；新动效只使用 `transform`/`opacity`，无 `transition: all`、无 `scale(0)`、无 UI `ease-in`、无常驻 `will-change`；reduced-motion/data-anim=off/reduced-transparency/contrast 覆盖完整；E137 UI 14/14 与导出 5/5 通过。剩余差距：真机 120Hz 帧时序与触控手感未录屏，属【不确定】可选差距，不阻塞发版。
