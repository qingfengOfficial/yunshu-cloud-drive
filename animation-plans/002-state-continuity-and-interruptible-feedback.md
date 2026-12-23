# 002 · E125 状态连续性与可中断反馈

- 范围：`/home/user/yunshu/index.html`、`/home/user/yunshu/landing.html`
- 基线：`main 5e444bd`（E124 已发版）
- 性格与令牌：纸本档案——克制、清晰、有触感。沿用 `--ease: cubic-bezier(.22,1,.36,1)`、`--dur-press:130ms`、`--dur-fast:180ms`、`--dur-enter:260ms`、`--dur-sheet:360ms`；不新增动效库、不引入外链。
- 既有契约：保留 E48/E55/E56/E57/E68/E83 动画名与 `prefers-reduced-motion` / `data-anim=off` 降级行为。

## 审计发现（按杠杆排序）

| # | 严重度 | 类别 | 位置 | 问题 | 修复摘要 |
|---|---|---|---|---|---|
| 1 | HIGH | 可中断性 | `index.html:1276-1302` | `.toast` 用 `toastIn`/`toastOut` keyframes；连发或中途撤销量化会从头重启，且退出换了一套关键帧 | 改为 CSS `transition` + `@starting-style`；200ms/220ms 入场，`is-out` 160ms 同侧缩短退出；`animation: none !important`；reduced-motion 改为 160ms opacity-only |
| 2 | HIGH | 物理/回归 | `index.html:28753-28760`（E124） | E124 的 `rowIn` 使用 `animation-fill-mode: both` 且持续命中 `#list:not(.no-anim) .tile`，动画结束后仍以 forwards 终态 `transform:none` 压住 `.tile:hover` 抬升与 `:active` 按压 | E125 将四条列表入场规则改为 `animation-fill-mode: backwards`：延迟期保持起始态，结束后释放 `transform`；新增桌面网格 hover 回归断言 |
| 3 | MEDIUM | 空间/时长 | `index.html:1888-1889`、`index.html:5053` | 顶层侧栏视图切换（文件/最近/收藏…）沿用 E6 的 160ms/320ms 通用过渡，超过 UI 300ms 预算且无方向；若刚做完目录跳转，残留 `e124-nav-*` 还会误用水平方向 | 包装 `goView`：按侧栏 DOM 顺序加 `e125-view-down/up`，旧视图 130ms 退出、新视图 220ms 进入；清除 `e124-nav-*`；通用回退 `e125VtIn/Out` 130/220ms；1100ms 清类 |
| 4 | MEDIUM | 状态指示 | `index.html:232-236` | 侧栏激活标记 `.nav-item.is-active::before` 只在激活时存在，切换视图时瞬现瞬灭 | 基类常驻 `::before`（`opacity:0; scaleY(.35)`），激活态 `opacity:1; scaleY(1)`；`transform 180ms` / `opacity 160ms var(--ease)` 过渡 |
| 5 | MEDIUM | 触屏反馈 | `index.html:536-547`、`.row` | 粗指针下网格卡片只有 hover 归零，无按压反馈；行按下无背景变化 | 粗指针：`#list .tile:active{ transform:scale(.985); transition-duration:100ms }`，行按下 `background:var(--paper-3)`（140ms 背景过渡）；卡片 hover 位移仍归零 |
| 6 | MEDIUM | 编排/时长 | `landing.html:482-488`、`landing.html:496-503` | 工作流标签切换同时有父面板 0.4s/0.5s 位移 + 子项 0.58s、最多 0.35s 延迟（总时长约 0.93s）；FAQ 答案 0.42s + 0.1s 延迟，节奏偏慢 | 面板只保留 140ms opacity（移除父级位移），子项保持 `e57ItemIn` 名改为 240ms + 0/20/40/55/68/78ms 错峰；进度条 620ms/60ms；FAQ `e57FaqIn` 240ms/40ms、高度 300ms；补 FAQ 问题色变与加号按压 0.92 |

## 机会扫描（四门筛选）

| # | 位置 | 现状 | 目的 | 频次 | 采纳动作 |
|---|---|---|---|---|---|
| 1 | `.toast` | keyframes 入场/退出 | 可中断反馈、防突兀 | 偶发 | 过渡化 + `@starting-style` |
| 2 | 侧栏 `.nav-item` | 激活条瞬变 | 状态指示 | 每日数次 | 标记 scaleY/opacity 过渡 |
| 3 | 粗指针 `.tile` / `.row` | 按压无反馈 | 反馈 | 每日多次但仅按下瞬间 | 0.985 按压 + 行背景色 |
| 4 | 官网 FAQ 加号 | 无按压 | 反馈 | 偶发 | 加号 0.92 按压，100ms 按下 / 160ms 松开 |

被拒绝（不新增）：指令面板/全局快捷键动效（键盘 100+/日）；搜索输入与列表筛选重绘（高频）；主应用鼠标追踪光效（信息密集区装饰干扰）；附件行删除退出动画（E124 已拒绝，避免布局错位）；右键菜单/搜索浮层加退出动画（取决于 `hidden` 切换与失焦时序，收益有限、回归面大）。

## 编排时间线

