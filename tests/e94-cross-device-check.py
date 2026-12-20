#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E94 跨设备/跨视口全面 bug 复测（Playwright / Chromium，隔离临时数据与随机端口）。
运行：python3 tests/e94-cross-device-check.py
覆盖：
  1) 登录页多次打开零匿名 4xx/429，不再触发接口限流；
  2) 844×390 / 667×375 / 320×568 登录页可滚动并完成登录；
  3) 横屏短视口个人中心底部退出登录可达且不被传输队列胶囊遮挡；
  4) 存储清理助手在 844×390 / 667×375 / 390×844 / 320×568 底部「详情」全部可达；
  5) 传输队列胶囊层级降到内容浮层以下：不压个人中心与右键菜单；
  6) 手机多选工具条左对齐、无左侧空白、横向滑动后「取消」可达；
  7) 横屏 844×390 八个核心弹层按钮全部可达、关闭按钮首屏可见；
  8) 桌面/平板/横屏顶栏标题完整显示（不再被按钮挤成「我…」），嵌套目录标题不溢出。
"""
import importlib.util, json, sys, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / '.tasks' / 'e94-cross-device-bugs'
CHROMIUM = '/usr/local/bin/chromium'
MB = 1024 * 1024

spec = importlib.util.spec_from_file_location('e57', ROOT / 'tests' / 'e57-account-motion-check.py')
e57 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e57)
LocalServer = e57.LocalServer

passed = 0
def ok(cond, msg):
    if not cond: raise AssertionError(msg)
    print('  ✓', msg)
def test(name, fn):
    global passed
    print('▶', name)
    fn(); passed += 1


def seed_db(path):
    now = '2026-12-20T00:00:00.000Z'
    items = {}
    sizes = [126, 106, 22, 17, 14, 13, 11, 9, 7, 5]
    for i, mb in enumerate(sizes):
        fid = f'f-e94-{i}'
        items[fid] = {
            'id': fid, 'name': f'e94-sample-{i:02d}.zip', 'kind': 'file', 'parent': 'root',
            'size': mb * MB, 'modified': now, 'ownerId': 'admin', 'mime': 'application/zip',
            '_rev': 1, 'hasContent': False,
        }
    items['d-e94-folder'] = {
        'id': 'd-e94-folder', 'name': '森林战场', 'kind': 'folder', 'parent': 'root',
        'size': 0, 'modified': now, 'ownerId': 'admin', 'mime': '', '_rev': 1,
    }
    db = {
        'items': items, 'shares': {}, 'users': {}, 'tomb': {}, 'hashIndex': {}, 'tombOwners': {},
        'spaceRev': {'admin': 3}, 'spaceFloorRev': {}, 'rev': 3,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(db, ensure_ascii=False), encoding='utf-8')


def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    srv = LocalServer('e94-cross', {'quotaGB': 2, 'maxFileGB': 1})
    seed_db(srv.data / 'db.json')
    srv.start()
    page_errors = []
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])

            def new_ctx(w, h, state=None, mobile=True):
                ctx = browser.new_context(viewport={'width': w, 'height': h}, is_mobile=mobile, has_touch=mobile,
                                          storage_state=state) if state else browser.new_context(
                    viewport={'width': w, 'height': h}, is_mobile=mobile, has_touch=mobile)
                ctx.on('page', lambda pg: pg.on('pageerror', lambda e: page_errors.append(str(e))))
                return ctx

            def wait_app(pg):
                pg.wait_for_function("() => window.YUNSHU_ME && state.loadedOnce && !document.getElementById('e17Gate')", timeout=15000)
                pg.wait_for_timeout(650)

            def ui_login(pg, scroll_gate=False):
                pg.goto(srv.base + '/', wait_until='domcontentloaded')
                pg.wait_for_selector('#e17Gate', timeout=8000)
                if scroll_gate:
                    pg.evaluate("() => { const g = document.getElementById('e17Gate'); g.scrollTop = g.scrollHeight; }")
                    pg.wait_for_timeout(180)
                pg.fill('#e17Email', 'admin'); pg.fill('#e17Pass', srv.token)
                pg.click('.e57-go')
                wait_app(pg)

            # ── 1. 登录页不触发匿名接口 4xx/429 ──
            def t_prelogin_no_anon():
                for i in range(4):
                    ctx = new_ctx(1280, 800, mobile=False); pg = ctx.new_page()
                    bad = []; reqs = []
                    pg.on('response', lambda r: bad.append((r.status, r.url.replace(srv.base, ''))) if r.status >= 400 else None)
                    pg.on('request', lambda r: reqs.append(r.url.replace(srv.base, '')) if r.url.startswith(srv.base) else None)
                    pg.goto(srv.base + '/', wait_until='domcontentloaded'); pg.wait_for_timeout(1300)
                    ok(len(bad) == 0, f'第 {i+1} 次打登录页无 4xx/429：{bad}')
                    for ep in ('/me', '/transfer/policy', '/notifications'):
                        ok(not any(x.split('?')[0] == ep for x in reqs), f'登录页不匿名请求 {ep}')
                    ok(pg.evaluate("() => window.YUNSHU_AUTHED === false && !!document.getElementById('e17Gate')"), '未登录判定与门禁正确')
                    ctx.close()
            test('登录页连续 4 次打开零匿名 4xx/429（不再触发 8 次/分钟接口限流）', t_prelogin_no_anon)

            # 登录态（桌面）
            c0 = new_ctx(1440, 900, mobile=False); p0 = c0.new_page(); ui_login(p0); state = c0.storage_state(); c0.close()

            # ── 2. 短视口/小屏登录页可滚动完成登录 ──
            def t_login_short_viewports():
                for (w, h) in [(844, 390), (667, 375), (320, 568)]:
                    ctx = new_ctx(w, h); pg = ctx.new_page(); bad = []
                    pg.on('response', lambda r: bad.append((r.status, r.url)) if r.status >= 400 else None)
                    pg.goto(srv.base + '/', wait_until='domcontentloaded'); pg.wait_for_selector('#e17Gate', timeout=8000)
                    g = pg.evaluate("() => { const g = document.getElementById('e17Gate'); return {sh: g.scrollHeight, ch: g.clientHeight, oy: getComputedStyle(g).overflowY}; }")
                    ok(g['sh'] > g['ch'] and g['oy'] in ('auto', 'scroll'), f'{w}×{h} 门禁可内部滚动：{g}')
                    pg.evaluate("() => { const g = document.getElementById('e17Gate'); g.scrollTop = g.scrollHeight; }"); pg.wait_for_timeout(180)
                    r = pg.evaluate("() => { const b = document.querySelector('.e57-go').getBoundingClientRect(); return {top: b.top, bottom: b.bottom, ih: innerHeight}; }")
                    ok(r['top'] >= 0 and r['bottom'] <= r['ih'] + 1, f'{w}×{h} 滚动后登录按钮完整在视口内：{r}')
                    pg.fill('#e17Email', 'admin'); pg.fill('#e17Pass', srv.token); pg.click('.e57-go')
                    wait_app(pg)
                    ok(not bad, f'{w}×{h} 登录过程无 4xx/429：{bad}')
                    pg.screenshot(path=str(SHOTS / f'login-{w}x{h}.png'))
                    ctx.close()
            test('844×390 / 667×375 / 320×568 登录页滚动后可完成登录且无 4xx', t_login_short_viewports)

            # ── 3. 横屏个人中心退出登录可达 ──
            def t_profile_landscape():
                for (w, h) in [(844, 390), (667, 375)]:
                    ctx = new_ctx(w, h, state); pg = ctx.new_page(); pg.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(pg)
                    pg.locator('.topbar .avatar').click(); pg.wait_for_selector('#pfPop:not([hidden])'); pg.wait_for_timeout(350)
                    m = pg.evaluate("() => { const p = document.getElementById('pfPop'); const r = p.getBoundingClientRect(); return {top: r.top, bottom: r.bottom, ih: innerHeight, maxH: p.style.maxHeight, sh: p.scrollHeight, ch: p.clientHeight, oy: getComputedStyle(p).overflowY}; }")
                    ok(m['top'] >= 0 and m['bottom'] <= h - 8, f'{w}×{h} 个人中心弹层不超出视口：{m}')
                    ok(m['maxH'].endswith('px') and float(m['maxH'][:-2]) <= h - 24, f'{w}×{h} placePop 按剩余高度设置 maxHeight：{m["maxH"]}')
                    pg.evaluate("() => { const p = document.getElementById('pfPop'); p.scrollTop = p.scrollHeight; }"); pg.wait_for_timeout(180)
                    lg = pg.evaluate("() => { const b = document.getElementById('pfLogout').getBoundingClientRect(); return {top: b.top, bottom: b.bottom, left: b.left, right: b.right, ih: innerHeight, iw: innerWidth}; }")
                    ok(lg['top'] >= 0 and lg['bottom'] <= lg['ih'] + 1 and lg['left'] >= 0 and lg['right'] <= lg['iw'] + 1,
                       f'{w}×{h} 滚到底后退出登录按钮完整可见：{lg}')
                    pg.screenshot(path=str(SHOTS / f'profile-{w}x{h}-fixed.png'))
                    ctx.close()
                for (w, h) in [(390, 844), (320, 568)]:
                    ctx = new_ctx(w, h, state); pg = ctx.new_page(); pg.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(pg)
                    pg.locator('.topbar .avatar').click(); pg.wait_for_selector('#pfPop:not([hidden])'); pg.wait_for_timeout(350)
                    m = pg.evaluate("() => { const p = document.getElementById('pfPop'); const r = p.getBoundingClientRect(); p.scrollTop = p.scrollHeight; const l = document.getElementById('pfLogout').getBoundingClientRect(); return {top: r.top, bottom: r.bottom, ih: innerHeight, lgTop: l.top, lgBottom: l.bottom}; }")
                    ok(m['top'] >= 0 and m['bottom'] <= h - 8, f'{w}×{h} 手机底部个人中心弹层不超出视口：{m}')
                    ok(m['lgTop'] >= 0 and m['lgBottom'] <= h + 1, f'{w}×{h} 手机个人中心滚到底退出登录完整可见：{m["lgTop"]}..{m["lgBottom"]}')
                    ctx.close()
            test('844×390 / 667×375 / 390×844 / 320×568 个人中心底部退出登录按钮可达', t_profile_landscape)

            # ── 4. 存储清理助手底部详情全部可达 ──
            def t_storage_panel_short():
                for (w, h) in [(844, 390), (667, 375), (390, 844), (320, 568)]:
                    ctx = new_ctx(w, h, state); pg = ctx.new_page(); pg.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(pg)
                    pg.locator('.topbar .avatar').click(); pg.wait_for_selector('#pfPop:not([hidden])'); pg.wait_for_timeout(250)
                    pg.locator('#pfPop [data-pf-act="storage"]').click()
                    pg.wait_for_function("() => document.querySelectorAll('#e62StBody .e62-st-list li button').length >= 8", timeout=10000)
                    pg.wait_for_timeout(300)
                    m = pg.evaluate("""() => {
                        const body = document.getElementById('e62StBody'), panel = document.querySelector('.e62-storage-panel');
                        const br = body.getBoundingClientRect(), pr = panel.getBoundingClientRect();
                        const btns = [...body.querySelectorAll('.e62-st-list li button')].filter(b => b.textContent.trim() === '详情');
                        let reach = 0;
                        for (const b of btns) { b.scrollIntoView({block:'nearest'}); const r = b.getBoundingClientRect(); if (r.top >= 0 && r.bottom <= innerHeight + 1 && r.left >= 0 && r.right <= innerWidth + 1) reach++; }
                        body.scrollTop = body.scrollHeight;
                        const last = btns.length ? btns[btns.length-1].getBoundingClientRect() : null;
                        return {prBottom: pr.bottom, brBottom: br.bottom, bh: br.height, sh: body.scrollHeight, ch: body.clientHeight,
                                oy: getComputedStyle(body).overflowY, n: btns.length, reach,
                                lastBottom: last ? last.bottom : null, ih: innerHeight};
                    }""")
                    ok(m['prBottom'] <= h + 1 and m['brBottom'] <= h + 1, f'{w}×{h} 存储面板不超出视口：{m}')
                    ok(m['sh'] > m['ch'] and m['oy'] in ('auto', 'scroll'), f'{w}×{h} 存储内容区可滚动：{m["sh"]}/{m["ch"]} {m["oy"]}')
                    ok(m['n'] == 8 and m['reach'] == 8, f'{w}×{h} 8 个「详情」按钮全部可达：{m["reach"]}/{m["n"]}')
                    ok(m['lastBottom'] is not None and m['lastBottom'] <= h + 1, f'{w}×{h} 滚到底最后一个详情按钮在视口内：{m["lastBottom"]} <= {h}')
                    pg.screenshot(path=str(SHOTS / f'storage-{w}x{h}-fixed.png'))
                    ctx.close()
            test('存储清理助手 4 视口底部详情按钮全部可达', t_storage_panel_short)

            # ── 5. 传输队列胶囊层级不再压浮层 ──
            def t_queue_toggle_layering():
                ctx = new_ctx(844, 390, state); pg = ctx.new_page(); pg.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(pg)
                pg.evaluate("() => document.getElementById('e30DownloadToggle').classList.add('has-jobs')"); pg.wait_for_timeout(120)
                zs = pg.evaluate("""() => { const t = document.getElementById('e30DownloadToggle');
                    return {toggle: parseInt(getComputedStyle(t).zIndex, 10), toggleDisp: getComputedStyle(t).display,
                            ctx: parseInt(getComputedStyle(document.getElementById('ctx') || document.body).zIndex, 10)}; }""")
                ok(zs['toggleDisp'] != 'none' and zs['toggle'] < 90, f'队列胶囊 z-index 降到浮层以下：{zs}')
                pg.locator('.topbar .avatar').click(); pg.wait_for_selector('#pfPop:not([hidden])'); pg.wait_for_timeout(420)
                ov = pg.evaluate("""() => { const p = document.getElementById('pfPop').getBoundingClientRect(), t = document.getElementById('e30DownloadToggle').getBoundingClientRect();
                    const L = Math.max(p.left, t.left), R = Math.min(p.right, t.right), T = Math.max(p.top, t.top), B = Math.min(p.bottom, t.bottom);
                    if (R <= L || B <= T) return {overlap: false};
                    const el = document.elementFromPoint((L + R) / 2, (B + T) / 2);
                    return {overlap: true, inPop: !!(el && el.closest && el.closest('#pfPop')), hit: el && (el.id || el.className || el.tagName)}; }""")
                ok(ov.get('overlap') and ov.get('inPop'), f'个人中心与队列胶囊重叠处由个人中心置顶：{ov}')
                pg.screenshot(path=str(SHOTS / 'landscape-profile-over-toggle-fixed.png'))
                pg.keyboard.press('Escape'); pg.wait_for_timeout(300)
                # 在右下角行上呼出右键菜单，使其与队列胶囊重叠
                pg.evaluate("""() => { const rows = [...document.querySelectorAll('#list .row')]; const row = rows.find(r => { const b = r.getBoundingClientRect(); return b.bottom > innerHeight - 70 && b.top < innerHeight - 20; }) || rows[rows.length - 1];
                    row.dispatchEvent(new MouseEvent('contextmenu', {bubbles:true, cancelable:true, button:2, clientX: innerWidth - 28, clientY: innerHeight - 28})); }""")
                pg.wait_for_selector('#ctx', timeout=4000); pg.wait_for_timeout(250)
                cv = pg.evaluate("""() => { const c = document.getElementById('ctx'), t = document.getElementById('e30DownloadToggle');
                    const cr = c.getBoundingClientRect(), tr = t.getBoundingClientRect();
                    const L = Math.max(cr.left, tr.left), R = Math.min(cr.right, tr.right), T = Math.max(cr.top, tr.top), B = Math.min(cr.bottom, tr.bottom);
                    const zc = parseInt(getComputedStyle(c).zIndex, 10), zt = parseInt(getComputedStyle(t).zIndex, 10);
                    if (R <= L || B <= T) return {overlap: false, zc, zt};
                    const el = document.elementFromPoint((L + R) / 2, (B + T) / 2);
                    return {overlap: true, zc, zt, inCtx: !!(el && el.closest && el.closest('#ctx')), hit: el && (el.id || el.className || el.tagName)}; }""")
                ok(cv['zc'] > cv['zt'], f'右键菜单层级高于队列胶囊：{cv["zc"]} > {cv["zt"]}')
                ok(cv.get('overlap') and cv.get('inCtx'), f'右键菜单与队列胶囊重叠处由菜单置顶：{cv}')
                pg.screenshot(path=str(SHOTS / 'landscape-ctx-over-toggle-fixed.png'))
                ctx.close()
            test('844×390 队列胶囊不压个人中心与右键菜单', t_queue_toggle_layering)

            # ── 6. 手机多选工具条左对齐、滑动可达 ──
            def t_selection_bar():
                for (w, h) in [(390, 844), (360, 640), (320, 568)]:
                    ctx = new_ctx(w, h, state); pg = ctx.new_page(); pg.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(pg)
                    pg.locator('#list [data-check]').first.click(); pg.wait_for_selector('#selectionBar', state='visible'); pg.wait_for_timeout(350)
                    m0 = pg.evaluate("""() => { const a = document.querySelector('#selectionBar .acts'), l = document.querySelector('#selectionBar .lead');
                        const ar = a.getBoundingClientRect(), lr = l.getBoundingClientRect();
                        return {x: ar.x, right: ar.right, w: ar.width, sw: a.scrollWidth, cw: a.clientWidth, leadBottom: lr.bottom, actsTop: ar.top,
                                docSW: document.documentElement.scrollWidth}; }""")
                    if (w, h) in [(390, 844), (320, 568)]: pg.screenshot(path=str(SHOTS / f'selection-{w}x{h}-initial.png'))
                    m = pg.evaluate("""() => { const a = document.querySelector('#selectionBar .acts');
                        const ar = a.getBoundingClientRect(); a.scrollLeft = a.scrollWidth;
                        const bs = [...a.querySelectorAll('button')], last = bs[bs.length - 1].getBoundingClientRect();
                        return {x: ar.x, right: ar.right, w: ar.width, sw: a.scrollWidth, cw: a.clientWidth, leadBottom: 0, actsTop: 0,
                                lastLeft: last.left, lastRight: last.right, vw: innerWidth, docSW: document.documentElement.scrollWidth}; }""")
                    m.update({k: m0[k] for k in ('leadBottom', 'actsTop')})
                    m['x0'] = m0['x']; m['docSW'] = m0['docSW']
                    ok(m['x0'] <= 16 and m['x0'] >= 0, f'{w}×{h} 多选操作组左对齐无空白：x={m["x0"]}')
                    ok(m['w'] >= w - 32 and m['right'] <= w - 8, f'{w}×{h} 多选操作组占满可用宽度：{m["w"]}/{w}')
                    ok(m['actsTop'] >= m['leadBottom'] - 1, f'{w}×{h} 操作组不与已选统计重叠：{m["actsTop"]} >= {m["leadBottom"]}')
                    ok(m['sw'] > m['cw'], f'{w}×{h} 操作组可横向滑动：{m["sw"]}>{m["cw"]}')
                    ok(m['lastLeft'] >= 0 and m['lastRight'] <= w - 8, f'{w}×{h} 滑到底「取消」按钮完整可见：{m["lastLeft"]}..{m["lastRight"]} / {w}')
                    ok(m['docSW'] <= w + 1, f'{w}×{h} 无文档级横向溢出：{m["docSW"]}')
                    if (w, h) in [(390, 844), (320, 568)]: pg.screenshot(path=str(SHOTS / f'selection-{w}x{h}-scrolled.png'))
                    ctx.close()
            test('390 / 360 / 320 手机多选工具条左对齐且滑到底「取消」可达', t_selection_bar)

            # ── 7. 844×390 核心弹层按钮全部可达 ──
            CHECK_JS = r"""(sel) => {
                const root = document.querySelector(sel); if (!root) return {err: 'no root'};
                const vis = e => { const cs = getComputedStyle(e), r = e.getBoundingClientRect(); return cs.display !== 'none' && cs.visibility !== 'hidden' && parseFloat(cs.opacity) > 0.05 && r.width > 0 && r.height > 0; };
                if (!vis(root)) return {err: 'hidden'};
                const closeBad = [...root.querySelectorAll('button')].filter(vis).filter(b => /关闭|close|✕|×/i.test((b.innerText || '') + (b.getAttribute('aria-label') || ''))).filter(b => { const r = b.getBoundingClientRect(); return !(r.top >= -2 && r.left >= -2 && r.right <= innerWidth + 2 && r.bottom <= innerHeight + 2); }).map(b => (b.innerText || b.getAttribute('aria-label') || '').slice(0, 12));
                const items = [...root.querySelectorAll('button,input,select,textarea,a,[role=button]')].filter(vis);
                const bad = [];
                for (const el of items) {
                    try { el.scrollIntoView({block: 'nearest', inline: 'nearest'}); } catch (_) {}
                    const r = el.getBoundingClientRect();
                    const fully = r.top >= -2 && r.left >= -2 && r.right <= innerWidth + 2 && r.bottom <= innerHeight + 2;
                    if (!fully && !(r.width <= 1 || r.height <= 1)) bad.push(((el.innerText || el.getAttribute('aria-label') || el.id || '') + '').trim().slice(0, 16));
                }
                return {closeBad, total: items.length, bad};
            }"""
            def open_module(pg, kind, key, root):
                pg.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(pg)
                if kind == 'nav':
                    if pg.locator('#menuBtn').is_visible(): pg.locator('#menuBtn').click(); pg.wait_for_timeout(320)
                    pg.locator('#' + key).click()
                else:
                    pg.locator('.topbar .avatar').click(); pg.wait_for_timeout(280)
                    sel = key if key.startswith('[') else '#' + key
                    pg.locator('#pfPop ' + sel).first.click()
                pg.wait_for_timeout(850)
                return pg.evaluate(CHECK_JS, root)
            def t_overlay_modules():
                ctx = new_ctx(844, 390, state); pg = ctx.new_page()
                entries = [
                    ('nav', 'e86TransferNav', '传输中心', '#e86TransferModal'),
                    ('nav', 'e84NotifNav', '通知中心', '#e84NotifCenter'),
                    ('nav', 'e80HubNav', '分享管理', '#e80Hub'),
                    ('nav', 'e72AiNav', '智能查阅', '#e72Ai'),
                    ('pf', 'e73SecBtn', '双因素与公告', '#e73Sec'),
                    ('pf', 'e76VaultBtn', '私人保险箱', '#e76Vault'),
                    ('pf', '[data-pf-act="settings"]', '偏好设置', '#drawer'),
                    ('nav', 'adminNavBtn', '后台管理', '#e17Admin'),
                ]
                for kind, key, label, root in entries:
                    m = open_module(pg, kind, key, root)
                    ok('err' not in m, f'{label} 弹层可打开：{m}')
                    ok(m['total'] >= 1 and len(m['bad']) == 0, f'{label} 弹层所有可见按钮滚动后可达：bad={m["bad"]}')
                    ok(len(m['closeBad']) == 0, f'{label} 关闭按钮首屏可见：{m["closeBad"]}')
                pg.screenshot(path=str(SHOTS / 'landscape-admin-overlay-fixed.png'))
                ctx.close()
            test('844×390 八个核心弹层按钮全部可达、关闭按钮首屏可见', t_overlay_modules)

            # ── 8. 顶栏标题完整显示，不被按钮挤压 ──
            def t_topbar_title():
                for (w, h) in [(1440, 900), (1366, 768), (1280, 800), (1024, 768), (768, 1024), (844, 390)]:
                    ctx = new_ctx(w, h, state, mobile=(w < 768)); pg = ctx.new_page(); pg.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(pg)
                    pg.wait_for_timeout(500)
                    m = pg.evaluate("""() => { const tb = document.querySelector('.topbar'), c = document.getElementById('crumbs'), cur = c.querySelector('.current'), sr = document.querySelector('.search');
                        const cr = cur.getBoundingClientRect(), sr2 = sr.getBoundingClientRect();
                        return {text: c.innerText.trim(), titleClip: cur.scrollWidth > cur.clientWidth + 2, titleW: Math.round(cr.width),
                                overlapSearch: !(cr.right <= sr2.left + 1 || sr2.right <= cr.left + 1),
                                tbOverflow: tb.scrollWidth > tb.clientWidth + 1, docSW: document.documentElement.scrollWidth, vw: innerWidth}; }""")
                    ok(m['text'] == '我的文件' and not m['titleClip'], f'{w}×{h} 顶栏标题完整显示：{m}')
                    ok(m['titleW'] >= 100 and not m['overlapSearch'] and not m['tbOverflow'] and m['docSW'] <= w + 1, f'{w}×{h} 顶栏无重叠/溢出：{m}')
                    if (w, h) in [(1440, 900), (768, 1024)]: pg.screenshot(path=str(SHOTS / f'topbar-{w}x{h}-fixed.png'))
                    if w >= 768:
                        # 选中态顶栏出现统计胶囊，1440/1536 下也不能挤出视口或裁掉头像
                        pg.locator('#list .row').nth(1).click(); pg.wait_for_timeout(450)
                        s = pg.evaluate("""() => { const tb = document.querySelector('.topbar'), cur = document.querySelector('#crumbs .current'), av = tb.querySelector('.avatar').getBoundingClientRect(), cs = tb.querySelector('.crumb-stat');
                            return {sw: tb.scrollWidth, cw: tb.clientWidth, titleClip: cur.scrollWidth > cur.clientWidth + 2, avRight: Math.round(av.right), vw: innerWidth, stat: cs ? getComputedStyle(cs).display : '', docSW: document.documentElement.scrollWidth}; }""")
                        ok(s['sw'] <= s['cw'] + 1 and not s['titleClip'] and s['avRight'] <= w - 8 and s['docSW'] <= w + 1, f'{w}×{h} 选中态顶栏不溢出、头像完整：{s}')
                        if (w, h) == (1440, 900): pg.screenshot(path=str(SHOTS / 'topbar-1440x900-selected-fixed.png'))
                        # 重载回到干净状态，再通过详情抽屉「打开」进入子目录（避免点击行默认打开详情）
                        pg.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(pg)
                        pg.locator('#list .row', has_text='森林战场').first.click(); pg.wait_for_timeout(450)
                        pg.locator('#drawerQA [data-qa="open"]').click(); pg.wait_for_timeout(750)
                        n = pg.evaluate("""() => { const tb = document.querySelector('.topbar'), c = document.getElementById('crumbs'), cur = c.querySelector('.current');
                            return {text: c.innerText, cls: c.className, clip: cur.scrollWidth > cur.clientWidth + 2,
                                    tbOverflow: tb.scrollWidth > tb.clientWidth + 1, docSW: document.documentElement.scrollWidth, vw: innerWidth}; }""")
                        ok('is-nested' in n['cls'] and '森林战场' in n['text'] and not n['clip'] and not n['tbOverflow'] and n['docSW'] <= w + 1, f'{w}×{h} 子目录标题不裁剪不溢出：{n}')
                    ctx.close()
            test('1440/1366/1280/1024/768/844 顶栏标题完整显示且子目录不溢出', t_topbar_title)

            browser.close()
    finally:
        srv.stop()
    ok(len(page_errors) == 0, f'全流程零 pageerror：{page_errors[:3]}')
    print(f'\nE94 结果：{passed}/8 通过')
    return 0 if passed == 8 else 1


if __name__ == '__main__':
    sys.exit(main())
