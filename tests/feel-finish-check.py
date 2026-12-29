#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""触感与光泽收尾层验收（Playwright / Chromium，隔离临时服务器）。
运行：/opt/python3.12/bin/python3 tests/feel-finish-check.py
覆盖：样式单例与动效性能约束、桌面文件行/存储卡指针追光、图标按钮按压缩放、
      主按钮悬停扫光与皮肤差异、reduced-motion 与 data-anim=off 降级、手机 390 无溢出、0 报错。
"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / '.tasks' / 'feel-finish' / 'shots'; SHOTS.mkdir(parents=True, exist_ok=True)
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
    srv = e83.Server(prefix='feel', extra_cfg={'quotaGB': 0.2}); srv.start()
    admin = e83.login_cookie(srv, {'user': 'admin', 'token': srv.token})
    ui_c = e83.create_member(srv, admin, 'feel-ui@example.com', 'editor', 'feel-ui-pass-12345')
    for i in range(8):
        e83.upload_bytes(srv, f'触感档案-{i + 1:02d}.md', (f'# feel {i}\n' * (i % 3 + 1)).encode(), cookie=ui_c)
    browser = None
    errors = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=e80.CHROMIUM, headless=True,
                                         args=['--no-sandbox', '--disable-dev-shm-usage'])

            def make_ctx(label, **opts):
                ctx = browser.new_context(**opts)
                e80.add_cookie(ctx, srv.base, ui_c)

                def on_page(pg):
                    pg.on('pageerror', lambda e: errors.append(f'{label}:pageerror:{e}'))
                    pg.on('console', lambda m: errors.append(f'{label}:console:{m.text}') if m.type == 'error' else None)
                ctx.on('page', on_page)
                return ctx

            def ready(pg):
                pg.goto(srv.base, wait_until='domcontentloaded')
                pg.wait_for_function("() => window.__E145 && window.__E83 && document.querySelector('#list .row')", timeout=20000)
                pg.wait_for_timeout(850)

            def t_static():
                html = (ROOT / 'index.html').read_text(encoding='utf-8')
                e80.eq(html.count('<style id="feel-20261229-style">'), 1, 'style once')
                i = html.index('<style id="feel-20261229-style">'); j = html.index('</style>', i); css = html[i:j]
                e80.eq(html.count('<script'), 59, 'scripts remain 59')
                import re
                nocss = re.sub(r'/\*.*?\*/', '', css, flags=re.S)
                comp = nocss.replace(' ', '').replace('\n', '')
                e80.ok('transition:all' not in comp and 'transition-property:all' not in comp, 'no transition all')
                e80.ok('will-change' not in css, 'no will-change')
                for tok in ['#list .row:not(.is-selected)::after', '.sidebar .storage::after', '.btn-primary::after',
                            'prefers-reduced-motion: reduce', ':root[data-anim="off"]', '--seal', 'pointer:fine']:
                    e80.ok(tok in css, 'missing token: ' + tok)
                e80.ok("closest('#list .tile, #list .row, .sidebar .storage')" in html, 'pointer target extended')
            test('静态契约：样式单例/59 脚本/无全属性过渡与 will-change/降级规则齐全', t_static)

            def t_desktop():
                ctx = make_ctx('desktop', viewport={'width': 1440, 'height': 900})
                pg = ctx.new_page(); ready(pg)
                pg.screenshot(path=str(SHOTS / 'desktop-home.png'))

                # 文件行指针追光
                row = pg.locator('#list .row:not(.is-selected)').first
                box = row.bounding_box(); assert box
                pg.mouse.move(box['x'] + box['width'] * 0.72, box['y'] + box['height'] * 0.55)
                pg.wait_for_timeout(360)
                got = pg.evaluate("""() => {
                  const row = document.querySelector('#list .row:not(.is-selected)');
                  const cs = getComputedStyle(row, '::after');
                  return {mx: row.style.getPropertyValue('--e83-mx'), my: row.style.getPropertyValue('--e83-my'),
                          op: parseFloat(cs.opacity), bg: cs.backgroundImage, z: cs.zIndex, pe: cs.pointerEvents};
                }""")
                e80.ok(got['mx'] and got['my'], 'row pointer vars updated: %s' % got)
                e80.ok(got['op'] > 0.85, 'row spotlight visible: %s' % got['op'])
                e80.ok('radial-gradient' in got['bg'], 'row spotlight gradient: %s' % got['bg'][:80])
                e80.eq(got['z'], '-1', 'row spotlight below content'); e80.eq(got['pe'], 'none', 'row spotlight non-interactive')
                pg.screenshot(path=str(SHOTS / 'desktop-row-hover.png'))

                # 选中行仍使用左侧标记而非追光
                sel = pg.evaluate("""() => {
                  const row = document.querySelector('#list .row:not(.is-selected)');
                  row.classList.add('is-selected');
                  const cs = getComputedStyle(row, '::after');
                  const out = {bg: cs.backgroundImage, op: parseFloat(cs.opacity)};
                  row.classList.remove('is-selected');
                  return out;
                }""")
                e80.ok('radial-gradient' not in sel['bg'], 'selected row keeps its own ::after bar: %s' % sel)

                # 存储卡追光（保留 E141 sticky 定位）
                box = pg.locator('.sidebar .storage').bounding_box(); assert box
                pg.mouse.move(box['x'] + box['width'] * 0.35, box['y'] + min(50, box['height'] * 0.4))
                pg.wait_for_timeout(380)
                st = pg.evaluate("""() => {
                  const el = document.querySelector('.sidebar .storage');
                  const cs = getComputedStyle(el), af = getComputedStyle(el, '::after');
                  return {pos: cs.position, mx: el.style.getPropertyValue('--e83-mx'), op: parseFloat(af.opacity), bg: af.backgroundImage};
                }""")
                e80.eq(st['pos'], 'sticky', 'storage sticky preserved')
                e80.ok(st['mx'], 'storage pointer var updated')
                e80.ok(st['op'] > 0.85 and 'radial-gradient' in st['bg'], 'storage spotlight visible: %s' % st)
                pg.screenshot(path=str(SHOTS / 'desktop-storage-hover.png'))

                # 探针：图标按钮按压缩放 + 悬停图标放大
                pg.evaluate("""() => {
                  const b = document.createElement('button'); b.id = '__feelProbe'; b.className = 'icon-btn';
                  b.style.cssText = 'position:fixed;left:20px;top:120px;z-index:99999;background:#fff';
                  b.innerHTML = '<svg width="19" height="19" viewBox="0 0 24 24"><circle cx="12" cy="12" r="8"/></svg>';
                  document.body.appendChild(b);
                  const p = document.createElement('button'); p.id = '__feelPrimary'; p.className = 'btn btn-primary';
                  p.style.cssText = 'position:fixed;left:70px;top:120px;z-index:99999';
                  p.textContent = 'Probe'; document.body.appendChild(p);
                }""")
                pg.mouse.move(29, 137); pg.wait_for_timeout(260)
                tr = pg.evaluate("() => getComputedStyle(document.querySelector('#__feelProbe svg')).transform")
                e80.ok(tr.startswith('matrix') and tr != 'none', 'icon hover scale applied: ' + tr)
                pg.mouse.down(); pg.wait_for_timeout(180)
                sc = pg.evaluate("() => getComputedStyle(document.querySelector('#__feelProbe')).scale")
                pg.mouse.move(400, 400); pg.mouse.up()
                e80.ok(abs(float(sc) - 0.9) < 0.03, 'icon active scale ~.9: ' + str(sc))

                # 主按钮扫光：悬停后 transform 发生位移，离开复位
                before = pg.evaluate("() => getComputedStyle(document.querySelector('#__feelPrimary'), '::after').transform")
                pg.wait_for_timeout(120); pg.mouse.move(110, 138); pg.wait_for_timeout(140)
                mid = pg.evaluate("""() => { const c = getComputedStyle(document.querySelector('#__feelPrimary'), '::after');
                  return {tf: c.transform, td: c.transitionDuration, content: c.content}; }""")
                e80.ok(mid['tf'] != before and mid['content'] != 'none', 'primary sheen sweeping: %s -> %s' % (before, mid))
                e80.ok(mid['td'].startswith('0.64s'), 'primary sheen duration .64s: ' + mid['td'])
                pg.wait_for_timeout(700)
                end = pg.evaluate("() => getComputedStyle(document.querySelector('#__feelPrimary'), '::after').transform")
                e80.ok(end != before, 'primary sheen completed sweep')
                pg.mouse.move(500, 400); pg.wait_for_timeout(80)
                reset = pg.evaluate("() => getComputedStyle(document.querySelector('#__feelPrimary'), '::after').transform")
                e80.ok(reset == before, 'primary sheen resets off-hover: %s vs %s' % (reset, before))

                # 皮肤差异：粗野无扫光；玻璃图标按压 .92
                pg.evaluate("() => window.__E145.setTheme('brutal')"); pg.wait_for_timeout(1000)
                br = pg.evaluate("() => getComputedStyle(document.querySelector('#__feelPrimary'), '::after').content")
                e80.eq(br, 'none', 'brutal skin disables sheen')
                pg.evaluate("() => window.__E145.setTheme('glass')"); pg.wait_for_timeout(1000)
                pg.mouse.move(29, 137); pg.wait_for_timeout(260); pg.mouse.down(); pg.wait_for_timeout(220)
                scg = pg.evaluate("() => getComputedStyle(document.querySelector('#__feelProbe')).scale")
                pg.mouse.move(500, 400); pg.mouse.up()
                e80.ok(abs(float(scg) - 0.92) < 0.03, 'glass icon active scale .92: ' + str(scg))
                pg.evaluate("() => window.__E145.setTheme('light')")
                ctx.close()
            test('桌面 1440：文件行/存储卡指针追光 + 图标按钮按压回弹 + 主按钮扫光与粗野/玻璃皮肤差异', t_desktop)

            def t_reduced_off():
                ctx = make_ctx('reduce', viewport={'width': 1440, 'height': 900}, reduced_motion='reduce')
                pg = ctx.new_page(); ready(pg)
                row = pg.locator('#list .row:not(.is-selected)').first
                box = row.bounding_box(); assert box
                pg.mouse.move(box['x'] + 120, box['y'] + 20); pg.wait_for_timeout(220)
                got = pg.evaluate("""() => {
                  const row = document.querySelector('#list .row:not(.is-selected)');
                  const st = document.querySelector('.sidebar .storage');
                  const icon = document.createElement('button'); icon.className = 'icon-btn'; document.body.appendChild(icon);
                  const pri = document.createElement('button'); pri.className = 'btn btn-primary'; document.body.appendChild(pri);
                  return {row: getComputedStyle(row, '::after').display, st: getComputedStyle(st, '::after').display,
                          iconT: getComputedStyle(icon).transitionDuration, priC: getComputedStyle(pri, '::after').content};
                }""")
                e80.eq(got['row'], 'none', 'reduced: row spotlight off')
                e80.eq(got['st'], 'none', 'reduced: storage spotlight off')
                e80.ok(got['priC'] == 'none', 'reduced: sheen off')
                e80.ok(all(x.strip() == '0s' for x in got['iconT'].split(',')), 'reduced: icon transitions off: ' + got['iconT'])
                # data-anim=off
                pg.evaluate("() => { document.documentElement.dataset.anim = 'off'; }"); pg.wait_for_timeout(80)
                off = pg.evaluate("""() => {
                  const row = document.querySelector('#list .row:not(.is-selected)');
                  const st = document.querySelector('.sidebar .storage');
                  return {row: getComputedStyle(row, '::after').display, st: getComputedStyle(st, '::after').display};
                }""")
                e80.eq(off['row'], 'none', 'anim off: row spotlight off'); e80.eq(off['st'], 'none', 'anim off: storage spotlight off')
                ctx.close()
            test('降级：prefers-reduced-motion 与 data-anim=off 关闭追光、扫光和按钮过渡', t_reduced_off)

            def t_mobile():
                ctx = make_ctx('mobile', viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
                pg = ctx.new_page(); ready(pg)
                v = pg.evaluate("() => ({doc: document.documentElement.scrollWidth, iw: innerWidth})")
                e80.ok(v['doc'] <= v['iw'] + 1, 'mobile no horizontal overflow: %s' % v)
                pg.screenshot(path=str(SHOTS / 'mobile-390.png'))
                ctx.close()
            test('手机 390×844：触感层不引入横向溢出，截图留档', t_mobile)

            e80.eq(errors, [], 'console/page errors: %s' % errors[:3])
        print(f'\n触感与光泽收尾层：{sum(1 for _, ok, _ in results if ok)}/{len(results)} 通过；截图 {SHOTS}')
        if not all(ok for _, ok, _ in results): raise SystemExit(1)
    finally:
        try: srv.stop()
        except Exception: pass


if __name__ == '__main__':
    main()