| 元素 | 角色 | 起始 | 时长 | 运动 | 关系 |
|---|---|---|---|---|---|
| Toast 容器 | Lead | 0ms | 220ms | opacity 0→1 + translateY(12px→0) + scale(.97→1) | 单容器一次入场 |
| Toast 退出 | Lead | 触发时 | 160ms | opacity→0 + translateY(8px) + scale(.98) | 同侧、更短、可中断重定向 |
| 侧栏旧激活标记 | Decoration | 0ms | 160–180ms | opacity→0 + scaleY→.35 | 与新标记同时（Together） |
| 侧栏新激活标记 | Lead | 0ms | 180ms | opacity→1 + scaleY→1 | 与新标记同时 |
| 视图切换旧列表 | Support | 0ms | 130ms | opacity→0 + 方向 y ±8px | 旧退新进重叠 |
| 视图切换新列表 | Lead | 0ms | 220ms | opacity 0→1 + 方向 y ±12px | 旧退新进重叠 |
| 工作流面板 | Decoration | 0ms | 140ms | 仅 opacity（不再整体位移） | 容器淡入，子项同起 |
| 工作流子项 1–6 | Support | 0–78ms | 240ms | opacity 0→1 + y 6px→0 | 非均匀重叠 |
| FAQ 答案 | Support | 40ms | 240ms | opacity 0→1 + y 4px→0 | 与高度 300ms 同起 |

## 实施边界

- 主应用：新增 `<style id="e125-motion-style">` 于 `index.html`（`<script id="ys-i18n-engine">` 前），新增 E125 IIFE 追加在 E124 IIFE 之后（同一 `e83-ui-script` 内，内联脚本数保持 52）。
- 官网：新增 `<style id="e125-landing-style">` 于 `</head>` 前。
- 不改 DOM、不加外部资源、不改后端；不改 E124 原样式/脚本，仅通过后置覆盖层修正 `rowIn` 填充并包裹 `goView`。
- 降级：`prefers-reduced-motion` 下 Toast 仅保留 160ms opacity，标记/视图 VT/官网位移关闭；`data-anim=off` 同样关闭位移与 VT，控件可点、内容可见。

## 验证

- `python3 tests/e125-motion-continuity-check.py` 连续 3 次 4/4：静态契约；桌面 Toast/标记/视图方向/通用过渡/网格 hover 恢复；触屏/降级；官网工作流/FAQ/降级。
- 回归：`tests/e124-motion-polish-check.py` 4/4、`tests/e57-landing-motion-check.py` 6/6、`tests/e55-polish-check.py` 10/10、`tests/e68-polish-check.py` 4/4、`tests/e48-motion-check.py`、`tests/e83-ui-motion-check.py` 4/4。
- Feel-check：Toast 在 0.5× 速度下确认退出不反向跳；侧栏快速连点确认旧标记不残影；官网工作流切换确认只剩子项上浮、无父级二次位移。真机 120Hz 采样仍属可选差距（【不确定】当前仅无头 Chromium 截图与计算样式断言）。

## Review（review-animations）

| Before | After | Why |
|---|---|---|
| `.toast { animation: toastIn .32s both }` / `.is-out { animation: toastOut .28s }` | `.toast { transition: opacity 200ms var(--ease), transform 220ms var(--ease); animation: none }` + `@starting-style` + `.is-out { transition-duration: 160ms }` | Toast 属偶发但可连发/中断元素；过渡可从当前值重定向，避免 keyframes 从零重启（STANDARDS「Interruptibility」） |
| E124 `rowIn` `animation-fill-mode: both` | 四条入场规则改 `backwards` | forwards 终态 `transform:none` 会持续压过 `.tile:hover` 与 `:active`；backwards 保留延迟期首帧、结束后释放 transform |
| E6 `::view-transition-new(ledger-list){ animation: vtIn .32s }` | `e125VtIn 220ms var(--ease)`，方向类 `e125VtInDown/Up` 220ms、旧 130ms | UI 过渡需 <300ms；方向随侧栏上下顺序，退出更短且同向（STANDARDS「Duration / Asymmetric timing」） |
| `.nav-item.is-active::before` 仅激活态存在 | 常驻 `::before` + `scaleY(.35)→1` 180ms / `opacity 160ms` | 切换时连续过渡，替代瞬现瞬灭（状态指示） |
| 粗指针 `.tile` 无按压 | `#list .tile:active { transform: scale(.985); transition-duration: 100ms }`；行 `:active` 背景 `--paper-3` | 0.95–0.98 按压 + 100ms 系统响应；触屏不需要位移动画即可获得反馈 |
| `.flow-panel` 父级 0.4s/0.5s 位移 + 子项 0.58s/0.35s 延迟 | 父级 140ms opacity-only；子项 240ms + 0–78ms 非均匀错峰 | 去掉父级位移，总时长从 ~930ms 收紧到 ~318ms；保留 `e57ItemIn` 名与递增延迟测试契约（STANDARDS「Stagger」30–80ms 区间内） |
| FAQ `e57FaqIn .42s .1s`、高度 `.36s` | `e57FaqIn 240ms 40ms`、高度 `300ms`；问题色变 180ms；加号按压 `.92`/100ms | 偶发控件保持一致节奏；内容淡入与高度展开重叠，不排队 |
| 各层无统一 E125 降级 | reduced-motion：Toast 160ms opacity-only、其余无位移；data-anim=off：VT/位移/过渡全关 | 无障碍保留理解性淡入、移除位移；显式关闭模式不播放动效 |

**Verdict: Approve** — 无 `transition: all`、`scale(0)`、UI `ease-in`；所有新增长度均在预算内（Toast 例外按标准允许 200–220ms）；可中断性、同侧更短退出、指针门控、reduced-motion 与 `data-anim=off` 均覆盖；新增测试连续 3 次 4/4 且既有 E48/E55/E57/E68/E83/E124 回归全绿。剩余差距仅为真机高帧率采样未做（【不确定】，不阻塞本次放行）。