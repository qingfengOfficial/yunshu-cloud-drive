# 001 — 统一主应用与官网的动效编排、原点与触感

- **Status**: DONE
- **Commit**: `e138c1c`
- **Severity**: MEDIUM
- **Category**: Cohesion / Choreography / Physicality / Accessibility
- **Estimated scope**: 2 files (`index.html`, `landing.html`), 1 new test, docs

## Problem

1. `index.html:444` 与 `:534`：`.row` / `.tile` 均使用 `animation:rowIn .5s var(--ease) both;`，全部项同帧进入，超出 300ms UI 预算且无群组错峰。
2. `index.html:536`、`:547`、`:1675`、`:1989` 与 `landing.html:492-501`：hover 位移/扫光未按指针能力门控，触屏点按后会粘滞。
   ```css
   /* index.html:536 — current */
   .tile:hover{ transform:translateY(-3px); border-color:var(--rule-2); box-shadow:var(--shadow-md); }
   /* index.html:1989 — current */
   .btn:hover{ transform:translateY(-1px); }
   ```
3. `index.html:2106` 的 `.search-pop` 无任何进入动效，直接弹出。
4. `index.html:1033-1044` 的 `.ctx` 永远 `transform-origin:top left`，菜单贴边防出屏后原点与触发点脱节。
5. `index.html:667-681` 桌面抽屉 `transition:transform .42s var(--ease), opacity .3s var(--ease), visibility 0s linear .42s;`；移动端 `index.html:1332-1340` 侧栏遮罩瞬现瞬灭。
6. `index.html:315-321` 的 `.btn` 按压 `scale(.99)` 偏弱；`.pill`、`.chip`、`.avatar`、`.crumbs button`、`.ctx button` 无按压。
7. `index.html:1884-1889` 目录 View Transition 同向纵向滑入，未区分进入/返回。
8. `landing.html:98-105` 按钮无独立按压过渡，hover 位移未门控。

## Target

- 主应用新增 `<style id="e124-motion-style">`（插在 `<script id="ys-i18n-engine">` 前）；E124 脚本 IIFE 追加到既有 `e83-ui-script` 末尾（不新增 `<script>` 标签，保持 E83 锁定的 inline script 数 52）。官网新增 `<style id="e124-landing-style">` 插在 `</head>` 前。零外部资源。
- 列表/网格：`rowIn` 名称保留，时长 `240ms`；首屏 1500ms 窗口内的首波由 JS 给条目加 `e124-item-enter` 并直接覆写模板 inline `animation-delay`，前 8 项延迟 `0/30/55/75/90/105/120/130ms`（同时写 `--e124-d`），其余 130ms；无类后沿用模板原 26ms 递增延迟；沿用 `#list.no-anim` 与 reduced-motion/data-anim=off 禁用。
- 搜索浮层：`e124PopIn`：`opacity:0; transform:translateY(-4px) scale(.96)` → `none`，`180ms var(--ease) both`，原点 `top right`。
- 右键菜单：`transform-origin: var(--e124-ctx-x, 0px) var(--e124-ctx-y, 0px)`；JS 按钳制后坐标计算触发点在菜单内的位置并写入变量。
- 抽屉/侧栏：桌面抽屉 `transform var(--dur-sheet) var(--ease-drawer)`，`opacity 200ms var(--ease)`；≤940px 侧栏同为 `--dur-sheet --ease-drawer`；遮罩常驻、`opacity 200ms var(--ease)`、关闭时 `pointer-events:none`。
- 按压：`.btn`、`.pill`、`.chip`、`.avatar`、`.crumbs button`、`.ctx button`、`.seg button`、`.mini-btn`、`.icon-btn`、`.search-pop .sp-item`、`.e55-cmd-row` 等 `:active { scale:.97 }`，过渡 `scale 100ms var(--ease)` 按下、`160ms var(--ease)` 松开；不覆盖既有 `transform` 定位。官网 `.btn`、`.lang-toggle`、`.flow-tab` 同规则。
- 方向：`html.e124-nav-fwd` / `html.e124-nav-back` 控制 `::view-transition-old/new(ledger-list)`：进入子目录新视图从 `+14px` 进、旧视图 `-8px` 出；返回反向。旧 `140ms`、新 `240ms var(--ease)`。捕获双击 `.row.is-folder`/`.tile.k-folder` 置 `fwd`，点击 `.crumbs button[data-go]` 置 `back`；1600ms 自动清除（覆盖异步列表加载完成的等待窗口）；reduced-motion/data-anim=off 时不加类并禁用伪元素动画。
- hover 门控：保留粗指针下的颜色/边框反馈；在 `@media (hover:none), (pointer:coarse)` 将 `.btn:hover`、`.tile:hover`、`.tile:hover .thumb .ficon`、`.tile:hover .thumb-img`、`.brand:hover .seal`、`.pv-play:hover`、`landing .f-card:hover`、`.closing-card:hover`、`.f-card:hover .f-ico`、`.btn-primary::after` 的位移/旋转/扫光归零或隐藏。官网另补细指针 `@media (hover:hover) and (pointer:fine)` 下 `.js .f-card.reveal.is-in:hover{ transform:translateY(-3px) }`，修复 reveal 高优先级 `transform:none` 压掉卡片 hover 抬升。
- 所有新增动效在 `@media (prefers-reduced-motion:reduce)` 与 `:root[data-anim="off"]` 下禁用动画/位移；按压 scale 归 1。

