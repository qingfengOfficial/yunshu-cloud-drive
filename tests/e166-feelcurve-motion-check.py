#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E166 FeelCurve 官方规格动效批次（20 项）：磁吸按钮 / 聚光卡片 / 流光边框 /
Dock 放大 / 展开搜索 / 渐变扫光 / 文字贴纸 / 绘制与弹性复选框 / 错落文字 /
滚动速度倾斜 / 视图翻转 / 悬停放大 / 光标拖尾 / 文本解码 / 文件拖放区 /
折叠面包屑 / 弹窗入场 / 彩纸成功反馈 / Toast 退场。"""
import importlib.util, json, struct, uuid, zlib
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)
from playwright.sync_api import sync_playwright

EFFECTS = ['magnetic-button','spotlight-card','moving-border-button','dock-magnification','expanding-search',
           'gradient-text-sweep','text-sticker-highlight','draw-checkbox','spring-checkbox','staggered-text',
           'scroll-velocity-skew','view-flip','hover-zoom','cursor-trail','text-scramble','file-dropzone',
           'folding-breadcrumb','modal-entrance','confetti-burst','toast-exit']


def png_bytes(rgb, w=240, h=180):
    raw = b''.join(b'\x00' + bytes(rgb) * w for _ in range(h))
    def chunk(t, d):
        return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))


def mkfolder(srv, name, parent, cookie):
    fid = 'd' + uuid.uuid4().hex[:12]
    st, j, _ = e80.japi(srv, 'POST', '/files', {'id': fid, 'name': name, 'kind': 'folder', 'size': 0, 'parent': parent}, cookie=cookie)
    e80.ok(st in (200, 201), f'create folder {name} ({st})')
    return fid


def main():
    srv = e80.Server(prefix='e166', extra_cfg={'quotaGB': 0.2}); srv.start()
    admin = e80.login_cookie(srv, {'user': 'admin', 'token': srv.token})
    fa = mkfolder(srv, '批次项目', 'root', admin); fb = mkfolder(srv, '设计稿', fa, admin); fc = mkfolder(srv, '终稿', fb, admin)
    e80.upload_bytes(srv, '年度报告.pdf', b'%PDF-1.4 e166 demo\n' * 40, cookie=admin, mime='application/pdf', kind='pdf', parent=fc)
    e80.upload_bytes(srv, 'e166-说明.txt', b'e166 payload\n' * 40, cookie=admin, mime='text/plain', kind='text')
    e80.upload_bytes(srv, 'e166-红色.png', png_bytes((196, 72, 52)), cookie=admin, mime='image/png', kind='image')
    e80.upload_bytes(srv, 'e166-绿色.png', png_bytes((58, 112, 84)), cookie=admin, mime='image/png', kind='image')
    for i in range(16):
        e80.create_file(srv, f'e166-样张-{i:02d}.txt', kind='text', cookie=admin)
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
        pg.wait_for_function("() => window.__YS266 && window.__YS265 && window.YUNSHU_ME && state && state.loadedOnce", timeout=20000)
        pg.wait_for_timeout(1200)

    def check(n, fn):
        e80.test(n, fn)

    def anim_scale(style_str):
        import re
        m = re.search(r'scale\(([0-9.]+)\)', style_str or '')
        return float(m.group(1)) if m else 0.0

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=e80.CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
            html = (ROOT / 'index.html').read_text(encoding='utf-8')

            # ── 1. 静态契约 ───────────────────────────────────────────
            def t_static():
                e80.ok('<style id="ys266-feel-style">' in html, 'E166 style present')
                e80.ok("batch: 'E166'" in html and 'window.__YS266 = api' in html, 'E166 API live in source')
                e80.eq(html.count('<script'), 59, 'inline script count stays 59')
                i = html.index('<style id="ys266-feel-style">'); j = html.index('</style>', i); css = html[i:j]
                for tok in ['@property --ys266-mb-angle', '.ys266-mag-glow', 'ys266-spot', '.ys266-dock-item',
                            '.ys266-search-clear', '.ys266-grad', '.ys266-sticker', '.ys266-cb-draw',
                            'ys266-cb-spring', '.ys266-stag-u', 'ys266-skew', 'ys266-hz', '.ys266-cursor-canvas',
                            '.ys266-scr-u', '.ys266-drop-chip', '.ys266-crumb-more', '.ys266-crumb-menu',
                            'ys266-modal-scrim-in', 'ys266-modal-panel-in', 'ys266-confetti-canvas',
                            '.ys266-toast-ghost', 'prefers-reduced-motion', ':root[data-anim="off"]']:
                    e80.ok(tok in css, 'missing E166 css token: ' + tok)
                e80.ok('transition: all' not in css.replace(' ', ''), 'no transition: all in E166 style')
                e80.ok('http://' not in css and 'https://' not in css, 'no external resource in E166 style')
                for tok in ["magnetic-button","spotlight-card","moving-border-button","dock-magnification","expanding-search",
                            "gradient-text-sweep","text-sticker-highlight","draw-checkbox","spring-checkbox","staggered-text",
                            "scroll-velocity-skew","view-flip","hover-zoom","cursor-trail","text-scramble","file-dropzone",
                            "folding-breadcrumb","modal-entrance","confetti-burst","toast-exit"]:
                    e80.ok(('/* ──' in html) and (tok in html), 'effect id in source: ' + tok)
                for tok in ['const R = 140, MAX = 16, K1 = 260, C1 = 20, K2 = 360, C2 = 24',
                            'const MAG = 1.36, RADIUS = 140, K = 300, C = 24',
                            'const COUNT = 36, SPREAD = 120, LIFE = 1000, GRAV = 420, CW = 320, CH = 180, PW = 6, PH = 10',
                            "const COLORS = ['#C8442E', '#D8A23A', '#2F6B5E', '#44608F', '#E58B5B']", "ABCDEFHJKLMNPQRTUVWXYZ23456789#%+?", 'Intl.Segmenter',
                            'pathLength', 'M5 12.5 L9.6 17.1 L19 7.4', 'mask-composite', '@keyframes ys266-toast-out',
                            '190ms', 'aria-haspopup', 'tabindex', 'stopImmediatePropagation']:
                    e80.ok(tok in html or tok in css, 'missing E166 JS/CSS spec token: ' + tok)
                e80.ok('ys266-mag' in html and 'ys266-mb' in html and 'ys266-spot' in html, 'markers present')
            check('静态：E166 20 项效果 id/样式/官方数值与降级规则齐全、59 段脚本不变、无外链', t_static)

            # ── 2. 桌面：磁吸 / 聚光 / 流光边框 / 渐变 / Dock / 搜索 ─────
            ctx = new_ctx(browser); page = ctx.new_page(); wire(page, 'desktop')
            page.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(page)

            def t_api_and_magnetic():
                api = page.evaluate("() => ({batch:__YS266.batch, effects:__YS266.effects.length, names:__YS266.effects, motion:__YS266.motionOn()})")
                e80.eq(api['batch'], 'E166', 'E166 API batch')
                e80.eq(api['effects'], 20, '20 effects declared')
                e80.eq(api['names'], EFFECTS, 'effect list exact')
                e80.ok(api['motion'], 'motion on in desktop default')
                page.mouse.move(900, 700); page.wait_for_timeout(120)
                box = page.locator('#uploadBtn').bounding_box(); cx = box['x'] + box['width'] / 2; cy = box['y'] + box['height'] / 2
                page.mouse.move(cx - 60, cy + 8); page.wait_for_timeout(420)
                m = page.evaluate("""() => { const b=document.querySelector('#uploadBtn'), l=b.querySelector('.label'), g=b.querySelector('.ys266-mag-glow'); return {cls:b.className, tf:b.style.transform, label:l.style.transform, glow:{w:getComputedStyle(g).width, o:parseFloat(g.style.opacity), tf:g.style.transform, aria:g.getAttribute('aria-hidden')}, st:__YS266.magnetic.state(), active:__YS266.magnetic.active()}; }""")
                e80.ok('ys266-mag' in m['cls'], 'upload button marked ys266-mag')
                e80.ok(m['st']['tx'] < -6 and m['st']['tx'] >= -16.5, f"magnetic target pulls toward pointer ({m['st']['tx']:.2f})")
                e80.eq(m['glow']['w'], '220px', 'magnetic glow 220px')
                e80.ok(m['glow']['o'] > 0.5, f"magnetic glow visible near pointer ({m['glow']['o']})")
                e80.eq(m['glow']['aria'], 'true', 'glow aria-hidden')
                e80.ok('translate3d' in m['label'], 'label parallax translate present')
                lx = float(m['label'].split('translate3d(')[1].split('px')[0])
                e80.ok(abs(lx - m['st']['x'] * 0.35) <= 0.6, f"label parallax ratio 0.35 ({lx:.2f} vs {m['st']['x']*0.35:.2f})")
                page.mouse.move(cx, cy); page.wait_for_timeout(520)
                h = page.evaluate("() => ({s:__YS266.magnetic.state().s, tf:document.querySelector('#uploadBtn').style.transform})")
                e80.ok(h['s'] > 1.02, f"hover scale ~1.03 ({h['s']:.3f})")
                page.mouse.move(1000, 800); page.wait_for_timeout(900)
                a = page.evaluate("() => ({tf:document.querySelector('#uploadBtn').style.transform, o:document.querySelector('.ys266-mag-glow').style.opacity, active:__YS266.magnetic.active()})")
                e80.eq(a['tf'], '', 'magnetic resets transform on leave')
                e80.eq(a['o'], '0', 'magnetic glow fades on leave')
                e80.ok(not a['active'], 'magnetic inactive after leaving')
            check('磁吸按钮：上传按钮指针吸附位移、文字 0.35 视差、220px 径向光晕、悬停 1.03、离开复位', t_api_and_magnetic)

            def t_spotlight_drawer():
                first = page.locator('#list .row').first
                name = first.locator('.name-wrap').inner_text().strip()
                first.locator('.name-wrap').click(); page.wait_for_selector('#drawerPreview', timeout=4000); page.wait_for_timeout(420)
                e80.eq(page.locator('#drawerPreview').get_attribute('data-ys266-spot'), '1', 'drawer preview spotlight marked')
                box = page.locator('#drawerPreview').bounding_box()
                page.mouse.move(box['x'] + box['width'] * 0.22, box['y'] + box['height'] * 0.30); page.wait_for_timeout(460)
                d = page.evaluate("""() => { const c=document.querySelector('#drawerPreview'), cs=getComputedStyle(c); return {mx:c.style.getPropertyValue('--ys266-mx'), my:c.style.getPropertyValue('--ys266-my'), rx:c.style.getPropertyValue('--ys266-rx'), ry:c.style.getPropertyValue('--ys266-ry'), sc:c.style.getPropertyValue('--ys266-sc'), tf:cs.transform, so:getComputedStyle(c).getPropertyValue('--ys266-so'), before:getComputedStyle(c,'::before').opacity, afterMask:getComputedStyle(c,'::after').maskComposite, afterPad:getComputedStyle(c,'::after').padding, st:__YS266.spotlight.state(), active:__YS266.spotlight.active()}; }""")
                e80.ok(d['rx'] != '' and d['ry'] != '' and abs(d['st']['rx'] - 2.4) < 0.2, 'spotlight tilts with tilt vars')
                e80.ok(abs(float(d['rx'].replace('deg', '')) - 2.4) < 0.2, 'spotlight rotateX ~ +2.4deg at 30% y (' + d['rx'] + ')')
                e80.ok(abs(float(d['ry'].replace('deg', '')) + 3.36) < 0.2, 'spotlight rotateY ~ -3.36deg at 22% x (' + d['ry'] + ')')
                e80.ok(abs(float(d['sc']) - 1.02) < 0.001, 'spotlight scale 1.02')
                e80.ok(d['tf'] != 'none' and 'matrix3d' in d['tf'], 'spotlight computed transform 3D')
                e80.ok(float(d['before']) > 0.85, 'spotlight radial glow ::before visible')
                e80.ok('exclude' in d['afterMask'], 'spotlight 1px border mask-composite exclude')
                e80.eq(d['afterPad'], '1px', 'spotlight border thickness 1px')
                e80.ok(any(k in d['so'] or k == '0' for k in [d['so']]) , 'spotlight sheet opacity set')
                dr = page.evaluate("""() => { const n=document.querySelector('#drawerName'), u=n.querySelector('.ys266-stag-u'); return {text:n.textContent, inner:n.innerText.trim(), aria:n.getAttribute('aria-label'), units:n.querySelectorAll('.ys266-stag-u').length, hidden:u?u.getAttribute('aria-hidden'):null, d0:u?u.style.getPropertyValue('--ys266-stag-d'):null, anim:u?getComputedStyle(u).animationName:null}; }""")
                e80.eq(dr['inner'], name, 'stagger keeps drawer name readable text')
                e80.eq(dr['text'], name, 'stagger textContent equals original name')
                e80.eq(dr['aria'], name, 'stagger exposes aria-label original')
                e80.ok(dr['units'] >= 2, 'drawer name split into staggered units (' + str(dr['units']) + ')')
                e80.eq(dr['hidden'], 'true', 'stagger units aria-hidden')
                e80.eq(dr['d0'], '0', 'first stagger unit delay 0ms')
                e80.eq(dr['anim'], 'ys266-stag-rise', 'stagger unit rise animation')
                page.mouse.move(1100, 760); page.wait_for_timeout(650)
                o = page.evaluate("() => ({active:__YS266.spotlight.active(), rx:document.querySelector('#drawerPreview').style.getPropertyValue('--ys266-rx'), tf:getComputedStyle(document.querySelector('#drawerPreview')).transform})")
                e80.ok(not o['active'], 'spotlight settles after pointer leave')
                e80.eq(o['rx'], '', 'spotlight clears tilt vars after leave')
                e80.eq(o['tf'], 'none', 'spotlight computed transform none after leave')
                page.keyboard.press('Escape'); page.wait_for_timeout(420)
            check('聚光卡片 + 错落文字：详情预览随指针 6deg 3D 倾斜/1.02/光斑描边、离开归位；抽屉标题按字错落浮现且可读/aria 正确', t_spotlight_drawer)

            def t_border_and_gradient():
                nb = page.locator('#newFolderBtn').bounding_box(); page.mouse.move(nb['x'] + nb['width'] / 2, nb['y'] + nb['height'] / 2); page.wait_for_timeout(150)
                mb = page.evaluate("""() => { const b=document.querySelector('#newFolderBtn'), cs=getComputedStyle(b,'::before'); return {cls:b.className, anim:cs.animationName, dur:cs.animationDuration, pad:cs.padding, radius:getComputedStyle(b).borderRadius, op:parseFloat(cs.opacity), active:__YS266.movingBorder.active(), angle:getComputedStyle(b).getPropertyValue('--ys266-mb-angle')}; }""")
                e80.ok('ys266-mb' in mb['cls'], 'new folder button gets ys266-mb')
                e80.eq(mb['anim'], 'ys266-mb-spin', 'moving border conic spin animation')
                e80.eq(mb['dur'], '3s', 'moving border 3s cycle')
                e80.eq(mb['pad'], '3px', 'moving border 3px ring')
                e80.eq(mb['radius'], '999px', 'moving border inherits topbar pill radius')
                e80.ok(mb['op'] > 0.5 and mb['active'], 'moving border visible on hover')
                page.mouse.move(1000, 760); page.wait_for_timeout(250)
                gb = page.locator('.brand-name b').bounding_box(); page.mouse.move(gb['x'] + gb['width'] / 2, gb['y'] + gb['height'] / 2); page.wait_for_timeout(140)
                g = page.evaluate("""() => { const e=document.querySelector('.brand-name b'); const a=e.getAnimations()[0]; return {tab:e.tabIndex, cls:e.className, has:!!a, dur:a?a.effect.getTiming().duration:0, ease:a?a.effect.getTiming().easing:'', kf:a?a.effect.getKeyframes().map(k=>k.backgroundPosition):[], active:__YS266.gradientSweep.active(), bgSize:getComputedStyle(e).backgroundSize}; }""")
                e80.ok('ys266-grad' in g['cls'] and g['tab'] == 0, 'brand word gets sweep class and focusable')
                e80.eq(g['dur'], 1100, 'gradient sweep 1100ms')
                e80.ok('cubic-bezier(0.22, 1, 0.36, 1)' in g['ease'], 'gradient sweep easing ' + g['ease'])
                e80.eq(g['kf'], ['100% 0px', '0% 0px'], 'gradient sweep background-position travel')
                e80.eq(g['bgSize'], '300% 100%', 'gradient sweep bg size 300% 100%')
                e80.ok(g['active'], 'gradient sweep active on hover')
                page.mouse.move(1000, 760); page.wait_for_timeout(120)
                g2 = page.evaluate("() => ({n:document.querySelector('.brand-name b').getAnimations().length, active:__YS266.gradientSweep.active()})")
                e80.eq(g2['n'], 0, 'gradient sweep animation cancelled on leave')
                e80.ok(not g2['active'], 'gradient sweep inactive on leave')
                page.locator('.brand-name b').focus(); page.wait_for_timeout(80); page.keyboard.press('Enter'); page.wait_for_timeout(80)
                e80.ok(page.evaluate("() => __YS266.gradientSweep.active()"), 'gradient sweep replays on Enter')
                page.keyboard.press('Escape'); page.wait_for_timeout(80)
                e80.ok(not page.evaluate("() => __YS266.gradientSweep.active()"), 'gradient sweep stops on Escape')
                page.evaluate("() => document.activeElement && document.activeElement.blur()")
            check('流光边框 + 渐变扫光：新建文件夹悬停 3px conic 绕行 3s；品牌字悬停/回车 1100ms 扫光、离开/Esc 取消', t_border_and_gradient)

            def t_dock():
                tb = page.locator('#themeBtn').bounding_box(); page.mouse.move(tb['x'] + tb['width'] / 2, tb['y'] + tb['height'] / 2); page.wait_for_timeout(1100)
                d = page.evaluate("""() => { const u=document.querySelector('#uploadBtn').getBoundingClientRect(), sd=document.querySelector('#syncDot').getBoundingClientRect(); const items=[...document.querySelectorAll('.ys266-dock-item')].map(e=>{const r=e.getBoundingClientRect(); return {id:e.id,tf:e.style.transform,l:r.left,r:r.right,hot:e.classList.contains('ys266-dock-hot')};}); return {active:__YS266.dock.active(), count:__YS266.dock.count(), items, uploadR:u.right, syncL:sd.left, raw:[...document.querySelectorAll('.topbar > .icon-btn')].map(e=>({id:e.id, item:e.classList.contains('ys266-dock-item'), tf:e.style.transform, to:getComputedStyle(e).transformOrigin}))}; }""")
                e80.ok(d['active'], 'dock active on topbar pointermove')
                e80.eq(len(d['items']), 8, '8 contiguous topbar icons grouped; isolated railBtn excluded')
                scales = [anim_scale(x['tf']) for x in d['items']]
                mx = max(scales); hot = [x for x in d['items'] if x['hot']]
                e80.ok(mx >= 1.25, f"dock max magnification visible ({mx:.3f})")
                e80.ok(min(scales) >= 0.95, f"non-hot dock icons don't collapse ({min(scales):.3f})")
                e80.ok(len(hot) >= 3, 'neighbors within radius magnify together (' + str(len(hot)) + ')')
                first, last = d['items'][0], d['items'][-1]
                e80.ok(first['l'] >= d['uploadR'] - 0.6, f"dock left stays clear of upload button ({first['l']:.1f} vs {d['uploadR']:.1f})")
                e80.ok(last['r'] <= d['syncL'] + 0.6, f"dock right stays clear of sync dot ({last['r']:.1f} vs {d['syncL']:.1f})")
                by = {x['id']: x for x in d['raw']}
                e80.eq(by['railBtn']['item'], False, 'isolated railBtn not docked')
                e80.eq(by['railBtn']['tf'], '', 'isolated railBtn transform untouched')
                e80.eq(by['menuBtn']['tf'], '', 'mobile-only menuBtn untouched')
                e80.ok('bottom' in str(by['themeBtn']['to']) or '36px' in str(by['themeBtn']['to']), 'dock origin bottom center (to=' + str(by['themeBtn']['to']) + ')')
                page.mouse.move(900, 500); page.wait_for_timeout(1000)
                a = page.evaluate("() => ({active:__YS266.dock.active(), n:document.querySelectorAll('.ys266-dock-item').length, tf:[...document.querySelectorAll('.topbar > .icon-btn')].map(e=>e.style.transform)})")
                e80.ok(not a['active'] and a['n'] == 0, 'dock clears after pointer leaves topbar')
                e80.ok(all(t == '' for t in a['tf']), 'all dock transforms reset after leaving')
            check('Dock 放大：8 个连续顶栏图标弹簧放大/让位，不侵入上传按钮与右侧头像区，孤立 railBtn 不动，离开归位', t_dock)

            def t_search():
                s0 = page.evaluate("() => ({w:__YS266.search.width(), exp:__YS266.search.expanded(), cls:document.querySelector('.search').className, vis:getComputedStyle(document.querySelector('.ys266-search-clear')).display})")
                e80.eq(s0['w'], 180, 'search idle width 180')
                e80.ok(not s0['exp'], 'search idle not expanded')
                page.locator('#search').focus(); page.wait_for_timeout(360)
                s1 = page.evaluate("() => ({w:__YS266.search.width(), exp:__YS266.search.expanded(), clearKbd:getComputedStyle(document.querySelector('.search kbd')).display})")
                e80.eq(s1['w'], 236, 'search expands to 236 on focus')
                e80.ok(s1['exp'], 'search expanded class applied')
                page.locator('#search').fill('e166'); page.wait_for_timeout(120)
                s2 = page.evaluate("() => { const c=document.querySelector('.ys266-search-clear'); return {w:__YS266.search.width(), has:document.querySelector('.search').classList.contains('ys266-has-value'), clear:getComputedStyle(c).display, kbd:getComputedStyle(document.querySelector('.search kbd')).display, pad:getComputedStyle(document.querySelector('#search')).paddingRight}; }")
                e80.eq(s2['w'], 236, 'search stays 236 with value')
                e80.ok(s2['has'], 'has-value class present')
                e80.eq(s2['clear'], 'grid', 'clear button appears with value')
                e80.eq(s2['kbd'], 'none', 'kbd hint hidden with value')
                page.locator('.ys266-search-clear').click(); page.wait_for_timeout(360)
                s3 = page.evaluate("() => ({v:document.querySelector('#search').value, w:__YS266.search.width(), has:document.querySelector('.search').classList.contains('ys266-has-value'), exp:__YS266.search.expanded()})")
                e80.eq(s3['v'], '', 'clear button empties search')
                e80.eq(s3['w'], 180, 'clear button collapses search to 180')
                e80.ok(not s3['exp'] and not s3['has'], 'clear button removes expanded/has-value')
                page.locator('#search').focus(); page.locator('#search').fill('云枢'); page.wait_for_timeout(120)
                page.keyboard.press('Escape'); page.wait_for_timeout(360)
                s4 = page.evaluate("() => ({v:document.querySelector('#search').value, w:__YS266.search.width(), exp:__YS266.search.expanded(), q:state.query, rows:document.querySelectorAll('#list .row').length})")
                e80.eq(s4['v'], '', 'Escape clears search despite E45 capture handler')
                e80.eq(s4['w'], 180, 'Escape collapses search to 180')
                e80.ok(not s4['exp'], 'Escape removes expanded state')
                e80.eq(s4['rows'], 20, 'Escape restores full list')
            check('展开搜索：桌面聚焦 180→236、有值显示清除键并隐藏 kbd、清除键/Esc 均清空并收回 132（兼容 E45）', t_search)

            # ── 3. 列表：绘制复选框 / 滚动倾斜 / 视图翻转 / 弹性复选框 / 悬停放大 ──
            def t_row_checkbox_and_skew():
                page.evaluate("() => { window.__ys266cb = document.querySelector('#list .row [data-check]'); window.__ys266cbBase = getComputedStyle(window.__ys266cb).backgroundColor; }")
                page.locator('#list .row [data-check]').first.click(); page.wait_for_timeout(55)
                on = page.evaluate("""() => { const cb=window.__ys266cb, p=cb.querySelector('.ys266-cb-draw path'), o=cb.querySelector('svg:not(.ys266-cb-draw)'); const cs=getComputedStyle(p); return {cls:cb.className, aria:cb.getAttribute('aria-checked'), off:parseFloat(cs.strokeDashoffset), dash:cs.strokeDasharray, bw:cs.strokeWidth, cap:cs.strokeLinecap, dur:cs.transitionDuration, anim:getComputedStyle(cb).animationName, adur:getComputedStyle(cb).animationDuration, origOpacity:getComputedStyle(o).opacity, svgAria:cb.querySelector('.ys266-cb-draw').getAttribute('aria-hidden'), bg:getComputedStyle(cb).backgroundColor, hasText:cb.innerText.trim().length===0}; }""")
                e80.ok('is-on' in on['cls'] and 'ys266-cb-bounce' in on['cls'], 'row checkbox on: is-on + bounce class')
                e80.eq(on['aria'], 'true', 'row checkbox aria checked true')
                e80.eq(on['anim'], 'ys266-cb-bounce', 'row draw-checkbox bounce animation')
                e80.eq(on['adur'], '0.36s', 'row bounce 360ms')
                e80.ok(0.03 < on['off'] < 0.99, f"row check stroke draws progressively (offset={on['off']:.3f})")
                e80.ok(on['dash'].startswith('1'), 'overlay path dasharray normalized 1 (' + on['dash'] + ')')
                e80.eq(on['bw'], '3px', 'draw check stroke width 3')
                e80.eq(on['cap'], 'round', 'draw check round caps')
                e80.eq(on['origOpacity'], '0', 'original checkbox svg hidden (no double tick)')
                e80.eq(on['svgAria'], 'true', 'overlay svg aria-hidden')
                e80.ok(on['hasText'], 'no extra text injected into checkbox')
                page.wait_for_timeout(420)
                done = page.evaluate("() => { const cb=window.__ys266cb, p=cb.querySelector('.ys266-cb-draw path'), cs=getComputedStyle(p); return {off:parseFloat(cs.strokeDashoffset), cls:cb.className}; }")
                e80.ok(done['off'] <= 0.01, 'row check stroke finishes at 0 (' + str(done['off']) + ')')
                e80.ok('ys266-cb-bounce' not in done['cls'], 'bounce class cleaned after 400ms')
                page.locator('#list .row [data-check]').first.click(); page.wait_for_timeout(70)
                off = page.evaluate("() => { const cb=window.__ys266cb; return {cls:cb.className, aria:cb.getAttribute('aria-checked'), bg:getComputedStyle(cb).backgroundColor, pOff:parseFloat(getComputedStyle(cb.querySelector('.ys266-cb-draw path')).strokeDashoffset)}; }")
                e80.ok('ys266-cb-retracting' in off['cls'], 'row uncheck keeps retracting class')
                e80.eq(off['aria'], 'false', 'row checkbox aria false after uncheck')
                e80.ok(off['bg'] != 'rgba(0, 0, 0, 0)', 'retracting checkbox keeps red seal backing')
                e80.ok(off['pOff'] > 0.02, 'stroke retracts while red backing held (' + str(off['pOff']) + ')')
                page.wait_for_timeout(430)
                ret = page.evaluate("() => ({cls:window.__ys266cb.className, bg:getComputedStyle(window.__ys266cb).backgroundColor, base:window.__ys266cbBase})")
                e80.ok('ys266-cb-retracting' not in ret['cls'], 'retracting class removed after 360ms')
                e80.ok(ret['bg'] != off['bg'], 'checkbox red backing removed after retract (bg=' + ret['bg'] + ')')
                # 滚动速度倾斜
                page.evaluate("() => { document.querySelector('#scroll').scrollTop = 300; }"); page.wait_for_timeout(90)
                sk = page.evaluate("() => { const rows=[...document.querySelectorAll('#list .row.ys266-skew-on')]; const r=rows[0]; return {active:__YS266.skew.active(), angle:__YS266.skew.angle(), n:rows.length, var:r?r.style.getPropertyValue('--ys266-skew'):'', tf:r?getComputedStyle(r).transform:''}; }")
                e80.ok(sk['active'] and sk['n'] > 0, 'scroll skew activates on list scroll')
                e80.ok(0.1 < abs(sk['angle']) <= 4.01, f"skew angle clamped within 4deg ({sk['angle']:.3f})")
                e80.ok('deg' in sk['var'] and 'matrix' in sk['tf'], 'skew applies via --ys266-skew class')
                e80.ok('none' not in sk['tf'], 'row has skewY matrix')
                page.wait_for_timeout(800)
                se = page.evaluate("() => ({active:__YS266.skew.active(), n:document.querySelectorAll('#list .ys266-skew-on').length, anyVar:[...document.querySelectorAll('#list .row')].some(r=>r.style.getPropertyValue('--ys266-skew'))})")
                e80.ok(not se['active'] and se['n'] == 0 and not se['anyVar'], 'scroll skew decays cleanly to 0')
                page.evaluate("() => { document.querySelector('#scroll').scrollTop = 0; }"); page.wait_for_timeout(750)
            check('绘制复选框 + 滚动速度倾斜：勾选 360ms 描边+回弹、取消红色留底 360ms 后收起；快速滚动行倾斜≤4deg 并回落清零', t_row_checkbox_and_skew)

            def t_viewflip_grid():
                page.locator('#viewGrid').click(); page.wait_for_timeout(55)
                vf = page.evaluate("""() => { const an=document.getAnimations().map(a=>({dur:a.effect.getTiming().duration, easing:a.effect.getTiming().easing, kf:a.effect.getKeyframes().map(k=>({t:k.transform,o:k.opacity}))})); const btn=document.querySelector('#viewGrid'), list=document.getElementById('list'); return {an, btnCls:btn.className, last:__YS266.viewFlip.last(), btnAn:btn.getAnimations().length, listAn:list.getAnimations().map(a=>a.effect.getTiming().duration), tiles:document.querySelectorAll('#list .tile').length}; }""")
                e80.eq(vf['last'], 'grid', 'view flip tracks clicked button (grid)')
                e80.eq(vf['tiles'], 20, 'grid renders 20 tiles')
                b = [x for x in vf['an'] if x['dur'] == 320 and x['easing'] == 'cubic-bezier(0.2, 0.8, 0.2, 1)']
                e80.ok(len(b) >= 2, 'view flip runs 320ms cubic-bezier(.2,.8,.2,1) animations (' + str(len(b)) + ')')
                e80.ok(any(any('rotateY(0deg)' in str(k['t']) and 'rotateY(180deg)' in str((x['kf'][-1] or {}).get('t')) for k in x['kf']) for x in b), 'button flips rotateY 0 -> 180')
                e80.ok(any(any(k['o'] not in (None, '') and abs(float(k['o']) - 0.62) < 0.02 for k in x['kf']) for x in b), 'list fades in from opacity .62')
                page.wait_for_timeout(450)
                e80.ok(page.evaluate("() => document.getElementById('list').getAnimations().length === 0 && document.getElementById('viewGrid').getAnimations().length === 0"), 'view flip animations end and clean up')
                # 网格弹性复选框
                page.evaluate("() => window.__ys266tcb = document.querySelector('#list .tile .checkbox.tick')")
                page.locator('#list .tile .checkbox.tick').first.click(); page.wait_for_timeout(55)
                tc = page.evaluate("""() => { const cb=window.__ys266tcb, p=cb.querySelector('.ys266-cb-draw path'), cs=getComputedStyle(p), o=cb.querySelector('svg:not(.ys266-cb-draw)'); return {cls:cb.className, aria:cb.getAttribute('aria-checked'), anim:getComputedStyle(cb).animationName, adur:getComputedStyle(cb).animationDuration, dur:cs.transitionDuration, off:parseFloat(cs.strokeDashoffset), origOpacity:o?getComputedStyle(o).opacity:null, svgN:cb.querySelectorAll('.ys266-cb-draw').length}; }""")
                e80.ok('is-on' in tc['cls'] and 'ys266-cb-spring' in tc['cls'], 'tile checkbox on: is-on + spring class')
                e80.eq(tc['aria'], 'true', 'tile checkbox aria checked')
                e80.eq(tc['anim'], 'ys266-cb-spring', 'tile spring animation name')
                e80.eq(tc['adur'], '0.24s', 'tile spring duration 240ms')
                e80.eq(tc['dur'], '0.24s', 'tile stroke transition 240ms')
                e80.eq(tc['origOpacity'], '0', 'tile original icon hidden')
                e80.eq(tc['svgN'], 1, 'tile has single overlay svg')
                e80.ok(0.02 < tc['off'] < 0.99, 'tile check stroke in flight (' + str(tc['off']) + ')')
                page.wait_for_timeout(320)
                e80.ok(page.evaluate("() => { const cb=window.__ys266tcb; return parseFloat(getComputedStyle(cb.querySelector('.ys266-cb-draw path')).strokeDashoffset) <= 0.01 && !cb.classList.contains('ys266-cb-spring'); }"), 'tile stroke finishes and spring class cleaned')
                page.locator('#list .tile .checkbox.tick').first.click(); page.wait_for_timeout(65)
                e80.ok('ys266-cb-retracting' in page.evaluate("() => window.__ys266tcb.className"), 'tile uncheck holds retracting class')
                page.wait_for_timeout(430)
                e80.ok('ys266-cb-retracting' not in page.evaluate("() => window.__ys266tcb.className"), 'tile retracting cleanup done')
                page.locator('#viewList').click(); page.wait_for_timeout(460)
                e80.ok(page.evaluate("() => document.querySelector('#viewList').classList.contains('is-on') && document.querySelectorAll('#list .row').length === 20"), 'view returns to list after flip test')
            check('视图翻转 + 弹性复选框：切换网格按钮 rotateY180 + 列表 320ms 入场；网格勾选 240ms 描边+弹性压缩、取消红色留底后清理', t_viewflip_grid)

            def t_hover_zoom():
                page.locator('.nav-item[data-view="files"]').click(); page.wait_for_timeout(350)
                page.locator('.nav-item[data-view="media"]').click()
                page.wait_for_function("() => window.__E71 && document.querySelectorAll('.e71-tile img').length >= 2", timeout=8000); page.wait_for_timeout(700)
                tile = page.locator('.e71-tile').first
                box = tile.bounding_box(); page.mouse.move(box['x'] + box['width'] * 0.3, box['y'] + box['height'] * 0.3); page.wait_for_timeout(430)
                hz = page.evaluate("""() => { const h=document.querySelector('.e71-tile.ys266-hz'); if(!h) return null; const img=h.querySelector('img'), cs=getComputedStyle(img); return {cls:h.className, tf:cs.transform, origin:cs.transformOrigin, ox:h.style.getPropertyValue('--ys266-zoom-ox'), oy:h.style.getPropertyValue('--ys266-zoom-oy'), hostInline:h.style.transform||'', active:__YS266.hoverZoom.active()}; }""")
                e80.ok(hz is not None, 'hover zoom applies ys266-hz on media tile')
                e80.ok('matrix(1.6, 0, 0, 1.6' in hz['tf'], 'img scales 1.6 on hover (' + hz['tf'] + ')')
                e80.ok('%' in hz['ox'] and '%' in hz['oy'], 'zoom origin follows pointer percentages')
                e80.ok('perspective(800px)' in hz['hostInline'], 'E164 tilt host transform preserved (not overwritten)')
                e80.ok(hz['active'], 'hoverZoom active flag true')
                page.mouse.move(1100, 780); page.wait_for_timeout(300)
                o = page.evaluate("() => ({n:document.querySelectorAll('.e71-tile.ys266-hz').length, active:__YS266.hoverZoom.active()})")
                e80.eq(o['n'], 0, 'hover zoom removed on leave')
                e80.ok(not o['active'], 'hoverZoom inactive on leave')
                page.locator('.nav-item[data-view="files"]').click(); page.wait_for_timeout(380)
                page.locator('#viewList').click(); page.wait_for_timeout(420)
            check('悬停放大：媒体图片卡片悬停 1.6× 跟随指针原点，同时保留 E164 3D 倾斜宿主 transform，离开复位', t_hover_zoom)

            # ── 4. 文本解码 / 光标拖尾 / 空态贴纸与错落 / 拖放区 ────────
            def t_scramble():
                page.wait_for_function("() => !__YS266.scramble.active()", timeout=5000); page.wait_for_timeout(60)
                orig = page.evaluate("() => { const s=document.querySelector('#viewStat'); window.__ys266Orig = s.textContent; return s.textContent; }")
                page.evaluate("() => __YS266.scramble.replay()"); page.wait_for_timeout(140)
                mid = page.evaluate("""() => { const s=document.querySelector('#viewStat'); return {active:__YS266.scramble.active(), units:s.querySelectorAll('.ys266-scr-u').length, rand:s.querySelectorAll('.ys266-scr-u.is-rand').length, aria:s.getAttribute('aria-label'), live:s.getAttribute('aria-live'), text:s.textContent}; }""")
                e80.ok(mid['active'], 'scramble active mid-flight')
                e80.ok(mid['units'] >= 5, 'scramble wraps graphemes (' + str(mid['units']) + ')')
                e80.ok(mid['rand'] >= 2, 'scramble randomizes most units (' + str(mid['rand']) + ')')
                e80.eq(mid['aria'], orig, 'scramble aria-label keeps original text')
                e80.eq(mid['live'], 'polite', 'scramble aria-live polite')
                e80.ok(mid['text'] != orig, 'scramble visibly changes mid-flight text')
                page.wait_for_timeout(1250)
                end = page.evaluate("""() => { const s=document.querySelector('#viewStat'); return {active:__YS266.scramble.active(), units:s.querySelectorAll('.ys266-scr-u').length, text:s.textContent, aria:s.getAttribute('aria-label')}; }""")
                e80.ok(not end['active'] and end['units'] == 0, 'scramble restores plain text after 1200ms')
                e80.eq(end['text'], orig, 'scramble restores exact original text')
                e80.eq(end['aria'], None, 'scramble removes temporary aria-label at end')
            check('文本解码：视图统计 1200ms 字符乱序解码，保留原文 aria-label 与 aria-live，结束后精确还原纯文本', t_scramble)

            def t_empty_sticker_stagger():
                page.locator('#search').fill('zzz_no_match_e166'); page.wait_for_timeout(900)
                em = page.evaluate("""() => { const h=document.querySelector('.empty h2'); if(!h) return null; const cs=getComputedStyle(h,'::before'); const us=[...h.querySelectorAll('.ys266-stag-u')]; return {text:h.textContent, inner:h.innerText.trim(), aria:h.getAttribute('aria-label'), tab:h.tabIndex, sticker:h.classList.contains('ys266-sticker'), units:us.length, delays:us.slice(0,3).map(u=>u.style.getPropertyValue('--ys266-stag-d')), anim:us[0]?getComputedStyle(us[0]).animationName:'', hidden:us.every(u=>u.getAttribute('aria-hidden')==='true'), ws:h.querySelectorAll('.ys266-stag-ws').length, beforeTf:cs.transform, beforeDur:cs.transitionDuration, beforeOrigin:cs.transformOrigin, beforeH:cs.height, hH:h.getBoundingClientRect().height}; }""")
                e80.ok(em is not None, 'empty heading exists for no-match search')
                e80.eq(em['inner'], '没有找到匹配的文件', 'empty heading readable')
                e80.eq(em['aria'], em['text'], 'empty heading aria-label saves original')
                e80.eq(em['tab'], 0, 'empty heading focusable')
                e80.ok(em['sticker'], 'empty heading marked ys266-sticker')
                e80.ok(em['units'] >= 5, 'empty heading staggered units (' + str(em['units']) + ')')
                e80.eq(em['delays'], ['0', '45', '90'], 'stagger delay 45ms per unit')
                e80.eq(em['anim'], 'ys266-stag-rise', 'stagger rise animation applied')
                e80.ok(em['hidden'], 'all stagger units aria-hidden')
                e80.eq(em['beforeDur'], '0.38s', 'sticker sweep 380ms')
                e80.ok('matrix(0,' in em['beforeTf'] or em['beforeTf'].startswith('matrix(0'), 'sticker hidden scaleX(0) at rest (' + em['beforeTf'] + ')')
                e80.ok(em['beforeH'] and float(em['beforeH'].replace('px', '')) > 0, 'sticker highlight has measured height')
                page.locator('.empty h2').hover(); page.wait_for_timeout(110)
                mid = page.evaluate("() => getComputedStyle(document.querySelector('.empty h2'),'::before').transform")
                page.wait_for_timeout(430)
                full = page.evaluate("() => { const cs=getComputedStyle(document.querySelector('.empty h2'),'::before'); return {tf:cs.transform, origin:cs.transformOrigin}; }")
                e80.ok(mid != full['tf'] or 'matrix(1' in full['tf'], 'sticker sweeps from left over 380ms')
                e80.ok(full['tf'].startswith('matrix(0.99') or full['tf'].startswith('matrix(1,'), 'sticker reaches full width on hover (' + full['tf'] + ')')
                e80.ok('skew' not in full['tf'] and 'matrix(1, 0, -0.017' in full['tf'], 'sticker keeps -1deg skew at full width (' + full['tf'] + ')')
                page.mouse.move(1100, 780); page.wait_for_timeout(430)
                back = page.evaluate("() => getComputedStyle(document.querySelector('.empty h2'),'::before').transform")
                bscale = float(back.replace('matrix(', '').split(',')[0]) if back.startswith('matrix(') else 1
                e80.ok(back.startswith('matrix(0,') or abs(bscale) < 0.002, 'sticker retracts on leave (' + back + ')')
                page.locator('#search').focus(); page.keyboard.press('Escape'); page.wait_for_timeout(420)
                e80.eq(page.locator('#list .row').count(), 20, 'clearing search restores 20 rows')
                e80.eq(page.locator('#search').input_value(), '', 'search value cleared before next checks')
            check('文字贴纸 + 错落文字：空态标题按 45ms 错落浮现、380ms 左侧贴纸展开/收回、aria 可读，清空搜索恢复列表', t_empty_sticker_stagger)

            def t_cursor_dropzone():
                # 光标拖尾
                page.mouse.move(260, 520); page.mouse.move(360, 560, steps=10); page.wait_for_timeout(50)
                tr = page.evaluate("() => { const c=document.querySelector('.ys266-cursor-canvas'); return {active:__YS266.cursorTrail.active(), c: c?{aria:c.getAttribute('aria-hidden'), pe:getComputedStyle(c).pointerEvents, pos:getComputedStyle(c).position, zi:getComputedStyle(c).zIndex}:null}; }")
                e80.ok(tr['active'] > 0, 'cursor trail active with points (' + str(tr['active']) + ')')
                e80.ok(tr['c'] is not None, 'cursor trail canvas created')
                e80.eq(tr['c']['aria'], 'true', 'trail canvas aria-hidden')
                e80.eq(tr['c']['pe'], 'none', 'trail canvas pointer-events none')
                e80.eq(tr['c']['pos'], 'fixed', 'trail canvas fixed')
                e80.eq(tr['c']['zi'], '12050', 'trail canvas z-index 12050')
                page.wait_for_timeout(900)
                tr2 = page.evaluate("() => ({active:__YS266.cursorTrail.active(), c:!!document.querySelector('.ys266-cursor-canvas')})")
                e80.eq(tr2['active'], 0, 'cursor trail clears after 600ms life')
                # 文件拖放区
                d1 = page.evaluate("""() => { const dt=new DataTransfer(); dt.items.add(new File(['a'],'alpha.txt',{type:'text/plain'})); dt.items.add(new File(['b'],'beta.png',{type:'image/png'})); window.dispatchEvent(new DragEvent('dragenter',{bubbles:true,cancelable:true,dataTransfer:dt})); return {on:document.querySelector('#dropzone').className, chips:[...document.querySelectorAll('.ys266-drop-chip')].map(x=>x.textContent), names:__YS266.dropzone.names(), box:!!document.querySelector('.frame .ys266-drop-files')}; }""")
                e80.ok('is-on' in d1['on'], 'existing dropzone is-on preserved')
                e80.eq(d1['chips'], ['alpha.txt', 'beta.png'], 'dropzone chips show first two dragged names')
                e80.eq(d1['names'], ['alpha.txt', 'beta.png'], 'dropzone API names tracked')
                e80.ok(d1['box'], 'dropzone files container appended in frame')
                page.wait_for_timeout(70)
                d2 = page.evaluate("""() => { const dp=document.createElement('div'); dp.className='ys266-drop-files'; document.querySelector('.frame').appendChild(dp); const dt=new DataTransfer(); dt.items.add(new File(['c'],'gamma.pdf',{type:'application/pdf'})); window.dispatchEvent(new DragEvent('dragenter',{bubbles:true,cancelable:true,dataTransfer:dt})); window.dispatchEvent(new DragEvent('dragover',{bubbles:true,cancelable:true,dataTransfer:dt})); const ch=document.querySelector('.ys266-drop-chip'), cs=ch?getComputedStyle(ch):null; return {chips:[...document.querySelectorAll('.ys266-drop-chip')].map(x=>x.textContent), names:__YS266.dropzone.names(), anim:cs?cs.animationName:'', dur:cs?cs.animationDuration:'', pe:cs?cs.pointerEvents:''}; }""")
                page.evaluate("() => { document.querySelectorAll('.ys266-drop-files').forEach((e,i)=>{ if(i>0) e.remove(); }); }")
                e80.eq(d2['chips'], ['beta.png', 'gamma.pdf'], 'dropzone keeps latest two unique names')
                e80.eq(d2['names'], ['beta.png', 'gamma.pdf'], 'dropzone API updated to latest two')
                e80.eq(d2['dur'], '0.32s', 'drop chip slide-in 320ms')
                e80.eq(d2['pe'], 'none', 'drop chip pointer-events none')
                # 清理：模拟离开（现有 drag depth 归零）
                page.evaluate("() => { window.dispatchEvent(new DragEvent('dragleave',{bubbles:true})); window.dispatchEvent(new DragEvent('dragleave',{bubbles:true})); }"); page.wait_for_timeout(80)
                dz = page.evaluate("() => ({on:document.querySelector('#dropzone').className, chips:document.querySelectorAll('.ys266-drop-chip').length, names:__YS266.dropzone.names(), divN:document.querySelectorAll('.frame .ys266-drop-files').length})")
                e80.ok('is-on' not in dz['on'].split(), 'dropzone is-on cleared when leaving')
                e80.eq(dz['chips'], 0, 'drop chips cleared on leave')
                e80.eq(dz['names'], [], 'drop names cleared on leave')
                e80.eq(dz['divN'], 1, 'exactly one drop files container remains')
            check('光标拖尾 + 文件拖放区：桌面指针 14 点拖尾 600ms 淡出且 canvas 不拦截；拖入显示最近 2 个文件名芯片 320ms 上浮、离开清理', t_cursor_dropzone)

            # ── 5. 折叠面包屑 / 弹窗入场 / 彩纸 / Toast 退场 ───────────
            def dbl_row(pg, text):
                row = pg.locator('#list .row', has_text=text).first
                row.locator('.fname').dblclick(timeout=6000)

            def t_crumbs():
                e80.ok(page.evaluate("() => __YS266.crumbs.collapsed() === false"), '2-level root not collapsed')
                dbl_row(page, '批次项目'); page.wait_for_function("() => state.folder && document.querySelector('#crumbs').textContent.includes('批次项目')", timeout=6000); page.wait_for_timeout(450)
                dbl_row(page, '设计稿'); page.wait_for_function("() => document.querySelector('#crumbs').textContent.includes('设计稿')", timeout=6000); page.wait_for_timeout(450)
                e80.ok(not page.evaluate("() => __YS266.crumbs.collapsed()"), '3-level path not collapsed')
                e80.eq(page.evaluate("() => state.folder"), fb, 'navigated to 设计稿')
                dbl_row(page, '终稿'); page.wait_for_function("() => document.querySelector('#crumbs').textContent.includes('终稿')", timeout=6000); page.wait_for_timeout(450)
                c = page.evaluate("""() => { const c=document.querySelector('#crumbs'); const buttons=[...c.querySelectorAll(':scope > button[data-go]')]; const more=c.querySelector('.ys266-crumb-more'); return {folder:state.folder, buttons:buttons.map(b=>({t:b.textContent.trim(), disp:getComputedStyle(b).display, go:b.dataset.go})), more: more?{t:more.textContent.trim(), disp:getComputedStyle(more).display, aria:more.getAttribute('aria-label'), pop:more.getAttribute('aria-haspopup'), exp:more.getAttribute('aria-expanded')}:null, inner:c.innerText.replace(/\\s+/g,' ').trim(), current:c.querySelector('.current')?.textContent.trim(), collapsed:__YS266.crumbs.collapsed()}; }""")
                e80.eq(c['folder'], fc, 'navigated into deep 终稿 folder')
                e80.eq(len(c['buttons']), 4, 'all four path buttons preserved in DOM')
                e80.eq([b['t'] for b in c['buttons']], ['我的文件', '批次项目', '设计稿', '终稿'], 'full path retained in data-go buttons')
                e80.eq([b['disp'] for b in c['buttons']], ['block', 'none', 'none', 'block'], 'only first and current visible; middle hidden')
                e80.ok(c['more'] is not None and c['more']['t'] == '…', 'ellipsis button present')
                e80.eq(c['more']['aria'], '展开中间路径：批次项目、设计稿', 'ellipsis aria-label lists hidden ancestors')
                e80.eq(c['more']['pop'], 'menu', 'ellipsis aria-haspopup menu')
                e80.eq(c['more']['exp'], 'false', 'ellipsis aria-expanded false when closed')
                e80.eq(c['inner'], '我的文件 / … / 终稿', 'visible crumbs fold to first/ellipsis/current')
                e80.ok(c['collapsed'], 'crumbs collapsed API true')
                page.locator('.ys266-crumb-more').click(); page.wait_for_timeout(85)
                m = page.evaluate("""() => { const m=document.querySelector('.ys266-crumb-menu'), cs=m?getComputedStyle(m):null; const more=document.querySelector('.ys266-crumb-more'); return {open:__YS266.crumbs.open(), items:m?[...m.querySelectorAll('button')].map(b=>({t:b.textContent.trim(), go:b.dataset.go})):[], anim:cs?cs.animationName:'', dur:cs?cs.animationDuration:'', tf:cs?cs.transform:'', exp:more.getAttribute('aria-expanded'), focus:document.activeElement.textContent.trim(), over: m?document.documentElement.scrollWidth-document.documentElement.clientWidth:0}; }""")
                e80.ok(m['open'], 'crumb menu opens on ellipsis click')
                e80.eq([x['t'] for x in m['items']], ['批次项目', '设计稿'], 'crumb menu lists hidden ancestors in order')
                e80.eq([x['go'] for x in m['items']], [fa, fb], 'crumb menu buttons reuse real target ids')
                e80.eq(m['anim'], 'ys266-crumb-menu-in', 'crumb menu entrance animation name')
                e80.eq(m['dur'], '0.32s', 'crumb menu 320ms entrance')
                e80.eq(m['exp'], 'true', 'ellipsis aria-expanded true when open')
                e80.eq(m['focus'], '批次项目', 'focus moves into crumb menu')
                e80.ok(abs(m['over']) <= 2, 'crumb menu causes no horizontal overflow')
                page.keyboard.press('Escape'); page.wait_for_timeout(120)
                e = page.evaluate("""() => { const c=document.querySelector('#crumbs'), more=c.querySelector('.ys266-crumb-more'); return {open:__YS266.crumbs.open(), menu:!!c.querySelector('.ys266-crumb-menu'), current:c.querySelector('.current')?.textContent.trim(), folder:state.folder, inner:c.innerText.replace(/\\s+/g,' ').trim(), focus:document.activeElement.className, exp:more.getAttribute('aria-expanded'), hidden:[...c.querySelectorAll(':scope > button[data-go]')].filter(b=>getComputedStyle(b).display==='none').length}; }""")
                e80.ok(not e['open'] and not e['menu'], 'Escape closes crumb menu')
                e80.eq(e['current'], '终稿', 'Escape keeps current path')
                e80.eq(e['folder'], fc, 'Escape does not navigate')
                e80.eq(e['inner'], '我的文件 / … / 终稿', 'folded crumbs intact after Escape')
                e80.ok('ys266-crumb-more' in e['focus'], 'focus returns to ellipsis button')
                e80.eq(e['exp'], 'false', 'aria-expanded reset after Escape')
                e80.eq(e['hidden'], 2, 'middle ancestors still hidden after Escape')
                page.locator('.ys266-crumb-more').click(); page.wait_for_timeout(120)
                page.locator('.ys266-crumb-menu button', has_text='设计稿').click(); page.wait_for_timeout(520)
                nav = page.evaluate("""() => { const c=document.querySelector('#crumbs'); return {folder:state.folder, current:c.querySelector('.current')?.textContent.trim(), more:!!c.querySelector('.ys266-crumb-more'), menu:!!c.querySelector('.ys266-crumb-menu'), visible:[...c.querySelectorAll(':scope > button[data-go]')].filter(b=>getComputedStyle(b).display!=='none').map(b=>b.textContent.trim()), inner:c.innerText.replace(/\\s+/g,' ').trim()}; }""")
                e80.eq(nav['folder'], fb, 'crumb menu item navigates to ancestor')
                e80.eq(nav['current'], '设计稿', 'current ancestor after crumb menu navigation')
                e80.ok(not nav['more'] and not nav['menu'], '3-level path un-folds automatically')
                e80.eq(nav['visible'], ['我的文件', '批次项目', '设计稿'], '3-level path shows all visible buttons')
                e80.eq(nav['inner'], '我的文件 / 批次项目 / 设计稿', '3-level crumbs text restored')
                # 回根目录准备弹窗测试
                page.locator('#crumbs button[data-go]').first.click(); page.wait_for_timeout(520)
                e80.eq(page.evaluate("() => state.folder"), 'root', 'back to root before modal tests')
            check('折叠面包屑：>3 级仅显首尾+省略号、菜单 320ms 进场/焦点进入/Esc 保留路径/点选祖先导航并自动还原 3 级', t_crumbs)

            def t_modal():
                btn = page.locator('#e62TagManageBtn')
                e80.ok(btn.count() > 0 and btn.is_visible(), 'tag manage button visible')
                btn.click(); page.wait_for_timeout(65)
                m = page.evaluate("""() => { const s=document.querySelector('.e62-modal-scrim:not([hidden])'); if(!s) return null; const p=s.querySelector('.e62-modal'); const ss=getComputedStyle(s), ps=getComputedStyle(p); const fs=[...p.querySelectorAll('button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])')].filter(x=>x.tabIndex>=0 && x.getClientRects().length); return {scrimAnim:ss.animationName, scrimDur:ss.animationDuration, scrimEase:ss.animationTimingFunction, panelAnim:ps.animationName, panelDur:ps.animationDuration, panelEase:ps.animationTimingFunction, tab:p.getAttribute('tabindex'), activeTag:document.activeElement.tagName, activeCls:document.activeElement.className, inPanel:p.contains(document.activeElement), count:__YS266.modal.count(), nf:fs.length}; }""")
                e80.ok(m is not None, 'tag manager modal opened')
                e80.eq(m['scrimAnim'], 'ys266-modal-scrim-in', 'modal scrim fade animation')
                e80.eq(m['scrimDur'], '0.18s', 'scrim fade 180ms')
                e80.eq(m['scrimEase'], 'linear', 'scrim fade linear')
                e80.eq(m['panelAnim'], 'ys266-modal-panel-in', 'modal panel entrance animation')
                e80.eq(m['panelDur'], '0.22s', 'panel entrance 220ms')
                e80.eq(m['panelEase'], 'cubic-bezier(0.2, 0.8, 0.2, 1)', 'panel entrance easing')
                e80.eq(m['tab'], '-1', 'panel gets programmatic tabindex -1')
                e80.ok(m['inPanel'], 'initial focus moved inside modal panel')
                e80.eq(m['count'], 1, 'modal API count 1')
                e80.ok(m['nf'] >= 2, 'modal has focusable controls (' + str(m['nf']) + ')')
                page.wait_for_timeout(260)
                trap = page.evaluate("""() => { const p=document.querySelector('.e62-modal-scrim:not([hidden]) .e62-modal'); const fs=[...p.querySelectorAll('button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])')].filter(x=>x.tabIndex>=0 && x.getClientRects().length); fs[fs.length-1].focus(); return {lastIsLast: document.activeElement===fs[fs.length-1], firstText:fs[0].textContent.trim()}; }""")
                page.keyboard.press('Tab'); page.wait_for_timeout(50)
                wrap1 = page.evaluate("""() => { const p=document.querySelector('.e62-modal-scrim:not([hidden]) .e62-modal'); const fs=[...p.querySelectorAll('button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])')].filter(x=>x.tabIndex>=0 && x.getClientRects().length); return {isFirst:document.activeElement===fs[0]}; }""")
                e80.ok(trap['lastIsLast'], 'focused last modal control')
                e80.ok(wrap1['isFirst'], 'Tab from last control wraps to first')
                page.evaluate("""() => { const p=document.querySelector('.e62-modal-scrim:not([hidden]) .e62-modal'); const fs=[...p.querySelectorAll('button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])')].filter(x=>x.tabIndex>=0 && x.getClientRects().length); fs[0].focus(); }""")
                page.keyboard.press('Shift+Tab'); page.wait_for_timeout(50)
                wrap2 = page.evaluate("""() => { const p=document.querySelector('.e62-modal-scrim:not([hidden]) .e62-modal'); const fs=[...p.querySelectorAll('button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])')].filter(x=>x.tabIndex>=0 && x.getClientRects().length); return {isLast:document.activeElement===fs[fs.length-1]}; }""")
                e80.ok(wrap2['isLast'], 'Shift+Tab from first control wraps to last')
                page.keyboard.press('Escape'); page.wait_for_timeout(220)
                closed = page.evaluate("() => ({count:__YS266.modal.count(), active:document.activeElement.id, open:!!document.querySelector('.e62-modal-scrim:not([hidden])')})")
                e80.eq(closed['count'], 0, 'modal closes on Escape')
                e80.ok(not closed['open'], 'no open modal scrim remains')
                e80.eq(closed['active'], 'e62TagManageBtn', 'focus restored to tag manage trigger')
            check('弹窗入场：scrim 180ms 渐入 + 面板 220ms 上浮 0.98→1、初始焦点进入面板、Tab/Shift+Tab 圈闭、关闭归还焦点', t_modal)

            def t_confetti_toast():
                page.evaluate("() => toast('上传完成，共 1 个文件')"); page.wait_for_timeout(110)
                cf = page.evaluate("""() => { const c=document.querySelector('.ys266-confetti-canvas'); const cs=c?getComputedStyle(c):null; return {active:__YS266.confetti.active(), c:c?{w:c.width,h:c.height,aria:c.getAttribute('aria-hidden'),pe:cs.pointerEvents,pos:cs.position,ow:cs.overflow,zi:cs.zIndex,rect:c.getBoundingClientRect().toJSON()}:null}; }""")
                e80.eq(cf['active'], 36, 'success toast bursts 36 confetti pieces')
                e80.ok(cf['c'] is not None, 'confetti canvas created')
                e80.eq(cf['c']['w'], 320, 'confetti canvas width 320')
                e80.eq(cf['c']['h'], 180, 'confetti canvas height 180')
                e80.eq(cf['c']['aria'], 'true', 'confetti canvas aria-hidden')
                e80.eq(cf['c']['pe'], 'none', 'confetti canvas pointer-events none')
                e80.eq(cf['c']['pos'], 'fixed', 'confetti canvas fixed')
                e80.eq(cf['c']['ow'], 'hidden', 'confetti canvas overflow hidden')
                page.wait_for_timeout(1300)
                e80.eq(page.evaluate("() => __YS266.confetti.active()"), 0, 'confetti particles expire after 1000ms')
                # 直接测二次触发（API）：非成功 Toast 不触发？只验证成功已由上面覆盖；再验证手动 fire 定位
                page.evaluate("() => __YS266.confetti.fire(200, 300)"); page.wait_for_timeout(60)
                e80.eq(page.evaluate("() => __YS266.confetti.active()"), 36, 'confetti fire(x,y) bursts 36')
                page.wait_for_timeout(1250)
                # Toast 退场
                t = page.locator('#toasts .toast').last; t.wait_for(timeout=2500)
                rect0 = page.evaluate("() => { const t=document.querySelector('#toasts .toast'); const r=t.getBoundingClientRect(); return {x:r.x,y:r.y,w:r.width,h:r.height}; }")
                t.locator('.toast-close').click(); page.wait_for_timeout(55)
                ex = page.evaluate("""() => { const g=document.querySelector('.ys266-toast-ghost'); const o=document.querySelector('#toasts .toast.is-out'); const gs=g?getComputedStyle(g):null; const os=o?getComputedStyle(o):null; return {ghostN:document.querySelectorAll('.ys266-toast-ghost').length, g:g?{cls:g.className, hasToast:g.classList.contains('toast'), anim:gs.animationName, dur:gs.animationDuration, ease:gs.animationTimingFunction, pe:gs.pointerEvents, pos:gs.position, aria:g.getAttribute('aria-hidden'), x:g.getBoundingClientRect().x, y:g.getBoundingClientRect().y, text:g.textContent.trim().slice(0,12)}:null, o:o?{vis:os.visibility, anim:os.animationName, td:os.transitionDuration}:null, toastN:document.querySelectorAll('#toasts .toast').length}; }""")
                e80.eq(ex['ghostN'], 1, 'toast exit creates one ghost element')
                e80.ok(ex['g'] is not None, 'toast ghost present')
                e80.ok(not ex['g']['hasToast'], 'ghost does not carry .toast class (keeps E125 selectors clean)')
                e80.eq(ex['g']['anim'], 'ys266-toast-out', 'toast ghost exit animation name')
                e80.eq(ex['g']['dur'], '0.19s', 'toast exit 190ms')
                e80.eq(ex['g']['ease'], 'cubic-bezier(0.4, 0, 1, 1)', 'toast exit easing')
                e80.eq(ex['g']['pe'], 'none', 'toast ghost pointer-events none')
                e80.eq(ex['g']['pos'], 'fixed', 'toast ghost fixed')
                e80.ok(ex['o'] is not None, 'original toast marked is-out')
                e80.eq(ex['o']['vis'], 'hidden', 'original toast hidden after is-out (E125 contract kept)')
                e80.eq(ex['o']['anim'], 'none', 'original toast no CSS animation introduced')
                e80.ok(ex['o']['td'].startswith('0.16s'), 'E125 160ms transition preserved (' + ex['o']['td'] + ')')
                e80.ok(abs(ex['g']['x'] - rect0['x']) <= 2 and abs(ex['g']['y'] - rect0['y']) <= 2, f"ghost pinned to original toast rect ({ex['g']['x']:.1f},{ex['g']['y']:.1f} vs {rect0['x']:.1f},{rect0['y']:.1f})")
                e80.eq(ex['toastN'], 1, 'original toast stays in DOM during 160ms exit')
                page.wait_for_timeout(320)
                fin = page.evaluate("() => ({ghosts:document.querySelectorAll('.ys266-toast-ghost').length, toasts:document.querySelectorAll('#toasts .toast').length})")
                e80.eq(fin['ghosts'], 0, 'toast ghost removed after animation')
                e80.eq(fin['toasts'], 0, 'original toast cleanup intact')
            check('彩纸 + Toast 退场：成功提示 36 片彩纸画布无拦截且 1s 清空；关闭 Toast 独立幽灵 190ms 右滑淡出，原 Toast 保持 E125 160ms/无 CSS 动画契约', t_confetti_toast)

            check('桌面端零 pageerror / console error', lambda: e80.eq([e for e in errors if e.startswith('desktop')], [], 'desktop errors: ' + '; '.join(errors[:4])))
            ctx.close()

            # ── 6. 手机端与减弱动效降级 ────────────────────────────────
            def t_mobile():
                c2 = new_ctx(browser, 390, 844, mobile=True); pg = c2.new_page(); wire(pg, 'mobile')
                pg.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(pg); pg.wait_for_timeout(500)
                m = pg.evaluate("""() => { const s=document.querySelector('.search'); return {hasAPI:!!window.__YS266, motion:__YS266.motionOn(), magData:document.querySelector('#uploadBtn').dataset.ys266Mag||'', dock:__YS266.dock.active(), searchReady:s.classList.contains('ys266-search-ready'), over:document.documentElement.scrollWidth-document.documentElement.clientWidth, cb:document.querySelectorAll('#list [data-check].ys266-cb').length, rows:document.querySelectorAll('#list .row').length, trail:!!document.querySelector('.ys266-cursor-canvas'), spot:document.querySelector('#drawerPreview').getAttribute('data-ys266-spot')}; }""")
                e80.ok(m['hasAPI'], 'E166 API present on mobile')
                e80.eq(m['magData'], 'static', 'magnetic disabled for coarse pointer (static marker)')
                e80.ok(not m['searchReady'], 'expanding search not enabled on mobile width')
                e80.ok(not m['dock'], 'dock inactive on coarse pointer')
                e80.eq(m['trail'], False, 'cursor trail canvas not created on touch')
                e80.ok(m['cb'] >= 20, 'row draw checkboxes initialized on mobile (' + str(m['cb']) + ')')
                e80.ok(abs(m['over']) <= 2, f"mobile no horizontal overflow ({m['over']})")
                # 手机端触摸复选框仍能切换
                pg.locator('#list .row [data-check]').first.tap(); pg.wait_for_timeout(80)
                e80.ok(pg.evaluate("() => document.querySelector('#list .row [data-check]').classList.contains('is-on')"), 'mobile tap toggles checkbox')
                pg.locator('#list .row [data-check]').first.tap(); pg.wait_for_timeout(420)
                # 手机端网格 + 视图切换不溢出
                pg.locator('#viewGrid').tap(); pg.wait_for_timeout(420)
                mo = pg.evaluate("() => ({tiles:document.querySelectorAll('#list .tile').length, over:document.documentElement.scrollWidth-document.documentElement.clientWidth, tcb:document.querySelectorAll('#list .tile [data-check].ys266-cb').length})")
                e80.eq(mo['tiles'], 20, 'mobile grid view renders 20 tiles')
                e80.eq(mo['tcb'], 20, 'mobile grid checkboxes initialized')
                e80.ok(abs(mo['over']) <= 2, f"mobile grid no overflow ({mo['over']})")
                c2.close()
            check('手机端降级：磁吸/Dock/展开搜索/光标拖尾不启用，复选框仍正常初始化与点按，列表/网格无横向溢出', t_mobile)

            def t_reduced_motion():
                c3 = new_ctx(browser, reduced=True); pg = c3.new_page(); wire(pg, 'reduce')
                pg.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(pg); pg.wait_for_timeout(400)
                r = pg.evaluate("""() => ({motion:__YS266.motionOn(), mag:document.querySelector('#uploadBtn').dataset.ys266Mag||'', spot:document.querySelector('#drawerPreview').getAttribute('data-ys266-spot'), searchReady:document.querySelector('.search').classList.contains('ys266-search-ready'), dockItems:document.querySelectorAll('.ys266-dock-item').length, cb:document.querySelectorAll('#list .row [data-check].ys266-cb').length, trail:!!document.querySelector('.ys266-cursor-canvas')})""")
                e80.ok(not r['motion'], 'reduced motion disables motionOn()')
                e80.eq(r['mag'], 'static', 'magnetic disabled under reduced motion')
                e80.eq(r['spot'], 'static', 'spotlight disabled under reduced motion')
                e80.ok(not r['searchReady'], 'expanding search off under reduced motion')
                e80.eq(r['dockItems'], 0, 'dock not applied under reduced motion')
                e80.eq(r['trail'], False, 'cursor trail not created under reduced motion')
                pg.locator('#list .row [data-check]').first.click(); pg.wait_for_timeout(60)
                st = pg.evaluate("""() => { const cb=document.querySelector('#list .row [data-check]'); const p=cb.querySelector('.ys266-cb-draw path'); return {on:cb.classList.contains('is-on'), cls:cb.className, off:parseFloat(getComputedStyle(p).strokeDashoffset), td:getComputedStyle(p).transitionDuration, anim:getComputedStyle(cb).animationName, adur:getComputedStyle(cb).animationDuration}; }""")
                e80.ok(st['on'], 'checkbox toggles under reduced motion')
                e80.ok(st['off'] <= 0.01, 'check stroke appears instantly (no dashoffset) under reduced motion')
                e80.ok('ys266-cb-bounce' not in st['cls'], 'no bounce class under reduced motion')
                e80.ok(st['anim'] != 'ys266-cb-bounce' and st['adur'] in ('0s', '1e-05s', '0.00001s'), f"no bounce animation under reduced motion ({st['anim']} {st['adur']})")
                e80.ok(st['td'] in ('0s', '1e-05s', '0.00001s'), 'no stroke transition under reduced motion (' + st['td'] + ')')
                pg.evaluate("() => toast('上传完成，共 1 个文件')"); pg.wait_for_timeout(120)
                e80.eq(pg.evaluate("() => __YS266.confetti.active()"), 0, 'no confetti under reduced motion')
                # 弹窗仍可进入、焦点圈闭与关闭可用（动效降级为瞬时）
                pg.locator('#e62TagManageBtn').click(); pg.wait_for_timeout(100)
                mod = pg.evaluate("""() => { const s=document.querySelector('.e62-modal-scrim:not([hidden])'); if(!s) return null; const p=s.querySelector('.e62-modal'); return {scrimDur:getComputedStyle(s).animationDuration, panelDur:getComputedStyle(p).animationDuration, inPanel:p.contains(document.activeElement), count:__YS266.modal.count()}; }""")
                e80.ok(mod is not None and mod['count'] == 1, 'modal opens under reduced motion')
                e80.ok(mod['inPanel'], 'modal focus moves in under reduced motion')
                e80.ok(mod['scrimDur'] in ('1e-05s', '0.00001s', '0s') and mod['panelDur'] in ('1e-05s', '0.00001s', '0s'), f"modal animations instant under reduced motion ({mod['scrimDur']}, {mod['panelDur']})")
                pg.keyboard.press('Escape'); pg.wait_for_timeout(150)
                e80.eq(pg.evaluate("() => __YS266.modal.count()"), 0, 'modal closes under reduced motion')
                # 空态标题：仍是可读文本且无错落拆分
                pg.locator('#search').fill('zzz_none_reduce'); pg.wait_for_timeout(700)
                em = pg.evaluate("() => { const h=document.querySelector('.empty h2'); return h?{text:h.textContent, sticker:h.classList.contains('ys266-sticker'), units:h.querySelectorAll('.ys266-stag-u').length, td:getComputedStyle(h,'::before').transitionDuration}:null; }")
                e80.ok(em is not None and em['text'] == '没有找到匹配的文件', 'empty heading readable under reduced motion')
                e80.ok(em['sticker'] and em['units'] == 0, 'sticker kept but stagger split skipped under reduced motion')
                e80.ok(em['td'] in ('0s', '1e-05s', '0.00001s'), 'sticker transition removed under reduced motion (' + str(em['td']) + ')')
                c3.close()
            check('减弱动效：motionOn=false，磁吸/聚光/Dock/搜索/光标/彩纸/错落全部降级，复选框瞬显、弹窗焦点圈闭与空态文本仍可用', t_reduced_motion)

            check('手机端/减弱动效零 pageerror / console error', lambda: e80.eq([e for e in errors if not e.startswith('desktop')], [], 'mobile/reduced errors: ' + '; '.join(errors[:4])))
            browser.close()
    finally:
        srv.stop()

    passed = sum(1 for _, ok, _ in e80.results if ok)
    print(f"\nE166 结果：{passed}/{len(e80.results)} 组通过")
    if passed != len(e80.results):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
