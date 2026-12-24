# 003 · E126 可打断手势、性能与无障碍收口

- 范围：`/home/user/yunshu/index.html`、`/home/user/yunshu/landing.html`（不改后端、不改 DOM 结构、不加外链）
- 基线：`main 975faef`（E125 已发版，包 `0c2656b1`）
- 技能：`interrupt-ui`（呈现值、关闭中可抓/可穿透）、`gestures`（1:1 track、速度/距离释放、touch-action、rubber-band）、`animation-performance`（合成层属性、禁 `transition: all`、避免 UI 过渡期间布局）、`apple-design`（响应即时、空间一致、减少透明/增强对比）、`animate`（构建顺序/降级）；`animate-expo` 为 React Native/Expo 专用，本项目是原生单文件 Web，不套用 Reanimated/Gesture Handler。
- 既有契约：E48 抽屉阈值/速度测试、E62 快捷面板交互与 300ms hidden 断言、E124/E125 覆盖层、`prefers-reduced-motion`、`data-anim=off`、内联脚本数 52 均保持。

## 审计发现（按杠杆排序）

| # | 严重度 | 类别 | 位置 | 问题 | 修复摘要 |
|---|---|---|---|---|---|
| 1 | HIGH | 空间/呈现值 | `index.html:12801-12905`（E48） | 移动端抽屉 CSS 居中靠 `translate(-50%,0)`，但拖拽直接用 `translate3d(0,0,0)` 覆盖，`onDown` 时抽屉水平左移跳 195px；关闭目标也写 `translate3d(0,105%,0)`，收起时再跳一次 | `currentPos()` 用 `DOMMatrixReadOnly`/matrix 读取真实 presentation x/y；拖动/回弹/关闭全程保留 `baseX` 并写 `translate3d(baseX, y, 0)`；回弹阈值/速度判据沿用 E48 |
| 2 | HIGH | 可打断性 | `index.html:12830-12905`（E48） | 释放后的关闭 transition 用闭包计时器 + `transitionend` 收尾，且会继续执行 `closeDetail()`；关闭中再次抓住虽能启动 drag，但旧定时器未取消，随后仍把抽屉关掉/把 y 重置回 0 | 引入 `settle` 会话对象 + `cancelSettle()` / `startSettle(dur,target,transition,after)`；`onDown` 先读当前 y 再取消旧 settle，从 presentation 值继续拖；关闭目标用 `baseX + height*1.05px`；回弹清理 inline 后 CSS 目标与当前 `baseX,0` 一致，无清理瞬间跳动 |
| 3 | HIGH | 可打断性/穿透 | `index.html:17125-17145`、`17637-17682`（E62） | 快捷面板 `.e62-sheet` 用 keyframe `e62SheetIn` 入场；`closeSwipe()` 直接 `hidden=true`，无退场、无下拉手势；关闭中 scrim 仍拦截背景点击 | 覆盖层改 `animation:none` + CSS transition（260/180ms，`@starting-style` 入场）；`closeSwipe(fromDrag)` 立即置 `sheetOpen=false`、加 `.is-closing`（scrim `pointer-events:none`、sheet `pointer-events:auto` 可重抓），220ms 后 hidden 并清理 inline；`resumeSwipe()` 取消 timer/类/内联并恢复 `sheetOpen`；完成 300ms 断言兼容 |
| 4 | MEDIUM | 手势物理 | `index.html:27195-27350`（E126 IIFE） | 面板无下拉跟手、无速度/距离判定、无 scrim 联动；关闭中不能从当前值继续 | 1:1 `track` 直接写 `transform`（不经继承 CSS 变量、不读 offsetTop）；下拉进度派生 scrim opacity；上拉 negative rubber-band `-14px`（×.16）；速度窗口 90ms（`vy=.7*prev+.3*inst`）；关闭条件 `dy > max(64,min(140,h*.28))` 或 `vy>.55 && dy>22`；关闭时长按速度 140–200ms |
| 5 | MEDIUM | 性能 | `index.html:29197-29287`、`landing.html:738-760` | 快捷面板入场依赖 keyframes；可打断元素若用 keyframes 无法反向；避免 `transition: all` 与布局属性动画 | 仅动画 `transform/opacity`；拖动期 `.is-e126-dragging * { transition:none!important }`；无 `transition: all`；无 `will-change` 常驻；按钮缩放走合成层 `transform`+`scale` |
| 6 | MEDIUM | 无障碍/触感 | `index.html:29266-29287`、`landing.html:742-760` | 面板与官网缺少 reduced transparency / high contrast；面板按钮无按压反馈；reduced-motion/data-anim=off 未覆盖新面板 | 快捷面板按钮 `:active scale(.97)` 100ms/160ms；`prefers-reduced-transparency: reduce` 去 backdrop、scrim 实色；`prefers-contrast: more` 加强面板、header 底边、`.f-card:not(.ink)` 与 `.f-card.ink` 边框；reduced-motion 面板 160ms opacity-only；`data-anim=off` 即时 hidden；官网 header 去 backdrop、实色纸面 |