## Repo conventions to follow

- 复用既有令牌：`--ease: cubic-bezier(.22,1,.36,1)`、`--ease-drawer: cubic-bezier(.32,.72,0,1)`、`--dur-press:130ms`、`--dur-fast:180ms`、`--dur-enter:260ms`、`--dur-sheet:360ms`（`index.html:12625-12632`）。
- 新层用独立 `<style id="e124-...">` / `<script>` 注入，不修改既有模块脚本；参照 `e83-ui-style` / `e83-ui-script`。
- 既有降级块参照 `index.html:26603-26661`。
- 浏览器验收用 `tests/e83-ui-motion-check.py` 的隔离 Server + Playwright 模式。

## Steps

1. 备份 `index.html`、`landing.html` 到 `/home/user/e124-backups/`。
2. 在 `index.html` 的 `ys-i18n-engine` 前注入 E124 样式，并把 E124 脚本 IIFE 追加到 `e83-ui-script` 末尾（见 Target；脚本不依赖外部库，仅原生 DOM）。
3. 在 `landing.html` 的 `</head>` 前注入 E124 官网样式（按压、粗指针 hover 归零、reduced-motion / data-anim=off 降级）。
4. 新增 `tests/e124-motion-polish-check.py`：静态断言 E124 块存在/无外链/inline 编译通过；桌面验证搜索浮层动画名与原点、右键菜单原点跟随点击点、抽屉过渡、按钮按压 `scale=.97`、列表 240ms 与延迟、方向 class 与 View Transition 切换；移动触屏上下文验证 hover 无位移、侧栏遮罩过渡、reduced-motion 与 `data-anim=off` 不播放位移并保留可用性；截图桌面/手机（含搜索浮层、右键菜单、文件夹进入状态）。
5. 运行新测试连续 3 次通过，跑 E48/E83/E57/E68 相关回归与全量脚本；记录 `review-animations` Before/After 与 Verdict。
6. 更新 `.tasks/e124-motion-polish`、README/CHANGELOG/发布说明、构建发布包并走 E123 相同发版/CI/重启/探针流程；写经验文档与索引校验。

## Implementation notes

- 最终关键位置：`index.html:28661`（`<style id="e124-motion-style">`）、`index.html:26908`（E124 脚本 IIFE，位于 `e83-ui-script` 内）、`landing.html:629`（`<style id="e124-landing-style">`）。
- 实测发现模板 `rowHTML` 自带 inline `animation-delay`（`i*26ms`），会压过非 important 的 CSS `animation-delay`；因此首波由 JS 直接覆写 inline `animation-delay` 并加类，保证非均匀错峰真正生效。
- 实测发现官网 `.js .reveal.is-in`（0,3,0）高于 `.f-card:hover`（0,2,0），原 E68 卡片 hover 抬升对已 reveal 的卡片不生效；E124 以 `.js .f-card.reveal.is-in:hover` 在细指针媒体查询内修复，并在 reduced-motion / `data-anim=off` 下高优先级归零。
- 方向 View Transition 的清除定时器由 500ms 提高到 1600ms，避免异步列表返回超过 500ms 时方向类已被清掉导致动画失效。


## Boundaries

- 只改 `index.html`、`landing.html`、新增 `tests/e124-motion-polish-check.py`、`animation-plans/`、文档/任务卡/经验与发布产物。
- 不改 `server.js` 与任何后端 API、权限、隔离逻辑；不改 E48/E55/E57/E68/E83 既有动画名、降级契约与测试。
- 不新增依赖，不改变 DOM 结构（JS 只写 class / CSS 变量 / 事件监听）。
- 若遇到的代码与本计划片段不一致（文件漂移），停手报告，不擅自重写无关部分。

## Verification

- 机械：`python3 -m py_compile tests/e124-motion-polish-check.py`；`python3 tests/e124-motion-polish-check.py` 连续 3 次全绿；既有 E48/E83/E57/E68 回归通过；`node tools/editions.js --check`；`python3 tests/e88-final-release-check.py`。
- 手感（浏览器实测）：
  - 打开最近搜索浮层：180ms 内从搜索框下方展开，不阻挡输入；快速开关不累积重播（元素开关由现有逻辑控制）。
  - 双击文件夹：新列表从右侧 14px 进入，返回时反向；≤240ms 完成；命令面板/搜索输入不触发方向动画。
  - 触屏上下文点按卡片：不残留 hover 抬升；按钮按压缩至 0.97 后松开回弹；侧栏遮罩 200ms 淡入淡出。
  - DevTools 10% 速度看右键菜单：缩放原点落在点击点（贴边钳制时为最近边缘角）。
  - 模拟 `prefers-reduced-motion: reduce` 与 `data-anim=off`：无位移动效，控件仍可点击。
