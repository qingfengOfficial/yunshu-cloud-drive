# 云枢 UI 动效审计（E124，2026-12-23）

范围：`/home/user/yunshu/index.html`（主应用）与 `/home/user/yunshu/landing.html`（官网）。  
基线：`main e138c1c`（E123）；技能：`ask-emil` → `improve-animations` + `find-animation-opportunities` + `choreograph` + `review-animations`。  
栈：原生 HTML/CSS/JS、CSS keyframes/transitions、View Transitions API、Pointer Events；无第三方动效库。  
产品性格：纸本档案（Paper Ledger）——克制、清晰、有触感，不要弹跳玩具感。  
已有令牌：`--ease: cubic-bezier(.22,1,.36,1)`、`--ease-io: cubic-bezier(.65,0,.35,1)`、`--ease-drawer: cubic-bezier(.32,.72,0,1)`、`--dur-press:130ms`、`--dur-fast:180ms`、`--dur-enter:260ms`、`--dur-sheet:360ms`。

## 已核查且无需重做

- 未发现 `transition: all`、`scale(0)`、`ease-in` 入场；无 `transition: all` 性能问题。
- E55 指令面板（键盘高频）已有快速过渡且无 stagger；E56 主题切换用 View Transitions 圆形揭示；E83 弹窗/回收站/导航微交互已有 `prefers-reduced-motion` 与 `data-anim=off` 降级；E48 移动端抽屉已有速度判定与跟手拖拽；E68 官网首屏有分层入场、指针倾斜与滚动视差。
- E83/E57 的缓动与时长已被既有测试锁定，E124 不修改其动画名与降级契约。

## 发现（按杠杆排序）

| # | 严重度 | 类别 | 位置 | 问题 | 修复摘要 |
|---|---|---|---|---|---|
| 1 | MEDIUM | 编排/时长 | `index.html:444`、`index.html:534` | `.row`/`.tile` 入场固定 `500ms`，所有项同时出现，无错峰；首次/降级路径显得整块弹入，超出 UI 300ms 预算 | 入场降至 `240ms var(--ease)`，首批最多 8 项用非均匀 0/30/55/75/90/105/120/130ms 错峰，交互不阻塞；保留 `rowIn` 名称与 `no-anim`/reduced-motion 约束 |
| 2 | MEDIUM | 无障碍/移动端 | `index.html:536`、`547`、`1675`、`1989`；`landing.html:492-501` | hover 位移未按指针能力门控（`.tile:hover`、`.tile:hover .thumb-img`、`.btn:hover`、`.f-card:hover`、`.closing-card:hover`、`.btn-primary:hover::after` 等），触屏点按后粘滞抬升/发光 | 仅在 `(hover:hover) and (pointer:fine)` 播放 hover 位移/扫光，粗指针媒体查询下明确归零；颜色/边框反馈保留 |
| 3 | MEDIUM | 物理/原点 | `index.html:2106-2140` | 最近搜索 `.search-pop` 直接显示，无入场动效与来源暗示 | 加 `e124PopIn`：`scale(.96)` + `translateY(-4px)` + `opacity:0` → 终态，`180ms var(--ease)`，`transform-origin: top right`，仅非 hidden 时播放 |
| 4 | MEDIUM | 物理/原点 | `index.html:1033-1044` | `.ctx` 固定 `transform-origin: top left`；贴边防出屏翻转后并非从点击点/触发按钮长出 | `showCtx`/`showAreaCtx` 包装后按钳制后的 `left/top` 计算点击点相对菜单坐标，写入 `--e124-ctx-x/y`，`transform-origin` 跟随 |
| 5 | MEDIUM | 物理/一致性 | `index.html:667-681`、`index.html:1332-1340` | 桌面详情抽屉 `420ms var(--ease)` 与移动端 `--ease-drawer` 不一致；移动侧栏遮罩随 `body.nav-open` 瞬现瞬灭，抽屉无统一收放节奏 | 桌面抽屉改 `transform var(--dur-sheet) var(--ease-drawer)`、`opacity 200ms var(--ease)`；≤940px 侧栏用同一抽屉曲线，遮罩常驻但 `opacity/pointer-events` 过渡 `200ms` |
| 6 | LOW | 触感/按压 | `index.html:315-321`、`index.html:1989-1993`；`index.html:393-400`；`landing.html:98-105` | `.btn` 按压只有 `scale(.99)`，偏弱；`.pill/.chip/.avatar/.crumbs button/.ctx button` 等缺统一按压；官网按钮同样 | 统一按压 `scale:.97`，按下 `100ms` / 松开 `160ms` 的不对称系统响应；`transform` 原有语义保留（不覆盖布局变换），粗指针不产生几何位移 |
| 7 | LOW | 方向/空间 | `index.html:1884-1889` | 原生 View Transition 目录切换只做同方向纵向翻页，进入子目录与返回上级无方向区分 | 捕获双击文件夹/面包屑点击设置 `html.e124-nav-fwd/back`；新视图从右/左 `14px` 进入、旧视图向左/右 `8px` 退出（旧 `140ms` 新 `240ms var(--ease)`）；1600ms 自动清类；无 View Transitions 时不影响原行为 |
| 8 | LOW | 群组/触感 | `landing.html:258-265`、`landing.html:419-432`、`landing.html:492-501`、`landing.html:608-630` | 官网按钮/标签页/FAQ 缺按压态；hover 位移未门控 | 增加 `scale:.97` 按压与 `scale` 过渡；粗指针关闭 hover 位移/图标转动/扫光；保留既有 `e57*`/`e68*` 动效名 |

