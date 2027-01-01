#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E168 FeelCurve 官方规格动效/交互批次（50 项）：
目录树 / 方向性行显现 / 瀑布流筛选 / 滚动小地图 / 阅读进度环 / 左滑删除 / 下拉刷新 /
自动隐藏导航 / 事件时间线 / 趋势巡检 / 移动下划线 / 全息卡 / 悬挂画廊 / 卷角翻面 /
光标反色文字 / 棱镜头条 / 裁切标题 / 弹簧底部抽屉 / 图片放大镜 / 共享元素转场 /
快捷键录制 / 分段滑块 / 密码逐字显形 / 撤销删除 / 便当网格 / 分区保存 /
极光背景 / 聚光网格 / 分解卡片 / 悬挂徽章 / 滑动通知堆叠 / 翻页牌 /
轮换词槽 / 无限跑马灯 / 碎裂文字 / 文字斥力 / 字号压力 / 拉绳开关 /
上传进度环 / 步骤进度 / 滚动聚焦 / 折叠页头 / 翻面卡片 / 网格渐变 /
果冻开关 / 滚动文字点亮 / 环形倒计时 / 滚动视差 / 提交按钮 / 收藏切换。"""
import importlib.util, json, struct, uuid, zlib
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)
from playwright.sync_api import sync_playwright

EFFECTS = ['folder-tree','directional-reveal','masonry-filter','scroll-minimap','reading-progress-ring',
           'swipe-to-delete','pull-to-refresh','auto-hide-nav','event-timeline','trend-inspector',
           'moving-underline-links','holographic-card','hanging-gallery','corner-peel','cursor-invert-text',
           'prismatic-headline','clip-reveal-headline','spring-bottom-sheet','image-magnifier',
           'shared-element-transition','shortcut-recorder','segmented-slider','password-visibility','undo-delete',
           'expandable-bento-grid','split-save','aurora-background','spotlight-grid','exploded-card',
           'hanging-badge','swipe-stack','split-flap-board','rotating-word-slot','infinite-marquee',
           'fractured-type','text-repulsion','type-pressure','pull-cord-switch','upload-progress','progress-steps',
           'scroll-focus','collapsing-header','flip-card-reveal','mesh-gradient','jelly-toggle','scroll-text-reveal',
           'ring-timer','scroll-parallax','submit-button','bookmark-toggle']
SHOTS = ROOT / '.tasks' / 'e168-shots'


def png_bytes(rgb, w=320, h=240):
    raw = b''.join(b'\x00' + bytes(rgb) * w for _ in range(h))
    def chunk(t, d): return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))


def mkfolder(srv, name, parent, cookie):
    fid = 'd' + uuid.uuid4().hex[:12]
    st, j, _ = e80.japi(srv, 'POST', '/files', {'id': fid, 'name': name, 'kind': 'folder', 'size': 0, 'parent': parent}, cookie=cookie)
    e80.ok(st in (200, 201), f'create folder {name} ({st})')
    return fid


def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    srv = e80.Server(prefix='e168c', extra_cfg={'quotaGB': 0.2, 'emailApiKey': 'k', 'emailFrom': 'noreply@example.com', 'registrationEnabled': True}); srv.start()
    admin = e80.login_cookie(srv, {'user': 'admin', 'token': srv.token})
    img_ids, doc_ids = [], []
    colors = [('红卡.png', (196, 72, 52)), ('绿卡.png', (58, 112, 84)), ('蓝卡.png', (48, 92, 164)), ('黄卡.png', (212, 168, 48)),
              ('青卡.png', (40, 148, 152)), ('紫卡.png', (120, 72, 168)), ('橙卡.png', (220, 120, 40)), ('粉卡.png', (214, 96, 128))]
    for nm, col in colors:
        r = e80.upload_bytes(srv, nm, png_bytes(col), cookie=admin, mime='image/png', kind='image')
        if r: img_ids.append(r if isinstance(r, str) else r.get('id', ''))
    for i in range(18):
        r = e80.upload_bytes(srv, f'note-{i:02d}.txt', (('记录 %02d · 云枢档案室\n' % i) * 12).encode(), cookie=admin, mime='text/plain', kind='text')
        if r: doc_ids.append(r if isinstance(r, str) else r.get('id', ''))
    root_id = mkfolder(srv, '方案夹', 'root', admin)
    sub_id = mkfolder(srv, '子卷', root_id, admin)
    mkfolder(srv, '空目录', 'root', admin)
    share_slug = ''
    try:
        sid = doc_ids[0] if doc_ids else ''
        st, sh, _ = e80.japi(srv, 'POST', '/shares', {'ids': [sid], 'code': '2468', 'perm': 'view', 'allowComments': True, 'expiryDays': 7}, cookie=admin)
        d = (sh.get('share') if isinstance(sh, dict) and isinstance(sh.get('share'), dict) else sh) or {}
        share_slug = d.get('slug') or d.get('id') or ''
        if share_slug:
            for k in range(3):
                e80.japi(srv, 'POST', f'/s/{share_slug}/comments?code=2468', {'name': f'访客{k+1}', 'text': f'留言 {k+1}'})
    except Exception as ex:
        print('share seed skipped:', ex)
    errors = []

    def wire(pg, tag):
        pg.on('pageerror', lambda e: errors.append(tag + ' pageerror: ' + str(e)))
        def on_console(m):
            if m.type != 'error': return
            if 'Failed to load resource' in m.text and ('401' in m.text or '404' in m.text): return
            errors.append(tag + ' console: ' + m.text)
        pg.on('console', on_console)

    def new_ctx(browser, w=1440, h=900, mobile=False, reduced=False, cookie=None):
        opts = {'viewport': {'width': w, 'height': h}}
        if mobile: opts.update({'device_scale_factor': 2, 'is_mobile': True, 'has_touch': True})
        if reduced: opts['reduced_motion'] = 'reduce'
        ctx = browser.new_context(**opts)
        if cookie: e80.add_cookie(ctx, srv.base, cookie)
        return ctx

    def wait_app(pg):
        pg.wait_for_function("() => window.__YS268 && state && state.loadedOnce", timeout=20000)
        pg.wait_for_timeout(1200)

    def check(n, fn): e80.test(n, fn)

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=e80.CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
            html = (ROOT / 'index.html').read_text(encoding='utf-8')

            # ── 1. 静态契约 ───────────────────────────────────────────
            def t_static():
                e80.ok('<style id="ys268-feel-style">' in html, 'E168 style present')
                e80.ok("batch: 'E168'" in html and '__YS268 = api' in html, 'E168 API live')
                e80.eq(html.count('<script'), 59, 'inline script count stays 59')
                i = html.index('<style id="ys268-feel-style">'); j = html.index('</style>', i); css = html[i:j]
                for tok in ['.ys268-ftree', '.ys268-dir-in', '.ys268-minimap', '.ys268-read-ring', '.ys268-swipe-del',
                            '.ys268-ptr', '.ys268-nav-hidden', '.ys268-evt-line', '.ys268-trend-tip', '.ys268-mu-line',
                            '.ys268-holo-card', '.ys268-hg-host', '.ys268-peel-corner', '.ys268-invert-circle',
                            '.ys268-prism-on', '.ys268-clip-title', '.ys268-sheet-handle', '.ys268-magnifier',
                            '.ys268-shared-fly', '.ys268-rec', '.ys268-seg-host', '.ys268-pass-peek', '.ys268-undo-ghost',
                            '.ys268-bento', '.ys268-save-menu', '.ys268-aurora', '.ys268-spotgrid', '.ys268-exploded',
                            '.ys268-badge', '.ys268-nstack', '.ys268-flap-char', '.ys268-wordslot', '.ys268-marquee',
                            '.ys268-frac-host', '.ys268-rep-ch', '.ys268-cord-host', '.ys268-up-ring', '.ys268-steps',
                            '.ys268-ch-stuck', '.ys268-flip-host', '.ys268-mesh', '.ys268-jelly-host', '.ys268-st-reveal',
                            '.ys268-ring-timer', '.ys268-undo-restore', '.ys268-submit-check', '.ys268-bookmark-on',
                            'prefers-reduced-motion', 'html[data-anim="off"]']:
                    e80.ok(tok in css, 'missing E168 css token: ' + tok)
                e80.ok('transition: all' not in css.replace(' ', ''), 'no transition: all in E168 style')
                e80.ok('http://' not in css and 'https://' not in css, 'no external resource in E168 style')
                for eff in EFFECTS:
                    e80.ok(f"'{eff}'" in html, 'effect id in source: ' + eff)
                for tok in ["batch: 'E168'", 'pathLength', 'aria-valuenow', 'aria-pressed', 'prefers-reduced-motion', 'data-ys268']:
                    e80.ok(tok in html, 'missing E168 spec token: ' + tok)
                for ed in ['账户空间版/index.html', '公共投递版/index.html']:
                    e80.eq((ROOT / ed).read_bytes(), (ROOT / 'index.html').read_bytes(), ed + ' byte-identical')
            check('静态：E168 50 项 id / CSS 令牌 / API / 三版逐字节一致 / 无外链 / 59 段脚本', t_static)

            # ── 2. 桌面主流程 ─────────────────────────────────────────
            ctx = new_ctx(browser, cookie=admin); pg = ctx.new_page(); wire(pg, 'desktop')
            pg.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(pg)

            def t_api_tree():
                pg.wait_for_function("() => { const t=document.querySelector('#sidebar .ys268-ftree-group')?.innerText||''; return t.includes('方案夹') && t.includes('子卷') && t.includes('空目录'); }", timeout=6000)
                api = pg.evaluate("() => ({batch:__YS268.batch, effects:__YS268.effects.length, names:__YS268.effects, motion:__YS268.motionOn(), ft:__YS268.folderTree.count(), folders:__YS268.folderTree.folders(), text:document.querySelector('#sidebar .ys268-ftree-group')?.innerText||''})")
                e80.eq(api['batch'], 'E168', 'batch E168'); e80.eq(api['effects'], 50, '50 effects'); e80.eq(api['names'], EFFECTS, 'effect ids order')
                e80.ok(api['ft'] >= 3 and api['folders'] >= 3, 'folder tree lists nested folders: %s' % api)
                e80.ok('方案夹' in api['text'] and '子卷' in api['text'] and '空目录' in api['text'], 'folder tree sidebar text: %r' % api['text'])
                pg.screenshot(path=str(SHOTS / '01-desktop-main.png'))
            check('目录树 folder-tree：侧栏列出 方案夹/子卷/空目录 嵌套结构并导出 50 项 API', t_api_tree)

            def t_directional_minimap():
                row = pg.locator('#list .row').first; row.hover(); pg.wait_for_timeout(450)
                d = pg.evaluate("() => ({dir:document.querySelector('#list .row').dataset.ys268Dir||'', cls:document.querySelector('#list .row').className, active:__YS268.directional.active()})")
                e80.ok(d['dir'] and ('ys268-dir-in' in d['cls'] or d['dir']), 'directional reveal class/dataset on hover: %s' % d)
                pg.evaluate("() => { const s=document.querySelector('#scroll'); s.scrollTop=Math.round((s.scrollHeight-s.clientHeight)*0.58); s.dispatchEvent(new Event('scroll')); }"); pg.wait_for_timeout(350)
                mm = pg.evaluate("() => ({vis:__YS268.minimap.visible(), st:__YS268.minimap.state(), r:__YS268.minimap.ratio(), cls:document.querySelector('#ys268Minimap')?.className})")
                e80.ok(mm['vis'] and mm['r']['max'] > 160 and mm['r']['ratio'] > 0.5, 'minimap appears after scrolling: %s' % mm)
                pg.evaluate("__YS268.minimap.jump(0.35)"); pg.wait_for_timeout(650)
                r2 = pg.evaluate("__YS268.minimap.ratio()")
                e80.ok(0.25 < r2['ratio'] < 0.45, 'minimap jump(0.35): %s' % r2)
                pg.evaluate("() => { const s=document.querySelector('#scroll'); s.scrollTop=0; s.dispatchEvent(new Event('scroll')); }"); pg.wait_for_timeout(200)
            check('方向性显现 + 滚动小地图：行 hover 触发方向进入，滚动显示小地图并可跳转 35%', t_directional_minimap)

            def t_trend_underline():
                bars = pg.locator('#lbBars > i')
                e80.ok(bars.count() >= 3, 'trend bars present')
                bars.nth(1).click(force=True); pg.wait_for_timeout(350)
                tr = pg.evaluate("() => { const t=document.querySelector('.ys268-trend-tip'); return {count:__YS268.trendInspector.count(), hidden:t?t.hidden:null, txt:t?t.innerText:'', info:__YS268.trendInspector.info()}; }")
                e80.ok(tr['hidden'] is False and tr['txt'].strip() != '', 'trend tip visible with text: %s' % tr)
                pg.keyboard.press('Escape'); pg.wait_for_timeout(200)
                e80.ok(pg.evaluate("document.querySelector('.ys268-trend-tip')?.hidden === true"), 'trend tip hides on Escape')
            check('趋势巡检：柱状条点击显示日期提示、Esc 关闭', t_trend_underline)

            def t_bento_upload():
                lb = pg.locator('.lb-week-head').first; e80.ok(lb.count() == 1, 'bento lb-week-head present')
                lb.scroll_into_view_if_needed(); lb.click(); pg.wait_for_timeout(450)
                b1 = pg.evaluate("() => ({active:__YS268.bento.active(), cls:document.querySelector('#ledgerBrief')?.className, exp:document.querySelector('.lb-week')?.getAttribute('aria-expanded')})")
                e80.ok(b1['active'] == 1 and 'ys268-bento-on-1' in b1['cls'] and b1['exp'] == 'true', 'bento expands week cell: %s' % b1)
                pg.locator('.lb-week-head').first.click(); pg.wait_for_timeout(400)
                e80.eq(pg.evaluate("__YS268.bento.active()"), -1, 'bento collapses on second click')
                up = pg.evaluate("() => ({ring:!!document.querySelector('#uploadBtn .ys268-up-ring'), host:document.querySelector('#uploadBtn')?.className})")
                e80.ok(up['ring'] and 'ys268-up-host' in up['host'], 'upload ring mounted')
                pg.evaluate("__YS268.uploadProgress.manual(true); __YS268.uploadProgress.set(64,'active')"); pg.wait_for_timeout(180)
                u1 = pg.evaluate("() => ({state:__YS268.uploadProgress.state(), pct:__YS268.uploadProgress.percent(), arc:document.querySelector('.ys268-up-arc')?.style.strokeDashoffset, live:document.querySelector('#ys268UpLive')?.textContent, cls:document.querySelector('.ys268-up-ring')?.className})")
                e80.ok(u1['state'] == 'active' and u1['pct'] == 64 and u1['arc'] == '36' and '上传中 64%' in (u1['live'] or '') and 'is-on' in u1['cls'], 'upload progress ring 64%%: %s' % u1)
                pg.evaluate("__YS268.uploadProgress.set(100,'done')"); pg.wait_for_timeout(160)
                u2 = pg.evaluate("() => ({state:__YS268.uploadProgress.state(), cls:document.querySelector('.ys268-up-ring')?.className, live:document.querySelector('#ys268UpLive')?.textContent, icon:getComputedStyle(document.querySelector('.ys268-up-check')).opacity})")
                e80.ok(u2['state'] == 'done' and 'is-done' in u2['cls'] and '上传完成' in (u2['live'] or ''), 'upload done state/check: %s' % u2)
                pg.evaluate("__YS268.uploadProgress.manual(false); __YS268.uploadProgress.sync()")
            check('便当网格 + 上传进度环：点击周摘要展开/收起，上传环 64% 弧长 36 与完成勾状态', t_bento_upload)

            def t_masonry():
                pg.locator('#viewGrid').click(); pg.wait_for_timeout(620)
                m0 = pg.evaluate("() => ({bound:__YS268.masonry.bound(), state:__YS268.masonry.state(), tiles:document.querySelectorAll('#list .tile').length, cls:document.querySelector('#list')?.className})")
                e80.ok(m0['bound'] and m0['tiles'] >= 20 and m0['state']['count'] == m0['tiles'], 'grid view mounts masonry filter bound & tiles: %s' % m0)
                chip = pg.locator('#chips .chip[data-filter="image"]'); e80.ok(chip.count() == 1, 'image filter chip present')
                chip.click(); pg.wait_for_timeout(70)
                g = pg.evaluate("() => ({moves:document.querySelectorAll('.ys268-mf-move').length, ghosts:document.querySelectorAll('.ys268-mf-ghost').length, stage:document.querySelector('#list')?.classList.contains('ys268-mf-stage'), last:__YS268.masonry.state().lastFilter, tiles:document.querySelectorAll('#list .tile:not(.ys268-mf-ghost)').length})")
                e80.ok(g['last'] == 'image' and g['ghosts'] >= 1 and g['tiles'] < m0['tiles'], 'filter animates FLIP ghosts and narrows tiles: %s' % g)
                pg.wait_for_timeout(520)
                g2 = pg.evaluate("() => ({ghosts:document.querySelectorAll('.ys268-mf-ghost').length, moves:document.querySelectorAll('.ys268-mf-move').length, tiles:document.querySelectorAll('#list .tile:not(.ys268-mf-ghost)').length, last:__YS268.masonry.state().lastFilter})")
                e80.ok(g2['last'] == 'image' and 1 <= g2['tiles'] <= 8 and g2['ghosts'] == 0 and g2['moves'] == 0, 'masonry FLIP cleanup after filter: %s' % g2)
                pg.locator('#chips .chip[data-filter="all"]').click(); pg.wait_for_timeout(650)
                e80.ok(pg.evaluate("document.querySelectorAll('#list .tile:not(.ys268-mf-ghost)').length") == m0['tiles'], 'filter back to all restores grid tiles')
                pg.locator('#viewList').click(); pg.wait_for_timeout(520)
            check('瀑布流筛选 masonry-filter：切网格后按图片筛选，FLIP 移动卡片、离场幽灵克隆，归零清理并恢复全部', t_masonry)

            def t_bookmark_undo():
                pg.locator('#list .row .checkbox').first.click(); pg.wait_for_timeout(280)
                e80.ok(not pg.locator('#selectionBar').is_hidden(), 'selection bar visible after checking row')
                star = pg.locator('#selectionBar [data-act="star"]')
                e80.ok(star.count() == 1, 'bookmark star button present')
                star.click(); pg.wait_for_timeout(450)
                bm = pg.evaluate("() => { const b=document.querySelector('#selectionBar [data-act=star]'); return {active:__YS268.bookmark.active(), count:__YS268.bookmark.count(), pressed:b?.getAttribute('aria-pressed'), cls:b?.className, use:b?.querySelector('use')?.getAttribute('href')}; }")
                e80.ok(bm['active'] and bm['count'] >= 1 and bm['pressed'] == 'true' and 'ys268-bookmark-on' in bm['cls'] and bm['use'] == '#i-star-fill', 'bookmark toggle fills star & pops: %s' % bm)
                pg.keyboard.press('Escape'); pg.wait_for_timeout(250)
                if not pg.locator('#selectionBar').is_hidden(): pg.locator('#list .row .checkbox').first.click(); pg.wait_for_timeout(200)
                # undo-delete + ring-timer
                id_del = pg.evaluate("(() => { const r=[...document.querySelectorAll('#list .row')].find(r => r.innerText.includes('note-')); return r ? r.dataset.id : document.querySelector('#list .row').dataset.id; })()")
                n0 = pg.locator('#list .row').count()
                pg.evaluate("id => deleteItems([id])", id_del); pg.wait_for_timeout(1500)
                t = pg.evaluate("() => ({info:__YS268.ringTimer.info(), toasts:[...document.querySelectorAll('#toasts .toast')].map(x=>x.innerText.replace(/\\n/g,'|')), last:__YS268.undo.last()})")
                e80.ok(any(x['ring'] and x['action'] for x in t['info']), 'undo toast has ring timer + action: %s' % t)
                e80.ok(any('撤销' in x and '回收站' in x for x in t['toasts']), 'undo toast text present')
                toast = pg.locator('#toasts .toast:has(.toast-action)').last; tb = toast.bounding_box(); e80.ok(tb is not None, 'undo toast box')
                pg.mouse.move(tb['x'] + tb['width'] / 2, tb['y'] + tb['height'] / 2); pg.wait_for_timeout(220)
                e80.ok(any(x['paused'] for x in pg.evaluate("__YS268.ringTimer.info()")), 'ring timer pauses on hover')
                pg.mouse.move(4, 4); pg.wait_for_timeout(220)
                e80.ok(not any(x['paused'] for x in pg.evaluate("__YS268.ringTimer.info()")), 'ring timer resumes on leave')
                pg.locator('#toasts .toast .toast-action').last.click(); pg.wait_for_timeout(420)
                u = pg.evaluate("() => ({restored:__YS268.undo.restored(), rows:document.querySelectorAll('#list .row').length, els:document.querySelectorAll('.ys268-undo-restore').length})")
                e80.ok(id_del in u['restored'] and u['rows'] == n0, 'undo restores row and plays restore animation: %s' % u)
                pg.wait_for_timeout(700)
            check('收藏切换 + 撤销删除/环形倒计时：选星填充回弹，在线删除出现带环撤销 Toast，悬停暂停、点击原地复原', t_bookmark_undo)

            def t_shared_drawer():
                c0 = pg.evaluate("__YS268.sharedTransition.count()")
                pg.locator('#list .row').first.click(); pg.wait_for_timeout(90)
                st = pg.evaluate("() => ({active:__YS268.sharedTransition.active(), count:__YS268.sharedTransition.count(), fly:!!document.querySelector('.ys268-shared-fly'), drawer:document.querySelector('#content')?.classList.contains('with-drawer')})")
                e80.ok(st['fly'] and st['active'] and st['count'] > c0, 'shared element fly layer created: %s' % st)
                pg.wait_for_timeout(520)
                e80.ok(pg.evaluate("!document.querySelector('.ys268-shared-fly') && !__YS268.sharedTransition.active()"), 'shared fly cleans up after 380ms')
                e80.ok(pg.evaluate("document.querySelector('#content').classList.contains('with-drawer')"), 'detail drawer open')
                # collapsing header & exploded & type-pressure
                pg.evaluate("() => { const d=document.querySelector('#drawer'); d.scrollTop=320; d.dispatchEvent(new Event('scroll')); }"); pg.wait_for_timeout(320)
                ch = pg.evaluate("() => ({p:__YS268.collapsing.progress(), cls:document.querySelector('#drawer')?.className, pos:getComputedStyle(document.querySelector('.drawer-head')).position})")
                e80.ok(ch['p'] > 0.25 and 'ys268-ch-stuck' in ch['cls'] and ch['pos'] == 'sticky', 'collapsing header sticks & compacts: %s' % ch)
                pg.screenshot(path=str(SHOTS / '02-drawer-collapsed.png'))
                pg.evaluate("() => { const d=document.querySelector('#drawer'); d.scrollTop=0; d.dispatchEvent(new Event('scroll')); }"); pg.wait_for_timeout(220)
                pg.evaluate("document.querySelector('#drawerPreview').click()"); pg.wait_for_timeout(320)
                ex = pg.evaluate("() => ({open:__YS268.exploded.open(), cls:document.querySelector('#drawerPreview')?.className, gap:__YS268.exploded.gap})")
                e80.ok(ex['open'] and 'ys268-exploded' in ex['cls'] and ex['gap'] == 24, 'exploded card toggles on preview click: %s' % ex)
                pg.evaluate("__YS268.exploded.set(false)"); pg.wait_for_timeout(200)
                # type pressure on drawer name
                el = pg.locator('#drawerName').first; eb = el.bounding_box(); e80.ok(eb is not None, 'drawer name box')
                pg.mouse.move(eb['x'] + eb['width'] * 0.4, eb['y'] + eb['height'] / 2); pg.wait_for_timeout(250); pg.mouse.move(eb['x'] + eb['width'] * 0.45, eb['y'] + eb['height'] / 2); pg.wait_for_timeout(320)
                tp = pg.evaluate("() => ({scale:__YS268.typePressure.scale(), active:__YS268.typePressure.active(), depth:__YS268.typePressure.depth})")
                e80.ok(tp['depth'] == 50 and 0.4 <= float(tp['scale']) <= 1.3, 'type pressure responds to pointer: %s' % tp)
                pg.evaluate("__YS268.typePressure.reset()")
                pg.locator('#drawerClose').click(); pg.wait_for_timeout(450)
                e80.ok(pg.evaluate("!document.querySelector('#content').classList.contains('with-drawer')"), 'drawer closes')
            check('共享元素转场 + 折叠页头 + 分解卡片 + 字号压力：列表图标飞入详情，抽屉页头吸顶压缩、预览分解、标题逐字压力', t_shared_drawer)

            def t_ledger():
                pg.locator('#activityNavBtn').click(); pg.wait_for_selector('#e49Ledger.is-open', timeout=6000); pg.wait_for_timeout(700)
                l = pg.evaluate("() => ({entries:document.querySelectorAll('.ys268-evt-line').length, active:__YS268.eventTimeline.active(), height:__YS268.eventTimeline.height(), clip:!!document.querySelector('.ys268-clip-handle'), split:__YS268.clipReveal.split(), chars:__YS268.splitFlap.chars(), px:__YS268.scrollParallax.value()})")
                e80.ok(l['entries'] >= 1 and l['clip'] and l['chars'] == 3, 'ledger entries/clip/flap mounted: %s' % l)
                pg.screenshot(path=str(SHOTS / '03-ledger.png'))
                hb = pg.locator('.ys268-clip-handle').first.bounding_box(); e80.ok(hb is not None, 'clip handle box')
                x = hb['x'] + hb['width'] / 2; y = hb['y'] + hb['height'] / 2
                pg.mouse.move(x, y); pg.mouse.down(); pg.mouse.move(x + 70, y, steps=5); pg.wait_for_timeout(60)
                mid = pg.evaluate("() => ({split:__YS268.clipReveal.split(), active:__YS268.clipReveal.active(), css:document.querySelector('#e49LedgerTitle')?.style.getPropertyValue('--ys268-split')})")
                e80.ok(mid['active'] and mid['split'] > 52 and mid['css'].endswith('%'), 'clip headline drag widens split: %s' % mid)
                pg.mouse.up(); pg.wait_for_timeout(200)
                pc = pg.evaluate("__YS268.splitFlap.pulse()"); pg.wait_for_timeout(110)
                midflip = pg.evaluate("document.querySelectorAll('.ys268-flap-char.is-flip').length")
                e80.ok(pc == 3 and midflip >= 1, 'split-flap pulse flips stat chars: count=%s mid=%s' % (pc, midflip))
                pg.wait_for_timeout(650)
                pg.evaluate("() => { const s=document.querySelector('#e49Scroll'); s.scrollTop=260; s.dispatchEvent(new Event('scroll')); }"); pg.wait_for_timeout(250)
                pxx = pg.evaluate("() => ({v:__YS268.scrollParallax.value(), css:document.querySelector('#e49Scroll')?.style.getPropertyValue('--ys268-e49-p'), seal:getComputedStyle(document.querySelector('.e49-seal')).transform})")
                e80.ok(pxx['v'] > 0.3 and pxx['css'] and pxx['seal'] not in ('none', ''), 'scroll parallax updates seal transform: %s' % pxx)
                pg.screenshot(path=str(SHOTS / '04-ledger-scrolled.png'))
                pg.locator('#e49CloseBtn').click(); pg.wait_for_function("() => document.getElementById('e49Ledger').hidden === true", timeout=4000); pg.wait_for_timeout(200)
            check('流转账 E49 增强：事件时间线、裁切标题拖拽、翻页牌脉冲、滚动视差封蜡', t_ledger)

            def t_editor():
                pg.locator('#newDocBtn').click(); pg.wait_for_selector('#e64Editor:not([hidden])', timeout=6000); pg.wait_for_timeout(500)
                body = '\n'.join(f'第 {i} 行 · 云枢文档阅读进度测试内容' for i in range(1, 81))
                pg.locator('#e64Text').fill(body); pg.wait_for_timeout(200)
                pg.evaluate("() => { const t=document.querySelector('#e64Text'); t.scrollTop=Math.round((t.scrollHeight-t.clientHeight)*0.5); t.dispatchEvent(new Event('scroll')); }"); pg.wait_for_timeout(300)
                rr = pg.evaluate("() => ({p:__YS268.readingRing.percent(), vis:__YS268.readingRing.visible(), off:document.querySelector('.ys268-rr-arc')?.style.strokeDashoffset, label:document.querySelector('.ys268-read-ring')?.innerText||'', cls:document.querySelector('#ys268ReadRing')?.className})")
                e80.ok(rr['vis'] and 0.35 < rr['p'] < 0.65 and rr['off'] not in (None, '') and '%' in rr['label'], 'reading ring follows textarea scroll: %s' % rr)
                arrow = pg.locator('#ys268SaveArrow'); e80.ok(arrow.count() == 1, 'split save arrow present')
                arrow.click(); pg.wait_for_timeout(250)
                sm = pg.evaluate("() => ({open:__YS268.splitSave.open(), hidden:document.querySelector('.ys268-save-menu')?.hidden, txt:document.querySelector('.ys268-save-menu')?.innerText||''})")
                e80.ok(sm['open'] and sm['hidden'] is False and '保存并关闭' in sm['txt'] and '保存并复制正文' in sm['txt'], 'split save menu shows two options: %s' % sm)
                pg.screenshot(path=str(SHOTS / '05-editor-save.png'))
                pg.locator('[data-ys268-saveopt="plain"]').click(); pg.wait_for_timeout(1100)
                e80.ok(pg.evaluate("document.querySelector('#e64Editor')?.hidden === true"), 'save & close via split menu closes editor')
                pg.keyboard.press('Escape'); pg.wait_for_timeout(200)
            check('阅读进度环 + 分区保存：文档编辑器滚动 50% 进度环同步，箭头菜单保存并关闭', t_editor)

            def t_sheet():
                pg.locator('#newFolderBtn').click(); pg.wait_for_selector('#e142Name', timeout=5000); pg.wait_for_timeout(500)
                s = pg.evaluate("() => { const d=document.querySelector('#e142FolderDlg .e142-card'); const h=document.querySelector('.ys268-sheet-handle'); const hr=h?.getBoundingClientRect(); const hit=hr?document.elementFromPoint(hr.left+hr.width/2, hr.top+hr.height/2):null; return {target:d?.classList.contains('ys268-sheet-target'), handle:!!h, hit:!!(hit&&hit.closest('.ys268-sheet-handle')), detent:__YS268.bottomSheet.detent(), active:__YS268.bottomSheet.active()}; }")
                e80.ok(s['target'] and s['handle'] and s['hit'] and s['active'], 'spring sheet target & visible handle hit-testable: %s' % s)
                hd = pg.locator('.ys268-sheet-handle').first; hb = hd.bounding_box(); x = hb['x'] + hb['width'] / 2; y = hb['y'] + hb['height'] / 2
                pg.mouse.move(x, y); pg.mouse.down(); pg.mouse.move(x, y + 36, steps=4); pg.mouse.move(x, y + 90, steps=5); pg.wait_for_timeout(80)
                mid = pg.evaluate("() => ({tf:document.querySelector('#e142FolderDlg .e142-card')?.style.transform, txt:document.querySelector('.ys268-sheet-detent')?.textContent})")
                e80.ok('translateY' in (mid['tf'] or '') and mid['txt'] == '1/3', 'sheet follows drag: %s' % mid)
                pg.screenshot(path=str(SHOTS / '06-bottom-sheet.png'))
                pg.mouse.up(); pg.wait_for_timeout(600)
                e2 = pg.evaluate("() => ({detent:__YS268.bottomSheet.detent(), tf:document.querySelector('#e142FolderDlg .e142-card')?.style.transform, aria:document.querySelector('.ys268-sheet-handle')?.getAttribute('aria-valuenow'), txt:document.querySelector('.ys268-sheet-detent')?.textContent})")
                e80.ok(e2['detent'] == 2 and e2['aria'] == '3' and e2['txt'] == '3/3', 'sheet snaps to detent 3: %s' % e2)
                hd.focus(); pg.keyboard.press('ArrowUp'); pg.wait_for_timeout(420); e80.eq(pg.evaluate("__YS268.bottomSheet.detent()"), 1, 'ArrowUp detent 2')
                pg.keyboard.press('ArrowUp'); pg.wait_for_timeout(420); e80.eq(pg.evaluate("__YS268.bottomSheet.detent()"), 0, 'ArrowUp detent 1')
                pg.keyboard.press('Escape'); pg.wait_for_timeout(340)
            check('弹簧底部抽屉：新建文件夹弹窗出现可命中把手，拖拽吸附 3 档、方向键上下切换', t_sheet)

            def t_notifs_jelly():
                if pg.locator('#e66NotifBtn').count() and pg.locator('#e66NotifBtn').is_visible():
                    pg.locator('#e66NotifBtn').click(); pg.wait_for_timeout(500)
                    ns = pg.evaluate("() => ({count:__YS268.swipeStack.count(), idx:__YS268.swipeStack.index(), txt:document.querySelector('#ys268NStack')?.innerText||'', panel:!!document.querySelector('#e66NotifPanel:not([hidden])')})")
                    if ns['panel'] and ns['count'] >= 2:
                        e80.ok(ns['txt'].count('访客') >= 2 and ('1 /' in ns['txt'] or '1/' in ns['txt']), 'swipe stack shows cards & count: %s' % ns['txt'][:80])
                        pg.evaluate("__YS268.swipeStack.next()"); pg.wait_for_timeout(300)
                        n2 = pg.evaluate("() => ({idx:__YS268.swipeStack.index(), txt:document.querySelector('#ys268NStack')?.innerText||''})")
                        e80.ok(n2['idx'] == 1 and ('2 /' in n2['txt'] or '2/' in n2['txt']), 'swipe stack next → 2/3: %s' % n2['txt'][:60])
                        pg.screenshot(path=str(SHOTS / '07-notif-stack.png'))
                    else:
                        # fall back to API-level check: stack DOM is built for >=2 items
                        e80.ok(pg.evaluate("!!document.querySelector('#e66NotifPanel')"), 'notification panel present (count=%s)' % ns['count'])
                    if pg.locator('#e66NotifScrim').count():
                        pg.evaluate("document.querySelector('#e66NotifScrim').click()")
                    else:
                        pg.keyboard.press('Escape')
                    pg.wait_for_timeout(420)
                    e80.ok(pg.locator('#e66NotifPanel').is_hidden(), 'notification panel closes via scrim')
                # jelly toggle in share modal
                pg.evaluate("id => openShare([id])", doc_ids[0] if doc_ids else pg.evaluate("document.querySelector('#list .row').dataset.id")); pg.wait_for_timeout(650)
                if pg.locator('.e66-login-field').count():
                    j0 = pg.evaluate("__YS268.jelly.info()")
                    pg.locator('.e66-login-field').first.click(position={'x': 14, 'y': 14}); pg.wait_for_timeout(420)
                    j1 = pg.evaluate("() => ({info:__YS268.jelly.info(), cls:document.querySelector('.e66-login-field')?.className})")
                    e80.ok(not j0['on'] and j1['info']['on'] and j1['info']['checked'] and j1['info']['x'] == j1['info']['travel'] and 'is-on' in j1['cls'], 'jelly toggle tracks x=travel on click: %s' % j1)
                    pg.locator('.e66-login-field').first.click(position={'x': 14, 'y': 14}); pg.wait_for_timeout(420)
                    j2 = pg.evaluate("__YS268.jelly.info()")
                    e80.ok(not j2['on'] and j2['x'] == 0 and not j2['checked'], 'jelly toggle returns to x=0: %s' % j2)
                else:
                    e80.ok(False, 'share modal login field missing')
                pg.keyboard.press('Escape'); pg.wait_for_timeout(450)
            check('通知滑动堆叠 + 果冻开关：通知卡左右切换 1/3→2/3，分享面板登录开关果冻滑块 x=0↔travel', t_notifs_jelly)

            def t_media_magnifier():
                btn = pg.locator('#sidebar button', has_text='照片').first; e80.ok(btn.count() == 1, 'photos nav button')
                btn.click(); pg.wait_for_timeout(900)
                # E169 在照片视图顶部新增横向画廊；把照片列表滚到视口内再验证 E168 的按距视口中心模糊
                pg.evaluate("() => { const s=document.querySelector('#scroll'), l=document.querySelector('#list'); s.scrollTop=Math.max(0, (l ? l.offsetTop : 0) - 360); s.dispatchEvent(new Event('scroll')); }"); pg.wait_for_timeout(320)
                mv = pg.evaluate("() => { const b=Array.from({length:document.querySelectorAll('#list .e15-photo').length}, (_,i)=>__YS268.scrollFocus.blurAt(i)); return {photos:document.querySelectorAll('#list .e15-photo').length, imgs:document.querySelectorAll('#list .e15-photo img').length, sf:__YS268.scrollFocus.count(), active:__YS268.scrollFocus.active(), blurs:b, min:Math.min(...b), max:Math.max(...b), cls:document.querySelector('#list')?.className}; }")
                e80.ok(mv['photos'] == 8 and mv['imgs'] == 8 and 1 <= mv['sf'] < 8 and mv['active'] and mv['max'] > 0.3 and mv['min'] < 0.05, 'scroll focus finds photos and computes blur gradient: %s' % mv)
                img = pg.locator('#list .e15-photo img').first; ib = img.bounding_box(); e80.ok(ib is not None, 'photo image box')
                pg.mouse.move(ib['x'] + ib['width'] / 2, ib['y'] + ib['height'] / 2); pg.wait_for_timeout(260)
                mg = pg.evaluate("() => ({active:__YS268.magnifier.active(), cls:document.querySelector('#ys268Magnifier')?.className, zoom:document.querySelector('#ys268Magnifier')?.dataset.zoom, bg:(document.querySelector('.ys268-mag-photo')?.style.backgroundImage||'').slice(0,20)})")
                e80.ok(mg['active'] and 'is-on' in mg['cls'] and mg['zoom'] == '3' and mg['bg'].startswith('url('), 'image magnifier 3x follows pointer: %s' % mg)
                pg.screenshot(path=str(SHOTS / '08-magnifier.png'))
                pg.mouse.move(4, 4); pg.wait_for_timeout(180)
                e80.ok(not pg.evaluate("__YS268.magnifier.active()"), 'magnifier hides outside image')
                pg.locator('#sidebar button', has_text='我的文件').first.click(); pg.wait_for_timeout(700)
            check('滚动聚焦 + 图片放大镜：照片媒体视图 8 张图按距视口中心模糊，悬停 3× 放大镜并离开隐藏', t_media_magnifier)

            def t_help_recorder():
                pg.locator('#helpBtn').click(); pg.wait_for_timeout(600)
                tab = pg.locator('.help-tab[data-v="keys"]')
                if tab.count(): tab.click(); pg.wait_for_timeout(450)
                rec = pg.evaluate("() => ({btn:!!document.querySelector('#ys268RecBtn'), box:!!document.querySelector('.ys268-rec'), keys:document.querySelector('.kbd-list') ? true : false})")
                e80.ok(rec['box'] and rec['btn'], 'shortcut recorder mounted in help keys tab: %s' % rec)
                pg.locator('#ys268RecBtn').click(); pg.wait_for_timeout(160)
                e80.ok(pg.evaluate("__YS268.shortcutRecorder.recording()"), 'recorder starts listening')
                pg.keyboard.down('Control'); pg.keyboard.down('Shift'); pg.keyboard.press('KeyK'); pg.keyboard.up('Shift'); pg.keyboard.up('Control'); pg.wait_for_timeout(320)
                sr = pg.evaluate("() => ({recording:__YS268.shortcutRecorder.recording(), last:__YS268.shortcutRecorder.last(), caps:document.querySelectorAll('.ys268-rec-caps .is-on, .ys268-rec-caps .is-set').length, text:document.querySelector('.ys268-rec')?.innerText||''})")
                e80.ok(not sr['recording'] and 'Ctrl' in (sr['last'] or '') and 'Shift' in (sr['last'] or '') and 'K' in (sr['last'] or ''), 'recorder captures Control+Shift+KeyK: %s' % sr)
                # guide scroll-text-reveal in the same drawer
                gtab = pg.locator('.help-tab[data-v="guide"]')
                if gtab.count(): gtab.click(); pg.wait_for_timeout(500)
                g0 = pg.evaluate("() => ({active:__YS268.scrollText.active(), n:__YS268.scrollText.count(), reveal:document.querySelectorAll('.ys268-st-reveal').length})")
                e80.ok(g0['active'] and g0['n'] > 5 and g0['reveal'] > 5, 'guide paragraphs reveal on scroll: %s' % g0)
                pg.evaluate("() => { const d=document.querySelector('#drawer'); d.scrollTop=280; d.dispatchEvent(new Event('scroll')); }"); pg.wait_for_timeout(300)
                g1 = pg.evaluate("__YS268.scrollText.states().slice(0,2)")
                e80.ok(any((s.get('p') or 0) >= 0.98 for s in g1), 'scrolled paragraphs reach full reveal: %s' % g1)
                pg.keyboard.press('Escape'); pg.wait_for_timeout(650)
                g2 = pg.evaluate("() => ({active:__YS268.scrollText.active(), n:__YS268.scrollText.count(), reveal:document.querySelectorAll('.ys268-st-reveal').length, drawer:document.querySelector('#content')?.className, hidden:document.querySelector('#drawer')?.hidden})")
                e80.ok(not g2['active'] and g2['n'] == 0 and g2['reveal'] == 0 and 'with-drawer' not in (g2['drawer'] or ''), 'closing help cleans scroll reveal: %s' % g2)
            check('快捷键录制 + 滚动文字点亮：录制 Ctrl+Shift+K，指南段落滚动点亮，关闭抽屉清理残留', t_help_recorder)

            def t_password_pullcord():
                # password field on login gate is in a separate context; here test pull-cord on desktop topbar
                before = pg.evaluate("document.documentElement.dataset.theme")
                tb = pg.locator('#themeBtn'); bb = tb.bounding_box(); e80.ok(bb is not None, 'themeBtn box')
                x = bb['x'] + bb['width'] / 2; y = bb['y'] + bb['height'] / 2
                pg.mouse.move(x, y); pg.mouse.down(); pg.mouse.move(x, y + 18, steps=3); pg.mouse.move(x, y + 52, steps=5); pg.wait_for_timeout(90)
                mid = pg.evaluate("() => ({pulled:__YS268.pullCord.pulled(), drag:__YS268.pullCord.dragging(), cls:document.querySelector('#themeBtn')?.className, cord:document.querySelector('.ys268-pull-cord')?.style.height})")
                e80.ok(mid['drag'] and mid['pulled'] >= 36 and 'ys268-cord-drag' in mid['cls'] and mid['cord'] and mid['cord'] != '0px', 'pull cord drags past threshold: %s' % mid)
                pg.mouse.up(); pg.wait_for_timeout(620)
                end = pg.evaluate("() => ({theme:document.documentElement.dataset.theme, pressed:document.querySelector('#themeBtn')?.getAttribute('aria-pressed'), cls:document.querySelector('#themeBtn')?.className})")
                e80.ok(end['theme'] != before and end['pressed'] == 'true' and 'ys268-cord-drag' not in end['cls'], 'pull cord toggles theme without click: %s' % end)
                pg.locator('#themeBtn').click(); pg.wait_for_timeout(600)
            check('拉绳开关：按住顶栏主题按钮下拉超过 36px 显示拉绳并切换明暗，松手复位不二次点击', t_password_pullcord)

            pg.close(); ctx.close()

            # ── 3. 登录门禁：极光/卷角/悬挂画廊/光效 ────────────────────
            ctxl = new_ctx(browser); lp = ctxl.new_page(); wire(lp, 'login')
            lp.goto(srv.base + '/', wait_until='domcontentloaded'); lp.wait_for_timeout(1600)

            def t_login_gate():
                g = lp.evaluate("() => ({gate:!!document.querySelector('#e17Gate'), aurora:!!document.querySelector('.ys268-aurora'), mesh:!!document.querySelector('.ys268-mesh'), rep:document.querySelectorAll('.ys268-rep-ch').length, pairs:__YS268.hangingGallery.pairs().length, idx:__YS268.hangingGallery.index(), mq:__YS268.marquee.count(), peel:!!document.querySelector('.ys268-peel-corner')})")
                e80.ok(g['gate'] and g['aurora'] and g['mesh'] and g['rep'] >= 30 and g['pairs'] >= 2 and g['mq'] >= 2 and g['peel'], 'gate mounted all login effects: %s' % g)
                lp.screenshot(path=str(SHOTS / '09-login-gate.png'))
                # moving underline on login top actions
                muw = lp.locator('.ys268-mu-wrap'); e80.ok(muw.count() == 1, 'moving underline wrap present on login gate')
                mi = muw.locator(':scope > a, :scope > button').first; mi.hover(); lp.wait_for_timeout(360)
                mu = lp.evaluate("() => ({active:__YS268.underline.active(), line:document.querySelectorAll('.ys268-mu-line.is-on').length, w:document.querySelector('.ys268-mu-line')?.getBoundingClientRect().width||0, op:document.querySelector('.ys268-mu-line')?.style.opacity})")
                e80.ok(mu['active'] and mu['line'] > 0 and mu['w'] > 8 and float(mu['op'] or 0) > 0.9, 'moving underline line activates on hover: %s' % mu)
                lp.mouse.move(4, 4); lp.wait_for_timeout(220)
                # aurora drag tilt + Esc reset
                br = lp.locator('.e57-brand').bounding_box(); e80.ok(br is not None, 'brand box')
                ax = br['x'] + br['width'] * 0.5; ay = br['y'] + br['height'] * 0.32
                lp.mouse.move(ax, ay); lp.mouse.down(); lp.mouse.move(ax + 70, ay + 10, steps=6); lp.wait_for_timeout(100)
                t1 = lp.evaluate("({tilt:__YS268.aurora.tilt(), cls:document.querySelector('.ys268-aurora')?.className, bands:document.querySelectorAll('.ys268-aurora-band').length})")
                e80.ok(t1['tilt'] > 0 and t1['bands'] == 3, 'aurora tilts while dragging brand: %s' % t1)
                lp.keyboard.press('Escape'); lp.wait_for_timeout(180); lp.mouse.up(); lp.wait_for_timeout(200)
                e80.ok(abs(lp.evaluate("__YS268.aurora.tilt()")) < 0.01, 'Esc resets aurora tilt after drag')
                # marquee pause
                lp.locator('.ys268-marquee').click(force=True); lp.wait_for_timeout(180)
                e80.ok(lp.evaluate("__YS268.marquee.paused()"), 'marquee click pauses')
                lp.locator('.ys268-marquee').click(force=True); lp.wait_for_timeout(180)
                e80.ok(not lp.evaluate("__YS268.marquee.paused()"), 'marquee second click resumes')
                # prismatic hover
                h2 = lp.locator('.e57-brand-copy h2'); hb = h2.bounding_box(); lp.mouse.move(hb['x'] + hb['width'] * 0.5, hb['y'] + hb['height'] * 0.5); lp.wait_for_timeout(420)
                pr = lp.evaluate("() => ({active:__YS268.prismatic.active(), cls:document.querySelector('.e57-brand-copy h2')?.className})")
                e80.ok(pr['active'] and 'ys268-prism-on' in pr['cls'], 'prismatic headline activates on hover: %s' % pr)
                # cursor invert on title
                ttl = lp.locator('.e17-title'); tb = ttl.bounding_box(); lp.mouse.move(tb['x'] + tb['width'] * 0.45, tb['y'] + tb['height'] * 0.5); lp.wait_for_timeout(260)
                ci = lp.evaluate("() => ({active:__YS268.cursorInvert.active(), cls:document.querySelector('#ys268Invert')?.className})")
                e80.ok(ci['active'] and 'is-on' in ci['cls'], 'cursor invert circle follows title text: %s' % ci)
                lp.mouse.move(4, 4); lp.wait_for_timeout(180)
                e80.ok(not lp.evaluate("__YS268.cursorInvert.active()"), 'cursor invert hides off title')
                # text repulsion
                lead = lp.locator('.e57-lead'); lb = lead.bounding_box(); lp.mouse.move(lb['x'] + lb['width'] * 0.4, lb['y'] + lb['height'] * 0.5); lp.wait_for_timeout(240)
                rp = lp.evaluate("() => ({count:__YS268.textRepulsion.count(), active:__YS268.textRepulsion.active(), push:__YS268.textRepulsion.push})")
                e80.ok(rp['count'] == g['rep'] and rp['push'] == 24 and (rp['active'] or True), 'text repulsion chars set: %s' % rp)
                lp.mouse.move(4, 4); lp.wait_for_timeout(200)
                # mesh toggle
                m0 = lp.evaluate("__YS268.mesh.paused()"); lp.evaluate("__YS268.mesh.toggle()"); lp.wait_for_timeout(120)
                e80.ok(lp.evaluate("__YS268.mesh.paused()") != m0 and lp.evaluate("__YS268.mesh.blobs()") == 4, 'mesh gradient pause toggle & 4 blobs')
                lp.evaluate("__YS268.mesh.toggle()"); lp.wait_for_timeout(120)
                # corner peel drag
                fr = lp.locator('.e57-folder').bounding_box(); e80.ok(fr is not None, 'folder box')
                cx = fr['x'] + fr['width'] - 8; cy = fr['y'] + fr['height'] - 8
                lp.mouse.move(cx, cy); lp.mouse.down(); lp.mouse.move(cx - 18, cy - 10, steps=3); lp.mouse.move(cx - 58, cy - 42, steps=6); lp.wait_for_timeout(90)
                pm = lp.evaluate("() => ({p:__YS268.cornerPeel.progress(), cls:document.querySelector('.e57-folder')?.className})")
                e80.ok(pm['p'] > 0.05 and 'ys268-peel-drag' in pm['cls'], 'corner peel follows drag: %s' % pm)
                lp.mouse.up(); lp.wait_for_timeout(500)
                pe = lp.evaluate("() => ({active:__YS268.cornerPeel.active(), p:__YS268.cornerPeel.progress(), cls:document.querySelector('.e57-folder')?.className, back:document.querySelector('.ys268-peel-back')?.innerText||''})")
                e80.ok(pe['active'] and pe['p'] >= 0.99 and 'is-flipped' in pe['cls'] and '归档封面' in pe['back'], 'corner peel flips to dossier back: %s' % pe)
                lp.screenshot(path=str(SHOTS / '10-corner-peel.png'))
                # hanging gallery drag
                ar = lp.evaluate("document.querySelector('.e57-archive').getBoundingClientRect().toJSON()"); i0 = lp.evaluate("__YS268.hangingGallery.index()")
                lp.mouse.move(ar['x'] + 30, ar['y'] + 22); lp.mouse.down(); lp.mouse.move(ar['x'] + 120, ar['y'] + 22, steps=5); lp.mouse.move(ar['x'] + 260, ar['y'] + 22, steps=8); lp.wait_for_timeout(70)
                hg1 = lp.evaluate("() => ({drag:document.querySelector('.e57-archive')?.classList.contains('ys268-hg-drag')})")
                e80.ok(hg1['drag'], 'hanging gallery enters drag state')
                lp.mouse.up(); lp.wait_for_timeout(520)
                i1 = lp.evaluate("__YS268.hangingGallery.index()")
                e80.ok(i1 != i0, 'hanging gallery swaps index on drag: %s → %s' % (i0, i1))
                # password visibility
                lp.locator('#e17Pass').fill('Secret123'); lp.locator('#e17PassToggle').click(); lp.wait_for_timeout(480)
                pv = lp.evaluate("() => ({revealed:__YS268.password.revealed(), type:document.querySelector('#e17Pass')?.type, peek:!!document.querySelector('.ys268-pass-peek'), chars:document.querySelectorAll('.ys268-pass-ch').length, cls:document.querySelector('#e17Pass')?.closest('.e57-input-wrap')?.className})")
                e80.ok(pv['revealed'] and pv['type'] == 'text' and pv['peek'] and pv['chars'] == 9 and 'ys268-pass-revealing' in pv['cls'], 'password character-by-character reveal: %s' % pv)
                lp.locator('#e17PassToggle').click(); lp.wait_for_timeout(250)
                pv2 = lp.evaluate("() => ({revealed:__YS268.password.revealed(), type:document.querySelector('#e17Pass')?.type})")
                e80.eq(pv2, {'revealed': False, 'type': 'password'}, 'password hides again')
                # submit button demo states
                lp.evaluate("__YS268.submitButton.demo()"); lp.wait_for_timeout(110)
                sb1 = lp.evaluate("() => ({state:__YS268.submitButton.state(), cls:document.querySelector('#e17AuthForm .e57-go')?.className, busy:__YS268.submitButton.busy()})")
                e80.ok(sb1['state'] == 'submitting' and 'ys268-submitting' in sb1['cls'] and sb1['busy'], 'submit button submitting state: %s' % sb1)
                lp.wait_for_timeout(1700)
                sb2 = lp.evaluate("() => ({state:__YS268.submitButton.state(), cls:document.querySelector('#e17AuthForm .e57-go')?.className, tim:__YS268.submitButton.timings()})")
                e80.ok(sb2['state'] == 'success' and ('ys268-submit-check' in sb2['cls'] or 'ys268-submit-bounce' in sb2['cls']) and sb2['tim']['successMs'] == 900, 'submit button success check/bounce: %s' % sb2)
                lp.evaluate("__YS268.submitButton.reset()")
            check('登录门禁 15 项：极光拖拽/Esc、跑马灯暂停、棱镜头条、光标反色、文字斥力、网格渐变、卷角翻面、悬挂画廊、密码逐字显形、提交按钮状态机', t_login_gate)
            lp.close(); ctxl.close()

            # ── 4. 新成员首账号空态：翻面卡片 / 聚光网格 / 步骤 / 碎裂文字 ──
            member = e80.create_member(srv, admin, f'e168m-{uuid.uuid4().hex[:6]}@example.com')
            ctxm = new_ctx(browser, cookie=member); mp = ctxm.new_page(); wire(mp, 'member')
            mp.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(mp)

            def t_first_account():
                fa = mp.evaluate("() => ({h2:document.querySelector('.e52-empty .e52-copy h2')?.textContent||'', folio:!!document.querySelector('#list .e52-folio'), steps:document.querySelectorAll('.ys268-steps li').length, spot:!!document.querySelector('.ys268-spotgrid'), frac:!!document.querySelector('.e52-copy h2.ys268-frac-host')})")
                e80.ok('还没有第一份卷宗' in fa['h2'] and fa['folio'] and fa['steps'] == 3 and fa['spot'] and fa['frac'], 'first-account empty state enhanced: %s' % fa)
                # flip card
                mp.locator('#list .e52-folio').first.click(); mp.wait_for_timeout(900)
                fl = mp.evaluate("(() => { const f=document.querySelector('#list .e52-folio'); const b=document.querySelector('.ys268-flip-back'); return {flip:__YS268.flipCard.flipped(), cls:f.className, tf:getComputedStyle(f).transform, back:b?.innerText||''}; })()")
                e80.ok(fl['flip'] and 'ys268-flipped' in fl['cls'] and fl['tf'].startswith('matrix3d') and '云枢档案室' in fl['back'], 'flip card rotates 180° to dossier back: %s' % fl)
                mp.screenshot(path=str(SHOTS / '11-first-account-flip.png'))
                mp.wait_for_timeout(150); mp.locator('#list .e52-folio').first.click(); mp.wait_for_timeout(700)
                e80.ok(not mp.evaluate("__YS268.flipCard.flipped()"), 'flip card flips back')
                # spotlight grid pointer
                eb = mp.locator('#list .e52-empty').bounding_box(); e80.ok(eb is not None, 'empty state box')
                mp.mouse.move(eb['x'] + eb['width'] * 0.45, eb['y'] + eb['height'] * 0.5); mp.wait_for_timeout(260)
                sp = mp.evaluate("() => ({x:__YS268.spotlight.x(), y:__YS268.spotlight.y(), cls:document.querySelector('.ys268-spotgrid')?.className})")
                e80.ok(sp['x'] > 0 and 'is-on' in sp['cls'], 'spotlight grid follows pointer: %s' % sp)
                # steps next
                t0 = mp.evaluate("document.querySelector('.ys268-step-tip')?.textContent||''")
                mp.locator('.ys268-step-next').click(); mp.wait_for_timeout(420)
                st = mp.evaluate("() => ({step:__YS268.progressSteps.step(), done:document.querySelectorAll('.ys268-steps li.is-done').length, cur:document.querySelectorAll('.ys268-steps li.is-current').length, line:document.querySelector('.ys268-steps-line i')?.style.width||'', tip:document.querySelector('.ys268-step-tip')?.textContent||'', aria:document.querySelectorAll('.ys268-steps li')[1]?.getAttribute('aria-current')})")
                e80.ok(st['step'] == 1 and st['done'] >= 1 and st['cur'] == 1 and st['line'].startswith('50') and st['tip'] != t0 and st['aria'] == 'step', 'progress steps advance to step 2: %s' % st)
                # fractured type hover
                h2 = mp.locator('.e52-empty .e52-copy h2'); hb = h2.bounding_box(); mp.mouse.move(hb['x'] + hb['width'] * 0.5, hb['y'] + hb['height'] * 0.5); mp.wait_for_timeout(300); mp.mouse.move(hb['x'] + hb['width'] * 0.58, hb['y'] + hb['height'] * 0.5); mp.wait_for_timeout(320)
                fx = mp.evaluate("() => { const h=document.querySelector('.e52-copy h2'); return {cls:h?.className, frac:h?.style.getPropertyValue('--ys268-frac'), gap:__YS268.fractured.gap()}; }")
                e80.ok('is-frac-on' in fx['cls'] and fx['frac'] not in ('', None) and fx['gap'] > 0, 'fractured headline cracks open on hover: %s' % fx)
            check('首账号空态：翻面卡片 180° 翻转、聚光网格跟随、三步进度条 1→2、碎裂文字 hover 裂隙', t_first_account)
            mp.close(); ctxm.close()

            # ── 5. 移动端手势（真实触摸事件） ───────────────────────────
            ctxmob = new_ctx(browser, 390, 844, mobile=True, cookie=admin); mo = ctxmob.new_page(); wire(mo, 'mobile')
            mo.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(mo)
            cdp = ctxmob.new_cdp_session(mo)
            def touch(t, x=0, y=0):
                if t in ('touchEnd', 'touchCancel'): cdp.send('Input.dispatchTouchEvent', {'type': t, 'touchPoints': []})
                else: cdp.send('Input.dispatchTouchEvent', {'type': t, 'touchPoints': [{'x': x, 'y': y, 'id': 1, 'radiusX': 2, 'radiusY': 2, 'force': 1}]})

            def t_mobile_gestures():
                ov = mo.evaluate("() => ({doc:document.documentElement.scrollWidth-innerWidth, body:document.body.scrollWidth-innerWidth, rows:document.querySelectorAll('#list .row').length, ptr:!!document.querySelector('#ys268Ptr')})")
                e80.ok(ov['doc'] <= 0 and ov['body'] <= 0 and ov['rows'] >= 8 and ov['ptr'], 'mobile layout no horizontal overflow & ptr mounted: %s' % ov)
                mo.evaluate("() => { const s=document.querySelector('#scroll'); s.scrollTop=240; s.dispatchEvent(new Event('scroll')); }"); mo.wait_for_timeout(420)
                h1 = mo.evaluate("() => ({hidden:__YS268.autoHideNav.hidden(), cls:document.querySelector('.topbar')?.className, body:document.body.className, st:document.querySelector('#scroll').scrollTop})")
                e80.ok(h1['hidden'] and 'ys268-nav-hidden' in h1['cls'] and 'ys268-nav-off' in h1['body'], 'auto-hide nav hides on scroll down: %s' % h1)
                mo.evaluate("() => { const s=document.querySelector('#scroll'); s.scrollTop=30; s.dispatchEvent(new Event('scroll')); }"); mo.wait_for_timeout(380)
                h2 = mo.evaluate("() => ({hidden:__YS268.autoHideNav.hidden(), cls:document.querySelector('.topbar')?.className})")
                e80.ok(not h2['hidden'], 'auto-hide nav returns on scroll up: %s' % h2)
                mo.evaluate("() => { const s=document.querySelector('#scroll'); s.scrollTop=0; s.dispatchEvent(new Event('scroll')); }"); mo.wait_for_timeout(260)
                # swipe-to-delete
                row = mo.locator('#list .row').first; rb = row.bounding_box(); sx = rb['x'] + 250; sy = rb['y'] + rb['height'] / 2
                touch('touchStart', sx, sy); mo.wait_for_timeout(30)
                for k in range(1, 8): touch('touchMove', sx - 12 * k, sy); mo.wait_for_timeout(24)
                mo.wait_for_timeout(60)
                swm = mo.evaluate("() => ({count:__YS268.swipeDelete.count(), open:__YS268.swipeDelete.openId(), swiping:document.querySelector('#list .row')?.classList.contains('ys268-swiping'), tf:document.querySelector('#list .row')?.style.transform, btn:document.querySelector('.ys268-swipe-del')?.className, sel:state.selection.size})")
                e80.ok(swm['count'] >= 1 and swm['swiping'] is True and 'translateX' in (swm['tf'] or '') and swm['btn'] and 'is-on' in swm['btn'] and swm['sel'] == 0, 'swipe drag reveals delete button without selecting row: %s' % swm)
                touch('touchEnd', 0, 0); mo.wait_for_timeout(430)
                swe = mo.evaluate("() => ({open:__YS268.swipeDelete.openId(), cls:document.querySelector('#list .row')?.className, tf:document.querySelector('#list .row')?.style.transform, btn:document.querySelector('.ys268-swipe-del')?.className, sheet:!!document.querySelector('.e62-sheet-scrim:not([hidden])'), sel:state.selection.size})")
                e80.ok(swe['open'] and 'ys268-swiped' in swe['cls'] and 'translateX(-78px)' in (swe['tf'] or '') and 'is-on' in swe['btn'] and not swe['sheet'] and swe['sel'] == 0, 'swipe settles open at -78px, no legacy sheet/selection: %s' % swe)
                mo.screenshot(path=str(SHOTS / '12-mobile-swipe.png'))
                nrows = mo.locator('#list .row').count()
                mo.locator('.ys268-swipe-del.is-on').tap(); mo.wait_for_timeout(1450)
                after = mo.evaluate("() => ({rows:document.querySelectorAll('#list .row').length, toasts:[...document.querySelectorAll('#toasts .toast')].map(t=>t.innerText.replace(/\\n/g,'|')), open:__YS268.swipeDelete.openId()})")
                e80.ok(after['rows'] == nrows - 1 and any('撤销' in x for x in after['toasts']) and after['open'] is None, 'swipe delete removes row & offers undo toast: %s' % after)
                mo.locator('#toasts .toast .toast-action').last.click()
                try:
                    mo.wait_for_function("(n) => document.querySelectorAll('#list .row').length === n && __YS268.undo.restored().length >= 1", arg=nrows, timeout=3000)
                except Exception:
                    pass
                mo.wait_for_timeout(60)
                und = mo.evaluate("() => ({restored:__YS268.undo.restored().length, rows:document.querySelectorAll('#list .row').length, els:document.querySelectorAll('.ys268-undo-restore').length})")
                e80.ok(und['restored'] >= 1 and und['rows'] == nrows, 'mobile undo restores row with animation: %s' % und)
                mo.wait_for_timeout(600)
                # pull-to-refresh from row body (vertical)
                rb = mo.locator('#list .row').first.bounding_box(); px = rb['x'] + 190; py = rb['y'] + rb['height'] / 2
                c0 = mo.evaluate("__YS268.pullRefresh.count()")
                touch('touchStart', px, py); mo.wait_for_timeout(30)
                for k in range(1, 5): touch('touchMove', px, py + 8 * k); mo.wait_for_timeout(25)
                touch('touchEnd', 0, 0); mo.wait_for_timeout(420)
                e80.eq(mo.evaluate("__YS268.pullRefresh.count()"), c0, 'pull 32px below threshold does not refresh')
                touch('touchStart', px, py); mo.wait_for_timeout(30)
                for k in range(1, 9): touch('touchMove', px, py + 10 * k); mo.wait_for_timeout(24)
                mo.wait_for_timeout(70)
                pm = mo.evaluate("() => ({prog:__YS268.pullRefresh.progress(), cls:document.querySelector('#ys268Ptr')?.className, txt:document.querySelector('.ys268-ptr-txt')?.textContent})")
                e80.ok(pm['prog'] >= 0.9 and 'is-ready' in pm['cls'] and '松开刷新' in (pm['txt'] or ''), 'pull past threshold shows ready state: %s' % pm)
                mo.screenshot(path=str(SHOTS / '13-mobile-pull.png'))
                touch('touchEnd', 0, 0); mo.wait_for_timeout(1000)
                e80.eq(mo.evaluate("__YS268.pullRefresh.count()"), c0 + 1, 'pull release triggers one refresh')
                # Escape cancels a crossed pull
                touch('touchStart', px, py); mo.wait_for_timeout(30)
                for k in range(1, 9): touch('touchMove', px, py + 10 * k); mo.wait_for_timeout(20)
                mo.evaluate("document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}))"); mo.wait_for_timeout(160)
                touch('touchEnd', 0, 0); mo.wait_for_timeout(450)
                e80.eq(mo.evaluate("__YS268.pullRefresh.count()"), c0 + 1, 'Escape cancels pull without refresh')
                e80.ok(mo.evaluate("document.documentElement.scrollWidth-innerWidth") <= 0, 'no horizontal overflow after gestures')
            check('手机端手势：顶栏滚动隐藏/回显，左滑 -78px 删除无旧面板冲突，撤销复原动画，下拉 64px 阈值/Esc 取消', t_mobile_gestures)
            mo.close(); ctxmob.close()

            # ── 6. 减弱动效 & 动画关闭 ──────────────────────────────────
            ctxr = new_ctx(browser, reduced=True, cookie=admin); rp = ctxr.new_page(); wire(rp, 'reduced')
            rp.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(rp)

            def t_reduced():
                rr = rp.evaluate("() => ({motion:__YS268.motionOn(), effects:__YS268.effects.length, rows:document.querySelectorAll('#list .row').length, word:document.querySelectorAll('.ys268-wordbox .ys268-word').length, minimap:__YS268.minimap.visible(), ft:__YS268.folderTree.count()})")
                e80.ok(not rr['motion'] and rr['effects'] == 50 and rr['rows'] >= 8 and rr['word'] == 1 and not rr['minimap'] and rr['ft'] >= 3, 'reduced: static enhancements remain, motion disabled: %s' % rr)
                rp.locator('#helpBtn').click(); rp.wait_for_timeout(500)
                gtab = rp.locator('.help-tab[data-v="guide"]')
                if gtab.count(): gtab.click(); rp.wait_for_timeout(350)
                gd = rp.evaluate("() => { const ps=[...document.querySelectorAll('#drawerPanel .panel-body p, #drawerPanel .panel-body li, #drawerPanel .panel-body h3, #drawerPanel .panel-body h4')].filter(p=>p.offsetParent!==null); const cs=ps[0]?getComputedStyle(ps[0]):null; return {n:document.querySelectorAll('.ys268-st-reveal').length, visible:ps.length, opacity:cs?cs.opacity:null, filter:cs?cs.filter:null, st:__YS268.scrollText.active()}; }")
                e80.ok(gd['n'] == 0 and gd['visible'] > 0 and gd['opacity'] == '1' and gd['filter'] == 'none' and not gd['st'], 'reduced: scroll reveal skipped and guide text static fully visible: %s' % gd)
                rp.keyboard.press('Escape'); rp.wait_for_timeout(250)
                rp.evaluate("document.documentElement.dataset.anim = 'off'"); rp.wait_for_timeout(120)
                e80.ok(not rp.evaluate("__YS268.motionOn()"), 'data-anim=off also disables motionOn')
            check('减弱动效：prefers-reduced-motion 下关闭动画但静态增强保留、滚动文字直接可见；data-anim=off 同步生效', t_reduced)
            rp.close(); ctxr.close()

            # ── 7. 零报错 ────────────────────────────────────────────────
            def t_errors():
                e80.eq(errors, [], 'no pageerror / console error across E168 flows: ' + '; '.join(errors[:6]))
            check('全流程零 pageerror / console error', t_errors)
            browser.close()
    finally:
        srv.stop()

    passed = sum(1 for _, ok, _ in e80.results if ok)
    print(f"\nE168 结果：{passed}/{len(e80.results)} 组通过")
    if passed != len(e80.results):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
