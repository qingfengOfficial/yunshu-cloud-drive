#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""磁吸主按钮与焦点光环验收（Playwright / Chromium，隔离临时服务器）。
运行：/opt/python3.12/bin/python3 tests/feel-magnetic-check.py
覆盖：静态契约（59 脚本、仅 translate、降级规则）、主界面顶栏上传磁吸（指针牵引/离开弹簧回位）、
      空态上传按钮磁吸、reduced-motion 关闭、键盘焦点光环（纸本/粗野）、官网主按钮磁吸与降级、0 报错。
"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / '.tasks' / 'feel-magnetic' / 'shots'; SHOTS.mkdir(parents=True, exist_ok=True)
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
    srv = e83.Server(prefix='mag', extra_cfg={'quotaGB': 0.2}); srv.start()
    admin = e83.login_cookie(srv, {'user': 'admin', 'token': srv.token})
    ui = e83.create_member(srv, admin, 'mag-ui@example.com', 'editor', 'mag-ui-pass-12345')
    empty = e83.create_member(srv, admin, 'mag-empty@example.com', 'editor', 'mag-empty-pass-12345')
    for i in range(4):
        e83.upload_bytes(srv, f'磁吸档案-{i + 1:02d}.md', (f'# mag {i}\n' * (i + 1)).encode(), cookie=ui)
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

            def ready(pg, url=None):
                pg.goto(url or srv.base, wait_until='domcontentloaded')
                pg.wait_for_function("() => window.__E145 && window.__feelMag", timeout=20000)
                pg.wait_for_timeout(850)

            def move_edge(pg, loc):
                bb = loc.bounding_box(); assert bb, 'no bbox'
                pg.mouse.move(bb['x'] + bb['width'] * 0.86, bb['y'] + bb['height'] * 0.5)
                pg.wait_for_timeout(260)
                pg.mouse.move(bb['x'] + bb['width'] * 0.9, bb['y'] + bb['height'] * 0.56)
                pg.wait_for_timeout(260)

            def t_static():
                html = (ROOT / 'index.html').read_text(encoding='utf-8')
                e80.eq(html.count('<script'), 59, 'index inline scripts remain 59')
                for tok in ['#uploadBtn, .empty .btn-primary', '--mag-x', 'radius:140', 'edge:60', 'findHit', ':is(button,a,[role="button"],[tabindex]):focus-visible',
                            'box-shadow: 0 0 0 4px color-mix(in oklab, var(--seal) 18%, transparent)',
                            ':root[data-skin="brutal"]', 'translate:none !important', "window.__feelMag ="]:
                    e80.ok(tok in html, 'index missing: ' + tok)
                i = html.index('<style id="feel-20261229-style">'); j = html.index('</style>', i); css = html[i:j]
                e80.ok('transition:all' not in css.replace(' ', '') and 'will-change' not in css, 'no transition all / will-change')
                lnd = (ROOT / 'landing.html').read_text(encoding='utf-8')
                for tok in ['<style id="feel-magnetic-style">', '<script id="feel-magnetic-script">',
                            '.hero-ctas .btn-primary, .nav-cta.btn-primary', 'window.__feelMagLanding =']:
                    e80.ok(tok in lnd, 'landing missing: ' + tok)
            test('静态契约：主界面 59 脚本不变、磁吸只做 translate、焦点光环与官网磁吸样式齐全', t_static)

            def t_app_upload():
                ctx = make_ctx('upload', ui, viewport={'width': 1440, 'height': 900})
                pg = ctx.new_page(); ready(pg)
                btn = pg.locator('#uploadBtn'); box0 = btn.bounding_box()
                pg.screenshot(path=str(SHOTS / 'app-upload-rest.png'))
                # 半径内靠近（指针停在左侧 110px，不在按钮上）也会被牵引，边界平滑
                c0x = box0['x'] + box0['width'] / 2; c0y = box0['y'] + box0['height'] / 2
                pg.mouse.move(c0x - 110, c0y); pg.wait_for_timeout(280)
                near = pg.evaluate("""() => { const b = document.querySelector('#uploadBtn'); return {st: window.__feelMag.state(), tr: getComputedStyle(b).translate, mx: b.style.getPropertyValue('--mag-x')}; }""")
                e80.ok(near['st']['active'] and -8.1 <= near['st']['x'] <= -1.2 and near['tr'] != 'none', 'proximity pull within radius 140: %s' % near)
                pg.mouse.move(720, 640); pg.wait_for_timeout(900)
                away = pg.evaluate("() => ({st: window.__feelMag.state(), mx: document.querySelector('#uploadBtn').style.getPropertyValue('--mag-x')})")
                e80.ok(not away['st']['active'] and abs(away['st']['x']) < .3 and not away['mx'], 'proximity settle: %s' % away)
                move_edge(pg, btn)
                got = pg.evaluate("""() => {
                  const b = document.querySelector('#uploadBtn');
                  const r = b.getBoundingClientRect(), cs = getComputedStyle(b);
                  return {st: window.__feelMag.state(), tr: cs.translate, mx: b.style.getPropertyValue('--mag-x'),
                          my: b.style.getPropertyValue('--mag-y'), cx: r.left + r.width / 2, cy: r.top + r.height / 2,
                          w: r.width, h: r.height};
                }""")
                e80.ok(got['st']['active'], 'upload active: %s' % got['st'])
                e80.ok(got['st']['x'] > 2, 'upload pulled x>2: %s' % got['st'])
                e80.ok(got['tr'] != 'none' and got['mx'], 'upload translate applied: %s / %s' % (got['tr'], got['mx']))
                e80.ok(abs(got['w'] - box0['width']) < 0.6 and abs(got['h'] - box0['height']) < 0.6, 'no size change')
                e80.ok(got['cx'] > box0['x'] + box0['width'] / 2 + 1.5, 'button visibly pulled toward pointer')
                pg.screenshot(path=str(SHOTS / 'app-upload-pull.png'))
                # 离开后弹簧回位并清掉自定义属性
                pg.mouse.move(720, 640); pg.wait_for_timeout(900)
                back = pg.evaluate("""() => {
                  const b = document.querySelector('#uploadBtn'), r = b.getBoundingClientRect();
                  return {st: window.__feelMag.state(), tr: getComputedStyle(b).translate,
                          mx: b.style.getPropertyValue('--mag-x'), cx: r.left + r.width / 2};
                }""")
                e80.ok(not back['st']['active'] and abs(back['st']['x']) < .3, 'upload settled: %s' % back['st'])
                e80.ok(not back['mx'] and abs(back['cx'] - (box0['x'] + box0['width'] / 2)) < 0.8, 'upload returned: %s' % back)
                # 键盘焦点光环：纸本
                pg.evaluate("() => document.getElementById('uploadBtn').focus()")
                pg.wait_for_timeout(80)
                fv = pg.evaluate("""() => { const b = document.activeElement, cs = getComputedStyle(b);
                  return {id: b.id, fv: b.matches(':focus-visible'), ow: cs.outlineWidth, os: cs.boxShadow, oc: cs.outlineColor}; }""")
                if not fv['fv']:
                    pg.keyboard.press('Tab'); pg.wait_for_timeout(60)
                    fv = pg.evaluate("""() => { const b = document.querySelector('#uploadBtn'); b.focus(); const cs = getComputedStyle(b);
                      return {id: b.id, fv: b.matches(':focus-visible'), ow: cs.outlineWidth, os: cs.boxShadow, oc: cs.outlineColor}; }""")
                e80.ok(fv['fv'] and fv['ow'] == '2px' and fv['os'] != 'none', 'focus ring visible: %s' % fv)
                pg.screenshot(path=str(SHOTS / 'app-focus-ring.png'))
                # 粗野皮肤焦点光环改为硬边
                pg.evaluate("() => window.__E145.setTheme('brutal')"); pg.wait_for_timeout(1000)
                pg.evaluate("() => document.getElementById('uploadBtn').focus()"); pg.wait_for_timeout(100)
                br = pg.evaluate("() => getComputedStyle(document.getElementById('uploadBtn')).boxShadow")
                e80.ok(br != 'none' and '3px 3px' in br, 'brutal focus ring: ' + br)
                pg.screenshot(path=str(SHOTS / 'app-focus-brutal.png'))
                pg.evaluate("() => window.__E145.setTheme('light')")
                ctx.close()
            test('主界面桌面：顶栏上传按钮跟手牵引、离开弹簧回位、不改尺寸，焦点光环可见且粗野皮肤为硬边', t_app_upload)

            def t_empty_and_reduce():
                ctx = make_ctx('empty', empty, viewport={'width': 1440, 'height': 900})
                pg = ctx.new_page(); ready(pg)
                pg.wait_for_selector('#list .empty .btn-primary', timeout=8000)
                btn = pg.locator('#list .empty .btn-primary').first
                move_edge(pg, btn)
                st = pg.evaluate("() => ({st: window.__feelMag.state(), mx: document.querySelector('#list .empty .btn-primary').style.getPropertyValue('--mag-x')})")
                e80.ok(st['st']['active'] and st['st']['x'] > 2 and st['mx'], 'empty-state CTA magnetic: %s' % st)
                pg.mouse.move(700, 600); pg.wait_for_timeout(850)
                ctx.close()
                # reduced-motion：不牵引
                ctx = make_ctx('reduce', ui, viewport={'width': 1440, 'height': 900}, reduced_motion='reduce')
                pg = ctx.new_page(); ready(pg)
                move_edge(pg, pg.locator('#uploadBtn'))
                got = pg.evaluate("""() => { const b = document.querySelector('#uploadBtn'); return {st: window.__feelMag.state(), tr: getComputedStyle(b).translate, mx: b.style.getPropertyValue('--mag-x')}; }""")
                e80.ok(not got['st']['active'] and not got['mx'] and got['tr'] == 'none', 'reduced motion disables magnetic: %s' % got)
                ctx.close()
                # data-anim=off：已牵引后立即清空
                ctx = make_ctx('off', ui, viewport={'width': 1440, 'height': 900})
                pg = ctx.new_page(); ready(pg)
                move_edge(pg, pg.locator('#uploadBtn'))
                pg.evaluate("() => { document.documentElement.dataset.anim = 'off'; }"); pg.wait_for_timeout(120)
                off = pg.evaluate("() => ({st: window.__feelMag.state(), tr: getComputedStyle(document.getElementById('uploadBtn')).translate})")
                e80.ok(not off['st']['active'] and off['tr'] == 'none', 'data-anim=off resets magnetic: %s' % off)
                ctx.close()
            test('空态上传按钮磁吸；reduced-motion 与 data-anim=off 下不牵引并立即清空', t_empty_and_reduce)

            def t_landing():
                ctx = make_ctx('landing', ui, viewport={'width': 1440, 'height': 900})
                pg = ctx.new_page()
                pg.goto(srv.base + '/landing.html', wait_until='load')
                pg.wait_for_function("() => window.__feelMagLanding && document.documentElement.dataset.e57Landing === '1'", timeout=8000)
                pg.wait_for_timeout(1200)
                cta = pg.locator('.hero-ctas .btn-primary').first
                b0 = cta.bounding_box()
                # 官网主 CTA：半径 140 内靠近即牵引
                pg.mouse.move(b0['x'] + b0['width'] / 2 - 105, b0['y'] + b0['height'] / 2); pg.wait_for_timeout(280)
                lnear = pg.evaluate("() => window.__feelMagLanding.state()")
                e80.ok(lnear['active'] and -10.1 <= lnear['x'] <= -1.5, 'landing proximity pull: %s' % lnear)
                pg.mouse.move(720, 700); pg.wait_for_timeout(900)
                pg.mouse.move(b0['x'] + b0['width'] * 0.85, b0['y'] + b0['height'] * 0.5); pg.wait_for_timeout(220)
                pg.mouse.move(b0['x'] + b0['width'] * 0.9, b0['y'] + b0['height'] * 0.56); pg.wait_for_timeout(260)
                got = pg.evaluate("""() => { const b = document.querySelector('.hero-ctas .btn-primary'); const r = b.getBoundingClientRect();
                  return {st: window.__feelMagLanding.state(), tr: getComputedStyle(b).translate, cx: r.left + r.width / 2}; }""")
                e80.ok(got['st']['active'] and got['st']['x'] > 2 and got['tr'] != 'none', 'landing CTA magnetic: %s' % got)
                e80.ok(got['cx'] > b0['x'] + b0['width'] / 2 + 1.5, 'landing CTA visibly pulled')
                pg.screenshot(path=str(SHOTS / 'landing-cta-pull.png'))
                pg.mouse.move(720, 700); pg.wait_for_timeout(900)
                back = pg.evaluate("() => ({st: window.__feelMagLanding.state(), mx: document.querySelector('.hero-ctas .btn-primary').style.getPropertyValue('--mag-x')})")
                e80.ok(not back['st']['active'] and abs(back['st']['x']) < .3 and not back['mx'], 'landing CTA settled: %s' % back)
                ctx.close()
                # reduced-motion 关闭
                ctx = make_ctx('landing-reduce', ui, viewport={'width': 1440, 'height': 900}, reduced_motion='reduce')
                pg = ctx.new_page(); pg.goto(srv.base + '/landing.html', wait_until='load')
                pg.wait_for_function("() => window.__feelMagLanding", timeout=8000); pg.wait_for_timeout(400)
                b = pg.locator('.hero-ctas .btn-primary').first.bounding_box()
                pg.mouse.move(b['x'] + b['width'] * 0.85, b['y'] + b['height'] * 0.5); pg.wait_for_timeout(260)
                got = pg.evaluate("() => ({st: window.__feelMagLanding.state(), tr: getComputedStyle(document.querySelector('.hero-ctas .btn-primary')).translate})")
                e80.ok(not got['st']['active'] and got['tr'] == 'none', 'landing reduced motion disables magnetic: %s' % got)
                ctx.close()
            test('官网：首屏主按钮磁吸跟手、离开回位，reduced-motion 下不牵引', t_landing)

            e80.eq(errors, [], 'console/page errors: %s' % errors[:3])
        print(f'\n磁吸与焦点层：{sum(1 for _, ok, _ in results if ok)}/{len(results)} 通过；截图 {SHOTS}')
        if not all(ok for _, ok, _ in results): raise SystemExit(1)
    finally:
        try: srv.stop()
        except Exception: pass


if __name__ == '__main__':
    main()
