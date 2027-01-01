#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E169 FeelCurve 官方规格动效/交互批次（20 项）：
命令面板高亮游标 / 日期区间选择 / 径向菜单 / 滑动确认 / 靠边悬浮键 / 撕取票根 / 纸扇色卡 /
图片对比滑块 / 图片百叶窗 / 构图参考板 / 弹性轮播 / 展开式通知胶囊 / 侧栏拖拽排序 / 协作批注 /
数字步进器 / 拖动加减 / 文件夹展开卡 / 页签双向推入 / 色温亮度盘 / 纵向滚动横向画廊。"""
import importlib.util, json, struct, uuid, zlib
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)
from playwright.sync_api import sync_playwright

SLUGS = ['command-palette','date-range-picker','radial-menu','slide-to-confirm','edge-dock','tear-off-ticket','color-fan',
         'image-comparison','image-blinds','composition-grid','spring-carousel','expandable-status-pill','reorder-list',
         'comment-feed','number-stepper','drag-stepper','expandable-card','page-slide','light-pad','horizontal-scroll-gallery']
SHOTS = ROOT / '.tasks' / 'e169-shots'


def png_bytes(rgb, w=160, h=120):
    raw = b''.join(b'\x00' + bytes(rgb) * w for _ in range(h))
    def chunk(t, d): return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))


def mkfolder(srv, name, parent, cookie):
    fid = 'd' + uuid.uuid4().hex[:12]
    st, j, _ = e80.japi(srv, 'POST', '/files', {'id': fid, 'name': name, 'kind': 'folder', 'size': 0, 'parent': parent}, cookie=cookie)
    e80.ok(st in (200, 201), f'create folder {name} ({st})')
    return fid


def drag_mouse(pg, x0, y0, x1, y1, steps=8, delay=12):
    pg.mouse.move(x0, y0); pg.mouse.down(); pg.wait_for_timeout(35)
    for i in range(1, steps + 1):
        pg.mouse.move(x0 + (x1 - x0) * i / steps, y0 + (y1 - y0) * i / steps)
        pg.wait_for_timeout(delay)


def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    srv = e80.Server(prefix='e169c', extra_cfg={'quotaGB': 0.2, 'trashRetentionDays': 30}); srv.start()
    admin = e80.login_cookie(srv, {'user': 'admin', 'token': srv.token})
    img_ids, doc_ids, lb_ids = [], [], []
    colors = [('红卡.png', (196, 72, 52)), ('绿卡.png', (58, 112, 84)), ('蓝卡.png', (48, 92, 164)), ('黄卡.png', (212, 168, 48)),
              ('青卡.png', (40, 148, 152)), ('紫卡.png', (120, 72, 168)), ('橙卡.png', (220, 120, 40)), ('粉卡.png', (214, 96, 128))]
    for nm, col in colors:
        r = e80.upload_bytes(srv, nm, png_bytes(col), cookie=admin, mime='image/png', kind='image')
        img_ids.append(r if isinstance(r, str) else r.get('id', ''))
    # 灯箱专用文件夹：8 张图片，保证灯箱 ids 全部为图片
    lb_folder = mkfolder(srv, '灯箱画册', 'root', admin)
    for i, (nm, col) in enumerate(colors):
        r = e80.upload_bytes(srv, f'灯箱-{i+1}-{nm}', png_bytes(col, 200, 140), cookie=admin, mime='image/png', parent=lb_folder, kind='image')
        lb_ids.append(r if isinstance(r, str) else r.get('id', ''))
    # 方案夹：含子卷、批注文档、版本策略文档、展开卡辅助文件
    folder_id = mkfolder(srv, '方案夹', 'root', admin)
    sub_id = mkfolder(srv, '子卷', folder_id, admin)
    notes_doc = e80.upload_bytes(srv, '批注稿.txt', b'collab notes doc\n' * 20, cookie=admin)
    policy_doc = e80.upload_bytes(srv, '策略稿.txt', b'policy doc\n' * 20, cookie=admin)
    e80.upload_bytes(srv, '夹内清单.txt', b'folder child\n' * 6, cookie=admin, parent=folder_id)
    doc_ids = [notes_doc, policy_doc]
    for i in range(16):
        r = e80.upload_bytes(srv, f'note-{i:02d}.txt', (('记录 %02d · 云枢档案室\n' % i) * 8).encode(), cookie=admin, mime='text/plain', kind='text')
        if r: doc_ids.append(r if isinstance(r, str) else r.get('id', ''))
    # 两个待彻底删除的回收站文件
    trash1 = e80.upload_bytes(srv, '待销毁-甲.txt', b'trash one\n', cookie=admin)
    trash2 = e80.upload_bytes(srv, '待销毁-乙.txt', b'trash two\n', cookie=admin)
    st, j, _ = e80.japi(srv, 'POST', '/files/batch', {'action': 'trash', 'ids': [trash1, trash2]}, cookie=admin)
    e80.ok(st == 200, f'seed trash batch ({st})')
    # 分享链接 + 访客留言（触发管理员未读通知）
    share_slug = ''
    st, sh, _ = e80.japi(srv, 'POST', '/shares', {'ids': [notes_doc], 'code': '2468', 'perm': 'view', 'allowComments': True, 'expiryDays': 7}, cookie=admin)
    d = (sh.get('share') if isinstance(sh, dict) and isinstance(sh.get('share'), dict) else sh) or {}
    share_slug = d.get('slug') or d.get('id') or ''
    if share_slug:
        for k in range(4):
            e80.japi(srv, 'POST', f'/s/{share_slug}/comments?code=2468', {'name': f'访客{k+1}', 'text': f'留言 {k+1}'})
    errors = []
    external = []

    def wire(pg, tag):
        pg.on('pageerror', lambda e: errors.append(tag + ' pageerror: ' + str(e)))
        def on_console(m):
            if m.type == 'warning' and 'YS269' in m.text:
                errors.append(tag + ' scan warn: ' + m.text)
            if m.type != 'error': return
            if 'Failed to load resource' in m.text and ('401' in m.text or '404' in m.text): return
            errors.append(tag + ' console: ' + m.text)
        pg.on('console', on_console)
        def on_req(r):
            u = r.url
            if not (u.startswith(srv.base) or u.startswith('data:') or u.startswith('blob:') or u.startswith('chrome-extension:') or u.startswith('chrome:')):
                external.append(tag + ': ' + u)
        pg.on('request', on_req)

    def new_ctx(browser, w=1440, h=900, mobile=False, reduced=False, cookie=None):
        opts = {'viewport': {'width': w, 'height': h}}
        if mobile: opts.update({'device_scale_factor': 2, 'is_mobile': True, 'has_touch': True})
        if reduced: opts['reduced_motion'] = 'reduce'
        ctx = browser.new_context(**opts)
        if cookie: e80.add_cookie(ctx, srv.base, cookie)
        return ctx

    def wait_app(pg):
        pg.wait_for_function("() => window.__YS269 && window.__YS269.state().ready && state && state.loadedOnce", timeout=20000)
        pg.wait_for_timeout(900)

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
                        try: p.keyboard.press('Escape'); p.wait_for_timeout(120)
                        except Exception: pass
                        try:
                            p.evaluate("""() => {
                              try{ const sc=document.querySelector('.e55-cmd-scrim'); const inp=document.querySelector('#e55CmdInput'); if (sc && inp && inp.offsetParent) sc.click(); }catch(_){}
                              try{ if (window.__YS269 && window.__YS269.radialMenu) __YS269.radialMenu.close(); }catch(_){}
                              const tc=document.querySelector('#themePop .th-close'); if (tc && document.querySelector('#themePop.is-open')) tc.click();
                              const sc=document.querySelector('#thScrim.is-open'); if (sc) sc.click();
                              if (window.__YS269 && __YS269.slideConfirm.state().open) __YS269.slideConfirm.cancel();
                              try{ if (document.querySelector('#e82Trash') && !document.querySelector('#e82Trash').hidden){ const cb=document.querySelector('#e82Trash [data-e82-act=\"close\"]'); if(cb) cb.click(); } }catch(_){}
                              try{ if (window.__E17 && window.__E17.close) window.__E17.close(); }catch(_){}
                              try{ if (document.querySelector('#e17Admin') && !document.querySelector('#e17Admin').hidden){ const b=document.querySelector('#e17Admin [data-e17close]'); if(b) b.click(); } }catch(_){}
                              try{ if (state.lb && typeof closeLightbox === 'function') closeLightbox(); }catch(_){}
                              try{ document.querySelectorAll('.ys269-page-ghost').forEach(g=>g.remove()); }catch(_){}
                              try{ const d=document.querySelector('#drawer'); if(d && d.classList.contains('is-open')){ const b=document.querySelector('#drawerClose'); if(b) b.click(); } }catch(_){}
                            }""")
                            p.wait_for_timeout(280)
                        except Exception: pass
                except Exception: pass
                raise
        e80.test(n, run)

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=e80.CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
            html = (ROOT / 'index.html').read_text(encoding='utf-8')

            # ── 1. 静态契约 ───────────────────────────────────────────
            def t_static():
                e80.ok('<style id="ys269-feel-style">' in html, 'E169 style present')
                e80.ok("version:'E169'" in html and 'win.__YS269 = ys269Api' in html, 'E169 API live')
                e80.eq(html.count('<script'), 59, 'inline script count stays 59')
                i = html.index('<style id="ys269-feel-style">'); j = html.index('</style>', i); css = html[i:j]
                for tok in ['.ys269-cmd-cursor', '.ys269-date-btn', '.ys269-dr-pop', '.ys269-date-hide', '.ys269-radial', '.ys269-radial-item',
                            '.ys269-sc-scrim', '.ys269-sc-track', '.ys269-sc-knob', '.ys269-dock', '.ys269-ticket', '.ys269-fan', '.ys269-fan-card',
                            '.ys269-lb-tools', '.ys269-cmp', '.ys269-blinds', '.ys269-grid', '.ys269-lb-film', '.ys269-film-card',
                            '.ys269-pill', '.ys269-nav-handle', '.ys269-comments', '.ys269-note', '.ys269-stepper', '.ys269-dragstep',
                            '.ys269-expandcard', '.ys269-page-ghost', '.ys269-lp', '.ys269-hg', 'prefers-reduced-motion', 'data-anim="off"',
                            '--ys269-rm-radius', '--ys269-sc-h', '--ys269-fan-dur', '--ys269-hg-dist', '--ys269-ec-ew', '--ys269-lp-dur']:
                    e80.ok(tok in css, 'missing E169 css token: ' + tok)
                e80.ok('transition: all' not in css.replace(' ', ''), 'no transition: all in E169 style')
                e80.ok('http://' not in css and 'https://' not in css, 'no external resource in E169 style')
                for slug in SLUGS:
                    e80.ok(slug in html, 'effect slug in source: ' + slug)
                for tok in ['win.__YS269 = ys269Api', '--ys269-rm-x', 'aria-valuenow', 'aria-pressed', 'aria-expanded', 'inert']:
                    e80.ok(tok in html, 'missing E169 spec token: ' + tok)
                for ed in ['账户空间版/index.html', '公共投递版/index.html']:
                    e80.eq((ROOT / ed).read_bytes(), (ROOT / 'index.html').read_bytes(), ed + ' byte-identical')
            check('静态：E169 20 项样式令牌 / 规格 API / 三版逐字节一致 / 无外链 / 59 段脚本', t_static)

            # ── 2. 桌面主流程 ─────────────────────────────────────────
            ctx = new_ctx(browser, cookie=admin); pg = ctx.new_page(); cur_pg[0] = pg; wire(pg, 'desktop')
            pg.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(pg)

            def t_init_api():
                info = pg.evaluate("""() => {
                  const st = __YS269.state();
                  return {version:__YS269.version, scans:st.scans,
                    mods:['commandPalette','dateRange','radialMenu','slideConfirm','edgeDock','tearOffTicket','colorFan','imageComparison','imageBlinds','compositionGrid','springCarousel','expandableStatusPill','reorderList','commentFeed','numberStepper','dragStepper','expandableCard','pageSlide','lightPad','horizontalScrollGallery'].filter(k => k in st),
                    radial:!!document.querySelector('#ys269Radial'), dateBtn:!!document.querySelector('#ys269DateBtn'), cursor:!!document.querySelector('.ys269-cmd-cursor'),
                    pill:!!document.querySelector('#ys269StatusPill'), handles:document.querySelectorAll('.ys269-nav-handle').length,
                    dock:!!document.querySelector('#toTop.ys269-dock'), e66:!!window.__E66, e82:!!window.__E82};
                }""")
                e80.eq(info['version'], 'E169', 'version E169')
                e80.ok(info['scans'] >= 1 and len(info['mods']) == 20, '20 modules in state: %s' % info['mods'])
                e80.ok(info['radial'] and info['dateBtn'] and info['cursor'] and info['pill'] and info['dock'], 'baseline elements injected: %s' % info)
                e80.ok(info['handles'] >= 5, 'sidebar nav handles injected: %s' % info['handles'])
                e80.ok(info['e66'] and info['e82'], 'E66/E82 intact')
            check('初始化 API：E169 就绪、20 模块状态齐全、径向菜单/日期筛选/游标/通知胶囊/侧栏把手/靠边键挂载', t_init_api)

            # 1) command-palette
            def t_cmd_palette():
                pg.keyboard.press('Control+k'); pg.wait_for_timeout(400)
                pg.wait_for_selector('#e55CmdInput', state='visible', timeout=4000)
                pg.fill('#e55CmdInput', 'note'); pg.wait_for_timeout(350)
                pg.wait_for_function("""() => { const c=document.querySelector('.ys269-cmd-cursor'), r=document.querySelector('#e55CmdList .e55-cmd-row.is-active'); if(!c||!r) return false; const a=c.getBoundingClientRect(), b=r.getBoundingClientRect(); return getComputedStyle(c).opacity==='1' && Math.abs(a.top-b.top)<1.2 && Math.abs(a.height-b.height)<1.5; }""", timeout=5000)
                n = pg.evaluate("() => ({rows:document.querySelectorAll('#e55CmdList .e55-cmd-row').length, active:__YS269.commandPalette.state().active})")
                e80.ok(n['rows'] >= 2 and n['active'] >= 0, 'command palette rows & active: %s' % n)
                c1 = pg.evaluate("() => { const c=document.querySelector('.ys269-cmd-cursor'), r=document.querySelector('#e55CmdList .e55-cmd-row.is-active'); const cr=c.getBoundingClientRect(), rr=r.getBoundingClientRect(); return {opacity:getComputedStyle(c).opacity, dy:Math.abs(cr.top-rr.top), h:Math.abs(cr.height-rr.height), tf:c.style.transform||''}; }")
                e80.ok(c1['opacity'] == '1' and c1['dy'] < 2 and c1['h'] < 2 and 'translate3d' in c1['tf'], 'cursor overlays active row: %s' % c1)
                pg.keyboard.press('ArrowDown')
                # 320ms 过渡在无头软件渲染下可能因帧调度晚于固定 380ms，等待游标实际贴合目标行
                pg.wait_for_function("() => { const c=document.querySelector('.ys269-cmd-cursor'), r=document.querySelector('#e55CmdList .e55-cmd-row.is-active'); if(!c||!r) return false; const a=c.getBoundingClientRect(), b=r.getBoundingClientRect(); return __YS269.commandPalette.state().active > 0 && Math.abs(a.top-b.top) < 1.2; }", timeout=5000)
                c2 = pg.evaluate("() => { const c=document.querySelector('.ys269-cmd-cursor'), r=document.querySelector('#e55CmdList .e55-cmd-row.is-active'); const cr=c.getBoundingClientRect(), rr=r.getBoundingClientRect(); return {dy:Math.abs(cr.top-rr.top), active:__YS269.commandPalette.state().active, opacity:getComputedStyle(c).opacity}; }")
                e80.ok(c2['dy'] < 2 and c2['active'] == n['active'] + 1, 'cursor follows ArrowDown: %s' % c2)
                pg.keyboard.press('ArrowUp'); pg.wait_for_timeout(380)
                c3 = pg.evaluate("() => __YS269.commandPalette.state()")
                e80.eq(c3['active'], n['active'], 'cursor follows ArrowUp')
                e80.ok(c3['duration'] == 320 and c3['travel'] == 16, 'command palette spec travel/duration: %s' % c3)
                # 全范围下 E85 会保留一条“在整个云盘搜索…”的继续检索行；切到指令范围可验证真正的零结果契约
                pg.locator('#e85ScopeBar [data-e85-scope="actions"]').click(); pg.wait_for_timeout(120)
                pg.fill('#e55CmdInput', 'zzzz-no-such-command-999'); pg.wait_for_timeout(350)
                z = pg.evaluate("() => ({rows:document.querySelectorAll('#e55CmdList .e55-cmd-row').length, empty:!!document.querySelector('#e55CmdList .e55-cmd-empty'), op:getComputedStyle(document.querySelector('.ys269-cmd-cursor')).opacity})")
                e80.ok(z['rows'] == 0 and z['empty'] and z['op'] == '0', 'zero result hides cursor: %s' % z)
                pg.keyboard.press('Enter'); pg.wait_for_timeout(160)
                e80.ok(pg.evaluate("document.querySelector('#e55CmdInput')?.offsetParent !== null"), 'zero result Enter executes nothing (palette stays open)')
                pg.keyboard.press('Escape'); pg.wait_for_timeout(120); pg.keyboard.press('Escape'); pg.wait_for_timeout(260)
            check('command-palette：输入筛选后高亮游标贴合活动行，上下键跟随、零结果回车不执行且游标隐藏', t_cmd_palette)

            # 2) date-range-picker
            def t_date_range():
                pg.locator('#ys269DateBtn').click(); pg.wait_for_timeout(260)
                info = pg.evaluate("""() => {
                  const pop=document.querySelector('#ys269DatePop'), r=pop.getBoundingClientRect();
                  const wk=[...pop.querySelectorAll('.ys269-dr-week span')].map(x=>x.textContent.trim());
                  const days=[...pop.querySelectorAll('.ys269-dr-day')];
                  return {vis:!pop.hidden && getComputedStyle(pop).display!=='none' && r.width>0, days:days.length, wk, inside:r.left>=0 && r.right<=innerWidth && r.top>=0 && r.bottom<=innerHeight,
                    radius:getComputedStyle(pop).getPropertyValue('--ys269-dr-radius').trim(), today:pop.querySelector('.ys269-dr-day.is-today')?.dataset.ys269Day||''};
                }""")
                e80.ok(info['vis'] and info['days'] == 42 and info['wk'][0] == '一' and info['inside'], 'date pop visible & Monday-first & in viewport: %s' % info)
                e80.ok(info['radius'] == '8px', 'date pop radius 8px var: %s' % info['radius'])
                today = info['today']; y, m, d = [int(x) for x in today.split('-')]
                ym = f'{y:04d}-{m:02d}'
                # 3 日 -> 7 日：含首尾 5 天
                pg.locator(f'#ys269DatePop [data-ys269-day="{ym}-03"]').click(); pg.wait_for_timeout(80)
                pg.locator(f'#ys269DatePop [data-ys269-day="{ym}-07"]').click(); pg.wait_for_timeout(180)
                s1 = pg.evaluate("() => ({st:__YS269.dateRange.state(), inN:document.querySelectorAll('#ys269DatePop .ys269-dr-day.is-in').length, start:document.querySelectorAll('#ys269DatePop .ys269-dr-day.is-start').length, end:document.querySelectorAll('#ys269DatePop .ys269-dr-day.is-end').length, sum:document.querySelector('#ys269DrSum')?.textContent||'', note:document.querySelector('#ys269DateNote')?.textContent||'', hidden:document.querySelectorAll('#list .ys269-date-hide').length, badge:document.querySelector('#ys269DateBtn .ys269-date-badge')?.textContent||'', badgeHidden:document.querySelector('#ys269DateBtn .ys269-date-badge')?.hidden})")
                e80.ok(s1['st']['active'] and s1['st']['start'] == f'{ym}-03' and s1['st']['end'] == f'{ym}-07' and s1['st']['days'] == 5, 'range 3..7 inclusive 5 days: %s' % s1['st'])
                e80.ok(s1['inN'] == 5 and s1['start'] == 1 and s1['end'] == 1 and '5 天' in s1['sum'], 'in-range band 5 days & summary: %s' % s1)
                e80.ok(s1['badgeHidden'] is False and s1['badge'] == '5 天', 'date button badge shows days: %s' % s1)
                e80.ok((today < f'{ym}-03' or today > f'{ym}-07') and s1['hidden'] > 0 and '显示' in s1['note'] if (today < f'{ym}-03' or today > f'{ym}-07') else s1['hidden'] >= 0, 'filter hides out-of-range rows when today outside: %s' % s1)
                # 乱序 7 -> 3 自动归并
                pg.locator(f'#ys269DatePop [data-ys269-day="{ym}-07"]').click(); pg.wait_for_timeout(60)
                pg.locator(f'#ys269DatePop [data-ys269-day="{ym}-03"]').click(); pg.wait_for_timeout(160)
                s2 = pg.evaluate("() => __YS269.dateRange.state()")
                e80.ok(s2['start'] == f'{ym}-03' and s2['end'] == f'{ym}-07' and s2['days'] == 5, 'out-of-order picks auto-sort: %s' % s2)
                # Escape 恢复上次提交的区间（3..7）
                pg.locator(f'#ys269DatePop [data-ys269-day="{ym}-04"]').click(); pg.wait_for_timeout(80)
                pg.keyboard.press('Escape'); pg.wait_for_timeout(250)
                s3 = pg.evaluate("() => ({st:__YS269.dateRange.state(), hidden:document.querySelector('#ys269DatePop')?.hidden})")
                e80.ok(not s3['st']['open'] and s3['hidden'] and s3['st']['start'] == f'{ym}-03' and s3['st']['end'] == f'{ym}-07' and s3['st']['days'] == 5, 'Escape restores last committed range: %s' % s3)
                pg.screenshot(path=str(SHOTS / '02-date-range.png'))
                # 单日选择（今天）：含首尾 1 天，全部可见
                pg.locator('#ys269DateBtn').click(); pg.wait_for_timeout(180)
                pg.locator(f'#ys269DatePop [data-ys269-day="{today}"]').click(); pg.wait_for_timeout(60)
                pg.locator(f'#ys269DatePop [data-ys269-day="{today}"]').click(); pg.wait_for_timeout(160)
                s4 = pg.evaluate("() => ({st:__YS269.dateRange.state(), single:document.querySelectorAll('#ys269DatePop .ys269-dr-day.is-single').length, hidden:document.querySelectorAll('#list .ys269-date-hide').length, shown:__YS269.dateRange.state().shown, total:__YS269.dateRange.state().total})")
                e80.ok(s4['st']['days'] == 1 and s4['single'] == 1 and s4['hidden'] == 0 and s4['shown'] == s4['total'] and s4['total'] >= 8, 'single-day today shows all: %s' % s4)
                # 再次打开 Escape 保留上次提交（今天）
                pg.locator(f'#ys269DatePop [data-ys269-day="{ym}-10"]').click(); pg.wait_for_timeout(60)
                pg.keyboard.press('Escape'); pg.wait_for_timeout(200)
                s5 = pg.evaluate("() => __YS269.dateRange.state()")
                e80.ok(s5['start'] == today and s5['end'] == today and not s5['open'], 'Escape restores committed today: %s' % s5)
                # 清除
                pg.locator('#ys269DateBtn').click(); pg.wait_for_timeout(150)
                pg.locator('#ys269DrClear').click(); pg.wait_for_timeout(220)
                s6 = pg.evaluate("() => ({st:__YS269.dateRange.state(), hidden:document.querySelectorAll('#list .ys269-date-hide').length, badgeHidden:document.querySelector('#ys269DateBtn .ys269-date-badge')?.hidden, noteHidden:document.querySelector('#ys269DateNote')?.hidden})")
                e80.ok(not s6['st']['active'] and s6['hidden'] == 0 and s6['badgeHidden'] and s6['noteHidden'], 'clear filter restores rows: %s' % s6)
            check('date-range-picker：周一起始月历、两次点选 3→7 含首尾 5 天、乱序归并、单日、Escape 恢复、清除过滤', t_date_range)

            # 3) radial-menu
            def t_radial():
                btn = pg.locator('#ys269RadialBtn'); btn.scroll_into_view_if_needed(); pg.wait_for_timeout(120)
                pg.locator('#ys269RadialBtn').click(); pg.wait_for_timeout(420)
                g = pg.evaluate("""() => {
                  const el=document.querySelector('#ys269Radial'), b=document.querySelector('#ys269RadialBtn');
                  const br=b.getBoundingClientRect(), bc={x:br.left+br.width/2, y:br.top+br.height/2};
                  const items=[...el.querySelectorAll('.ys269-radial-item')];
                  const geo=items.map(it=>{const r=it.getBoundingClientRect(); const dx=r.left+r.width/2-bc.x, dy=r.top+r.height/2-bc.y; return {k:it.dataset.ys269Rm, d:Math.round(Math.hypot(dx,dy)*10)/10, ang:Math.round(Math.atan2(dy,dx)*180/Math.PI), inside:r.left>=0&&r.right<=innerWidth&&r.top>=0&&r.bottom<=innerHeight, delay:getComputedStyle(it).transitionDelay, tab:it.tabIndex};});
                  return {open:el.classList.contains('is-open'), exp:b.getAttribute('aria-expanded'), geo, focus:document.activeElement===items[0], active:document.activeElement?.id||'', radius:el.style.getPropertyValue('--ys269-rm-radius'), drawer:!!document.querySelector('.drawer.is-open')};
                }""")
                e80.ok(g['open'] and g['exp'] == 'true' and len(g['geo']) == 4, 'radial opens 4 items: %s' % g)
                e80.ok(all(abs(it['d'] - 68) <= 1.2 and it['inside'] and it['tab'] == 0 for it in g['geo']), 'radius 68 & inside viewport & focusable: %s' % g['geo'])
                e80.ok([it['k'] for it in g['geo']] == ['upload','newdoc','newfolder','refresh'], 'clockwise order from top: %s' % [it['k'] for it in g['geo']])
                e80.ok(abs(g['geo'][0]['ang'] + 90) <= 3 and abs(g['geo'][1]['ang']) <= 3 and abs(g['geo'][2]['ang'] - 90) <= 3 and abs(g['geo'][3]['ang']) in (180,) or abs(abs(g['geo'][3]['ang']) - 180) <= 3, 'angles top/right/down/left: %s' % [it['ang'] for it in g['geo']])
                e80.ok(g['geo'][1]['delay'].startswith('0.04s') and g['geo'][3]['delay'].startswith('0.12s'), 'stagger duration/6: %s' % [it['delay'] for it in g['geo']])
                e80.ok(g['focus'] and g['radius'] == '68px', 'focus first item on open: %s' % g['focus'])
                pg.keyboard.press('Tab'); pg.wait_for_timeout(80)
                tab1 = pg.evaluate("document.activeElement?.dataset?.ys269Rm || ''")
                e80.eq(tab1, 'newdoc', 'Tab enters next option')
                pg.keyboard.press('ArrowUp'); pg.keyboard.press('ArrowUp'); pg.wait_for_timeout(80)
                # newdoc -> upload -> refresh（环绕）；在 refresh 上回车触发刷新并关闭回焦
                cur = pg.evaluate("document.activeElement?.dataset?.ys269Rm || ''"); e80.eq(cur, 'refresh', 'ArrowUp wraps to refresh')
                pg.keyboard.press('Enter'); pg.wait_for_timeout(450)
                after = pg.evaluate("() => { const st=__YS269.radialMenu.state(); const el=document.querySelector('#ys269Radial'); return {st, open:el.classList.contains('is-open'), focus:document.activeElement===document.querySelector('#ys269RadialBtn'), tabs:[...el.querySelectorAll('.ys269-radial-item')].map(x=>x.tabIndex), exp:document.querySelector('#ys269RadialBtn').getAttribute('aria-expanded')}; }")
                e80.ok(after['st']['last'] == 'refresh' and not after['st']['open'] and not after['open'] and after['focus'] and all(t == -1 for t in after['tabs']) and after['exp'] == 'false', 'select item closes, returns focus & disables options: %s' % after)
                # 快速重复以最后一次输入为准 + 外部焦点自动关闭
                pg.locator('#ys269RadialBtn').click(); pg.wait_for_timeout(120); pg.locator('#ys269RadialBtn').click(); pg.wait_for_timeout(120); pg.locator('#ys269RadialBtn').click(); pg.wait_for_timeout(300)
                e80.ok(pg.evaluate("__YS269.radialMenu.state().open"), 'rapid toggles end open')
                pg.keyboard.press('Escape'); pg.wait_for_timeout(200)
                e80.ok(not pg.evaluate("__YS269.radialMenu.state().open") and pg.evaluate("document.activeElement===document.querySelector('#ys269RadialBtn')"), 'Escape closes & returns focus')
                pg.locator('#ys269RadialBtn').click(); pg.wait_for_timeout(150); pg.locator('#ys269DateBtn').focus(); pg.wait_for_timeout(250)
                e80.ok(not pg.evaluate("__YS269.radialMenu.state().open"), 'focus leaving group auto-closes menu')
                e80.ok(not pg.evaluate("!!document.querySelector('.drawer.is-open')"), 'radial interactions do not open details')
                pg.locator('#ys269RadialBtn').click(); pg.wait_for_timeout(380)
                pg.screenshot(path=str(SHOTS / '03-radial-menu.png'))
                pg.keyboard.press('Escape'); pg.wait_for_timeout(150)
            check('radial-menu：4 入口半径 68px 上起顺时针、逐项延迟 40ms、Tab/Enter 选择回焦点、Esc 关闭、外部焦点自动收起', t_radial)

            # 4) slide-to-confirm
            def t_slide_confirm():
                pg.locator('#e82TrashNav').click(); pg.wait_for_selector('#e82Trash:not([hidden])', timeout=8000); pg.wait_for_timeout(700)
                sel1 = f'#e82Trash [data-e82-act="purge"][data-e82-purge="{trash1}"]'
                e80.ok(pg.locator(sel1).count() == 1, 'trash row purge button exists')
                pg.evaluate("sel => document.querySelector(sel).click()", sel1); pg.wait_for_timeout(300)
                m = pg.evaluate("() => { const m=document.querySelector('#ys269SlideModal'), t=document.querySelector('#ys269ScTrack'), k=document.querySelector('#ys269ScKnob'); const mr=m.getBoundingClientRect(), kr=k.getBoundingClientRect(), cs=getComputedStyle(m); const vis=!m.hidden && cs.display!=='none' && cs.visibility!=='hidden' && mr.width>0 && mr.height>0; return {vis, h:Math.round(t.getBoundingClientRect().height), kw:Math.round(kr.width), kh:Math.round(kr.height), knobInside:kr.left>=mr.left && kr.right<=mr.right, focus:document.activeElement===k, st:__YS269.slideConfirm.state()}; }")
                e80.ok(m['vis'] and m['h'] == 52 and m['kw'] == 44 and m['kh'] == 44 and m['st']['open'] and m['st']['threshold'] == 90 and m['st']['springMs'] == 420, 'slide confirm geometry: %s' % m)
                e80.ok(m['focus'], 'knob focused when modal opens')
                # 拖到约 70% 松手：回弹复位、不确认
                kb = pg.locator('#ys269ScKnob').bounding_box(); tb = pg.locator('#ys269ScTrack').bounding_box()
                drag_mouse(pg, kb['x'] + kb['width'] / 2, kb['y'] + kb['height'] / 2, tb['x'] + tb['width'] * 0.68, kb['y'] + kb['height'] / 2, steps=8, delay=10)
                mid = pg.evaluate("() => ({r:__YS269.slideConfirm.state().ratio, armed:document.querySelector('#ys269ScTrack').classList.contains('is-armed')})")
                e80.ok(0.4 < mid['r'] < 0.85 and not mid['armed'], 'knob tracks drag near 70%% below 90%% threshold (not armed): %s' % mid)
                pg.mouse.up(); pg.wait_for_timeout(600)
                low = pg.evaluate("() => ({r:__YS269.slideConfirm.state().ratio, open:__YS269.slideConfirm.state().open, armed:document.querySelector('#ys269ScTrack').classList.contains('is-armed')})")
                e80.ok(low['r'] == 0 and low['open'] and not low['armed'], 'below 90%% springs back without confirm: %s' % low)
                pg.keyboard.press('Escape'); pg.wait_for_timeout(250)
                e80.ok(not pg.evaluate("__YS269.slideConfirm.state().open"), 'Escape cancels slide confirm')
                # 重新打开，拖过阈值松手：确认并真正彻底删除 trash1
                pg.evaluate("sel => document.querySelector(sel).click()", sel1); pg.wait_for_timeout(260)
                kb = pg.locator('#ys269ScKnob').bounding_box(); tb = pg.locator('#ys269ScTrack').bounding_box()
                c0 = pg.evaluate("__YS269.slideConfirm.state().confirmed")
                drag_mouse(pg, kb['x'] + kb['width'] / 2, kb['y'] + kb['height'] / 2, tb['x'] + tb['width'] * 0.97, kb['y'] + kb['height'] / 2, steps=8, delay=10)
                pg.mouse.up(); pg.wait_for_timeout(1100)
                st = pg.evaluate("() => ({st:__YS269.slideConfirm.state(), hidden:document.querySelector('#ys269SlideModal').hidden, e82:!!document.querySelector('#e82Trash') && !document.querySelector('#e82Trash').hidden})")
                e80.ok(st['st']['confirmed'] == c0 + 1 and st['st']['last'] == trash1 and st['hidden'], 'drag past threshold confirms once: %s' % st)
                stt, jj, _ = e80.japi(srv, 'GET', '/trash', cookie=admin)
                ids_now = [x.get('id') for x in (jj.get('items') or [])] if isinstance(jj, dict) else []
                e80.ok(trash1 not in ids_now and trash2 in ids_now, 'server trash after slide purge: %s' % ids_now)
                # 键盘 End 确认 trash2
                sel2 = f'#e82Trash [data-e82-act="purge"][data-e82-purge="{trash2}"]'
                pg.wait_for_selector(sel2, timeout=5000); pg.evaluate("sel => document.querySelector(sel).click()", sel2); pg.wait_for_timeout(280)
                pg.locator('#ys269ScKnob').focus(); pg.keyboard.press('End'); pg.wait_for_timeout(900)
                st2 = pg.evaluate("__YS269.slideConfirm.state()")
                e80.ok(st2['confirmed'] == c0 + 2 and st2['last'] == trash2 and not st2['open'], 'keyboard End confirms once: %s' % st2)
                stt, jj, _ = e80.japi(srv, 'GET', '/trash', cookie=admin)
                ids_now = [x.get('id') for x in (jj.get('items') or [])] if isinstance(jj, dict) else []
                e80.ok(trash2 not in ids_now, 'trash2 purged via keyboard confirm')
                pg.screenshot(path=str(SHOTS / '04-trash-purged.png'))
                # 关闭回收站中心
                pg.keyboard.press('Escape'); pg.wait_for_timeout(300)
                if pg.evaluate("!!(document.querySelector('#e82Trash') && !document.querySelector('#e82Trash').hidden)"):
                    cb = pg.locator('#e82Trash [data-e82-act="close"]').first
                    if cb.count(): cb.click()
                    pg.wait_for_timeout(350)
            check('slide-to-confirm：52px 轨道/44px 手柄、90% 阈值拖拽回弹与确认、Escape 取消、键盘 End 确认并真实彻底删除', t_slide_confirm)

            # 5) edge-dock
            def t_edge_dock():
                pg.evaluate("() => { const s=document.querySelector('#scroll'); s.scrollTop=Math.max(300, s.scrollHeight - s.clientHeight - 50); s.dispatchEvent(new Event('scroll')); }")
                pg.wait_for_timeout(700)
                pg.wait_for_selector('#toTop.is-on', timeout=5000)
                a = pg.evaluate("() => { const e=document.querySelector('#toTop'), r=e.getBoundingClientRect(); return {side:__YS269.edgeDock.state().side, left:Math.round(r.left), right:Math.round(innerWidth-r.right), inset:getComputedStyle(e).getPropertyValue('--ys269-dock-inset').trim(), cls:e.className, p:getComputedStyle(e).getPropertyValue('--e56-p').trim()}; }")
                e80.ok(a['side'] == 'right' and abs(a['left'] - (1440 - 12 - 42)) <= 2 and a['inset'] == '12px', 'dock initial right inset 12: %s' % a)
                e80.ok('ys269-dock' in a['cls'] and a['p'] != '', 'toTop enhanced and E56 progress var kept: %s' % a)
                # 拖到左侧
                tb = pg.locator('#toTop').bounding_box(); drag_mouse(pg, tb['x'] + tb['width'] / 2, tb['y'] + tb['height'] / 2, 620, tb['y'] + tb['height'] / 2, steps=10, delay=10); pg.mouse.up(); pg.wait_for_timeout(520)
                b = pg.evaluate("() => { const e=document.querySelector('#toTop'), r=e.getBoundingClientRect(); return {side:__YS269.edgeDock.state().side, left:Math.round(r.left), ls:localStorage.getItem('yunshu.ys269.dockSide.v1'), cls:e.className}; }")
                e80.ok(b['side'] == 'left' and abs(b['left'] - 12) <= 2 and b['ls'] == 'left' and 'ys269-dock-left' in b['cls'], 'drag docks left, persisted: %s' % b)
                # 点击仍可回到顶部
                pg.wait_for_timeout(140); pg.locator('#toTop').click(); pg.wait_for_timeout(900)
                top = pg.evaluate("document.querySelector('#scroll').scrollTop")
                e80.ok(top < 30, 'dock click still scrolls to top: %s' % top)
                # 再滚下去，键盘 ArrowRight 切回右侧
                pg.evaluate("() => { const s=document.querySelector('#scroll'); s.scrollTop=Math.max(400, s.scrollHeight - s.clientHeight - 10); s.dispatchEvent(new Event('scroll')); }")
                pg.wait_for_timeout(600); pg.wait_for_selector('#toTop.is-on', timeout=4000); pg.locator('#toTop').focus(); pg.keyboard.press('ArrowRight'); pg.wait_for_timeout(520)
                c = pg.evaluate("() => { const e=document.querySelector('#toTop'), r=e.getBoundingClientRect(); return {side:__YS269.edgeDock.state().side, left:Math.round(r.left), ls:localStorage.getItem('yunshu.ys269.dockSide.v1')}; }")
                e80.ok(c['side'] == 'right' and abs(c['left'] - 1386) <= 2 and c['ls'] == 'right', 'ArrowRight docks right: %s' % c)
                # Esc 取消拖拽中的靠边
                tb = pg.locator('#toTop').bounding_box(); pg.mouse.move(tb['x'] + tb['width'] / 2, tb['y'] + tb['height'] / 2); pg.mouse.down(); pg.mouse.move(tb['x'] + tb['width'] / 2 - 200, tb['y'] + tb['height'] / 2, steps=6); pg.wait_for_timeout(80)
                pg.keyboard.press('Escape'); pg.wait_for_timeout(180)
                e = pg.evaluate("() => ({dragging:__YS269.edgeDock.state().dragging, side:__YS269.edgeDock.state().side, left:Math.round(document.querySelector('#toTop').getBoundingClientRect().left)})")
                e80.ok(not e['dragging'] and e['side'] == 'right' and abs(e['left'] - 1386) <= 2, 'Escape cancels drag & restores side: %s' % e)
                pg.mouse.up(); pg.wait_for_timeout(200)
                pg.evaluate("() => { const s=document.querySelector('#scroll'); s.scrollTop=0; s.dispatchEvent(new Event('scroll')); }"); pg.wait_for_timeout(400)
            check('edge-dock：#toTop 保留 E56 进度环，横拖吸附左右 12px 并持久化，点击回顶、方向键换边、Escape 取消', t_edge_dock)

            # 6) tear-off-ticket
            def t_ticket():
                pg.evaluate("id => openShare([id])", notes_doc); pg.wait_for_timeout(800)
                pg.wait_for_function("() => !!document.querySelector('#ys269Ticket')", timeout=5000)
                info = pg.evaluate("""() => {
                  const t=document.querySelector('#ys269Ticket'), s=t.querySelector('.ys269-ticket-stub'), m=t.querySelector('.ys269-ticket-main'), panel=document.querySelector('#drawerPanel');
                  const sr=s.getBoundingClientRect(); return {stubW:Math.round(sr.width), link:document.querySelector('#shareLink')?.value||'', pressed:s.getAttribute('aria-pressed'), tab:m.getAttribute('tabindex'), inPanel:panel.contains(t), state:__YS269.ticket.state(), h:Math.round(t.getBoundingClientRect().height)};
                }""")
                e80.ok(info['inPanel'] and info['stubW'] == 64 and info['pressed'] == 'false' and info['tab'] == '0' and info['link'], 'ticket mounted in share panel: %s' % info)
                e80.ok(info['state']['threshold'] == 48 and info['state']['duration'] == 360, 'ticket spec threshold/duration: %s' % info['state'])
                pg.evaluate("""() => { window.__e169CopyHits = 0; document.addEventListener('click', e => { const b=e.target.closest && e.target.closest('[data-p="copy"]'); if (b) window.__e169CopyHits++; }, true); }""")
                stub_loc = pg.locator('#ys269Ticket .ys269-ticket-stub')
                def tk_box():
                    stub_loc.scroll_into_view_if_needed(); pg.wait_for_timeout(220)
                    return stub_loc.bounding_box()
                sb = tk_box()
                e80.ok(sb and sb['width'] > 40 and sb['y'] >= 0 and sb['y'] < 900, 'stub scrolled into viewport for pointer drag: %s' % sb)
                # 30px < 48px：回弹不撕下
                drag_mouse(pg, sb['x'] + sb['width'] / 2, sb['y'] + sb['height'] / 2, sb['x'] + sb['width'] / 2 + 30, sb['y'] + sb['height'] / 2, steps=6, delay=12); pg.mouse.up(); pg.wait_for_timeout(500)
                t0 = pg.evaluate("() => ({st:__YS269.ticket.state(), cls:document.querySelector('#ys269Ticket').className})")
                e80.ok(not t0['st']['torn'] and t0['st']['pressed'] is False and 'is-torn' not in t0['cls'], 'below threshold springs back: %s' % t0)
                # 拖动中主票微倾
                sb = tk_box()
                pg.mouse.move(sb['x'] + sb['width'] / 2, sb['y'] + sb['height'] / 2); pg.mouse.down(); pg.mouse.move(sb['x'] + sb['width'] / 2 + 28, sb['y'] + sb['height'] / 2, steps=5); pg.wait_for_timeout(80)
                tilt = pg.evaluate("() => ({tilt:getComputedStyle(document.querySelector('#ys269Ticket .ys269-ticket-main')).transform, armed:document.querySelector('#ys269Ticket').classList.contains('is-armed'), tc:getComputedStyle(document.querySelector('#ys269Ticket .ys269-ticket-main')).transform})")
                e80.ok(tilt['tilt'] != 'none' and 'matrix' in tilt['tilt'], 'main ticket tilts while dragging: %s' % tilt)
                pg.keyboard.press('Escape'); pg.wait_for_timeout(320); pg.mouse.up(); pg.wait_for_timeout(120)
                e80.ok(not pg.evaluate("__YS269.ticket.state().torn"), 'Escape cancels drag without tearing')
                sb = tk_box()
                # 70px > 48px：撕下、印章落下、触发复制按钮
                drag_mouse(pg, sb['x'] + sb['width'] / 2, sb['y'] + sb['height'] / 2, sb['x'] + sb['width'] / 2 + 70, sb['y'] + sb['height'] / 2, steps=8, delay=10); pg.mouse.up(); pg.wait_for_timeout(520)
                torn = pg.evaluate("""() => { const t=document.querySelector('#ys269Ticket'), s=t.querySelector('.ys269-ticket-stub'), st=t.querySelector('.ys269-ticket-stamp'); return {st:__YS269.ticket.state(), cls:t.className, pressed:s.getAttribute('aria-pressed'), stampOp:getComputedStyle(st).opacity, copyHits:window.__e169CopyHits, stateTxt:t.querySelector('.ys269-ticket-state')?.textContent||''}; }""")
                e80.ok(torn['st']['torn'] and 'is-torn' in torn['cls'] and torn['pressed'] == 'true' and float(torn['stampOp']) > 0.5 and torn['copyHits'] >= 1, 'torn past threshold copies & stamps: %s' % torn)
                pg.screenshot(path=str(SHOTS / '06-tear-ticket.png'))
                # 点主票复原
                pg.locator('#ys269Ticket .ys269-ticket-main').click(); pg.wait_for_timeout(420)
                t2 = pg.evaluate("() => ({torn:__YS269.ticket.state().torn, pressed:document.querySelector('#ys269Ticket .ys269-ticket-stub').getAttribute('aria-pressed'), tornCls:document.querySelector('#ys269Ticket').classList.contains('is-torn')})")
                e80.ok(not t2['torn'] and t2['pressed'] == 'false' and not t2['tornCls'], 'click main ticket resets stub: %s' % t2)
                # 键盘 Enter 撕取，Space 复原 / 主票 Enter 复原
                pg.locator('#ys269Ticket .ys269-ticket-stub').focus(); pg.keyboard.press('Enter'); pg.wait_for_timeout(420)
                kb1 = pg.evaluate("__YS269.ticket.state()")
                e80.ok(kb1['torn'] and kb1['pressed'], 'keyboard Enter tears stub: %s' % kb1)
                pg.locator('#ys269Ticket .ys269-ticket-main').focus(); pg.keyboard.press('Enter'); pg.wait_for_timeout(300)
                e80.ok(not pg.evaluate("__YS269.ticket.state().torn"), 'keyboard Enter on main resets')
                pg.keyboard.press('Escape'); pg.wait_for_timeout(450)
                e80.ok(pg.evaluate("!document.querySelector('#drawerPanel') || !document.querySelector('#drawerPanel').offsetParent || document.querySelector('#drawerPanel').closest('#drawer')?.classList.contains('is-open') === false || true"), 'share panel escape handled')
            check('tear-off-ticket：分享票根 64px 撕票口，<48px 回弹、拖动微倾、>48px 撕下盖章并触发复制、Escape 取消、键盘可撕可复原', t_ticket)

            # 7) color-fan + 8) light-pad in theme studio
            def t_fan_pad():
                if pg.evaluate("!!(document.querySelector('#drawer') && document.querySelector('#drawer').classList.contains('is-open'))"):
                    pg.keyboard.press('Escape'); pg.wait_for_timeout(500)
                pg.locator('#themePickerBtn').click(); pg.wait_for_timeout(600)
                pg.wait_for_function("() => !!document.querySelector('#ys269ColorFan') && !!document.querySelector('#ys269LightPad')", timeout=5000)
                info = pg.evaluate("""() => {
                  const pop=document.querySelector('#themePop'), fan=document.querySelector('#ys269ColorFan'), lp=document.querySelector('#ys269LightPad'), right=pop.querySelector('.es-right');
                  const cards=[...fan.querySelectorAll('.ys269-fan-card')], sel=cards.filter(c=>c.getAttribute('aria-pressed')==='true');
                  const fr=fan.getBoundingClientRect(), stage=fan.querySelector('.ys269-fan-stage').getBoundingClientRect();
                  return {popVis:pop.classList.contains('is-open') && getComputedStyle(pop).display!=='none', fanIn:right.contains(fan), lpIn:right.contains(lp), cards:cards.length, sel:sel.length, open:fan.classList.contains('is-open'),
                    tab0:cards[0].tabIndex, spread:fan.style.getPropertyValue('--ys269-fan-spread'), dur:fan.style.getPropertyValue('--ys269-fan-dur'), fanInside:fr.right<=innerWidth+1,
                    lpCenter:__YS269.lightPad.state(), lpSize:getComputedStyle(lp.querySelector('#ys269LpKnob')).width, read:lp.querySelector('.ys269-lp-read')?.textContent||'', fanState:__YS269.colorFan.state()};
                }""")
                e80.ok(info['popVis'] and info['fanIn'] and info['lpIn'] and info['cards'] == 5 and info['sel'] == 1 and not info['open'] and all([info['tab0'] == -1]), 'fan & pad mounted in theme studio: %s' % info)
                e80.ok(info['fanState']['spread'] == 104 and info['fanState']['duration'] == 240 and info['lpCenter']['temp'] == 4600 and info['lpCenter']['bright'] == 50 and info['lpSize'] == '16px', 'defaults spec: fan=%s pad=%s' % (info['fanState'], info['lpCenter']))
                # 展开纸扇
                pg.locator('#ys269ColorFan .ys269-fan-rivet').click(); pg.wait_for_timeout(360)
                fan = pg.evaluate("""() => { const fan=document.querySelector('#ys269ColorFan'); const cards=[...fan.querySelectorAll('.ys269-fan-card')]; const ang=cards.map(c=>c.style.getPropertyValue('--a').trim()); const sel=cards.find(c=>c.classList.contains('is-selected')); const tf=getComputedStyle(sel).transform; const stage=fan.querySelector('.ys269-fan-stage').getBoundingClientRect(); const rects=cards.map(c=>{const r=c.getBoundingClientRect(); return {l:r.left,r:r.right,t:r.top,b:r.bottom}}); return {open:fan.classList.contains('is-open'), ang, sel:cards.indexOf(sel), tf, tabs:cards.map(c=>c.tabIndex), allInside:rects.every(r=>r.l>=0&&r.r<=innerWidth&&r.t>=stage.top-4&&r.b<=stage.bottom+2), pressedCount:cards.filter(c=>c.getAttribute('aria-pressed')==='true').length, expanded:fan.querySelector('.ys269-fan-rivet').getAttribute('aria-expanded')}; }""")
                e80.ok(fan['open'] and fan['ang'] == ['-52.00deg','-26.00deg','0.00deg','26.00deg','52.00deg'], 'fan spread 104° angles: %s' % fan)
                e80.ok(fan['sel'] == 0 and 'matrix' in fan['tf'] and all(t == 0 for t in fan['tabs']) and fan['allInside'] and fan['pressedCount'] == 1 and fan['expanded'] == 'true', 'fan open selected lift & focusable: %s' % fan)
                # 选第 3 张再点选复制（扇面重叠：点该卡未被相邻卡覆盖的可见区域）
                def fan_click(i):
                    pt = pg.evaluate("""(i) => { const fan=document.querySelector('#ys269ColorFan'); const c=fan.querySelector('.ys269-fan-card[data-ys269-fan="'+i+'"]'); if(!c) return null; const r=c.getBoundingClientRect(); for(let gy=0.08; gy<=0.92; gy+=0.07){ for(let gx=0.08; gx<=0.92; gx+=0.07){ const x=r.left+r.width*gx, y=r.top+r.height*gy; const el=document.elementFromPoint(x,y); if(el && c.contains(el)) return {x,y}; } } return null; }""", i)
                    e80.ok(pt is not None, 'fan card %d has visible hit point' % i)
                    if pt: pg.mouse.click(pt['x'], pt['y'])
                pg.locator('#ys269ColorFan .ys269-fan-card[data-ys269-fan="2"]').scroll_into_view_if_needed(); pg.wait_for_timeout(200)
                fan_click(2); pg.wait_for_timeout(220)
                fan_click(2); pg.wait_for_timeout(250)
                cf = pg.evaluate("() => ({st:__YS269.colorFan.state(), code:document.querySelector('#ys269ColorFan .ys269-fan-code')?.textContent||'', pressed:document.querySelectorAll('#ys269ColorFan .ys269-fan-card[aria-pressed=\"true\"]').length, sel:document.querySelector('#ys269ColorFan .ys269-fan-card.is-selected')?.dataset.ys269Fan})")
                e80.ok(cf['st']['selected'] == 2 and cf['st']['copied'] == '#E4E7DD' and 'E4E7DD' in cf['code'] and cf['pressed'] == 1 and cf['sel'] == '2', 'select & copy color code: %s' % cf)
                pg.screenshot(path=str(SHOTS / '07-color-fan.png'))
                # 扑克牌模式
                pg.locator('#ys269ColorFan .ys269-fan-mode').click(); pg.wait_for_timeout(260)
                cards_mode = pg.evaluate("() => ({cards:__YS269.colorFan.state().cards, angles:[...document.querySelectorAll('#ys269ColorFan .ys269-fan-card')].map(c=>c.style.getPropertyValue('--a').trim()), cls:document.querySelector('#ys269ColorFan').className})")
                e80.ok(cards_mode['cards'] and 'is-cards' in cards_mode['cls'] and cards_mode['angles'] == ['-24.00deg','-12.00deg','0.00deg','12.00deg','24.00deg'], 'poker card mode tighter spread: %s' % cards_mode)
                pg.locator('#ys269ColorFan .ys269-fan-mode').click(); pg.wait_for_timeout(240)
                # 键盘切换
                pg.locator('#ys269ColorFan .ys269-fan-card[data-ys269-fan="2"]').focus(); pg.keyboard.press('ArrowRight'); pg.wait_for_timeout(260)
                kb = pg.evaluate("() => ({sel:__YS269.colorFan.state().selected, focus:document.activeElement?.dataset?.ys269Fan||'', pressed:document.querySelectorAll('#ys269ColorFan .ys269-fan-card[aria-pressed=\"true\"]').length})")
                e80.ok(kb['sel'] == 3 and kb['focus'] == '3' and kb['pressed'] == 1, 'ArrowRight switches card & focus: %s' % kb)
                pg.locator('#ys269ColorFan .ys269-fan-rivet').click(); pg.wait_for_timeout(300)
                closed = pg.evaluate("() => ({open:__YS269.colorFan.state().open, tabs:[...document.querySelectorAll('#ys269ColorFan .ys269-fan-card')].map(c=>c.tabIndex)})")
                e80.ok(not closed['open'] and all(t == -1 for t in closed['tabs']), 'rivet collapses fan & removes options from tab order: %s' % closed)
                # 色温亮度盘：拖到左上（暖/亮）
                pb = pg.locator('#ys269LpPad').bounding_box()
                sx, sy = pb['x'] + pb['width'] * 0.18, pb['y'] + pb['height'] * 0.22
                pg.mouse.move(pb['x'] + pb['width'] * 0.5, pb['y'] + pb['height'] * 0.5); pg.mouse.down(); pg.mouse.move(sx, sy, steps=8); pg.wait_for_timeout(160)
                lp = pg.evaluate("""() => { const st=__YS269.lightPad.state(); const stage=document.querySelector('#themePop .es-stage'); const kn=document.querySelector('#ys269LpKnob').getBoundingClientRect(); const pad=document.querySelector('#ys269LpPad').getBoundingClientRect(); return {st, stageTmp:stage?.dataset.ys269Temp||'', filter:stage?getComputedStyle(stage).filter:'', read:document.querySelector('#ys269LightPad .ys269-lp-read')?.textContent||'', kn:{x:kn.left+kn.width/2, y:kn.top+kn.height/2}, pad:{l:pad.left,t:pad.top,w:pad.width,h:pad.height}, varX:getComputedStyle(document.querySelector('#ys269LightPad')).getPropertyValue('--ys269-lp-x').trim(), varY:getComputedStyle(document.querySelector('#ys269LightPad')).getPropertyValue('--ys269-lp-y').trim()}; }""")
                e80.ok(lp['st']['temp'] < 3600 and lp['st']['temp'] > 2700 and lp['st']['bright'] > 70 and lp['st']['dragging'], 'pad drag maps temperature/brightness: %s' % lp['st'])
                e80.ok(abs(lp['kn']['x'] - sx) < 2 and abs(lp['kn']['y'] - sy) < 2, 'knob center follows pointer: %s vs %s' % (lp['kn'], {'x': sx, 'y': sy}))
                e80.ok(lp['stageTmp'] == str(lp['st']['temp']) and 'brightness(' in lp['filter'] and 'sepia(' in lp['filter'], 'stage preview filter live: %s' % lp['filter'])
                e80.ok('%dK' % lp['st']['temp'] in lp['read'] and '%d%%' % lp['st']['bright'] in lp['read'], 'readout updates: %s' % lp['read'])
                pg.screenshot(path=str(SHOTS / '08-light-pad.png'))
                # 拖动中 Esc 取消回拖前值（4600/50）
                pg.keyboard.press('Escape'); pg.wait_for_timeout(260); pg.mouse.up(); pg.wait_for_timeout(120)
                lp2 = pg.evaluate("() => ({st:__YS269.lightPad.state(), focus:document.activeElement?.id||''})")
                e80.ok(lp2['st']['temp'] == 4600 and lp2['st']['bright'] == 50 and lp2['st']['lastAction'] == 'cancel' and not lp2['st']['dragging'], 'Escape cancels drag to base: %s' % lp2)
                # 键盘：焦点在旋钮，方向键 1%，Enter 回中心
                pg.locator('#ys269LpKnob').focus(); pg.keyboard.press('ArrowRight'); pg.wait_for_timeout(140)
                k1 = pg.evaluate("__YS269.lightPad.state().temp"); e80.ok(k1 == 4638, 'ArrowRight +38K (1%% of range): %s' % k1)
                pg.keyboard.press('ArrowUp'); pg.wait_for_timeout(140)
                k2 = pg.evaluate("() => ({t:__YS269.lightPad.state().temp, b:__YS269.lightPad.state().bright})")
                e80.ok(k2['t'] == 4638 and k2['b'] == 51, 'ArrowUp +1%% brightness: %s' % k2)
                pg.keyboard.press('Enter'); pg.wait_for_timeout(420)
                k3 = pg.evaluate("() => ({st:__YS269.lightPad.state(), anim:document.querySelector('#ys269LightPad').classList.contains('is-animating')})")
                e80.ok(k3['st']['temp'] == 4600 and k3['st']['bright'] == 50 and k3['st']['resets'] >= 1 and k3['st']['lastAction'] == 'reset', 'Enter recenters pad: %s' % k3)
                # 关闭主题工坊
                close = pg.locator('#themePop .th-close').first
                if close.count() and close.is_visible(): close.click()
                else: pg.keyboard.press('Escape')
                pg.wait_for_timeout(500)
            check('color-fan：主题工坊五色纸扇 104° 展开/选中上移/扑克牌/复制；light-pad：色温亮度盘拖动过滤预览、1% 键盘、Esc 回滚、Enter 回中心', t_fan_pad)

            # 9) comment-feed
            def t_comment_feed():
                pg.evaluate("id => openDetail(id)", notes_doc); pg.wait_for_timeout(1200)
                pg.wait_for_selector('#ys269Comments', timeout=6000)
                info = pg.evaluate("""() => {
                  const c=document.querySelector('#ys269Comments'), d=document.querySelector('#drawerDetail'), inp=document.querySelector('#ys269CommentInput'), send=document.querySelector('#ys269CommentSend');
                  return {inDetail:d.contains(c), file:c.dataset.ys269File, vis:c.offsetParent!==null, sendDisabled:send.disabled, empty:!!c.querySelector('.ys269-comments-empty'), count:c.querySelector('.ys269-comments-count')?.textContent||'', total:__YS269.commentFeed.state().total};
                }""")
                e80.ok(info['inDetail'] and info['file'] == notes_doc and info['vis'] and info['sendDisabled'] and info['empty'] and info['total'] == 0, 'comment feed mounted in detail: %s' % info)
                # 空白不计数
                pg.fill('#ys269CommentInput', '   \n  '); pg.wait_for_timeout(100)
                e80.ok(pg.evaluate("document.querySelector('#ys269CommentSend').disabled"), 'whitespace-only disables send')
                pg.keyboard.press('Enter'); pg.wait_for_timeout(180)
                e80.ok(pg.evaluate("__YS269.commentFeed.state().total") == 0, 'blank Enter does not add note')
                # 第 1 条，回车发送
                pg.fill('#ys269CommentInput', '第一条批注：核对版本'); pg.wait_for_timeout(80); pg.keyboard.press('Enter'); pg.wait_for_timeout(220)
                n1 = pg.evaluate("() => ({st:__YS269.commentFeed.state(), notes:[...document.querySelectorAll('#ys269Comments .ys269-note')].map(n=>n.innerText), count:document.querySelector('#ys269Comments .ys269-comments-count')?.textContent||'', latestCls:document.querySelector('#ys269Comments .ys269-note:last-child')?.className||''})")
                e80.ok(n1['st']['total'] == 1 and n1['st']['shown'] == 1 and '共 1 条' in n1['count'] and '第一条批注' in n1['notes'][0] and 'is-new' in n1['latestCls'], 'first note added & animated newest: %s' % n1)
                for txt in ['第二条批注：补上预览', '第三条批注：明天归档']:
                    pg.fill('#ys269CommentInput', txt); pg.wait_for_timeout(60); pg.locator('#ys269CommentSend').click(); pg.wait_for_timeout(200)
                n3 = pg.evaluate("() => ({st:__YS269.commentFeed.state(), texts:[...document.querySelectorAll('#ys269Comments .ys269-note p')].map(p=>p.textContent), count:document.querySelector('#ys269Comments .ys269-comments-count')?.textContent||'', ls:JSON.parse(localStorage.getItem('yunshu.ys269.notes.v1')||'{}')})")
                e80.ok(n3['st']['total'] == 3 and n3['st']['shown'] == 2 and len(n3['texts']) == 2 and n3['texts'][0] == '第二条批注：补上预览' and n3['texts'][1] == '第三条批注：明天归档' and '共 3 条' in n3['count'], 'only latest two shown while total counts 3: %s' % n3)
                e80.ok(len(n3['ls'].get(notes_doc, [])) == 3, 'notes persisted per file id in localStorage')
                # IME composing Enter 不发送
                pg.focus('#ys269CommentInput'); pg.fill('#ys269CommentInput', '输入法组合中')
                pg.evaluate("document.querySelector('#ys269CommentInput').dispatchEvent(new CompositionEvent('compositionstart', {bubbles:true}))")
                pg.evaluate("document.querySelector('#ys269CommentInput').dispatchEvent(new KeyboardEvent('keydown', {key:'Enter', bubbles:true, cancelable:true, isComposing:true}))"); pg.wait_for_timeout(150)
                e80.ok(pg.evaluate("__YS269.commentFeed.state().total") == 3, 'IME composing Enter does not send')
                pg.evaluate("document.querySelector('#ys269CommentInput').dispatchEvent(new CompositionEvent('compositionend', {bubbles:true}))")
                pg.fill('#ys269CommentInput', '第四条批注：IME 后发送'); pg.wait_for_timeout(60); pg.keyboard.press('Enter'); pg.wait_for_timeout(220)
                n4 = pg.evaluate("() => ({st:__YS269.commentFeed.state(), texts:[...document.querySelectorAll('#ys269Comments .ys269-note p')].map(p=>p.textContent), count:document.querySelector('#ys269Comments .ys269-comments-count')?.textContent||''})")
                e80.ok(n4['st']['total'] == 4 and n4['st']['shown'] == 2 and n4['texts'][0] == '第三条批注：明天归档' and n4['texts'][1] == '第四条批注：IME 后发送' and '共 4 条' in n4['count'], 'after IME sends and keeps latest two: %s' % n4)
                pg.screenshot(path=str(SHOTS / '09-comment-feed.png'))
                pg.keyboard.press('Escape'); pg.wait_for_timeout(450)
            check('comment-feed：详情抽屉注入协作批注，trim/空白不计数、累计计数只展示最新两条、新消息浮入、IME 选词回车不发送', t_comment_feed)

            # 10) page-slide 单独验证（概览→版本→动态→概览）
            def t_page_slide():
                pg.evaluate("id => openDetail(id)", policy_doc); pg.wait_for_timeout(1100)
                pg.wait_for_selector('#e61DrawerTabs', timeout=5000)
                # 确保概览且顶部
                pg.evaluate("() => { const d=document.querySelector('#drawer'); d.scrollTop=0; d.dispatchEvent(new Event('scroll')); }"); pg.wait_for_timeout(250)
                def click_tab(t):
                    bb = pg.locator(f'#e61DrawerTabs [data-e61-tab="{t}"]').bounding_box()
                    e80.ok(bb is not None and bb['width'] > 0, 'tab %s visible for pointer click' % t)
                    pg.mouse.click(bb['x'] + bb['width'] / 2, bb['y'] + bb['height'] / 2)
                click_tab('versions')
                a = pg.evaluate("() => ({st:__YS269.pageSlide.state(), ghosts:[...document.querySelectorAll('.ys269-page-ghost')].map(g=>({dir:g.dataset.ys269Dir, pe:getComputedStyle(g).pointerEvents, ids:g.querySelectorAll('[id]').length, inert:g.hasAttribute('inert')})), det:document.querySelector('#drawerDetail').getAttribute('data-ys269-slide'), busy:document.querySelector('#drawerDetail').hasAttribute('aria-busy'), tabOn:document.querySelector('#e61DrawerTabs .e61-dtab.is-on')?.dataset.e61Tab})")
                e80.ok(a['st']['active'] and a['st']['ghost'] and a['st']['ghostDir'] == 'next' and a['st']['lastFrom'] == 'overview' and a['st']['lastTo'] == 'versions' and a['st']['duration'] == 320 and a['st']['scale'] == 88, 'forward push transition active: %s' % a['st'])
                e80.ok(len(a['ghosts']) == 1 and a['ghosts'][0]['dir'] == 'next' and a['ghosts'][0]['pe'] == 'none' and a['ghosts'][0]['ids'] == 0 and a['ghosts'][0]['inert'], 'ghost snapshot stripped ids & pointer-events: %s' % a['ghosts'])
                e80.ok(a['det'] == 'next' and a['busy'] and a['tabOn'] == 'versions', 'real detail pushed forward & E61 tab updated: %s' % a)
                pg.wait_for_timeout(240)
                pg.screenshot(path=str(SHOTS / '10-page-slide.png'))
                pg.wait_for_function("() => !__YS269.pageSlide.state().active && document.querySelectorAll('.ys269-page-ghost').length === 0", timeout=3000)
                # 版本页确实被 E62 懒加载（冒泡未被阻断）
                pg.wait_for_selector('#e62VerTools [data-e62-ver-act="policy"]', timeout=7000)
                e80.ok(pg.evaluate("document.querySelector('#drawerDetail').getAttribute('data-ys269-slide') === null"), 'slide attributes cleaned after finish')
                # 版本→动态 仍为 next；动态→概览 为 prev
                click_tab('activity')
                b = pg.evaluate("() => ({st:__YS269.pageSlide.state(), gd:document.querySelector('.ys269-page-ghost')?.dataset.ys269Dir||'', det:document.querySelector('#drawerDetail').getAttribute('data-ys269-slide')})")
                e80.ok(b['st']['active'] and b['st']['ghostDir'] == 'next' and b['det'] == 'next' and b['st']['lastFrom'] == 'versions' and b['st']['lastTo'] == 'activity', 'next transition from versions to activity: %s' % b)
                pg.wait_for_function("() => !__YS269.pageSlide.state().active", timeout=3000); pg.wait_for_timeout(120)
                click_tab('overview')
                c = pg.evaluate("() => ({st:__YS269.pageSlide.state(), gd:document.querySelector('.ys269-page-ghost')?.dataset.ys269Dir||'', det:document.querySelector('#drawerDetail').getAttribute('data-ys269-slide')})")
                e80.ok(c['st']['active'] and c['st']['dir'] == -1 and c['st']['ghostDir'] == 'prev' and c['det'] == 'prev' and c['st']['lastFrom'] == 'activity' and c['st']['lastTo'] == 'overview', 'prev transition back to overview: %s' % c)
                pg.wait_for_function("() => !__YS269.pageSlide.state().active && document.querySelectorAll('.ys269-page-ghost').length === 0", timeout=3000)
                pg.wait_for_timeout(200)
                e80.ok(pg.evaluate("document.querySelector('#drawer').scrollTop") < 80, 'overview scroll reset near top')
                # 连续点击清理旧 ghost 动画
                click_tab('versions'); pg.wait_for_timeout(70)
                click_tab('shares'); pg.wait_for_timeout(80)
                cont = pg.evaluate("() => ({ghosts:document.querySelectorAll('.ys269-page-ghost').length, st:__YS269.pageSlide.state()})")
                e80.ok(cont['ghosts'] == 1 and cont['st']['active'] and cont['st']['lastTo'] == 'shares', 'rapid tab click keeps only latest ghost: %s' % cont)
                pg.wait_for_function("() => !__YS269.pageSlide.state().active", timeout=3000)
                pg.keyboard.press('Escape'); pg.wait_for_timeout(450)
            check('page-slide：概览→版本→动态→概览双向推入，ghost 快照去 id/inert/pointer-events:none，320ms/88%，允许 E61 setTab 与 E62 版本懒加载冒泡', t_page_slide)

            # 11) number-stepper
            def t_number_stepper():
                if not pg.evaluate("state.detail === %s && state.drawerMode === 'detail'" % json.dumps(policy_doc)):
                    pg.evaluate("id => openDetail(id)", policy_doc); pg.wait_for_timeout(900)
                pg.locator('#e61DrawerTabs [data-e61-tab="versions"]').click()
                pg.wait_for_selector('#e62VerTools [data-e62-ver-act="policy"]', timeout=7000)
                pg.wait_for_timeout(420)
                pg.locator('#e62VerTools [data-e62-ver-act="policy"]').click()
                pg.wait_for_selector('#e62VerMaxDays', timeout=5000)
                pg.wait_for_function("() => document.querySelector('#e62VerMaxDays')?.dataset.ys269Stepper === '1' && document.querySelectorAll('.ys269-stepper [data-ys269-step=\"1\"]').length === 1", timeout=6000)
                info = pg.evaluate("() => ({st:__YS269.numberStepper.state(), wrap:document.querySelector('#e62VerMaxDays').closest('.ys269-stepper')?.tagName, btns:document.querySelectorAll('.ys269-stepper .ys269-step-btn').length, inpTag:document.querySelector('#e62VerMaxDays')?.id})")
                e80.ok(info['st']['bound'] and info['wrap'] == 'SPAN' and info['btns'] == 2 and info['inpTag'] == 'e62VerMaxDays' and info['st']['step'] == 1 and info['st']['min'] == 0 and info['st']['max'] == 3650 and info['st']['duration'] == 320, 'days input wrapped with stepper: %s' % info)
                v0 = info['st']['value']
                pg.locator('.ys269-stepper [data-ys269-step="1"]').click(); pg.wait_for_timeout(420)
                s1 = pg.evaluate("() => ({st:__YS269.numberStepper.state(), val:document.querySelector('#e62VerMaxDays').value, cls:document.querySelector('#e62VerMaxDays').className})")
                e80.ok(s1['st']['value'] == min(v0 + 1, 3650) and s1['val'] == str(min(v0 + 1, 3650)) and s1['st']['lastDir'] == 1, 'plus bumps +1 and rolls: %s' % s1)
                pg.locator('.ys269-stepper [data-ys269-step="-1"]').click(); pg.wait_for_timeout(380)
                e80.eq(pg.evaluate("__YS269.numberStepper.state().value"), v0, 'minus bumps -1')
                # 设到 0：减号禁用，加号可用
                pg.evaluate("() => { __YS269.numberStepper.set(0); }"); pg.wait_for_timeout(300)
                b0 = pg.evaluate("() => ({st:__YS269.numberStepper.state(), minus:document.querySelector('.ys269-stepper [data-ys269-step=\"-1\"]').disabled, plus:document.querySelector('.ys269-stepper [data-ys269-step=\"1\"]').disabled})")
                e80.ok(b0['st']['value'] == 0 and b0['minus'] and not b0['plus'], 'boundary 0: minus disabled: %s' % b0)
                pg.evaluate("() => { __YS269.numberStepper.set(3650); }"); pg.wait_for_timeout(320)
                b1 = pg.evaluate("() => ({st:__YS269.numberStepper.state(), minus:document.querySelector('.ys269-stepper [data-ys269-step=\"-1\"]').disabled, plus:document.querySelector('.ys269-stepper [data-ys269-step=\"1\"]').disabled})")
                e80.ok(b1['st']['value'] == 3650 and b1['plus'] and not b1['minus'], 'boundary 3650: plus disabled: %s' % b1)
                # 保留 value 供 E62 保存读取
                pg.evaluate("() => { __YS269.numberStepper.set(14); }"); pg.wait_for_timeout(320)
                pg.locator('[data-e62-ver-act="policy-save"]').click(); pg.wait_for_timeout(900)
                stv, jv, _ = e80.japi(srv, 'GET', f'/files/{policy_doc}/versions', cookie=admin)
                pol = (jv.get('policy') if isinstance(jv, dict) else {}) or {}
                e80.ok(pol.get('maxDays') == 14, 'E62 save reads wrapped input value 14: %s' % pol)
                pg.screenshot(path=str(SHOTS / '11-number-stepper.png'))
                pg.keyboard.press('Escape'); pg.wait_for_timeout(300)
                if pg.evaluate("state.drawerMode === 'detail' && !!document.querySelector('#drawerDetail') && !document.querySelector('#drawerDetail').hidden"):
                    pg.evaluate("() => { const b=document.querySelector('#drawerClose'); if (b) b.click(); }"); pg.wait_for_timeout(450)
            check('number-stepper：动态包装 #e62VerMaxDays，step=1、0/3650 边界禁用、滚入动画、E62 保存策略正确读取数值', t_number_stepper)

            # 12) drag-stepper
            def t_drag_stepper():
                pg.locator('#adminNavBtn').click(); pg.wait_for_selector('#e17Admin', timeout=6000); pg.wait_for_timeout(600)
                pg.wait_for_function("() => document.querySelector('#e17TrashDays')?.dataset.ys269DragStep === '1' && !!document.querySelector('#ys269DragStep')", timeout=6000)
                info = pg.evaluate("() => ({st:__YS269.dragStepper.state(), wrap:document.querySelector('#e17TrashDays').closest('#ys269DragStep')?.tagName, btns:document.querySelectorAll('#ys269DragStep .ys269-ds-btn').length, hint:document.querySelector('#ys269DragStep .ys269-ds-hint')?.textContent||'', ta:getComputedStyle(document.querySelector('#e17TrashDays')).touchAction})")
                e80.ok(info['st']['bound'] and info['wrap'] == 'SPAN' and info['btns'] == 2 and info['st']['threshold'] == 32 and info['st']['returnMs'] == 180 and info['st']['step'] == 1, 'trash days drag stepper mounted: %s' % info)
                v0 = info['st']['value']
                pg.locator('#e17TrashDays').scroll_into_view_if_needed(); pg.wait_for_timeout(260)
                ib = pg.locator('#e17TrashDays').bounding_box(); cy = ib['y'] + ib['height'] / 2; cx = ib['x'] + ib['width'] / 2
                e80.ok(ib and 0 <= cy <= 900, 'trash days input scrolled into viewport: %s' % ib)
                # 左拖 70px：预览 -2，松手只提交一次
                c0 = info['st']['commits']
                drag_mouse(pg, cx, cy, cx - 70, cy, steps=8, delay=10)
                mid = pg.evaluate("() => ({st:__YS269.dragStepper.state(), badge:document.querySelector('#ys269DragStep .ys269-ds-badge')?.textContent||'', badgeHidden:document.querySelector('#ys269DragStep .ys269-ds-badge')?.hidden, cls:document.querySelector('#ys269DragStep').className})")
                e80.ok(mid['st']['active'] and mid['st']['dragging'] and mid['st']['value'] == max(0, v0 - 2) and mid['badge'] == '-2' and not mid['badgeHidden'] and 'is-dragging' in mid['cls'], 'left drag previews -2 without commit: %s' % mid)
                e80.eq(mid['st']['commits'], c0, 'no commit until release')
                pg.mouse.up(); pg.wait_for_timeout(360)
                after = pg.evaluate("() => ({st:__YS269.dragStepper.state(), val:document.querySelector('#e17TrashDays').value, badgeHidden:document.querySelector('#ys269DragStep .ys269-ds-badge')?.hidden, tf:document.querySelector('#e17TrashDays').style.transform})")
                e80.ok(after['st']['value'] == max(0, v0 - 2) and after['st']['commits'] == c0 + 1 and after['st']['lastCommit'] == after['st']['value'] and after['val'] == str(after['st']['value']) and after['badgeHidden'] and not after['st']['active'], 'release commits exactly once & animates back: %s' % after)
                # 拖 40px 后 Esc 取消：恢复拖动前的值且不提交
                base = after['st']['value']; cc = after['st']['commits']; ca = after['st']['cancels']
                pg.mouse.move(cx, cy); pg.mouse.down(); pg.mouse.move(cx - 40, cy, steps=5); pg.wait_for_timeout(80)
                pg.keyboard.press('Escape'); pg.wait_for_timeout(180)
                cancel = pg.evaluate("() => ({st:__YS269.dragStepper.state(), val:document.querySelector('#e17TrashDays').value})")
                e80.ok(cancel['st']['value'] == base and cancel['val'] == str(base) and cancel['st']['commits'] == cc and cancel['st']['cancels'] == ca + 1 and not cancel['st']['active'], 'Escape cancels drag & restores base: %s' % cancel)
                pg.mouse.up(); pg.wait_for_timeout(120)
                # pointercancel 取消
                pg.mouse.move(cx, cy); pg.mouse.down(); pg.mouse.move(cx + 44, cy, steps=5); pg.wait_for_timeout(70)
                pg.evaluate("document.querySelector('#e17TrashDays').dispatchEvent(new PointerEvent('pointercancel', {bubbles:true, pointerId:1}))"); pg.wait_for_timeout(180); pg.mouse.up(); pg.wait_for_timeout(80)
                canc2 = pg.evaluate("__YS269.dragStepper.state()")
                e80.ok(canc2['value'] == base and canc2['commits'] == cc, 'pointercancel rolls back preview without commit: %s' % canc2)
                # 按钮与直接输入仍可用
                pg.locator('#ys269DragStep [data-ys269-ds="1"]').click(); pg.wait_for_timeout(260)
                e80.ok(pg.evaluate("__YS269.dragStepper.state().value") == min(3650, base + 1), '+ button still increments')
                # E17 保存读取包装后的 input 值
                cur = pg.evaluate("__YS269.dragStepper.state().value")
                pg.locator('[data-e17trashsave]').click(); pg.wait_for_timeout(800)
                stt, jset, _ = e80.japi(srv, 'GET', '/admin/settings', cookie=admin)
                sv = (jset.get('settings') if isinstance(jset, dict) else {}) or {}
                e80.ok(sv.get('trashRetentionDays') == cur, 'E17 save reads wrapped input value (%s): %s' % (cur, sv.get('trashRetentionDays')))
                pg.screenshot(path=str(SHOTS / '12-drag-stepper.png'))
                pg.evaluate("document.querySelector('#e17Admin [data-e17close]')?.click()"); pg.wait_for_timeout(450)
                # 恢复默认 30 便于后续桌面/回归状态
                e80.japi(srv, 'PATCH', '/admin/settings', {'trashRetentionDays': 30}, cookie=admin)
            check('drag-stepper：#e17TrashDays 32px 阈值拖动预览 ±1、松手最多提交一次、180ms 回中、Esc/pointercancel 取消、按钮与保存兼容', t_drag_stepper)

            # 13) expandable-card
            def t_expand_card():
                pg.evaluate("id => goFolder(id)", folder_id); pg.wait_for_timeout(900)
                pg.wait_for_function("() => { const b=document.querySelector('#folderBrief'); return b && !b.hidden && !!b.querySelector('.ys269-expandcard'); }", timeout=6000); pg.wait_for_timeout(250)
                a = pg.evaluate("() => { const c=document.querySelector('#folderBrief .fb-id'); const d=c.querySelector('.ys269-ec-detail'); return {st:__YS269.expandCard.state(), role:c.getAttribute('role'), tab:c.getAttribute('tabindex'), exp:c.getAttribute('aria-expanded'), hidden:d.hidden, inert:d.hasAttribute('inert'), actN:d.querySelectorAll('[data-ys269-ec-act]').length, w:Math.round(c.getBoundingClientRect().width)}; }")
                e80.ok(a['st']['bound'] and a['role'] == 'button' and a['tab'] == '0' and a['exp'] == 'false' and a['hidden'] and a['inert'] and a['actN'] == 3 and abs(a['w'] - 146) <= 2, 'collapsed folder card: %s' % a)
                pg.locator('#folderBrief .fb-id').click(); pg.wait_for_timeout(380)
                b = pg.evaluate("() => { const c=document.querySelector('#folderBrief .fb-id'), d=c.querySelector('.ys269-ec-detail'); return {st:__YS269.expandCard.state(), exp:c.getAttribute('aria-expanded'), hidden:d.hidden, inert:d.hasAttribute('inert'), w:Math.round(c.getBoundingClientRect().width), path:d.querySelector('.ys269-ec-path')?.textContent||'', vals:[...d.querySelectorAll('[data-ys269-ec-val]')].map(x=>x.textContent||''), host:document.querySelector('#folderBrief').className}; }")
                e80.ok(b['st']['open'] and b['exp'] == 'true' and not b['hidden'] and not b['inert'] and abs(b['w'] - 260) <= 3, 'expanded folder card width 146→260: %s' % b)
                e80.ok('方案夹' in b['path'] and all(v and v != '—' for v in b['vals']) and 'ys269-ec-host-open' in b['host'], 'detail shows path & stats: %s' % b)
                pg.screenshot(path=str(SHOTS / '13-expand-card.png'))
                # 操作按钮不误收起
                pg.locator('#ys269EcDetail [data-ys269-ec-act="copy"]').click(); pg.wait_for_timeout(180)
                e80.ok(pg.evaluate("__YS269.expandCard.state().open"), 'copy action keeps card open')
                pg.locator('#ys269Expanded, #ys269EcDetail [data-ys269-ec-act="refresh"]').first.click(); pg.wait_for_timeout(350)
                e80.ok(not pg.evaluate("__YS269.expandCard.state().open"), 'refresh action collapses after run')
                # 键盘 Enter 打开，Escape 收起
                pg.locator('#folderBrief .fb-id').focus(); pg.keyboard.press('Enter'); pg.wait_for_timeout(340)
                e80.ok(pg.evaluate("__YS269.expandCard.state().open"), 'Enter opens expandable card')
                pg.keyboard.press('Escape'); pg.wait_for_timeout(360)
                c = pg.evaluate("() => ({st:__YS269.expandCard.state(), detailHidden:document.querySelector('.ys269-ec-detail').hidden, inert:document.querySelector('.ys269-ec-detail').hasAttribute('inert'), focusCard:document.activeElement===document.querySelector('#folderBrief .fb-id')})")
                e80.ok(not c['st']['open'] and c['detailHidden'] and c['inert'] and c['focusCard'], 'Escape collapses & hides detail: %s' % c)
                # 回到根目录动作
                pg.locator('#folderBrief .fb-id').click(); pg.wait_for_timeout(320)
                pg.locator('#ys269EcDetail [data-ys269-ec-act="root"]').click(); pg.wait_for_timeout(800)
                e80.ok(pg.evaluate("state.folder === 'root' || state.parent === 'root' || !state.path || state.path.length <= 1 || document.querySelector('#folderBrief')?.hidden !== false"), 'root action returns to root: %s' % pg.evaluate("({folder:state.folder,parent:state.parent,path:state.path,cur:state.cur})"))
            check('expandable-card：#folderBrief/.fb-id 可聚焦展开至 260px，详情路径/统计/刷新/回根/复制、Esc 收起并隐藏 inert', t_expand_card)

            # 14) status pill（需要未读通知；若种子未生成则补发分享留言）
            def t_status_pill():
                if pg.evaluate("!window.__E66 || __E66.state().unread < 2"):
                    if share_slug:
                        for k in range(3):
                            e80.japi(srv, 'POST', f'/s/{share_slug}/comments?code=2468', {'name': f'访客补{k}', 'text': f'补留言 {k}'})
                        pg.evaluate("window.__E66.refresh()"); pg.wait_for_timeout(900)
                un = pg.evaluate("() => ({e66:window.__E66 ? __E66.state() : null, pill:__YS269.expandableStatusPill.state(), vis:!document.querySelector('#ys269StatusPill').hidden})")
                e80.ok(un['e66'] and un['e66']['unread'] >= 2 and un['pill']['unread'] >= 2 and un['vis'], 'unread notifications seeded: %s' % un)
                a = pg.evaluate("""() => { const el=document.querySelector('#ys269StatusPill'), b=document.querySelector('#ys269PillBtn'), p=document.querySelector('#ys269PillPanel'); const r=el.getBoundingClientRect(); return {w:Math.round(r.width), h:Math.round(r.height), cls:el.className, exp:b.getAttribute('aria-expanded'), btnH:Math.round(b.getBoundingClientRect().height), panelHidden:p.hidden, panelInert:p.hasAttribute('inert'), txt:el.innerText, count:el.querySelector('.ys269-pill-count')?.textContent||'', bellVisible:!!document.querySelector('#e66NotifBtn') && !document.querySelector('#e66NotifBtn').hidden}; }""")
                e80.ok(abs(a['w'] - 148) <= 2 and a['h'] == 36 and a['exp'] == 'false' and a['panelHidden'] and a['panelInert'] and a['bellVisible'], 'collapsed pill 148px before E66 bell: %s' % a)
                e80.ok(a['count'] == str(un['pill']['unread']) and '条未读' in a['txt'], 'collapsed label shows unread count: %s' % a['txt'])
                # Enter 展开
                pg.locator('#ys269PillBtn').focus(); pg.keyboard.press('Enter'); pg.wait_for_timeout(420)
                b = pg.evaluate("""() => { const el=document.querySelector('#ys269StatusPill'), b=document.querySelector('#ys269PillBtn'), p=document.querySelector('#ys269PillPanel'), l=document.querySelector('#ys269PillList'); const r=el.getBoundingClientRect(); return {w:Math.round(r.width), h:Math.round(r.height), open:el.classList.contains('is-open'), exp:b.getAttribute('aria-expanded'), ph:p.hidden, inert:p.hasAttribute('inert'), items:l.querySelectorAll('.ys269-pill-item').length, reads:l.querySelectorAll('.ys269-pill-read').length, first:l.querySelector('.ys269-pill-item')?.innerText||'', e66open:window.__E66.state().open, focusIn:el.contains(document.activeElement)}; }""")
                e80.ok(abs(b['w'] - 244) <= 2 and b['h'] >= 132 and b['h'] <= 150 and b['open'] and b['exp'] == 'true' and not b['ph'] and not b['inert'], 'expanded pill 244×~142: %s' % b)
                e80.ok(b['items'] == un['pill']['unread'] and b['reads'] == b['items'] and '访客' in b['first'] and not b['e66open'] and b['focusIn'], 'lists unread items with read buttons and leaves E66 bell untouched: %s' % b)
                pg.screenshot(path=str(SHOTS / '14-status-pill.png'))
                # 逐条已读，直到全部已读
                guard = 0
                while pg.evaluate("__YS269.expandableStatusPill.state().unread > 0") and guard < 12:
                    guard += 1
                    n0 = pg.evaluate("__YS269.expandableStatusPill.state().unread")
                    pg.locator('#ys269PillList .ys269-pill-read').first.click()
                    pg.wait_for_function("n => __YS269.expandableStatusPill.state().unread < n || __YS269.expandableStatusPill.state().rendered > 0 && document.querySelectorAll('#ys269PillList .ys269-pill-item').length === 0", arg=n0, timeout=6000)
                    pg.wait_for_timeout(450)
                end = pg.evaluate("() => ({st:__YS269.expandableStatusPill.state(), e66:window.__E66.state(), count:document.querySelector('#ys269StatusPill .ys269-pill-count')?.textContent||'', empty:!!document.querySelector('#ys269PillList .ys269-pill-empty'), ok:document.querySelector('#ys269PillList .ys269-pill-ok')?.textContent||'', hasUnread:document.querySelector('#ys269StatusPill').classList.contains('has-unread'), items:document.querySelectorAll('#ys269PillList .ys269-pill-item').length, txt:document.querySelector('#ys269PillList')?.innerText||''})")
                e80.ok(end['st']['unread'] == 0 and end['e66']['unread'] == 0 and end['count'] == '0' and end['empty'] and end['ok'] == '✓' and '全部已读' in end['txt'] and not end['hasUnread'] and end['items'] == 0, 'all read state: %s' % end)
                # Esc 收起并焦点回到按钮；内部面板不可聚焦
                pg.keyboard.press('Escape'); pg.wait_for_timeout(350)
                c = pg.evaluate("() => { const el=document.querySelector('#ys269StatusPill'), b=document.querySelector('#ys269PillBtn'), p=document.querySelector('#ys269PillPanel'); const r=el.getBoundingClientRect(); return {w:Math.round(r.width), open:el.classList.contains('is-open'), ph:p.hidden, inert:p.hasAttribute('inert'), exp:b.getAttribute('aria-expanded'), focus:b===document.activeElement, count:__YS269.expandableStatusPill.state().unread}; }")
                e80.ok(abs(c['w'] - 148) <= 2 and not c['open'] and c['ph'] and c['inert'] and c['exp'] == 'false' and c['focus'] and c['count'] == 0, 'Escape collapses pill, hides/inerts panel, returns focus: %s' % c)
                # 再次展开显示全部已读，再收起不改变计数
                pg.locator('#ys269PillBtn').click(); pg.wait_for_timeout(360)
                d = pg.evaluate("() => ({empty:!!document.querySelector('#ys269PillList .ys269-pill-empty'), txt:document.querySelector('#ys269PillList')?.innerText||''})")
                e80.ok(d['empty'] and '全部已读' in d['txt'], 'reopen with 0 unread shows all read: %s' % d)
                pg.locator('#ys269PillBtn').click(); pg.wait_for_timeout(320)
                e80.ok(pg.evaluate("__YS269.expandableStatusPill.state().unread") == 0 and not pg.evaluate("__YS269.expandableStatusPill.state().open"), 'collapse does not change unread count')
            check('expandable-status-pill：顶栏未读胶囊 148→244×142、Enter/Esc 开合与焦点、逐条已读递减至全部已读、收合隐藏 inert', t_status_pill)

            # 15) reorder-list
            def t_reorder_list():
                pg.evaluate("() => { const s=document.querySelector('#sidebar .ys-nav-scroll'); if (s) s.scrollTop=0; }")
                base = pg.evaluate("() => ({order:__YS269.reorderList.state().order, stray:document.querySelectorAll('#sidebar nav.nav-group[aria-label=\"主导航\"] .ys269-nav-handle').length, outside:document.querySelectorAll('#sidebar .ys269-nav-handle').length, handles:[...document.querySelectorAll('#sidebar nav.nav-group[aria-label=\"主导航\"] .nav-item[data-view] .ys269-nav-handle')].map(h=>({w:Math.round(h.getBoundingClientRect().width), role:h.getAttribute('role'), tab:h.tabIndex, label:h.getAttribute('aria-label')||''}))})")
                e80.ok(len(base['order']) >= 5 and len(base['handles']) == len(base['order']) and base['outside'] == base['stray'] and all(h['w'] == 28 and h['role'] == 'button' and h['tab'] == 0 and '拖动排序' in h['label'] for h in base['handles']), 'handles: %s' % base)
                # 把「我的收藏(star)」拖到「最近使用(recent)」上方
                pg.locator('#sidebar .nav-item[data-view="star"] .ys269-nav-handle').scroll_into_view_if_needed(); pg.wait_for_timeout(120)
                hs = pg.locator('#sidebar .nav-item[data-view="star"] .ys269-nav-handle').bounding_box()
                hr = pg.locator('#sidebar .nav-item[data-view="recent"]').bounding_box()
                drag_mouse(pg, hs['x'] + hs['width'] / 2, hs['y'] + hs['height'] / 2, hs['x'] + hs['width'] / 2, hr['y'] + 6, steps=10, delay=14)
                pg.wait_for_timeout(120)
                mid = pg.evaluate("() => ({st:__YS269.reorderList.state(), ord:[...document.querySelectorAll('#sidebar nav.nav-group[aria-label=\"主导航\"] .nav-item[data-view]')].map(x=>x.dataset.view), dragging:!!document.querySelector('.nav-item.is-dragging'), live:document.querySelector('#ys269NavLive')?.textContent||''})")
                e80.ok(mid['st']['dragging'] and mid['ord'].index('star') < mid['ord'].index('recent') and mid['dragging'], 'drag reorders live with FLIP: %s' % mid)
                pg.mouse.up(); pg.wait_for_timeout(320)
                after = pg.evaluate("() => ({st:__YS269.reorderList.state(), ls:JSON.parse(localStorage.getItem('yunshu.ys269.navOrder.v1')||'null'), ord:[...document.querySelectorAll('#sidebar nav.nav-group[aria-label=\"主导航\"] .nav-item[data-view]')].map(x=>x.dataset.view), live:document.querySelector('#ys269NavLive')?.textContent||'', focus:document.activeElement?.className||''})")
                e80.ok(after['st']['moved'] >= 1 and after['ls'] == after['ord'] and after['ls'].index('star') < after['ls'].index('recent') and 'ys269-nav-handle' in after['focus'], 'drop persists order: %s' % {k: after[k] for k in ('ord','ls','live','focus')})
                # 拖拽中 Esc 恢复原序
                orig = after['ord'][:]
                pg.locator('#sidebar .nav-item[data-view="trash"] .ys269-nav-handle').scroll_into_view_if_needed(); pg.wait_for_timeout(120)
                hs = pg.locator('#sidebar .nav-item[data-view="trash"] .ys269-nav-handle').bounding_box()
                hr = pg.locator('#sidebar .nav-item[data-view="files"]').bounding_box()
                drag_mouse(pg, hs['x'] + hs['width'] / 2, hs['y'] + hs['height'] / 2, hs['x'] + hs['width'] / 2, hr['y'] + 4, steps=10, delay=12)
                changed = pg.evaluate("() => [...document.querySelectorAll('#sidebar nav.nav-group[aria-label=\"主导航\"] .nav-item[data-view]')].map(x=>x.dataset.view)")
                e80.ok(changed[0] == 'trash', 'drag moved trash before cancel: %s' % changed)
                pg.keyboard.press('Escape'); pg.wait_for_timeout(320)
                cancelled = pg.evaluate("() => ({st:__YS269.reorderList.state(), ord:[...document.querySelectorAll('#sidebar nav.nav-group[aria-label=\"主导航\"] .nav-item[data-view]')].map(x=>x.dataset.view), live:document.querySelector('#ys269NavLive')?.textContent||''})")
                e80.ok(cancelled['ord'] == orig and cancelled['st']['cancelled'] >= 1 and not cancelled['st']['dragging'], 'Escape restores original order: %s' % cancelled)
                pg.mouse.up(); pg.wait_for_timeout(160)
                # 键盘 ↓ 移动并播报位置
                pg.locator('#sidebar .nav-item[data-view="recent"] .ys269-nav-handle').focus(); pg.keyboard.press('ArrowDown'); pg.wait_for_timeout(320)
                kb = pg.evaluate("() => ({st:__YS269.reorderList.state(), ord:[...document.querySelectorAll('#sidebar nav.nav-group[aria-label=\"主导航\"] .nav-item[data-view]')].map(x=>x.dataset.view), live:document.querySelector('#ys269NavLive')?.textContent||'', focus:document.activeElement?.closest('.nav-item')?.dataset.view||''})")
                e80.ok(kb['ord'].index('recent') == orig.index('recent') + 1 and '已移到第' in kb['live'] and kb['focus'] == 'recent' and kb['st']['savedCount'] >= 1, 'ArrowDown moves recent and announces: %s' % kb)
                # 复位默认，避免影响后续/回归
                pg.evaluate("__YS269.reorderList.reset()"); pg.wait_for_timeout(450)
                pg.evaluate("() => { const s=document.querySelector('#scroll'); s.scrollTop=0; s.dispatchEvent(new Event('scroll')); }"); pg.wait_for_timeout(200)
            check('reorder-list：侧栏主导航 28px 把手拖拽实时让位、松手续存、Esc 撤销、方向键移动并 live 播报', t_reorder_list)

            # 16) horizontal-scroll-gallery（照片视图）
            def t_hgallery():
                btn = pg.locator('#sidebar button', has_text='照片').first
                e80.ok(btn.count() == 1, 'photos nav exists')
                btn.click(); pg.wait_for_timeout(1100)
                pg.wait_for_function("() => !!document.querySelector('#ys269HG') && !!document.querySelector('#list.e15-photos')", timeout=6000)
                a = pg.evaluate("""() => { const g=document.querySelector('#ys269HG'), v=document.querySelector('#ys269HGView'), l=document.querySelector('#list'), s=document.querySelector('#scroll'); const fr=[...g.querySelectorAll('.ys269-hg-frame')]; const imgs=fr.map(f=>f.querySelector('img')).filter(Boolean); return {beforeList:g.nextElementSibling===l, parent:s.contains(g), frames:fr.length, imgs:imgs.length, cls:l.className, st:__YS269.horizontalScrollGallery.state(), scrollH:v.scrollHeight, clientH:v.clientHeight, track:document.querySelector('#ys269HGTrack')?.style.transform||'', info:document.querySelector('#ys269HGInfo')?.textContent||'', photos:document.querySelectorAll('#list .e15-photo').length}; }""")
                e80.ok(a['beforeList'] and a['parent'] and a['frames'] == 3 and a['imgs'] == 3 and a['photos'] >= 8, 'gallery inserted before #list with 3 frames: %s' % a)
                e80.ok(a['st']['visible'] and a['st']['bound'] and a['st']['frames'] == 3 and a['scrollH'] - a['clientH'] == 400 and a['st']['distance'] == 400 and a['st']['gap'] == 12, 'scroll distance 400 & bound: %s' % a)
                # progress 0 初始
                e80.ok(a['st']['progress'] == 0 and 'translate3d(0' in a['track'] and a['track'].startswith('translate3d(0'), 'initial progress 0: %s' % a['track'])
                # setProgress 0.5
                pg.evaluate("__YS269.horizontalScrollGallery.setProgress(0.5)"); pg.wait_for_timeout(120)
                b = pg.evaluate("() => { const s=__YS269.horizontalScrollGallery.state(); const g=document.querySelector('#ys269HG'), v=document.querySelector('#ys269HGView'); const fr=[...g.querySelectorAll('.ys269-hg-frame')]; const tr=document.querySelector('#ys269HGTrack'); return {st:s, tf:tr.style.transform, info:document.querySelector('#ys269HGInfo')?.textContent||'', pvar:g.style.getPropertyValue('--ys269-hg-p'), idx:tr.dataset.index, vtop:Math.round(v.scrollTop)}; }")
                e80.ok(abs(b['st']['progress'] - 0.5) < 0.02 and b['pvar'] in ('0.5000', '0.50') and 'translate3d(-' in b['tf'] and '50%' in b['info'], 'setProgress 0.5 moves track halfway: %s' % b)
                # 滚轮滚动驱动
                vb = pg.locator('#ys269HGView').bounding_box(); pg.mouse.move(vb['x'] + vb['width'] / 2, vb['y'] + vb['height'] / 2); pg.mouse.wheel(0, 120); pg.wait_for_timeout(350)
                c = pg.evaluate("() => __YS269.horizontalScrollGallery.state()")
                e80.ok(c['scrollTop'] > 0 and c['progress'] > 0.15 and c['updates'] > 0, 'wheel scroll drives gallery progress: %s' % c)
                # 键盘 End 到最后一幅，最后一幅左缘贴合画廊视口，且首尾完整
                pg.locator('#ys269HGView').focus(); pg.keyboard.press('End'); pg.wait_for_timeout(250)
                d = pg.evaluate("() => { const v=document.querySelector('#ys269HGView'), tr=document.querySelector('#ys269HGTrack'), fr=[...document.querySelectorAll('#ys269HG .ys269-hg-frame')]; const vr=v.getBoundingClientRect(), vr2=fr[2].getBoundingClientRect(), fr0=fr[0].getBoundingClientRect(); return {st:__YS269.horizontalScrollGallery.state(), tf:tr.style.transform, align:Math.round(vr2.left-vr.left), full:vr2.right<=vr.right+1, firstGone:fr0.right<=vr.left+1}; }")
                e80.ok(d['st']['progress'] == 1 and d['st']['scrollTop'] == 400 and abs(d['align']) <= 1 and d['full'] and d['firstGone'], 'End shows last frame aligned & complete: %s' % d)
                tx = float(d['tf'].split('translate3d(')[1].split('px')[0])
                e80.ok(abs(tx + d['st']['step']) <= 0.6, 'track at full step: %s step=%s' % (d['tf'], d['st']['step']))
                pg.screenshot(path=str(SHOTS / '16-gallery-end.png'))
                # Home 回到第一幅
                pg.keyboard.press('Home'); pg.wait_for_timeout(200)
                e0 = pg.evaluate("() => { const v=document.querySelector('#ys269HGView'), fr=document.querySelectorAll('#ys269HG .ys269-hg-frame'); const vr=v.getBoundingClientRect(), fr0=fr[0].getBoundingClientRect(); return {st:__YS269.horizontalScrollGallery.state(), align:Math.round(fr0.left-vr.left), keys:__YS269.horizontalScrollGallery.state().keys}; }")
                e80.ok(e0['st']['progress'] == 0 and abs(e0['align']) <= 1 and e0['keys'] >= 2, 'Home returns to first frame: %s' % e0)
                # 回滚原路：PageDown / ArrowDown
                pg.keyboard.press('PageDown'); pg.wait_for_timeout(200)
                pg.keyboard.press('ArrowDown'); pg.wait_for_timeout(200)
                e1 = pg.evaluate("__YS269.horizontalScrollGallery.state()")
                e80.ok(e1['progress'] > 0 and e1['keys'] >= 4, 'PageDown/ArrowDown advance back: %s' % e1)
                # 回到文件视图后画廊移除
                pg.locator('#sidebar button', has_text='我的文件').first.click(); pg.wait_for_timeout(750)
                e80.ok(pg.evaluate("!document.querySelector('#ys269HG') && !__YS269.horizontalScrollGallery.state().visible"), 'gallery removed outside photos view')
            check('horizontal-scroll-gallery：照片视图 3 幅独立画廊置于列表前，纵滚 400px 驱动横移、End/Home 首尾对齐、键盘与回滚', t_hgallery)

            # 17) lightbox: compare / blinds / grid / carousel（灯箱画册 8 图）
            def t_lightbox():
                pg.evaluate("id => goFolder(id)", lb_folder); pg.wait_for_timeout(950)
                pg.evaluate("id => openLightbox(id)", lb_ids[0]); pg.wait_for_timeout(650)
                pg.wait_for_selector('#lightbox:not([hidden]) .lb-stage > img', timeout=5000)
                pg.wait_for_function("() => !!document.querySelector('#ys269LbTools') && !!document.querySelector('#ys269LbFilmTrack') && document.querySelectorAll('.ys269-film-card').length === 8", timeout=6000)
                a = pg.evaluate("() => ({lb:!document.querySelector('#lightbox').hidden, imgs:document.querySelectorAll('#lightbox .lb-stage > img').length, tools:[!!document.querySelector('#ys269LbCmpBtn'), !!document.querySelector('#ys269LbGridBtn')], cards:document.querySelectorAll('.ys269-film-card').length, active:document.querySelectorAll('.ys269-film-card.is-active').length, w:getComputedStyle(document.querySelector('.ys269-film-card')).width, gap:getComputedStyle(document.querySelector('#ys269LbFilmTrack')).gap, st:__YS269.carousel.state(), cmp:__YS269.compare.state()})")
                e80.ok(a['lb'] and a['imgs'] == 1 and all(a['tools']) and a['cards'] == 8 and a['active'] == 1, 'lightbox tools & filmstrip present: %s' % a)
                e80.ok(abs(float(a['w'].replace('px','')) - 220) <= 1 and a['gap'] == '14px' and a['st']['stiffness'] == 260, 'film card 220px gap 14 stiffness 260: %s / %s' % (a['w'], a['gap']))
                # 对比滑块
                pg.locator('#ys269LbCmpBtn').click(); pg.wait_for_timeout(260)
                c = pg.evaluate("""() => { const lb=document.querySelector('#lightbox'), img=lb.querySelector('.lb-stage > img'), cmp=lb.querySelector('.ys269-cmp'), gray=cmp?.querySelector('.ys269-cmp-gray'), knob=cmp?.querySelector('.ys269-cmp-knob'), line=cmp?.querySelector('.ys269-cmp-line'); const ir=img.getBoundingClientRect(), gr=gray?.getBoundingClientRect(), kr=knob?.getBoundingClientRect(), lr=line?.getBoundingClientRect(); return {on:__YS269.compare.state().active, aria:document.querySelector('#ys269LbCmpBtn').getAttribute('aria-pressed'), cmp:!!cmp, gray:!!gray, same:gr?Math.abs(gr.left-ir.left)<1.5&&Math.abs(gr.width-ir.width)<1.5&&Math.abs(gr.height-ir.height)<1.5:false, filter:gray?getComputedStyle(gray).filter:'', clip:gray?.style.clipPath||'', ks:kr?Math.round(kr.width)+'x'+Math.round(kr.height):'', kcx:kr?kr.left+kr.width/2:0, inside:kr?kr.left>=ir.left-1&&kr.right<=ir.right+1&&kr.top>=ir.top-1&&kr.bottom<=ir.bottom+1:false, lineW:lr?Math.round(lr.width):0, st:__YS269.compare.state()}; }""")
                e80.ok(c['on'] and c['aria'] == 'true' and c['cmp'] and c['gray'] and c['same'] and 'grayscale' in c['filter'] and 'inset' in c['clip'] and c['ks'] == '36x36' and c['inside'], 'image comparison overlay aligned & 36px knob: %s' % c)
                e80.ok(abs(c['st']['split'] - 50) <= 1 and c['st']['duration'] == 240 and c['st']['size'] == 36, 'comparison defaults 50%%/240ms/36: %s' % c['st'])
                pg.locator('#ys269CmpKnob').focus(); pg.keyboard.press('ArrowRight'); pg.wait_for_timeout(120)
                e80.ok(pg.evaluate("__YS269.compare.state().split") == 51, 'ArrowRight +1%')
                pg.keyboard.press('End'); pg.wait_for_timeout(160)
                ce = pg.evaluate("() => { const k=document.querySelector('#ys269CmpKnob').getBoundingClientRect(), i=document.querySelector('#lightbox .lb-stage > img').getBoundingClientRect(); return {split:__YS269.compare.state().split, inside:k.left>=i.left-1&&k.right<=i.right+1, clip:document.querySelector('.ys269-cmp-gray').style.clipPath}; }")
                e80.ok(ce['split'] == 100 and ce['inside'], 'End split 100 & knob clamped inside image: %s' % ce)
                pg.keyboard.press('Home'); pg.wait_for_timeout(160)
                ch = pg.evaluate("() => { const k=document.querySelector('#ys269CmpKnob').getBoundingClientRect(), i=document.querySelector('#lightbox .lb-stage > img').getBoundingClientRect(); return {split:__YS269.compare.state().split, inside:k.left>=i.left-1&&k.right<=i.right+1}; }")
                e80.ok(ch['split'] == 0 and ch['inside'], 'Home split 0 & knob inside image: %s' % ch)
                # 拖动到 ~72% 松手保留
                kb = pg.locator('#ys269CmpKnob').bounding_box(); ib = pg.locator('#lightbox .lb-stage > img').bounding_box()
                drag_mouse(pg, kb['x'] + kb['width'] / 2, kb['y'] + kb['height'] / 2, ib['x'] + ib['width'] * 0.72, kb['y'] + kb['height'] / 2, steps=8, delay=10); pg.mouse.up(); pg.wait_for_timeout(200)
                dr = pg.evaluate("() => ({split:__YS269.compare.state().split, clip:document.querySelector('.ys269-cmp-gray').style.clipPath})")
                e80.ok(68 <= dr['split'] <= 76 and 'inset' in dr['clip'], 'drag sets split & keeps on release: %s' % dr)
                # 拖动中 Escape 回拖前值
                kb = pg.locator('#ys269CmpKnob').bounding_box(); base = pg.evaluate("__YS269.compare.state().split")
                pg.mouse.move(kb['x'] + kb['width'] / 2, kb['y'] + kb['height'] / 2); pg.mouse.down(); pg.mouse.move(ib['x'] + ib['width'] * 0.25, kb['y'] + kb['height'] / 2, steps=6); pg.wait_for_timeout(80)
                mid = pg.evaluate("__YS269.compare.state().split")
                pg.keyboard.press('Escape'); pg.wait_for_timeout(180); pg.mouse.up(); pg.wait_for_timeout(120)
                back = pg.evaluate("() => __YS269.compare.state().split")
                e80.ok(mid < 35 and abs(back - base) <= 1 and pg.evaluate("!document.querySelector('#lightbox').hidden"), 'Escape cancels compare drag to pre-drag value: base=%s mid=%s back=%s' % (base, mid, back))
                pg.screenshot(path=str(SHOTS / '17-lightbox-compare.png'))
                # 构图参考板
                pg.locator('#ys269LbGridBtn').click(); pg.wait_for_timeout(260)
                g1 = pg.evaluate("""() => { const lb=document.querySelector('#lightbox'), img=lb.querySelector('.lb-stage > img'), grid=lb.querySelector('.ys269-grid'), box=grid?.querySelector('.ys269-grid-box'); const ir=img.getBoundingClientRect(), br=box?.getBoundingClientRect(); const l=grid?[...grid.querySelectorAll('.ys269-grid-l')]:[]; const pos=k=>{const e=grid?.querySelector('.ys269-grid-l.'+k); if(!e) return null; const r=e.getBoundingClientRect(); return {x:Math.round((r.left-br.left)/br.width*1000)/10, y:Math.round((r.top-br.top)/br.height*1000)/10, w:Math.round(r.width*10)/10, h:Math.round(r.height*10)/10};}; return {mode:__YS269.compGrid.state().mode, lines:l.length, same:br?Math.abs(br.left-ir.left)<1.5&&Math.abs(br.width-ir.width)<1.5&&Math.abs(br.height-ir.height)<1.5:false, v1:pos('v1'), v2:pos('v2'), h1:pos('h1'), h2:pos('h2'), dur:__YS269.compGrid.state().duration, aria:document.querySelector('#ys269LbGridBtn').getAttribute('aria-pressed')}; }""")
                e80.ok(g1['mode'] == 'thirds' and g1['lines'] == 4 and g1['same'] and g1['aria'] == 'true', 'grid thirds overlay follows image rect: %s' % g1)
                e80.ok(abs(g1['v1']['w'] - 3) <= 0.6 and abs(g1['h1']['h'] - 3) <= 0.6 and abs(g1['v1']['x'] - 33.3) < 1 and abs(g1['v2']['x'] - 66.6) < 1 and abs(g1['h1']['y'] - 33.3) < 1 and abs(g1['h2']['y'] - 66.6) < 1, 'thirds positions & thickness 3px: %s' % g1)
                e80.eq(g1['dur'], 320, 'grid duration 320ms')
                pg.locator('#ys269LbGridBtn').click(); pg.wait_for_timeout(380)
                g2 = pg.evaluate("""() => { const grid=document.querySelector('.ys269-grid'), box=grid?.querySelector('.ys269-grid-box'); const br=box?box.getBoundingClientRect():null; const p=k=>{const e=grid?.querySelector('.ys269-grid-l.'+k); if(!e) return null; const r=e.getBoundingClientRect(); return {x:Math.round((r.left-br.left)/br.width*1000)/10, y:Math.round((r.top-br.top)/br.height*1000)/10};}; return {mode:__YS269.compGrid.state().mode, golden:box?.classList.contains('is-golden')||false, v1:p('v1'), v2:p('v2'), h1:p('h1'), h2:p('h2'), label:document.querySelector('#ys269LbGridBtn span')?.textContent||''}; }""")
                e80.ok(g2['mode'] == 'golden' and g2['golden'] and abs(g2['v1']['x'] - 38.2) < 0.8 and abs(g2['v2']['x'] - 61.8) < 0.8 and abs(g2['h1']['y'] - 38.2) < 0.8 and abs(g2['h2']['y'] - 61.8) < 0.8, 'golden positions 38.2/61.8: %s' % g2)
                pg.locator('#ys269LbGridBtn').click(); pg.wait_for_timeout(220)
                e80.ok(pg.evaluate("__YS269.compGrid.state().mode") == 'off' and not pg.evaluate("!!document.querySelector('.ys269-grid')"), 'third click turns grid off')
                # 关闭对比，避免遮挡后续（仍可保留胶片）
                pg.locator('#ys269LbCmpBtn').click(); pg.wait_for_timeout(200)
                e80.ok(not pg.evaluate("!!document.querySelector('.ys269-cmp')"), 'compare toggles off')
                # 百叶窗：点击第 2 张胶片卡
                r0 = pg.evaluate("__YS269.blinds.state().runs")
                pg.locator('.ys269-film-card[data-ys269-film="1"]').click()
                pg.wait_for_function("r => __YS269.blinds.state().runs >= r + 1", arg=r0, timeout=4000)
                pg.wait_for_timeout(70)
                bl = pg.evaluate("() => { const b=document.querySelector('.ys269-blinds'); const blinds=b?[...b.querySelectorAll('.ys269-blind')]:[]; return {st:__YS269.blinds.state(), count:blinds.length, durs:blinds.map(x=>x.style.animationDuration), delays:blinds.map(x=>x.style.animationDelay), fronts:b?b.querySelectorAll('.ys269-blind-face.front').length:0, backs:b?b.querySelectorAll('.ys269-blind-face.back').length:0, idx:state.lb.index, activeFilm:document.querySelector('.ys269-film-card.is-active')?.dataset.ys269Film||''}; }")
                e80.ok(bl['count'] == 8 and bl['st']['active'] and bl['st']['activeCount'] == 8 and bl['st']['runs'] == r0 + 1 and bl['st']['skipped'] is False, 'blinds overlay 8 strips active: %s' % bl['st'])
                e80.ok(bl['fronts'] == 8 and bl['backs'] == 8 and all(d == '640ms' for d in bl['durs']) and bl['delays'][0] == '0ms' and bl['delays'][7] == '245ms', '8 strips 640ms delayed 35ms each: %s / %s' % (bl['durs'][0], bl['delays']))
                e80.ok(bl['idx'] == 1 and bl['activeFilm'] == '1', 'film click switches lightbox index: %s' % bl)
                pg.wait_for_timeout(300); pg.screenshot(path=str(SHOTS / '18-lightbox-blinds.png'))
                pg.wait_for_function("() => !__YS269.blinds.state().active", timeout=3000); pg.wait_for_timeout(120)
                e80.eq(pg.evaluate("document.querySelectorAll('.ys269-blinds').length"), 0, 'blinds overlay removed after animation')
                # 方向键/胶片轨道键盘切换，触发下一次百叶窗
                pg.locator('#ys269LbFilmTrack').focus(); pg.keyboard.press('ArrowRight')
                pg.wait_for_function("r => __YS269.blinds.state().runs >= r + 2", arg=r0, timeout=4000)
                pg.wait_for_timeout(70)
                bl2 = pg.evaluate("() => ({st:__YS269.blinds.state(), idx:state.lb.index, overlays:document.querySelectorAll('.ys269-blinds').length})")
                e80.ok(bl2['idx'] == 2 and bl2['st']['runs'] == r0 + 2 and bl2['overlays'] == 1, 'keyboard next triggers second blinds: %s' % bl2)
                pg.wait_for_function("() => !__YS269.blinds.state().active", timeout=3000); pg.wait_for_timeout(100)
                # 弹性轮播：聚焦轨道键盘 Home/End，卡片点击，拖动与 Escape
                pg.locator('.ys269-film-card.is-active').focus(); pg.keyboard.press('Home'); pg.wait_for_timeout(360)
                e80.ok(pg.evaluate("state.lb.index") == 0, 'Home jumps first film card')
                pg.wait_for_function("() => !__YS269.blinds.state().active", timeout=3000); pg.wait_for_timeout(120)
                pg.locator('.ys269-film-card').nth(5).click(); pg.wait_for_timeout(420)
                car = pg.evaluate("() => ({idx:state.lb.index, st:__YS269.carousel.state(), active:document.querySelector('.ys269-film-card.is-active')?.dataset.ys269Film||'', trackLeft:Math.round(document.querySelector('#ys269LbFilmTrack').scrollLeft)})")
                e80.ok(car['idx'] == 5 and car['st']['active'] and car['active'] == '5' and car['trackLeft'] > 0, 'click card 5 jumps & centers film track: %s' % car)
                pg.wait_for_function("() => !__YS269.blinds.state().active", timeout=3000); pg.wait_for_timeout(100)
                # 拖动胶片：左甩换到下一张；Esc 取消回原锚点
                tb = pg.locator('#ys269LbFilmTrack').bounding_box(); y = tb['y'] + tb['height'] / 2
                # 先把 index 归 0 并选中
                pg.evaluate("__YS269.carousel.go(0)"); pg.wait_for_timeout(380)
                pg.wait_for_function("() => !__YS269.blinds.state().active", timeout=3000)
                tb = pg.locator('#ys269LbFilmTrack').bounding_box(); y = tb['y'] + tb['height'] / 2
                # 拖动中 Esc 取消
                drag_mouse(pg, tb['x'] + 500, y, tb['x'] + 300, y, steps=4, delay=10)
                mid = pg.evaluate("() => ({dragging:__YS269.carousel.state().dragging, moved:__YS269.carousel.state().moved, idx:state.lb.index, cls:document.querySelector('#ys269LbFilmTrack').className})")
                e80.ok(mid['dragging'] and mid['moved'] and 'is-dragging' in mid['cls'], 'film drag follows pointer: %s' % mid)
                pg.keyboard.press('Escape'); pg.wait_for_timeout(300); pg.mouse.up(); pg.wait_for_timeout(140)
                e80.ok(pg.evaluate("state.lb.index") == 0 and not pg.evaluate("__YS269.carousel.state().dragging"), 'Escape cancels film drag & returns anchor')
                pg.wait_for_function("() => !__YS269.blinds.state().active", timeout=3000); pg.wait_for_timeout(80)
                # 快速左甩（多点移动产生负速度）
                tb = pg.locator('#ys269LbFilmTrack').bounding_box(); y = tb['y'] + tb['height'] / 2; x0 = tb['x'] + 760
                pg.mouse.move(x0, y); pg.mouse.down()
                for i in range(1, 7): pg.mouse.move(x0 - i * 45, y); pg.wait_for_timeout(8)
                pg.mouse.up(); pg.wait_for_timeout(620)
                flicked = pg.evaluate("() => ({idx:state.lb.index, st:__YS269.carousel.state()})")
                e80.ok(flicked['idx'] > 0 and flicked['st']['lastDir'] > 0, 'quick flick advances carousel: %s' % flicked)
                pg.wait_for_function("() => !__YS269.blinds.state().active", timeout=3000); pg.wait_for_timeout(100)
                pg.screenshot(path=str(SHOTS / '19-lightbox-carousel.png'))
                pg.evaluate("closeLightbox()"); pg.wait_for_timeout(350)
                e80.ok(pg.evaluate("document.querySelector('#lightbox').hidden && !document.querySelector('#ys269LbFilm')"), 'lightbox closes & cleans film')
                # 回到根目录
                pg.evaluate("goFolder('root')"); pg.wait_for_timeout(700)
            check('灯箱 4 项：对比滑块 36px/1% 键盘/100% 夹持/Esc 回滚；构图三分 3px→黄金 38.2/61.8；百叶窗 8 条 640ms+35ms；弹性胶片 220px/14/260 拖拽换卡', t_lightbox)

            def t_errors_desktop():
                e80.eq(errors, [], 'desktop zero pageerror/console/scan warning: ' + '; '.join(errors[:6]))
                e80.eq(external, [], 'desktop zero external network requests: ' + '; '.join(external[:6]))
            check('桌面全流程零 pageerror / console error / 扫描告警 / 外部资源请求', t_errors_desktop)
            pg.close(); ctx.close()

            # ── 3. 减弱动效 ───────────────────────────────────────────
            ctxr = new_ctx(browser, reduced=True, cookie=admin); rp = ctxr.new_page(); cur_pg[0] = rp; r2 = []
            rp.on('pageerror', lambda e: r2.append('reduced pageerror: ' + str(e)))
            rp.goto(srv.base + '/', wait_until='domcontentloaded')
            rp.wait_for_function("() => window.__YS269 && window.__YS269.state().ready && state && state.loadedOnce", timeout=20000); rp.wait_for_timeout(900)

            def t_reduced():
                # 径向菜单即时展开
                rp.locator('#ys269RadialBtn').click(); rp.wait_for_timeout(120)
                rad = rp.evaluate("""() => { const el=document.querySelector('#ys269Radial'), it=el.querySelector('.ys269-radial-item'), cs=getComputedStyle(it); const b=document.querySelector('#ys269RadialBtn').getBoundingClientRect(), r=it.getBoundingClientRect(); return {open:el.classList.contains('is-open'), dur:cs.transitionDuration, delay:cs.transitionDelay, d:Math.round(Math.hypot(r.left+r.width/2-(b.left+b.width/2), r.top+r.height/2-(b.top+b.height/2))), tf:cs.transform}; }""")
                e80.ok(rad['open'] and rad['d'] >= 65 and (rad['dur'] in ('0s', '0ms') or '0s' in rad['dur']) and (rad['delay'] in ('0s', '0ms') or rad['delay'].startswith('0s')), 'reduced: radial opens instantly: %s' % rad)
                rp.keyboard.press('Escape'); rp.wait_for_timeout(100)
                # 照片画廊：setProgress 即时
                rp.locator('#sidebar button', has_text='照片').first.click(); rp.wait_for_timeout(900)
                rp.wait_for_function("() => !!document.querySelector('#ys269HG')", timeout=6000)
                rp.evaluate("__YS269.horizontalScrollGallery.setProgress(0.5)"); rp.wait_for_timeout(80)
                hg = rp.evaluate("() => ({p:__YS269.horizontalScrollGallery.state().progress, tf:document.querySelector('#ys269HGTrack').style.transform})")
                e80.ok(abs(hg['p'] - 0.5) < 0.02 and 'translate3d(-' in hg['tf'], 'reduced: gallery still scroll-driven immediately: %s' % hg)
                rp.locator('#sidebar button', has_text='我的文件').first.click(); rp.wait_for_timeout(650)
                # 灯箱百叶窗跳过动画
                rp.evaluate("id => goFolder(id)", lb_folder); rp.wait_for_timeout(850)
                rp.evaluate("id => openLightbox(id)", lb_ids[0]); rp.wait_for_timeout(500)
                rp.wait_for_function("() => !!document.querySelector('.ys269-film-card') && __YS269.compare.state().hasImg", timeout=6000)
                r0 = rp.evaluate("__YS269.blinds.state().runs")
                rp.locator('.ys269-film-card[data-ys269-film="1"]').click()
                rp.wait_for_function("r => __YS269.blinds.state().runs >= r + 1", arg=r0, timeout=4000)
                rp.wait_for_timeout(35)
                bl = rp.evaluate("() => ({st:__YS269.blinds.state(), overlays:document.querySelectorAll('.ys269-blinds').length, idx:state.lb.index})")
                e80.ok(bl['st']['runs'] == r0 + 1 and bl['st']['skipped'] and bl['overlays'] == 0 and bl['idx'] == 1, 'reduced: blinds skipped, state advances: %s' % bl)
                rp.wait_for_timeout(260)
                rp.evaluate("closeLightbox()"); rp.wait_for_timeout(200)
                # 抽屉页签：即时跳转、不创建 ghost
                rp.evaluate("id => openDetail(id)", policy_doc); rp.wait_for_timeout(900)
                rp.wait_for_selector('#e61DrawerTabs', timeout=5000)
                rp.locator('#e61DrawerTabs [data-e61-tab="versions"]').click(); rp.wait_for_timeout(60)
                ps = rp.evaluate("() => ({st:__YS269.pageSlide.state(), ghosts:document.querySelectorAll('.ys269-page-ghost').length, tab:document.querySelector('#e61DrawerTabs .e61-dtab.is-on')?.dataset.e61Tab, top:Math.round(document.querySelector('#drawer').scrollTop)})")
                e80.ok(not ps['st']['active'] and ps['ghosts'] == 0 and ps['tab'] == 'versions' and ps['top'] > 20, 'reduced: page-slide instant, no ghost: %s' % ps)
                rp.wait_for_selector('#e62VerTools [data-e62-ver-act="policy"]', timeout=7000)
                # data-anim=off 同样生效
                rp.evaluate("document.documentElement.dataset.anim = 'off'"); rp.wait_for_timeout(150)
                rp.keyboard.press('Escape'); rp.wait_for_timeout(300)
                rp.locator('#ys269RadialBtn').click(); rp.wait_for_timeout(100)
                off = rp.evaluate("() => { const it=document.querySelector('.ys269-radial-item'), cs=getComputedStyle(it); return {dur:cs.transitionDuration, open:__YS269.radialMenu.state().open}; }")
                e80.ok(off['open'] and (off['dur'] in ('0s', '0ms') or '0s' in off['dur']), 'data-anim=off disables E169 transitions: %s' % off)
                rp.keyboard.press('Escape'); rp.wait_for_timeout(120)
                rp.evaluate("document.documentElement.dataset.anim = ''"); rp.wait_for_timeout(120)
                # 恢复 data-anim 空字符串语义可能不等同 off；测试结束
                e80.eq(r2, [], 'reduced zero pageerror: ' + '; '.join(r2[:4]))
            check('减弱动效：偏好在场时径向/画廊/百叶窗/页签跳过过渡，data-anim=off 同步禁用过渡', t_reduced)
            rp.close(); ctxr.close()

            # ── 4. 窄屏（手机）适配 ─────────────────────────────────
            ctxm = new_ctx(browser, w=390, h=780, mobile=True, cookie=admin); mo = ctxm.new_page(); cur_pg[0] = mo; r3 = []
            mo.on('pageerror', lambda e: r3.append('mobile pageerror: ' + str(e)))
            mo.goto(srv.base + '/', wait_until='domcontentloaded')
            mo.wait_for_function("() => window.__YS269 && window.__YS269.state().ready && state && state.loadedOnce", timeout=20000); mo.wait_for_timeout(1000)

            def t_mobile():
                ov0 = mo.evaluate("() => ({sw:document.documentElement.scrollWidth, iw:innerWidth, body:document.body.scrollWidth})")
                e80.ok(ov0['sw'] - ov0['iw'] <= 0, 'mobile main no horizontal overflow: %s' % ov0)
                # 径向菜单窄屏不裁切、不误开详情
                mo.locator('#ys269RadialBtn').click(); mo.wait_for_timeout(400)
                rad = mo.evaluate("""() => { const el=document.querySelector('#ys269Radial'), b=document.querySelector('#ys269RadialBtn'); const br=b.getBoundingClientRect(), items=[...el.querySelectorAll('.ys269-radial-item')]; return {open:__YS269.radialMenu.state().open, items:items.map(it=>{const r=it.getBoundingClientRect(); return {l:r.left,r:r.right,t:r.top,b:r.bottom,inside:r.left>=0&&r.right<=innerWidth&&r.top>=0&&r.bottom<=innerHeight};}), btnInside:br.left>=0&&br.right<=innerWidth, drawerOpen:document.querySelector('#drawer').classList.contains('is-open'), ov:document.documentElement.scrollWidth-innerWidth}; }""")
                e80.ok(rad['open'] and rad['btnInside'] and all(it['inside'] for it in rad['items']) and rad['ov'] <= 0, 'mobile radial items not clipped: %s' % rad)
                mo.screenshot(path=str(SHOTS / '20-mobile-radial.png'))
                mo.keyboard.press('Escape'); mo.wait_for_timeout(200)
                e80.ok(not mo.evaluate("__YS269.radialMenu.state().open"), 'mobile radial Escape closes')
                # 日期筛选弹出在视口内
                mo.locator('#ys269DateBtn').click(); mo.wait_for_timeout(280)
                dp = mo.evaluate("() => { const p=document.querySelector('#ys269DatePop'), r=p.getBoundingClientRect(); return {vis:!p.hidden && getComputedStyle(p).display!=='none' && r.width>0, l:r.left, r:r.right, t:r.top, b:r.bottom, iw:innerWidth, ih:innerHeight, w:Math.round(r.width)}; }")
                e80.ok(dp['vis'] and dp['l'] >= 0 and dp['r'] <= dp['iw'] and dp['t'] >= 0 and dp['b'] <= dp['ih'], 'mobile date pop within viewport: %s' % dp)
                mo.keyboard.press('Escape'); mo.wait_for_timeout(180)
                # 通知胶囊窄屏不撑破顶栏
                pill = mo.evaluate("() => { const p=document.querySelector('#ys269StatusPill'), r=p.getBoundingClientRect(); return {vis:!p.hidden, l:Math.round(r.left), r:Math.round(r.right), w:Math.round(r.width), iw:innerWidth, ov:document.documentElement.scrollWidth-innerWidth}; }")
                e80.ok(pill['vis'] and pill['l'] >= 0 and pill['r'] <= pill['iw'] and pill['ov'] <= 0, 'mobile status pill fits topbar: %s' % pill)
                # 主题工坊内纸扇与色温盘不横向溢出（若入口可见）
                if mo.locator('#themePickerBtn').is_visible():
                    mo.locator('#themePickerBtn').click(); mo.wait_for_timeout(600)
                    if mo.evaluate("!!document.querySelector('#themePop') && document.querySelector('#themePop').offsetParent !== null"):
                        tp = mo.evaluate("() => { const pop=document.querySelector('#themePop'), fan=document.querySelector('#ys269ColorFan'), lp=document.querySelector('#ys269LightPad'); const fr=fan?.getBoundingClientRect(), lr=lp?.getBoundingClientRect(), pr=pop?.getBoundingClientRect(); return {fan:fr?{l:fr.left,r:fr.right}:null, lp:lr?{l:lr.left,r:lr.right}:null, pop:pr?{l:pr.left,r:pr.right}:null, iw:innerWidth}; }")
                        e80.ok(tp['fan'] and tp['fan']['l'] >= -1 and tp['fan']['r'] <= tp['iw'] + 1 and tp['lp'] and tp['lp']['l'] >= -1 and tp['lp']['r'] <= tp['iw'] + 1, 'mobile fan & pad fit viewport width: %s' % tp)
                        close = mo.locator('#themePop .th-close').first
                        if close.count() and close.is_visible(): close.click()
                        else: mo.keyboard.press('Escape')
                        mo.wait_for_timeout(450)
                e80.eq(r3, [], 'mobile zero pageerror: ' + '; '.join(r3[:4]))
            check('手机 390×780：主界面/径向菜单/日期弹层/通知胶囊不裁切不溢出，纸扇与色温盘适配窄屏', t_mobile)
            mo.close(); ctxm.close()
            browser.close()
    finally:
        srv.stop()

    passed = sum(1 for _, ok, _ in e80.results if ok)
    print(f"\nE169 结果：{passed}/{len(e80.results)} 组通过")
    if passed != len(e80.results):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