## 机会扫描（四类门控筛选）

| # | 位置 | 现状 | 目的 | 频次 | 采纳动作 |
|---|---|---|---|---|---|
| 1 | 移动详情抽屉 | 拖动水平跳动、关闭中不可接续 | 空间一致性 + 可打断 | 每次移动端看详情 | 保留 `baseX`、读取 presentation、cancel settle |
| 2 | 快捷面板 `.e62-sheet` | keyframe 入场、瞬灭、无手势 | 可打断 + 直接操作 | 移动端文件操作偶发 | transition + 下拉 1:1 + 速度/距离关闭 + closing 穿透 |
| 3 | 面板动作按钮 | 无按压态 | 即时反馈 | 偶发 | `scale(.97)`/100ms 按下、160ms 松开 |
| 4 | 官网 header/卡片 | 无减少透明/高对比 | 可读性 | 系统设置 | 两个独立媒体查询，ink 深色卡保留亮边 |

被拒绝（不新增）：列表滚动跟手光效、全局指针拖尾、每个按钮 hover 位移、tooltip 长尾 stagger、为拖拽加独立 rAF 循环（Pointer Events 已按帧派发，直接写 transform 更简单）。

## 交互状态机（快捷面板）

| 状态 | 进入条件 | 视觉/样式 | 可交互性 |
|---|---|---|---|
| Closed | 初始 / 退出结束 | `hidden`，inline 清空 | 无 |
| Open | `openSwipe(id)` / 松手未达阈值 | `transform:translate3d(0,0,0); opacity:1`，scrim opacity 1 | scrim 关闭点击、按钮可点、手柄可抓 |
| Dragging | 手柄/面板非按钮区域 pointerdown | `.is-e126-dragging`，`transition:none`，y=baseY+dy（上拉 rubber-band），scrim opacity=`1-y/h` | 指针捕获，document move/up |
| Settling(close) | 松手 `dy>threshold` 或快甩 | `.is-closing`，scrim `pointer-events:none`；sheet `pointer-events:auto`，140–200ms 下移淡出 | 可重新抓住 → Dragging（`resumeSwipe` 清 timer/类，从当前 y 继续） |
| Closed 清理 | 220ms timer 或 reduced-motion 立即 | `hidden=true`，移除 is-closing，清 scrim/sheet inline | 下一次 open 重新进入 |
| Settling(snapback) | 松手未达阈值 | 260ms `var(--ease-drawer)` 回 y=0，scrim 220ms 回 1；300ms 清 inline | 期间可重抓（onDown 清 snapTimer、读当前 y） |

## 可打断审计（interrupt-ui 格式）

| Where | Interrupted by | What happened | Fix |
|---|---|---|---|
| 移动详情抽屉关闭中（E48） | 再次 pointerdown 手柄/头部 | 旧 transition 继续到 105% 并执行 `closeDetail()`；新 drag 从 y=0 起 | `settle` 会话 + `cancelSettle`；从 `currentPos().y` 继续，`baseX` 恒定；`startSettle` 回调先比对 token |
| 抽屉拖动起始（E48） | 水平居中 `translate(-50%)` | 写 `translate3d(0,0,0)` 时抽屉左移 195px | 拖/关/回弹均写 `translate3d(baseXpx, ypx, 0)`；清理 inline 后 CSS 的 baseX 与当前值一致 |
| 快捷面板退场（E62） | 关闭中手指抓住 sheet / scrim 点击 | 旧实现 `hidden=true` 即时消失，无法接续；关闭中 scrim 挡住底层点击 | transition 驱动；closing scrim `pointer-events:none`、sheet `auto`；`resumeSwipe` 取消 timer 与 `is-closing`，从 computed y 继续 |
| 快捷面板入场（E62） | 快速连续开关 / 改为合上 | keyframes 从 0 重播，不能反向 | `animation:none`；transition + `@starting-style`；inline/类可被新状态覆盖 |
| 面板按钮按压缩放 | 按下后移出/松开 | 100ms 按下、160ms 还原；不在 disabled 生效 | `:active:not(:disabled)` + `scale`/transform 过渡 |
| 官网 header 材质 | 系统减少透明/高对比/reduced-motion | 玻璃材质与淡入过渡持续存在 | 覆盖层设置实色纸面、去 backdrop、加强边框、transition none |