- Done when：新测试 3 连绿、无控制台错误、截图齐全、回归全绿。

## Review — `review-animations`

审查对象：E124 覆盖层及被其修正的既有动效；标准来自 `review-animations/SKILL.md` 与 `STANDARDS.md`。

| Before | After | Why |
| --- | --- | --- |
| `.row/.tile { animation: rowIn .5s var(--ease) both }` + 模板 inline `i*26ms` 同帧整块入场 | `rowIn 240ms var(--ease)`；首波前 8 项 `0/30/55/75/90/105/120/130ms` 非均匀错峰 + 其余 `130ms` | 超过 300ms UI 预算；同帧整块入场缺少群组编排，首波错峰降低跳变感 |
| 触屏下 `.tile:hover`、`.btn:hover`、`.brand:hover .seal`、`.f-card:hover` 等仍触发位移/旋转/扫光 | `@media (hover:none), (pointer:coarse)` 归零所有 hover 几何变换，保留颜色/边框反馈 | 触屏点按会粘滞 hover；hover 位移动效必须按指针能力门控 |
| `.search-pop` 直接弹出，无来源暗示 | `e124PopIn`：`opacity:0; translateY(-4px) scale(.96)` → 终态，`180ms var(--ease)`，`transform-origin: top right` | 浮层从触发点长出；180ms 在 small popover 125–200ms 预算内，且无 `scale(0)` |
| `.ctx { transform-origin: top left }` 固定左上，贴边翻转后原点脱节 | `transform-origin: var(--e124-ctx-x,0px) var(--e124-ctx-y,0px)`，按钳制后坐标计算点击点相对位置 | 右键菜单应从点击点/最近边缘角展开 |
| 桌面抽屉 `transform .42s var(--ease)`；移动侧栏遮罩瞬现瞬灭 | 桌面抽屉 `transform var(--dur-sheet) var(--ease-drawer), opacity 200ms var(--ease)`；≤940px 侧栏同曲线、遮罩常驻 `opacity 200ms` | 抽屉是 200–500ms 例外但应与全站抽屉曲线一致；遮罩需要平滑收放 |
| `.btn:active { transform: scale(.99) }` 偏弱；pill/chip/avatar/crumbs/ctx/search-pop 无按压 | 统一 `scale:.97`，按下 `100ms`、松开 `160ms`（不覆盖既有定位 `transform`） | 0.95–0.98 触感阈值；按压响应快于回弹，符合不对称节奏 |
| 目录 View Transition 只有同向纵向翻页 | `html.e124-nav-fwd/back` 驱动 `ledger-list` 新视图右/左 `14px` 进入、旧视图 `8px` 退出；旧 `140ms`、新 `240ms var(--ease)` | 进入与返回具有空间方向一致性；仅导航级重绘触发，不碰键盘/搜索高频操作 |
| 官网按钮无独立按压；`.btn-primary:hover::after` 扫光在触屏可触发 | `.btn/.lang-toggle/.flow-tab:active { scale:.97 }`，按下 `100ms` / 松开 `160ms`；粗指针下隐藏扫光、撤销卡片/图标 hover 位移 | 官网与主应用触感一致；触屏不残留扫光与位移 |
| `.js .reveal.is-in { transform:none }`（0,3,0）覆盖 `.f-card:hover`（0,2,0），已 reveal 卡片 hover 不抬升（测试发现） | 细指针 `@media (hover:hover) and (pointer:fine)` 下 `.js .f-card.reveal.is-in:hover { transform:translateY(-3px) }`；reduced-motion / `data-anim=off` 高优先级 `none !important` | 修复既有 hover 动效被 reveal 终态吞掉；仅细指针播放，降级路径彻底归零 |

**Verdict: Approve**

- **Feel-breaking regressions**：无。所有入场/浮层在 180–240ms 内，抽屉 360ms 属文档例外；无 `ease-in` 入场、无 `scale(0)`、无 `transition: all`；键盘高频的指令面板/搜索输入/勾选未新增动画。
- **Missed simplifications**：无新增应删除的装饰动效；拒绝项（指令面板 stagger、搜索输入、剪贴板重绘、主应用鼠标光晕）保持不动。
- **Performance**：新增动效仅走 `transform` / `opacity` / `scale`，不改布局属性；`--e124-ctx-x/y` 仅写入单个菜单元素，不是父级驱动子树。
- **Interruptibility & timing**：按钮按压与抽屉/侧栏用 CSS transition 可从当前状态重定向；方向过渡随原生 View Transition 生命周期；无关键帧反复重启的高频控件。
- **Origin, physicality & cohesion**：搜索浮层与右键菜单原点正确；抽屉/侧栏/按压与纸本档案性格一致，克制不弹跳。
- **Accessibility**：触屏 hover 位移清零、`prefers-reduced-motion` 与 `data-anim=off` 禁用所有新位移/缩放并保留可用性；既有 E48/E57/E68/E83 契约不变。