## 发现的机会（find-animation-opportunities，四门筛选后仅保留 4 条）

1. **最近搜索浮层**：频次偶发；目的=空间一致性；`180ms` 在预算内；帮助理解“从搜索框下方出现”。→ 采纳（#3）。
2. **文件夹进入/返回方向**：频次中高但仅导航时播放、极轻；目的=空间一致性；`240ms` 内；降低目录切换的跳变感。→ 采纳（#7）。
3. **首批列表/网格错峰**：仅首屏/无原生过渡时；目的=防突兀；总计 ≤ 400ms；不阻挡交互。→ 采纳（#1）。
4. **右键菜单从触发点展开**：偶发；目的=空间一致性；`160ms`；防贴边后方向错乱。→ 采纳（#4）。

被拒绝（不得增加）：指令面板开合/列表 stagger（键盘 100+/日）、搜索输入与勾选重绘动画（高频）、主应用鼠标追踪光效（信息密集界面装饰干扰）、附件行删除退出动画（现有即时移除避免错位且降低复杂度）。

## 执行计划

见 [001-motion-choreography-and-tactility.md](001-motion-choreography-and-tactility.md)。所有改动集中于新增 E124 样式/脚本层，不触碰后端与既有 E48/E55/E56/E57/E68/E83 的契约。

**状态（2026-12-23）**：8 项发现全部落地并在 `001` 文末附 `review-animations` Before/After 审查表与 Verdict（Approve）；实现中额外发现并修复官网 `.js .reveal.is-in` 压掉 `.f-card:hover` 的既有问题。

## 计划索引

| # | 标题 | 严重度 | 状态 | 说明 |
|---|---|---|---|---|
| 001 | 动效编排与触感（E124） | MEDIUM/LOW | DONE | 列表 240ms 错峰、搜索/右键原点、抽屉曲线、按压与官网指针门控 |
| 002 | 状态连续性与可中断反馈（E125） | HIGH/MEDIUM | DONE | Toast 过渡化、修正 E124 rowIn backwards、视图方向 VT、侧栏标记连续性、触屏按压、官网工作流/FAQ 收紧 |
| 003 | 可打断手势与性能/无障碍收口（E126） | HIGH/MEDIUM | DONE | 移动抽屉保留 baseX + 关闭中重抓、快捷面板过渡化/1:1 下拉/速度关闭/scrim 穿透、reduced transparency/contrast、性能审计 |
| 004 | MCP 面板可打断弹层、错峰入场与移动端下拉手势（E137） | HIGH/MEDIUM/LOW | DONE | 弹层 keyframes→可打断 transition、卡片 0–120ms 错峰、状态色条、0.97 按压、移动弹层头部 1:1 下拉/速度距离关闭/scrim 联动/回弹、焦点陷阱与无障碍降级 |

### E125（2026-12-24，基线 5e444bd）

见 [002-state-continuity-and-interruptible-feedback.md](002-state-continuity-and-interruptible-feedback.md)：把 Toast 从 keyframes 改为可中断 CSS transition（`@starting-style` + 同侧更短退出）；修正 E124 `rowIn` 的 forwards 终态锁死 `.tile:hover`/`:active` 的问题；顶层视图切换按侧栏顺序补 130/220ms 方向过渡并清理残留 E124 方向类；侧栏激活标记连续过渡；粗指针卡片/行按压反馈；官网工作流切换收紧到 140ms 容器淡入 + 240ms/0–78ms 子项错峰，FAQ 240ms/40ms + 300ms 高度。`review-animations` Verdict: Approve。
### E126（2026-12-24，基线 975faef）

见 [003-interruptible-gestures-and-performance.md](003-interruptible-gestures-and-performance.md)：按 `interrupt-ui` / `gestures` / `animation-performance` / `apple-design` / `animate` 修补 E48 移动详情抽屉丢失水平居中基准（拖动/收起 195px 跳动）与关闭中重抓不取消旧 settle 定时器的问题；E62 快捷面板从 keyframe 改为可打断 transition，加入 1:1 下拉跟手、scrim 进度联动、速度/距离关闭、关闭中 scrim 穿透与重新抓住、按钮 `.97` 按压；补齐 `prefers-reduced-transparency`、`prefers-contrast: more`、`data-anim=off` 覆盖。`animate-expo` 为 RN 专用未套用。`review-animations` Verdict: Approve。

### E137（2026-12-26，基线 2737799）

见 [004-mcp-panel-motion-and-gestures.md](004-mcp-panel-motion-and-gestures.md)：按 `interrupt-ui` / `gestures` / `animation-performance` / `review-animations` / `choreograph` / `apple-design` 把 E134 MCP 接入弹层从 keyframes 改为可打断 CSS transition（关闭中穿透、重开清旧定时器、焦点立即归还），服务器卡片 0–120ms 错峰 + 左侧状态色条，按钮 0.97 按压，移动底部弹层头部 1:1 下拉（上拉阻尼、scrim 联动、速度/距离关闭、回弹），Tab 焦点陷阱与 reduced-transparency/contrast/reduced-motion/data-anim=off 降级；`review-animations` Verdict: Approve。
