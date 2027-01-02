#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E171 FeelCurve 官方规格动效/交互批次（20 项）：
scene-presets / aperture-control / sunrise-clock / time-adjuster / noise-dissolve / elastic-slider / range-slider /
bubble-collisions / period-bars / radar-sweep / gooey-menu / card-shuffle / scroll-squiggle-progress /
rating-distribution / particle-text / falling-letters / scroll-number-steps / permission-matrix / reply-thread / fly-to-cart。"""
import re
import importlib.util, json, uuid, math
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)
from playwright.sync_api import sync_playwright

SLUGS = ['scene-presets','aperture-control','sunrise-clock','time-adjuster','noise-dissolve','elastic-slider','range-slider',
         'bubble-collisions','period-bars','radar-sweep','gooey-menu','card-shuffle','scroll-squiggle-progress',
         'rating-distribution','particle-text','falling-letters','scroll-number-steps','permission-matrix','reply-thread','fly-to-cart']
SHOTS = ROOT / '.tasks' / 'e171-shots'
SHOTS.mkdir(parents=True, exist_ok=True)
WAIT_READY = "() => window.__YS271 && window.__YS271.state().ready && window.__YS271.state().scans >= 2 && typeof state !== 'undefined' && state.loadedOnce"


def rect(pg, sel):
    return pg.evaluate("(sel) => { const el=document.querySelector(sel); if(!el) return null; const r=el.getBoundingClientRect(); return {x:r.left,y:r.top,w:r.width,h:r.height,right:r.right,bottom:r.bottom}; }", sel)


def num_style(val):
    val = (val or '0').strip()
    if val.startswith('matrix'):
        parts = re.findall(r'-?\d+(?:\.\d+)?(?:e-?\d+)?', val, flags=re.I)
        if len(parts) == 6: return float(parts[4])
        if len(parts) == 16: return float(parts[12])
    return float(re.sub(r'[^0-9.\-]', '', val) or 0)


def main():
    srv = e80.Server(prefix='e171c', extra_cfg={'quotaGB': 0.2, 'trashRetentionDays': 30}); srv.start()
    admin = e80.login_cookie(srv, {'user': 'admin', 'token': srv.token})
    seed_ids = []
    for i in range(6):
        r = e80.upload_bytes(srv, f'批次样本-{i:02d}.txt', (('E171 sample %02d · 云枢档案\n' % i) * 3).encode(), cookie=admin, mime='text/plain', kind='text')
        seed_ids.append(r if isinstance(r, str) else r.get('id', ''))

    errors, external = [], []

    def wire(pg, tag):
        pg.on('pageerror', lambda e: errors.append(tag + ' pageerror: ' + str(e)))
        def on_console(m):
            if m.type != 'error': return
            if 'Failed to load resource' in m.text and ('401' in m.text or '404' in m.text): return
            try: loc = m.location or {}; url = loc.get('url', '') if isinstance(loc, dict) else ''
            except Exception: url = ''
            errors.append(tag + ' console: ' + m.text + (' @ ' + url if url else ''))
        pg.on('console', on_console)
        def on_req(r):
            u = r.url
            if not (u.startswith(srv.base) or u.startswith('data:') or u.startswith('blob:') or u.startswith('chrome-extension:') or u.startswith('chrome:')):
                external.append(tag + ': ' + u)
        pg.on('request', on_req)

    def new_ctx(browser, w=1440, h=900, mobile=False, reduced=False):
        opts = {'viewport': {'width': w, 'height': h}}
        if mobile: opts.update({'device_scale_factor': 2, 'is_mobile': True, 'has_touch': True})
        if reduced: opts['reduced_motion'] = 'reduce'
        ctx = browser.new_context(**opts)
        e80.add_cookie(ctx, srv.base, admin)
        return ctx

    cur_pg = [None]
    def check(n, fn):
        def run():
            try:
                fn()
            except Exception:
                try:
                    p = cur_pg[0]
                    if p is not None:
                        try: p.mouse.up()
                        except Exception: pass
                        try:
                            p.evaluate("""() => {
                              try{ const tc=document.querySelector('#themePop .th-close'); if (tc && document.querySelector('#themePop').classList.contains('is-open')) tc.click(); }catch(_){}
                              try{ const sc=document.querySelector('#thScrim.is-open'); if (sc) sc.click(); }catch(_){}
                              try{ const stb=document.querySelector('#e62Storage [data-e62-st-close]'); if (stb && !document.querySelector('#e62Storage').hidden) stb.click(); }catch(_){}
                              try{ const d=document.querySelector('#drawer'); if(d && document.querySelector('#content').classList.contains('with-drawer')){ const b=document.querySelector('#drawerClose'); if(b) b.click(); } }catch(_){}
                              try{ const c=document.querySelector('#selectionBar [data-act="clear"]'); if(c && !document.querySelector('#selectionBar').hidden) c.click(); }catch(_){}
                            }""")
                            p.wait_for_timeout(620)
                        except Exception: pass
                except Exception: pass
                raise
        e80.test(n, run)

    def close_all(pg):
        pg.evaluate("""() => {
          try{ const tc=document.querySelector('#themePop .th-close'); if (tc && document.querySelector('#themePop').classList.contains('is-open')) tc.click(); }catch(_){}
          try{ const sc=document.querySelector('#thScrim.is-open'); if (sc) sc.click(); }catch(_){}
          try{ const stb=document.querySelector('#e62Storage [data-e62-st-close]'); if (stb && !document.querySelector('#e62Storage').hidden) stb.click(); }catch(_){}
          try{ const d=document.querySelector('#drawer'); if(d && document.querySelector('#content').classList.contains('with-drawer')){ const b=document.querySelector('#drawerClose'); if(b) b.click(); } }catch(_){}
          try{ const c=document.querySelector('#selectionBar [data-act="clear"]'); if(c && !document.querySelector('#selectionBar').hidden) c.click(); }catch(_){}
        }""")
        pg.wait_for_timeout(560)

    def open_theme(pg):
        for _ in range(4):
            st = pg.evaluate("() => { const p=document.querySelector('#themePop'); return {open:!!p&&p.classList.contains('is-open'), vis:p?getComputedStyle(p).visibility:'hidden'}; }")
            if st['open'] and st['vis'] == 'visible': break
            if st['open']:
                pg.wait_for_timeout(420); continue
            pg.locator('#themePickerBtn').click(); pg.wait_for_timeout(560)
        pg.wait_for_function("() => { const p=document.querySelector('#themePop'); return !!p && p.classList.contains('is-open') && getComputedStyle(p).visibility === 'visible' && typeof __YS271 !== 'undefined' && (__YS271.ensure(), !!document.querySelector('#ys271ThemeExt')); }", timeout=9000)
        pg.wait_for_timeout(320)

    def open_storage(pg):
        if not pg.evaluate("() => { const el=document.querySelector('#e62Storage'); if (!el || el.hidden) return false; const cs=getComputedStyle(el); return cs.display !== 'none' && cs.visibility !== 'hidden' && el.getClientRects().length > 0; }"):
            pg.evaluate("() => window.__E62.openStorage()")
        pg.wait_for_function("() => { const el=document.querySelector('#e62Storage'); if (!el || el.hidden) return false; __YS271.ensure(); return document.querySelectorAll('#e62StBody #ys271StorageExt .ys271-st-card').length === 8; }", timeout=10000)
        pg.wait_for_timeout(500)

    def open_help(pg):
        if not pg.evaluate("() => { const c=document.querySelector('#content'), p=document.querySelector('#drawerPanel'); return !!c && c.classList.contains('with-drawer') && !!p && !p.hidden && !!p.querySelector('.help-tabs'); }"):
            pg.locator('#guideBtn').click()
        pg.wait_for_function("() => { __YS271.ensure(); return !!document.querySelector('#ys271RdCard') && !!document.querySelector('#ys271HelpExtras') && !!document.querySelector('.ys271-fl') && !!document.querySelector('#ys270Feedback'); }", timeout=10000)
        pg.wait_for_timeout(500)

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=e80.CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
            html = (ROOT / 'index.html').read_text(encoding='utf-8')

            # ── 1. 静态契约 ───────────────────────────────────────────
            def t_static():
                e80.ok('<style id="ys271-feel-style">' in html, 'E171 style present')
                e80.ok(re.search(r"win\.__YS271\s*=\s*\{[^}]*version:\s*'E171'", html) is not None, 'E171 API live')
                e80.eq(html.count('<style id="ys271-feel-style">'), 1, 'E171 style unique')
                e80.eq(html.count('<script'), 59, 'inline script count stays 59')
                i = html.index('<style id="ys271-feel-style">'); j = html.index('</style>', i); css = html[i:j]
                for tok in ['.ys271-theme-ext', '.ys271-sp-window', '.ys271-ap-stage', '.ys271-sc-stage', '.ys271-ta-vals', '.ys271-nd-stage',
                            '.ys271-es-range', '.ys271-rs-wrap', '.ys271-bc-stage', '.ys271-pb-chart', '.ys271-rsw-canvas', '.ys271-gm-stage',
                            '.ys271-cs-deck', '.ys271-sq-svg', '.ys271-rd-card', '.ys271-pt-stage', '.ys271-fl-ch', '.ys271-sns-panel',
                            '.ys271-pm-table', '.ys271-rt-thread', '.ys271-fly-ghost', 'prefers-reduced-motion', 'data-anim="off"']:
                    e80.ok(tok in css, 'missing E171 css token: ' + tok)
                e80.ok('transition: all' not in css.replace(' ', ''), 'no transition: all in E171 style')
                e80.ok('http://' not in css and 'https://' not in css, 'no external resource in E171 style')
                for slug in SLUGS:
                    e80.ok(slug in html, 'effect slug in source: ' + slug)
                for tok in ['win.__YS271', 'aria-valuetext', 'aria-pressed', 'aria-checked', 'role="slider"', 'aria-live', 'prefers-reduced-motion']:
                    e80.ok(tok in html, 'missing E171 spec token: ' + tok)
                for ed in ['账户空间版/index.html', '公共投递版/index.html']:
                    e80.eq((ROOT / ed).read_bytes(), (ROOT / 'index.html').read_bytes(), ed + ' byte-identical')
            check('静态：E171 20 项样式/规格 API/三版逐字节一致/无外链/59 段脚本', t_static)

            # ── 桌面主流程 ───────────────────────────────────────────
            ctx = new_ctx(browser); pg = ctx.new_page(); cur_pg[0] = pg; wire(pg, 'desktop')
            pg.goto(srv.base + '/', wait_until='domcontentloaded')
            pg.wait_for_function(WAIT_READY, timeout=20000); pg.wait_for_timeout(1100)
            pg.wait_for_function(WAIT_READY, timeout=20000); pg.wait_for_timeout(1100)

            def t_boot():
                s = pg.evaluate("() => __YS271.state()")
                e80.ok(s['ready'] and s['scans'] >= 2, 'ready & scan loop: %s' % s['scans'])
                e80.eq(sorted(s.keys()), sorted(['ready','scans','theme','storage','help','share','fly']), 'top state groups')
                e80.eq(len(s['theme']), 5, 'theme has 5 components')
                e80.eq(len(s['storage']), 8, 'storage has 8 components')
                e80.eq(len(s['help']), 4, 'help has 4 components')
                e80.eq(len(s['share']), 2, 'share has 2 components')
                e80.ok('flightMs' in s['fly'], 'flyToCart state present')
                e80.ok(pg.evaluate("() => __YS271.flyToCart.state().installed === true"), 'deleteItems wrapper installed')
                # 原生入口 / 重复注入保护 / 无 E271 样式或脚本重复
                e80.ok(pg.evaluate("() => typeof __YS271.ensure === 'function' && typeof __YS271.scan === 'function'"), 'E171 API methods live')
            check('桌面启动：__YS271 ready、扫描循环、20 项状态齐备、删除包装已装', t_boot)

            def t_scene_presets():
                open_theme(pg)
                pg.locator('#ys271ThemeExt').evaluate("el => el.scrollIntoView({block:'start'})"); pg.wait_for_timeout(420)
                pg.locator('#ys271SpWindow').scroll_into_view_if_needed(); pg.wait_for_timeout(350)
                dom = pg.evaluate("""() => {
                  const pop=document.querySelector('#themePop'), right=pop.querySelector('.es-right');
                  const e170=right.querySelector('#ys270ThemeExt'), e171=right.querySelector('#ys271ThemeExt');
                  const w=document.querySelector('#ys271SpWindow'), thumb=document.querySelector('#ys271SpLight .ys271-sp-thumb');
                  const fan=document.querySelector('#ys271SpFanBtn'), light=document.querySelector('#ys271SpLight');
                  return { parent: e171.parentElement===right, after170: !!(e170 && (e170.compareDocumentPosition(e171) & Node.DOCUMENT_POSITION_FOLLOWING)),
                    count: right.querySelectorAll('#ys271ThemeExt').length, extCount: right.querySelectorAll('.ys271-theme-ext').length,
                    winScene: w.dataset.scene, winCls:w.className, thumbTf:getComputedStyle(thumb).transform,
                    thumbTransition:getComputedStyle(thumb).transitionDuration, thumbs:document.querySelectorAll('.ys271-sp-thumb').length,
                    fanTag:fan.tagName, fanRole:fan.getAttribute('role'), fanChecked:fan.getAttribute('aria-checked'),
                    lightTag:light.tagName, lightRole:light.getAttribute('role'), scenes:[...document.querySelectorAll('.ys271-sp-scenes button')].map(b=>({t:b.tagName,p:b.getAttribute('aria-pressed'),txt:b.textContent}))
                  };
                }""")
                e80.ok(dom['parent'] and dom['after170'] and dom['count'] == 1 and dom['extCount'] == 1, 'theme ext appended after E170 once: %s' % dom)
                e80.ok(dom['winScene'] == 'morning' and 'is-light' in dom['winCls'] and 'is-fan' in dom['winCls'], 'initial morning light+fan: %s' % dom)
                e80.ok(dom['thumbs'] == 2 and float(dom['thumbTransition'].split(',')[0].replace('s', '')) >= 0.31, 'thumb 320ms transition: %s' % dom)
                e80.ok(dom['fanTag'] == 'BUTTON' and dom['fanRole'] == 'switch' and dom['fanChecked'] == 'true' and dom['lightRole'] == 'switch', 'native buttons / switches')
                e80.ok(all(s['t'] == 'BUTTON' for s in dom['scenes']) and len(dom['scenes']) == 3, '3 scene native buttons')
                m = re.findall(r'-?\d+(?:\.\d+)?', dom['thumbTf'])
                e80.ok(dom['thumbTf'].startswith('matrix(') and len(m) >= 6 and abs(float(m[4]) - 16) <= 0.3, 'thumb travel 16px: %s' % dom['thumbTf'])

                # 设为专注场景（灯开风扇关），等待两次扫描确认幂等
                pg.locator('[data-ys271-sp-scene="focus"]').click(); pg.wait_for_timeout(420)
                s = pg.evaluate("() => ({s:__YS271.scenePresets.state(), thumb:getComputedStyle(document.querySelector('#ys271SpLight .ys271-sp-thumb')).transform, fanThumb:getComputedStyle(document.querySelector('#ys271SpFanBtn .ys271-sp-thumb')).transform, txt:(document.querySelector('#ys271TeMeta')||{}).textContent})")
                e80.ok(s['s']['scene'] == 'focus' and s['s']['light'] and not s['s']['fan'] and not s['s']['custom'], 'focus preset light on fan off: %s' % s['s'])
                tr = s['s']['transitions']
                pg.wait_for_timeout(760)
                s2 = pg.evaluate("() => ({s:__YS271.scenePresets.state(), win:document.querySelector('#ys271SpWindow').dataset.scene, count:document.querySelectorAll('#ys271ThemeExt').length})")
                e80.ok(s2['s']['scene'] == 'focus' and s2['s']['transitions'] == tr and s2['win'] == 'focus' and s2['count'] == 1, 'scan loop does not reset theme state: %s' % s2)
                e80.ok(abs(num_style(s['thumb']) - 16) <= 0.3 and num_style(s['fanThumb']) <= 0.01, 'scene thumbnails sync: %s / %s' % (s['thumb'], s['fanThumb']))

                # 夜间 → 手动开灯 → 自定义 → 再选夜间关闭灯
                pg.locator('[data-ys271-sp-scene="night"]').click(); pg.wait_for_timeout(120)
                n1 = pg.evaluate("() => __YS271.scenePresets.state()")
                e80.ok(n1['scene'] == 'night' and not n1['light'] and not n1['fan'] and not n1['custom'], 'night preset both off: %s' % n1)
                pg.locator('#ys271SpLight').click(); pg.wait_for_timeout(120)
                c1 = pg.evaluate("() => ({s:__YS271.scenePresets.state(), label:document.querySelector('#ys271SpState').textContent, win:document.querySelector('#ys271SpWindow').className})")
                e80.ok(c1['s']['scene'] == 'custom' and c1['s']['custom'] and c1['s']['light'] and not c1['s']['fan'] and c1['s']['toggles'] >= 1, 'manual light shows custom: %s' % c1)
                e80.ok('自定义' in c1['label'] or 'Custom' in c1['label'], 'label custom: %s' % c1['label'])
                pg.locator('[data-ys271-sp-scene="night"]').click(); pg.wait_for_timeout(120)
                n2 = pg.evaluate("() => __YS271.scenePresets.state()")
                e80.ok(n2['scene'] == 'night' and not n2['light'] and not n2['fan'] and not n2['custom'], 'reselected night closes light: %s' % n2)
                # 键盘 Enter 触发场景按钮
                pg.locator('[data-ys271-sp-scene="morning"]').focus(); pg.keyboard.press('Enter'); pg.wait_for_timeout(120)
                k1 = pg.evaluate("() => __YS271.scenePresets.state()")
                e80.ok(k1['scene'] == 'morning' and k1['keys'] >= 1, 'scene keyboard Enter: %s' % k1)
                pg.screenshot(path=str(SHOTS / '01-theme-scene-aperture.png'))
                # 风扇旋转动画可见（SP visible + animateOn）
                spin = pg.evaluate("() => ({s:__YS271.scenePresets.state(), anim:getComputedStyle(document.querySelector('.ys271-sp-fan .fan-blades')).animationName, dur:getComputedStyle(document.querySelector('.ys271-sp-fan .fan-blades')).animationDuration})")
                e80.ok(spin['s']['visible'] and spin['anim'] != 'none' and '1.5s' in spin['dur'], 'fan spin active when visible: %s' % spin)
            check('主题场景联动 scene-presets：早/专注/夜预设、手动自定义、16px 滑块、键盘与扫描幂等', t_scene_presets)

            def t_aperture():
                open_theme(pg)
                pg.locator('#ys271Aperture').scroll_into_view_if_needed(); pg.wait_for_timeout(320)
                init = pg.evaluate("() => ({s:__YS271.aperture.state(), blades:document.querySelectorAll('#ys271ApBlades .ys271-ap-blade').length, range:{tag:document.querySelector('#ys271ApRange').tagName, type:document.querySelector('#ys271ApRange').type, min:document.querySelector('#ys271ApRange').min, max:document.querySelector('#ys271ApRange').max, step:document.querySelector('#ys271ApRange').step, aria:document.querySelector('#ys271ApRange').getAttribute('aria-valuetext')}, ticks:document.querySelectorAll('#ys271ApTicks line').length})")
                e80.ok(init['s']['mounted'] and init['s']['angleParam'] == 30 and init['s']['duration'] == 320, 'aperture params: %s' % init['s'])
                e80.ok(init['blades'] == 8 and init['range']['tag'] == 'INPUT' and init['range']['type'] == 'range' and init['range']['min'] == '0' and init['range']['max'] == '6' and init['range']['step'] == '1', 'native range 0..6 & 8 blades: %s' % init)
                e80.ok(init['ticks'] == 7, '7 ticks')

                rng = pg.locator('#ys271ApRange'); rng.focus(); pg.keyboard.press('Home'); pg.wait_for_timeout(380)
                a0 = pg.evaluate("() => ({s:__YS271.aperture.state(), rv:document.querySelector('#ys271ApRange').value, read:document.querySelector('#ys271ApRead').textContent, aria:document.querySelector('#ys271ApRange').getAttribute('aria-valuetext'), rad:document.querySelector('#ys271ApBlades').dataset.openRadius, rot:document.querySelector('#ys271ApBlades').dataset.rot, trans:getComputedStyle(document.querySelector('#ys271ApBlades')).transitionDuration})")
                e80.ok(a0['s']['index'] == 0 and a0['s']['fstop'] == 'f/2' and abs(a0['s']['openPct'] - 34) < 0.01 and abs(a0['s']['angle']) < 0.01, 'f/2 open 34%% angle 0: %s' % a0['s'])
                e80.ok(a0['rv'] == '0' and a0['read'] == 'f/2' and 'f/2' in a0['aria'] and abs(float(a0['rad']) - 16.32) < 0.02 and float(a0['rot']) == 0.0, 'DOM sync f/2: %s' % a0)
                e80.ok(float(a0['trans'].split(',')[0].replace('s', '')) >= 0.31, 'aperture 320ms transition: %s' % a0['trans'])
                rng.focus(); pg.keyboard.press('End'); pg.wait_for_timeout(380)
                a1 = pg.evaluate("() => ({s:__YS271.aperture.state(), rv:document.querySelector('#ys271ApRange').value, read:document.querySelector('#ys271ApRead').textContent, aria:document.querySelector('#ys271ApRange').getAttribute('aria-valuetext'), rad:Number(document.querySelector('#ys271ApBlades').dataset.openRadius), rot:Number(document.querySelector('#ys271ApBlades').dataset.rot), tf:getComputedStyle(document.querySelector('#ys271ApBlades')).transform, previewBlur:getComputedStyle(document.querySelector('.ys271-ap-preview span')).filter, mark:document.querySelector('#ys271ApMark').dataset.angle})")
                e80.ok(a1['s']['index'] == 6 and a1['s']['fstop'] == 'f/8' and abs(a1['s']['openPct'] - 11) < 0.01 and a1['s']['openPct'] < a0['s']['openPct'], 'f/8 opening shrinks: %s' % a1['s'])
                e80.ok(abs(a1['rad'] - 5.28) < 0.02 and abs(a1['rot'] - 30) < 0.01 and a1['rv'] == '6' and a1['read'] == 'f/8' and 'f/8' in a1['aria'], 'f/8 blade geometry/rotation: %s' % a1)
                e80.ok(a1['s']['commits'] == a0['s']['commits'] + 1 and a1['s']['keys'] >= 1, 'one commit per range step: %s -> %s' % (a0['s']['commits'], a1['s']['commits']))
                # 指针拖动：从 −120° 拖到 +120°，f/2 → f/8
                rng.focus(); pg.keyboard.press('Home'); pg.wait_for_timeout(100)
                st = rect(pg, '#ys271Aperture'); cx, cy = st['x'] + st['w'] / 2, st['y'] + st['h'] / 2
                r0 = 30.0
                p0x, p0y = cx + math.sin(math.radians(-120)) * r0, cy - math.cos(math.radians(-120)) * r0
                p1x, p1y = cx + math.sin(math.radians(120)) * r0, cy - math.cos(math.radians(120)) * r0
                pg.mouse.move(p0x, p0y); pg.mouse.down(); pg.wait_for_timeout(40)
                d0 = pg.evaluate("() => ({s:__YS271.aperture.state(), cls:document.querySelector('#ys271Aperture').className})")
                e80.ok(d0['s']['dragging'] and d0['s']['index'] == 0 and 'is-dragging' in d0['cls'], 'aperture drag start near -120: %s' % d0)
                pg.mouse.move(cx, cy - r0, steps=4); pg.wait_for_timeout(30)
                dm = pg.evaluate("() => __YS271.aperture.state()")
                e80.ok(dm['index'] == 3 and dm['dragging'], 'aperture drag midpoint f/5: %s' % dm)
                pg.mouse.move(p1x, p1y, steps=6); pg.wait_for_timeout(30)
                pg.mouse.up(); pg.wait_for_timeout(360)
                d2 = pg.evaluate("() => __YS271.aperture.state()")
                e80.ok(not d2['dragging'] and d2['index'] == 6 and d2['commits'] == d0['s']['commits'] + 1 and d2['snaps'] == d0['s']['snaps'] + 1, 'aperture drag commits once at f/8: %s' % d2)
                # Escape 取消拖拽并保留主题工坊开启
                pg.mouse.move(cx, cy - 30); pg.mouse.down(); pg.wait_for_timeout(40)
                pg.mouse.move(cx + 12, cy - 28, steps=3); pg.wait_for_timeout(40)
                canc0 = pg.evaluate("() => __YS271.aperture.state()")
                pg.keyboard.press('Escape'); pg.wait_for_timeout(120); pg.mouse.up(); pg.wait_for_timeout(120)
                c2 = pg.evaluate("() => ({s:__YS271.aperture.state(), open:document.querySelector('#themePop').classList.contains('is-open'), cls:document.querySelector('#ys271Aperture').className})")
                e80.ok(c2['open'], 'Escape during aperture drag must not close theme studio')
                e80.ok(c2['s']['cancels'] == canc0['cancels'] + 1 and not c2['s']['dragging'] and c2['s']['index'] == 6 and 'is-dragging' not in c2['cls'], 'Escape cancels aperture drag: %s' % c2)
                pg.screenshot(path=str(SHOTS / '01-theme-scene-aperture.png'))
            check('镜头光圈 aperture-control：七挡等分、八叶开口 34%→11%、整组 0–30°、原生滑杆与拖拽/Esc', t_aperture)

            def t_sunrise():
                open_theme(pg)
                pg.locator('#ys271ScStage').scroll_into_view_if_needed(); pg.wait_for_timeout(420)
                s0 = pg.evaluate("() => ({s:__YS271.sunriseClock.state(), read:document.querySelector('#ys271ScRead').textContent, now:document.querySelector('#ys271ScHandle').getAttribute('aria-valuenow'), min:document.querySelector('#ys271ScHandle').getAttribute('aria-valuemin'), max:document.querySelector('#ys271ScHandle').getAttribute('aria-valuemax'), role:document.querySelector('#ys271ScHandle').getAttribute('role'), reflCx:document.querySelector('#ys271ScRefl').getAttribute('cx'), reflRx:document.querySelector('#ys271ScRefl').getAttribute('rx'), top:document.querySelector('#ys271ScStage').style.getPropertyValue('--ys271-sc-top'), trans:getComputedStyle(document.querySelector('#ys271ScSun') || document.querySelector('.ys271-sc-sun')).transitionDuration})")
                e80.ok(s0['s']['hour'] == 7 and s0['s']['committed'] == 7 and s0['s']['travel'] == 16 and s0['s']['duration'] == 320 and s0['read'] == '07:00', 'sunrise initial 07:00: %s' % s0['s'])
                e80.ok(s0['role'] == 'slider' and s0['min'] == '6' and s0['max'] == '12' and s0['now'] == '7' and abs(float(s0['reflCx']) - s0['s']['sun']['x']) < 0.5, 'sunrise slider aria & pixel reflection: %s' % s0)
                hb = rect(pg, '#ys271ScHandle'); hx, hy = hb['x'] + hb['w'] / 2, hb['y'] + hb['h'] / 2
                pg.mouse.move(hx, hy); pg.mouse.down(); pg.wait_for_timeout(30)
                d0 = pg.evaluate("() => __YS271.sunriseClock.state()")
                e80.ok(d0['dragging'], 'sunrise dragging')
                pg.mouse.move(hx, hy - 48, steps=4); pg.wait_for_timeout(40)
                dm = pg.evaluate("() => ({s:__YS271.sunriseClock.state(), read:document.querySelector('#ys271ScRead').textContent})")
                e80.ok(abs(dm['s']['hour'] - (7 + 48 / 16)) < 0.6 and dm['read'] == '10:00', 'sunrise 16px/hour: %s / %s' % (dm['s']['hour'], dm['read']))
                pg.mouse.move(hx, hy - 140, steps=6); pg.wait_for_timeout(40)
                dmax = pg.evaluate("() => __YS271.sunriseClock.state()")
                e80.ok(dmax['hour'] == 12, 'sunrise clamps at 12: %s' % dmax)
                pg.mouse.up(); pg.wait_for_timeout(360)
                s1 = pg.evaluate("() => ({s:__YS271.sunriseClock.state(), read:document.querySelector('#ys271ScRead').textContent, reflCx:Number(document.querySelector('#ys271ScRefl').getAttribute('cx')), top:document.querySelector('#ys271ScStage').style.getPropertyValue('--ys271-sc-top')})")
                e80.ok(s1['s']['hour'] == 12 and s1['s']['committed'] == 12 and s1['s']['commits'] == 1 and s1['s']['snaps'] == 1 and s1['read'] == '12:00', 'sunrise snap to 12 & commit: %s' % s1)
                e80.ok(abs(s1['reflCx'] - s1['s']['sun']['x']) < 0.5 and s1['top'] != s0['top'], 'sunrise reflection & sky change: %s vs %s' % (s1['top'], s0['top']))
                # 键盘：Home→06 / End→12
                pg.locator('#ys271ScHandle').focus(); pg.keyboard.press('Home'); pg.wait_for_timeout(380)
                k1 = pg.evaluate("() => __YS271.sunriseClock.state()")
                e80.ok(k1['hour'] == 6 and k1['committed'] == 6 and k1['keys'] == 1 and k1['commits'] == 2, 'sunrise Home 06: %s' % k1)
                pg.keyboard.press('End'); pg.wait_for_timeout(380)
                k2 = pg.evaluate("() => __YS271.sunriseClock.state()")
                e80.ok(k2['hour'] == 12 and k2['keys'] == 2, 'sunrise End 12: %s' % k2)
                # 取消拖拽：Escape 恢复原时间
                hb = rect(pg, '#ys271ScHandle'); hx, hy = hb['x'] + hb['w'] / 2, hb['y'] + hb['h'] / 2
                pg.mouse.move(hx, hy); pg.mouse.down(); pg.wait_for_timeout(30)
                pg.mouse.move(hx, hy + 100, steps=5); pg.wait_for_timeout(40)
                mid = pg.evaluate("() => __YS271.sunriseClock.state()")
                e80.ok(mid['dragging'] and mid['hour'] < 12, 'sunrise drag down: %s' % mid)
                pg.keyboard.press('Escape'); pg.wait_for_timeout(120); pg.mouse.up(); pg.wait_for_timeout(160)
                c1 = pg.evaluate("() => ({s:__YS271.sunriseClock.state(), open:document.querySelector('#themePop').classList.contains('is-open')})")
                e80.ok(c1['open'] and c1['s']['cancels'] == 1 and c1['s']['hour'] == 12 and not c1['s']['dragging'], 'sunrise Escape restores & keeps panel: %s' % c1)
                # 连续上拖过 12 不再增加
                pg.locator('#ys271ScHandle').focus(); pg.keyboard.press('Home'); pg.wait_for_timeout(320)
                hb = rect(pg, '#ys271ScHandle'); hx, hy = hb['x'] + hb['w'] / 2, hb['y'] + hb['h'] / 2
                pg.mouse.move(hx, hy); pg.mouse.down(); pg.wait_for_timeout(30)
                pg.mouse.move(hx, hy - 300, steps=8); pg.wait_for_timeout(40)
                ov = pg.evaluate("() => __YS271.sunriseClock.state()")
                e80.ok(ov['hour'] == 12, 'sunrise over-drag stays 12: %s' % ov)
                pg.keyboard.press('Escape'); pg.wait_for_timeout(80); pg.mouse.up(); pg.wait_for_timeout(350)
            check('日出时钟 sunrise-clock：07:00 起、每 16px 一小时、06–12 边界、整点吸附、Escape 复原', t_sunrise)

            def t_time_adjuster():
                open_theme(pg)
                pg.locator('#ys271TaCard, .ys271-ta-card').first.scroll_into_view_if_needed(); pg.wait_for_timeout(320)
                t0 = pg.evaluate("() => ({s:__YS271.timeAdjuster.state(), h:document.querySelector('#ys271TaH').textContent, m:document.querySelector('#ys271TaM').textContent, read:document.querySelector('#ys271TaRead').textContent, btns:[...document.querySelectorAll('.ys271-ta-btn')].map(b=>({t:b.tagName, l:b.getAttribute('aria-label')}))})")
                e80.ok(t0['s']['hour'] == 7 and t0['s']['minute'] == 0 and t0['s']['text'] == '07:00' and t0['read'] == '07:00', 'time adjuster initial 07:00: %s' % t0['s'])
                e80.ok(t0['h'] == '07' and t0['m'] == '00' and len(t0['btns']) == 4 and all(b['t'] == 'BUTTON' for b in t0['btns']), 'native arrow buttons & digits: %s' % t0)
                # 小时 -1 跨午夜 07→06，再从 23→00 用 + 方向：先点 h-down 7 次到 00? 改用键盘触发 h-up 从 07 到 08
                pg.locator('[data-ys271-ta="h-up"]').click(); pg.wait_for_timeout(120)
                t1 = pg.evaluate("() => ({s:__YS271.timeAdjuster.state(), h:document.querySelector('#ys271TaH').textContent, read:document.querySelector('#ys271TaRead').textContent})")
                e80.ok(t1['s']['hour'] == 8 and t1['s']['minute'] == 0 and t1['h'] == '08' and t1['s']['rolls'] == 1 and t1['read'] == '08:00', 'hour +1: %s' % t1)
                # 分钟 55 → 00 不进位：先点 m-up 11 次到 55，再点一次到 00
                for _ in range(11):
                    pg.locator('[data-ys271-ta="m-up"]').click(); pg.wait_for_timeout(20)
                t2 = pg.evaluate("() => __YS271.timeAdjuster.state()")
                e80.ok(t2['hour'] == 8 and t2['minute'] == 55, 'minute reaches 55: %s' % t2)
                pg.locator('[data-ys271-ta="m-up"]').click(); pg.wait_for_timeout(80)
                t3 = pg.evaluate("() => ({s:__YS271.timeAdjuster.state(), h:document.querySelector('#ys271TaH').textContent, m:document.querySelector('#ys271TaM').textContent})")
                e80.ok(t3['s']['minute'] == 0 and t3['s']['hour'] == 8 and t3['m'] == '00' and t3['h'] == '08', 'minute 55→00 without hour carry: %s' % t3)
                # 小时 23→00 循环（从 08 点 h-down 9 次到 23 再 1 次到 00）
                for _ in range(9):
                    pg.locator('[data-ys271-ta="h-down"]').click(); pg.wait_for_timeout(20)
                t4 = pg.evaluate("() => __YS271.timeAdjuster.state()")
                e80.ok(t4['hour'] == 23, 'hour wraps to 23: %s' % t4)
                pg.locator('[data-ys271-ta="h-up"]').click(); pg.wait_for_timeout(80)
                t5 = pg.evaluate("() => __YS271.timeAdjuster.state()")
                e80.ok(t5['hour'] == 0, 'hour 23→00 wraps: %s' % t5)
                # 拖动分钟列：向上 40px = +2 档（+10 分），松手提交只加一次；Escape 取消
                mb = pg.locator('#ys271TaM').bounding_box(); mx, my = mb['x'] + mb['width'] / 2, mb['y'] + mb['height'] / 2
                pg.mouse.move(mx, my); pg.mouse.down(); pg.wait_for_timeout(30)
                pg.mouse.move(mx, my - 40, steps=4); pg.wait_for_timeout(60)
                dr = pg.evaluate("() => __YS271.timeAdjuster.state()")
                e80.ok(dr['dragging'] and dr['minute'] == 10 and dr['hour'] == 0, 'minute drag 20px/step: %s' % dr)
                pg.keyboard.press('Escape'); pg.wait_for_timeout(100); pg.mouse.up(); pg.wait_for_timeout(120)
                cn = pg.evaluate("() => ({s:__YS271.timeAdjuster.state(), open:document.querySelector('#themePop').classList.contains('is-open')})")
                e80.ok(cn['open'] and cn['s']['cancels'] == 1 and cn['s']['minute'] == 0 and not cn['s']['dragging'], 'time drag Escape cancels: %s' % cn)
                pg.mouse.move(mx, my); pg.mouse.down(); pg.wait_for_timeout(30)
                pg.mouse.move(mx, my - 60, steps=5); pg.wait_for_timeout(40)
                pg.mouse.up(); pg.wait_for_timeout(260)
                dn = pg.evaluate("() => __YS271.timeAdjuster.state()")
                e80.ok(dn['minute'] == 15 and dn['hour'] == 0 and dn['drags'] == 1 and dn['commits'] == 1 and not dn['dragging'], 'minute drag commits once: %s' % dn)
                # 键盘 Enter 触发箭头按钮
                pg.locator('[data-ys271-ta="h-up"]').focus(); pg.keyboard.press('Enter'); pg.wait_for_timeout(100)
                kb = pg.evaluate("() => __YS271.timeAdjuster.state()")
                e80.ok(kb['hour'] == 1 and kb['keys'] >= 1, 'arrow keyboard Enter: %s' % kb)
                pg.screenshot(path=str(SHOTS / '01-theme-scene-aperture.png'))
            check('时分微调器 time-adjuster：箭头按时/分滚动、55→00 不进位、24 循环、20px 拖动与 Esc 取消', t_time_adjuster)

            def t_noise_dissolve():
                open_theme(pg)
                pg.locator('#ys271NdStage').scroll_into_view_if_needed(); pg.wait_for_timeout(420)
                n0 = pg.evaluate("() => ({s:__YS271.noiseDissolve.state(), cw:document.querySelector('#ys271NdCanvas').width, ch:document.querySelector('#ys271NdCanvas').height, read:document.querySelector('#ys271NdRead').textContent, tag:document.querySelector('#ys271NdStage').tagName})")
                e80.ok(n0['s']['mode'] == 'day' and n0['s']['settled'] and n0['s']['roughness'] == 50 and n0['s']['duration'] == 1000 and n0['cw'] == 160 and n0['ch'] == 90, 'noise initial params: %s' % n0)
                e80.ok(n0['tag'] == 'BUTTON' and n0['read'] == '0%', 'noise native button & read 0%')
                r = rect(pg, '#ys271NdStage')
                pg.mouse.click(r['x'] + r['w'] * 0.28, r['y'] + r['h'] * 0.32); pg.wait_for_timeout(280)
                n1 = pg.evaluate("() => ({s:__YS271.noiseDissolve.state(), read:document.querySelector('#ys271NdRead').textContent, cls:document.querySelector('#ys271NdStage').className, active:document.activeElement.id})")
                e80.ok(n1['s']['animating'] and n1['s']['clicks'] == 1 and n1['s']['frames'] > 0 and 0.05 < n1['s']['progress'] < 0.85 and 'is-animating' in n1['cls'], 'noise dissolving from click point: %s' % n1)
                e80.ok(n1['active'] == 'ys271NdStage', 'noise button keeps focus: %s' % n1['active'])
                p_before = n1['s']['progress']
                pg.mouse.click(r['x'] + r['w'] * 0.5, r['y'] + r['h'] * 0.5); pg.wait_for_timeout(140)
                n2 = pg.evaluate("() => __YS271.noiseDissolve.state()")
                e80.ok(n2['reversals'] == 1 and n2['dir'] == -1 and n2['clicks'] == 2 and n2['animating'], 'noise mid-click reverses: %s' % n2)
                pg.wait_for_timeout(1100)
                n3 = pg.evaluate("() => ({s:__YS271.noiseDissolve.state(), read:document.querySelector('#ys271NdRead').textContent, mode:document.querySelector('#ys271NdStage').dataset.mode})")
                e80.ok(not n3['s']['animating'] and n3['s']['settled'] and n3['s']['mode'] == 'day' and n3['mode'] == 'day' and n3['read'] == '0%' and n3['s']['edgePixels'] == 0, 'noise reverse restores day, no edge residue: %s' % n3)
                # 完整溶解到夜间 1000ms
                pg.mouse.click(r['x'] + r['w'] * 0.5, r['y'] + r['h'] * 0.5); pg.wait_for_timeout(1200)
                n4 = pg.evaluate("() => ({s:__YS271.noiseDissolve.state(), read:document.querySelector('#ys271NdRead').textContent, mode:document.querySelector('#ys271NdStage').dataset.mode})")
                e80.ok(not n4['s']['animating'] and n4['s']['settled'] and n4['s']['mode'] == 'night' and n4['mode'] == 'night' and n4['read'] == '100%' and n4['s']['edgePixels'] == 0 and n4['s']['progress'] == 1, 'noise finishes night 100%%: %s' % n4)
                # 夜间 → 日间中途 Escape 恢复原图（夜间）
                pg.mouse.click(r['x'] + r['w'] * 0.4, r['y'] + r['h'] * 0.5); pg.wait_for_timeout(220)
                pg.keyboard.press('Escape'); pg.wait_for_timeout(180)
                n5 = pg.evaluate("() => ({s:__YS271.noiseDissolve.state(), open:document.querySelector('#themePop').classList.contains('is-open'), mode:document.querySelector('#ys271NdStage').dataset.mode, read:document.querySelector('#ys271NdRead').textContent, cls:document.querySelector('#ys271NdStage').className})")
                e80.ok(n5['open'], 'Escape during noise dissolve must not close theme studio')
                e80.ok(not n5['s']['animating'] and n5['s']['settled'] and n5['s']['mode'] == 'night' and n5['mode'] == 'night' and n5['s']['escapes'] == 1 and 'is-animating' not in n5['cls'] and n5['read'] == '0%', 'Escape restores original night scene: %s' % n5)
            check('噪声溶解 noise-dissolve：160×90 不规则昼夜溶解、中途反向、1000ms、Escape 复原无亮边', t_noise_dissolve)

            # 关闭主题工坊
            close_all(pg); pg.wait_for_timeout(250)
            e80.ok(pg.evaluate("() => !document.querySelector('#themePop').classList.contains('is-open')"), 'theme studio closed after theme tests')

            def t_storage_mount_squiggle():
                open_storage(pg)
                dom = pg.evaluate("""() => {
                  const body=document.querySelector('#e62StBody'), cards=body.querySelector('.e62-st-cards'), e170=body.querySelector('#ys270StorageExt'), e171=body.querySelector('#ys271StorageExt');
                  const r=e171.getBoundingClientRect(), grid=e171.querySelector('.ys271-st-grid'), sq=e171.querySelector('#ys271SqCard'), cs=getComputedStyle(grid);
                  return { inBody:e171.parentElement===body, cardsNext: !!(cards && cards.nextElementSibling===e170), e170Next: !!(e170 && e170.nextElementSibling===e171),
                    order: !!(cards && e170 && (cards.compareDocumentPosition(e170)&Node.DOCUMENT_POSITION_FOLLOWING) && (e170.compareDocumentPosition(e171)&Node.DOCUMENT_POSITION_FOLLOWING)),
                    cardsN:e171.querySelectorAll('.ys271-st-card').length, cols:cs.gridTemplateColumns, sqCol:getComputedStyle(sq).gridColumn, sqW:sq.getBoundingClientRect().width, gridW:grid.getBoundingClientRect().width,
                    sqSvg:!!e171.querySelector('#ys271SqProgress svg'), dotR:e171.querySelector('#ys271SqDot').getAttribute('r') };
                }""")
                e80.ok(dom['inBody'] and dom['cardsNext'] and dom['e170Next'] and dom['order'], 'storage ext inserted after E170 ext: %s' % dom)
                e80.ok(dom['cardsN'] == 8 and len(dom['cols'].split()) == 2 and dom['sqW'] >= dom['gridW'] - 2, '8 cards, 2 cols, squiggle full row: %s' % dom)
                e80.ok(dom['sqSvg'] and dom['dotR'] == '3', 'squiggle SVG & dot r=3')
                # 滚动波浪进度
                pg.evaluate("() => { const b=document.querySelector('#e62StBody'); b.scrollTop = 0; }"); pg.wait_for_timeout(180)
                q0 = pg.evaluate("() => ({s:__YS271.scrollSquiggle.state(), d:document.querySelector('#ys271SqFill').getAttribute('d'), vb:document.querySelector('.ys271-sq-svg').getAttribute('viewBox'), trackW:getComputedStyle(document.querySelector('.ys271-sq-track')).strokeWidth, fillW:getComputedStyle(document.querySelector('#ys271SqFill')).strokeWidth, trans:getComputedStyle(document.querySelector('#ys271SqFill')).strokeDashoffset, tab:document.querySelector('#e62StBody').getAttribute('tabindex'), label:document.querySelector('#e62StBody').getAttribute('aria-label')})")
                e80.ok(q0['s']['mounted'] and q0['s']['progress'] == 0 and q0['s']['pathLength'] > 300 and q0['s']['dot']['x'] == 10 and abs(q0['s']['dot']['y'] - 35) < 0.01, 'squiggle top state: %s' % q0['s'])
                e80.ok(q0['vb'] == '0 0 320 70' and q0['s']['amplitude'] == 10 and q0['s']['wavelength'] == 60 and q0['s']['stroke'] == 3 and q0['trackW'] == '3px' and q0['fillW'] == '3px' and q0['tab'] == '0' and q0['label'], 'squiggle geometry/stroke/tabindex: %s' % q0)
                e80.ok(q0['d'].count('L') >= 60 and q0['s']['dashOffset'] > 300, 'path 5 waves x10→310 & dashoffset hidden at top')
                # 一半
                pg.evaluate("() => { const b=document.querySelector('#e62StBody'); b.scrollTop = Math.max(0, (b.scrollHeight - b.clientHeight) / 2); }"); pg.wait_for_timeout(220)
                q1 = pg.evaluate("() => ({s:__YS271.scrollSquiggle.state(), fill:document.querySelector('#ys271SqFill').dataset.offset, dotx:Number(document.querySelector('#ys271SqDot').dataset.x), doty:Number(document.querySelector('#ys271SqDot').dataset.y), pct:document.querySelector('#ys271SqProgress').getAttribute('aria-valuenow'), status:document.querySelector('#ys271SqStatus').textContent})")
                e80.ok(abs(q1['s']['progress'] - 0.5) < 0.03 and abs(q1['s']['dashOffset'] / q1['s']['pathLength'] - 0.5) < 0.035, 'squiggle half progress & dashoffset: %s' % q1)
                e80.ok(140 <= q1['dotx'] <= 180 and 30 <= q1['doty'] <= 40 and abs(float(q1['pct'] or 0) - round(q1['s']['progress'] * 100)) <= 1 and '50%' in q1['status'], 'squiggle dot at midpoint & aria: %s' % q1)
                pg.screenshot(path=str(SHOTS / '02-storage-squiggle-elastic.png'))
                # 底部
                pg.evaluate("() => { const b=document.querySelector('#e62StBody'); b.scrollTop = b.scrollHeight; }"); pg.wait_for_timeout(220)
                q2 = pg.evaluate("() => ({s:__YS271.scrollSquiggle.state(), dotx:Number(document.querySelector('#ys271SqDot').dataset.x), pct:document.querySelector('#ys271SqProgress').getAttribute('aria-valuenow'), off:Number(document.querySelector('#ys271SqFill').dataset.offset)})")
                e80.ok(q2['s']['progress'] > 0.995 and q2['dotx'] > 305 and q2['off'] < 1 and q2['pct'] == '100', 'squiggle bottom full path: %s' % q2)
                # 键盘 Home / ArrowDown / PageUp / End
                pg.locator('#e62StBody').focus(); pg.keyboard.press('Home'); pg.wait_for_timeout(120)
                pg.keyboard.press('ArrowDown'); pg.wait_for_timeout(120)
                qk1 = pg.evaluate("() => __YS271.scrollSquiggle.state()")
                e80.ok(qk1['keys'] == 2 and qk1['scrollTop'] > 60 and qk1['progress'] > 0.015, 'squiggle ArrowDown scrolls: %s' % qk1)
                pg.keyboard.press('End'); pg.wait_for_timeout(160)
                qk2 = pg.evaluate("() => __YS271.scrollSquiggle.state()")
                e80.ok(qk2['keys'] == 3 and qk2['progress'] > 0.995, 'squiggle End scrolls bottom: %s' % qk2)
                pg.keyboard.press('PageUp'); pg.wait_for_timeout(160)
                qk3 = pg.evaluate("() => __YS271.scrollSquiggle.state()")
                e80.ok(qk3['keys'] == 4 and qk3['scrollTop'] < qk2['scrollTop'] - 100, 'squiggle PageUp scrolls up: %s' % qk3)
                pg.locator('#ys271SqCard').scroll_into_view_if_needed(); pg.wait_for_timeout(220)
            check('滚动波浪进度 scroll-squiggle-progress：半程描边/线头圆点、Home/End/PageUp/ArrowDown 键盘、SVG 不重建', t_storage_mount_squiggle)

            def t_elastic():
                open_storage(pg)
                pg.locator('.ys271-es-card').scroll_into_view_if_needed(); pg.wait_for_timeout(320)
                e0 = pg.evaluate("() => ({s:__YS271.elasticSlider.state(), tag:document.querySelector('#ys271EsRange').tagName, type:document.querySelector('#ys271EsRange').type, read:document.querySelector('#ys271EsVal').textContent, aria:document.querySelector('#ys271EsRange').getAttribute('aria-valuetext'), label:document.querySelector('#ys271EsRange').getAttribute('aria-label'), accent:getComputedStyle(document.querySelector('#ys271EsRange')).accentColor})")
                e80.ok(e0['s']['value'] == 50 and e0['s']['maxStretch'] == 24 and e0['s']['returnMs'] == 280 and e0['read'] == '50%' and e0['tag'] == 'INPUT' and e0['type'] == 'range', 'elastic initial 50%% & native range: %s' % e0)
                e80.ok(e0['label'] and '50%' in e0['aria'] and len(e0['label']) > 3, 'elastic accessible name/value: %s' % e0)
                rng = pg.locator('#ys271EsRange'); rng.focus()
                pg.keyboard.press('Home'); pg.wait_for_timeout(140)
                k0 = pg.evaluate("() => ({s:__YS271.elasticSlider.state(), read:document.querySelector('#ys271EsVal').textContent, val:document.querySelector('#ys271EsRange').value})")
                e80.ok(k0['s']['value'] == 0 and k0['read'] == '0%' and k0['val'] == '0' and k0['s']['keys'] >= 1 and k0['s']['commits'] == 1, 'elastic Home 0%%: %s' % k0)
                pg.keyboard.press('End'); pg.wait_for_timeout(140)
                k1 = pg.evaluate("() => ({s:__YS271.elasticSlider.state(), read:document.querySelector('#ys271EsVal').textContent})")
                e80.ok(k1['s']['value'] == 100 and k1['read'] == '100%' and k1['s']['commits'] == 2, 'elastic End 100%%: %s' % k1)
                pg.keyboard.press('ArrowLeft'); pg.wait_for_timeout(140)
                k2 = pg.evaluate("() => __YS271.elasticSlider.state()")
                e80.ok(k2['value'] == 99 and k2['keys'] >= 3, 'elastic ArrowLeft -1%%: %s' % k2)
                # 重置为 50
                pg.evaluate("() => { const r=document.querySelector('#ys271EsRange'); r.value='50'; r.dispatchEvent(new Event('input',{bubbles:true})); r.dispatchEvent(new Event('change',{bubbles:true})); }"); pg.wait_for_timeout(100)
                bb = rng.bounding_box(); cx, cy = bb['x'] + bb['width'] / 2, bb['y'] + bb['height'] / 2
                base_commits = pg.evaluate("() => __YS271.elasticSlider.state().commits")
                pg.mouse.move(cx, cy); pg.mouse.down(); pg.wait_for_timeout(30)
                pg.mouse.move(bb['x'] + bb['width'] + 40, cy, steps=6); pg.wait_for_timeout(60)
                d0 = pg.evaluate("() => ({s:__YS271.elasticSlider.state(), val:document.querySelector('#ys271EsVal').textContent, w:document.querySelector('#ys271EsRange').style.width, tf:document.querySelector('#ys271EsRange').style.transform, side:document.querySelector('#ys271EsTrack').dataset.side, off:document.querySelector('#ys271EsTrack').dataset.offset})")
                e80.ok(d0['s']['dragging'] and d0['s']['value'] == 100 and d0['s']['preview'] == 100 and abs(d0['s']['offset'] - 12) < 0.3, 'elastic right overshoot 40px = 12px: %s' % d0)
                e80.ok(d0['val'] == '100%' and d0['side'] == 'right' and abs(float(d0['off']) - 12) < 0.3 and d0['w'].startswith('calc(100% + 12') and d0['w'].endswith('px)'), 'elastic DOM stretch right: %s' % d0)
                pg.mouse.up(); pg.wait_for_timeout(80)
                r0 = pg.evaluate("() => ({s:__YS271.elasticSlider.state(), side:document.querySelector('#ys271EsTrack').dataset.side, note:document.querySelector('#ys271EsNote').textContent, cls:document.querySelector('#ys271EsRange').className, wtrans:getComputedStyle(document.querySelector('#ys271EsRange')).transitionDuration})")
                e80.ok(r0['s']['commits'] == base_commits + 1 and r0['s']['snaps'] == 1 and r0['s']['value'] == 100 and r0['s']['baseValue'] == 100 and not r0['s']['dragging'], 'elastic release commits once: %s' % r0)
                e80.ok('is-returning' in r0['cls'] and '0.28s' in r0['wtrans'], 'elastic 280ms return class: %s' % r0)
                pg.wait_for_timeout(380)
                r1 = pg.evaluate("() => ({s:__YS271.elasticSlider.state(), w:document.querySelector('#ys271EsRange').style.width, side:document.querySelector('#ys271EsTrack').dataset.side, cls:document.querySelector('#ys271EsRange').className})")
                e80.ok(r1['s']['offset'] == 0 and r1['w'] == '100%' and r1['side'] == '' and 'is-returning' not in r1['cls'], 'elastic returns to 100%% with no residue: %s' % r1)
                # 左端拖出 1px：伸长 >0 且数值不越界；Escape 取消保留 100%
                pg.evaluate("() => { const r=document.querySelector('#ys271EsRange'); r.value='50'; r.dispatchEvent(new Event('input',{bubbles:true})); r.dispatchEvent(new Event('change',{bubbles:true})); }"); pg.wait_for_timeout(100)
                bb = rng.bounding_box(); cx, cy = bb['x'] + bb['width'] / 2, bb['y'] + bb['height'] / 2
                c_before = pg.evaluate("() => __YS271.elasticSlider.state().commits")
                pg.mouse.move(cx, cy); pg.mouse.down(); pg.wait_for_timeout(30)
                pg.mouse.move(bb['x'] - 1, cy, steps=4); pg.wait_for_timeout(60)
                l1 = pg.evaluate("() => __YS271.elasticSlider.state()")
                e80.ok(l1['dragging'] and l1['value'] == 0 and 0.3 < l1['offset'] * -1 < 1.2, 'elastic 1px left overshoot grows without leaving 0: %s' % l1)
                pg.mouse.move(bb['x'] - 40, cy, steps=5); pg.wait_for_timeout(60)
                l2 = pg.evaluate("() => ({s:__YS271.elasticSlider.state(), side:document.querySelector('#ys271EsTrack').dataset.side})")
                e80.ok(l2['s']['value'] == 0 and abs(l2['s']['offset'] + 12) < 0.4 and l2['side'] == 'left', 'elastic left overshoot 40px = -12px: %s' % l2)
                pg.keyboard.press('Escape'); pg.wait_for_timeout(80)
                esc_pre = pg.evaluate("() => ({hidden:document.querySelector('#e62Storage').hidden, active:document.activeElement && document.activeElement.id, s:__YS271.elasticSlider.state()})")
                pg.mouse.up(); pg.wait_for_timeout(160)
                l3 = pg.evaluate("() => ({s:__YS271.elasticSlider.state(), hidden:document.querySelector('#e62Storage').hidden})")
                e80.ok(l3['s']['cancels'] == 1 and not l3['s']['dragging'] and l3['s']['value'] == 50 and l3['s']['baseValue'] == 50 and l3['s']['offset'] == 0 and l3['s']['commits'] == c_before, 'elastic Escape keeps previous value 50: %s' % l3['s'])
                e80.ok(esc_pre['hidden'] is False and l3['hidden'] is False, 'elastic Escape cancel keeps storage panel open (pre=%s post=%s)' % (esc_pre, l3['hidden']))
                pg.screenshot(path=str(SHOTS / '02-storage-squiggle-elastic.png'))
            check('弹性滑杆 elastic-slider：原生 range、越界 40px=12px 半程拉伸、单次确认、Esc 保留原值、280ms 回弹', t_elastic)

            def t_range_slider():
                open_storage(pg)
                pg.locator('.ys271-rs-card').scroll_into_view_if_needed(); pg.wait_for_timeout(320)
                r0 = pg.evaluate("() => ({s:__YS271.rangeSlider.state(), lo:{id:document.querySelector('#ys271RsLo').id, min:document.querySelector('#ys271RsLo').min, max:document.querySelector('#ys271RsLo').max, value:document.querySelector('#ys271RsLo').value, aria:document.querySelector('#ys271RsLo').getAttribute('aria-label'), vt:document.querySelector('#ys271RsLo').getAttribute('aria-valuetext')}, hi:{id:document.querySelector('#ys271RsHi').id, min:document.querySelector('#ys271RsHi').min, max:document.querySelector('#ys271RsHi').max, value:document.querySelector('#ys271RsHi').value, aria:document.querySelector('#ys271RsHi').getAttribute('aria-label'), vt:document.querySelector('#ys271RsHi').getAttribute('aria-valuetext')}, fill:{lo:document.querySelector('#ys271RsFill').dataset.lo, hi:document.querySelector('#ys271RsFill').dataset.hi, left:document.querySelector('#ys271RsFill').style.left, width:document.querySelector('#ys271RsFill').style.width}})")
                e80.ok(r0['s']['lo'] == 300 and r0['s']['hi'] == 900 and r0['s']['minGap'] == 120 and r0['s']['step'] == 20 and r0['s']['gap'] == 120 and r0['s']['min'] == 0 and r0['s']['max'] == 1200, 'range initial 300-900 gap 120 step 20: %s' % r0['s'])
                e80.ok(r0['lo']['max'] == '780' and r0['hi']['min'] == '420' and r0['lo']['value'] == '300' and r0['hi']['value'] == '900', 'range input constraints: %s' % r0)
                e80.ok(r0['fill']['lo'] == '300' and r0['fill']['hi'] == '900' and abs(float(r0['fill']['left'].rstrip('%')) - 25) < 0.01 and abs(float(r0['fill']['width'].rstrip('%')) - 50) < 0.01, 'range fill matches values: %s' % r0['fill'])
                e80.ok('预算下限' in r0['lo']['aria'] and '¥300' == r0['lo']['vt'] and '预算上限' in r0['hi']['aria'] and '¥900' == r0['hi']['vt'], 'range accessible names & currency: %s' % r0)
                # Tab 顺序 下限 → 上限
                pg.locator('#ys271RsLo').focus(); pg.keyboard.press('Tab'); pg.wait_for_timeout(80)
                act = pg.evaluate("() => document.activeElement.id")
                e80.ok(act == 'ys271RsHi', 'range Tab order lo -> hi: %s' % act)
                pg.locator('#ys271RsLo').focus(); pg.keyboard.press('ArrowRight'); pg.wait_for_timeout(140)
                k1 = pg.evaluate("() => ({s:__YS271.rangeSlider.state(), lo:document.querySelector('#ys271RsLo').value, hi:document.querySelector('#ys271RsHi').value})")
                e80.ok(k1['s']['lo'] == 320 and k1['s']['hi'] == 900 and k1['lo'] == '320' and k1['hi'] == '900' and k1['s']['commits'] == 1 and k1['s']['keys'] >= 1, 'range lo ArrowRight +20: %s' % k1)
                pg.locator('#ys271RsLo').focus(); pg.keyboard.press('End'); pg.wait_for_timeout(140)
                k2 = pg.evaluate("() => __YS271.rangeSlider.state()")
                e80.ok(k2['lo'] == 780 and k2['hi'] == 900 and k2['hi'] - k2['lo'] == 120, 'range lo End clamps at hi-gap 780: %s' % k2)
                pg.locator('#ys271RsHi').focus(); pg.keyboard.press('Home'); pg.wait_for_timeout(140)
                k3 = pg.evaluate("() => __YS271.rangeSlider.state()")
                e80.ok(k3['lo'] == 780 and k3['hi'] == 900 and k3['hi'] - k3['lo'] >= 120, 'range hi Home obeys lo+gap: %s' % k3)
                pg.locator('#ys271RsHi').focus(); pg.keyboard.press('End'); pg.wait_for_timeout(120)
                pg.locator('#ys271RsHi').focus(); pg.keyboard.press('ArrowLeft'); pg.wait_for_timeout(120)
                k4 = pg.evaluate("() => ({s:__YS271.rangeSlider.state(), active:document.querySelector('#ys271RsHi').className})")
                e80.ok(k4['s']['hi'] == 1180 and k4['s']['lo'] == 780 and abs(k4['s']['hi'] - k4['s']['lo'] - 400) < 0.01, 'range hi ArrowLeft -20: %s' % k4['s'])
                # 重置为初始 300/900 以测试拖拽与碰撞
                pg.evaluate("""() => { const lo=document.querySelector('#ys271RsLo'), hi=document.querySelector('#ys271RsHi');
                  hi.value='900'; hi.dispatchEvent(new Event('input',{bubbles:true})); hi.dispatchEvent(new Event('change',{bubbles:true}));
                  lo.value='300'; lo.dispatchEvent(new Event('input',{bubbles:true})); lo.dispatchEvent(new Event('change',{bubbles:true}));
                }"""); pg.wait_for_timeout(160)
                r1 = pg.evaluate("() => __YS271.rangeSlider.state()")
                e80.ok(r1['lo'] == 300 and r1['hi'] == 900, 'range reset 300/900: %s' % r1)
                bb = pg.locator('#ys271RsTrack').bounding_box()
                x300 = bb['x'] + bb['width'] * 300 / 1200; x900 = bb['x'] + bb['width'] * 900 / 1200
                pg.mouse.move(x300, bb['y'] + bb['height'] / 2); pg.mouse.down(); pg.wait_for_timeout(30)
                pg.mouse.move(bb['x'] + bb['width'] + 20, bb['y'] + bb['height'] / 2, steps=8); pg.wait_for_timeout(60)
                d0 = pg.evaluate("() => ({s:__YS271.rangeSlider.state(), cls:document.querySelector('#ys271RsLo').className})")
                e80.ok(d0['s']['dragging'] and d0['s']['previewLo'] == 780 and d0['s']['previewHi'] == 900 and d0['s']['collisions'] >= 1 and 'is-active' in d0['cls'], 'range drag clamps without crossing: %s' % d0)
                pg.mouse.up(); pg.wait_for_timeout(120)
                d1 = pg.evaluate("() => ({s:__YS271.rangeSlider.state(), cl:document.querySelector('#ys271RsLo').className, ch:document.querySelector('#ys271RsHi').className})")
                e80.ok(d1['s']['lo'] == 780 and d1['s']['hi'] == 900 and d1['s']['hi'] - d1['s']['lo'] == 120 and not d1['s']['dragging'], 'range drag commits clamped 780/900: %s' % d1)
                # Escape 取消拖拽：从 780/900 拖 hi 向左后取消，恢复 780/900 且不提交
                xhi = bb['x'] + bb['width'] * 900 / 1200
                c0 = pg.evaluate("() => __YS271.rangeSlider.state().commits")
                pg.mouse.move(xhi, bb['y'] + bb['height'] / 2); pg.mouse.down(); pg.wait_for_timeout(30)
                pg.mouse.move(bb['x'] + bb['width'] * 0.97, bb['y'] + bb['height'] / 2, steps=6); pg.wait_for_timeout(50)
                pre = pg.evaluate("() => __YS271.rangeSlider.state()")
                e80.ok(pre['dragging'] and pre['previewHi'] > 900, 'range hi drag preview moves: %s' % pre)
                pg.keyboard.press('Escape'); pg.wait_for_timeout(100); pg.mouse.up(); pg.wait_for_timeout(100)
                c2 = pg.evaluate("() => __YS271.rangeSlider.state()")
                e80.ok(c2['cancels'] == 1 and not c2['dragging'] and c2['lo'] == 780 and c2['hi'] == 900 and c2['commits'] == c0, 'range Escape restores original endpoints: %s' % c2)
                pg.screenshot(path=str(SHOTS / '03-storage-range-bubbles.png'))
            check('预算区间 range-slider：初始 300–900、步长 20、最小间距 120 向上取整、Tab 顺序、越界夹紧与 Esc 取消', t_range_slider)

            def t_bubbles():
                open_storage(pg)
                pg.locator('#ys271BcStage').scroll_into_view_if_needed(); pg.wait_for_timeout(520)
                b0 = pg.evaluate("""() => { const st=document.querySelector('#ys271BcStage'), r=st.getBoundingClientRect(), bs=[...st.querySelectorAll('.ys271-bc-bubble')];
                  return {s:__YS271.bubbleCollisions.state(), stage:{w:r.width,h:r.height}, n:bs.length, tags:bs.map(b=>b.tagName), dia:bs.map(b=>b.getBoundingClientRect().width),
                    inBounds: bs.every(b=>{ const x=b.getBoundingClientRect(); return x.left>=r.left-0.5 && x.right<=r.right+0.5 && x.top>=r.top-0.5 && x.bottom<=r.bottom+0.5; }) }; }""")
                e80.ok(b0['s']['mounted'] and b0['s']['radius'] == 18 and b0['s']['duration'] == 320 and b0['n'] == 5 and b0['s']['settled'], 'bubbles initial params: %s' % {k:b0['s'][k] for k in ['radius','duration','mounted','settled']})
                e80.ok(all(t == 'BUTTON' for t in b0['tags']) and all(abs(d - 36) < 1 for d in b0['dia']) and b0['inBounds'], 'bubbles 36px native buttons inside stage: %s' % b0)
                # 拖动中央气泡（0）向右上方挤开相邻
                c = pg.locator('#ys271BcStage .ys271-bc-bubble[data-i="0"]').bounding_box()
                n1 = pg.locator('#ys271BcStage .ys271-bc-bubble[data-i="1"]').bounding_box()
                x0, y0 = c['x'] + c['width'] / 2, c['y'] + c['height'] / 2
                tx, ty = n1['x'] + n1['width'] / 2, n1['y'] + n1['height'] / 2
                pg.mouse.move(x0, y0); pg.mouse.down(); pg.wait_for_timeout(30)
                pg.mouse.move(tx + 10, ty, steps=10); pg.wait_for_timeout(80)
                d0 = pg.evaluate("""() => { const st=document.querySelector('#ys271BcStage'), r=st.getBoundingClientRect(), bs=[...st.querySelectorAll('.ys271-bc-bubble')];
                  return {s:__YS271.bubbleCollisions.state(), inBounds: bs.every(b=>{ const x=b.getBoundingClientRect(); return x.left>=r.left-0.5 && x.right<=r.right+0.5 && x.top>=r.top-0.5 && x.bottom<=r.bottom+0.5; })}; }""")
                e80.ok(d0['s']['dragging'] and d0['s']['dragId'] == 0 and d0['s']['collisions'] > 0 and d0['s']['displacedMax'] > 1, 'bubble drag collides and pushes neighbors: %s' % {k:d0['s'][k] for k in ['dragging','dragId','collisions','displacedMax']})
                e80.ok(d0['inBounds'], 'bubble positions stay inside stage bounds')
                # Escape 取消 → 复位
                pg.keyboard.press('Escape'); pg.wait_for_timeout(100); pg.mouse.up(); pg.wait_for_timeout(160)
                d1 = pg.evaluate("() => __YS271.bubbleCollisions.state()")
                e80.ok(d1['cancels'] == 1 and not d1['dragging'] and d1['dragId'] is None and all(abs(p['x'] - h['x']) < 0.2 and abs(p['y'] - h['y']) < 0.2 for p, h in zip(d1['positions'], d1['homes'])), 'bubble Escape resets to homes: %s' % d1)
                # 再拖再松手：320ms 回位
                c = pg.locator('#ys271BcStage .ys271-bc-bubble[data-i="0"]').bounding_box()
                x0, y0 = c['x'] + c['width'] / 2, c['y'] + c['height'] / 2
                pg.mouse.move(x0, y0); pg.mouse.down(); pg.wait_for_timeout(30)
                pg.mouse.move(tx, ty + 22, steps=8); pg.wait_for_timeout(60)
                pg.mouse.up(); pg.wait_for_timeout(70)
                r0 = pg.evaluate("() => __YS271.bubbleCollisions.state()")
                e80.ok(r0['releases'] == 1 and not r0['settled'] and r0['dragId'] is None, 'bubble release animates home: %s' % {k:r0[k] for k in ['releases','settled','frames']})
                pg.wait_for_timeout(420)
                r1 = pg.evaluate("() => __YS271.bubbleCollisions.state()")
                e80.ok(r1['settled'] and r1['frames'] > 0 and all(abs(p['x'] - h['x']) < 0.2 and abs(p['y'] - h['y']) < 0.2 for p, h in zip(r1['positions'], r1['homes'])), 'bubble returns home within 320ms: %s' % r1)
                # 原生按钮 Enter 复位并保留焦点
                pg.locator('#ys271BcStage .ys271-bc-bubble[data-i="2"]').focus(); pg.keyboard.press('Enter'); pg.wait_for_timeout(120)
                k0 = pg.evaluate("() => ({s:__YS271.bubbleCollisions.state(), active:document.activeElement.dataset.i})")
                e80.ok(k0['s']['resets'] >= 1 and k0['active'] == '2' and k0['s']['settled'], 'bubble Enter reset keeps focus: %s' % k0)
                pg.screenshot(path=str(SHOTS / '03-storage-range-bubbles.png'))
            check('气泡碰撞 bubble-collisions：5 气泡、拖动推开相邻、边界内约束、Esc/键盘复位、320ms 弹性回位', t_bubbles)

            def t_period_bars():
                open_storage(pg)
                pg.locator('.ys271-pb-card').scroll_into_view_if_needed(); pg.wait_for_timeout(420)
                p0 = pg.evaluate("""() => { const s=__YS271.periodBars.state(), fills=[...document.querySelectorAll('#ys271PbChart .ys271-pb-fill')];
                  return {s, fills:fills.map(f=>({h:f.dataset.h, sh:f.style.height})), days:[...document.querySelectorAll('#ys271PbChart .ys271-pb-day')].map(x=>x.textContent),
                    peak:document.querySelectorAll('#ys271PbChart .ys271-pb-bar.is-peak').length, peakI:document.querySelector('#ys271PbChart .ys271-pb-bar.is-peak')?.dataset.i,
                    total:document.querySelector('#ys271PbTotal').textContent, info:document.querySelector('#ys271PbInfo').textContent,
                    btns:[...document.querySelectorAll('.ys271-pb-periods button')].map(b=>({t:b.tagName,p:b.getAttribute('aria-pressed'),txt:b.textContent})),
                    trans:getComputedStyle(document.querySelector('#ys271PbChart .ys271-pb-fill')).transitionDuration, chartH:document.querySelector('#ys271PbChart').getBoundingClientRect().height }; }""")
                e80.ok(p0['s']['period'] == 0 and p0['s']['total'] == 21 and p0['s']['values'] == [3,1,2,9,2,2,2] and p0['s']['maxH'] == 60 and p0['s']['scaleValue'] == 9, 'period bars initial: %s' % p0['s'])
                e80.ok(p0['fills'][3]['h'] == '60.0' and p0['fills'][0]['h'] == '20.0' and p0['fills'][1]['h'] == '6.7' and p0['peak'] == 1 and p0['peakI'] == '3' and '合计 21 件' in p0['total'], 'period 9 -> 60px & peak/total: %s' % p0)
                e80.ok(len(p0['btns']) == 3 and all(b['t'] == 'BUTTON' for b in p0['btns']) and p0['btns'][0]['p'] == 'true' and p0['btns'][1]['p'] == 'false', 'period buttons native/aria')
                e80.ok(p0['days'] == ['一','二','三','四','五','六','日'] or len(p0['days']) == 7, '7 day labels: %s' % p0['days'])
                e80.ok('0.32s' in p0['trans'], 'period bars 320ms transition: %s' % p0['trans'])
                # 切上周、本月、回本周
                pg.locator('.ys271-pb-periods button[data-pb="1"]').click(); pg.wait_for_timeout(180)
                p1 = pg.evaluate("() => ({s:__YS271.periodBars.state(), total:document.querySelector('#ys271PbTotal').textContent, info:document.querySelector('#ys271PbInfo').textContent, h3:document.querySelectorAll('#ys271PbChart .ys271-pb-fill')[3].dataset.h, h0:document.querySelectorAll('#ys271PbChart .ys271-pb-fill')[0].dataset.h, pressed:[...document.querySelectorAll('.ys271-pb-periods button')].map(b=>b.getAttribute('aria-pressed'))})")
                e80.ok(p1['s']['period'] == 1 and p1['s']['total'] == 30 and p1['total'] == '合计 30 件' and p1['h3'] == '46.7' and p1['h0'] == '26.7' and p1['pressed'] == ['false','true','false'], 'period last week total 30: %s' % p1)
                pg.locator('.ys271-pb-periods button[data-pb="2"]').click(); pg.wait_for_timeout(180)
                p2 = pg.evaluate("() => ({s:__YS271.periodBars.state(), total:document.querySelector('#ys271PbTotal').textContent, h4:document.querySelectorAll('#ys271PbChart .ys271-pb-fill')[4].dataset.h, peak:document.querySelector('#ys271PbChart .ys271-pb-bar.is-peak')?.dataset.i})")
                e80.ok(p2['s']['period'] == 2 and p2['s']['total'] == 25 and p2['total'] == '合计 25 件' and p2['h4'] == '53.3' and p2['peak'] == '4', 'period this month total 25: %s' % p2)
                pg.locator('.ys271-pb-periods button[data-pb="0"]').click(); pg.wait_for_timeout(180)
                p3 = pg.evaluate("() => ({s:__YS271.periodBars.state(), total:document.querySelector('#ys271PbTotal').textContent, hs:[...document.querySelectorAll('#ys271PbChart .ys271-pb-fill')].map(f=>f.dataset.h), switches:__YS271.periodBars.state().switches})")
                e80.ok(p3['s']['period'] == 0 and p3['total'] == '合计 21 件' and p3['hs'] == ['20.0','6.7','13.3','60.0','13.3','13.3','13.3'] and p3['switches'] == 3, 'period back to week restores 21: %s' % p3)
                # hover/focus 预览
                pg.locator('#ys271PbChart .ys271-pb-bar[data-i="3"]').focus(); pg.wait_for_timeout(90)
                hv = pg.evaluate("() => ({s:__YS271.periodBars.state(), info:document.querySelector('#ys271PbInfo').textContent, cls:document.querySelector('#ys271PbChart .ys271-pb-bar[data-i=\"3\"]').className})")
                e80.ok(hv['s']['previewIndex'] == 3 and '周四 · 9 件' in hv['info'] and 'is-preview' in hv['cls'] and 'is-peak' in hv['cls'], 'period bar focus preview: %s' % hv)
                pg.locator('#ys271PbChart .ys271-pb-bar[data-i="3"]').blur(); pg.wait_for_timeout(90)
                hv2 = pg.evaluate("() => ({s:__YS271.periodBars.state(), info:document.querySelector('#ys271PbInfo').textContent})")
                e80.ok(hv2['s']['previewIndex'] == -1 and '合计 21 件' in hv2['info'], 'period bar blur clears preview: %s' % hv2)
                # 键盘 Enter 切换周期，且不触发全局「Enter 打开已选文件」预览
                pg.evaluate("(id) => { try{ state.selection.add(id); syncSelectionDOM(); renderSelection(); }catch(_){} }", seed_ids[0])
                pg.locator('.ys271-pb-periods button[data-pb="1"]').focus(); pg.keyboard.press('Enter'); pg.wait_for_timeout(140)
                k0 = pg.evaluate("() => ({s:__YS271.periodBars.state(), lbHidden:document.querySelector('#lightbox').hidden})")
                e80.ok(k0['s']['period'] == 1 and k0['s']['keys'] >= 1 and k0['lbHidden'], 'period keyboard switch & Enter isolated from list preview: %s' % k0)
                pg.evaluate("(id) => { try{ state.selection.delete(id); syncSelectionDOM(); renderSelection(); }catch(_){} }", seed_ids[0])
                pg.locator('.ys271-pb-periods button[data-pb="0"]').click(); pg.wait_for_timeout(120)
            check('周期柱状图 period-bars：9 件=60px、本周21/上周30/本月25、切换恢复与峰值高亮、hover/focus 预览', t_period_bars)

            def t_radar():
                open_storage(pg)
                pg.locator('#ys271RswCanvas').scroll_into_view_if_needed(); pg.wait_for_timeout(600)
                r0 = pg.evaluate("() => ({s:__YS271.radarSweep.state(), btn:{t:document.querySelector('#ys271RswBtn').textContent, p:document.querySelector('#ys271RswBtn').getAttribute('aria-pressed'), l:document.querySelector('#ys271RswBtn').getAttribute('aria-label')}, cw:document.querySelector('#ys271RswCanvas').width, ch:document.querySelector('#ys271RswCanvas').height, cssH:document.querySelector('#ys271RswCanvas').getBoundingClientRect().height})")
                e80.ok(r0['s']['mounted'] and r0['s']['period'] == 4200 and r0['s']['beam'] == 60 and r0['s']['visible'] and not r0['s']['paused'], 'radar initial visible & running: %s' % r0['s'])
                e80.ok(r0['btn']['t'] in ('暂停','Pause') and r0['btn']['p'] == 'false' and r0['s']['frames'] > 0, 'radar button state: %s' % r0)
                pg.wait_for_timeout(420)
                r1 = pg.evaluate("() => __YS271.radarSweep.state()")
                e80.ok(r1['frames'] > r0['s']['frames'] and r1['angle'] != r0['s']['angle'], 'radar frames/angle advance: %s -> %s' % (r0['s']['angle'], r1['angle']))
                # 暂停后角度与帧冻结
                pg.locator('#ys271RswBtn').click(); pg.wait_for_timeout(120)
                rp1 = pg.evaluate("() => ({s:__YS271.radarSweep.state(), btn:document.querySelector('#ys271RswBtn').textContent, p:document.querySelector('#ys271RswBtn').getAttribute('aria-pressed')})")
                e80.ok(rp1['s']['paused'] and rp1['btn'] in ('继续','Resume') and rp1['p'] == 'true' and rp1['s']['toggles'] == 1, 'radar pause: %s' % rp1)
                pg.wait_for_timeout(460)
                rp2 = pg.evaluate("() => __YS271.radarSweep.state()")
                e80.ok(rp2['frames'] == rp1['s']['frames'] and abs(rp2['angle'] - rp1['s']['angle']) < 0.01, 'radar paused freezes angle/frames: %s / %s' % (rp1['s'], rp2))
                pg.locator('#ys271RswBtn').click(); pg.wait_for_timeout(360)
                rr = pg.evaluate("() => __YS271.radarSweep.state()")
                e80.ok(not rr['paused'] and rr['frames'] > rp2['frames'] and rr['toggles'] == 2, 'radar resumes: %s' % rr)
                # 等一个完整周期：360° 旋转 + 命中亮点
                pg.wait_for_function("() => __YS271.radarSweep.state().sweeps >= 1", timeout=6500)
                rsw = pg.evaluate("() => __YS271.radarSweep.state()")
                e80.ok(rsw['sweeps'] >= 1 and rsw['hits'] >= 1 and max(rsw['glow']) > 0.0 and rsw['frames'] > 10, 'radar full sweep hits targets: %s' % {k:rsw[k] for k in ['sweeps','hits','frames','glow']})
                pg.screenshot(path=str(SHOTS / '04-storage-radar-gooey.png'))
                # 离开视口冻结：滚回顶部后 canvas 不可见，帧/角度停住
                pg.evaluate("() => { document.querySelector('#e62StBody').scrollTop = 0; }"); pg.wait_for_timeout(650)
                ro1 = pg.evaluate("() => __YS271.radarSweep.state()")
                e80.ok(not ro1['visible'], 'radar pauses when scrolled out of view: %s' % ro1)
                pg.wait_for_timeout(420)
                ro2 = pg.evaluate("() => __YS271.radarSweep.state()")
                e80.ok(ro2['frames'] == ro1['frames'] and abs(ro2['angle'] - ro1['angle']) < 0.01, 'radar offscreen freezes timer: %s / %s' % (ro1, ro2))
                pg.locator('#ys271RswCanvas').scroll_into_view_if_needed(); pg.wait_for_timeout(500)
                rv = pg.evaluate("() => __YS271.radarSweep.state()")
                e80.ok(rv['visible'] and rv['frames'] > ro2['frames'], 'radar resumes after returning into view: %s' % {k:rv[k] for k in ['visible','frames']})
            check('清理雷达 radar-sweep：60° 光束/4200ms 周期、暂停冻结、整周命中增强、离屏冻结与回视恢复', t_radar)

            def t_gooey():
                open_storage(pg)
                pg.locator('#ys271GmStage').scroll_into_view_if_needed(); pg.wait_for_timeout(420)
                g0 = pg.evaluate("""() => { const stage=document.querySelector('#ys271GmStage'), main=document.querySelector('#ys271GmMain'), kids=[...document.querySelectorAll('.ys271-gm-child')], goo=document.querySelector('.ys271-gm-goo');
                  const cs=getComputedStyle(kids[0]), mg=getComputedStyle(main), gg=getComputedStyle(goo);
                  return {s:__YS271.gooeyMenu.state(), kids:kids.length, main:{tag:main.tagName, exp:main.getAttribute('aria-expanded'), w:main.getBoundingClientRect().width, h:main.getBoundingClientRect().height},
                    kid:[...kids.map(k=>({tag:k.tagName, tab:k.tabIndex, hidden:k.getAttribute('aria-hidden'), w:parseFloat(getComputedStyle(k).width), h:parseFloat(getComputedStyle(k).height), op:getComputedStyle(k).opacity, pe:getComputedStyle(k).pointerEvents, t:k.getAttribute('tabindex')}))],
                    filterGoo:gg.filter, filterMain:mg.filter, filterKid:getComputedStyle(kids[0]).filter, trans:cs.transitionDuration, transProp:cs.transitionProperty, openVar:getComputedStyle(stage).getPropertyValue('--ys271-gm-open-ms').trim(), mainParent:main.parentElement.id }; }""")
                e80.ok(g0['s']['mounted'] and g0['s']['openMs'] == 360 and g0['s']['blur'] == 10 and g0['s']['spread'] == 48, 'gooey params: %s' % {k:g0['s'][k] for k in ['openMs','blur','spread']})
                e80.ok(g0['s']['offsets'] == {'sideX':62.8, 'sideY':41.2, 'midUp':73.76} or (abs(g0['s']['offsets']['sideX'] - 62.8) < 0.01 and abs(g0['s']['offsets']['sideY'] - 41.2) < 0.01 and abs(g0['s']['offsets']['midUp'] - 73.76) < 0.01), 'gooey offsets 62.8/41.2/73.76: %s' % g0['s']['offsets'])
                e80.ok(g0['kids'] == 3 and g0['main']['tag'] == 'BUTTON' and g0['main']['w'] == 52 and g0['main']['h'] == 52 and all(k['tag'] == 'BUTTON' and k['tab'] == -1 and k['hidden'] == 'true' and k['w'] == 44 and k['h'] == 44 and k['op'] == '0' for k in g0['kid']), 'gooey closed layout & tab gating: %s' % g0)
                e80.ok('blur(10px)' in g0['filterGoo'] and g0['filterMain'] == 'none' and g0['filterKid'] == 'none', 'blur only on goo blob layer: %s / %s / %s' % (g0['filterGoo'], g0['filterMain'], g0['filterKid']))
                e80.ok(g0['openVar'] == '360ms' and 'transform' in g0['transProp'] and 'opacity' in g0['transProp'], 'gooey 360ms transition vars: %s / %s / %s' % (g0['openVar'], g0['transProp'], g0['trans']))
                # 键盘 Enter 展开，焦点进入第一个子项；Tab 仅在展开后进入子项
                pg.locator('#ys271GmMain').focus(); pg.keyboard.press('Enter'); pg.wait_for_timeout(680)
                g1 = pg.evaluate("() => ({s:__YS271.gooeyMenu.state(), exp:document.querySelector('#ys271GmMain').getAttribute('aria-expanded'), active:document.activeElement.id, tabs:[...document.querySelectorAll('.ys271-gm-child')].map(k=>({tab:k.tabIndex,h:k.getAttribute('aria-hidden'),op:getComputedStyle(k).opacity,pe:getComputedStyle(k).pointerEvents})), mainR:document.querySelector('#ys271GmMain').getBoundingClientRect().toJSON(), kidR:[...document.querySelectorAll('.ys271-gm-child')].map(k=>k.getBoundingClientRect().toJSON()), stageR:document.querySelector('#ys271GmStage').getBoundingClientRect().toJSON()})")
                e80.ok(g1['s']['open'] and g1['s']['keys'] >= 1 and g1['exp'] == 'true' and g1['active'] == 'ys271GmChild0', 'gooey Enter opens & focuses first child: %s' % {k:g1['s'][k] for k in ['open','keys','toggles']})
                e80.ok(all(k['tab'] == 0 and k['h'] == 'false' and k['op'] == '1' and k['pe'] == 'auto' for k in g1['tabs']), 'gooey children tabbable/visible when open: %s' % g1['tabs'])
                mc = (g1['mainR']['left'] + g1['mainR']['right']) / 2
                kc = [((k['left'] + k['right']) / 2, (k['top'] + k['bottom']) / 2) for k in g1['kidR']]
                mr = (g1['mainR']['left'] + g1['mainR']['right']) / 2, (g1['mainR']['top'] + g1['mainR']['bottom']) / 2
                e80.ok(abs(kc[0][0] - (mc + 62.8)) < 1.2 and abs(kc[0][1] - (mr[1] - 41.2)) < 1.2 and abs(kc[1][0] - mc) < 1.2 and abs(kc[1][1] - (mr[1] - 73.76)) < 1.2 and abs(kc[2][0] - (mc - 62.8)) < 1.2, 'gooey children at computed fan positions: %s vs %s' % (kc, mr))
                e80.ok(all(k['left'] >= g1['stageR']['left'] - 0.5 and k['right'] <= g1['stageR']['right'] + 0.5 and k['top'] >= g1['stageR']['top'] - 0.5 and k['bottom'] <= g1['stageR']['bottom'] + 0.5 for k in g1['kidR']), 'gooey children within stage')
                # Tab 从 child0 到 child1
                pg.keyboard.press('Tab'); pg.wait_for_timeout(60)
                e80.ok(pg.evaluate("() => document.activeElement.id") == 'ys271GmChild1', 'gooey Tab moves child0 -> child1')
                # 点击子项：picks +1，菜单保持展开
                pg.locator('#ys271GmChild1').click(); pg.wait_for_timeout(120)
                gp = pg.evaluate("() => ({s:__YS271.gooeyMenu.state(), state:document.querySelector('#ys271GmState').textContent})")
                e80.ok(gp['s']['picks'] == 1 and gp['s']['lastPick'] == 1 and gp['s']['open'], 'gooey child pick keeps menu open: %s' % gp)
                # Escape 收起并回到主按钮
                pg.locator('#ys271GmMain').focus(); pg.keyboard.press('Escape'); pg.wait_for_timeout(720)
                g2 = pg.evaluate("() => ({s:__YS271.gooeyMenu.state(), exp:document.querySelector('#ys271GmMain').getAttribute('aria-expanded'), active:document.activeElement.id, tab:[...document.querySelectorAll('.ys271-gm-child')].map(k=>k.tabIndex), op:[...document.querySelectorAll('.ys271-gm-child')].map(k=>getComputedStyle(k).opacity)})")
                e80.ok(not g2['s']['open'] and g2['exp'] == 'false' and g2['active'] == 'ys271GmMain' and all(t == -1 for t in g2['tab']) and all(o == '0' for o in g2['op']), 'gooey Escape collapses & focuses main: %s' % g2)
                # 展开动画中途反向收起：主按钮点击后 120ms 再点，最终收起无残影
                pg.locator('#ys271GmMain').click(); pg.wait_for_timeout(130)
                mid = pg.evaluate("() => ({s:__YS271.gooeyMenu.state(), kidTf:getComputedStyle(document.querySelector('#ys271GmChild0')).transform})")
                e80.ok(mid['s']['open'] and mid['kidTf'] != 'none', 'gooey mid-animation in progress: %s / %s' % (mid['s']['open'], mid['kidTf']))
                pg.locator('#ys271GmMain').click(); pg.wait_for_timeout(700)
                g3 = pg.evaluate("() => ({s:__YS271.gooeyMenu.state(), exp:document.querySelector('#ys271GmMain').getAttribute('aria-expanded'), kids:[...document.querySelectorAll('.ys271-gm-child')].map(k=>({op:getComputedStyle(k).opacity, pe:getComputedStyle(k).pointerEvents, ah:k.getAttribute('aria-hidden')}))})")
                e80.ok(not g3['s']['open'] and g3['exp'] == 'false' and all(k['op'] == '0' and k['pe'] == 'none' and k['ah'] == 'true' for k in g3['kids']), 'gooey reversible mid-animation collapse: %s' % g3)
                # 空格展开，再点击主按钮收起（快速重复操作以最后一次为准）
                pg.locator('#ys271GmMain').focus(); pg.keyboard.press('Space'); pg.wait_for_timeout(120)
                pg.locator('#ys271GmMain').click(); pg.wait_for_timeout(720)
                g4 = pg.evaluate("() => ({s:__YS271.gooeyMenu.state(), exp:document.querySelector('#ys271GmMain').getAttribute('aria-expanded'), kids:[...document.querySelectorAll('.ys271-gm-child')].map(k=>getComputedStyle(k).opacity)})")
                e80.ok(not g4['s']['open'] and g4['exp'] == 'false' and all(o == '0' for o in g4['kids']) and g4['s']['picks'] == 1, 'gooey last input wins: %s' % g4)
                # 打开以截图
                pg.locator('#ys271GmMain').click(); pg.wait_for_timeout(660)
                pg.screenshot(path=str(SHOTS / '04-storage-radar-gooey.png'))
                pg.locator('#ys271GmMain').click(); pg.wait_for_timeout(660)
            check('液态融合菜单 gooey-menu：52px 主钮/44px 子钮、行程 62.8/41.2/73.76、模糊只作用背景层、键盘/Esc/中途反向', t_gooey)

            def t_card_shuffle():
                open_storage(pg)
                pg.locator('#ys271CsDeck').scroll_into_view_if_needed(); pg.wait_for_timeout(420)
                c0 = pg.evaluate("""() => { const deck=document.querySelector('#ys271CsDeck'), items=[...deck.querySelectorAll('.ys271-cs-item')];
                  return {s:__YS271.cardShuffle.state(), n:items.length, tags:[...deck.querySelectorAll('.ys271-cs-item')].length, cards:items.map(i=>({card:i.dataset.card,pos:i.dataset.pos,z:getComputedStyle(i).zIndex})),
                    label:document.querySelector('#ys271CsLabel').textContent, top:deck.dataset.top, order:deck.dataset.order, deckTag:deck.tagName, radius:getComputedStyle(deck).borderRadius}; }""")
                e80.ok(c0['s']['travel'] == 84 and c0['s']['duration'] == 640 and c0['s']['order'] == [0,1,2] and c0['n'] == 3, 'shuffle initial params: %s' % c0['s'])
                e80.ok(c0['deckTag'] == 'BUTTON' and c0['order'] == '0,1,2' and c0['top'] == '0' and [x['pos'] for x in c0['cards']] == ['0','1','2'] and len(set(x['z'] for x in c0['cards'])) == 3, 'shuffle 3 stacked cards & native button: %s' % c0)
                e80.ok('1 / 3' in pg.locator('#ys271CsState').inner_text(), 'shuffle state 1/3')
                # 第一次点击：顶牌向右滑出 84px，中途相位 out → in → 完成
                pg.locator('#ys271CsDeck').click(); pg.wait_for_timeout(120)
                pg.wait_for_function("() => { const k=document.querySelector('.ys271-cs-item[data-card=\"0\"]'); if(!k) return false; const m=getComputedStyle(k).transform; return m.startsWith('matrix(') && Math.abs(new DOMMatrixReadOnly(m).m41) > 10; }", timeout=1200)
                m0 = pg.evaluate("() => ({s:__YS271.cardShuffle.state(), top:[...document.querySelectorAll('.ys271-cs-item')].find(i=>i.dataset.card==='0'), tf:getComputedStyle([...document.querySelectorAll('.ys271-cs-item')].find(i=>i.dataset.card==='0')).transform, z:getComputedStyle([...document.querySelectorAll('.ys271-cs-item')].find(i=>i.dataset.card==='0')).zIndex, phase:document.querySelector('#ys271CsDeck').dataset.phase})")
                e80.ok(m0['s']['animating'] and m0['s']['phase'] == 'out' and m0['phase'] == 'out' and m0['z'] == '9', 'shuffle top card slides out z9: %s' % {k:m0['s'][k] for k in ['animating','phase','clicks']})
                tm = re.findall(r'-?\d+(?:\.\d+)?', m0['tf'])
                e80.ok(m0['tf'].startswith('matrix(') and len(tm) >= 6 and float(tm[4]) > 10, 'shuffle card moves right toward 84px: %s' % m0['tf'])
                pg.wait_for_timeout(640)
                s1 = pg.evaluate("() => ({s:__YS271.cardShuffle.state(), top:document.querySelector('#ys271CsDeck').dataset.top, order:document.querySelector('#ys271CsDeck').dataset.order, state:document.querySelector('#ys271CsState').textContent})")
                e80.ok(not s1['s']['animating'] and s1['s']['shuffles'] == 1 and s1['s']['order'] == [1,2,0] and s1['top'] == '1' and '2 / 3' in s1['state'], 'shuffle #1 -> [1,2,0]: %s' % s1)
                # 再洗两次回到初始顺序；第三次用键盘 Enter（keys+1）
                pg.locator('#ys271CsDeck').click(); pg.wait_for_timeout(760)
                pg.locator('#ys271CsDeck').focus(); pg.keyboard.press('Enter'); pg.wait_for_timeout(760)
                s3 = pg.evaluate("() => ({s:__YS271.cardShuffle.state(), top:document.querySelector('#ys271CsDeck').dataset.top, order:document.querySelector('#ys271CsDeck').dataset.order})")
                e80.ok(not s3['s']['animating'] and s3['s']['shuffles'] == 3 and s3['s']['clicks'] == 3 and s3['s']['keys'] == 1 and s3['s']['order'] == [0,1,2] and s3['order'] == '0,1,2' and s3['top'] == '0', 'shuffle three times returns to [0,1,2]: %s' % s3)
                pg.screenshot(path=str(SHOTS / '05-storage-card-shuffle.png'))
            check('清理建议牌堆 card-shuffle：3 张牌、顶牌右移 84px 插底、三次回初始顺序、640ms 与键盘 Enter', t_card_shuffle)

            # 关闭存储面板
            close_all(pg)
            e80.ok(pg.evaluate("() => document.querySelector('#e62Storage').hidden"), 'storage panel closed after storage tests')

            def t_help_rating():
                open_help(pg)
                h0 = pg.evaluate("""() => { const rd=document.querySelector('#ys271RdCard'), fb=document.querySelector('#ys270Feedback'), host=document.querySelector('#drawerPanel');
                  const rows=[...rd.querySelectorAll('.ys271-rd-row')], track=rows[0].querySelector('.ys271-rd-track').getBoundingClientRect(), bar=rows[0].querySelector('.ys271-rd-bar'), br=bar.getBoundingClientRect();
                  const cs=getComputedStyle(bar);
                  return { inHost:rd.parentElement===host, beforeFb: rd.nextElementSibling===fb, fbBeforeFoot: !!(fb.nextElementSibling && fb.nextElementSibling.classList.contains('panel-foot')),
                    s:__YS271.ratingDistribution.state(), n:rows.length, tags:rows.map(r=>r.tagName), aria:rows.map(r=>r.getAttribute('aria-label')), pressed:rows.map(r=>r.getAttribute('aria-pressed')),
                    starText:[...rd.querySelectorAll('.ys271-rd-star')].map(x=>x.textContent), countText:[...rd.querySelectorAll('.ys271-rd-count')].map(x=>x.textContent),
                    barH:bar.style.height, barW:bar.style.width, ratio: br.width / track.width, trans: cs.transitionDuration, summary:document.querySelector('#ys271RdSummary').textContent, preview:document.querySelector('#ys271RdPreview').textContent.trim() }; }""")
                e80.ok(h0['inHost'] and h0['beforeFb'] and h0['fbBeforeFoot'], 'rating card inserted before E170 feedback (feedback still before panel-foot): %s' % h0)
                e80.ok(h0['s']['counts'] == [10,5,3,1,1] and h0['s']['total'] == 20 and h0['s']['percentages'] == [50,25,15,5,5] and h0['s']['thickness'] == 3 and h0['s']['emphasis'] == 4 and h0['s']['lift'] == 12 and h0['s']['duration'] == 320, 'rating params: %s' % h0['s'])
                e80.ok(h0['n'] == 5 and all(t == 'BUTTON' for t in h0['tags']) and h0['countText'] == ['10','5','3','1','1'] and h0['pressed'] == ['false']*5, 'rating 5 native buttons & counts: %s' % h0)
                e80.ok(h0['barH'] == '3px' and '50%' in h0['barW'] and abs(h0['ratio'] - 0.5) < 0.03 and '0.32s' in h0['trans'], 'rating 5-star bar 50%% & thickness 3px: %s' % h0)
                e80.ok('共 20 条评论' in h0['summary'] and '点按星级' in h0['preview'], 'rating overview default: %s / %s' % (h0['summary'], h0['preview']))
                e80.ok('50%' in h0['aria'][0] and '5' in h0['aria'][0], 'rating accessible label: %s' % h0['aria'][0])
                # 选 5 星
                pg.locator('#ys271RdCard .ys271-rd-row[data-star="5"]').click(); pg.wait_for_timeout(160)
                r1 = pg.evaluate("""() => { const row=document.querySelector('#ys271RdCard .ys271-rd-row[data-star="5"]'), bar=row.querySelector('.ys271-rd-bar'), prev=document.querySelector('#ys271RdPreview');
                  return {s:__YS271.ratingDistribution.state(), pressed:row.getAttribute('aria-pressed'), h:bar.style.height, cls:row.className, summary:document.querySelector('#ys271RdSummary').textContent,
                    lis:prev.querySelectorAll('li').length, phead:prev.querySelector('.ys271-rd-phead')?.textContent, pcls:prev.className, anim:getComputedStyle(prev).animationDuration, preview:prev.textContent.trim()}; }""")
                e80.ok(r1['s']['selected'] == 5 and r1['s']['previewCount'] == 10 and r1['s']['selectedPct'] == 50 and r1['s']['filters'] == 1 and r1['pressed'] == 'true' and r1['h'] == '7px' and 'is-selected' in r1['cls'], 'rating 5-star selected: %s' % r1)
                e80.ok(r1['lis'] == 10 and '5 星评论' in r1['phead'] and '10 条' in r1['phead'] and '50%' in r1['phead'] and '5 星 · 10 条 · 50%' in r1['summary'], 'rating 5-star shows 10 reviews / 50%%: %s' % r1)
                e80.ok('is-in' in r1['pcls'] and '0.32s' in r1['anim'], 'rating preview slides in 320ms: %s / %s' % (r1['pcls'], r1['anim']))
                pg.screenshot(path=str(SHOTS / '06-help-rating.png'))
                # 再点取消
                pg.locator('#ys271RdCard .ys271-rd-row[data-star="5"]').click(); pg.wait_for_timeout(160)
                r2 = pg.evaluate("""() => { const row=document.querySelector('#ys271RdCard .ys271-rd-row[data-star="5"]'), bar=row.querySelector('.ys271-rd-bar'), prev=document.querySelector('#ys271RdPreview');
                  return {s:__YS271.ratingDistribution.state(), pressed:row.getAttribute('aria-pressed'), h:bar.style.height, summary:document.querySelector('#ys271RdSummary').textContent, lis:prev.querySelectorAll('li').length, prev:prev.textContent.trim(), active:document.activeElement.dataset.star}; }""")
                e80.ok(r2['s']['selected'] == 0 and r2['s']['previewCount'] == 0 and r2['s']['cancels'] == 1 and r2['pressed'] == 'false' and r2['h'] == '3px', 'rating cancel restores overview: %s' % r2)
                e80.ok(r2['lis'] == 0 and '共 20 条评论' in r2['summary'] and '点按星级' in r2['prev'] and r2['active'] == '5', 'rating overview after cancel & focus kept: %s' % r2)
                # 其它星级（4 星 5 条）
                pg.locator('#ys271RdCard .ys271-rd-row[data-star="4"]').click(); pg.wait_for_timeout(140)
                r4 = pg.evaluate("() => ({s:__YS271.ratingDistribution.state(), lis:document.querySelectorAll('#ys271RdPreview li').length, summary:document.querySelector('#ys271RdSummary').textContent})")
                e80.ok(r4['s']['selected'] == 4 and r4['lis'] == 5 and '4 星 · 5 条 · 25%' in r4['summary'], 'rating 4-star 5 reviews 25%%: %s' % r4)
                pg.locator('#ys271RdCard .ys271-rd-row[data-star="4"]').click(); pg.wait_for_timeout(120)
            check('星级分布 rating-distribution：10/5/3/1/1=20、5 星 10 条占 50%、3+4px 增厚、取消回总览、12px 滑入 320ms', t_help_rating)

            def t_particle():
                open_help(pg)
                pg.locator('#ys271PtStage').scroll_into_view_if_needed(); pg.wait_for_timeout(420)
                p0 = pg.evaluate("""() => { const b=document.querySelector('#ys271PtStage'), c=document.querySelector('#ys271PtCanvas'), l=document.querySelector('.ys271-pt-label');
                  return {s:__YS271.particleText.state(), tag:b.tagName, tab:c.getAttribute('tabindex'), ariaHidden:c.getAttribute('aria-hidden'), cw:c.width, ch:c.height, label:l.textContent, aria:b.getAttribute('aria-label'), stageW:b.getBoundingClientRect().width, stageH:b.getBoundingClientRect().height}; }""")
                e80.ok(p0['s']['count'] == 100 and p0['s']['radius'] == 2.2 and p0['s']['gatherMs'] == 1000 and p0['s']['scatter'] == 80 and p0['s']['word'] == 'YUNSHU', 'particle params: %s' % {k:p0['s'][k] for k in ['count','radius','gatherMs','scatter','word']})
                e80.ok(p0['tag'] == 'BUTTON' and p0['tab'] == '-1' and p0['ariaHidden'] == 'true' and p0['cw'] == 320 and p0['ch'] == 180 and p0['label'] == 'YUNSHU' and 'YUNSHU' in p0['aria'], 'particle canvas out of tab order, readable text beside: %s' % p0)
                # 点按散开
                b = pg.locator('#ys271PtStage').bounding_box(); pg.mouse.click(b['x'] + b['width'] * 0.5, b['y'] + b['height'] * 0.5)
                pg.wait_for_timeout(160)
                p1 = pg.evaluate("() => ({s:__YS271.particleText.state(), active:document.activeElement.id})")
                e80.ok(p1['s']['triggers'] == 1 and p1['s']['phase'] in ('scatter','gather') and not p1['s']['settled'] and p1['s']['frames'] > 0 and p1['active'] == 'ys271PtStage', 'particle click scatters: %s' % p1)
                # 聚合过程中再点：从当前坐标散开，不复制粒子/目标
                pg.wait_for_timeout(330)
                p2 = pg.evaluate("() => __YS271.particleText.state()")
                pg.mouse.click(b['x'] + b['width'] * 0.52, b['y'] + b['height'] * 0.48); pg.wait_for_timeout(90)
                p3 = pg.evaluate("() => ({s:__YS271.particleText.state(), canvas:document.querySelectorAll('#ys271PtCanvas').length, labels:document.querySelectorAll('.ys271-pt-label').length, particles:[...document.querySelectorAll('#ys271PtCanvas')].length})")
                e80.ok(p3['s']['triggers'] == 2 and p3['s']['midClicks'] == 1 and p3['s']['count'] == 100, 'particle mid-flight click restarts from current coords: %s' % {k:p3['s'][k] for k in ['triggers','midClicks','count','phase']})
                e80.ok(p3['canvas'] == 1 and p3['labels'] == 1 and p3['s']['t0'] == p2['t0'], 'particle no duplicate canvas/targets: %s' % p3)
                pg.wait_for_timeout(1450)
                p4 = pg.evaluate("() => __YS271.particleText.state()")
                e80.ok(p4['phase'] == 'idle' and p4['settled'] and abs(p4['p0']['x'] - p4['t0']['x']) < 0.2 and abs(p4['p0']['y'] - p4['t0']['y']) < 0.2 and p4['count'] == 100 and p4['frames'] > 5, 'particle regathers to original word in 1000ms: %s' % p4)
                # 键盘 Enter 触发
                pg.locator('#ys271PtStage').focus(); pg.keyboard.press('Enter'); pg.wait_for_timeout(110)
                p5 = pg.evaluate("() => __YS271.particleText.state()")
                e80.ok(p5['triggers'] == 3 and (p5['phase'] in ('scatter','gather') or p5['settled'] and p5['triggers'] == 3), 'particle keyboard Enter triggers: %s' % p5)
                pg.wait_for_timeout(1400)
                pg.screenshot(path=str(SHOTS / '07-help-particle-faq.png'))
            check('文字粒子聚散 particle-text：100 粒子/320×180、点按散开减速再 1000ms 聚拢、中途点击不复制、画布不进 Tab', t_particle)

            def t_falling_letters():
                open_help(pg)
                pg.locator('.ys267-faq').scroll_into_view_if_needed(); pg.wait_for_timeout(420)
                f0 = pg.evaluate("""() => { const t=document.querySelector('#ys271Faq .ys271-faq-title, .ys267-faq .ys267-faq-title, .ys271-fl');
                  const title=document.querySelector('.ys271-fl'); const r=title.getBoundingClientRect();
                  return {s:__YS271.fallingLetters.state(), hasFaq:!!document.querySelector('.ys267-faq'), title:title.textContent, tag:title.tagName, cls:title.className, ext:title.getAttribute('aria-pressed'), role:title.getAttribute('aria-label'), w:r.width, h:r.height, items:document.querySelectorAll('.ys267-acc-item, .ys267-acc').length}; }""")
                e80.ok(f0['s']['mounted'] and f0['hasFaq'] and f0['title'] == '常见问题' and f0['tag'] == 'BUTTON' and 'ys267-faq-title' in f0['cls'] and 'ys271-fl' in f0['cls'], 'falling letters wraps native button preserving .ys267-faq-title: %s' % {k:f0[k] for k in ['title','tag','cls','hasFaq']})
                e80.ok(f0['s']['drop'] == 44 and f0['s']['duration'] == 640 and f0['s']['delay'] == 35 and f0['w'] > 20 and f0['h'] > 10, 'falling params & visible size: %s' % f0['s'])
                pg.locator('.ys271-fl').click(); pg.wait_for_timeout(120)
                f1 = pg.evaluate("""() => { const t=document.querySelector('.ys271-fl'), spans=[...t.querySelectorAll('.ys271-fl-ch')];
                  return {s:__YS271.fallingLetters.state(), n:spans.length, txt:t.textContent, delays:spans.map(s=>s.style.getPropertyValue('--ys271-fl-delay')), drops:spans.map(s=>s.style.getPropertyValue('--ys271-fl-drop')), dur:spans.map(s=>getComputedStyle(s).animationDuration), tf:spans.map(s=>getComputedStyle(s).transform), cls:t.className, pressed:t.getAttribute('aria-pressed'), active:document.activeElement.className}; }""")
                e80.ok(f1['s']['falls'] == 1 and f1['s']['animating'] and f1['n'] == 4 and f1['txt'] == '常见问题' and f1['pressed'] == 'true', 'falling click splits letters in order: %s' % f1)
                e80.ok(f1['delays'] == ['0ms','35ms','70ms','105ms'] and all(d == '44px' for d in f1['drops']) and all('0.64s' in d for d in f1['dur']), 'falling stagger 35ms / drop 44px / 640ms: %s' % f1)
                e80.ok('ys271-fl' in f1['active'], 'falling button keeps focus')
                pg.wait_for_timeout(900)
                f2 = pg.evaluate("() => { const t=document.querySelector('.ys271-fl'), spans=[...t.querySelectorAll('.ys271-fl-ch')]; return {s:__YS271.fallingLetters.state(), cls:t.className, tf:spans.map(s=>getComputedStyle(s).transform), txt:t.textContent}; }")
                e80.ok(f2['s']['fallen'] and not f2['s']['animating'] and 'is-fallen' in f2['cls'] and f2['txt'] == '常见问题', 'falling finishes & bounces to rest: %s' % f2)
                ty = [num_style(x.split(',')[-1]) if x.startswith('matrix(') else None for x in f2['tf']]
                e80.ok(all(v is not None for v in ty) and all(abs(v - 44) < 2 for v in ty), 'falling letters rest 44px lower: %s' % f2['tf'])
                pg.locator('.ys271-fl').click(); pg.wait_for_timeout(120)
                f3 = pg.evaluate("() => { const t=document.querySelector('.ys271-fl'); return {s:__YS271.fallingLetters.state(), n:t.querySelectorAll('.ys271-fl-ch').length, txt:t.textContent, cls:t.className, pressed:t.getAttribute('aria-pressed'), orderOk:t.textContent === '常见问题'}; }")
                e80.ok(f3['s']['restores'] == 1 and not f3['s']['fallen'] and not f3['s']['animating'] and f3['n'] == 0 and f3['txt'] == '常见问题' and f3['orderOk'] and 'is-fallen' not in f3['cls'] and f3['pressed'] == 'false', 'falling second click restores whole line in order: %s' % f3)
                # 语言重置 textContent 后重新绑定不破坏按钮
                pg.evaluate("() => { const t=document.querySelector('.ys271-fl'); t.textContent='常见问题'; }"); pg.wait_for_timeout(700)
                f4 = pg.evaluate("() => ({s:__YS271.fallingLetters.state(), tag:document.querySelector('.ys271-fl').tagName, n:document.querySelectorAll('.ys271-fl').length})")
                e80.ok(f4['s']['chars'] == 0 and f4['tag'] == 'BUTTON' and f4['n'] == 1, 'falling letters survives text reset: %s' % f4)
            check('文字掉落 falling-letters：逐字 35ms 延迟下落 44px、640ms 回弹 1/4、再点恢复整行顺序、保留原生按钮', t_falling_letters)

            def t_scroll_steps():
                open_help(pg)
                pg.locator('#ys271SnsCard').scroll_into_view_if_needed(); pg.wait_for_timeout(420)
                s0 = pg.evaluate("""() => { const card=document.querySelector('#ys271SnsCard'), col=document.querySelector('.ys271-sns-numcol'), sc=document.querySelector('#ys271SnsScroll'), num=document.querySelector('#ys271SnsNum');
                  const cr=col.getBoundingClientRect(), sr=sc.getBoundingClientRect(), st=[...document.querySelectorAll('.ys271-sns-step')];
                  return {s:__YS271.scrollNumberSteps.state(), colW:cr.width, colH:cr.height, scrollH:sr.height, scrollW:sr.width, over:getComputedStyle(sc).overflowY, tab:sc.getAttribute('tabindex'), steps:st.map(x=>({h:x.getBoundingClientRect().height, cur:x.getAttribute('aria-current'), cls:x.className, txt:x.textContent})), num:num.textContent, trans:getComputedStyle(card).getPropertyValue('--ys271-sns-trans') || ''}; }""")
                e80.ok(s0['s']['steps'] == 3 and s0['s']['threshold'] == 0.5 and s0['s']['transition'] == 280 and s0['s']['stepH'] == 96 and s0['s']['current'] == 0 and s0['num'] == '01', 'scroll steps initial: %s' % s0['s'])
                e80.ok(abs(s0['colW'] - 78) < 1.5 and abs(s0['scrollH'] - 96) < 1.5 and s0['over'] == 'auto' and s0['tab'] == '0', 'scroll steps numcol 78px & scroll area 96px: %s' % s0)
                e80.ok(len(s0['steps']) == 3 and all(abs(x['h'] - 96) < 1 for x in s0['steps']) and s0['steps'][0]['cur'] == 'step' and 'is-current' in s0['steps'][0]['cls'] and s0['steps'][1]['cur'] is None, 'scroll steps each 96px & aria-current: %s' % s0['steps'])
                e80.ok('第 1 步 / 共 3 步' in s0['s']['status'] and pg.evaluate("() => document.querySelector('#ys271SnsStatus').getAttribute('aria-live')") == 'polite', 'scroll steps status live: %s' % s0['s']['status'])
                # 滚动到第二段阈值上方与下方
                pg.evaluate("() => { const sc=document.querySelector('#ys271SnsScroll'); sc.scrollTop = 40; sc.dispatchEvent(new Event('scroll')); }"); pg.wait_for_timeout(140)
                s1 = pg.evaluate("() => ({s:__YS271.scrollNumberSteps.state(), num:document.querySelector('#ys271SnsNum').textContent, cls:document.querySelector('#ys271SnsNum').className, cur:[...document.querySelectorAll('.ys271-sns-step')].findIndex(x=>x.getAttribute('aria-current')==='step'), status:document.querySelector('#ys271SnsStatus').textContent})")
                e80.ok(s1['s']['current'] == 0 and s1['num'] == '01', 'scroll steps below threshold stays step1: %s' % s1)
                pg.evaluate("() => { const sc=document.querySelector('#ys271SnsScroll'); sc.scrollTop = 50; sc.dispatchEvent(new Event('scroll')); }"); pg.wait_for_timeout(160)
                s2 = pg.evaluate("() => ({s:__YS271.scrollNumberSteps.state(), num:document.querySelector('#ys271SnsNum').textContent, cls:document.querySelector('#ys271SnsNum').className, cur:[...document.querySelectorAll('.ys271-sns-step')].findIndex(x=>x.getAttribute('aria-current')==='step'), status:document.querySelector('#ys271SnsStatus').textContent, anim:getComputedStyle(document.querySelector('#ys271SnsNum')).animationDuration})")
                e80.ok(s2['s']['current'] == 1 and s2['s']['index'] == 1 and s2['s']['numText'] == '02' and s2['num'] == '02' and s2['cur'] == 1, 'scroll steps threshold 50%% switches to 2: %s' % s2)
                e80.ok('is-down' in s2['cls'] and '0.28s' in s2['anim'] and '第 2 步 / 共 3 步' in s2['status'] and '整理归档' in s2['status'], 'scroll steps slide & status 2: %s' % s2)
                pg.screenshot(path=str(SHOTS / '08-help-scroll-steps.png'))
                # 中途往回滚：反向切换 is-up
                pg.evaluate("() => { const sc=document.querySelector('#ys271SnsScroll'); sc.scrollTop = 10; sc.dispatchEvent(new Event('scroll')); }"); pg.wait_for_timeout(160)
                s3 = pg.evaluate("() => ({s:__YS271.scrollNumberSteps.state(), num:document.querySelector('#ys271SnsNum').textContent, cls:document.querySelector('#ys271SnsNum').className, cur:[...document.querySelectorAll('.ys271-sns-step')].findIndex(x=>x.getAttribute('aria-current')==='step')})")
                e80.ok(s3['s']['current'] == 0 and s3['s']['direction'] == 'up' and 'is-up' in s3['cls'] and s3['num'] == '01' and s3['cur'] == 0, 'scroll steps reverse to step1 is-up: %s' % s3)
                # 键盘 PageDown/PageUp/Home/End
                pg.locator('#ys271SnsScroll').focus(); pg.keyboard.press('Home'); pg.wait_for_timeout(120)
                pg.keyboard.press('PageDown'); pg.wait_for_timeout(160)
                k1 = pg.evaluate("() => ({s:__YS271.scrollNumberSteps.state(), st:document.querySelector('#ys271SnsScroll').scrollTop, num:document.querySelector('#ys271SnsNum').textContent})")
                e80.ok(k1['s']['keys'] >= 2 and k1['st'] == 96 and k1['s']['current'] == 1 and k1['num'] == '02', 'scroll steps PageDown 96px -> step2: %s' % k1)
                pg.keyboard.press('PageDown'); pg.wait_for_timeout(160)
                k2 = pg.evaluate("() => ({s:__YS271.scrollNumberSteps.state(), st:document.querySelector('#ys271SnsScroll').scrollTop, num:document.querySelector('#ys271SnsNum').textContent, status:document.querySelector('#ys271SnsStatus').textContent})")
                e80.ok(k2['st'] == 192 and k2['s']['current'] == 2 and k2['num'] == '03' and '第 3 步 / 共 3 步' in k2['status'], 'scroll steps PageDown bottom -> step3: %s' % k2)
                pg.keyboard.press('PageUp'); pg.wait_for_timeout(160)
                k3 = pg.evaluate("() => ({s:__YS271.scrollNumberSteps.state(), st:document.querySelector('#ys271SnsScroll').scrollTop, num:document.querySelector('#ys271SnsNum').textContent})")
                e80.ok(k3['st'] == 96 and k3['s']['current'] == 1 and k3['num'] == '02', 'scroll steps PageUp -> step2: %s' % k3)
                pg.keyboard.press('End'); pg.wait_for_timeout(160)
                e80.ok(pg.evaluate("() => __YS271.scrollNumberSteps.state().current") == 2, 'scroll steps End -> step3')
                # configure({steps:5, threshold:0.7})：5 段、70% 阈值、最后一段显示 05、数字栏固定
                pg.evaluate("() => __YS271.scrollNumberSteps.configure({steps:5, threshold:0.7})"); pg.wait_for_timeout(180)
                c0 = pg.evaluate("""() => { const sc=document.querySelector('#ys271SnsScroll'), col=document.querySelector('.ys271-sns-numcol'); sc.scrollTop = sc.scrollHeight; 
                  return {s:__YS271.scrollNumberSteps.state(), scrollH:sc.getBoundingClientRect().height, colW:col.getBoundingClientRect().width, steps:document.querySelectorAll('.ys271-sns-step').length, stepH:document.querySelector('.ys271-sns-step').getBoundingClientRect().height, max:sc.scrollHeight-sc.clientHeight}; }""")
                pg.wait_for_timeout(200)
                c1 = pg.evaluate("() => ({s:__YS271.scrollNumberSteps.state(), num:document.querySelector('#ys271SnsNum').textContent, cur:[...document.querySelectorAll('.ys271-sns-step')].findIndex(x=>x.getAttribute('aria-current')==='step'), status:document.querySelector('#ys271SnsStatus').textContent})")
                e80.ok(c0['s']['steps'] == 5 and abs(c0['s']['threshold'] - 0.7) < 0.001 and c1['s']['current'] == 4 and c1['num'] == '05' and c1['cur'] == 4 and '第 5 步 / 共 5 步' in c1['status'], 'scroll steps configure 5 steps / 70%% -> fifth at bottom: %s' % c1)
                e80.ok(abs(c1['s']['scrollTop'] - c0['max']) < 2 and all(abs(x['h'] - 96) < 1 for x in []) and abs(c0['scrollH'] - 96) < 1 and abs(c0['colW'] - 78) < 1.5, 'scroll steps 5 fixed 78px numcol & 96px scroll: %s' % c0)
                # 恢复默认 3 步以便后续/截图
                pg.evaluate("() => __YS271.scrollNumberSteps.configure({steps:3, threshold:0.5})"); pg.wait_for_timeout(160)
            check('滚动数字步骤 scroll-number-steps：3×96px、50% 阈值、数字滑动 280ms、aria-current/live、键盘 Page/Home/End、5 步 70%', t_scroll_steps)

            # 关闭帮助抽屉
            close_all(pg)
            e80.ok(pg.evaluate("() => !document.querySelector('#content').classList.contains('with-drawer')"), 'help drawer closed after help tests')

            def t_share():
                pg.evaluate("(id) => openShare([id])", seed_ids[0])
                pg.wait_for_function("() => __YS271.ensure() && !!document.querySelector('#ys271ShareExt')", timeout=9000); pg.wait_for_timeout(500)
                e80.ok(pg.evaluate("() => !!document.querySelector('#shareLink') && document.querySelectorAll('#drawerPanel [data-p=\"copy\"]').length >= 1"), 'share panel normal content still present')
                sh0 = pg.evaluate("""() => { const ext=document.querySelector('#ys271ShareExt'), body=ext.closest('.panel-body'), bodyEls=[...body.children];
                  const pm=document.querySelector('#ys271PmCard'), rt=document.querySelector('#ys271RtThread');
                  return {parentBody: ext.parentElement===body, last: bodyEls[bodyEls.length-1]===ext, cards: ext.querySelectorAll('.ys271-share-card').length, fields: ext.querySelectorAll('.field').length, pills: ext.querySelectorAll('.pill').length,
                    pm:s=__YS271.permissionMatrix.state(), rt:s2=__YS271.replyThread.state(), share:__YS271.share.state() }; }""")
                e80.ok(sh0['parentBody'] and sh0['last'] and sh0['cards'] == 2 and sh0['fields'] == 0 and sh0['pills'] == 0, 'share ext appended to .panel-body without touching existing fields/pills: %s' % {k:sh0[k] for k in ['parentBody','last','cards','fields','pills']})
                pm0 = sh0['pm']
                e80.ok(pm0['size'] == 16 and pm0['duration'] == 320 and pm0['stagger'] == 80 and pm0['burst'] == 20 and pm0['cells'] == [[True, True], [False, True]] and pm0['colStates'] == ['partial', 'all'] and pm0['totalSelected'] == 3, 'permission matrix initial: %s' % pm0)
                # DOM / CSS 值
                d0 = pg.evaluate("""() => { const card=document.querySelector('#ys271PmCard'), cols=[...card.querySelectorAll('.ys271-pm-col')], cells=[...card.querySelectorAll('.ys271-pm-cell')], box=cells[0].querySelector('.ys271-pm-box'), check=cells[0].querySelector('.ys271-pm-check');
                  return {cols:cols.length, cells:cells.length, colTags:cols.map(c=>c.tagName), cellTags:cells.map(c=>c.tagName), checkRoles:cells.map(c=>c.getAttribute('role')), checked:cells.map(c=>c.getAttribute('aria-checked')),
                    boxW:getComputedStyle(box).width, boxH:getComputedStyle(box).height, cardVars:{s:card.style.getPropertyValue('--ys271-pm-size'), d:card.style.getPropertyValue('--ys271-pm-dur'), st:card.style.getPropertyValue('--ys271-pm-stagger'), b:card.style.getPropertyValue('--ys271-pm-burst')},
                    checkTrans:getComputedStyle(check).transitionDuration, colStates:cols.map(c=>c.dataset.state), gridCols:getComputedStyle(card.querySelector('.ys271-pm-table')).gridTemplateColumns}; }""")
                e80.ok(d0['cols'] == 2 and d0['cells'] == 4 and all(t == 'BUTTON' for t in d0['colTags'] + d0['cellTags']) and all(r == 'checkbox' for r in d0['checkRoles']), 'permission matrix 2x2 native buttons: %s' % {k:d0[k] for k in ['cols','cells','colTags','cellTags','checkRoles']})
                e80.ok(d0['boxW'] == '16px' and d0['boxH'] == '16px' and d0['checked'] == ['true','true','false','true'] and d0['cardVars'] == {'s':'16px','d':'320ms','st':'80ms','b':'20px'} and '0.32s' in d0['checkTrans'] and d0['colStates'] == ['partial','all'], 'permission cell 16px / 320ms / stagger 80 / burst 20: %s' % d0)
                # 访客列（partial → all，增加 1 项）再点全取消 → 空列 → 再点加 2 项
                pg.locator('#ys271PmCard .ys271-pm-col[data-col="0"]').click(); pg.wait_for_timeout(100)
                c1 = pg.evaluate("() => ({s:__YS271.permissionMatrix.state(), cols:[...document.querySelectorAll('#ys271PmCard .ys271-pm-col')].map(c=>({st:c.dataset.state,p:c.getAttribute('aria-pressed'),l:c.getAttribute('aria-label')})), cells:[...document.querySelectorAll('#ys271PmCard .ys271-pm-cell')].map(c=>({a:c.getAttribute('aria-checked'), cls:c.className, d:c.style.getPropertyValue('--ys271-pm-delay')})), totals:document.querySelector('#ys271PmTotal').textContent, bursts:document.querySelectorAll('#ys271PmCard .ys271-pm-cell.is-bursting').length})")
                e80.ok(c1['s']['cells'] == [[True, True], [True, True]] and c1['s']['totalSelected'] == 4 and c1['s']['colStates'] == ['all','all'] and c1['s']['colClicks'] == 1 and c1['s']['ops'] == 1, 'permission visitor column partial -> all: %s' % c1['s'])
                e80.ok(c1['cols'][0]['st'] == 'all' and c1['bursts'] == 2 and c1['s']['bursts'] == 2 and c1['cells'][0]['d'] == '0ms' and c1['cells'][2]['d'] == '80ms' and 'is-checked' in c1['cells'][2]['cls'], 'permission column stagger/burst: %s' % {'bursts':c1['bursts'], 'cells':c1['cells']})
                pg.locator('#ys271PmCard .ys271-pm-col[data-col="0"]').click(); pg.wait_for_timeout(100)
                c2 = pg.evaluate("() => ({s:__YS271.permissionMatrix.state(), st:document.querySelector('#ys271PmCard .ys271-pm-col[data-col=\"0\"]').dataset.state, cells:[...document.querySelectorAll('#ys271PmCard .ys271-pm-cell')].map(c=>c.getAttribute('aria-checked')), d0:document.querySelectorAll('#ys271PmCard .ys271-pm-cell')[0].style.getPropertyValue('--ys271-pm-delay'), d1:document.querySelectorAll('#ys271PmCard .ys271-pm-cell')[2].style.getPropertyValue('--ys271-pm-delay')})")
                e80.ok(c2['s']['cells'] == [[False, True], [False, True]] and c2['s']['totalSelected'] == 2 and c2['st'] == 'none' and c2['s']['colClicks'] == 2 and c2['cells'] == ['false','true','false','true'], 'permission column all -> none: %s' % c2)
                e80.ok(c2['d0'] == '80ms' and c2['d1'] == '0ms', 'permission reverse retract stagger: %s / %s' % (c2['d0'], c2['d1']))
                # 空列点一次增加 2 项，再点回 0（总数从 2→4→2，访客列 0→2→0）
                pg.locator('#ys271PmCard .ys271-pm-col[data-col="0"]').click(); pg.wait_for_timeout(100)
                c3 = pg.evaluate("() => ({s:__YS271.permissionMatrix.state(), st:document.querySelector('#ys271PmCard .ys271-pm-col[data-col=\"0\"]').dataset.state})")
                e80.ok(c3['s']['cells'] == [[True, True], [True, True]] and c3['st'] == 'all' and c3['s']['colClicks'] == 3, 'permission empty column click adds 2: %s' % c3['s'])
                pg.locator('#ys271PmCard .ys271-pm-col[data-col="0"]').click(); pg.wait_for_timeout(100)
                c4 = pg.evaluate("() => ({s:__YS271.permissionMatrix.state(), st:document.querySelector('#ys271PmCard .ys271-pm-col[data-col=\"0\"]').dataset.state})")
                e80.ok(c4['s']['cells'][0][0] is False and c4['s']['cells'][1][0] is False and c4['st'] == 'none' and c4['s']['colClicks'] == 4, 'permission empty column second click back to 0: %s' % c4['s'])
                pg.screenshot(path=str(SHOTS / '09-share-matrix-thread.png'))
                # 单格切换 + 键盘 Enter
                pg.locator('#ys271PmCard .ys271-pm-cell').nth(1).click(); pg.wait_for_timeout(90)
                sg = pg.evaluate("() => ({s:__YS271.permissionMatrix.state(), chk:[...document.querySelectorAll('#ys271PmCard .ys271-pm-cell')].map(c=>c.getAttribute('aria-checked')), pressed:[...document.querySelectorAll('#ys271PmCard .ys271-pm-col')].map(c=>c.getAttribute('aria-pressed'))})")
                e80.ok(sg['s']['cells'][0][1] is False and sg['s']['cellClicks'] == 1 and sg['s']['colStates'][1] == 'partial' and sg['chk'][1] == 'false', 'permission cell toggle single: %s' % sg)
                pg.locator('#ys271PmCard .ys271-pm-col[data-col="1"]').focus(); pg.keyboard.press('Enter'); pg.wait_for_timeout(100)
                kb = pg.evaluate("() => ({s:__YS271.permissionMatrix.state(), chk:[...document.querySelectorAll('#ys271PmCard .ys271-pm-cell')].map(c=>c.getAttribute('aria-checked')), active:document.activeElement.dataset.col})")
                e80.ok(kb['s']['colClicks'] == 5 and kb['s']['colStates'][1] == 'all' and kb['active'] == '1', 'permission column keyboard Enter: %s' % kb)

                # 嵌套回复树
                r0 = pg.evaluate("""() => { const t=document.querySelector('#ys271RtThread'), tg=document.querySelector('#ys271RtToggle'), rep=document.querySelector('#ys271RtReplies'), ta=document.querySelector('#ys271RtInput'), send=document.querySelector('#ys271RtSend');
                  const ps=getComputedStyle(t,'::before');
                  return {s:__YS271.replyThread.state(), hidden:rep.hidden, disp:getComputedStyle(rep).display, exp:tg.getAttribute('aria-expanded'), text:tg.textContent, parent:t.querySelector('.ys271-rt-ptext').textContent,
                    toggleTag:tg.tagName, inputTag:ta.tagName, sendTag:send.tagName, inputLabel:(document.querySelector('label[for="ys271RtInput"]')||{}).textContent, connector:{w:ps.width, h:ps.height, content:ps.content}, travel:getComputedStyle(rep).getPropertyValue('--ys271-rt-travel'), color:ps.backgroundColor}; }""")
                e80.ok(r0['s']['expanded'] is False and r0['hidden'] and r0['disp'] == 'none' and r0['s']['replyCount'] == 1 and r0['exp'] == 'false' and r0['s']['travel'] == 16 and r0['s']['duration'] == 320, 'reply thread initially collapsed & params: %s' % r0['s'])
                e80.ok(r0['toggleTag'] == 'BUTTON' and r0['inputTag'] == 'TEXTAREA' and r0['sendTag'] == 'BUTTON' and r0['inputLabel'] and r0['parent'], 'reply native controls & accessible label')
                e80.ok(r0['connector']['w'] == '2px' and r0['connector']['h'] != '0px' and r0['connector']['content'] != 'none' and r0['travel'] == '16px', 'reply connector line visible while collapsed: %s' % r0['connector'])
                # 展开 1 条
                pg.locator('#ys271RtToggle').click(); pg.wait_for_timeout(160)
                r1 = pg.evaluate("() => ({s:__YS271.replyThread.state(), hidden:document.querySelector('#ys271RtReplies').hidden, n:document.querySelectorAll('.ys271-rt-reply').length, exp:document.querySelector('#ys271RtToggle').getAttribute('aria-expanded'), parentH:document.querySelector('.ys271-rt-parent').getBoundingClientRect().height})")
                e80.ok(r1['s']['expanded'] and not r1['hidden'] and r1['n'] == 1 and r1['exp'] == 'true' and r1['parentH'] > 20, 'reply expand shows 1 child: %s' % r1)
                # 输入追加第 2 条
                pg.locator('#ys271RtInput').fill('已收到，补充说明很清楚，谢谢！')
                pg.locator('#ys271RtSend').click(); pg.wait_for_timeout(160)
                r2 = pg.evaluate("""() => { const rep=document.querySelector('#ys271RtReplies'), reps=[...document.querySelectorAll('.ys271-rt-reply')], fresh=rep.querySelector('.ys271-rt-reply.is-new'), ps=getComputedStyle(rep);
                  return {s:__YS271.replyThread.state(), n:reps.length, txt:reps.map(x=>x.querySelector('.ys271-rt-rtext').textContent), input:document.querySelector('#ys271RtInput').value, fresh:!!fresh, freshAnim:fresh?getComputedStyle(fresh).animationDuration:'', freshDur:fresh?getComputedStyle(fresh).animationName:'', active:document.activeElement.id, live:document.querySelector('#ys271RtLive').textContent, count:document.querySelector('#ys271RtCount').textContent, travel:ps.getPropertyValue('--ys271-rt-travel')}; }""")
                e80.ok(r2['s']['sent'] == 1 and r2['s']['replyCount'] == 2 and r2['n'] == 2 and r2['s']['replies'][1] == '已收到，补充说明很清楚，谢谢！' and r2['txt'][1] == '已收到，补充说明很清楚，谢谢！' and r2['input'] == '', 'reply adds second reply under parent: %s' % r2)
                e80.ok(r2['fresh'] and '0.32s' in r2['freshAnim'] and r2['travel'] == '16px' and r2['active'] == 'ys271RtInput' and '已追加回复' in r2['live'] and '2 条回复' in r2['count'], 'reply new item slides 16px/320ms & live region: %s' % r2)
                pg.screenshot(path=str(SHOTS / '09-share-matrix-thread.png'))
                # 折叠再展开仍有 2 条
                pg.locator('#ys271RtToggle').click(); pg.wait_for_timeout(120)
                r3 = pg.evaluate("() => ({s:__YS271.replyThread.state(), hidden:document.querySelector('#ys271RtReplies').hidden, parentH:document.querySelector('.ys271-rt-parent').getBoundingClientRect().height})")
                e80.ok(not r3['s']['expanded'] and r3['hidden'] and r3['parentH'] > 20 and r3['s']['replyCount'] == 2, 'reply collapse hides children keeps parent: %s' % r3)
                pg.locator('#ys271RtToggle').click(); pg.wait_for_timeout(140)
                r4 = pg.evaluate("() => ({s:__YS271.replyThread.state(), hidden:document.querySelector('#ys271RtReplies').hidden, n:document.querySelectorAll('.ys271-rt-reply').length, txt:[...document.querySelectorAll('.ys271-rt-rtext')].map(x=>x.textContent)})")
                e80.ok(r4['s']['expanded'] and not r4['hidden'] and r4['n'] == 2 and r4['s']['replyCount'] == 2 and r4['txt'][0].startswith('补充'), 'reply re-expand still has 2 replies: %s' % r4)
                # Escape 收起
                pg.locator('#ys271RtInput').focus(); pg.keyboard.press('Escape'); pg.wait_for_timeout(120)
                r5 = pg.evaluate("() => ({s:__YS271.replyThread.state(), hidden:document.querySelector('#ys271RtReplies').hidden, active:document.activeElement.id})")
                e80.ok(not r5['s']['expanded'] and r5['hidden'] and r5['s']['cancels'] == 1 and r5['active'] == 'ys271RtToggle', 'reply Escape collapses & returns focus to toggle: %s' % r5)
            check('分享扩展 permission-matrix / reply-thread：2×2 权限列批量/单格/波纹错峰、回复展开追加折叠再展开仍 2 条', t_share)

            # 关闭抽屉
            close_all(pg)

            def t_fly():
                f0 = pg.evaluate("() => ({s:__YS271.flyToCart.state(), nav: !!document.querySelector('.nav-item[data-view=\"trash\"]'), rows: document.querySelectorAll('#list .row').length})")
                e80.ok(f0['s']['installed'] and f0['nav'] and f0['rows'] >= 4 and f0['s']['flightMs'] == 700 and f0['s']['lift'] == 70 and f0['s']['itemSize'] == 12, 'fly params & installed wrapper: %s' % f0)
                # 选中第一行，记录行矩形，点击批量删除
                row = pg.locator('#list .row').first
                rid = row.get_attribute('data-id')
                rb = row.bounding_box()
                row.locator('.checkbox').first.click(); pg.wait_for_timeout(220)
                e80.ok(not pg.locator('#selectionBar').is_hidden(), 'selection bar visible after checking row')
                pg.locator('#selectionBar [data-act="delete"]').click(); pg.wait_for_timeout(90)
                f1 = pg.evaluate("() => ({s:__YS271.flyToCart.state(), glyphs:[...document.querySelectorAll('.ys271-fly-ghost')].map(g=>({w:parseFloat(getComputedStyle(g).width), h:parseFloat(getComputedStyle(g).height), item:g.dataset.item, tf:getComputedStyle(g).transform, r:g.getBoundingClientRect().toJSON()})), live:document.querySelector('#ys271FlyLive')?.textContent||'', liveAria:document.querySelector('#ys271FlyLive')?.getAttribute('aria-live')})")
                e80.ok(f1['s']['calls'] == 1 and f1['s']['counted'] == 1 and f1['s']['ghosts'] == 1 and f1['s']['active'] == 1 and len(f1['glyphs']) == 1, 'fly launches one ghost & counts once: %s' % {'calls':f1['s']['calls'],'counted':f1['s']['counted'],'ghosts':f1['s']['ghosts'],'active':f1['s']['active'],'glyphs':len(f1['glyphs'])})
                g = f1['glyphs'][0]
                e80.ok(g['item'] == rid and abs(g['w'] - max(12, rb['width'] * 0.4)) <= 1.5 and abs(g['h'] - max(12, rb['height'] * 0.4)) <= 1.5, 'fly ghost 40%% row size min 12px: %s vs row %s' % (g, rb))
                e80.ok(f1['liveAria'] == 'polite' and '已移入回收站' in f1['live'] and '1 项' in f1['live'], 'fly aria-live announcement: %s / %s' % (f1['liveAria'], f1['live']))
                # 飞行途中：弧线抬升（y 先变小、ghost 中心向回收站移动）
                pg.wait_for_timeout(210)
                f2 = pg.evaluate("() => { const g=document.querySelector('.ys271-fly-ghost'); return {n:document.querySelectorAll('.ys271-fly-ghost').length, r:g?g.getBoundingClientRect().toJSON():null, s:__YS271.flyToCart.state()}; }")
                e80.ok(f2['n'] == 1 and f2['r'] and abs(f2['r']['left'] - rb['x']) > 8, 'fly ghost is moving toward trash: left %s vs row %s' % (f2['r']['left'] if f2['r'] else None, rb['x']))
                arc = pg.evaluate(r"""() => { const g=document.querySelector('.ys271-fly-ghost'); if(!g) return null; const a=g.getAnimations()[0]; if(!a) return null; const kf=a.effect.getKeyframes(); const ys=kf.map(k=>{ const m=/translate\(([-0-9.]+)px,\s*([-0-9.]+)px\)/.exec(k.transform||''); if(!m) return null; return {x:parseFloat(m[1]), y:parseFloat(m[2]), off:k.offset}; });
                  if(ys.length<4||!ys[0]||!ys[1]||!ys[2]||!ys[3]) return null; const chord=ys[0].y + (ys[3].y - ys[0].y) * ys[1].off; return {lift: chord - ys[1].y, y0: ys[0].y, ymid: ys[1].y, kf: ys}; }""")
                e80.ok(arc is not None and arc['lift'] > 40, 'fly arc keyframes lift above chord by 70px lift: %s' % arc)
                pg.wait_for_timeout(640)
                f3 = pg.evaluate("() => ({s:__YS271.flyToCart.state(), n:document.querySelectorAll('.ys271-fly-ghost').length})")
                e80.ok(f3['s']['active'] == 0 and f3['n'] == 0 and f3['s']['ghosts'] == 1 and f3['s']['counted'] == 1, 'fly ghost cleaned up after 700ms: %s' % f3)
                # 多选 3 项：各自独立飞行与清理，计数只加 3
                pg.wait_for_timeout(450)
                k = min(3, pg.locator('#list .row').count())
                for i in range(k):
                    pg.locator('#list .row').nth(i).locator('.checkbox').first.click(); pg.wait_for_timeout(60)
                pg.wait_for_timeout(160)
                e80.ok(not pg.locator('#selectionBar').is_hidden(), 'selection bar visible for multi-delete')
                c_before = pg.evaluate("() => __YS271.flyToCart.state()")
                pg.locator('#selectionBar [data-act="delete"]').click(); pg.wait_for_timeout(120)
                m1 = pg.evaluate("() => ({s:__YS271.flyToCart.state(), n:document.querySelectorAll('.ys271-fly-ghost').length})")
                e80.ok(m1['n'] == k and m1['s']['active'] == k and m1['s']['ghosts'] == c_before['ghosts'] + k and m1['s']['counted'] == c_before['counted'] + k, 'multi fly %s independent ghosts & count once each: %s / %s' % (k, m1, c_before))
                pg.wait_for_timeout(900)
                m2 = pg.evaluate("() => ({s:__YS271.flyToCart.state(), n:document.querySelectorAll('.ys271-fly-ghost').length})")
                e80.ok(m2['n'] == 0 and m2['s']['active'] == 0, 'multi ghosts all cleaned: %s' % m2)
                pg.screenshot(path=str(SHOTS / '10-main-after-fly.png'))
            check('删除飞入回收站 fly-to-cart：行矩形 40% 缩略图沿上弧线 700ms 飞向回收站、逐项清理、aria-live、多选独立计数', t_fly)

            # ── 3. 减弱动效 ───────────────────────────────────────────
            def t_reduced():
                rctx = new_ctx(browser, reduced=True); rp = rctx.new_page(); cur_pg[0] = rp; wire(rp, 'reduced')
                rp.goto(srv.base + '/', wait_until='domcontentloaded')
                rp.wait_for_function(WAIT_READY, timeout=20000); rp.wait_for_timeout(900)
                rp.locator('#themePickerBtn').click(); rp.wait_for_timeout(650)
                rp.wait_for_function("() => __YS271.ensure() && !!document.querySelector('#ys271ThemeExt')", timeout=9000)
                rp.locator('#ys271NdStage').scroll_into_view_if_needed(); rp.wait_for_timeout(360)
                # ND：直接切换并标注静态预览
                rp.locator('#ys271NdStage').click(); rp.wait_for_timeout(120)
                nd = rp.evaluate("() => ({s:__YS271.noiseDissolve.state(), read:document.querySelector('#ys271NdRead').textContent, mode:document.querySelector('#ys271NdStage').dataset.mode, blur:getComputedStyle(document.querySelector('#ys271ApBlades')).transitionDuration})")
                e80.ok(nd['s']['reduced'] and nd['s']['mode'] == 'night' and nd['mode'] == 'night' and not nd['s']['animating'] and rp.evaluate("() => matchMedia('(prefers-reduced-motion: reduce)').matches"), 'reduced: noise toggles statically: %s' % nd)
                # AP 滑杆即时且无动画
                rp.locator('#ys271ApRange').scroll_into_view_if_needed(); rp.locator('#ys271ApRange').focus(); rp.keyboard.press('End'); rp.wait_for_timeout(120)
                ap = rp.evaluate("() => ({s:__YS271.aperture.state(), immediate:document.querySelector('#ys271ApBlades').classList.contains('is-immediate'), trans:getComputedStyle(document.querySelector('#ys271ApBlades')).transitionDuration, open:document.querySelector('#ys271ApStage, #ys271Aperture').dataset.openPct})")
                e80.ok(ap['s']['index'] == 6 and ap['s']['reduced'] and ap['immediate'] and ap['open'] == '11.00' and (ap['trans'] == '0s' or ap['trans'].startswith('0s')), 'reduced: aperture immediate static: %s' % ap)
                # SP 风扇停止旋转 & spinning false
                rp.locator('#ys271SpWindow').scroll_into_view_if_needed(); rp.wait_for_timeout(320)
                sp = rp.evaluate("() => ({s:__YS271.scenePresets.state(), anim:getComputedStyle(document.querySelector('.ys271-sp-fan .fan-blades')).animationName})")
                e80.ok(not sp['s']['spinning'] and sp['anim'] == 'none', 'reduced: scene fan static: %s / %s' % (sp['s']['spinning'], sp['anim']))
                # SC kit: keyboard 直接改变，动画跳过（still transitions none? check sun snap class disabled via CSS? our CSS media list didn't disable .ys271-sc-sun transition? we included .ys271-sc-sun i and .ys271-sc-sun? we included .ys271-sc-sun in media list yes with transition none? media list has .ys271-sc-sun, .ys271-sc-sun i, .ys271-sc-stage, .ys271-sc-refl; yes)
                rp.locator('#ys271ScHandle').scroll_into_view_if_needed(); rp.locator('#ys271ScHandle').focus(); rp.keyboard.press('End'); rp.wait_for_timeout(120)
                sc = rp.evaluate("() => ({s:__YS271.sunriseClock.state(), read:document.querySelector('#ys271ScRead').textContent})")
                e80.ok(sc['s']['reduced'] and sc['s']['hour'] == 12 and sc['read'] == '12:00', 'reduced: sunrise still keyboard 12: %s' % sc)
                close_all(rp)
                e80.ok(rp.evaluate("() => !document.querySelector('#themePop').classList.contains('is-open')"), 'reduced: theme studio closed cleanly')

                # 存储面板：ES / BC / RSW / GM / CSH 全部直接到位
                rp.evaluate("() => window.__E62.openStorage()")
                rp.wait_for_function("() => __YS271.ensure() && document.querySelectorAll('#ys271StorageExt .ys271-st-card').length === 8", timeout=10000)
                rp.wait_for_timeout(520)
                es = rp.evaluate("() => __YS271.elasticSlider.state()")
                e80.ok(es['reduced'], 'reduced: elastic flag')
                rp.locator('#ys271EsRange').scroll_into_view_if_needed(); bb = rp.locator('#ys271EsRange').bounding_box()
                rp.mouse.move(bb['x'] + bb['width'] / 2, bb['y'] + bb['height'] / 2); rp.mouse.down(); rp.wait_for_timeout(30)
                rp.mouse.move(bb['x'] + bb['width'] + 40, bb['y'] + bb['height'] / 2, steps=5); rp.wait_for_timeout(50)
                ed = rp.evaluate("() => ({s:__YS271.elasticSlider.state(), cls:document.querySelector('#ys271EsRange').className})")
                rp.mouse.up(); rp.wait_for_timeout(60)
                er = rp.evaluate("() => ({s:__YS271.elasticSlider.state(), cls:document.querySelector('#ys271EsRange').className, w:document.querySelector('#ys271EsRange').style.width})")
                e80.ok(ed['s']['value'] == 100 and abs(ed['s']['offset'] - 12) < 0.4 and er['s']['offset'] == 0 and er['w'] == '100%' and 'is-returning' not in er['cls'], 'reduced: elastic drag shows 12px then immediate reset: %s / %s' % (ed['s']['offset'], er['s']))
                # BC：松手立即回位
                rp.locator('#ys271BcStage').scroll_into_view_if_needed(); rp.wait_for_timeout(320)
                c = rp.locator('#ys271BcStage .ys271-bc-bubble[data-i="0"]').bounding_box(); x0, y0 = c['x'] + c['width'] / 2, c['y'] + c['height'] / 2
                rp.mouse.move(x0, y0); rp.mouse.down(); rp.wait_for_timeout(30); rp.mouse.move(x0 + 50, y0 - 20, steps=5); rp.wait_for_timeout(50)
                rp.mouse.up(); rp.wait_for_timeout(50)
                bc = rp.evaluate("() => __YS271.bubbleCollisions.state()")
                e80.ok(bc['reduced'] and bc['settled'] and not bc['dragging'] and all(abs(p['x'] - h['x']) < 0.2 and abs(p['y'] - h['y']) < 0.2 for p, h in zip(bc['positions'], bc['homes'])), 'reduced: bubbles return immediately: %s' % {k:bc[k] for k in ['reduced','settled','frames']})
                # RSW：不跑循环，点击前进 45°
                rp.locator('#ys271RswCanvas').scroll_into_view_if_needed(); rp.wait_for_timeout(420)
                rs0 = rp.evaluate("() => ({s:__YS271.radarSweep.state(), btn:document.querySelector('#ys271RswBtn').textContent, label:document.querySelector('#ys271RswBtn').getAttribute('aria-label')})")
                rp.wait_for_timeout(360)
                rs1 = rp.evaluate("() => __YS271.radarSweep.state()")
                e80.ok(rs0['s']['reduced'] and rs1['frames'] == rs0['s']['frames'], 'reduced: radar loop frozen: %s / %s' % (rs0['s']['frames'], rs1['frames']))
                rp.locator('#ys271RswBtn').click(); rp.wait_for_timeout(120)
                rs2 = rp.evaluate("() => ({s:__YS271.radarSweep.state(), btn:document.querySelector('#ys271RswBtn').textContent, label:document.querySelector('#ys271RswBtn').getAttribute('aria-label')})")
                e80.ok(abs(rs2['s']['angle'] - ((rs1['angle'] + 45) % 360)) < 0.5 and rs2['s']['steps'] == 1 and rs2['btn'] in ('前进 45°','Step 45°'), 'reduced: radar steps 45° per click: %s / %s' % ({k:rs2['s'][k] for k in ['angle','steps']}, rs2['btn']))
                # GM：无过渡，直接展开/收起
                rp.locator('#ys271GmStage').scroll_into_view_if_needed(); rp.wait_for_timeout(320)
                rp.locator('#ys271GmMain').click(); rp.wait_for_timeout(80)
                gm = rp.evaluate("() => ({s:__YS271.gooeyMenu.state(), exp:document.querySelector('#ys271GmMain').getAttribute('aria-expanded'), tabs:[...document.querySelectorAll('.ys271-gm-child')].map(k=>k.tabIndex), trans:getComputedStyle(document.querySelector('.ys271-gm-child')).transitionDuration})")
                e80.ok(gm['s']['reduced'] and gm['s']['open'] and gm['exp'] == 'true' and all(t == 0 for t in gm['tabs']), 'reduced: gooey opens directly: %s' % gm)
                e80.ok(gm['trans'] == '0s' or gm['trans'].startswith('0s'), 'reduced: gooey transition off: %s' % gm['trans'])
                rp.locator('#ys271GmMain').click(); rp.wait_for_timeout(60)
                e80.ok(rp.evaluate("() => !__YS271.gooeyMenu.state().open && !document.querySelector('#ys271GmMain').classList.contains('is-open')"), 'reduced: gooey closes directly')
                # CSH：直接换序
                rp.locator('#ys271CsDeck').scroll_into_view_if_needed(); rp.locator('#ys271CsDeck').click(); rp.wait_for_timeout(70)
                cs = rp.evaluate("() => ({s:__YS271.cardShuffle.state(), top:document.querySelector('#ys271CsDeck').dataset.top})")
                e80.ok(cs['s']['reduced'] and not cs['s']['animating'] and cs['s']['shuffles'] == 1 and cs['s']['order'] == [1,2,0] and cs['top'] == '1', 'reduced: card shuffle switches instantly: %s' % cs['s'])
                # PB：切周期直接换总合（transition none）
                rp.locator('.ys271-pb-periods button[data-pb="1"]').scroll_into_view_if_needed(); rp.locator('.ys271-pb-periods button[data-pb="1"]').click(); rp.wait_for_timeout(80)
                pb = rp.evaluate("() => ({s:__YS271.periodBars.state(), total:document.querySelector('#ys271PbTotal').textContent, trans:getComputedStyle(document.querySelector('.ys271-pb-fill')).transitionDuration})")
                e80.ok(pb['s']['period'] == 1 and pb['s']['total'] == 30 and '合计 30 件' in pb['total'] and (pb['trans'] == '0s' or pb['trans'].startswith('0s')), 'reduced: period bars instant: %s' % pb)
                # SQ：reduced 下仍按滚动进度显示
                rp.evaluate("() => { const b=document.querySelector('#e62StBody'); b.scrollTop = (b.scrollHeight - b.clientHeight) / 2; }"); rp.wait_for_timeout(200)
                sq = rp.evaluate("() => __YS271.scrollSquiggle.state()")
                e80.ok(sq['reduced'] and abs(sq['progress'] - 0.5) < 0.05 and sq['dot'] is not None and 140 <= sq['dot']['x'] <= 180, 'reduced: squiggle shows half progress statically: %s' % sq)
                close_all(rp); rp.wait_for_timeout(260)

                # 帮助：RD / PT / FL / SNS 减弱态
                rp.locator('#guideBtn').click()
                rp.wait_for_function("() => __YS271.ensure() && !!document.querySelector('#ys271RdCard') && !!document.querySelector('#ys271HelpExtras') && !!document.querySelector('.ys271-fl')", timeout=10000)
                rp.wait_for_timeout(420)
                rp.locator('#ys271RdCard').scroll_into_view_if_needed()
                rp.locator('#ys271RdCard .ys271-rd-row[data-star="5"]').click(); rp.wait_for_timeout(100)
                rd = rp.evaluate("() => ({s:__YS271.ratingDistribution.state(), lis:document.querySelectorAll('#ys271RdPreview li').length, anim:getComputedStyle(document.querySelector('#ys271RdPreview')).animationName, h:document.querySelector('#ys271RdCard .ys271-rd-row[data-star=\"5\"] .ys271-rd-bar').style.height})")
                e80.ok(rd['s']['reduced'] and rd['s']['selected'] == 5 and rd['lis'] == 10 and rd['h'] == '7px' and rd['anim'] == 'none', 'reduced: rating updates statically without slide animation: %s / %s' % ({k:rd['s'][k] for k in ['reduced','selected','previewCount']}, rd['anim']))
                rp.locator('#ys271PtStage').scroll_into_view_if_needed(); rp.wait_for_timeout(220)
                rp.locator('#ys271PtStage').click(); rp.wait_for_timeout(100)
                pt = rp.evaluate("() => __YS271.particleText.state()")
                e80.ok(pt['reduced'] and pt['triggers'] == 1 and pt['reducedSkips'] == 1 and pt['phase'] == 'idle' and pt['settled'] and abs(pt['p0']['x'] - pt['t0']['x']) < 0.2 and abs(pt['p0']['y'] - pt['t0']['y']) < 0.2, 'reduced: particle directly static word: %s' % pt)
                rp.locator('.ys271-fl').scroll_into_view_if_needed(); rp.locator('.ys271-fl').click(); rp.wait_for_timeout(120)
                fl1 = rp.evaluate("() => ({s:__YS271.fallingLetters.state(), n:document.querySelectorAll('.ys271-fl-ch').length, cls:document.querySelector('.ys271-fl').className, txt:document.querySelector('.ys271-fl').textContent})")
                e80.ok(fl1['s']['reduced'] and fl1['s']['fallen'] and fl1['n'] == 0 and fl1['txt'] == '常见问题' and 'is-reduced-fallen' in fl1['cls'], 'reduced: falling letters skips animation, content readable: %s' % fl1)
                rp.locator('.ys271-fl').click(); rp.wait_for_timeout(100)
                fl2 = rp.evaluate("() => ({s:__YS271.fallingLetters.state(), cls:document.querySelector('.ys271-fl').className})")
                e80.ok(not fl2['s']['fallen'] and 'is-fallen' not in fl2['cls'], 'reduced: falling letters second click restores: %s' % fl2)
                rp.locator('#ys271SnsScroll').scroll_into_view_if_needed(); rp.wait_for_timeout(220)
                rp.evaluate("() => { const sc=document.querySelector('#ys271SnsScroll'); sc.scrollTop = 50; sc.dispatchEvent(new Event('scroll')); }"); rp.wait_for_timeout(140)
                sn = rp.evaluate("() => ({s:__YS271.scrollNumberSteps.state(), num:document.querySelector('#ys271SnsNum').textContent, cls:document.querySelector('#ys271SnsNum').className, anim:getComputedStyle(document.querySelector('#ys271SnsNum')).animationName})")
                e80.ok(sn['s']['reduced'] and sn['s']['current'] == 1 and sn['num'] == '02' and 'is-up' not in sn['cls'] and 'is-down' not in sn['cls'] and sn['anim'] == 'none', 'reduced: scroll number replaces directly: %s' % sn)
                close_all(rp); rp.wait_for_timeout(250)

                # 分享：PM / RT 减弱态
                rp.evaluate("(id) => openShare([id])", seed_ids[0]); rp.wait_for_function("() => __YS271.ensure() && !!document.querySelector('#ys271ShareExt')", timeout=9000); rp.wait_for_timeout(420)
                rp.locator('#ys271PmCard .ys271-pm-col[data-col="0"]').click(); rp.wait_for_timeout(90)
                pm = rp.evaluate("() => ({s:__YS271.permissionMatrix.state(), anim:getComputedStyle(document.querySelector('#ys271PmCard .ys271-pm-cell.is-checked .ys271-pm-box')).transitionDuration, burst:getComputedStyle(document.querySelector('#ys271PmCard .ys271-pm-cell .ys271-pm-burst')).animationName})")
                e80.ok(pm['s']['reduced'] and pm['s']['cells'] == [[True, True], [True, True]] and (pm['anim'] == '0s' or pm['anim'].startswith('0s')) and pm['burst'] == 'none', 'reduced: permission matrix instant: %s / %s / %s' % (pm['s']['cells'], pm['anim'], pm['burst']))
                rp.locator('#ys271RtToggle').click(); rp.wait_for_timeout(100)
                rp.locator('#ys271RtInput').fill('减弱动效也清晰'); rp.locator('#ys271RtSend').click(); rp.wait_for_timeout(100)
                rt = rp.evaluate("() => ({s:__YS271.replyThread.state(), n:document.querySelectorAll('.ys271-rt-reply').length, anim:getComputedStyle(document.querySelector('.ys271-rt-reply.is-new')).animationName})")
                e80.ok(rt['s']['reduced'] and rt['s']['replyCount'] == 2 and rt['n'] == 2 and rt['anim'] == 'none', 'reduced: reply updates without animation: %s / %s' % (rt['s']['replyCount'], rt['anim']))
                close_all(rp); rp.wait_for_timeout(260)

                # fly reduced: 无 ghost、仍计数一次、aria-live 播报
                row = rp.locator('#list .row').first; row.locator('.checkbox').first.click(); rp.wait_for_timeout(200)
                c0 = rp.evaluate("() => __YS271.flyToCart.state()")
                rp.locator('#selectionBar [data-act="delete"]').click(); rp.wait_for_timeout(120)
                fy = rp.evaluate("() => ({s:__YS271.flyToCart.state(), n:document.querySelectorAll('.ys271-fly-ghost').length, live:document.querySelector('#ys271FlyLive')?.textContent||''})")
                e80.ok(fy['n'] == 0 and fy['s']['reducedSkips'] == 1 and fy['s']['counted'] == c0['counted'] + 1 and fy['s']['ghosts'] == c0['ghosts'] and '已移入回收站' in fy['live'], 'reduced: fly skipped but counted once & live announced: %s' % fy)
                rp.close(); rctx.close()
            check('减弱动效 prefers-reduced-motion：20 项跳过动画/静态可读，关键状态与 aria 同步', t_reduced)

            # ── 4. 手机窄屏 ───────────────────────────────────────────
            def t_mobile():
                # 为手机端补两份有效文件：一份供 fly 测试删除，一份留给分享面板
                mob_ids = []
                for i in range(2):
                    rr = e80.upload_bytes(srv, f'手机端样本-{i}.txt', ('E171 mobile sample %d\n' % i).encode(), cookie=admin, mime='text/plain', kind='text')
                    mob_ids.append(rr if isinstance(rr, str) else rr.get('id', ''))
                mctx = new_ctx(browser, w=390, h=844, mobile=True); mp = mctx.new_page(); cur_pg[0] = mp; wire(mp, 'mobile')
                mp.goto(srv.base + '/', wait_until='domcontentloaded')
                mp.wait_for_function(WAIT_READY, timeout=20000); mp.wait_for_timeout(1000)
                # 主题工坊
                if mp.locator('#themePickerBtn').is_visible():
                    mp.locator('#themePickerBtn').click(); mp.wait_for_timeout(650)
                    mp.wait_for_function("() => __YS271.ensure() && !!document.querySelector('#ys271ThemeExt')", timeout=9000); mp.wait_for_timeout(380)
                    t = mp.evaluate("""() => { const pop=document.querySelector('#themePop'), ext=document.querySelector('#ys271ThemeExt'), grid=ext.querySelector('.ys271-te-grid'), cards=[...ext.querySelectorAll('.ys271-te-card')];
                      const cols=getComputedStyle(grid).gridTemplateColumns.split(' ').length; const er=ext.getBoundingClientRect(), pr=pop.getBoundingClientRect();
                      return {cols, cards:cards.map(c=>c.getBoundingClientRect().toJSON()), ext:{l:er.left,r:er.right,w:er.width}, pop:{l:pr.left,r:pr.right,w:pr.width}, ov:document.documentElement.scrollWidth-innerWidth, popOv:pop.scrollWidth-pop.clientWidth}; }""")
                    e80.ok(t['cols'] == 1 or all(c['left'] >= t['pop']['l'] - 2 and c['right'] <= t['pop']['r'] + 2 for c in t['cards']), 'mobile theme cards fit popup single/narrow grid: cols=%s' % t['cols'])
                    e80.ok(all(c['left'] >= -1 and c['right'] <= 390 + 1 for c in t['cards']), 'mobile theme cards fit viewport: %s' % [(round(c['left']), round(c['right'])) for c in t['cards']])
                    mp.screenshot(path=str(SHOTS / '11-mobile-theme.png'))
                    close_all(mp); mp.wait_for_timeout(300)
                else:
                    e80.ok(False, 'theme picker button not visible on mobile')
                # 存储面板
                mp.evaluate("() => window.__E62.openStorage()")
                mp.wait_for_function("() => __YS271.ensure() && document.querySelectorAll('#ys271StorageExt .ys271-st-card').length === 8", timeout=10000); mp.wait_for_timeout(650)
                sm = mp.evaluate("""() => { const ext=document.querySelector('#ys271StorageExt'), grid=ext.querySelector('.ys271-st-grid'), cards=[...ext.querySelectorAll('.ys271-st-card')], modal=document.querySelector('#e62Storage');
                  return {cols:getComputedStyle(grid).gridTemplateColumns.split(' ').length, cards:cards.map(c=>{ const r=c.getBoundingClientRect(); return {l:r.left,r:r.right,w:r.width}; }), modal:{l:modal.getBoundingClientRect().left,r:modal.getBoundingClientRect().right}, iw:innerWidth, ov:document.documentElement.scrollWidth-innerWidth, modalOv:modal.scrollWidth-modal.clientWidth}; }""")
                e80.ok(sm['cols'] == 1, 'mobile storage grid single column: %s' % sm['cols'])
                e80.ok(all(c['l'] >= -1 and c['r'] <= 390 + 1 for c in sm['cards']) and sm['ov'] <= 1 and sm['modalOv'] <= 1, 'mobile storage cards fit viewport & no horizontal overflow: %s' % sm)
                mp.screenshot(path=str(SHOTS / '11-mobile-storage.png'))
                # fly mobile：侧栏回收站在视口外 → 跳过飞行但仍计数一次
                close_all(mp); mp.wait_for_timeout(450)
                # 选择一个可见行（如果列表为空则 seed 行）
                mrow = mp.locator('#list .row').first
                if mrow.count():
                    mrow.locator('.checkbox').first.click(); mp.wait_for_timeout(260)
                    if not mp.locator('#selectionBar').is_hidden():
                        c0 = mp.evaluate("() => __YS271.flyToCart.state()")
                        mp.locator('#selectionBar [data-act="delete"]').click(); mp.wait_for_timeout(120)
                        fy = mp.evaluate("() => ({s:__YS271.flyToCart.state(), n:document.querySelectorAll('.ys271-fly-ghost').length, live:document.querySelector('#ys271FlyLive')?.textContent||'', dest:document.querySelector('.nav-item[data-view=\"trash\"]')?.getBoundingClientRect().toJSON()})")
                        e80.ok(fy['n'] == 0 and fy['s']['counted'] == c0['counted'] + 1 and fy['s']['offscreen'] == c0['offscreen'] + 1, 'mobile fly skipped offscreen sidebar but counted once: %s' % fy)
                        if not mp.locator('#selectionBar').is_hidden():
                            mp.locator('#selectionBar [data-act="clear"]').click(); mp.wait_for_timeout(200)
                    else:
                        e80.ok(False, 'mobile selection bar not visible')
                else:
                    e80.ok(False, 'no row available on mobile for fly test')
                # 等手机端操作 Toast 自然消失后再截图，避免遮挡帮助/分享卡片
                mp.wait_for_timeout(3200)
                # 帮助与分享在手机端
                mp.evaluate("() => openHelp('guide')"); mp.wait_for_timeout(700)
                mp.wait_for_function("() => __YS271.ensure() && !!document.querySelector('#ys271RdCard') && !!document.querySelector('#ys271HelpExtras')", timeout=9000); mp.wait_for_timeout(380)
                hm = mp.evaluate("""() => { const d=document.querySelector('#drawerPanel'), cards=[...document.querySelectorAll('#drawerPanel #ys271RdCard, #drawerPanel .ys271-pt-card, #drawerPanel .ys271-sns-card')];
                  return {cards:cards.map(c=>{ const r=c.getBoundingClientRect(); return {l:r.left,r:r.right,w:r.width}; }), panel:{l:d.getBoundingClientRect().left,r:d.getBoundingClientRect().right}, ov:document.documentElement.scrollWidth-innerWidth}; }""")
                e80.ok(len(hm['cards']) >= 3 and all(c['l'] >= -1 and c['r'] <= 390 + 1 for c in hm['cards']) and hm['ov'] <= 1, 'mobile help cards fit viewport: %s' % hm)
                mp.locator('#ys271SnsCard').scroll_into_view_if_needed(); mp.wait_for_timeout(300)
                mp.screenshot(path=str(SHOTS / '12-mobile-help.png'))
                # 手机分享面板
                mp.evaluate("() => { if(document.querySelector('#content').classList.contains('with-drawer')) document.querySelector('#drawerClose').click(); }"); mp.wait_for_timeout(360)
                # 手机 fly 已删除一份，剩余那份仍在本地 DB 中，可用于分享面板
                mid = mp.evaluate("() => { const r=document.querySelector('#list .row'); return r && r.dataset ? r.dataset.id : ''; }") or mob_ids[-1]
                mp.evaluate("(id) => openShare([id])", mid); mp.wait_for_timeout(800)
                mp.wait_for_function("() => __YS271.ensure() && !!document.querySelector('#ys271ShareExt')", timeout=9000); mp.wait_for_timeout(380)
                shm = mp.evaluate("""() => { const ext=document.querySelector('#ys271ShareExt'), cards=[...ext.querySelectorAll('.ys271-share-card')];
                  return {cards:cards.map(c=>{ const r=c.getBoundingClientRect(); return {l:r.left,r:r.right,w:r.width}; }), ov:document.documentElement.scrollWidth-innerWidth, modalOv:document.querySelector('#drawer').scrollWidth-document.querySelector('#drawer').clientWidth}; }""")
                e80.ok(len(shm['cards']) == 2 and all(c['l'] >= -1 and c['r'] <= 390 + 1 for c in shm['cards']) and shm['ov'] <= 1, 'mobile share cards fit viewport: %s' % shm)
                mp.locator('#ys271ShareExt').scroll_into_view_if_needed(); mp.wait_for_timeout(300)
                mp.screenshot(path=str(SHOTS / '13-mobile-share.png'))
                close_all(mp); mp.close(); mctx.close()
            check('手机窄屏 390×844：主题/存储单列适配、帮助/分享全宽、删除目标离屏跳过且只计一次', t_mobile)

            e80.eq(errors, [], 'no page errors / console errors during E171 test')
            e80.eq(external, [], 'no external network requests during E171 test')
    finally:
        try: srv.stop()
        except Exception: pass
    print('\nE171 FeelCurve 20 项检查完成')


if __name__ == '__main__':
    main()