未破坏列表：E48 原距离/速度阈值与关闭按钮、E48 测试 15/15；E62 原左滑开面板、动作按钮、300ms hidden 断言；E124/E125 动效层与降级；内联脚本数 52；零外链；无 `transition: all`。

## 性能审计（animation-performance 格式）

| Finding | Location | Cause | Before | After | Verified |
|---|---|---|---|---|---|
| F1 拖动跟随写合成属性 | `index.html:27195-27350` | 原无拖动；若按布局属性写 top/height 会触发布局 | 无手势 | `transform`/`opacity` 直接写，不读 `offsetTop`，不通过父级 CSS 变量驱动子元素 | E126-C `near(mid.y,40)` 与 scrim opacity 公式断言 |
| F2 可打断层不用 keyframes | `index.html:29197-29218` | keyframes 无法从当前值反向；E62 原 `e62SheetIn` | `animation:e62SheetIn` | `animation:none!important` + transition；拖动期 `transition:none!important` | E126-C `animationName === none`；静态契约 |
| F3 禁 `transition: all` | `index.html` / `landing.html` E126 块 | 全属性过渡会触发颜色/布局无谓计算 | — | E126 新增层无 `transition: all`，逐属性列出 transform/opacity/background-color/border-color/color/scale | E126-A 静态断言 |
| F4 无布局抖动的实时反馈 | `index.html:12801-12905`、`27260-27315` | 原关闭清理清空 inline 会瞬跳 | 清理时可能从 inline 跳回 CSS 目标 | 目标与 CSS 基态一致；`void offsetHeight` 仅作为启动 transition 的必要 flush，不在 move 中读取 | E126-B 回弹/拉回后 `left≈0`、`top≈g0.top`；E126-C snapback y≈0 |
| F5 will-change 纪律 | E126 层 | 常驻 will-change 会占显存 | 无新增 | 不设常驻 will-change；transform/opacity 自身即可提升 | 静态契约未新增 |
| F6 真机采样 | — | headless Chromium 无 GPU/触控采样 | — | 以代码/计算样式/合成层属性 + 本地无头时序验证 | 仅本地 evidence；中端手机 120Hz 录屏/触控手感属【不确定】静默差距，不宣称已验证 |

## 编排/时长

| 元素 | 起始 | 时长 | 运动 | 说明 |
|---|---|---|---|---|
| 面板入场 scrim | 0ms | 180ms | opacity 0→1 | `@starting-style` |
| 面板入场 sheet | 0ms | 260ms | translateY 28px→0 + opacity 0→1 | `var(--ease-drawer)` |
| 面板拖动 | pointermove | 实时 | y=baseY+dy，scrim opacity 同步 | 1:1，no transition |
| 面板关闭 | 松手 | 140–200ms（按速度） | translateY → 100%（从当前 y）+ opacity→0，scrim opacity→0 | scrim 先淡出并 pointer-events none |
| 面板回弹 | 松手未达阈值 | 260ms | y→0 + scrim→1 | 300ms 清理 inline |
| 抽屉关闭 | 松手达阈 | 140–220ms（按速度） | y → height*1.05px，baseX 恒定 | 结束后 `closeDetail()` |
| 抽屉回弹 | 松手未达阈 | 360ms `--ease-drawer` | y→0，baseX 恒定 | 清理后 CSS 与当前一致 |
| 面板按钮按压 | pointerdown | 100ms 按下 / 160ms 松开 | scale 1→.97→1 | reduced-motion/off 取消 scale |
| 官网 reduced-motion header | — | transition none | 无 | 高对比加强边框；减少透明去 backdrop |

## 实施边界与降级

