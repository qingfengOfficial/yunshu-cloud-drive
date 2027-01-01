#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E164 FeelCurve 动效：多选批量操作栏 bulk-action-bar / 通知铃铛 notification-bell /
渐进清晰图片 progressive-image-blur / 3D 倾斜卡片 tilt-card。"""
import importlib.util, struct, zlib
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)
from playwright.sync_api import sync_playwright


def png_bytes(rgb, w=240, h=180):
    raw = b''.join(b'\x00' + bytes(rgb) * w for _ in range(h))
    def chunk(t, d): return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b'')


def main():
    srv = e80.Server(prefix='e164', extra_cfg={'quotaGB': 0.05}); srv.start()
    admin = e80.login_cookie(srv, {'user': 'admin', 'token': srv.token})
    e80.upload_bytes(srv, '红色主视觉.png', png_bytes((196, 72, 52)), cookie=admin, mime='image/png', kind='image')
    e80.upload_bytes(srv, '绿色田野.png', png_bytes((58, 112, 84)), cookie=admin, mime='image/png', kind='image')
    e80.upload_bytes(srv, 'One.txt', b'a' * 100, cookie=admin, mime='text/plain', kind='text')
    errors = []

    def wire(pg, tag):
        pg.on('pageerror', lambda e: errors.append(tag + ' pageerror: ' + str(e)))
        def on_console(m):
            if m.type != 'error':
                return
            if 'Failed to load resource' in m.text and ('401' in m.text or '404' in m.text):
                return
            errors.append(tag + ' console: ' + m.text)
        pg.on('console', on_console)

    def new_ctx(browser, w=1440, h=900, mobile=False, reduced=False):
        opts = {'viewport': {'width': w, 'height': h}}
        if mobile:
            opts.update({'device_scale_factor': 2, 'is_mobile': True, 'has_touch': True})
        if reduced:
            opts['reduced_motion'] = 'reduce'
        ctx = browser.new_context(**opts)
        e80.add_cookie(ctx, srv.base, admin)
        return ctx

    def wait_app(pg):
        pg.wait_for_function("() => window.__YS264 && window.YUNSHU_ME && state && state.loadedOnce && window.__E66", timeout=20000)
        pg.wait_for_timeout(820)

    def enter_media(pg):
        nav = pg.locator('.nav-item[data-view="media"]')
        box = nav.bounding_box()
        if not box or box['x'] < 0:
            pg.locator('#menuBtn').click()
            pg.wait_for_timeout(360)
        nav.click()
        pg.wait_for_function("() => window.__E71 && document.querySelectorAll('.e71-tile').length >= 2", timeout=8000)
        pg.wait_for_function("() => { const i = document.querySelector('.e71-tile img'); return i && i.complete && i.naturalWidth > 0; }", timeout=8000)
        pg.wait_for_timeout(120)

    def checked_strip_anim(pg):
        return pg.evaluate("""() => {
            const b = document.getElementById('selectionBar'); const cs = getComputedStyle(b);
            return {hidden: b.hidden, cls: b.className, names: cs.animationName, durations: cs.animationDuration, timings: cs.animationTimingFunction, transform: cs.transform, opacity: cs.opacity};
        }""")

    def check(n, fn):
        e80.test(n, fn)

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=e80.CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
            html = (ROOT / 'index.html').read_text(encoding='utf-8')

            # ── 1. 静态契约 ───────────────────────────────────────────
            def t_static():
                e80.ok('<style id="ys264-feel-style">' in html, 'E164 style present')
                e80.ok('E164 · FeelCurve' in html and 'window.__YS264' in html, 'E164 script hooks present')
                e80.eq(html.count('<script'), 59, 'inline script count stays 59')
                i = html.index('<style id="ys264-feel-style">'); j = html.index('</style>', i); css = html[i:j]
                for tok in ['.ys264-bulk-ghost', '@keyframes ys264-pib-in', 'blur(16px)', 'scale(1.04)', '800ms cubic-bezier(.2, .7, .2, 1)',
                            'prefers-reduced-motion: reduce', ':root[data-anim="off"]']:
                    e80.ok(tok in css, 'missing E164 css token: ' + tok)
                e80.ok('transition: all' not in css.replace(' ', ''), 'no transition: all in E164 style')
                e80.ok('http://' not in css and 'https://' not in css, 'no external resource in E164 style')
                for tok in ["LIFT = 20, DURATION = 320, SPRING = 'cubic-bezier(.25, 1.48, .45, 1)'", 'BELL_ANGLE = 20, BELL_MS = 320', 'BELL_SWING = [0, 1, -0.8, 0.55, -0.29, 0.12, 0]',
                            'BLUR = 16, DURATION = 800, SCALE = 1.04', 'ANGLE = 16, PERSPECTIVE = 800, DEPTH = 48, STIFFNESS = 260, DAMPING = 22']:
                    e80.ok(tok in html, 'missing E164 JS spec: ' + tok)
            check('静态：E164 样式/脚本在位、59 段脚本不变、四项官方数值 token 齐全、无外链', t_static)

            # ── 2. 桌面四项效果 ────────────────────────────────────────
            ctx = new_ctx(browser); page = ctx.new_page(); wire(page, 'desktop')
            page.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(page)

            def t_bulk():
                e80.eq(page.evaluate("() => window.__YS264.bulk.wrapped"), True, 'renderSelection wrapped by E164')
                page.locator('#list .row [data-check]').first.click()
                page.wait_for_function("() => { const b = document.getElementById('selectionBar'); return b && !b.hidden; }", timeout=3000)
                was = page.evaluate("""() => {
                    const b = document.getElementById('selectionBar');
                    const list = b.getAnimations().filter(a => !a.animationName).map(a => ({timing: a.effect.getTiming(), kf: a.effect.getKeyframes().map(k => ({transform: k.transform, opacity: k.opacity}))}));
                    return {list, cssName: getComputedStyle(b).animationName};
                }""")
                e80.eq(was['cssName'], 'e83BarDown', 'E83 base animationName preserved for legacy contract')
                lifts = [a for a in was['list'] if a['kf'] and a['kf'][0].get('transform') == 'translateY(20px)']
                fades = [a for a in was['list'] if a['kf'] and a['kf'][0].get('opacity') == '0']
                e80.ok(len(lifts) == 1, 'official lift WAAPI animation created: ' + str(was['list']))
                e80.ok(lifts[0]['kf'][-1]['transform'] in ('translateY(0)', 'translateY(0px)'), 'lift ends at 0')
                e80.eq(lifts[0]['timing']['duration'], 320, 'lift duration 320ms')
                e80.ok('cubic-bezier(0.25, 1.48, 0.45, 1)' in lifts[0]['timing']['easing'], 'lift spring easing: ' + lifts[0]['timing']['easing'])
                e80.ok(len(fades) == 1 and fades[0]['timing']['duration'] == 320 and fades[0]['timing']['easing'] == 'ease' and fades[0]['kf'][-1]['opacity'] == '1', 'fade 320ms ease to opaque')
                page.wait_for_timeout(430)
                e80.eq(page.evaluate("() => document.getElementById('selectionBar').getAnimations().filter(a => !a.animationName).length"), 0, 'lift/fade animations finish at 320ms')
                page.click('#selectionBar [data-act="clear"]')
                ghost = page.evaluate("""() => { const g = document.querySelectorAll('.ys264-bulk-ghost'); const b = document.getElementById('selectionBar'); return {n: g.length, hidden: b.hidden, active: document.activeElement && (document.activeElement.className || document.activeElement.tagName)}; }""")
                e80.eq(ghost['hidden'], True, 'bar hidden after clear')
                e80.ok(ghost['n'] >= 1, 'exit ghost clone spawned for 320ms fall')
                e80.ok('row' in ghost['active'] or 'tile' in ghost['active'], 'focus returns to list after clearing from bar: ' + str(ghost['active']))
                page.wait_for_timeout(430)
                e80.eq(page.locator('.ys264-bulk-ghost').count(), 0, 'ghost removed after exit')
            check('批量操作栏：选中后 320ms spring 上浮 20px 并淡入、清空后幽灵副本下落 20px 淡出、焦点回到列表', t_bulk)

            def t_bell():
                e80.ok(page.locator('#e66NotifBtn').count() == 1 and page.locator('#e66NotifBadge').count() == 1, 'bell and badge exist')
                page.evaluate("() => { const b = document.getElementById('e66NotifBadge'); b.hidden = false; b.textContent = '2'; }")
                page.wait_for_function("() => { const s = document.querySelector('#e66NotifBtn svg'); return s && s.getAnimations().some(a => a.playState === 'running'); }", timeout=1500)
                d = page.evaluate("""() => {
                    const svg = document.querySelector('#e66NotifBtn svg'), badge = document.getElementById('e66NotifBadge');
                    const a = svg.getAnimations().find(x => x.playState === 'running');
                    const bd = badge.getAnimations().find(x => x.playState === 'running');
                    return {kf: a.effect.getKeyframes().map(k => k.transform), dur: a.effect.getTiming().duration, ease: a.effect.getTiming().easing,
                            origin: getComputedStyle(svg).transformOrigin, bdKf: bd ? bd.effect.getKeyframes().map(k => k.transform) : [], bdEase: bd ? bd.effect.getTiming().easing : '',
                            unread: window.__YS264.bell.unread()};
                }""")
                e80.eq(d['dur'], 320, 'bell swing 320ms')
                e80.ok('rotate(20deg)' in d['kf'] and 'rotate(-16deg)' in d['kf'] and 'rotate(2.4deg)' in d['kf'], 'official 20deg decaying swing keyframes: ' + str(d['kf']))
                e80.ok('18%' in d['origin'] or '19%' in d['origin'] or '20%' in d['origin'] or d['origin'].endswith(' 3.42px'), 'transform-origin perched near top: ' + d['origin'])
                e80.ok('cubic-bezier(0.25, 1.48, 0.45, 1)' in d['bdEase'] and 'scale(0)' in d['bdKf'][0], 'badge pops with spring scale: ' + d['bdEase'])
                e80.eq(d['unread'], 2, 'unread counter synced')
                page.wait_for_timeout(420)
                e80.eq(page.evaluate("() => document.querySelector('#e66NotifBtn svg').getAnimations().filter(a => a.playState === 'running').length"), 0, 'bell swing finishes')
                page.evaluate("() => { const b = document.getElementById('e66NotifBadge'); b.hidden = true; b.textContent = '0'; }")
                page.wait_for_timeout(80)
                e80.eq(page.evaluate("() => window.__YS264.bell.unread()"), 0, 'unread resets when badge hidden')
                e80.eq(page.evaluate("() => document.querySelector('#e66NotifBtn svg').getAnimations().filter(a => a.playState === 'running').length"), 0, 'no swing when unread clears')
            check('通知铃铛：未读 0→2 触发 320ms、20° 逐次衰减摆动与角标 spring 弹出；已读清空不摇、状态同步', t_bell)

            def t_image():
                enter_media(page)
                bound = page.evaluate("() => ({imgs: document.querySelectorAll('.e71-tile img').length, bound: document.querySelectorAll('.e71-tile img[data-ys264-pib=\"1\"]').length})")
                e80.ok(bound['imgs'] >= 2 and bound['bound'] == bound['imgs'], f"all media images bound ({bound})")
                page.wait_for_function("() => [...document.querySelectorAll('.e71-tile img')].some(i => i.classList.contains('ys264-pib-run'))", timeout=1500)
                d = page.evaluate("""() => {
                    const img = [...document.querySelectorAll('.e71-tile img')].find(i => i.classList.contains('ys264-pib-run')) || document.querySelector('.e71-tile img');
                    window.__YS264.image.play(img);
                    const cs = getComputedStyle(img);
                    return {cls: img.className, anim: cs.animationName, dur: cs.animationDuration, timing: cs.animationTimingFunction, filter: cs.filter, transform: cs.transform, opacity: Number(cs.opacity)};
                }""")
                e80.ok('ys264-pib-in' in d['anim'], 'image uses official reveal animation: ' + d['anim'])
                e80.eq(d['dur'], '0.8s', 'image reveal 800ms')
                e80.ok('blur(' in d['filter'], 'image starts blurred: ' + d['filter'])
                e80.ok(d['opacity'] < 1 or 'matrix(1.0' in d['transform'], 'opacity/scale animating at start: ' + str(d['opacity']) + ' ' + d['transform'])
                page.wait_for_timeout(1050)
                e80.eq(page.locator('.e71-tile img.ys264-pib-run').count(), 0, 'reveal classes cleaned after 800ms')
                clean = page.evaluate("() => { const img = document.querySelector('.e71-tile img'); const cs = getComputedStyle(img); return {filter: cs.filter, transform: cs.transform}; }")
                e80.eq(clean['filter'], 'none', 'no blur residue after reveal')
                e80.eq(clean['transform'], 'none', 'no scale residue after reveal')
                page.locator('.nav-item[data-view="photos"]').click()
                page.wait_for_function("() => document.querySelectorAll('.e15-photo img').length >= 1", timeout=8000)
                page.wait_for_timeout(220)
                ph = page.evaluate("() => ({imgs: document.querySelectorAll('.e15-photo img').length, bound: document.querySelectorAll('.e15-photo img[data-ys264-pib=\"1\"]').length})")
                e80.ok(ph['imgs'] >= 1 and ph['bound'] == ph['imgs'], f"photos view images also bound ({ph})")
            check('渐进清晰图片：媒体/照片图片自动绑定并在加载后 800ms 从 16px 模糊/1.04 缩放聚焦清晰，结束无残留且不阻塞悬停', t_image)

            def t_tilt():
                enter_media(page)
                tile = page.locator('.e71-tile').first
                box = tile.bounding_box()
                e80.ok(box and box['width'] > 40 and box['height'] > 40, 'media tile measurable')
                page.mouse.move(box['x'] + box['width'] * 0.94, box['y'] + box['height'] * 0.2)
                page.wait_for_timeout(380)
                d = page.evaluate("""() => { const el = document.querySelector('.e71-tile'); const cs = getComputedStyle(el); return {inline: el.style.transform, cls: el.className, computed: cs.transform, allowed: window.__YS264.tilt.allowed()}; }""")
                e80.eq(d['allowed'], True, 'desktop fine pointer allows tilt')
                e80.ok('perspective(800px)' in d['inline'] and 'rotateX(' in d['inline'] and 'rotateY(' in d['inline'], 'tilt applies official perspective/axes: ' + d['inline'])
                e80.ok('ys264-tilting' in d['cls'], 'tilting class during motion')
                import re
                rx = float(re.search(r'rotateX\((-?[\d.]+)deg\)', d['inline']).group(1)); ry = float(re.search(r'rotateY\((-?[\d.]+)deg\)', d['inline']).group(1))
                e80.ok(0 < ry <= 16.01 and abs(rx) <= 16.01 and rx > 0, f"right-top pointer tilts within 16deg bounds (rx={rx}, ry={ry})")
                page.mouse.move(24, 520)
                page.wait_for_timeout(1000)
                r = page.evaluate("() => { const el = document.querySelector('.e71-tile'); return {inline: el.style.transform, tilting: el.classList.contains('ys264-tilting'), computed: getComputedStyle(el).transform}; }")
                e80.ok(r['inline'] == '' and not r['tilting'], f"tile resets after pointer leave ({r})")
                e80.eq(r['computed'], 'none', 'computed transform back to none')
            check('3D 倾斜卡片：桌面媒体卡片指针跟随 800px 透视/±16° 弹簧旋转，右上角内不超过上限，移出后自动回正', t_tilt)

            check('桌面全程零 pageerror / console error', lambda: e80.eq([e for e in errors if e.startswith('desktop')], [], 'desktop errors: ' + '; '.join(errors[:4])))
            ctx.close()

            # ── 3. 减弱动效 ────────────────────────────────────────────
            def t_reduced():
                ctx2 = new_ctx(browser, reduced=True); pg = ctx2.new_page(); wire(pg, 'reduced')
                pg.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(pg)
                pg.locator('#list .row [data-check]').first.click()
                pg.wait_for_function("() => { const b = document.getElementById('selectionBar'); return b && !b.hidden; }", timeout=3000)
                a = pg.evaluate("() => ({waapi: document.getElementById('selectionBar').getAnimations().filter(x => !x.animationName).length, hidden: document.getElementById('selectionBar').hidden})")
                e80.eq(a['waapi'], 0, 'reduced bulk enter creates no WAAPI animation')
                e80.eq(a['hidden'], False, 'reduced bulk still visible immediately')
                pg.click('#selectionBar [data-act="clear"]'); pg.wait_for_timeout(60)
                e80.eq(pg.locator('.ys264-bulk-ghost').count(), 0, 'reduced bulk exit no ghost')
                pg.evaluate("() => { const b = document.getElementById('e66NotifBadge'); b.hidden = false; b.textContent = '3'; }")
                pg.wait_for_timeout(100)
                b = pg.evaluate("() => ({anims: document.querySelector('#e66NotifBtn svg').getAnimations().length, unread: window.__YS264.bell.unread(), played: window.__YS264.bell.swing()})")
                e80.eq(b['anims'], 0, 'reduced bell no swing animation')
                e80.eq(b['played'], None, 'reduced swing() skipped')
                e80.eq(b['unread'], 3, 'reduced unread state still tracked')
                pg.evaluate("() => { const b = document.getElementById('e66NotifBadge'); b.hidden = true; b.textContent = '0'; }")
                pg.locator('.nav-item[data-view="media"]').click()
                pg.wait_for_function("() => window.__E71 && document.querySelectorAll('.e71-tile img').length >= 2", timeout=8000)
                pg.wait_for_timeout(260)
                im = pg.evaluate("""() => { const img = document.querySelector('.e71-tile img'); const cs = getComputedStyle(img); return {bound: img.dataset.ys264Pib, cls: img.className, anim: cs.animationName, filter: cs.filter, played: window.__YS264.image.play(img)}; }""")
                e80.eq(im['bound'], '1', 'reduced images still marked processed')
                e80.ok('ys264-pib-run' not in im['cls'] and im['anim'] == 'none' and im['played'] is False, f"reduced image reveal skipped ({im})")
                e80.eq(im['filter'], 'none', 'reduced image stays sharp')
                box = pg.locator('.e71-tile').first.bounding_box()
                pg.mouse.move(box['x'] + box['width'] * 0.9, box['y'] + box['height'] * 0.2)
                pg.wait_for_timeout(350)
                tl = pg.evaluate("() => ({allowed: window.__YS264.tilt.allowed(), tr: document.querySelector('.e71-tile').style.transform, cls: document.querySelector('.e71-tile').className})")
                e80.eq(tl['allowed'], False, 'reduced disables tilt')
                e80.ok(tl['tr'] == '' and 'ys264-tilting' not in tl['cls'], f"reduced tile stays flat ({tl})")
                ctx2.close()
            check('减弱动效：批量栏无动画无幽灵、铃铛不摇状态仍同步、图片直接清晰、卡片不倾斜', t_reduced)

            # ── 4. 手机端 ──────────────────────────────────────────────
            def t_mobile():
                ctx3 = new_ctx(browser, 390, 844, mobile=True); pg = ctx3.new_page(); wire(pg, 'mobile')
                pg.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(pg)
                fine = pg.evaluate("() => matchMedia('(hover: hover) and (pointer: fine)').matches")
                e80.ok(pg.evaluate("() => window.__YS264.tilt.allowed()") is False, f"coarse pointer disables tilt (fine={fine})")
                pg.locator('#list .row [data-check]').first.click()
                pg.wait_for_function("() => { const b = document.getElementById('selectionBar'); return b && !b.hidden; }", timeout=3000)
                mob = pg.evaluate("""() => { const b = document.getElementById('selectionBar'); return {n: b.getAnimations().filter(x => !x.animationName).length, kf: b.getAnimations().filter(x => !x.animationName).map(x => x.effect.getKeyframes().map(k => k.transform || k.opacity)).flat()}; }""")
                e80.ok(mob['n'] >= 2 and 'translateY(20px)' in mob['kf'], 'mobile bulk enter WAAPI lift/fade: ' + str(mob))
                over1 = pg.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
                e80.ok(abs(over1) <= 2, f"mobile selection bar no horizontal overflow ({over1})")
                pg.wait_for_timeout(360)
                pg.click('#selectionBar [data-act="clear"]')
                pg.wait_for_timeout(60)
                e80.ok(pg.locator('.ys264-bulk-ghost').count() >= 1, 'mobile exit ghost renders')
                pg.wait_for_timeout(420)
                e80.eq(pg.locator('.ys264-bulk-ghost').count(), 0, 'mobile ghost removed')
                pg.evaluate("() => { const b = document.getElementById('e66NotifBadge'); b.hidden = false; b.textContent = '1'; }")
                pg.wait_for_function("() => { const s = document.querySelector('#e66NotifBtn svg'); return s && s.getAnimations().length > 0; }", timeout=1500)
                e80.eq(pg.evaluate("() => document.querySelector('#e66NotifBtn svg').getAnimations()[0].effect.getTiming().duration"), 320, 'mobile bell swing 320ms')
                pg.wait_for_timeout(380)
                pg.evaluate("() => { const b = document.getElementById('e66NotifBadge'); b.hidden = true; b.textContent = '0'; }")
                enter_media(pg)
                bound = pg.evaluate("() => ({imgs: document.querySelectorAll('.e71-tile img').length, bound: document.querySelectorAll('.e71-tile img[data-ys264-pib=\"1\"]').length})")
                e80.ok(bound['imgs'] >= 2 and bound['bound'] == bound['imgs'], f"mobile media images bound ({bound})")
                box = pg.locator('.e71-tile').first.bounding_box()
                over2 = pg.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
                e80.ok(box and box['x'] >= -1 and box['x'] + box['width'] <= 391, f"mobile media tiles fit viewport ({box})")
                e80.ok(abs(over2) <= 2, f"mobile media no horizontal overflow ({over2})")
                # 触屏 pointer 不触发倾斜
                pg.evaluate("() => { const el = document.querySelector('.e71-tile'); el.dispatchEvent(new PointerEvent('pointerenter', {bubbles:false, pointerType:'touch', clientX: 50, clientY: 200})); }")
                pg.wait_for_timeout(220)
                e80.eq(pg.evaluate("() => document.querySelector('.e71-tile').style.transform"), '', 'touch pointer never tilts tile')
                ctx3.close()
            check('手机端：批量栏正常升起/落下且无横向溢出、铃铛 320ms 摆动、媒体图片绑定且卡片适配，触屏不倾斜', t_mobile)

            check('手机端零 pageerror / console error', lambda: e80.eq([e for e in errors if e.startswith('mobile')], [], 'mobile errors: ' + '; '.join(errors[:4])))
            browser.close()
    finally:
        srv.stop()

    passed = sum(1 for _, ok, _ in e80.results if ok)
    print(f"\nE164 结果：{passed}/{len(e80.results)} 组通过")
    if passed != len(e80.results):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
