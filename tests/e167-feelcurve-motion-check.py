#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E167 FeelCurve 官方规格动效/交互批次（20 项）：存储配额分段与数字滚轴 /
状态体检徽章 / 浮动标签输入 / 纸飞机发送 / 底栏上浮指示 / 页面转场擦除 /
长按删除 / 灯箱入场与单击缩放 / 浮光光斑 / 标签输入胶囊与多选上浮 /
FAQ 手风琴 / 骨架到内容错落 / 空卷样张 / 可变字重悬停 / 打字机对白 /
字符计数 / 浮动工具条 / 抽屉拖宽分隔条 / 批量打标汇总。"""
import importlib.util, json, struct, uuid, zlib, re
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)
from playwright.sync_api import sync_playwright

EFFECTS = ['storage-quota','digit-roller','status-badges','floating-label-input','paper-plane-send',
           'raised-tab-bar','page-wipe','hold-to-delete','gallery-lightbox','floating-bokeh',
           'animated-tag-input','accordion','skeleton-to-content','empty-library','variable-font-hover',
           'typewriter-dialog','character-counter','floating-toolbar','split-resizer','multi-select-menu']
SHOTS = ROOT / '.tasks' / 'e167-shots'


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
    SHOTS.mkdir(parents=True, exist_ok=True)
    srv = e80.Server(prefix='e167c', extra_cfg={'quotaGB': 0.01}); srv.start()
    admin = e80.login_cookie(srv, {'user': 'admin', 'token': srv.token})
    e80.upload_bytes(srv, '样张-红色.png', png_bytes((196, 72, 52), 320, 240), cookie=admin, mime='image/png', kind='image')
    e80.upload_bytes(srv, '样张-绿色.png', png_bytes((58, 112, 84), 300, 220), cookie=admin, mime='image/png', kind='image')
    e80.upload_bytes(srv, '年度报告.pdf', b'%PDF-1.4 ' + b'x' * 280000, cookie=admin, mime='application/pdf', kind='pdf')
    e80.upload_bytes(srv, '大文本.txt', ('测试内容 ' * 40000).encode(), cookie=admin, mime='text/plain', kind='text')
    e80.upload_bytes(srv, '源码.zip', b'PK' + b'y' * 120000, cookie=admin, mime='application/zip', kind='archive')
    e80.create_file(srv, '普通.txt', kind='text', cookie=admin)
    e80.create_file(srv, '待删-1.txt', kind='text', cookie=admin)
    e80.create_file(srv, '待删-2.txt', kind='text', cookie=admin)
    empty_dir = mkfolder(srv, '空目录', 'root', admin)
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

    def new_ctx(browser, w=1440, h=900, mobile=False, reduced=False, auth=True):
        opts = {'viewport': {'width': w, 'height': h}}
        if mobile:
            opts.update({'device_scale_factor': 2, 'is_mobile': True, 'has_touch': True})
        if reduced:
            opts['reduced_motion'] = 'reduce'
        ctx = browser.new_context(**opts)
        if auth:
            e80.add_cookie(ctx, srv.base, admin)
        return ctx

    def wait_app(pg):
        pg.wait_for_function("() => window.__YS267 && window.YUNSHU_ME && state && state.loadedOnce", timeout=20000)
        pg.wait_for_timeout(1100)

    def check(n, fn):
        e80.test(n, fn)

    def has_faq_style(css):
        return any(t in css for t in ['.ys267-acc', '.ys267-faq'])

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=e80.CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
            html = (ROOT / 'index.html').read_text(encoding='utf-8')

            # ── 1. 静态契约 ───────────────────────────────────────────
            def t_static():
                e80.ok('<style id="ys267-feel-style">' in html, 'E167 style present')
                e80.ok("batch: 'E167'" in html and 'window.__YS267 = api' in html, 'E167 API live in source')
                e80.eq(html.count('<script'), 59, 'inline script count stays 59')
                i = html.index('<style id="ys267-feel-style">'); j = html.index('</style>', i); css = html[i:j]
                for tok in ['.ys267-quota-seg', '.ys267-quota-ui', '.ys267-health', '.ys267-drole', '.ys267-plane',
                            '.ys267-tab-ind', '.ys267-wipe', '.ys267-hold-ring', '.ys267-hold-arc', '.ys267-hold-live',
                            '.ys267-lb-enter', '.ys267-bokeh', '.ys267-bokeh-btn', '.ys267-tag-chips', '.ys267-tag-chip',
                            '.ys267-msum', '.ys267-faq', '.ys267-acc', '.ys267-st-reveal', '.ys267-empty',
                            '.ys267-vfh-ch', '.ys267-type-ch', '.ys267-type-cursor', '.ys267-namewrap', '.ys267-cc',
                            '.ys267-ftb-anim', '.ys267-drawer-resizer', 'prefers-reduced-motion', ':root[data-anim="off"]']:
                    e80.ok(tok in css, 'missing E167 css token: ' + tok)
                e80.ok('transition: all' not in css.replace(' ', ''), 'no transition: all in E167 style')
                e80.ok('http://' not in css and 'https://' not in css, 'no external resource in E167 style')
                for tok in ['Intl.Segmenter', 'pathLength', 'strokeDashoffset', 'aria-live', 'aria-pressed', 'aria-expanded',
                            'aria-valuenow', 'separator', 'prefers-reduced-motion', 'ys267QuotaSr',
                            'E167', 'stopImmediatePropagation', '1100', '1500', '280']:
                    e80.ok(tok in html or tok in css, 'missing E167 spec token: ' + tok)
                for eff in EFFECTS:
                    e80.ok(eff in html, 'effect id in source: ' + eff)
                e80.ok("effects: [" in html and html.count('<script') == 59, 'exported API list present')
            check('静态：E167 20 项效果 id / CSS 令牌 / API / 无外链 / 59 段脚本不变', t_static)

            # ── 2. 桌面主流程：配额、体检、浮动标签、纸飞机、字符计数 ──
            ctx = new_ctx(browser); pg = ctx.new_page(); wire(pg, 'desktop')
            pg.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(pg)

            def t_api_quota():
                api = pg.evaluate("() => ({batch:__YS267.batch, effects:__YS267.effects.length, names:__YS267.effects, motion:__YS267.motionOn()})")
                e80.eq(api['batch'], 'E167', 'E167 API batch')
                e80.eq(api['effects'], 20, '20 effects exported')
                e80.eq(api['names'], EFFECTS, 'effect ids match')
                e80.ok(api['motion'], 'motionOn true on desktop')
                q = pg.evaluate("""() => ({segs:__YS267.quota.segments(), sel:__YS267.quota.selected(), readout:__YS267.quota.readout(), value:__YS267.quota.value(), sr:document.querySelector('#ys267QuotaSr')?.textContent, bars:[...document.querySelectorAll('.meter i')].map(b=>({cls:b.className, tf:getComputedStyle(b).transform})), btns:[...document.querySelectorAll('.ys267-quota-seg')].map(b=>({p:b.getAttribute('aria-pressed'), t:b.textContent.trim()}))})""")
                e80.ok(len(q['segs']) >= 3, f"quota legend segments >=3 ({len(q['segs'])})")
                e80.ok(q['readout'] and q['value'], 'quota readout/value present')
                e80.ok(q['sr'] and q['sel'] is not None, 'quota live region and selected index present')
                e80.ok(any(b['cls'].find('ys267-q-bar-on') >= 0 for b in q['bars']), 'selected quota bar lifted')
                e80.ok(all(b['p'] in ('true', 'false') for b in q['btns']), 'quota segments expose aria-pressed')
                seg1 = pg.locator('.ys267-quota-seg').nth(1); seg1.click(); pg.wait_for_timeout(550)
                q2 = pg.evaluate("""() => ({sel:__YS267.quota.selected(), readout:__YS267.quota.readout(), value:__YS267.quota.value(), sr:document.querySelector('#ys267QuotaSr').textContent, storageOpen:!!document.querySelector('#e62Storage:not([hidden])'), rolls:[...document.querySelectorAll('.ys267-drole-strip')].map(s=>s.style.transform), pressed:[...document.querySelectorAll('.ys267-quota-seg')].map(b=>b.getAttribute('aria-pressed'))})""")
                e80.ok(q2['sel'] != q['sel'], 'clicking a quota legend segment selects it')
                e80.eq(q2['storageOpen'], False, 'clicking quota legend does not open storage assistant')
                e80.ok(q2['sr'] and q2['readout'] in q2['sr'], 'live readout matches selected segment')
                e80.ok(any('-' in r for r in q2['rolls']), 'digit roller strip moved to selected value')
                e80.ok(q2['pressed'].count('true') == 1, 'single aria-pressed segment')
                # status badge perspectives
                states = []
                for _ in range(3):
                    pg.locator('.ys267-health').click(); pg.wait_for_timeout(70)
                    states.append(pg.evaluate("""() => ({p:__YS267.quota.health.perspective(), l:__YS267.quota.health.level(), t:__YS267.quota.health.text(), aria:document.querySelector('.ys267-health').getAttribute('aria-label'), ds:document.querySelector('.ys267-health').dataset.state, hop:document.querySelector('.ys267-health').classList.contains('is-hop')})"""))
                for s in states:
                    e80.ok(s['t'] and s['aria'] and s['ds'] in ('0', '1', '2') and int(s['ds']) == s['l'], 'health badge state/text/aria valid: %s' % s)
                e80.eq(len(set(s['p'] for s in states)), 3, 'health badge cycles 3 perspectives')
                e80.ok(states[1]['hop'], 'health badge hop animation class added')
                pg.screenshot(path=str(SHOTS / '01-storage-quota-health.png'))
            check('桌面：存储配额分段（原生按钮/不触发清理助手/占比条抬升/数字滚轴/live 读数）+ 状态体检三视角徽章', t_api_quota)

            def t_float_plane():
                pg.locator('#newFolderBtn').click(); pg.wait_for_selector('#e142Name', timeout=5000); pg.wait_for_timeout(350)
                f1 = pg.evaluate("""() => ({fl:__YS267.folderFloat.floated(), top:__YS267.folderFloat.labelTop(), h:__YS267.folderFloat.height(), ph:getComputedStyle(document.querySelector('#e142Name'),'::placeholder').opacity, cls:document.querySelector('.e142-field').className})""")
                e80.ok(f1['fl'] and abs(f1['top'] - 14) < 1.5 and f1['h'] >= 60, 'floating label floats when focused: %s' % f1)
                # clear default value and click outside -> label rests centered inside 62px input
                pg.locator('#e142Name').fill(''); pg.wait_for_timeout(150)
                card = pg.locator('.e142-card').bounding_box()
                pg.mouse.click(card['x'] + card['width'] / 2, card['y'] + 16); pg.wait_for_timeout(340)
                f2 = pg.evaluate("""() => ({fl:__YS267.folderFloat.floated(), top:__YS267.folderFloat.labelTop(), h:__YS267.folderFloat.height(), cls:document.querySelector('.e142-field').className})""")
                e80.ok(not f2['fl'] and f2['top'] > 22, 'floating label returns to rest when empty and blurred: %s' % f2)
                pg.locator('#e142Name').focus(); pg.locator('#e142Name').fill('2027 年鉴'); pg.wait_for_timeout(320)
                f3 = pg.evaluate("""() => ({fl:__YS267.folderFloat.floated(), top:__YS267.folderFloat.labelTop(), val:document.querySelector('#e142Name').value})""")
                e80.ok(f3['fl'] and f3['top'] <= 15.5 and f3['val'] == '2027 年鉴', 'floating label re-floats with value: %s' % f3)
                pg.screenshot(path=str(SHOTS / '02-floating-label-new-folder.png'))
                pg.keyboard.press('Escape'); pg.wait_for_timeout(380)
                e80.ok(pg.locator('#e142FolderDlg').get_attribute('aria-hidden') in ('true', None) or not pg.locator('#e142FolderDlg.is-open').count(), 'folder dialog closed after Escape')
                # paper plane from selection bar share
                pg.locator('#list .row .checkbox').first.click(); pg.wait_for_timeout(500)
                e80.ok(pg.locator('#selectionBar [data-act="share"]').count() > 0, 'selection bar share available')
                before = pg.evaluate("() => __YS267.plane.count()")
                pg.locator('#selectionBar [data-act="share"]').click(); pg.wait_for_timeout(180)
                pl = pg.evaluate("() => ({count:__YS267.plane.count(), flying:__YS267.plane.flying(), el:!!document.querySelector('.ys267-plane'), trail:!!document.querySelector('.ys267-plane-trail'), ok:document.querySelector('.ys267-plane-ok')?.textContent||''})")
                e80.eq(pl['count'], before + 1, 'paper plane sent once')
                e80.ok(pl['flying'] and pl['el'] and pl['trail'] and 'Sent' in pl['ok'], 'paper plane trail and sent label visible: %s' % pl)
                pg.wait_for_timeout(900)
                pl2 = pg.evaluate("() => ({flying:__YS267.plane.flying(), el:!!document.querySelector('.ys267-plane'), ok:!!document.querySelector('.ys267-plane-ok')})")
                e80.ok(not pl2['flying'] and not pl2['el'], 'paper plane removed after flight')
                pg.keyboard.press('Escape'); pg.wait_for_timeout(300)
                if pg.locator('#selectionBar [data-act="clear"]').is_visible(): pg.locator('#selectionBar [data-act="clear"]').click(); pg.wait_for_timeout(300)
                # character counter with grapheme emojis
                pg.locator('#newDocBtn').click(); pg.wait_for_timeout(500)
                pg.locator('#e64DocName').fill('👨‍👩‍👧‍👦' * 60); pg.wait_for_timeout(220)
                c60 = pg.evaluate("() => ({count:__YS267.counter.count(), over:__YS267.counter.over(), value:__YS267.counter.value(), invalid:document.querySelector('#e64DocName').getAttribute('aria-invalid'), len:document.querySelector('#e64DocName').value.length})")
                e80.eq((c60['count'], c60['over'], c60['value']), (60, False, '60 / 60'), '60 grapheme emojis counted as 60')
                e80.ok(c60['len'] > 60 * 8, 'no UTF-16 maxlength truncation on emoji name')
                pg.locator('#e64DocName').fill('👨‍👩‍👧‍👦' * 61); pg.wait_for_timeout(220)
                c61 = pg.evaluate("() => ({count:__YS267.counter.count(), over:__YS267.counter.over(), value:__YS267.counter.value(), invalid:document.querySelector('#e64DocName').getAttribute('aria-invalid'), sr:document.querySelector('.ys267-cc-live')?.textContent||'', cls:document.querySelector('.ys267-cc')?.className||''})")
                e80.eq((c61['count'], c61['over'], c61['value'], c61['invalid']), (61, True, '61 / 60', 'true'), '61 grapheme emojis flagged over limit')
                e80.ok('超' in c61['sr'], 'character counter live message announces overflow')
                pg.wait_for_timeout(200)
                pg.on('dialog', lambda d: d.accept())
                pg.reload(wait_until='domcontentloaded'); wait_app(pg)
            check('桌面：浮动标签输入（焦点/空值失焦/带值浮起）+ 纸飞机发送 640ms 飞行 + 字符计数器字素级 60/61 emoji（取消 UTF-16 maxlength）', t_float_plane)

            # ── 3. 详情抽屉：浮动工具条 + 拖宽分隔条；灯箱 ──────────────
            def t_detail_gallery():
                pg.locator('#list .row').first.click(); pg.wait_for_timeout(60)
                ft0 = pg.evaluate("() => ({open:document.querySelector('#content').classList.contains('with-drawer'), cls:document.querySelector('#drawerQA')?.className||'', anim:document.querySelector('#drawerQA')?getComputedStyle(document.querySelector('#drawerQA')).animationName:'', gap:document.querySelector('#drawerQA')?getComputedStyle(document.querySelector('#drawerQA')).gap:'', active:__YS267.floatingToolbar.active()})")
                e80.ok(ft0['open'] and ft0['active'] and 'ys267-ftb-anim' in ft0['cls'] and ft0['anim'] == 'ys267FtbIn' and ft0['gap'] == '8px', 'floating toolbar animates in when drawer opens: %s' % ft0)
                pg.wait_for_timeout(450)
                d = pg.evaluate("""() => ({active:__YS267.floatingToolbar.active(), width:__YS267.drawerResizer.width(), max:__YS267.drawerResizer.max(), ratio:__YS267.drawerResizer.ratio(), enabled:__YS267.drawerResizer.enabled(), handle:(()=>{const h=document.querySelector('.ys267-drawer-resizer'); if(!h) return null; const r=h.getBoundingClientRect(); const cs=getComputedStyle(h); return {x:r.x,y:r.y,w:r.width,h:r.height,disp:cs.display,now:h.getAttribute('aria-valuenow'),min:h.getAttribute('aria-valuemin'),max:h.getAttribute('aria-valuemax'),role:h.getAttribute('role'),orient:h.getAttribute('aria-orientation'),tab:h.getAttribute('tabindex')};})()})""")
                e80.ok(d['enabled'] and d['handle'] is not None and d['handle']['role'] == 'separator', 'drawer resizer present as separator: %s' % d)
                e80.ok(d['handle']['orient'] == 'vertical' and d['handle']['tab'] == '0' and d['handle']['w'] >= 6, 'resizer vertical 8px hit area focusable')
                geo = pg.evaluate("() => { const h=document.querySelector('.ys267-drawer-resizer').getBoundingClientRect(), dr=document.querySelector('#drawer').getBoundingClientRect(); return {hc: Math.round(h.x + h.width/2), dl: Math.round(dr.x), dw: Math.round(dr.width), w: __YS267.drawerResizer.width()}; }")
                e80.ok(abs(geo['hc'] - geo['dl']) <= 1.5 and abs(geo['w'] - geo['dw']) <= 13, 'resizer sits on real drawer left edge and API width matches rendered drawer: %s' % geo)
                hb = pg.locator('.ys267-drawer-resizer').bounding_box(); w0 = d['width']
                pg.mouse.move(hb['x'] + hb['width']/2, hb['y'] + 180); pg.mouse.down(); pg.mouse.move(hb['x'] + hb['width']/2 - 70, hb['y'] + 180, steps=10); pg.mouse.up(); pg.wait_for_timeout(200)
                w1 = pg.evaluate("() => { const h=document.querySelector('.ys267-drawer-resizer').getBoundingClientRect(), dr=document.querySelector('#drawer').getBoundingClientRect(); return {w:__YS267.drawerResizer.width(), now:document.querySelector('.ys267-drawer-resizer').getAttribute('aria-valuenow'), dw:Math.round(dr.width), hc:Math.round(h.x+h.width/2), dl:Math.round(dr.x)}; }")
                e80.ok(w1['w'] > w0 + 40 and w1['now'] == str(w1['w']) and abs(w1['dw'] - w1['w']) <= 2 and abs(w1['hc'] - w1['dl']) <= 1.5, f"drag resizer widens real drawer {w0} -> {w1}")
                pg.locator('.ys267-drawer-resizer').dblclick(); pg.wait_for_timeout(180)
                e80.eq(pg.evaluate("() => ({w:__YS267.drawerResizer.width(), inline:document.querySelector('#content').style.getPropertyValue('--drawer'), custom:document.querySelector('#content').dataset.ys267Custom||'', dw:Math.round(document.querySelector('#drawer').getBoundingClientRect().width)})"), {'w': w0, 'inline': '', 'custom': '', 'dw': w0}, 'double click resets drawer width to default')
                pg.locator('.ys267-drawer-resizer').focus(); pg.keyboard.press('ArrowRight'); pg.wait_for_timeout(140)
                e80.eq(pg.evaluate("() => ({w:__YS267.drawerResizer.width(), dw:Math.round(document.querySelector('#drawer').getBoundingClientRect().width)})"), {'w': w0 - 16, 'dw': w0 - 16}, 'ArrowRight narrows real drawer by 16px')
                pg.locator('.ys267-drawer-resizer').dblclick(); pg.wait_for_timeout(160)
                pg.locator('#drawerQA').hover(); pg.wait_for_timeout(120)
                pg.evaluate("() => document.activeElement && document.activeElement.blur && document.activeElement.blur()"); pg.wait_for_timeout(120)
                pg.screenshot(path=str(SHOTS / '03-detail-resizer-toolbar.png'))
                pg.keyboard.press('Escape'); pg.wait_for_timeout(350)
                # gallery lightbox
                pg.locator('#sidebar .nav-item[data-view="media"]').click(); pg.wait_for_timeout(900)
                pg.wait_for_selector('.e71-tile', timeout=6000); pg.wait_for_timeout(500)
                n0 = pg.evaluate("() => __YS267.gallery.count()")
                pg.locator('.e71-tile').first.click(); pg.wait_for_selector('#e71Lb img.e71-lb-img', timeout=5000); pg.wait_for_timeout(60)
                lb = pg.evaluate("() => ({cls:document.querySelector('#e71Lb').className, anim:getComputedStyle(document.querySelector('#e71Lb')).animationName, dur:getComputedStyle(document.querySelector('#e71Lb')).animationDuration, zoom:__E71.state().zoom, count:__YS267.gallery.count()})")
                e80.ok('ys267-lb-enter' in lb['cls'] and lb['anim'] == 'ys267LbIn' and lb['count'] == n0 + 1, 'lightbox enter animation: %s' % lb)
                pg.wait_for_timeout(360)
                img = pg.locator('#e71Lb img.e71-lb-img')
                img.click(position={'x': 42, 'y': 42}); pg.wait_for_timeout(380)
                z1 = pg.evaluate("() => ({zoom:__E71.state().zoom, label:document.querySelector('#e71ZoomLabel')?.textContent||'', last:__YS267.gallery.lastZoom()})")
                e80.ok(abs(z1['zoom'] - 1.5) < 0.01 and '150' in z1['label'], 'single click toggles lightbox zoom to 150%%: %s' % z1)
                img.click(position={'x': 42, 'y': 42}); pg.wait_for_timeout(380)
                z2 = pg.evaluate("() => __E71.state().zoom")
                e80.ok(abs(z2 - 1.0) < 0.01, 'second click returns to 100%%')
                img.dblclick(position={'x': 42, 'y': 42}); pg.wait_for_timeout(280)
                z3 = pg.evaluate("() => __E71.state().zoom")
                e80.ok(abs(z3 - 2.2) < 0.01, 'double click keeps native 2.2x zoom (%s)' % z3)
                pg.keyboard.press('Escape'); pg.wait_for_timeout(260)
                e80.ok(pg.evaluate("() => !!document.querySelector('#e71Lb')") is False, 'Escape closes lightbox')
                pg.locator('#sidebar .nav-item[data-view="files"]').click(); pg.wait_for_timeout(900)
            check('桌面：详情浮动工具条入场 + 分隔条拖宽/双击复位/方向键步进 + 灯箱入场/单击 1.5×/双击 2.2×/Esc', t_detail_gallery)

            # ── 4. 标签胶囊、多选上浮、FAQ、骨架、空卷 ───────────────
            def t_tags_accordion_skeleton_empty():
                pg.locator('#list .row .checkbox').first.click(); pg.wait_for_timeout(180)
                pg.locator('#list .row .checkbox').nth(1).click(); pg.wait_for_timeout(250)
                pg.locator('#e62TagPickBtn').click(); pg.wait_for_timeout(450)
                pg.wait_for_selector('#e62TagPicker:not([hidden])', timeout=5000)
                e80.ok(pg.locator('#ys267TagChips').count() > 0 and pg.locator('.ys267-msum').count() > 0, 'tag picker enhanced with chips + multi-select summary')
                inp = pg.locator('#e62TagNewInput'); inp.fill('提案'); inp.press('Enter'); pg.wait_for_timeout(150)
                inp.fill('客户'); inp.press('Enter'); pg.wait_for_timeout(150)
                t1 = pg.evaluate("() => ({pending:__YS267.tags.pending(), chips:__YS267.tags.chips(), val:document.querySelector('#e62TagNewInput').value, hidden:document.querySelector('#ys267TagChips').hidden})")
                e80.eq(t1['pending'], ['提案', '客户'], 'Enter commits tags as chips')
                e80.eq(t1['chips'], 2, 'two tag chips rendered')
                e80.ok(t1['val'] == '' and not t1['hidden'], 'input cleared, chips visible')
                inp.press('Backspace'); pg.wait_for_timeout(150)
                t2 = pg.evaluate("() => ({pending:__YS267.tags.pending(), chips:__YS267.tags.chips()})")
                e80.eq((t2['pending'], t2['chips']), (['提案'], 1), 'Backspace removes last chip')
                pg.evaluate("() => { __YS267.tags.add('甲'); __YS267.tags.add('乙'); __YS267.tags.add('丙'); }")
                t3 = pg.evaluate("() => ({pending:__YS267.tags.pending().length, chips:__YS267.tags.chips(), max:__YS267.tags.max, hint:document.querySelector('#ys267TagHint')?.textContent||''})")
                e80.eq(t3['chips'], 4, 'chips capped at max 4')
                e80.ok('4' in t3['hint'] or '最多' in t3['hint'], 'limit hint displayed')
                pg.locator('#ys267TagChips [data-ys267-tag-rm="0"]').click(); pg.wait_for_timeout(150)
                e80.eq(pg.evaluate("() => __YS267.tags.chips()"), 3, 'chip remove button works')
                pending_n = pg.evaluate("() => __YS267.tags.pending().length")
                pg.locator('#e62TagPicker [data-e62-pick-action="add"]').click(); pg.wait_for_timeout(500)
                applied = pg.evaluate("() => ({hidden:document.querySelector('#e62TagPicker').hidden, chips:__YS267.tags.chips(), pending:__YS267.tags.pending(), toast:document.querySelector('#toasts').innerText})")
                e80.ok(applied['hidden'] and applied['chips'] == 0 and pending_n >= 1, 'apply merges chips and closes picker: %s' % applied)
                pg.wait_for_timeout(300)
                # 再开一次：已有标签出现，验证多选上浮 -10px 与汇总条
                pg.locator('#e62TagPickBtn').click(); pg.wait_for_selector('#e62TagPicker:not([hidden])', timeout=5000); pg.wait_for_timeout(400)
                tags = pg.locator('#e62PickTags .e62-pick-tag')
                e80.ok(tags.count() >= 2, 'existing tags listed after apply (%s)' % tags.count())
                if tags.count() >= 2:
                    tags.nth(0).click(); pg.wait_for_timeout(360); tags.nth(1).click(); pg.wait_for_timeout(360)
                    ms = pg.evaluate("() => ({sel:__YS267.multiSelect.selected(), sum:__YS267.multiSelect.summary(), t0:getComputedStyle(document.querySelectorAll('#e62PickTags .e62-pick-tag')[0]).transform, t1:getComputedStyle(document.querySelectorAll('#e62PickTags .e62-pick-tag')[1]).transform, ready:document.querySelector('#e62TagPicker').classList.contains('ys267-ms-ready')})")
                    e80.eq(ms['sel'], 2, 'multi-select existing tags count')
                    e80.ok(ms['ready'] and '-10' in ms['t0'] and '-10' in ms['t1'], 'selected existing tags lift -10px: %s' % ms)
                    e80.ok(ms['sum'] and ('2' in ms['sum']), 'multi-select summary text updates')
                    tags.nth(0).click(); pg.wait_for_timeout(150)
                    e80.eq(pg.evaluate("() => __YS267.multiSelect.selected()"), 1, 'deselecting updates count')
                pg.locator('#e62TagPicker [data-e62-pick-action="cancel"]').click() if pg.locator('#e62TagPicker [data-e62-pick-action="cancel"]').count() else pg.keyboard.press('Escape')
                pg.wait_for_timeout(350)
                if pg.locator('#selectionBar [data-act="clear"]').is_visible(): pg.locator('#selectionBar [data-act="clear"]').click(); pg.wait_for_timeout(350)
                # FAQ accordion in help panel guide
                pg.locator('#helpBtn, [data-open="help"], .top-actions button[aria-label*="帮助"]').first.click(); pg.wait_for_timeout(600)
                if not pg.locator('.ys267-acc').count():
                    tab = pg.locator('.help-tab[data-v="guide"]')
                    if tab.count(): tab.click(); pg.wait_for_timeout(450)
                e80.ok(pg.locator('.ys267-faq .ys267-acc-item').count() == 3, '3 FAQ accordion items injected into guide tab')
                a0 = pg.evaluate("() => __YS267.accordion.state()")
                pg.locator('.ys267-acc-h').nth(0).click(); pg.wait_for_timeout(420)
                a1 = pg.evaluate("() => ({st:__YS267.accordion.state(), h:document.querySelectorAll('.ys267-acc-wrap')[0].getBoundingClientRect().height, exp:document.querySelectorAll('.ys267-acc-h')[0].getAttribute('aria-expanded'), inert:document.querySelectorAll('.ys267-acc-wrap')[0].hasAttribute('inert')})")
                e80.ok(isinstance(a0, list) and len(a0) == 3 and not a0[0].get('open') and a1['exp'] == 'true', 'accordion initial state and open works: %s -> %s' % (a0[:1], a1['exp']))
                e80.ok(a1['exp'] == 'true' and a1['h'] > 20 and not a1['inert'], 'accordion expands height with aria-expanded: %s' % a1)
                pg.screenshot(path=str(SHOTS / '04-faq-accordion.png'))
                pg.locator('.ys267-acc-h').nth(1).click(); pg.wait_for_timeout(420)
                e80.ok(pg.locator('.ys267-acc-h').nth(0).get_attribute('aria-expanded') == 'false' and pg.locator('.ys267-acc-h').nth(1).get_attribute('aria-expanded') == 'true', 'accordion single-open switches')
                pg.locator('.ys267-acc-h').nth(1).click(); pg.wait_for_timeout(420)
                e80.eq(pg.locator('.ys267-acc-h').nth(1).get_attribute('aria-expanded'), 'false', 'accordion can collapse')
                pg.keyboard.press('Escape'); pg.wait_for_timeout(300)
                if pg.locator('#drawerQA').count() and pg.evaluate("() => document.querySelector('#content').classList.contains('with-drawer')"):
                    pg.keyboard.press('Escape'); pg.wait_for_timeout(350)
                # skeleton reveal in storage assistant
                pg.locator('.storage-head').click(); pg.wait_for_selector('#e62StBody .e62-st-hero, #e62StBody .e62-st-empty, #e62StBody .e62-st-card', timeout=8000); pg.wait_for_timeout(300)
                sk = pg.evaluate("() => ({active:__YS267.skeleton.active(), count:__YS267.skeleton.count(), cls:document.querySelector('#e62StBody').className, kids:document.querySelectorAll('#e62StBody > *').length, anims:[...document.querySelectorAll('#e62StBody > *')].slice(0,3).map(e=>getComputedStyle(e).animationName), delays:[...document.querySelectorAll('#e62StBody > *')].slice(0,3).map(e=>e.style.getPropertyValue('--ys267-st-i'))})")
                e80.ok(sk['kids'] >= 1 and ('ys267-st-reveal' in sk['cls'] or sk['count'] >= 1), 'skeleton content gets reveal class: %s' % sk)
                e80.ok(sk['active'], 'skeleton reveal active while animating')
                pg.wait_for_timeout(1100)
                e80.eq(pg.evaluate("() => __YS267.skeleton.active()"), False, 'skeleton reveal ends after 320+stagger')
                pg.keyboard.press('Escape'); pg.wait_for_timeout(350)
                # empty library demo cards
                pg.locator('#viewList').click() if False else None
                # navigate into 空目录 (root list)
                pg.locator('#search').fill(''); pg.wait_for_timeout(700)
                row = pg.locator('#list .row', has_text='空目录').first
                e80.ok(row.count() > 0, 'empty folder visible in root list')
                row.dblclick(); pg.wait_for_timeout(900)
                e80.ok(pg.locator('.e52-empty[data-e52-empty="folder"]').count() > 0 and pg.locator('.ys267-empty-btn').count() > 0, 'empty folder state has yunshu sample preview button')
                pg.locator('.ys267-empty-btn').click(); pg.wait_for_timeout(450)
                em = pg.evaluate("() => ({count:__YS267.empty.count(), loaded:__YS267.empty.loaded(), aria:document.querySelector('.ys267-empty-btn').getAttribute('aria-expanded'), cards:[...document.querySelectorAll('.ys267-empty-card')].map(c=>({op:getComputedStyle(c).opacity, tf:getComputedStyle(c).transform}))})")
                e80.eq((em['count'], em['loaded'], em['aria']), (2, True, 'true'), 'empty library sample unfolds two sheets')
                e80.ok(all(c['op'] == '1' and 'matrix' in c['tf'] for c in em['cards']), 'empty library cards animated to visible')
                pg.screenshot(path=str(SHOTS / '05-empty-folder-sample.png'))
                pg.locator('.ys267-empty-btn').click(); pg.wait_for_timeout(420)
                e80.eq(pg.evaluate("() => __YS267.empty.count()"), 0, 'empty library sample folds back')
            check('桌面：标签胶囊/自动上限 4/退格删胶囊/多选上浮 -10px/应用合并 + 帮助 FAQ 手风琴 + 骨架错落入场 + 空目录样张展开收起', t_tags_accordion_skeleton_empty)

            # ── 5. 长按清空 + 自定义确认（释放后走原有撤销） ────────────
            def t_hold():
                pg.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(pg)
                pg.locator('#list .row .checkbox').first.click(); pg.wait_for_timeout(180)
                pg.locator('#list .row .checkbox').nth(1).click(); pg.wait_for_timeout(220)
                pg.locator('#selectionBar [data-act="delete"]').click(); pg.wait_for_timeout(700)
                if pg.locator('#selectionBar:not([hidden]) [data-act="clear"]').count(): pg.locator('#selectionBar [data-act="clear"]').click(); pg.wait_for_timeout(300)
                pg.locator('#sidebar .nav-item[data-view="trash"]').click(); pg.wait_for_timeout(900)
                hv = pg.evaluate("""() => { const b=document.querySelector('#emptyTrash'); if(!b) return null; const r=b.getBoundingClientRect(); const cs=getComputedStyle(b); const ring=b.querySelector('.ys267-hold-ring'); const rr=ring?ring.getBoundingClientRect():null; return {hidden:b.hidden, cls:b.className, w:Math.round(r.width), h:Math.round(r.height), rad:cs.borderRadius, state:b.dataset.holdState, ring:!!ring, rw:rr?Math.round(rr.width):0, rh:rr?Math.round(rr.height):0, arc:ring?getComputedStyle(ring.querySelector('.ys267-hold-arc')).strokeDashoffset:null, live:!!b.querySelector('.ys267-hold-live')}; }""")
                e80.ok(hv and not hv['hidden'] and 'ys267-hold' in hv['cls'] and hv['ring'] and hv['live'], 'hold button enhanced with ring + live region: %s' % hv)
                e80.ok(abs(hv['w'] - 216) <= 2 and abs(hv['h'] - 52) <= 2 and hv['rw'] == hv['w'] + 8 and hv['rh'] == hv['h'] + 8, 'hold button 216x52 with ring expanded 4px outside: %s' % hv)
                e80.ok(float(hv['arc'].replace('px','')) >= 99, 'progress arc starts empty')
                bb = pg.locator('#emptyTrash').bounding_box(); x = bb['x'] + bb['width'] / 2; y = bb['y'] + bb['height'] / 2
                pg.mouse.move(x, y); pg.mouse.down(); pg.wait_for_timeout(260); pg.mouse.up(); pg.wait_for_timeout(320)
                short = pg.evaluate("() => ({state:__YS267.hold.state(), prog:__YS267.hold.progress(), toast:document.querySelector('#toasts').innerText, dash:document.querySelector('.ys267-hold-arc').style.strokeDashoffset})")
                e80.ok(short['state'] == 'idle' and short['prog'] == 0 and float(short['dash'].replace('px','')) >= 99, 'releasing early cancels and rewinds ring: %s' % short)
                e80.ok('永久删除' not in short['toast'], 'short press never triggers confirm toast')
                pg.mouse.move(x, y); pg.mouse.down(); pg.wait_for_timeout(820)
                mid = pg.evaluate("() => ({state:__YS267.hold.state(), prog:+__YS267.hold.progress().toFixed(2), txt:document.querySelector('.ys267-hold-txt').textContent, dash:document.querySelector('.ys267-hold-arc').style.strokeDashoffset, st:document.querySelector('#emptyTrash').dataset.holdState})")
                e80.ok(mid['state'] == 'holding' and 0.35 < mid['prog'] < 0.9 and '继续按住' in mid['txt'] and float(mid['dash'].replace('px','')) < 95, 'holding progresses ring and label: %s' % mid)
                pg.screenshot(path=str(SHOTS / '06-hold-to-delete.png'))
                pg.wait_for_timeout(820)
                done = pg.evaluate("() => ({state:__YS267.hold.state(), prog:__YS267.hold.progress(), txt:document.querySelector('.ys267-hold-txt').textContent, toast:document.querySelector('#toasts').innerText, live:document.querySelector('.ys267-hold-live').textContent, ringdone:document.querySelector('.ys267-hold-ring').dataset.done})")
                e80.ok(done['state'] == 'confirmed' and done['prog'] == 1 and done['ringdone'] == '1' and '已确认' in done['live'], 'holding 1500ms completes confirmation: %s' % done)
                e80.ok('永久删除' in done['toast'] and '清空' in done['toast'], 'original confirm toast with undo shown')
                pg.mouse.up(); pg.wait_for_timeout(350)
                e80.eq(pg.evaluate("() => __YS267.hold.state()"), 'confirmed', 'confirmation state persists after release')
                pg.locator('#toasts button').first.click(); pg.wait_for_timeout(1100)
                cleared = pg.evaluate("() => ({txt:document.querySelector('.ys267-hold-txt')?.textContent||'', toast:document.querySelector('#toasts').innerText, hasRow:!!document.querySelector('#list .row'), state:__YS267.hold.state()})")
                e80.ok('回收站已清空' in cleared['toast'] and cleared['state'] == 'idle' and cleared['txt'] == '清空回收站', 'confirm clears trash and resets hold button: %s' % cleared)
                e80.ok(not cleared['hasRow'], 'trash list is empty after confirm')
                pg.locator('#sidebar .nav-item[data-view="files"]').click(); pg.wait_for_timeout(850)
            check('桌面：长按清空 216×52 按钮 + 外扩 4px 进度环/实时百分比/提前松开回退/1.5s 进入确认/接回原 toast 与撤销', t_hold)
            pg.close(); ctx.close()

            # ── 6. 手机端底栏上浮 + 页面擦除 ────────────────────────────
            ctxm = new_ctx(browser, 390, 844, mobile=True); mp = ctxm.new_page(); wire(mp, 'mobile')
            mp.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(mp)

            def t_mobile():
                tb = mp.evaluate("""() => { const ind=document.querySelector('#tabbar .ys267-tab-ind'); const on=document.querySelector('#tabbar button.is-on'); if(!ind||!on) return null; const ir=ind.getBoundingClientRect(), br=on.getBoundingClientRect(), ic=on.querySelector('svg').getBoundingClientRect(), cs=getComputedStyle(ind); return {info:__YS267.tabbar.info(), ind:{x:ir.x,y:ir.y,w:Math.round(ir.width),h:Math.round(ir.height),bg:cs.backgroundColor}, btnCx:br.x+br.width/2, btnCy:br.y+br.height/2, iconCy:ic.y+ic.height/2, iconTf:getComputedStyle(on.querySelector('svg')).transform, beforeOp:getComputedStyle(on,'::before').opacity, beforeW:getComputedStyle(on,'::before').width, beforeR:getComputedStyle(on,'::before').borderRadius, beforeBg:getComputedStyle(on,'::before').backgroundColor, count:document.querySelectorAll('#tabbar .ys267-tab-ind').length}; }""")
                e80.ok(tb is not None and tb['count'] == 1 and tb['ind']['w'] == 48 and tb['ind']['h'] == 28, 'single shared 48x28 tab indicator: %s' % tb)
                e80.ok(abs(tb['ind']['x'] + 24 - tb['btnCx']) <= 1.5, 'indicator centred on active tab')
                e80.ok(tb['iconTf'] != 'none' and '-16' in tb['iconTf'], 'active tab icon raised 16px: ' + str(tb['iconTf']))
                e80.ok(tb['beforeOp'] == '0' and tb['beforeW'] == '48px' and tb['beforeR'] == '999px', 'old per-tab ::before background hidden but geometry retained for E141')
                e80.ok(tb['ind']['bg'] and '0.08' in tb['ind']['bg'], 'indicator keeps E141 selected tint: ' + str(tb['ind']['bg']))
                mp.screenshot(path=str(SHOTS / '07-mobile-raised-tabbar.png'))
                w0 = mp.evaluate("() => __YS267.wipe.count()")
                mp.locator('#tabbar [data-tab="recent"]').tap(); mp.wait_for_timeout(90)
                wp = mp.evaluate("() => ({active:__YS267.wipe.active(), count:__YS267.wipe.count(), el:!!document.querySelector('.ys267-wipe'), pe:document.querySelector('.ys267-wipe')?getComputedStyle(document.querySelector('.ys267-wipe')).pointerEvents:null})")
                e80.eq(wp['count'], w0 + 1, 'page wipe triggered once on view change')
                e80.ok(wp['active'] and wp['el'] and wp['pe'] == 'none', 'page wipe overlay active and click-through: %s' % wp)
                mp.wait_for_timeout(760)
                wp2 = mp.evaluate("() => ({active:__YS267.wipe.active(), el:!!document.querySelector('.ys267-wipe'), tab:document.querySelector('#tabbar button.is-on')?.dataset.tab, info:__YS267.tabbar.info(), iconTf:getComputedStyle(document.querySelector('#tabbar button.is-on svg')).transform})")
                e80.ok(not wp2['active'] and not wp2['el'] and wp2['tab'] == 'recent' and wp2['info']['index'] == 1, 'page wipe ends and tab indicator follows new active tab: %s' % wp2)
                e80.ok('-16' in wp2['iconTf'], 'new active tab icon raised')
                # tapping second tab again must not retrigger wipe when view same? tap 收藏 changes
                mp.locator('#tabbar [data-tab="star"]').tap(); mp.wait_for_timeout(70)
                e80.eq(mp.evaluate("() => __YS267.wipe.count()"), w0 + 2, 'second distinct view change wipes again')
                mp.wait_for_timeout(850)
            check('手机端：底栏共享胶囊指示块贴合当前格 + 图标上抬 16px + ::before 仅隐透明度保留 E141 几何 + 切换页面擦除覆盖层', t_mobile)
            mp.close(); ctxm.close()

            # ── 7. 登录品牌区：光斑、可变字重、打字机、减弱动效 ──────
            ctxl = new_ctx(browser, auth=False); lp = ctxl.new_page(); wire(lp, 'login')
            lp.goto(srv.base + '/', wait_until='domcontentloaded'); lp.wait_for_timeout(1900)

            def t_login_motion():
                st = lp.evaluate("() => ({login:!!document.querySelector('#e17Gate'), brand:!!document.querySelector('.e57-brand'), bokeh:__YS267.bokeh.count(), paused:__YS267.bokeh.paused(), vis:__YS267.bokeh.visible(), elapsed:__YS267.bokeh.elapsed(), vf:__YS267.variableFont.count(), ty:__YS267.typewriter.info(), spans:document.querySelectorAll('.ys267-type-ch').length, on:document.querySelectorAll('.ys267-type-ch.is-on').length, chords:[...document.querySelectorAll('.ys267-vfh-ch')].slice(0,4).map(c=>c.textContent).join(''), lead:document.querySelector('.e57-lead')?.textContent||''})")
                e80.ok(st['login'] and st['brand'], 'login gate brand present')
                e80.eq(st['bokeh'], 8, '8 bokeh dots created')
                e80.ok(st['vis'] and not st['paused'] and st['elapsed'] > 0, 'bokeh floating and clock running')
                e80.ok(st['vf'] >= 10 and st['ty']['state'] in ('typing', 'done'), 'variable font chars and typewriter initialized')
                e80.eq(st['spans'], len(st['lead']), 'typewriter wraps every lead character')
                # dots blur 8 and transform drift
                bd = lp.evaluate("() => { const d=document.querySelector('.ys267-bokeh i'); const cs=getComputedStyle(d); const r=d.getBoundingClientRect(); return {filt:cs.filter, tf:cs.transform, w:Math.round(r.width), h:Math.round(r.height)}; }")
                e80.ok(bd['filt'] == 'blur(8px)' and 'matrix' in bd['tf'], 'bokeh dots use blur(8px) and translation: %s' % bd)
                # accessible pause button outside aria-hidden, bottom-right of brand
                btn = lp.evaluate("""() => { const b=document.querySelector('.ys267-bokeh-btn'), brand=document.querySelector('.e57-brand'); if(!b||!brand) return null; const r=b.getBoundingClientRect(), br=brand.getBoundingClientRect(); return {name:b.getAttribute('aria-label'), inAria:!!b.closest('[aria-hidden="true"]'), parent:b.parentElement.className, rightGap:Math.round(br.right-r.right), bottomGap:Math.round(br.bottom-r.bottom), w:Math.round(r.width), h:Math.round(r.height), pressed:b.getAttribute('aria-pressed')}; }""")
                e80.ok(btn is not None and not btn['inAria'] and btn['rightGap'] == 16 and btn['bottomGap'] == 16 and btn['w'] == 28, 'pause button accessible, bottom-right 16px of brand: %s' % btn)
                e80.ok(lp.get_by_role('button', name='暂停漂浮光斑').count() == 1, 'pause button has accessible role/name')
                e1 = lp.evaluate("() => __YS267.bokeh.elapsed()")
                lp.locator('.ys267-bokeh-btn').click(); lp.wait_for_timeout(120)
                e2 = lp.evaluate("() => __YS267.bokeh.elapsed()"); lp.wait_for_timeout(360); e3 = lp.evaluate("() => __YS267.bokeh.elapsed()")
                e80.ok(e2 > e1 and abs(e3 - e2) <= 1, f"pause stops bokeh clock ({e1:.0f}->{e2:.0f}->{e3:.0f})")
                e80.ok(lp.evaluate("() => ({paused:__YS267.bokeh.paused(), name:document.querySelector('.ys267-bokeh-btn').getAttribute('aria-label'), pressed:document.querySelector('.ys267-bokeh-btn').getAttribute('aria-pressed')})") == {'paused': True, 'name': '播放漂浮光斑', 'pressed': 'true'}, 'pause button label/aria updates')
                lp.locator('.ys267-bokeh-btn').click(); lp.wait_for_timeout(260)
                e80.ok(not lp.evaluate("() => __YS267.bokeh.paused()"), 'resume restarts bokeh')
                # variable font hover
                hb = lp.locator('.e57-brand-copy h2').bounding_box(); e80.ok(hb is not None, 'brand h2 bounding box')
                lp.mouse.move(hb['x'] + hb['width'] * 0.32, hb['y'] + hb['height'] / 2); lp.wait_for_timeout(520)
                vh = lp.evaluate("() => ({active:__YS267.variableFont.active(), r:__YS267.variableFont.radius, mw:__YS267.variableFont.maxWeight, weights:[...document.querySelectorAll('.ys267-vfh-ch')].map(c=>parseFloat(c.style.fontWeight)||600), tf:[...document.querySelectorAll('.ys267-vfh-ch')].map(c=>c.style.transform).filter(Boolean)})")
                e80.ok(vh['active'] and max(vh['weights']) > 660 and vh['r'] == 70 and vh['mw'] == 720, 'characters near cursor gain variable weight: %s' % vh)
                e80.ok(any('scaleX(1.0' in t for t in vh['tf']), 'characters near cursor scale horizontally')
                lp.mouse.move(4, 4); lp.wait_for_timeout(520)
                vh0 = lp.evaluate("() => ({active:__YS267.variableFont.active(), styled:[...document.querySelectorAll('.ys267-vfh-ch')].filter(c=>c.style.transform).length})")
                e80.eq(vh0, {'active': False, 'styled': 0}, 'variable font resets when pointer leaves')
                lp.screenshot(path=str(SHOTS / '08-login-bokeh-typewriter.png'))
                # typewriter skip
                if lp.evaluate("() => __YS267.typewriter.state()") == 'typing': lp.evaluate("() => __YS267.typewriter.skip()")
                ty = lp.evaluate("() => ({state:__YS267.typewriter.state(), on:document.querySelectorAll('.ys267-type-ch.is-on').length, total:document.querySelectorAll('.ys267-type-ch').length, path:document.querySelector('.ys267-type-cursor')?.className||''})")
                e80.ok(ty['state'] == 'done' and ty['on'] == ty['total'] and 'is-done' in ty['path'], 'typewriter skip reveals all characters and ends cursor: %s' % ty)
                # resize hides pause button on mobile
                lp.set_viewport_size({'width': 390, 'height': 844}); lp.wait_for_timeout(650)
                e80.ok(lp.evaluate("() => { const b=document.querySelector('.ys267-bokeh-btn'); return b ? (b.hidden || getComputedStyle(b).display === 'none') : true; }"), 'pause button hidden when brand hidden on mobile')
                lp.set_viewport_size({'width': 1440, 'height': 900}); lp.wait_for_timeout(600)
                e80.ok(lp.evaluate("() => { const b=document.querySelector('.ys267-bokeh-btn'); return b && !b.hidden && getComputedStyle(b).display !== 'none'; }"), 'pause button returns on desktop resize')
            check('登录品牌区：8 个 blur(8px) 漂浮光斑 + 可访问暂停/播放按钮（品牌右下 16px、不在 aria-hidden 内）+ 可变字重半径 70px/最大 720+scaleX + 打字机逐字与跳过', t_login_motion)
            lp.close(); ctxl.close()

            # ── 8. 减弱动效 ─────────────────────────────────────────────
            ctxr = new_ctx(browser, reduced=True); rp = ctxr.new_page(); wire(rp, 'reduced')
            rp.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(rp)

            def t_reduced_login():
                ctxr2 = new_ctx(browser, reduced=True, auth=False); p2 = ctxr2.new_page(); wire(p2, 'reduced-login')
                p2.goto(srv.base + '/', wait_until='domcontentloaded'); p2.wait_for_timeout(1400)
                rl = p2.evaluate("() => ({bokeh:__YS267.bokeh.count(), paused:__YS267.bokeh.paused(), el1:__YS267.bokeh.elapsed(), btnDis:document.querySelector('.ys267-bokeh-btn')?.disabled, btnName:document.querySelector('.ys267-bokeh-btn')?.getAttribute('aria-label'), vf:__YS267.variableFont.count(), ty:__YS267.typewriter.state(), on:document.querySelectorAll('.ys267-type-ch.is-on').length, total:document.querySelectorAll('.ys267-type-ch').length, cursor:!!document.querySelector('.ys267-type-cursor')})")
                e80.eq(rl['bokeh'], 8, 'reduced: bokeh dots remain but static')
                e80.ok(rl['paused'] and rl['btnDis'], 'reduced: bokeh paused and button disabled')
                p2.wait_for_timeout(600)
                e80.eq(p2.evaluate("() => __YS267.bokeh.elapsed()"), rl['el1'], 'reduced: bokeh clock does not advance')
                e80.eq(rl['vf'], 0, 'reduced: variable-font hover skipped')
                e80.ok(rl['ty'] == 'done' and rl['on'] == rl['total'] and not rl['cursor'], 'reduced: typewriter shows full text instantly, no cursor')
                p2.close(); ctxr2.close()
                rr = rp.evaluate("""() => ({motion:__YS267.motionOn(), quota:document.querySelectorAll('.ys267-quota-seg').length, health:document.querySelectorAll('.ys267-health').length, ftbAnim:document.querySelector('#drawerQA')?getComputedStyle(document.querySelector('#drawerQA')).animationName:null, bokeh:!!document.querySelector('.ys267-bokeh')})""")
                e80.ok(not rr['motion'] and rr['quota'] >= 3 and rr['health'] == 1, 'reduced: app still enhanced statically with quota/health: %s' % rr)
                # accordion: content display none when closed (no height animation)
                rp.locator('#helpBtn, [data-open="help"], .top-actions button[aria-label*="帮助"]').first.click(); rp.wait_for_timeout(500)
                if not rp.locator('.ys267-acc').count():
                    tab = rp.locator('.help-tab[data-v="guide"]')
                    if tab.count(): tab.click(); rp.wait_for_timeout(350)
                acc_red = rp.evaluate("() => { const w=document.querySelector('.ys267-acc-wrap'); const cs=getComputedStyle(w); const q=document.querySelector('.ys267-acc-q'); return {disp:cs.display, q:!!q, h:w?w.getBoundingClientRect().height:0}; }")
                e80.ok(acc_red['q'] and acc_red['disp'] == 'none', 'reduced: closed accordion content display none: %s' % acc_red)
                rp.locator('.ys267-acc-q').nth(0).click(); rp.wait_for_timeout(120)
                acc_red2 = rp.evaluate("() => { const w=document.querySelector('.ys267-acc-wrap'); const cs=getComputedStyle(w); return {disp:cs.display, h:w.getBoundingClientRect().height, exp:document.querySelector('.ys267-acc-h').getAttribute('aria-expanded')}; }")
                e80.ok(acc_red2['disp'] == 'block' and acc_red2['h'] > 20 and acc_red2['exp'] == 'true', 'reduced: open accordion shows instantly: %s' % acc_red2)
                rp.keyboard.press('Escape'); rp.wait_for_timeout(250)
                # drawer: floating toolbar no animation under reduced motion
                rp.locator('#list .row').first.click(); rp.wait_for_timeout(200)
                ft = rp.evaluate("() => ({anim:document.querySelector('#drawerQA')?getComputedStyle(document.querySelector('#drawerQA')).animationName:null, dur:document.querySelector('#drawerQA')?getComputedStyle(document.querySelector('#drawerQA')).animationDuration:null, active:__YS267.floatingToolbar.active()})")
                e80.ok(ft['anim'] == 'none' or ft['dur'] in ('0s', '1e-05s', '0.00001s'), 'reduced: floating toolbar in instantly: %s' % ft)
                rp.keyboard.press('Escape'); rp.wait_for_timeout(200)
            check('减弱动效：登录光斑静止暂停且按钮禁用、可变字重跳过、打字机瞬显、FAQ display 切换、浮动工具条无动画，存储配额/体检仍可用', t_reduced_login)
            rp.close(); ctxr.close()

            # ── 9. 零报错 ────────────────────────────────────────────────
            def t_errors():
                e80.eq(errors, [], 'no pageerror / console error across E167 flows: ' + '; '.join(errors[:5]))
            check('全流程零 pageerror / console error', t_errors)
            browser.close()
    finally:
        srv.stop()

    passed = sum(1 for _, ok, _ in e80.results if ok)
    print(f"\nE167 结果：{passed}/{len(e80.results)} 组通过")
    if passed != len(e80.results):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