- `index.html`：新增 `<style id="e126-motion-style">`（`ys-i18n-engine` 前）与 E126 IIFE（追加在 `e83-ui-script` 内 E125 IIFE 后）；E48/E62 为定点修补；内联脚本数保持 52。
- `landing.html`：`</head>` 前新增 `<style id="e126-landing-style">`。
- reduced-motion：E48 继续禁用拖拽（motionOff），E62 面板只保留 160ms 线性 opacity，关闭即时 `hidden`；`data-anim=off` 面板 transition 0s、transform none、即时 hidden；官网 header 过渡 none。
- 不改后端；不改 DOM 结构；不加外链、不引库。

## 验证

- `python3 tests/e126-interruptible-motion-check.py` 连续 3 次 5/5：A 静态契约；B 移动抽屉 1:1 跟手/水平居中/关闭中重抓不跳 0 且旧 settle 取消/拉回；C 快捷面板 transition 驱动/1:1+scrim 联动/按钮 .97/关闭中重抓/正常关闭 220ms 清理；D reduced-motion/data-anim=off 与官网 reduced transparency + contrast + reduced-motion（CDP 媒体特性模拟）；E 零 console error/pageerror/外部请求。
- 截图：`.tasks/e126-interruptible-gesture-polish/{drawer-regrab,sheet-drag,sheet-closing,landing-contrast}.png`。
- 回归：E48 15/15、E125 4/4、E124 4/4（发版前另有全量测试与 CI）。
- Feel-check：抽屉中段改抓确认从当前 y 继续且不横向抖动；面板慢拖 40px 回弹、快甩 54px 速度关闭、关闭 25ms 内重抓继续、向上拉回保持打开；reduced-motion 下拖拽不产生位移。真机触感/帧时序未测（【不确定】）。

## Review（review-animations）

| Before | After | Why |
|---|---|---|
| E48 `drawer.style.transform='translate3d(0,0,0)'` 覆盖 `translate(-50%)` | `baseX=currentPos().x=-195`，拖/关/回弹全程 `translate3d(baseXpx, y, 0)` | 保留空间基准，消除拖动和收起时 195px 水平跳动 |
| E48 分散 `finish` 闭包/timer/listener，关闭中重抓后旧 timer 仍关抽屉 | `settle` 会话对象 + `cancelSettle`/`startSettle`；onDown 取消 settle 并从当前 y 继续 | 真可打断：关闭中抓住后旧收尾失效，状态不从 0 重启 |
| E62 `.e62-sheet` `animation:e62SheetIn` 入场，`closeSwipe()` 直接 `hidden=true` | `animation:none` + transition 260/180ms + `@starting-style`；`is-closing` 退场；220ms 后 hidden | 可反向、可重抓；退场不是瞬灭；scrim 关闭中穿透 |
| E62 无下拉手势 | 1:1 pointer 拖动 + scrim 进度联动 + 上拉 rubber-band + 速度/距离关闭 | 直接操作符合手势直觉；阈值按面板高度 28% 钳制 64–140px，速度窗口 90ms |
| `.e62-sheet-acts button` 无按压 | `:active scale(.97)` 100ms 按下/160ms 松开 | 即时 pointer-down 反馈，符合统一按压系统 |
| 无 reduced-transparency/high-contrast 覆盖 | 面板/官网 header 实色去 backdrop；边框加强；ink 深卡保留亮边 | Apple 三个无障碍信号独立处理，深色卡不误伤 |
| 仅 reduced-motion 关手势 | E62 改 160ms opacity-only + 即时 hidden；E48 motionOff 禁用；`data-anim=off` 0s/无位移 | 降级不丢状态与可读性，避免不可预期位移 |
| 新增层可能带入 `transition: all`/常驻 will-change | 仅 transform/opacity/颜色等逐属性；无 will-change | 合成层友好，避免布局/显存成本 |

**Verdict: Approve** — 解决 2 个 HIGH 级真实交互 bug（抽屉水平跳动、关闭中重抓后旧 timer 抢关）与 1 个 HIGH 级可打断缺口（快捷面板 keyframe/瞬灭）；手势按 1:1、速度/距离、rubber-band、touch-action 建模；关闭中 scrim 穿透且 sheet 可重抓；无 `transition: all`、无 `scale(0)`、无 UI `ease-in`；reduced-motion/data-anim=off/无障碍覆盖；E126 5/5 连续稳定，E48/E124/E125 回归全绿。剩余差距：真机 120Hz 帧时序与触感未录屏，属【不确定】可选差距，不阻塞发版。