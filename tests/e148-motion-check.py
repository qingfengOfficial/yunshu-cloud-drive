#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E148 动效与过渡增强验收：
静态契约 + 四皮肤节奏 token + 主题切换材质形变（sidebar 圆角/阴影过渡）
+ 既有弹层动画名保留且时长按皮肤重排
+ E67 系统自检 / E62 存储清理抽屉 缺失入场动效
+ 按压缩放（纸本/拂晓/液态玻璃/印刷粗野）
+ reduced-motion 与 data-anim=off 降级
+ 390 手机 E67 精确全屏契约不被入场动画破坏、E62 抽屉全宽
+ 0 console / page error。

说明：无头 Chromium 的 rAF 帧间隔不稳定，所有「中途形态」断言统一用
Web Animations API（animation.pause(); animation.currentTime = t）在确定性
时间点上采样，避免依赖墙钟等待导致的抖动。
"""
import importlib.util, re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)
SHOT = ROOT / '.tasks' / 'e148-motion' / 'shots'; SHOT.mkdir(parents=True, exist_ok=True)

SKINS = ['paper', 'fluent', 'glass', 'brutal']
EXPECT = {
    # e70 = 既有 E70 弹层：纸本保留原 300ms 基线不改，非纸本皮肤按 token 重排
    'paper':  {'modal': 240, 'e70': 300, 'sheet': 320, 'theme': 240, 'press': 100, 'release': 160, 'scale': 0.97, 'press_y': 1, 'press_x': 0},
    'fluent': {'modal': 200, 'e70': 200, 'sheet': 260, 'theme': 220, 'press': 90,  'release': 150, 'scale': 0.98, 'press_y': 1, 'press_x': 0},
    'glass':  {'modal': 300, 'e70': 300, 'sheet': 340, 'theme': 260, 'press': 110, 'release': 200, 'scale': 0.95, 'press_y': 0, 'press_x': 0},
    'brutal': {'modal': 130, 'e70': 130, 'sheet': 160, 'theme': 150, 'press': 70,  'release': 100, 'scale': 1.0,  'press_y': 2, 'press_x': 2},
}


def ms_of(s):
    p = s.strip()
    if p.endswith('ms'): return float(p[:-2])
    if p.endswith('s'): return float(p[:-1]) * 1000
    return float(p)


def ms_list(s):
    return [ms_of(x) for x in s.split(',')]


def matrix_vals(tf):
    """matrix(a,b,c,d,e,f) / matrix3d(...) -> (a, e, f)；none 归一化为单位矩阵。"""
    if not tf or tf == 'none':
        return (1.0, 0.0, 0.0)
    body = tf[tf.find('(') + 1:tf.rfind(')')]
    nums = [float(x.strip()) for x in body.split(',')]
    if tf.startswith('matrix3d'):
        return (nums[0], nums[12], nums[13])
    return (nums[0], nums[4], nums[5])


def main():
    from playwright.sync_api import sync_playwright
    results = []
    def check(name, fn):
        try:
            fn(); results.append((name, True)); print('✓ ' + name)
        except Exception as e:
            results.append((name, False)); print('✗ ' + name + ' :: ' + str(e)); raise

    srv = e80.Server(prefix='e148', extra_cfg={'quotaGB': 0.05}); srv.start()
    admin = e80.login_cookie(srv, {'user': 'admin', 'token': srv.token})
    browser = None; page_errors = []; console_errors = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=e80.CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])

            def t_static():
                html = (ROOT / 'index.html').read_text(encoding='utf-8')
                i = html.index('<style id="e148-motion-style">'); j = html.index('</style>', i); css = html[i:j]
                e80.eq(html.count('<style id="e148-motion-style">'), 1, 'E148 style once')
                e80.ok(html.index('<style id="e148-motion-style">') < html.index('</head>'), 'E148 inside real head')
                e80.ok(html.index('<style id="e148-motion-style">') > html.index('<style id="e147-remaining-style">'), 'E148 after E147')
                e80.eq(html.count('<script'), 59, 'scripts remain 59')
                nocss = re.sub(r'/\*.*?\*/', '', css, flags=re.S)
                comp = nocss.replace(' ', '').replace('\n', '')
                e80.ok('transition:all' not in comp and 'transition-property:all' not in comp, 'no transition all')
                e80.ok('will-change' not in css, 'no will-change')
                e80.ok('scale(0)' not in comp, 'no scale(0)')
                for tok in ['--e148-dur-press', '--e148-dur-release', '--e148-dur-modal', '--e148-dur-sheet', '--e148-dur-theme',
                            '--e148-ease-drawer', '--e148-dialog-y', '--e148-sheet-x', '--e148-press-scale',
                            '@starting-style', '@keyframese148FadeIn', '@keyframese148DialogIn',
                            'prefers-reduced-motion:reduce', 'data-anim="off"', 'border-radius', 'box-shadow',
                            ':root[data-skin="glass"]', ':root[data-skin="brutal"]', ':root[data-skin="fluent"]', ':root[data-skin="paper"]']:
                    e80.ok(tok in comp, 'missing E148 token: ' + tok)
                for bad in ['#themePop', '.nav-item', '.pf-pop', '.e55-cmd-panel', '.e49-paper', '.e130-card', '.e64-card']:
                    e80.ok(bad not in nocss, 'E148 must not touch/carry: ' + bad)
                for bad in ['.67-', '.72-card', '.76-card', '.81-x', '.70-tab']:
                    e80.ok(bad not in nocss, 'typo selector in E148 css: ' + bad)
            check('静态契约：E148 样式单例/位置晚于 E147/59 脚本/无全属性过渡与 will-change/降级与 token 齐全/未碰既有 JS 过渡元素', t_static)

            # ── 桌面 1440×900 ──
            ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
            e80.add_cookie(ctx, srv.base, admin)
            page = ctx.new_page()
            page.on('pageerror', lambda e: page_errors.append(str(e)))
            page.on('console', lambda m: console_errors.append(m.text) if m.type == 'error' else None)
            page.goto(srv.base, wait_until='domcontentloaded')
            page.wait_for_function("() => window.__E145 && window.__E145.version === 'E145' && window.__E70 && window.__E67 && window.__E62 && (window.YUNSHU_ME || window.E10)", timeout=20000)
            page.wait_for_timeout(900)

            def settle(skin, ms=420):
                # __E145.setTheme 接受的是主题 id：纸本皮肤对应 light 主题（paper 不是主题 id）
                page.evaluate("(t) => window.__E145.setTheme(t === 'paper' ? 'light' : t)", skin)
                page.wait_for_timeout(ms)

            def t_tokens_sidebar():
                for skin in SKINS:
                    settle(skin)
                    got = page.evaluate("""() => {
                      const root = getComputedStyle(document.documentElement);
                      const sb = getComputedStyle(document.querySelector('.sidebar'));
                      const body = getComputedStyle(document.body), top = getComputedStyle(document.querySelector('.topbar')), ct = getComputedStyle(document.querySelector('.content'));
                      const g = k => root.getPropertyValue(k).trim();
                      return {
                        skin: document.documentElement.dataset.skin,
                        modalMs: g('--e148-dur-modal'), sheetMs: g('--e148-dur-sheet'), themeMs: g('--e148-dur-theme'),
                        pressMs: g('--e148-dur-press'), releaseMs: g('--e148-dur-release'), scale: g('--e148-press-scale'),
                        sbTp: sb.transitionProperty, sbTd: sb.transitionDuration, sbTe: sb.transitionTimingFunction,
                        bodyTp: body.transitionProperty, bodyTd: body.transitionDuration,
                        topTp: top.transitionProperty, ctTp: ct.transitionProperty,
                      };
                    }""")
                    exp = EXPECT[skin]
                    e80.eq(got['skin'], skin, f'{skin} active')
                    e80.eq(ms_of(got['modalMs']), exp['modal'], f'{skin} modal token')
                    e80.eq(ms_of(got['sheetMs']), exp['sheet'], f'{skin} sheet token')
                    e80.eq(ms_of(got['themeMs']), exp['theme'], f'{skin} theme token')
                    e80.eq(ms_of(got['pressMs']), exp['press'], f'{skin} press token')
                    e80.eq(ms_of(got['releaseMs']), exp['release'], f'{skin} release token')
                    e80.ok(abs(float(got['scale']) - exp['scale']) < 1e-3, f'{skin} press scale token {got["scale"]}')
                    sb_tp = got['sbTp']; sb_td = ms_list(got['sbTd'])
                    e80.ok(sb_tp.strip().startswith('transform'), f'{skin} sidebar transform first: {sb_tp[:60]}')
                    for need in ['border-radius', 'box-shadow', 'background-color']:
                        e80.ok(need in sb_tp, f'{skin} sidebar transition includes {need}')
                    e80.ok(abs(sb_td[0] - 360) < 1, f'{skin} sidebar transform 360ms: {sb_td[:2]}')
                    e80.ok('0.32, 0.72, 0, 1' in got['sbTe'], f'{skin} sidebar drawer bezier preserved: {got["sbTe"][:60]}')
                    e80.ok(abs(sb_td[1] - exp['theme']) < 1, f'{skin} sidebar theme duration {sb_td[1]}')
                    for k in ('bodyTp', 'topTp', 'ctTp'):
                        for need in ['border-radius', 'box-shadow']:
                            e80.ok(need in got[k], f'{skin} {k} includes {need}: {got[k]}')
                    e80.eq(ms_list(got['bodyTd'])[0], exp['theme'], f'{skin} body theme duration')
            check('四皮肤节奏 token + 侧栏保留 transform 0.36s/--ease-drawer 且新增圆角/阴影/底色过渡', t_tokens_sidebar)

            def t_theme_morph():
                page.evaluate("() => { window.__E145.setTheme('light'); void getComputedStyle(document.querySelector('.sidebar')).borderTopLeftRadius; }")
                page.wait_for_timeout(420)
                r = page.evaluate("""() => {
                  const sb = document.querySelector('.sidebar');
                  window.__E145.setTheme('glass');
                  void getComputedStyle(sb).borderTopLeftRadius;
                  const all = sb.getAnimations().filter(a => a.transitionProperty);
                  const rad = all.filter(a => a.transitionProperty.includes('radius'));
                  const info = all.map(a => ({ prop: a.transitionProperty, dur: Math.round(a.effect.getTiming().duration) }));
                  rad.forEach(a => { a.pause(); a.currentTime = 100; });
                  const mid = parseFloat(getComputedStyle(sb).borderTopLeftRadius);
                  rad.forEach(a => { a.currentTime = 400; });
                  const end = parseFloat(getComputedStyle(sb).borderTopLeftRadius);
                  all.forEach(a => a.cancel());
                  return { mid, end, info, n: rad.length, endAfter: parseFloat(getComputedStyle(sb).borderTopLeftRadius) };
                }""")
                e80.ok(r['n'] >= 4, f'theme morph creates border-radius CSSTransitions: {r["n"]}')
                e80.ok(0.5 < r['mid'] < 27.5, f'theme morph 0→28 mid radius at 100ms: {r["mid"]}')
                e80.eq(r['end'], 28, 'theme morph radius reaches 28 at 400ms')
                e80.eq(r['endAfter'], 28, 'theme morph glass state stays 28')
                e80.ok(all(a['dur'] == 260 for a in r['info'] if 'radius' in a['prop']), f'glass radius uses 260ms token: {r["info"][:3]}')
                e80.ok(any(a['prop'] == 'box-shadow' and a['dur'] == 260 for a in r['info']), f'box-shadow morph 260ms: {r["info"]}')
                r2 = page.evaluate("""() => {
                  const sb = document.querySelector('.sidebar');
                  window.__E145.setTheme('brutal');
                  void getComputedStyle(sb).borderTopLeftRadius;
                  const all = sb.getAnimations().filter(a => a.transitionProperty);
                  const rad = all.filter(a => a.transitionProperty.includes('radius'));
                  const info = rad.map(a => Math.round(a.effect.getTiming().duration));
                  rad.forEach(a => { a.pause(); a.currentTime = 50; });
                  const mid = parseFloat(getComputedStyle(sb).borderTopLeftRadius);
                  rad.forEach(a => { a.currentTime = 300; });
                  const end = parseFloat(getComputedStyle(sb).borderTopLeftRadius);
                  all.forEach(a => a.cancel());
                  return { mid, end, info, n: rad.length };
                }""")
                e80.ok(r2['n'] >= 4, 'glass→brutal radius transitions created')
                e80.ok(0.5 < r2['mid'] < 27.5, f'glass→brutal mid radius at 50ms: {r2["mid"]}')
                e80.eq(r2['end'], 0, 'glass→brutal ends square 0px')
                e80.ok(all(d == 150 for d in r2['info']), f'brutal radius uses 150ms token: {r2["info"]}')
            check('主题切换材质形变：圆角真正走 CSSTransition，WAAPI 定帧 0→28 与 28→0 中途采样，时长按 260ms/150ms token', t_theme_morph)

            def t_modal_rhythm():
                names = {}
                for skin in SKINS:
                    settle(skin)
                    r = page.evaluate("""() => {
                      window.__E70.open();
                      const c = document.querySelector('#e70Team .e70-card'), s = getComputedStyle(c);
                      void s.opacity;
                      const an = c.getAnimations().filter(a => a.animationName);
                      const out = { name: s.animationName, dur: parseFloat(s.animationDuration) * 1000,
                                    anims: an.map(a => ({ n: a.animationName, d: Math.round(a.effect.getTiming().duration) })) };
                      an.forEach(a => a.cancel());
                      return out;
                    }""")
                    names[skin] = r['name']
                    e80.ok(r['name'] and r['name'] != 'none', f'{skin} E70 modal keeps entrance animation name: {r["name"]}')
                    e80.eq(round(r['dur']), EXPECT[skin]['e70'], f'{skin} E70 modal duration = {EXPECT[skin]["e70"]}ms (name {r["name"]})')
                    e80.ok(any(a['n'] == r['name'] and a['d'] == EXPECT[skin]['e70'] for a in r['anims']), f'{skin} E70 running CSSAnimation matches expected: {r["anims"]}')
                    page.wait_for_timeout(160)
                    page.screenshot(path=str(SHOT / f'e148-{skin}-e70.png'))
                    page.evaluate("() => window.__E70.close()")
                    page.wait_for_timeout(200)
                e80.ok(len(set(names.values())) == 1, f'animation name unchanged across skins: {names}')
            check('既有弹层只换节奏不改名：E70 入场时长 纸本保留 300ms / 拂晓 200ms / 玻璃 300ms / 粗野 130ms，动画名四皮肤一致', t_modal_rhythm)

            def t_e67_entrance():
                for skin in SKINS:
                    settle(skin)
                    r = page.evaluate("""() => {
                      window.__E67.open();
                      const c = document.querySelector('.e67-card'), sc = document.querySelector('.e67-scrim');
                      const s = getComputedStyle(c), ss = getComputedStyle(sc);
                      void s.opacity;
                      const can = c.getAnimations().filter(a => a.animationName);
                      const san = sc.getAnimations().filter(a => a.animationName);
                      const out = { midAnim: s.animationName, midDur: parseFloat(s.animationDuration) * 1000,
                                    scrimAnim: ss.animationName, scrimDur: parseFloat(ss.animationDuration) * 1000,
                                    cardAnims: can.map(a => a.animationName + ':' + Math.round(a.effect.getTiming().duration)),
                                    scrimAnims: san.map(a => a.animationName + ':' + Math.round(a.effect.getTiming().duration)) };
                      [...can, ...san].forEach(a => { a.pause(); a.currentTime = 60; });
                      out.midOp = parseFloat(getComputedStyle(c).opacity); out.midTf = getComputedStyle(c).transform;
                      out.midScrimOp = parseFloat(getComputedStyle(sc).opacity);
                      [...can, ...san].forEach(a => { a.currentTime = 600; });
                      out.lateOp = parseFloat(getComputedStyle(c).opacity); out.lateTf = getComputedStyle(c).transform;
                      [...can, ...san].forEach(a => a.cancel());
                      return out;
                    }""")
                    e80.eq(r['midAnim'], 'e148DialogIn', f'{skin} E67 card desktop entrance name')
                    e80.eq(round(r['midDur']), EXPECT[skin]['modal'], f'{skin} E67 card duration token')
                    e80.eq(r['scrimAnim'], 'e148FadeIn', f'{skin} E67 scrim fade name')
                    e80.eq(round(r['scrimDur']), EXPECT[skin]['modal'], f'{skin} E67 scrim duration token')
                    e80.ok(any(a.startswith('e148DialogIn:') for a in r['cardAnims']), f'{skin} E67 card animation running: {r["cardAnims"]}')
                    e80.ok(any(a.startswith('e148FadeIn:') for a in r['scrimAnims']), f'{skin} E67 scrim animation running: {r["scrimAnims"]}')
                    e80.ok(0 < r['midOp'] < 1, f'{skin} E67 card mid opacity at 60ms: {r["midOp"]}')
                    e80.ok(r['midTf'] not in ('none', 'matrix(1, 0, 0, 1, 0, 0)'), f'{skin} E67 card mid transform: {r["midTf"]}')
                    e80.ok(0 < r['midScrimOp'] < 1, f'{skin} E67 scrim mid opacity: {r["midScrimOp"]}')
                    e80.eq(r['lateOp'], 1, f'{skin} E67 settles opacity 1')
                    a, e, f = matrix_vals(r['lateTf'])
                    e80.ok(abs(a - 1) < 1e-3 and abs(e) < 1e-3 and abs(f) < 1e-3, f'{skin} E67 settles identity transform: {r["lateTf"]}')
                    page.wait_for_timeout(140)
                    page.screenshot(path=str(SHOT / f'e148-{skin}-e67.png'))
                    page.evaluate("() => window.__E67.close()")
                    page.wait_for_timeout(180)
            check('E67 系统自检补齐入场：桌面卡片 e148DialogIn + 遮罩 e148FadeIn（四皮肤时长），WAAPI 定帧验证中段与落位', t_e67_entrance)

            def t_storage_sheet():
                settle('paper')
                r = page.evaluate("""() => {
                  window.__E62.openStorage();
                  const p = document.querySelector('#e62Storage .e62-storage-panel'), sc = document.querySelector('#e62Storage');
                  const s = getComputedStyle(p), ss = getComputedStyle(sc);
                  void s.opacity;
                  const pa = p.getAnimations().filter(a => a.transitionProperty);
                  const sa = sc.getAnimations().filter(a => a.animationName);
                  const out = { tp: s.transitionProperty, td: s.transitionDuration, scrimAnim: ss.animationName, scrimDur: parseFloat(ss.animationDuration) * 1000,
                                anims: pa.map(a => a.transitionProperty + ':' + Math.round(a.effect.getTiming().duration)),
                                scrimAnims: sa.map(a => a.animationName + ':' + Math.round(a.effect.getTiming().duration)) };
                  pa.forEach(a => { a.pause(); a.currentTime = 80; });
                  out.midOp = parseFloat(getComputedStyle(p).opacity); out.midTf = getComputedStyle(p).transform;
                  pa.forEach(a => { a.currentTime = 500; });
                  out.lateOp = parseFloat(getComputedStyle(p).opacity); out.lateTf = getComputedStyle(p).transform;
                  pa.forEach(a => a.cancel()); sa.forEach(a => a.cancel());
                  return out;
                }""")
                e80.ok(any(x == 'transform:320' for x in r['anims']), f'paper storage transform 320ms: {r["anims"]}')
                e80.ok(any(x == 'opacity:220' for x in r['anims']), f'paper storage opacity 220ms: {r["anims"]}')
                e80.eq(round(ms_list(r['td'])[0]), 320, 'paper storage computed transform 320ms')
                e80.ok('transform' in r['tp'] and 'opacity' in r['tp'] and 'border-radius' in r['tp'], 'paper storage transition props: ' + r['tp'])
                e80.ok(0 < r['midOp'] < 1, f'paper storage first-open mid opacity at 80ms: {r["midOp"]}')
                a, e, f = matrix_vals(r['midTf'])
                e80.ok(e > 0.3, f'paper storage first-open slides from right at 80ms (e={e}): {r["midTf"]}')
                e80.eq(r['lateOp'], 1, 'paper storage settles opacity 1')
                a, e, f = matrix_vals(r['lateTf']); e80.ok(abs(a - 1) < 1e-3 and abs(e) < 1e-3, f'paper storage settles identity: {r["lateTf"]}')
                e80.eq(r['scrimAnim'], 'e148FadeIn', 'paper storage scrim fade name')
                e80.eq(round(r['scrimDur']), 220, 'paper storage scrim 220ms')
                e80.ok(any(x.startswith('e148FadeIn:') for x in r['scrimAnims']), f'storage scrim animation running: {r["scrimAnims"]}')
                page.wait_for_timeout(120)
                page.screenshot(path=str(SHOT / 'e148-paper-storage.png'))
                page.evaluate("() => document.querySelector('[data-e62-st-close]').click()")
                page.wait_for_timeout(240)
                r2 = page.evaluate("""() => {
                  window.__E62.openStorage();
                  const p = document.querySelector('#e62Storage .e62-storage-panel');
                  void getComputedStyle(p).opacity;
                  const pa = p.getAnimations().filter(a => a.transitionProperty);
                  const out = { anims: pa.map(a => a.transitionProperty + ':' + Math.round(a.effect.getTiming().duration)) };
                  pa.forEach(a => { a.pause(); a.currentTime = 60; });
                  out.midOp = parseFloat(getComputedStyle(p).opacity); out.midTf = getComputedStyle(p).transform;
                  pa.forEach(a => { a.currentTime = 500; });
                  out.lateOp = parseFloat(getComputedStyle(p).opacity); out.lateTf = getComputedStyle(p).transform;
                  pa.forEach(a => a.cancel());
                  return out;
                }""")
                a, e, f = matrix_vals(r2['midTf'])
                e80.ok(0 < r2['midOp'] < 1 and e > 0.2, f'paper storage second-open animates again: op={r2["midOp"]} tf={r2["midTf"]} anims={r2["anims"]}')
                e80.ok(any(x == 'transform:320' for x in r2['anims']), f'paper storage second-open transform 320ms: {r2["anims"]}')
                page.evaluate("() => document.querySelector('[data-e62-st-close]').click()")
                page.wait_for_timeout(240)
                settle('glass')
                r3 = page.evaluate("""() => {
                  window.__E62.openStorage();
                  const p = document.querySelector('#e62Storage .e62-storage-panel');
                  const s = getComputedStyle(p); void s.opacity;
                  const pa = p.getAnimations().filter(a => a.transitionProperty);
                  const out = { td: s.transitionDuration, tp: s.transitionProperty, radius: s.borderTopLeftRadius,
                                anims: pa.map(a => a.transitionProperty + ':' + Math.round(a.effect.getTiming().duration)) };
                  pa.forEach(a => { a.pause(); a.currentTime = 90; });
                  out.midOp = parseFloat(getComputedStyle(p).opacity); out.midTf = getComputedStyle(p).transform;
                  pa.forEach(a => { a.currentTime = 600; });
                  out.lateOp = parseFloat(getComputedStyle(p).opacity); out.lateTf = getComputedStyle(p).transform;
                  out.lateRadius = getComputedStyle(p).borderTopLeftRadius;
                  pa.forEach(a => a.cancel());
                  return out;
                }""")
                a, e, f = matrix_vals(r3['midTf'])
                e80.ok(0 < r3['midOp'] < 1 and e > 0.3, f'glass storage mid: op={r3["midOp"]} tf={r3["midTf"]}')
                e80.ok(any(x == 'transform:340' for x in r3['anims']), f'glass storage transform 340ms: {r3["anims"]}')
                e80.eq(round(ms_list(r3['td'])[0]), 340, 'glass storage computed transform 340ms')
                e80.eq(r3['lateOp'], 1, 'glass storage settles opacity 1')
                a, e, f = matrix_vals(r3['lateTf']); e80.ok(abs(a - 1) < 1e-3 and abs(e) < 1e-3, f'glass storage settles identity: {r3["lateTf"]}')
                e80.eq(r3['lateRadius'], '26px', 'glass storage panel radius kept 26px')
                page.wait_for_timeout(140)
                page.screenshot(path=str(SHOT / 'e148-glass-storage.png'))
                page.evaluate("() => document.querySelector('[data-e62-st-close]').click()")
                page.wait_for_timeout(220)
            check('E62 存储清理抽屉补齐滑入入场：首次/二次打开均创建 transform/opacity CSSTransition，纸本 320ms / 玻璃 340ms，定帧验证滑入与落位', t_storage_sheet)

            def t_press():
                for skin in SKINS:
                    exp = EXPECT[skin]
                    settle(skin)
                    page.evaluate("() => window.__E70.open()")
                    page.wait_for_timeout(420)
                    box = page.locator('#e70Team .e70-close').bounding_box()
                    assert box, 'e70 close box missing'
                    page.mouse.move(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2)
                    page.mouse.down()
                    r = page.evaluate("""() => {
                      const b = document.querySelector('#e70Team .e70-close');
                      void getComputedStyle(b).transform;
                      const s = getComputedStyle(b);
                      const all = b.getAnimations().filter(a => a.transitionProperty);
                      const out = { active: b.matches(':active'), td: s.transitionDuration,
                                    anims: all.map(a => a.transitionProperty + ':' + Math.round(a.effect.getTiming().duration)) };
                      all.forEach(a => { a.pause(); a.currentTime = 300; });
                      const s2 = getComputedStyle(b);
                      out.tf = s2.transform; out.scale = s2.scale; out.bs = s2.boxShadow;
                      all.forEach(a => a.cancel());
                      return out;
                    }""")
                    e80.ok(r['active'], f'{skin} close button :active while pressed')
                    e80.ok(any(x == f'transform:{exp["press"]}' for x in r['anims']), f'{skin} press transform CSSTransition {exp["press"]}ms: {r["anims"]}')
                    a, e, f = matrix_vals(r['tf'])
                    e80.ok(abs(a - exp['scale']) < 0.012, f'{skin} press scale {a} ≈ {exp["scale"]} ({r["tf"]})')
                    e80.ok(abs(e - exp['press_x']) < 0.25 and abs(f - exp['press_y']) < 0.25, f'{skin} press offset ({e},{f}) ≈ ({exp["press_x"]},{exp["press_y"]}) ({r["tf"]})')
                    e80.ok(abs(ms_list(r['td'])[0] - exp['press']) < 1, f'{skin} active transition-duration {r["td"]} ≈ {exp["press"]}ms')
                    if skin == 'brutal':
                        e80.eq(r['bs'], 'none', 'brutal press removes hard shadow')
                    page.mouse.move(20, 20)
                    page.mouse.up()
                    rel = page.evaluate("""() => {
                      const b = document.querySelector('#e70Team .e70-close');
                      void getComputedStyle(b).transform;
                      const all = b.getAnimations().filter(a => a.transitionProperty);
                      const out = { active: b.matches(':active'), open: !document.querySelector('#e70Team').hidden,
                                    anims: all.map(a => a.transitionProperty + ':' + Math.round(a.effect.getTiming().duration)) };
                      all.forEach(a => { a.pause(); a.currentTime = 400; });
                      const s2 = getComputedStyle(b);
                      out.tf = s2.transform; out.bs = s2.boxShadow;
                      all.forEach(a => a.cancel());
                      return out;
                    }""")
                    e80.ok(not rel['active'], f'{skin} released inactive')
                    e80.ok(any(x == f'transform:{exp["release"]}' for x in rel['anims']), f'{skin} release transform CSSTransition {exp["release"]}ms: {rel["anims"]}')
                    a, e, f = matrix_vals(rel['tf'])
                    e80.ok(abs(a - 1) < 0.01 and abs(e) < 0.25 and abs(f) < 0.25, f'{skin} release springs back: {rel["tf"]}')
                    if skin == 'brutal':
                        e80.ok(rel['bs'] != 'none', 'brutal release restores hard shadow')
                    e80.ok(rel['open'], f'{skin} modal stayed open after off-target release')
                    page.evaluate("() => window.__E70.close()")
                    page.wait_for_timeout(180)
            check('按压反馈：E147 关闭按钮四皮肤按压 CSSTransition（.97/.98/.95/translate 2px；100/90/110/70ms）与释放回弹（160/150/200/100ms）', t_press)

            def t_reduced():
                rctx = browser.new_context(viewport={'width': 1440, 'height': 900}, reduced_motion='reduce')
                e80.add_cookie(rctx, srv.base, admin)
                rp = rctx.new_page()
                rp.on('pageerror', lambda e: page_errors.append('reduced: ' + str(e)))
                rp.on('console', lambda m: console_errors.append('reduced: ' + m.text) if m.type == 'error' else None)
                rp.goto(srv.base, wait_until='domcontentloaded')
                rp.wait_for_function("() => window.__E145 && window.__E70 && window.__E67 && window.__E62 && (window.YUNSHU_ME || window.E10)", timeout=20000)
                rp.wait_for_timeout(800)
                rp.evaluate("() => window.__E145.setTheme('glass')"); rp.wait_for_function("() => !document.documentElement.classList.contains('e56-theme-vt')", timeout=3000); rp.wait_for_timeout(120)
                r = rp.evaluate("""() => {
                  const sb = getComputedStyle(document.querySelector('.sidebar'));
                  window.__E70.open();
                  const c70 = getComputedStyle(document.querySelector('#e70Team .e70-card'));
                  const out = { sbTd: sb.transitionDuration, e70Anim: c70.animationName, e70Op: c70.opacity };
                  window.__E70.close();
                  window.__E67.open();
                  const c67 = getComputedStyle(document.querySelector('.e67-card')), s67 = getComputedStyle(document.querySelector('.e67-scrim'));
                  out.e67CardAnim = c67.animationName; out.e67ScrimAnim = s67.animationName; out.e67Op = c67.opacity;
                  window.__E62.openStorage();
                  const p = document.querySelector('#e62Storage .e62-storage-panel'), sp = getComputedStyle(p), ss = getComputedStyle(document.querySelector('#e62Storage'));
                  out.st = { op: sp.opacity, tf: sp.transform, td: sp.transitionDuration, tp: sp.transitionProperty, scrimAnim: ss.animationName,
                             trans: p.getAnimations().filter(a => a.transitionProperty).length, anims: p.getAnimations().filter(a => a.animationName).length };
                  return out;
                }""")
                e80.eq(r['e70Anim'], 'none', 'reduced: existing modal no entrance animation (contract kept)')
                e80.eq(r['e67CardAnim'], 'none', 'reduced: E67 card no animation')
                e80.eq(r['e67ScrimAnim'], 'none', 'reduced: E67 scrim no animation')
                e80.eq(r['st']['scrimAnim'], 'none', 'reduced: storage scrim no animation')
                e80.eq(r['st']['op'], '1', 'reduced: storage panel opacity 1 immediately')
                e80.eq(r['st']['tf'], 'none', 'reduced: storage panel transform none')
                e80.eq(r['st']['tp'], 'none', 'reduced: storage panel transition none')
                e80.eq(r['st']['trans'], 0, 'reduced: storage panel creates no transition')
                e80.ok(max(ms_list(r['sbTd'])) <= 0.02, f'reduced: sidebar transition durations <= .01ms: {r["sbTd"]}')
                rp.evaluate("() => { document.querySelector('[data-e62-st-close]').click(); window.__E67.close(); window.__E70.open(); }")
                rp.wait_for_timeout(120)
                cdp = rctx.new_cdp_session(rp); cdp.send('DOM.enable'); cdp.send('CSS.enable')
                doc = cdp.send('DOM.getDocument'); node = cdp.send('DOM.querySelector', {'nodeId': doc['root']['nodeId'], 'selector': '#e70Team .e70-close'})
                cdp.send('CSS.forcePseudoState', {'nodeId': node['nodeId'], 'forcedPseudoClasses': ['active']})
                act = rp.evaluate("() => { const b = document.querySelector('#e70Team .e70-close'); const s = getComputedStyle(b); return { tf: s.transform, scale: s.scale, active: b.matches(':active'), td: s.transitionDuration, anims: b.getAnimations().filter(a => a.transitionProperty).map(a => a.transitionProperty + ':' + a.effect.getTiming().duration) }; }")
                e80.ok(act['active'], 'reduced: forced :active active')
                e80.eq(act['tf'], 'none', 'reduced: pressed transform none')
                e80.ok(act['scale'] in ('none', '1'), f'reduced: pressed scale neutral ({act["scale"]})')
                e80.ok(all(d <= 0.05 for d in ms_list(act['td'])), f'reduced: press transition durations neutral: {act["td"]}')
                e80.ok(all(float(a.split(':')[1]) <= 0.05 for a in act['anims']), f'reduced: any press transition is <=0.05ms: {act["anims"]}')
                cdp.send('CSS.forcePseudoState', {'nodeId': node['nodeId'], 'forcedPseudoClasses': []})
                rp.evaluate("() => window.__E70.close()")
                rctx.close()
            check('reduced-motion 降级：既有弹层/E67/存储抽屉均无入场动画，存储面板立即可见，主题形变与按压缩放全部关闭', t_reduced)

            def t_anim_off():
                page.evaluate("() => { document.querySelectorAll('#e62Storage:not([hidden]) [data-e62-st-close]').forEach(b => b.click()); window.__E67.close(); window.__E70.close(); }")
                page.wait_for_timeout(180)
                settle('glass')
                page.evaluate("() => { document.documentElement.dataset.anim = 'off'; }")
                page.wait_for_timeout(60)
                r = page.evaluate("""() => {
                  const body = getComputedStyle(document.body), sb = getComputedStyle(document.querySelector('.sidebar'));
                  window.__E67.open();
                  const c67 = document.querySelector('.e67-card'), sc67 = document.querySelector('.e67-scrim');
                  const c = getComputedStyle(c67), sc = getComputedStyle(sc67);
                  const out = { bodyTp: body.transitionProperty, sbTp: sb.transitionProperty, e67Anim: c.animationName, e67ScrimAnim: sc.animationName,
                                e67Anims: [...c67.getAnimations(), ...sc67.getAnimations()].filter(a => a.animationName || a.transitionProperty).length };
                  window.__E67.close();
                  window.__E62.openStorage();
                  const p = document.querySelector('#e62Storage .e62-storage-panel'), sp = getComputedStyle(p), ss = getComputedStyle(document.querySelector('#e62Storage'));
                  out.st = { tp: sp.transitionProperty, op: sp.opacity, tf: sp.transform, anim: sp.animationName, scrimAnim: ss.animationName,
                             anims: p.getAnimations().filter(a => a.transitionProperty || a.animationName).length };
                  window.__E70.open();
                  return out;
                }""")
                e80.eq(r['bodyTp'], 'none', 'anim off: body transition none')
                e80.eq(r['sbTp'], 'none', 'anim off: sidebar transition none')
                e80.eq(r['e67Anim'], 'none', 'anim off: E67 card animation none')
                e80.eq(r['e67ScrimAnim'], 'none', 'anim off: E67 scrim animation none')
                e80.eq(r['e67Anims'], 0, 'anim off: E67 creates no animation/transition')
                e80.eq(r['st']['tp'], 'none', 'anim off: storage transition none')
                e80.eq(r['st']['op'], '1', 'anim off: storage opacity 1')
                e80.eq(r['st']['tf'], 'none', 'anim off: storage transform none')
                e80.eq(r['st']['scrimAnim'], 'none', 'anim off: storage scrim animation none')
                e80.eq(r['st']['anims'], 0, 'anim off: storage creates no transition/animation')
                page.wait_for_timeout(120)
                cdp = ctx.new_cdp_session(page); cdp.send('DOM.enable'); cdp.send('CSS.enable')
                doc = cdp.send('DOM.getDocument'); node = cdp.send('DOM.querySelector', {'nodeId': doc['root']['nodeId'], 'selector': '#e70Team .e70-close'})
                cdp.send('CSS.forcePseudoState', {'nodeId': node['nodeId'], 'forcedPseudoClasses': ['active']})
                act = page.evaluate("() => { const b = document.querySelector('#e70Team .e70-close'); const s = getComputedStyle(b); return { tf: s.transform, scale: s.scale, active: b.matches(':active'), an: b.getAnimations().filter(a => a.transitionProperty || a.animationName).length }; }")
                e80.ok(act['active'], 'anim off: forced active')
                e80.eq(act['tf'], 'none', 'anim off: pressed transform none')
                e80.ok(act['scale'] in ('none', '1'), f'anim off: pressed scale neutral ({act["scale"]})')
                e80.eq(act['an'], 0, 'anim off: press creates no transition')
                cdp.send('CSS.forcePseudoState', {'nodeId': node['nodeId'], 'forcedPseudoClasses': []})
                page.evaluate("() => { window.__E70.close(); document.querySelectorAll('#e62Storage:not([hidden]) [data-e62-st-close]').forEach(b => b.click()); document.documentElement.dataset.anim = 'on'; }")
                page.wait_for_timeout(180)
            check('data-anim=off 降级：主题形变/E67 入场/存储抽屉过渡/按压缩放全部关闭，面板立即可见，0 过渡/动画对象', t_anim_off)

            def t_mobile():
                mctx = browser.new_context(viewport={'width': 390, 'height': 844})
                e80.add_cookie(mctx, srv.base, admin)
                mp = mctx.new_page()
                mp.on('pageerror', lambda e: page_errors.append('mobile: ' + str(e)))
                mp.on('console', lambda m: console_errors.append('mobile: ' + m.text) if m.type == 'error' else None)
                mp.goto(srv.base, wait_until='domcontentloaded')
                mp.wait_for_function("() => window.__E145 && window.__E70 && window.__E67 && window.__E62 && (window.YUNSHU_ME || window.E10)", timeout=20000)
                mp.wait_for_timeout(800)
                mp.evaluate("() => window.__E145.setTheme('glass')"); mp.wait_for_function("() => !document.documentElement.classList.contains('e56-theme-vt')", timeout=3000); mp.wait_for_timeout(120)
                r = mp.evaluate("""() => {
                  window.__E67.open();
                  const c = document.querySelector('.e67-card'), sc = document.querySelector('.e67-scrim');
                  const s = getComputedStyle(c), ss = getComputedStyle(sc);
                  void s.opacity;
                  const rr = c.getBoundingClientRect();
                  const san = sc.getAnimations().filter(a => a.animationName);
                  const out = { anim: s.animationName, cardAnims: c.getAnimations().filter(a => a.animationName).length,
                                scrimAnim: ss.animationName, scrimDur: parseFloat(ss.animationDuration) * 1000,
                                w: rr.width, h: rr.height, vw: innerWidth, vh: innerHeight, op: parseFloat(s.opacity), tf: s.transform,
                                scrimAnims: san.map(a => a.animationName + ':' + Math.round(a.effect.getTiming().duration)) };
                  san.forEach(a => a.cancel());
                  return out;
                }""")
                e80.eq(r['anim'], 'none', 'mobile 390: E67 card entrance animation disabled (keeps exact full-viewport contract)')
                e80.eq(r['cardAnims'], 0, 'mobile 390: E67 card has no running animation')
                e80.eq(r['scrimAnim'], 'e148FadeIn', 'mobile 390: E67 scrim still fades')
                e80.eq(round(r['scrimDur']), 300, 'mobile 390: E67 scrim glass 300ms')
                e80.ok(any(a.startswith('e148FadeIn:') for a in r['scrimAnims']), f'mobile 390: E67 scrim animation running: {r["scrimAnims"]}')
                # 玻璃皮肤在 E147 下手机端卡片按 100vw-16px 内缩 + 24px 圆角；E148 不改变该形态，只保证无入场动画
                e80.ok(abs(r['w'] - (r['vw'] - 16)) <= 1.5, f'mobile 390 glass: E67 card width 100vw-16px, got {r["w"]} (vw {r["vw"]})')
                e80.ok(r['h'] <= r['vh'] + 1 and r['h'] >= r['vh'] * 0.8, f'mobile 390 glass: E67 card height within viewport: {r["h"]} / {r["vh"]}')
                e80.ok(abs(r['op'] - 1) < 1e-3, 'mobile 390: E67 opacity 1 immediately')
                a, e, f = matrix_vals(r['tf']); e80.ok(abs(a - 1) < 1e-3 and abs(e) < 1e-3, f'mobile 390: E67 transform none: {r["tf"]}')
                mp.wait_for_timeout(80); mp.screenshot(path=str(SHOT / 'e148-mobile-glass-e67.png'))
                mp.evaluate("() => window.__E67.close()"); mp.wait_for_timeout(160)
                # 纸本基线：E67 回归要求手机卡片精确等于视口——E148 必须在 ≤760px 禁用卡片入场动画
                mp.evaluate("() => window.__E145.setTheme('light')"); mp.wait_for_function("() => !document.documentElement.classList.contains('e56-theme-vt')", timeout=3000); mp.wait_for_timeout(120)
                r1 = mp.evaluate("""() => {
                  window.__E67.open();
                  const c = document.querySelector('.e67-card'), s = getComputedStyle(c);
                  void s.opacity;
                  const rr = c.getBoundingClientRect();
                  const out = { anim: s.animationName, cardAnims: c.getAnimations().filter(a => a.animationName).length,
                                w: rr.width, h: rr.height, vw: innerWidth, vh: innerHeight, op: parseFloat(s.opacity), tf: s.transform };
                  c.getAnimations().forEach(a => a.cancel());
                  return out;
                }""")
                e80.eq(r1['anim'], 'none', 'mobile 390 paper: E67 card entrance animation disabled')
                e80.eq(r1['cardAnims'], 0, 'mobile 390 paper: E67 card has no running animation')
                e80.ok(abs(r1['w'] - r1['vw']) <= 1 and abs(r1['h'] - r1['vh']) <= 1, f'mobile 390 paper: E67 card = viewport {r1["w"]}×{r1["h"]} vs {r1["vw"]}×{r1["vh"]}')
                e80.ok(abs(r1['op'] - 1) < 1e-3, 'mobile 390 paper: E67 opacity 1 immediately')
                a, e, f = matrix_vals(r1['tf']); e80.ok(abs(a - 1) < 1e-3 and abs(e) < 1e-3, f'mobile 390 paper: E67 transform none: {r1["tf"]}')
                mp.wait_for_timeout(80); mp.screenshot(path=str(SHOT / 'e148-mobile-paper-e67.png'))
                mp.evaluate("() => window.__E67.close()"); mp.wait_for_timeout(160)
                mp.evaluate("() => window.__E145.setTheme('glass')"); mp.wait_for_function("() => !document.documentElement.classList.contains('e56-theme-vt')", timeout=3000); mp.wait_for_timeout(120)
                r2 = mp.evaluate("""() => {
                  window.__E62.openStorage();
                  const p = document.querySelector('#e62Storage .e62-storage-panel');
                  const s = getComputedStyle(p); void s.opacity;
                  const pa = p.getAnimations().filter(a => a.transitionProperty);
                  const out = { td: s.transitionDuration, vw: innerWidth, anims: pa.map(a => a.transitionProperty + ':' + Math.round(a.effect.getTiming().duration)) };
                  pa.forEach(a => { a.pause(); a.currentTime = 90; });
                  out.midOp = parseFloat(getComputedStyle(p).opacity); out.midTf = getComputedStyle(p).transform; out.midW = p.getBoundingClientRect().width;
                  pa.forEach(a => { a.currentTime = 600; });
                  const s2 = getComputedStyle(p), rr = p.getBoundingClientRect();
                  out.lateOp = parseFloat(s2.opacity); out.lateTf = s2.transform; out.lateW = rr.width; out.right = rr.right;
                  out.overflow = document.documentElement.scrollWidth - innerWidth;
                  pa.forEach(a => a.cancel());
                  return out;
                }""")
                a, e, f = matrix_vals(r2['midTf'])
                e80.ok(0 < r2['midOp'] < 1 and e > 0.2, f'mobile 390: storage mid transition op={r2["midOp"]} tf={r2["midTf"]}')
                e80.ok(abs(r2['midW'] - 390) <= 1, f'mobile 390: storage width 390 during slide: {r2["midW"]}')
                e80.ok(any(x == 'transform:340' for x in r2['anims']), f'mobile 390: glass storage transform 340ms: {r2["anims"]}')
                e80.eq(round(ms_list(r2['td'])[0]), 340, 'mobile 390: glass storage 340ms')
                e80.eq(r2['lateOp'], 1, 'mobile 390: storage settle opacity 1')
                a, e, f = matrix_vals(r2['lateTf']); e80.ok(abs(a - 1) < 1e-3 and abs(e) < 1e-3, 'mobile 390: storage settle identity')
                e80.ok(abs(r2['lateW'] - 390) <= 1 and r2['right'] <= 391, f'mobile 390: storage full width no overflow w={r2["lateW"]} right={r2["right"]}')
                e80.ok(r2['overflow'] <= 1, f'mobile 390: no horizontal overflow ({r2["overflow"]})')
                mp.wait_for_timeout(80); mp.screenshot(path=str(SHOT / 'e148-mobile-glass-storage.png'))
                mp.evaluate("() => document.querySelector('[data-e62-st-close]').click()"); mp.wait_for_timeout(180)
                r3 = mp.evaluate("""() => {
                  window.__E70.open();
                  const c = document.querySelector('#e70Team .e70-card'), s = getComputedStyle(c);
                  const an = c.getAnimations().filter(a => a.animationName);
                  const out = { name: s.animationName, dur: parseFloat(s.animationDuration) * 1000, anims: an.map(a => a.animationName + ':' + Math.round(a.effect.getTiming().duration)) };
                  an.forEach(a => a.cancel());
                  return out;
                }""")
                e80.ok(r3['name'] and r3['name'] != 'none', 'mobile 390: E70 modal name kept')
                e80.eq(round(r3['dur']), 300, 'mobile 390: E70 glass 300ms')
                e80.ok(any(x.startswith(r3['name'] + ':300') for x in r3['anims']), f'mobile 390: E70 running animation 300ms: {r3["anims"]}')
                mp.evaluate("() => window.__E70.close()")
                mctx.close()
            check('手机 390×844：纸本 E67 仍精确全屏且无入场动画、玻璃 E67 卡片按 E147 内缩形态无动画、遮罩仍淡入；E62 抽屉 340ms 滑入全宽无溢出；E70 动画名保留且 300ms', t_mobile)

            def t_errors():
                e80.eq(page_errors, [], 'no page errors')
                e80.eq(console_errors, [], 'no console errors')
            check('0 console / page error', t_errors)
            ctx.close()
    finally:
        try:
            if browser: browser.close()
        except Exception:
            pass
        srv.stop()
    okn = sum(1 for _, ok in results if ok)
    print(f'\nE148 motion check: {okn}/{len(results)} groups passed')
    assert okn == len(results)


if __name__ == '__main__':
    main()