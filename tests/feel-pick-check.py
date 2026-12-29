#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""选择控件滑块层验收（Playwright / Chromium，隔离临时服务器）。
运行：/opt/python3.12/bin/python3 tests/feel-pick-check.py
覆盖：静态契约、分享设置 seg/pills 滑块与面板重绘后滑动、帮助设置 help-tabs 滑块 + 内容方向入场、
      粗野皮肤金色滑块、手机 390 布局、reduced-motion 与 data-anim=off 降级、0 console/page error。
"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / '.tasks' / 'feel-pick' / 'shots'; SHOTS.mkdir(parents=True, exist_ok=True)
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)
spec2 = importlib.util.spec_from_file_location('e83', str(ROOT / 'tests' / 'e83-ui-motion-check.py'))
e83 = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(e83)
results = []


def test(name, fn):
    try:
        fn(); results.append((name, True, '')); print('✓ ' + name)
    except Exception as e:
        results.append((name, False, str(e))); print('✗ ' + name + '\n  ' + str(e).splitlines()[0])
        import traceback; traceback.print_exc(limit=8)


def main():
    from playwright.sync_api import sync_playwright
    srv = e83.Server(prefix='pick', extra_cfg={'quotaGB': 0.2}); srv.start()
    admin = e83.login_cookie(srv, {'user': 'admin', 'token': srv.token})
    ui = e83.create_member(srv, admin, 'pick-ui@example.com', 'editor', 'pick-ui-pass-12345')
    for i in range(4):
        e83.upload_bytes(srv, f'滑块档案-{i + 1:02d}.md', (f'# pick {i}\n' * (i + 1)).encode(), cookie=ui)
    errors = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=e80.CHROMIUM, headless=True,
                                         args=['--no-sandbox', '--disable-dev-shm-usage'])

            def make_ctx(label, cookie, **opts):
                ctx = browser.new_context(**opts)
                e80.add_cookie(ctx, srv.base, cookie)

                def on_page(pg):
                    pg.on('pageerror', lambda e: errors.append(f'{label}:pageerror:{e}'))
                    pg.on('console', lambda m: errors.append(f'{label}:console:{m.text}') if m.type == 'error' else None)
                ctx.on('page', on_page)
                return ctx

            def boot(pg):
                pg.goto(srv.base, wait_until='domcontentloaded')
                pg.wait_for_function("() => window.__E145 && window.__feelPick && document.querySelector('#list .row')", timeout=20000)
                pg.wait_for_timeout(750)

            def open_share(pg):
                pg.evaluate("() => { const it = [...DB].find(x => !x.trashed && x.kind !== 'folder'); openShare([it.id]); }")
                pg.wait_for_function("() => document.querySelector('#drawerPanel .seg.is-glide .pick-glide') && document.querySelectorAll('#drawerPanel .pills.is-glide .pick-glide').length >= 2", timeout=6000)
                pg.wait_for_timeout(550)

            def align_err(pg, sel):
                return pg.evaluate("""(sel) => {
                  const c = document.querySelector(sel); if (!c) return {err: 999, why: 'missing ' + sel};
                  const g = c.querySelector(':scope > .pick-glide'); const on = c.querySelector('button.is-on'); if (!g || !on) return {err: 999, why: 'no glide/on'};
                  const gr = g.getBoundingClientRect(), or = on.getBoundingClientRect();
                  return { dx: Math.abs((gr.left + gr.width / 2) - (or.left + or.width / 2)), dy: Math.abs((gr.top + gr.height / 2) - (or.top + or.height / 2)),
                           dw: Math.abs(gr.width - or.width), dh: Math.abs(gr.height - or.height), bg: getComputedStyle(on).backgroundColor, gbg: getComputedStyle(g).backgroundColor };
                }""", sel)

            def t_static():
                html = (ROOT / 'index.html').read_text(encoding='utf-8')
                e80.eq(html.count('<script'), 59, 'inline scripts remain 59')
                for tok in ['window.__feelPick =', '.pick-glide', '.seg.is-glide > .pick-glide',
                            '.pills.is-glide > .pick-glide', '.help-tabs.is-glide > .pick-glide',
                            '@keyframes pickEnterFwd', '@keyframes pickEnterBack',
                            ':root[data-skin="brutal"] .seg.is-glide > .pick-glide{ background:var(--gold);',
                            ':root[data-anim="off"] .pick-glide{ display:none !important; }',
                            '.pills.is-glide > .pill.is-on{ background:transparent; border-color:transparent; box-shadow:none; }']:
                    e80.ok(tok in html, 'missing token: ' + tok)
                i = html.index('<style id="feel-20261229-style">'); j = html.index('</style>', i); css = html[i:j]
                e80.ok('transition:all' not in css.replace(' ', '') and 'will-change' not in css, 'no transition all / will-change')
                e80.ok('transition: transform var(--e148-dur-modal' in css and 'transform-origin:0 0' in css, 'glide uses transform transition only')
            test('静态契约：59 脚本不变、滑块样式与降级规则齐全、无全属性过渡 / 合成层提示', t_static)

            SAMPLER_SEG = """() => new Promise(resolve => {
              const sel = '#drawerPanel .seg[aria-label="分享权限"]';
              const c0 = document.querySelector(sel);
              const b0 = [...c0.querySelectorAll(':scope > button')];
              const on0 = c0.querySelector('button.is-on'); const g0 = c0.querySelector(':scope > .pick-glide');
              const tgt = b0.find(b => b.dataset.v === '可下载');
              const startLeft = g0.getBoundingClientRect().left, targetLeft = tgt.getBoundingClientRect().left;
              const frames = [], t0 = performance.now();
              const sample = () => {
                const c = document.querySelector(sel); const g = c && c.querySelector(':scope > .pick-glide'); const on = c && c.querySelector('button.is-on');
                if (g && on) { const gr = g.getBoundingClientRect(), or = on.getBoundingClientRect();
                  frames.push({ t: performance.now() - t0, left: gr.left, width: gr.width, onLeft: or.left, onW: or.width, text: on.textContent.trim(),
                                bg: getComputedStyle(on).backgroundColor, gbg: getComputedStyle(g).backgroundColor }); }
                if (performance.now() - t0 < 430) requestAnimationFrame(sample);
                else { const c2 = document.querySelector(sel); const g2 = c2.querySelector(':scope > .pick-glide'); const on2 = c2.querySelector('button.is-on');
                  const gr = g2.getBoundingClientRect(), or = on2.getBoundingClientRect();
                  resolve({ startLeft, targetLeft, frames, final: { left: gr.left, width: gr.width, onLeft: or.left, onW: or.width, text: on2.textContent.trim() },
                            state: window.__feelPick.state() }); }
              };
              tgt.click();
              requestAnimationFrame(sample);
            })"""

            def t_share_desktop():
                ctx = make_ctx('share', ui, viewport={'width': 1440, 'height': 900})
                pg = ctx.new_page(); boot(pg); open_share(pg)
                a = align_err(pg, '#drawerPanel .seg.is-glide')
                e80.ok(a['dx'] <= 1.2 and a['dy'] <= 1.2 and a['dw'] <= 1.2 and a['dh'] <= 1.2, 'seg initial glide aligned: %s' % a)
                e80.ok(a['bg'] == 'rgba(0, 0, 0, 0)' and 'rgba(0, 0, 0, 0)' not in a['gbg'], 'seg active bg moved to glide: %s' % a)
                for lab in ['访问次数上限', '访客留言']:
                    ap = align_err(pg, '#drawerPanel .pills.is-glide[aria-label="%s"]' % lab)
                    e80.ok(ap['dx'] <= 1.2 and ap['dy'] <= 1.2 and ap['dw'] <= 1.2 and ap['dh'] <= 1.2, '%s pills aligned: %s' % (lab, ap))
                    e80.ok(ap['bg'] == 'rgba(0, 0, 0, 0)' and 'rgba(0, 0, 0, 0)' not in ap['gbg'], '%s pill bg moved to glide: %s' % (lab, ap))
                pg.screenshot(path=str(SHOTS / 'share-rest-1440.png'))

                res = pg.evaluate(SAMPLER_SEG)
                e80.ok(res['targetLeft'] - res['startLeft'] > 40, 'target is to the right: %s → %s' % (res['startLeft'], res['targetLeft']))
                mid = [f for f in res['frames'] if res['startLeft'] + 4 < f['left'] < res['targetLeft'] - 4]
                e80.ok(len(mid) >= 2, 'seg glide passes intermediate positions: %s' % [(round(f['t']), round(f['left'], 1)) for f in res['frames'][:8]])
                fin = res['final']
                e80.ok(fin['text'] == '可下载' and abs(fin['left'] - fin['onLeft']) <= 1.2 and abs(fin['width'] - fin['onW']) <= 1.2,
                       'seg glide settles on active: %s' % fin)
                e80.ok(res['state']['last'] and res['state']['last']['kind'] == 'seg' and res['state']['last']['from'] == 0 and res['state']['last']['to'] == 1,
                       'seg state records 0→1: %s' % res['state']['last'])
                pg.wait_for_timeout(260)
                pg.screenshot(path=str(SHOTS / 'share-seg-download.png'))

                # 面板整块重绘后的 pills 滑块（7 天 → 30 天）
                res2 = pg.evaluate("""() => new Promise(resolve => {
                  const sel = '#drawerPanel .pills .pill[data-p="expiry"]';
                  const b0 = [...document.querySelectorAll(sel)]; const c0 = b0[0].parentElement; const g0 = c0.querySelector(':scope > .pick-glide');
                  const on0 = c0.querySelector('.pill.is-on'); const tgt = b0.find(b => b.dataset.v === '30 天');
                  const startLeft = g0.getBoundingClientRect().left, targetLeft = tgt.getBoundingClientRect().left;
                  const startW = g0.getBoundingClientRect().width, targetW = tgt.getBoundingClientRect().width;
                  const frames = [], t0 = performance.now();
                  const sample = () => {
                    const pills = [...document.querySelectorAll(sel)]; const c = pills.length ? pills[0].parentElement : null;
                    const g = c && c.querySelector(':scope > .pick-glide'); const on = c && c.querySelector('.pill.is-on');
                    if (g && on) { const gr = g.getBoundingClientRect(), or = on.getBoundingClientRect();
                      frames.push({ t: performance.now() - t0, left: gr.left, width: gr.width, onLeft: or.left, text: on.textContent.trim(), onW: or.width }); }
                    if (performance.now() - t0 < 430) requestAnimationFrame(sample);
                    else { const pills2 = [...document.querySelectorAll(sel)]; const c2 = pills2[0].parentElement; const g2 = c2.querySelector(':scope > .pick-glide'); const on2 = c2.querySelector('.pill.is-on');
                      const gr = g2.getBoundingClientRect(), or = on2.getBoundingClientRect();
                      resolve({ startLeft, targetLeft, startW, targetW, frames, final: { left: gr.left, width: gr.width, onLeft: or.left, text: on2.textContent.trim(), onW: or.width }, state: window.__feelPick.state() }); }
                  };
                  tgt.click();
                  requestAnimationFrame(sample);
                })""")
                e80.ok(res2['targetLeft'] - res2['startLeft'] > 20, 'expiry target right of start: %.1f → %.1f' % (res2['startLeft'], res2['targetLeft']))
                mid2 = [f for f in res2['frames'] if res2['startLeft'] + 2 < f['left'] < res2['targetLeft'] - 2]
                e80.ok(len(mid2) >= 2, 'pill glide passes intermediate positions: %s' % [(round(f['t']), round(f['left'], 1)) for f in res2['frames'][:8]])
                fin2 = res2['final']
                e80.ok(fin2['text'] == '30 天' and abs(fin2['left'] - fin2['onLeft']) <= 1.2 and abs(fin2['width'] - fin2['onW']) <= 1.2, 'pill glide settles on 30 天: %s' % fin2)
                e80.ok(res2['state']['last'] and res2['state']['last']['kind'] == 'pills' and res2['state']['last']['from'] == 1 and res2['state']['last']['to'] == 2,
                       'pill state records 1→2: %s' % res2['state']['last'])
                fw = [f['width'] for f in res2['frames']]
                e80.ok(abs(fw[0] - res2['startW']) <= 1.8, 'pill glide starts at source width (no width jump): %s → %s' % (res2['startW'], fw[0]))
                e80.ok(abs(fw[-1] - res2['targetW']) <= 1.2, 'pill glide ends at target width: %s → %s' % (res2['targetW'], fw[-1]))
                e80.ok(any(res2['startW'] + 0.6 < w < res2['targetW'] - 0.6 for w in fw), 'pill glide width morphs smoothly via scale: %s' % [round(w, 1) for w in fw[::3]])
                pg.screenshot(path=str(SHOTS / 'share-pills-30d.png'))

                # 中途打断：7 天 → 30 天进行到约 1/3 时立刻改选 30 天（先点 7 天再点 30 天，验证从当前视觉位置续滑而非跳回旧选中项）
                res_int = pg.evaluate("""() => new Promise(resolve => {
                  const sel = '#drawerPanel .pills .pill[data-p="expiry"]';
                  const b7 = [...document.querySelectorAll(sel)].find(b => b.dataset.v === '7 天'); b7.click();
                  setTimeout(() => {
                    const pills = [...document.querySelectorAll(sel)]; const c = pills[0].parentElement; const g = c.querySelector(':scope > .pick-glide');
                    const before = g.getBoundingClientRect(); const slot30 = pills.find(b => b.dataset.v === '30 天').getBoundingClientRect();
                    pills.find(b => b.dataset.v === '30 天').click();
                    const frames = [], t0 = performance.now();
                    const sample = () => {
                      const ps = [...document.querySelectorAll(sel)]; const cc = ps.length ? ps[0].parentElement : null; const gg = cc && cc.querySelector(':scope > .pick-glide'); const on = cc && cc.querySelector('.pill.is-on');
                      if (gg && on) { const gr = gg.getBoundingClientRect(); frames.push({ t: performance.now() - t0, left: gr.left, width: gr.width, text: on.textContent.trim(), onLeft: on.getBoundingClientRect().left }); }
                      if (performance.now() - t0 < 430) requestAnimationFrame(sample);
                      else { const ps2 = [...document.querySelectorAll(sel)]; const cc2 = ps2[0].parentElement; const gg2 = cc2.querySelector(':scope > .pick-glide'); const on2 = cc2.querySelector('.pill.is-on'); const gr = gg2.getBoundingClientRect();
                        resolve({ before: { left: before.left, width: before.width }, slot30: { left: slot30.left }, frames, final: { left: gr.left, onLeft: on2.getBoundingClientRect().left, text: on2.textContent.trim() }, state: window.__feelPick.state() }); }
                    };
                    requestAnimationFrame(sample);
                  }, 78);
                })""")
                f0 = res_int['frames'][0]
                e80.ok(abs(f0['left'] - res_int['before']['left']) <= 14, 'interrupted glide continues from in-flight position: before=%s first=%s slot30=%s' % (round(res_int['before']['left'], 1), round(f0['left'], 1), round(res_int['slot30']['left'], 1)))
                e80.ok(abs(f0['left'] - res_int['slot30']['left']) > 6, 'interrupted glide does not jump to previous target slot: first=%s slot30=%s' % (round(f0['left'], 1), round(res_int['slot30']['left'], 1)))
                e80.ok(res_int['final']['text'] == '30 天' and abs(res_int['final']['left'] - res_int['final']['onLeft']) <= 1.2, 'interrupted glide settles on latest choice: %s' % res_int['final'])
                ctx.close()
            test('桌面分享设置：seg 权限与 pills 有效期滑块从旧选中项滑到新项并精确落位，重绘后仍滑动', t_share_desktop)

            def t_share_brutal():
                ctx = make_ctx('brutal', ui, viewport={'width': 1440, 'height': 900})
                pg = ctx.new_page(); boot(pg)
                pg.evaluate("() => { document.documentElement.dataset.skin = 'brutal'; const it = [...DB].find(x => !x.trashed && x.kind !== 'folder'); openShare([it.id]); }")
                pg.wait_for_function("() => document.querySelector('#drawerPanel .seg.is-glide .pick-glide')", timeout=5000)
                pg.wait_for_timeout(550)
                got = pg.evaluate("""() => { const c=document.querySelector('#drawerPanel .seg.is-glide'); const g=c.querySelector(':scope > .pick-glide'); const on=c.querySelector('button.is-on');
                  return { gbg:getComputedStyle(g).backgroundColor, gold:getComputedStyle(document.documentElement).getPropertyValue('--gold').trim(), bg:getComputedStyle(on).backgroundColor, radius:getComputedStyle(g).borderRadius, dy:Math.abs(g.getBoundingClientRect().top-on.getBoundingClientRect().top) }; }""")
                e80.ok(got['bg'] == 'rgba(0, 0, 0, 0)' and got['gbg'] != 'rgba(0, 0, 0, 0)' and got['gold'] != '', 'brutal seg glide gold visible: %s' % got)
                e80.ok(got['radius'] in ('0px', '0%'), 'brutal seg glide squared: %s' % got)
                e80.ok(got['dy'] <= 1.2, 'brutal seg glide aligned: %s' % got)
                pg.screenshot(path=str(SHOTS / 'share-seg-brutal.png'))
                ctx.close()
            test('印刷粗野皮肤：seg 滑块取金色填充、直角、与激活项对齐', t_share_brutal)

            def t_help_tabs():
                ctx = make_ctx('help', ui, viewport={'width': 1440, 'height': 900})
                pg = ctx.new_page(); boot(pg)
                pg.evaluate("() => openHelp('guide')")
                pg.wait_for_function("() => document.querySelectorAll('#drawerPanel .help-tabs.is-glide .pick-glide').length === 1", timeout=5000)
                pg.wait_for_timeout(420)
                a0 = align_err(pg, '#drawerPanel .help-tabs.is-glide')
                e80.ok(a0['dx'] <= 1.2 and a0['dy'] <= 1.2 and a0['dw'] <= 1.2 and a0['dh'] <= 1.2, 'help-tabs initial glide aligned: %s' % a0)
                e80.ok(a0['bg'] == 'rgba(0, 0, 0, 0)' and 'rgba(0, 0, 0, 0)' not in a0['gbg'], 'help-tab bg moved to glide: %s' % a0)
                pg.screenshot(path=str(SHOTS / 'help-guide-rest.png'))

                res = pg.evaluate("""() => new Promise(resolve => {
                  const tabs0 = document.querySelector('#drawerPanel .help-tabs');
                  const g0 = tabs0.querySelector(':scope > .pick-glide');
                  const target = tabs0.querySelector('.help-tab[data-v="settings"]');
                  const startLeft = g0.getBoundingClientRect().left, targetLeft = target.getBoundingClientRect().left;
                  const frames = [], t0 = performance.now(); let earlyBody = null, earlyAnim = '';
                  const sample = () => {
                    const tabs = document.querySelector('#drawerPanel .help-tabs'); const g = tabs && tabs.querySelector(':scope > .pick-glide'); const on = tabs && tabs.querySelector('.help-tab.is-on');
                    const body = tabs && tabs.nextElementSibling;
                    if (g && on) { const gr = g.getBoundingClientRect();
                      frames.push({ t: performance.now() - t0, left: gr.left, width: gr.width, text: on.textContent.trim() });
                      if (!earlyBody && body) { earlyBody = body.className; earlyAnim = getComputedStyle(body).animationName; } }
                    if (performance.now() - t0 < 460) requestAnimationFrame(sample);
                    else { const tabs2 = document.querySelector('#drawerPanel .help-tabs'); const g2 = tabs2.querySelector(':scope > .pick-glide'); const on2 = tabs2.querySelector('.help-tab.is-on'); const gr = g2.getBoundingClientRect(), or = on2.getBoundingClientRect(); const body2 = tabs2.nextElementSibling;
                      resolve({ startLeft, targetLeft, frames, earlyBody, earlyAnim, final: { left: gr.left, onLeft: or.left, text: on2.textContent.trim() }, finalBody: body2 ? body2.className : '', state: window.__feelPick.state() }); }
                  };
                  target.click();
                  requestAnimationFrame(sample);
                })""")
                mid = [f for f in res['frames'] if res['startLeft'] + 4 < f['left'] < res['targetLeft'] - 4]
                e80.ok(res['targetLeft'] - res['startLeft'] > 60 and len(mid) >= 2, 'help-tab glide passes intermediate positions: %s' % [(round(f['t']), round(f['left'], 1)) for f in res['frames'][:8]])
                fin = res['final']
                e80.ok(fin['text'] == '偏好设置' and abs(fin['left'] - fin['onLeft']) <= 1.2, 'help-tab glide settles on 偏好设置: %s' % fin)
                e80.ok('pick-enter-fwd' in (res['earlyBody'] or '') and res['earlyAnim'] == 'pickEnterFwd', 'forward panel entrance on settings: %s / %s' % (res['earlyBody'], res['earlyAnim']))
                e80.ok('pick-enter-fwd' not in (res['finalBody'] or '') and 'pick-enter-back' not in (res['finalBody'] or ''), 'panel entrance class cleaned: %s' % res['finalBody'])
                e80.ok(res['state']['last'] and res['state']['last']['kind'] == 'tabs' and res['state']['last']['from'] == 0 and res['state']['last']['to'] == 2, 'tabs state 0→2: %s' % res['state']['last'])
                pg.wait_for_timeout(180)
                pg.screenshot(path=str(SHOTS / 'help-settings-rest.png'))

                # 回退到「快捷键」：内容从左侧滑入
                res2 = pg.evaluate("""() => new Promise(resolve => {
                  const tabs0 = document.querySelector('#drawerPanel .help-tabs');
                  const target = tabs0.querySelector('.help-tab[data-v="keys"]');
                  const t0 = performance.now(); let earlyBody = null, earlyAnim = ''; let frames = 0;
                  const sample = () => {
                    const tabs = document.querySelector('#drawerPanel .help-tabs');
                    const body = tabs && tabs.nextElementSibling;
                    if (!earlyBody && body) { earlyBody = body.className; earlyAnim = getComputedStyle(body).animationName; }
                    if (performance.now() - t0 < 320) requestAnimationFrame(sample);
                    else { const tabs2 = document.querySelector('#drawerPanel .help-tabs'); const g2 = tabs2.querySelector(':scope > .pick-glide'); const on2 = tabs2.querySelector('.help-tab.is-on'); const gr = g2.getBoundingClientRect(), or = on2.getBoundingClientRect();
                      resolve({ earlyBody, earlyAnim, finalLeft: gr.left, onLeft: or.left, text: on2.textContent.trim(), finalBody: tabs2.nextElementSibling ? tabs2.nextElementSibling.className : '', state: window.__feelPick.state() }); }
                  };
                  target.click();
                  requestAnimationFrame(sample);
                })""")
                e80.ok('pick-enter-back' in (res2['earlyBody'] or '') and res2['earlyAnim'] == 'pickEnterBack', 'back panel entrance on keys: %s / %s' % (res2['earlyBody'], res2['earlyAnim']))
                e80.ok(res2['text'] == '快捷键' and abs(res2['finalLeft'] - res2['onLeft']) <= 1.2, 'help-tab back settle: %s' % res2)
                e80.ok('pick-enter-back' not in (res2['finalBody'] or '') and res2['state']['last']['from'] == 2 and res2['state']['last']['to'] == 1, 'back cleanup/state: %s' % res2['state']['last'])

                # 偏好设置里的 seg（列表密度 舒适 → 紧凑）也走滑块
                pg.click('#drawerPanel .help-tab[data-v="settings"]'); pg.wait_for_timeout(420)
                dens = align_err(pg, '#drawerPanel .seg.is-glide')
                e80.ok(dens['dx'] <= 1.2 and dens['dy'] <= 1.2 and dens['dw'] <= 1.2 and dens['dh'] <= 1.2, 'settings seg initial aligned: %s' % dens)
                res3 = pg.evaluate("""() => new Promise(resolve => {
                  const c0 = [...document.querySelectorAll('#drawerPanel .seg.is-glide')].find(c => c.querySelector('button[data-v="compact"]'));
                  const g0 = c0.querySelector(':scope > .pick-glide'); const startLeft = g0.getBoundingClientRect().left;
                  const tgt = c0.querySelector('button[data-v="compact"]'); const targetLeft = tgt.getBoundingClientRect().left;
                  const frames = [], t0 = performance.now();
                  const sample = () => {
                    const c = [...document.querySelectorAll('#drawerPanel .seg.is-glide')].find(c => c.querySelector('button[data-v="compact"]'));
                    const g = c && c.querySelector(':scope > .pick-glide'); const on = c && c.querySelector('button.is-on');
                    if (g && on) { const gr = g.getBoundingClientRect(), or = on.getBoundingClientRect(); frames.push({ t: performance.now() - t0, left: gr.left, onLeft: or.left, text: on.textContent.trim() }); }
                    if (performance.now() - t0 < 420) requestAnimationFrame(sample);
                    else { const c2 = [...document.querySelectorAll('#drawerPanel .seg.is-glide')].find(c => c.querySelector('button[data-v="compact"]')); const g2 = c2.querySelector(':scope > .pick-glide'); const on2 = c2.querySelector('button.is-on'); const gr = g2.getBoundingClientRect(), or = on2.getBoundingClientRect();
                      resolve({ startLeft, targetLeft, frames, final: { left: gr.left, onLeft: or.left, text: on2.textContent.trim() }, state: window.__feelPick.state() }); }
                  };
                  tgt.click();
                  requestAnimationFrame(sample);
                })""")
                mid3 = [f for f in res3['frames'] if res3['startLeft'] + 3 < f['left'] < res3['targetLeft'] - 3]
                e80.ok(res3['targetLeft'] - res3['startLeft'] > 20 and len(mid3) >= 2, 'settings seg slides: %.1f→%.1f %s' % (res3['startLeft'], res3['targetLeft'], [(round(f['t']), round(f['left'], 1)) for f in res3['frames'][:7]]))
                e80.ok(res3['final']['text'] == '紧凑' and abs(res3['final']['left'] - res3['final']['onLeft']) <= 1.2, 'settings seg settle: %s' % res3['final'])
                e80.ok(res3['state']['last']['kind'] == 'seg' and res3['state']['last']['from'] == 0 and res3['state']['last']['to'] == 1, 'settings seg state: %s' % res3['state']['last'])
                ctx.close()
            test('帮助设置：help-tabs 滑块 + 内容方向入场，偏好设置 seg 滑块与降级清理', t_help_tabs)

            def t_mobile():
                ctx = make_ctx('mobile', ui, viewport={'width': 390, 'height': 844})
                pg = ctx.new_page(); boot(pg); open_share(pg)
                ov = pg.evaluate("() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth })")
                e80.ok(ov['sw'] <= ov['iw'] + 1, 'no horizontal overflow on mobile: %s' % ov)
                a = align_err(pg, '#drawerPanel .seg.is-glide')
                e80.ok(a['dx'] <= 1.2 and a['dy'] <= 1.2 and a['dw'] <= 1.2 and a['dh'] <= 1.2, 'mobile seg aligned: %s' % a)
                ap = align_err(pg, '#drawerPanel .pills.is-glide[aria-label="访客留言"]')
                e80.ok(ap['dx'] <= 1.2 and ap['dy'] <= 1.2 and ap['dw'] <= 1.2 and ap['dh'] <= 1.2, 'mobile pills aligned: %s' % ap)
                res = pg.evaluate("""() => new Promise(resolve => {
                  const sel = '#drawerPanel .pills .pill[data-p="expiry"]';
                  const b0 = [...document.querySelectorAll(sel)]; const c0 = b0[0].parentElement; const g0 = c0.querySelector(':scope > .pick-glide'); const tgt = b0.find(b => b.dataset.v === '永久有效');
                  const startLeft = g0.getBoundingClientRect().left, targetLeft = tgt.getBoundingClientRect().left;
                  const frames = [], t0 = performance.now();
                  const sample = () => {
                    const pills = [...document.querySelectorAll(sel)]; const c = pills.length ? pills[0].parentElement : null; const g = c && c.querySelector(':scope > .pick-glide'); const on = c && c.querySelector('.pill.is-on');
                    if (g && on) { const gr = g.getBoundingClientRect(), or = on.getBoundingClientRect(); frames.push({ t: performance.now() - t0, left: gr.left, width: gr.width, onLeft: or.left, text: on.textContent.trim(), onW: or.width }); }
                    if (performance.now() - t0 < 430) requestAnimationFrame(sample);
                    else { const pills2 = [...document.querySelectorAll(sel)]; const c2 = pills2[0].parentElement; const g2 = c2.querySelector(':scope > .pick-glide'); const on2 = c2.querySelector('.pill.is-on'); const gr = g2.getBoundingClientRect(), or = on2.getBoundingClientRect();
                      resolve({ startLeft, targetLeft, frames, final: { left: gr.left, onLeft: or.left, text: on2.textContent.trim(), width: gr.width, onW: or.width } }); }
                  };
                  tgt.click();
                  requestAnimationFrame(sample);
                })""")
                mid = [f for f in res['frames'] if res['startLeft'] + 2 < f['left'] < res['targetLeft'] - 2]
                e80.ok(res['targetLeft'] - res['startLeft'] > 20 and len(mid) >= 2, 'mobile pill glide intermediate: %.1f→%.1f %s' % (res['startLeft'], res['targetLeft'], [(round(f['t']), round(f['left'], 1)) for f in res['frames'][:8]]))
                e80.ok(res['final']['text'] == '永久有效' and abs(res['final']['left'] - res['final']['onLeft']) <= 1.2 and abs(res['final']['width'] - res['final']['onW']) <= 1.2, 'mobile pill settles: %s' % res['final'])
                pg.wait_for_timeout(200)
                pg.screenshot(path=str(SHOTS / 'share-mobile-390.png'))
                ctx.close()
            test('手机 390：分享面板 seg/pills 滑块同样滑动落位，无横向溢出', t_mobile)

            def t_fallbacks():
                ctx = make_ctx('reduced', ui, viewport={'width': 1440, 'height': 900}, reduced_motion='reduce')
                pg = ctx.new_page(); boot(pg)
                pg.evaluate("() => { const it = [...DB].find(x => !x.trashed && x.kind !== 'folder'); openShare([it.id]); }")
                pg.wait_for_function("() => document.querySelector('#drawerPanel .seg button.is-on')", timeout=5000)
                pg.wait_for_timeout(400)
                got = pg.evaluate("""() => { const c=document.querySelector('#drawerPanel .seg'); const on=c.querySelector('button.is-on');
                  return { glides: document.querySelectorAll('.is-glide').length, spans: document.querySelectorAll('.pick-glide').length, bg: getComputedStyle(on).backgroundColor, st: window.__feelPick.state() }; }""")
                e80.ok(got['glides'] == 0 and got['spans'] == 0, 'reduced motion no glide: %s' % got)
                e80.ok(got['bg'] != 'rgba(0, 0, 0, 0)' and got['st']['off'] is True, 'reduced motion native active bg restored: %s' % got)
                pg.click('#drawerPanel .seg[aria-label="分享权限"] button[data-v="可下载"]')
                pg.wait_for_function("() => { const c=document.querySelector('#drawerPanel .seg'); const on=c.querySelector('button.is-on'); return on && on.textContent.trim()==='可下载'; }", timeout=4000)
                pg.wait_for_timeout(200)
                pg2 = pg.evaluate("() => { const c=document.querySelector('#drawerPanel .seg'); const on=c.querySelector('button.is-on'); return { spans: document.querySelectorAll('.pick-glide').length, bg: getComputedStyle(on).backgroundColor }; }")
                e80.ok(pg2['spans'] == 0 and pg2['bg'] != 'rgba(0, 0, 0, 0)', 'reduced motion click keeps native state: %s' % pg2)
                ctx.close()

                ctx = make_ctx('animoff', ui, viewport={'width': 1440, 'height': 900})
                pg = ctx.new_page(); boot(pg); open_share(pg)
                before = pg.evaluate("() => ({ glides: document.querySelectorAll('.is-glide').length, spans: document.querySelectorAll('.pick-glide').length })")
                e80.ok(before['glides'] >= 4 and before['spans'] >= 4, 'glides active before data-anim off: %s' % before)
                pg.evaluate("() => { document.documentElement.dataset.anim = 'off'; }")
                pg.wait_for_timeout(160)
                off = pg.evaluate("""() => { const c=document.querySelector('#drawerPanel .seg'); const on=c.querySelector('button.is-on');
                  return { glides: document.querySelectorAll('.is-glide').length, spans: document.querySelectorAll('.pick-glide').length, bg: getComputedStyle(on).backgroundColor, st: window.__feelPick.state() }; }""")
                e80.ok(off['glides'] == 0 and off['spans'] == 0, 'data-anim=off tears down glide: %s' % off)
                e80.ok(off['bg'] != 'rgba(0, 0, 0, 0)' and off['st']['off'] is True, 'data-anim=off restores native bg: %s' % off)
                pg.evaluate("() => { delete document.documentElement.dataset.anim; }")
                pg.wait_for_timeout(260)
                on = pg.evaluate("""() => { const c=document.querySelector('#drawerPanel .seg'); const on=c.querySelector('button.is-on'); const g=c.querySelector(':scope > .pick-glide');
                  if (!g) return { glides: document.querySelectorAll('.is-glide').length, spans: document.querySelectorAll('.pick-glide').length };
                  const gr=g.getBoundingClientRect(), or=on.getBoundingClientRect();
                  return { glides: document.querySelectorAll('.is-glide').length, spans: document.querySelectorAll('.pick-glide').length, bg: getComputedStyle(on).backgroundColor, dx: Math.abs(gr.left-or.left), dw: Math.abs(gr.width-or.width), st: window.__feelPick.state() }; }""")
                e80.ok(on['glides'] >= 4 and on['spans'] >= 4 and on['bg'] == 'rgba(0, 0, 0, 0)' and on.get('dx', 9) <= 1.2 and on.get('dw', 9) <= 1.2, 're-enabled rebuilds glide aligned: %s' % on)
                ctx.close()
            test('降级：reduced-motion 不挂载滑块并保留原生激活底色；data-anim=off 即时拆除，恢复后重建', t_fallbacks)

            e80.ok(not errors, 'console/page errors: %s' % errors[:5])
            browser.close()
    finally:
        srv.stop()
    ok_n = sum(1 for _, ok, _ in results if ok)
    print('\n%d/%d passed' % (ok_n, len(results)))
    for name, ok, err in results:
        if not ok: print('FAIL', name, '\n ', err)
    raise SystemExit(0 if ok_n == len(results) else 1)


if __name__ == '__main__':
    main()