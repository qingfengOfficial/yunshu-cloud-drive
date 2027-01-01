#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E165 FeelCurve 动效：移动菜单图标形态 icon-morph / 点击水波纹 click-ripple /
复制成功变形 copy-confirmation / 收藏星标粒子爆发 like-burst 适配。"""
import importlib.util, math, re
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)
from playwright.sync_api import sync_playwright


def main():
    srv = e80.Server(prefix='e165', extra_cfg={'quotaGB': 0.05}); srv.start()
    admin = e80.login_cookie(srv, {'user': 'admin', 'token': srv.token})
    fid = e80.upload_bytes(srv, 'e165-动效样例.txt', b'e165 share and favorite payload\n' * 20, cookie=admin, mime='text/plain', kind='text')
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
        opts = {'viewport': {'width': w, 'height': h}, 'permissions': ['clipboard-read', 'clipboard-write']}
        if mobile:
            opts.update({'device_scale_factor': 2, 'is_mobile': True, 'has_touch': True})
        if reduced:
            opts['reduced_motion'] = 'reduce'
        ctx = browser.new_context(**opts)
        e80.add_cookie(ctx, srv.base, admin)
        return ctx

    def wait_app(pg):
        pg.wait_for_function("() => window.__YS265 && window.YUNSHU_ME && state && state.loadedOnce && window.__E66", timeout=20000)
        pg.wait_for_timeout(720)

    def open_share(pg):
        pg.evaluate("(fid) => { state.detail=fid; state.shareIds=[fid]; state.drawerMode='share'; renderDrawer(); }", fid)
        pg.wait_for_function("() => { const i=document.getElementById('shareLink'); return i && /\\/\\?share=[a-f0-9]+$/.test(i.value); }", timeout=8000)
        pg.wait_for_function("() => { const b=document.querySelector('#drawerPanel button[data-p=\"copy\"]'); return b && b.classList.contains('ys265-copy-btn'); }", timeout=3000)
        pg.wait_for_timeout(60)

    def select_fid(pg):
        pg.evaluate("(fid) => { state.selection = new Set([fid]); state.selectMode = true; renderSelection(); }", fid)
        pg.wait_for_selector('#selectionBar:not([hidden])', timeout=3000)
        pg.wait_for_timeout(120)

    def check(n, fn):
        e80.test(n, fn)

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=e80.CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
            html = (ROOT / 'index.html').read_text(encoding='utf-8')

            # ── 1. 静态契约 ───────────────────────────────────────────
            def t_static():
                e80.ok('<style id="ys265-feel-style">' in html, 'E165 style present')
                e80.ok('E165 · FeelCurve' in html and 'window.__YS265' in html, 'E165 script hooks present')
                e80.eq(html.count('<script'), 59, 'inline script count stays 59')
                i = html.index('<style id="ys265-feel-style">'); j = html.index('</style>', i); css = html[i:j]
                for tok in ['.ys265-menu-line', 'translateY(5px) rotate(-45deg)', 'translateY(-5px) rotate(45deg)',
                            '320ms cubic-bezier(.25, 1.48, .45, 1)', '.ys265-ripple', 'width: 220px', 'overflow: hidden',
                            '.ys265-copy-btn', '.ys265-ic-check', 'stroke-dashoffset', '280ms cubic-bezier(.2, .8, .2, 1)',
                            '.ys265-burst-layer', '.ys265-particle', 'prefers-reduced-motion: reduce', ':root[data-anim="off"]']:
                    e80.ok(tok in css, 'missing E165 css token: ' + tok)
                e80.ok('transition: all' not in css.replace(' ', ''), 'no transition: all in E165 style')
                e80.ok('http://' not in css and 'https://' not in css, 'no external resource in E165 style')
                for tok in ['SIZE = 220, DURATION = 320', "cubic-bezier(.2, .8, .2, 1)",
                            'HOLD = 1200, MORPH = 280, ICON = 20', 'COUNT = 16, RADIUS = 92, BOUNCE = 1.35, DURATION = 640',
                            "['#F63C63', '#FF9242', '#ED5EA9', '#FF6658']", 'radius * 0.76',
                            "{ transform: 'scale(.82)', offset: .12 }", "{ transform: 'scale(.96)', offset: .7 }",
                            'pointerdown', 'e.detail !== 0', 'trigger(t, null, null)', 'aria-hidden', 'pointer-events']:
                    e80.ok(tok in html, 'missing E165 JS spec/token: ' + tok)
                e80.ok(html.count('__YS265.copy.start') >= 2 and html.count('__YS265.copy.confirm') >= 2,
                       'both connected and base share-copy branches hook E165 copy confirmation')
                mb = html[html.index('id="menuBtn"'): html.index('id="menuBtn"') + 600]
                e80.eq(mb.count('ys265-menu-line'), 3, 'menuBtn has three morph lines')
                e80.ok('id="i-menu"' in html, 'i-menu symbol kept for railBtn')
                e80.ok("const COUNT = 16, RADIUS = 92, BOUNCE = 1.35, DURATION = 640" in html and 'like-burst（收藏星标）' in html,
                       'like-burst adapted to favorite star with official params')
            check('静态：E165 样式/脚本在位、59 段脚本不变、四项官方数值与双分支复制挂载齐全、无外链', t_static)

            # ── 2. 桌面四项效果 ────────────────────────────────────────
            ctx = new_ctx(browser); page = ctx.new_page(); wire(page, 'desktop')
            page.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(page)

            def t_ripple_desktop():
                e80.eq(page.evaluate("() => window.__YS265.version"), 'E165', 'E165 API live')
                e80.eq(page.locator('.ys265-ripple').count(), 0, 'no ripple before click')
                sel = '.chip[data-filter="doc"]'
                box = page.locator(sel).bounding_box()
                cx = box['x'] + box['width'] * 0.72; cy = box['y'] + box['height'] * 0.58
                page.mouse.click(cx, cy)
                page.wait_for_timeout(25)
                d = page.evaluate("""(sel) => {
                    const b = document.querySelector(sel), s = b.querySelector(':scope > .ys265-ripple');
                    if (!s) return {has:false};
                    const cs = getComputedStyle(s), bs = getComputedStyle(b);
                    const anims = s.getAnimations().map(a => ({dur:a.effect.getTiming().duration, easing:a.effect.getTiming().easing,
                        kf:a.effect.getKeyframes().map(k => ({transform:k.transform, opacity:k.opacity}))}));
                    const br = b.getBoundingClientRect();
                    return {has:true, width:s.offsetWidth, height:s.offsetHeight, radius:cs.borderRadius, pe:cs.pointerEvents,
                            hidden:s.getAttribute('aria-hidden'), overflow:bs.overflow, pos:bs.position,
                            left:s.style.left, top:s.style.top, br:br, anims};
                }""", sel)
                e80.ok(d.get('has'), 'ripple span created on pointer click')
                e80.eq(d['width'], 220, 'ripple diameter 220px')
                e80.eq(d['height'], 220, 'ripple height 220px')
                e80.eq(d['radius'], '50%', 'ripple is circle')
                e80.eq(d['pe'], 'none', 'ripple pointer-events none')
                e80.eq(d['hidden'], 'true', 'ripple aria-hidden')
                e80.eq(d['overflow'], 'hidden', 'button clips ripple')
                e80.eq(d['pos'], 'relative', 'button is positioning context')
                exp_l = cx - d['br']['x'] - 110; exp_t = cy - d['br']['y'] - 110
                e80.ok(abs(float(d['left'].replace('px', '')) - exp_l) <= 1.5, f"ripple left follows pointer ({d['left']} vs {exp_l})")
                e80.ok(abs(float(d['top'].replace('px', '')) - exp_t) <= 1.5, f"ripple top follows pointer ({d['top']} vs {exp_t})")
                a = d['anims'][0] if d['anims'] else {}
                e80.eq(a.get('dur'), 320, 'ripple duration 320ms')
                e80.ok('cubic-bezier(0.2, 0.8, 0.2, 1)' in str(a.get('easing')), 'ripple easing: ' + str(a.get('easing')))
                kf = a.get('kf') or []
                e80.ok(kf and kf[0].get('transform') == 'scale(0)' and kf[-1].get('transform') == 'scale(1)', 'ripple scales 0 -> 1: ' + str(kf))
                e80.ok(kf and abs(float(kf[0].get('opacity')) - 0.65) < 0.01 and float(kf[-1].get('opacity')) == 0, 'ripple opacity .65 -> 0: ' + str(kf))
                page.wait_for_timeout(380)
                e80.eq(page.evaluate("() => document.querySelector('.chip[data-filter=\"doc\"] .ys265-ripple').getAnimations().length"), 0, 'ripple animation finishes at 320ms')
                e80.eq(page.locator('.chip[data-filter="doc"] .ys265-ripple').count(), 1, 'single ripple node reused per button')
                page.locator(sel).click(); page.wait_for_timeout(20)
                e80.eq(page.locator('.chip[data-filter="doc"] .ys265-ripple').count(), 1, 'repeat click reuses one ripple node')
                page.wait_for_timeout(360)
                # 键盘触发：从中心扩散
                kb = '.chip[data-filter="image"]'
                b2 = page.locator(kb).bounding_box()
                page.locator(kb).focus(); page.keyboard.press('Enter'); page.wait_for_timeout(25)
                k = page.evaluate("""(sel) => { const b=document.querySelector(sel), s=b.querySelector(':scope > .ys265-ripple'); if(!s) return {has:false}; const r=b.getBoundingClientRect(); return {has:true, left:parseFloat(s.style.left), top:parseFloat(s.style.top), w:r.width, h:r.height}; }""", kb)
                e80.ok(k.get('has'), 'keyboard Enter creates ripple')
                e80.ok(abs(k['left'] - (k['w']/2 - 110)) <= 1.5 and abs(k['top'] - (k['h']/2 - 110)) <= 1.5,
                       f"keyboard ripple originates from button center ({k})")
                page.wait_for_timeout(360)
                e80.eq(page.locator(kb + ' .ys265-ripple').count(), 1, 'keyboard ripple node present after finish (hidden)')
                page.evaluate("() => { state.filter = 'all'; render(); }")
                page.wait_for_timeout(80)
            check('点击水波纹：指针落点 220px/320ms 扩散并裁切按钮内；键盘触发从中心；重复点击复用节点', t_ripple_desktop)

            def t_copy_desktop():
                open_share(page)
                btn = page.locator('#drawerPanel button[data-p="copy"]').first
                link = page.locator('#shareLink').input_value()
                before = btn.evaluate("""b => { const ic=b.querySelector('.ys265-copy-icon'); const cs=getComputedStyle(b); return {w:b.getBoundingClientRect().width, h:b.getBoundingClientRect().height, gap:cs.columnGap||cs.gap, iconW:ic.getBoundingClientRect().width, iconH:ic.getBoundingClientRect().height, label:b.querySelector('.ys265-copy-label')?.textContent, copy:!!b.querySelector('.ys265-ic-copy'), check:!!b.querySelector('.ys265-ic-check')}; }""")
                e80.ok(before['copy'] and before['check'], 'copy and check svg both present')
                e80.eq(before['label'], '复制', 'label preserved')
                e80.eq(before['iconW'], 20, 'official icon size 20px')
                e80.eq(before['iconH'], 20, 'icon height 20px')
                e80.eq(before['gap'], '8px', 'icon-text gap 8px')
                btn.click()
                page.wait_for_selector('#drawerPanel button[data-p="copy"].is-copied', timeout=3000)
                page.wait_for_function("(link) => navigator.clipboard.readText().then(v => v === link)", arg=link, timeout=5000)
                e80.ok('分享链接已复制到剪贴板' in page.locator('#toasts').inner_text(), 'copy success toast preserved')
                d = page.evaluate("""() => { const b=document.querySelector('#drawerPanel button[data-p="copy"]'); const ck=b.querySelector('.ys265-ic-check'); const anims=ck.getAnimations().filter(a => a.effect && a.effect.getKeyframes().length === 3); const a=anims[0]; return {cls:b.className, state:b.dataset.ys265CopyState, aria:b.getAttribute('aria-label'), w:b.getBoundingClientRect().width, timing:a?{dur:a.effect.getTiming().duration, easing:a.effect.getTiming().easing, kf:a.effect.getKeyframes().map(k=>({o:(k.offset ?? k.computedOffset), tf:k.transform, op:k.opacity}))}:null}; }""")
                e80.ok('is-copied' in d['cls'] and d['state'] == 'copied', 'button enters copied state')
                e80.ok('已复制' in (d['aria'] or ''), 'aria-label announces copied: ' + str(d['aria']))
                e80.ok(abs(d['w'] - before['w']) <= 0.6, f"button width stable while copied ({before['w']} -> {d['w']})")
                e80.ok(d['timing'] is not None, 'copy check pulse WAAPI created')
                if d['timing']:
                    e80.eq(d['timing']['dur'], 280, 'copy pulse 280ms')
                    e80.ok('cubic-bezier(0.2, 0.8, 0.2, 1)' in d['timing']['easing'], 'copy pulse easing: ' + d['timing']['easing'])
                    tfs = [k['tf'] for k in d['timing']['kf']]
                    e80.ok(tfs[0] == 'scale(0.78) rotate(-10deg)' and tfs[1] == 'scale(1.1) rotate(2deg)' and tfs[2] == 'scale(1) rotate(0deg)', 'official pulse keyframes: ' + str(tfs))
                    e80.ok(abs(float(d['timing']['kf'][1]['o']) - 0.62) < 0.001, 'pulse offset .62')
                page.wait_for_timeout(380)
                fin = page.evaluate("""() => { const b=document.querySelector('#drawerPanel button[data-p="copy"]'); const ck=b.querySelector('.ys265-ic-check'); const cp=b.querySelector('.ys265-ic-copy'); return {ck_op:getComputedStyle(ck).opacity, cp_op:getComputedStyle(cp).opacity, dash:getComputedStyle(ck.querySelector('path')).strokeDashoffset, bg:getComputedStyle(b).backgroundColor, w:b.getBoundingClientRect().width}; }""")
                e80.ok(float(fin['ck_op']) > 0.95 and float(fin['cp_op']) < 0.05, f"copy icon swapped to check ({fin})")
                e80.eq(fin['dash'].replace('px', ''), '0', 'check stroke drawn (dashoffset 0)')
                e80.ok(abs(fin['w'] - before['w']) <= 0.6, 'button width stable after morph')
                # 连续点击重置停留计时且只恢复一次
                btn.click()
                page.wait_for_timeout(820)
                mid = page.evaluate("() => { const b=document.querySelector('#drawerPanel button[data-p=\"copy\"]'); return {cls:b.className, state:b.dataset.ys265CopyState}; }")
                e80.ok('is-copied' in mid['cls'], f"repeat click resets 1200ms hold timer ({mid})")
                page.wait_for_timeout(500)
                end = page.evaluate("() => { const b=document.querySelector('#drawerPanel button[data-p=\"copy\"]'); return {cls:b.className, state:b.dataset.ys265CopyState, aria:b.getAttribute('aria-label')}; }")
                e80.ok('is-copied' not in end['cls'] and end['state'] == 'idle', f"copy state restores after hold ({end})")
                e80.eq(end['aria'], None, 'original aria-label restored (absent)')
                page.wait_for_timeout(340)
                back = page.evaluate("() => { const b=document.querySelector('#drawerPanel button[data-p=\"copy\"]'); return {ck_op:getComputedStyle(b.querySelector('.ys265-ic-check')).opacity, cp_op:getComputedStyle(b.querySelector('.ys265-ic-copy')).opacity, w:b.getBoundingClientRect().width}; }")
                e80.ok(float(back['ck_op']) < 0.05 and float(back['cp_op']) > 0.95, f"icon returns to copy after hold ({back})")
                e80.ok(abs(back['w'] - before['w']) <= 0.6, 'width stable after restore')
                # 失败路径：立即恢复原图标，不进入成功态
                fail = page.evaluate("""() => {
                    const b=document.querySelector('#drawerPanel button[data-p="copy"]');
                    window.__YS265.copy.confirm(b, true);
                    const copied = b.classList.contains('is-copied');
                    window.__YS265.copy.confirm(b, false);
                    const immediate = {cls:b.className, copied:b.classList.contains('is-copied'), aria:b.getAttribute('aria-label'), instant:b.classList.contains('ys265-copy-instant')};
                    return {copied, immediate};
                }""")
                e80.ok(fail['copied'], 'direct confirm enters copied state')
                e80.ok(not fail['immediate']['copied'] and fail['immediate']['instant'], f"failure instantly restores original icon ({fail['immediate']})")
                e80.eq(fail['immediate']['aria'], None, 'failure clears copied aria-label')
                page.wait_for_timeout(80)
                after_fail = page.evaluate("() => { const b=document.querySelector('#drawerPanel button[data-p=\"copy\"]'); return {cls:b.className, ck_op:getComputedStyle(b.querySelector('.ys265-ic-check')).opacity, cp_op:getComputedStyle(b.querySelector('.ys265-ic-copy')).opacity, anim: b.querySelector('.ys265-ic-check').getAnimations().length}; }")
                e80.ok('ys265-copy-instant' not in after_fail['cls'] and float(after_fail['ck_op']) < 0.05 and float(after_fail['cp_op']) > 0.95, f"failure leaves original icon ({after_fail})")
                e80.eq(after_fail['anim'], 0, 'failure leaves no pulse animation')
            check('复制成功变形：分享复制图标 280ms 变对勾并脉冲、停留 1200ms 恢复、连续点击重计时、宽度稳定、失败立即还原', t_copy_desktop)

            def t_burst_desktop():
                page.evaluate("() => { try{ closeDetail(false); }catch(_){} }")
                page.evaluate("(fid) => { const it=byId(fid); if(it){ it.star=false; render(); } }", fid)
                page.wait_for_timeout(160)
                e80.eq(page.locator('.ys265-particle').count(), 0, 'initial render has no particles')
                select_fid(page)
                page.locator('#selectionBar [data-act="star"]').click()
                page.wait_for_timeout(55)
                d = page.evaluate("""() => {
                    const layer=document.getElementById('ys265-burst-layer');
                    const parts=layer?[...layer.querySelectorAll('.ys265-particle')]:[];
                    const svg=document.querySelector('#selectionBar [data-act="star"] svg');
                    const ba=svg?svg.getAnimations().find(a => a.effect && a.effect.getKeyframes().length===5):null;
                    const p0=parts[0], core0=p0&&p0.querySelector('.ys265-particle-core');
                    const travel=p0?p0.getAnimations()[0]:null;
                    const scale=core0?core0.getAnimations()[0]:null;
                    const box=layer&&layer.querySelector('.ys265-burst');
                    const fade=box?box.getAnimations()[0]:null;
                    return {n:parts.length, layer:!!layer, layerAria:layer&&layer.getAttribute('aria-hidden'), layerPe:layer&&getComputedStyle(layer).pointerEvents,
                        layerPos:layer&&getComputedStyle(layer).position, partPe:p0&&getComputedStyle(p0).pointerEvents,
                        colors:parts.slice(0,4).map(p=>getComputedStyle(p.querySelector('.ys265-particle-core')).backgroundColor),
                        sizes:parts.slice(0,4).map(p=>parseFloat(p.querySelector('.ys265-particle-core').style.width)),
                        travel:travel?{dur:travel.effect.getTiming().duration, easing:travel.effect.getTiming().easing, kf:travel.effect.getKeyframes().map(k=>k.transform)}:null,
                        scale:scale?{kf:scale.effect.getKeyframes().map(k=>({o:k.offset, tf:k.transform}))}:null,
                        fade:fade?{dur:fade.effect.getTiming().duration, kf:fade.effect.getKeyframes().map(k=>({o:(k.offset ?? k.computedOffset), op:k.opacity}))}:null,
                        bounce:ba?{dur:ba.effect.getTiming().duration, kf:ba.effect.getKeyframes().map(k=>({o:(k.offset ?? k.computedOffset), tf:k.transform}))}:null,
                        spec: window.__YS265.like.last()
                    };
                }""")
                e80.ok(d['layer'] and d['n'] == 16, f"16 particles on favorite-on ({d.get('n')})")
                e80.eq(d['layerAria'], 'true', 'burst layer aria-hidden')
                e80.eq(d['layerPe'], 'none', 'burst layer pointer-events none')
                e80.eq(d['layerPos'], 'fixed', 'burst layer fixed overlay')
                e80.eq(d['partPe'], 'none', 'particle pointer-events none')
                e80.eq(len(d['colors']), 4, 'particle colors present')
                e80.eq(d['sizes'], [8, 5, 8, 5], 'particle sizes alternate 8/5')
                tr = d['travel'] or {}
                e80.eq(tr.get('dur'), 640, 'particle travel 640ms')
                e80.ok('cubic-bezier(0.18, 0.75, 0.3, 1)' in str(tr.get('easing')), 'particle travel easing: ' + str(tr.get('easing')))
                e80.ok(tr.get('kf') and tr['kf'][0] == 'translate(0px, 0px)' and tr['kf'][-1] == 'translate(0px, -92px)', 'first particle flies straight up 92px: ' + str(tr.get('kf')))
                sc = d['scale'] or {}
                e80.ok(sc.get('kf') and sc['kf'][0]['tf'] == 'scale(0)' and sc['kf'][1]['tf'] == 'scale(1)' and abs(float(sc['kf'][1]['o']) - 0.24) < 0.001 and sc['kf'][2]['tf'] == 'scale(0)', 'particle scale 0 -> 1 @.24 -> 0: ' + str(sc.get('kf')))
                fd = d['fade'] or {}
                e80.eq(fd.get('dur'), 640, 'burst fade 640ms')
                e80.ok(fd.get('kf') and abs(float(fd['kf'][1]['o']) - 0.68) < 0.001 and float(fd['kf'][-1]['op']) == 0, 'burst fades last 32%: ' + str(fd.get('kf')))
                bn = d['bounce'] or {}
                e80.eq(bn.get('dur'), 640, 'star bounce 640ms')
                tfs = [k['tf'] for k in bn.get('kf', [])]
                e80.eq(tfs, ['scale(1)', 'scale(0.82)', 'scale(1.35)', 'scale(0.96)', 'scale(1)'], 'official bounce peak 1.35x keyframes')
                offs = [round(float(k['o']), 3) for k in bn.get('kf', [])]
                e80.eq(offs, [0, 0.12, 0.36, 0.7, 1], 'official bounce offsets 0/.12/.36/.70/1')
                pts = page.evaluate("() => [0,1,2,3].map(i => window.__YS265.like.point(i, 16, 92))")
                e80.ok(abs(pts[0]['x']) < 1e-6 and abs(pts[0]['y'] + 92) < 1e-6, 'even index 0 at top radius 92')
                e80.ok(abs(math.hypot(pts[1]['x'], pts[1]['y']) - 92 * 0.76) < 1e-6, 'odd index uses 0.76 * radius')
                e80.ok(abs(math.hypot(pts[2]['x'], pts[2]['y']) - 92) < 1e-6, 'even index uses radius')
                e80.eq(page.evaluate("(fid) => byId(fid).star", fid), True, 'favorite state updated on')
                page.wait_for_timeout(720)
                e80.eq(page.locator('.ys265-particle').count(), 0, 'all particles removed after 640ms')
                e80.eq(page.evaluate("() => document.querySelector('#selectionBar [data-act=\"star\"] svg').getAnimations().filter(a => a.playState === 'running').length"), 0, 'bounce animation finished')
                # 取消收藏：不播放爆发，并立即清除正在播放的粒子
                page.wait_for_function("(fid) => byId(fid).star === true", arg=fid, timeout=4000)
                page.wait_for_timeout(60)
                select_fid(page)
                page.locator('#selectionBar [data-act="star"]').click()
                page.wait_for_function("(fid) => byId(fid).star === false", arg=fid, timeout=4000)
                page.wait_for_timeout(60)
                e80.eq(page.locator('.ys265-particle').count(), 0, 'no particles on un-favorite')
                select_fid(page)
                page.locator('#selectionBar [data-act="star"]').click()
                page.wait_for_function("(fid) => byId(fid).star === true", arg=fid, timeout=4000)
                page.wait_for_timeout(55)
                e80.eq(page.locator('.ys265-particle').count(), 16, 're-favorite bursts again')
                page.wait_for_timeout(50)
                select_fid(page)
                page.locator('#selectionBar [data-act="star"]').click()
                e80.eq(page.locator('.ys265-particle').count(), 0, 'un-favorite immediately clears in-flight particles')
                page.wait_for_function("(fid) => byId(fid).star === false", arg=fid, timeout=4000)
                e80.eq(page.evaluate("(fid) => byId(fid).star", fid), False, 'final favorite state off')
            check('收藏星标粒子爆发：点亮收藏 16 颗按 92/0.76r 扩散并 1.35× 弹跳、最后 32% 淡出、640ms 清理、取消不播且立即清除', t_burst_desktop)

            check('桌面全程零 pageerror / console error', lambda: e80.eq([e for e in errors if e.startswith('desktop')], [], 'desktop errors: ' + '; '.join(errors[:4])))
            ctx.close()

            # ── 3. 减弱动效 ────────────────────────────────────────────
            def t_reduced():
                ctx2 = new_ctx(browser, reduced=True); pg = ctx2.new_page(); wire(pg, 'reduced')
                pg.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(pg)
                td = pg.evaluate("() => getComputedStyle(document.querySelector('#menuBtn .ys265-menu-line')).transitionDuration")
                e80.ok(all(x.strip() == '0s' for x in td.split(',')), 'reduced icon-morph transition none: ' + td)
                pg.locator('.chip[data-filter="doc"]').click(); pg.wait_for_timeout(40)
                e80.eq(pg.locator('.ys265-ripple').count(), 0, 'reduced click-ripple creates no span')
                e80.eq(pg.evaluate("() => state.filter"), 'doc', 'reduced filter still updates')
                open_share(pg)
                btn = pg.locator('#drawerPanel button[data-p="copy"]').first
                link = pg.locator('#shareLink').input_value()
                btn.click()
                pg.wait_for_selector('#drawerPanel button[data-p="copy"].is-copied', timeout=3000)
                pg.wait_for_function("(link) => navigator.clipboard.readText().then(v => v === link)", arg=link, timeout=5000)
                cs = pg.evaluate("""() => { const b=document.querySelector('#drawerPanel button[data-p="copy"]'); const ck=b.querySelector('.ys265-ic-check'); return {anims:ck.getAnimations().length, ck_op:getComputedStyle(ck).opacity, cp_op:getComputedStyle(b.querySelector('.ys265-ic-copy')).opacity, trans:getComputedStyle(ck).transitionDuration}; }""")
                e80.eq(cs['anims'], 0, 'reduced copy skips pulse WAAPI')
                e80.ok(all(x.strip() == '0s' for x in cs['trans'].split(',')), 'reduced copy transitions none: ' + cs['trans'])
                e80.ok(float(cs['ck_op']) > 0.95 and float(cs['cp_op']) < 0.05, f"reduced copy shows check immediately ({cs})")
                pg.wait_for_timeout(1320)
                rs = pg.evaluate("() => { const b=document.querySelector('#drawerPanel button[data-p=\"copy\"]'); return {copied:b.classList.contains('is-copied'), ck_op:getComputedStyle(b.querySelector('.ys265-ic-check')).opacity, aria:b.getAttribute('aria-label')}; }")
                e80.ok(not rs['copied'] and float(rs['ck_op']) < 0.05 and rs['aria'] is None, f"reduced copy still holds 1200ms then restores instantly ({rs})")
                pg.evaluate("(fid) => { try{ closeDetail(false); }catch(_){} const it=byId(fid); if(it){ it.star=false; render(); } }", fid)
                pg.wait_for_timeout(80)
                select_fid(pg)
                pg.locator('#selectionBar [data-act="star"]').click()
                pg.wait_for_function("(fid) => byId(fid).star === true", arg=fid, timeout=4000); pg.wait_for_timeout(80)
                br = pg.evaluate("""() => { const svg=document.querySelector('#selectionBar [data-act="star"] svg'); return {n:document.querySelectorAll('.ys265-particle').length, anims:svg?svg.getAnimations().length:0}; }""")
                e80.eq(br['n'], 0, 'reduced star burst creates no particles')
                e80.eq(br['anims'], 0, 'reduced star bounce creates no WAAPI animation')
                e80.eq(pg.evaluate("(fid) => byId(fid).star", fid), True, 'reduced favorite state still updates')
                ctx2.close()
            check('减弱动效：菜单图标无过渡、水波纹不创建、复制直接显示对勾且仍停留 1200ms、收藏不播粒子与弹跳', t_reduced)

            # ── 4. 手机端（菜单图标形态 + 触屏水波纹 + 复制 + 收藏） ──
            def t_mobile():
                ctx3 = new_ctx(browser, 390, 844, mobile=True); pg = ctx3.new_page(); wire(pg, 'mobile')
                pg.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(pg)
                menu = pg.locator('#menuBtn')
                e80.ok(menu.is_visible(), 'menuBtn visible on mobile')
                box0 = menu.bounding_box()
                e80.eq(pg.locator('#menuBtn .ys265-menu-line').count(), 3, 'three menu lines on mobile')
                line_css = pg.evaluate("""() => { const l=document.querySelector('#menuBtn .ys265-menu-line'); const cs=getComputedStyle(l); return {dur:cs.transitionDuration, ease:cs.transitionTimingFunction, origin:cs.transformOrigin, box:cs.transformBox}; }""")
                e80.ok('0.32s' in line_css['dur'], 'menu line transition 320ms: ' + line_css['dur'])
                e80.ok('cubic-bezier(0.25, 1.48, 0.45, 1)' in line_css['ease'], 'menu line spring easing: ' + line_css['ease'])
                menu.click(); pg.wait_for_timeout(400)
                d = pg.evaluate("""() => {
                    const lines=[...document.querySelectorAll('#menuBtn .ys265-menu-line')];
                    const m=l=>getComputedStyle(l).transform; const o=l=>getComputedStyle(l).opacity;
                    const b=document.getElementById('menuBtn').getBoundingClientRect();
                    const top=getComputedStyle(lines[0]);
                    return {open:document.body.classList.contains('nav-open'), aria:document.getElementById('menuBtn').getAttribute('aria-expanded'),
                            top:m(lines[0]), mid:o(lines[1]), bot:m(lines[2]), w:b.width, h:b.height,
                            stroke:top.stroke, color:getComputedStyle(document.documentElement).getPropertyValue('--seal-text').trim()};
                }""")
                e80.eq(d['open'], True, 'body.nav-open set')
                e80.eq(d['aria'], 'true', 'aria-expanded true')
                e80.ok(d['top'].startswith('matrix(0.707107, -0.707107') and ', 5)' in d['top'], 'top line rotates -45 and translates +5px: ' + d['top'])
                e80.ok(d['bot'].startswith('matrix(0.707107, 0.707107') and ', -5)' in d['bot'], 'bottom line rotates +45 and translates -5px: ' + d['bot'])
                e80.eq(d['mid'], '0', 'middle line hidden')
                e80.ok(abs(d['w'] - box0['width']) < 0.6 and abs(d['h'] - box0['height']) < 0.6, f"menu button size unchanged ({box0} -> {d['w']}x{d['h']})")
                pg.evaluate("() => { document.body.classList.remove('nav-open'); document.getElementById('menuBtn').setAttribute('aria-expanded','false'); }")
                pg.wait_for_timeout(400)
                c = pg.evaluate("""() => { const lines=[...document.querySelectorAll('#menuBtn .ys265-menu-line')]; return {top:getComputedStyle(lines[0]).transform, mid:getComputedStyle(lines[1]).opacity, bot:getComputedStyle(lines[2]).transform, open:document.body.classList.contains('nav-open')}; }""")
                e80.ok(c['top'] in ('none', 'matrix(1, 0, 0, 1, 0, 0)') and c['bot'] in ('none', 'matrix(1, 0, 0, 1, 0, 0)') and c['mid'] == '1', f"menu lines restore after close ({c})")
                # 触屏水波纹
                chip = pg.locator('.chip[data-filter="doc"]')
                chip.tap(); pg.wait_for_timeout(25)
                r = pg.evaluate("""() => { const b=document.querySelector('.chip[data-filter="doc"]'); const s=b.querySelector(':scope > .ys265-ripple'); return {has:!!s, anim:s?s.getAnimations().length:0, over:document.documentElement.scrollWidth-document.documentElement.clientWidth}; }""")
                e80.ok(r['has'] and r['anim'] >= 1, 'mobile tap creates ripple animation')
                e80.ok(abs(r['over']) <= 2, f"mobile ripple no horizontal overflow ({r['over']})")
                pg.wait_for_timeout(360)
                # 手机端分享复制
                open_share(pg)
                btn = pg.locator('#drawerPanel button[data-p="copy"]').first
                link = pg.locator('#shareLink').input_value()
                w0 = btn.bounding_box()['width']
                btn.click()
                pg.wait_for_selector('#drawerPanel button[data-p="copy"].is-copied', timeout=3000)
                pg.wait_for_function("(link) => navigator.clipboard.readText().then(v => v === link)", arg=link, timeout=5000)
                w1 = btn.bounding_box()['width']
                e80.ok(abs(w1 - w0) <= 0.6, f"mobile copy button width stable ({w0} -> {w1})")
                pg.wait_for_timeout(340)
                m = pg.evaluate("() => { const b=document.querySelector('#drawerPanel button[data-p=\"copy\"]'); const ck=b.querySelector('.ys265-ic-check'); return {ck:getComputedStyle(ck).opacity, copy:getComputedStyle(b.querySelector('.ys265-ic-copy')).opacity, over:document.documentElement.scrollWidth-document.documentElement.clientWidth}; }")
                e80.ok(float(m['ck']) > 0.95 and float(m['copy']) < 0.05, f"mobile copy morph completes ({m})")
                e80.ok(abs(m['over']) <= 2, f"mobile copy no horizontal overflow ({m['over']})")
                pg.evaluate("() => { const b=document.querySelector('#drawerPanel button[data-p=\"copy\"]'); window.__YS265.copy.confirm(b, false); try{ closeDetail(false); }catch(_){} }")
                pg.wait_for_timeout(140)
                # 手机端收藏粒子
                pg.evaluate("(fid) => { const it=byId(fid); if(it){ it.star=false; render(); } }", fid)
                pg.wait_for_timeout(80)
                select_fid(pg)
                pg.locator('#selectionBar [data-act="star"]').tap(); pg.wait_for_timeout(55)
                mb = pg.evaluate("""() => { const layer=document.getElementById('ys265-burst-layer'); const s=document.querySelector('#selectionBar [data-act=\"star\"] svg'); return {n:document.querySelectorAll('.ys265-particle').length, over:document.documentElement.scrollWidth-document.documentElement.clientWidth, bounce:s?s.getAnimations().length:0}; }""")
                e80.eq(mb['n'], 16, 'mobile favorite tap bursts 16 particles')
                e80.ok(mb['bounce'] >= 1, 'mobile star bounce runs')
                e80.ok(abs(mb['over']) <= 2, f"mobile burst overlay no horizontal overflow ({mb['over']})")
                pg.wait_for_timeout(720)
                e80.eq(pg.locator('.ys265-particle').count(), 0, 'mobile particles cleaned after 640ms')
                ctx3.close()
            check('手机端：菜单三横线 320ms spring 变关闭 X 且按钮尺寸不变、关闭还原；触屏波纹/复制/收藏粒子正常且无横向溢出', t_mobile)

            check('手机端零 pageerror / console error', lambda: e80.eq([e for e in errors if e.startswith('mobile')], [], 'mobile errors: ' + '; '.join(errors[:4])))
            browser.close()
    finally:
        srv.stop()

    passed = sum(1 for _, ok, _ in e80.results if ok)
    print(f"\nE165 结果：{passed}/{len(e80.results)} 组通过")
    if passed != len(e80.results):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
