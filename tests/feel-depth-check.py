#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""空态卷宗景深与网格光斑皮肤色验收（Playwright / Chromium，隔离临时服务器）。
运行：/opt/python3.12/bin/python3 tests/feel-depth-check.py
覆盖：静态契约、空态卷宗 3D 指针倾斜 / 追光 / 离开回位、reduced-motion 与 data-anim=off 降级、
      网格卡片光斑随皮肤 --seal 变化、0 console/page error。
"""
import importlib.util, re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / '.tasks' / 'feel-depth' / 'shots'; SHOTS.mkdir(parents=True, exist_ok=True)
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
    srv = e83.Server(prefix='depth', extra_cfg={'quotaGB': 0.2}); srv.start()
    admin = e83.login_cookie(srv, {'user': 'admin', 'token': srv.token})
    empty = e83.create_member(srv, admin, 'depth-empty@example.com', 'editor', 'depth-empty-pass-12345')
    ui = e83.create_member(srv, admin, 'depth-ui@example.com', 'editor', 'depth-ui-pass-12345')
    for i in range(6):
        e83.upload_bytes(srv, f'景深档案-{i + 1:02d}.md', (f'# depth {i}\n' * (i + 1)).encode(), cookie=ui)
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

            def open_empty(pg):
                pg.goto(srv.base, wait_until='domcontentloaded')
                pg.wait_for_function("() => window.__E145 && window.__feelFolio && document.querySelector('#list .e52-folio')", timeout=20000)
                pg.wait_for_timeout(850)

            def ang(v):
                m = re.search(r'(-?\d+(?:\.\d+)?)deg', v or '')
                return float(m.group(1)) if m else None

            def t_static():
                html = (ROOT / 'index.html').read_text(encoding='utf-8')
                e80.eq(html.count('<script'), 59, 'inline scripts remain 59')
                for tok in ['--folio-rx', '--folio-ry', '--folio-mx', 'window.__feelFolio =', 'tilt 6° / scale 1.02',
                            '#list.grid .tile::after', 'color-mix(in oklab, var(--seal) 18%, transparent)',
                            'transform:rotate(-1.6deg) !important', '#list .e52-folio::after{ display:none !important; }']:
                    e80.ok(tok in html, 'missing token: ' + tok)
                i = html.index('<style id="feel-20261229-style">'); j = html.index('</style>', i); css = html[i:j]
                e80.ok('transition:all' not in css.replace(' ', '') and 'will-change' not in css, 'no transition all / will-change')
                e80.ok('@keyframes feelFolioIn' in css and 'perspective(900px)' in css and 'rotateX(var(--folio-rx, 0deg))' in css, 'folio 3D transform present')
            test('静态契约：59 脚本不变、卷宗景深与网格皮肤光斑样式齐全、无全属性过渡 / 合成层提示', t_static)

            def t_folio_desktop():
                ctx = make_ctx('folio', empty, viewport={'width': 1440, 'height': 900})
                pg = ctx.new_page(); open_empty(pg)
                folio = pg.locator('#list .e52-folio').first
                b0 = folio.bounding_box(); ok0 = folio.evaluate("""el => ({tf: getComputedStyle(el).transform, afterOp: getComputedStyle(el, '::after').opacity,
                    stamp: getComputedStyle(el.querySelector('.e52-folio-stamp')).transform, vars: {
                      rx: el.style.getPropertyValue('--folio-rx'), ry: el.style.getPropertyValue('--folio-ry')}})""")
                e80.ok(ok0['tf'] != 'none' and ('matrix(' in ok0['tf'] or 'matrix3d' in ok0['tf']), 'initial tilted transform: ' + ok0['tf'])
                e80.ok(ok0['afterOp'] == '0' and not ok0['vars']['rx'], 'rest state clean: %s' % ok0)
                pg.screenshot(path=str(SHOTS / 'folio-rest-1440.png'))
                # 悬停到卷宗右上象限：向右上倾斜 + 追光 + 印章/图标响应
                pg.mouse.move(b0['x'] + b0['width'] * 0.80, b0['y'] + b0['height'] * 0.25); pg.wait_for_timeout(360)
                got = folio.evaluate("""el => ({st: window.__feelFolio.state(), tf: getComputedStyle(el).transform, afterOp: getComputedStyle(el, '::after').opacity,
                    stamp: getComputedStyle(el.querySelector('.e52-folio-stamp')).transform, icon: getComputedStyle(el.querySelector('.e52-folio-art svg')).transform})""")
                b1 = folio.bounding_box()
                e80.ok(got['st']['active'], 'folio active: %s' % got['st'])
                ry = ang(got['st']['ry']); rx = ang(got['st']['rx'])
                e80.ok(ry is not None and 3.5 <= ry <= 6.1, 'tilt Y toward right: %s' % got['st'])
                e80.ok(rx is not None and 2.0 <= rx <= 6.1, 'tilt X toward top: %s' % got['st'])
                e80.ok(got['st']['mx'].endswith('%') and got['st']['mx'].startswith('80'), 'sheen x: %s' % got['st'])
                e80.ok(got['st']['mx'] and got['st']['mx'] != '50.0%', 'sheen follows pointer')
                e80.ok(got['afterOp'] == '1', 'folio after sheen visible: ' + got['afterOp'])
                e80.ok(got['stamp'] != 'none' and got['icon'] != 'none', 'stamp & icon respond: %s / %s' % (got['stamp'], got['icon']))
                e80.ok(got['tf'] != ok0['tf'] and 'matrix3d' in got['tf'], '3D transform changed on tilt: ' + got['tf'])
                e80.ok(b1['width'] > b0['width'] * 1.008 and b1['height'] > b0['height'] * 1.008, 'scale 1.02 visible: %.1f→%.1f' % (b0['width'], b1['width']))
                pg.screenshot(path=str(SHOTS / 'folio-tilt-1440.png'))
                # 离开后清除变量并平滑回位
                pg.mouse.move(900, 820); pg.wait_for_timeout(500)
                back = folio.evaluate("""el => ({st: window.__feelFolio.state(), tf: getComputedStyle(el).transform, afterOp: getComputedStyle(el, '::after').opacity,
                    rx: el.style.getPropertyValue('--folio-rx'), mx: el.style.getPropertyValue('--folio-mx')})""")
                b2 = folio.bounding_box()
                e80.ok(not back['st']['active'] and not back['rx'] and not back['mx'], 'folio vars cleared: %s' % back)
                e80.ok(back['afterOp'] == '0', 'sheen hidden after leave: ' + back['afterOp'])
                e80.ok(abs(b2['width'] - b0['width']) < 1.2 and abs(b2['x'] - b0['x']) < 1.2, 'folio returns to rest box: %.1f / %.1f' % (b2['width'], b2['x']))
                ctx.close()
            test('桌面空态：卷宗指针 3D 倾斜 ±6°、scale 1.02、追光与印章/图标联动，离开清除变量回位', t_folio_desktop)

            def t_folio_fallbacks():
                ctx = make_ctx('folio-reduce', empty, viewport={'width': 1440, 'height': 900}, reduced_motion='reduce')
                pg = ctx.new_page(); open_empty(pg)
                folio = pg.locator('#list .e52-folio').first; b = folio.bounding_box()
                tf0 = folio.evaluate("el => ({tf: getComputedStyle(el).transform, after: getComputedStyle(el, '::after').display})")
                pg.mouse.move(b['x'] + b['width'] * 0.8, b['y'] + b['height'] * 0.25); pg.wait_for_timeout(320)
                r = folio.evaluate("el => ({st: window.__feelFolio.state(), tf: getComputedStyle(el).transform, after: getComputedStyle(el, '::after').display, rx: el.style.getPropertyValue('--folio-rx')})")
                e80.ok(not r['st']['active'] and not r['rx'], 'reduced motion no tilt vars: %s' % r)
                e80.ok(r['tf'] == tf0['tf'] and 'matrix3d' not in r['tf'], 'reduced motion static base rotate: %s' % r['tf'])
                e80.ok(r['after'] == 'none', 'reduced motion sheen hidden: %s' % r)
                ctx.close()
                ctx = make_ctx('folio-off', empty, viewport={'width': 1440, 'height': 900})
                pg = ctx.new_page(); open_empty(pg)
                folio = pg.locator('#list .e52-folio').first; b = folio.bounding_box()
                pg.mouse.move(b['x'] + b['width'] * 0.8, b['y'] + b['height'] * 0.25); pg.wait_for_timeout(320)
                e80.ok(folio.evaluate("() => window.__feelFolio.state().active"), 'tilt active before anim off')
                pg.evaluate("() => { document.documentElement.dataset.anim = 'off'; }"); pg.wait_for_timeout(150)
                off = folio.evaluate("el => ({st: window.__feelFolio.state(), tf: getComputedStyle(el).transform, after: getComputedStyle(el, '::after').display, rx: el.style.getPropertyValue('--folio-rx')})")
                e80.ok(not off['st']['active'] and not off['rx'] and off['after'] == 'none' and 'matrix3d' not in off['tf'], 'data-anim=off resets tilt: %s' % off)
                ctx.close()
            test('降级：reduced-motion 与 data-anim=off 下卷宗不倾斜、追光隐藏、变量立即清除', t_folio_fallbacks)

            def t_tile_spotlight():
                ctx = make_ctx('tile', ui, viewport={'width': 1440, 'height': 900})
                pg = ctx.new_page(); pg.goto(srv.base, wait_until='domcontentloaded')
                pg.wait_for_function("() => window.__E145 && document.querySelector('#list .row')", timeout=20000)
                pg.wait_for_timeout(800)
                pg.click('#viewGrid'); pg.wait_for_function("() => document.querySelectorAll('#list .tile').length >= 6", timeout=10000)
                tile = pg.locator('#list .tile').nth(1); b = tile.bounding_box()
                pg.mouse.move(b['x'] + b['width'] * 0.72, b['y'] + b['height'] * 0.35); pg.wait_for_timeout(360)
                lite = pg.evaluate("""() => { const t=document.querySelectorAll('#list .tile')[1], cs=getComputedStyle(t,'::after');
                  return {bg: cs.backgroundImage, op: cs.opacity, mx: t.style.getPropertyValue('--e83-mx')}; }""")
                e80.ok('radial-gradient' in lite['bg'] and lite['op'] == '1' and lite['mx'].endswith('%'), 'tile spotlight active: %s' % lite)
                e80.ok('196, 116, 78' not in lite['bg'] and ('oklab' in lite['bg'] or 'rgba' in lite['bg']), 'tile spotlight uses skin color: ' + lite['bg'])
                pg.screenshot(path=str(SHOTS / 'tile-spotlight-paper.png'))
                pg.evaluate("() => window.__E145.setTheme('glass')"); pg.wait_for_timeout(1100)
                tile2 = pg.locator('#list .tile').nth(1); b2 = tile2.bounding_box()
                pg.mouse.move(b2['x'] + b2['width'] * 0.72, b2['y'] + b2['height'] * 0.35); pg.wait_for_timeout(360)
                dark = pg.evaluate("""() => { const t=document.querySelectorAll('#list .tile')[1]; return getComputedStyle(t,'::after').backgroundImage; }""")
                e80.ok('radial-gradient' in dark and dark != lite['bg'], 'tile spotlight varies by skin: %s vs %s' % (dark[:80], lite['bg'][:80]))
                pg.screenshot(path=str(SHOTS / 'tile-spotlight-glass.png'))
                ctx.close()
            test('网格卡片：光斑改取各皮肤 --seal（纸本 vs 液态玻璃背景不同、非固定红棕），悬停仍可见', t_tile_spotlight)

            e80.eq(errors, [], 'console/page errors: %s' % errors[:3])
        print(f'\n景深与光斑层：{sum(1 for _, ok, _ in results if ok)}/{len(results)} 通过；截图 {SHOTS}')
        if not all(ok for _, ok, _ in results): raise SystemExit(1)
    finally:
        try: srv.stop()
        except Exception: pass


if __name__ == '__main__':
    main()
