#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E49 流转账本前端与真实浏览器验收（Playwright / Chromium，隔离临时数据与随机端口）。
运行：python3 tests/e49-ui-check.py
覆盖：桌面/移动/深色/reduced-motion、入口、面板无横向溢出、日期分组、分类筛选、
文件名搜索、条目跳转详情与真实抽屉时间线、限定项目查看、清空确认、console/pageerror 零错误、截图。
"""
import hashlib, json, os, shutil, socket, subprocess, sys, time, urllib.request, urllib.error, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TMP = ROOT / ('.tmp-e49-ui-' + str(os.getpid()))
DATA_DIR = TMP / 'data'
CONFIG = TMP / 'config.json'
TOKEN = 'e49-ui-token-' + uuid.uuid4().hex
CHROMIUM = '/usr/local/bin/chromium'
SHOTS = ROOT / '.tasks' / 'e49-activity'

results = []
server = None
base = ''


def ok(cond, msg):
    if not cond:
        raise AssertionError(msg or 'assertion failed')


def eq(a, b, msg=''):
    if a != b:
        raise AssertionError(f'{msg}: got {a!r}, expected {b!r}')


def test(name, fn):
    try:
        fn()
        results.append((name, True, ''))
        print('✓ ' + name)
    except Exception as e:
        results.append((name, False, str(e)))
        print('✗ ' + name + '\n  ' + str(e).splitlines()[0])
        import traceback
        traceback.print_exc(limit=4)


def free_port():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    p = s.getsockname()[1]
    s.close()
    return p


def api(method, path, body=None, raw_body=None, headers=None, token=True):
    h = dict(headers or {})
    if token:
        h['Authorization'] = 'Bearer ' + TOKEN
    data = raw_body
    if body is not None:
        h.setdefault('Content-Type', 'application/json')
        data = json.dumps(body).encode()
    req = urllib.request.Request(base + path, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            buf = r.read()
            ct = r.headers.get('Content-Type', '')
            return r.status, (json.loads(buf) if ('json' in ct and buf) else buf)
    except urllib.error.HTTPError as e:
        buf = e.read()
        try:
            return e.code, json.loads(buf)
        except Exception:
            return e.code, buf


def wait_health():
    t0 = time.time()
    while time.time() - t0 < 15:
        try:
            st, _ = api('GET', '/health', token=False)
            if st == 200:
                return
        except Exception:
            pass
        time.sleep(0.1)
    raise RuntimeError('server start timeout')


def start_server():
    global server, base
    port = free_port()
    base = f'http://127.0.0.1:{port}'
    TMP.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps({
        'port': port, 'host': '127.0.0.1', 'accessMode': 'account', 'dataDir': str(DATA_DIR),
        'token': TOKEN, 'serveStatic': True, 'injectToken': True,
        'quotaGB': 1, 'maxFileGB': 0.1, 'zipLimitGB': 0.2, 'downloadCacheGB': 0.5,
        'versionMaxCount': 2, 'trashRetentionDays': 30, 'searchIndexMaxBytes': 512 * 1024,
        'activityMaxEntries': 120,
    }, ensure_ascii=False, indent=2))
    env = dict(os.environ)
    env.update({
        'PORT': str(port), 'HOST': '127.0.0.1', 'YUNSHU_CONFIG': str(CONFIG),
        'YUNSHU_TOKEN': TOKEN, 'YUNSHU_ACCESS_MODE': 'account', 'DATA_DIR': str(DATA_DIR),
        'YUNSHU_SESSION_HOURS': '1',
    })
    server = subprocess.Popen(['node', 'server.js'], cwd=str(ROOT), env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    wait_health()


def stop_server():
    global server
    if server and server.poll() is None:
        server.terminate()
        try:
            server.wait(timeout=4)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait(timeout=2)
    server = None


def create_folder(name):
    fid = 'd' + uuid.uuid4().hex[:12]
    st, js = api('POST', '/files', {'id': fid, 'name': name, 'kind': 'folder', 'size': 0, 'parent': 'root'})
    ok(st in (200, 201), f'create folder {st} {js}')
    return fid


def upload_content(fid, text):
    buf = text.encode('utf-8')
    fp = hashlib.sha256(buf).hexdigest()
    st, js = api('POST', f'/files/{fid}/uploads', {
        'size': len(buf), 'parts': 1, 'mime': 'text/plain', 'fingerprint': fp
    })
    ok(st in (200, 201), f'create upload {st} {js}')
    up = js.get('uploadId') or fid
    st, _ = api('PUT', f'/uploads/{up}/parts/0', raw_body=buf,
                headers={'Content-Type': 'application/octet-stream'})
    eq(st, 204, 'put part')
    st, js = api('POST', f'/uploads/{up}/complete', {})
    eq(st, 200, f'complete {js}')


def upload_file(name, text):
    fid = 'f' + uuid.uuid4().hex[:12]
    st, js = api('POST', '/files', {
        'id': fid, 'name': name, 'kind': 'code', 'size': 0, 'parent': 'root', 'mime': 'text/plain'
    })
    ok(st in (200, 201), f'create record {st} {js}')
    upload_content(fid, text)
    return fid


def patch(fid, body, expect=200):
    st, js = api('PATCH', f'/files/{fid}', body)
    eq(st, expect, f'patch {body} {js}')
    return js


def seed_activity():
    """制造 4 类、足够多笔的流转记录，供面板与时间线验证。"""
    folder_id = create_folder('E49 项目档案')
    main_id = upload_file('E49-方案.txt', 'E49 方案第一版内容')
    patch(main_id, {'name': 'E49-方案-终稿.txt'})
    patch(main_id, {'star': True})
    patch(main_id, {'tag': '重要'})
    patch(main_id, {'parent': folder_id})
    st, share = api('POST', '/shares', {
        'ids': [main_id], 'perm': 'view', 'expiryDays': 7, 'name': 'E49 分享', 'allowComments': True
    })
    eq(st, 201, f'create share {share}')
    slug = share['slug']
    st, _ = api('POST', f'/s/{slug}/comments', {'name': '访客乙', 'text': '这份方案很清楚'}, token=False)
    eq(st, 201, 'public comment')
    upload_content(main_id, 'E49 方案第二版内容')
    st, vv = api('GET', f'/files/{main_id}/versions')
    eq(st, 200, f'versions {vv}')
    ok(len(vv.get('versions', [])) >= 1, 'expected version snapshot')
    vid = vv['versions'][0]['id']
    st, _ = api('POST', f'/files/{main_id}/versions/{vid}/restore', {})
    eq(st, 200, 'restore version')
    patch(main_id, {'trashed': True})
    patch(main_id, {'trashed': False})
    gone_id = upload_file('E49-待删除.txt', '将被永久删除的文件内容')
    st, _ = api('DELETE', f'/files/{gone_id}')
    eq(st, 204, 'delete temp file')
    patch(main_id, {'name': 'E49-方案-终稿.txt', 'star': True})
    return folder_id, main_id


def wait_loaded(page):
    page.wait_for_function("() => window.E49Activity && window.E49Activity.state.loaded === true && window.E49Activity.state.loading === false", timeout=10000)


def open_desktop_ledger(page, via='#activityTopBtn'):
    page.locator(via).click()
    page.wait_for_selector('#e49Ledger.is-open', timeout=5000)
    wait_loaded(page)


def overflow_report(page):
    return page.evaluate("""() => {
      const l = document.getElementById('e49Ledger');
      const p = l.querySelector('.e49-paper');
      const s = document.getElementById('e49Scroll');
      const r = l.getBoundingClientRect();
      const bad = [];
      document.querySelectorAll('#e49List .e49-entry, #e49List .e49-day, #e49Head, .e49-head, .e49-totals, .e49-controls, .e49-foot').forEach(el => {
        const b = el.getBoundingClientRect();
        if (b.right > innerWidth + 1 || b.left < -1) bad.push((el.className || el.id) + ':' + Math.round(b.left) + '-' + Math.round(b.right));
      });
      return {
        docOverflow: document.documentElement.scrollWidth - innerWidth,
        ledgerLeft: Math.round(r.left), ledgerRight: Math.round(r.right), vw: innerWidth,
        paperOverflow: p.scrollWidth - p.clientWidth,
        scrollOverflow: s.scrollWidth - s.clientWidth,
        innerListOverflow: document.getElementById('e49List').scrollWidth - document.getElementById('e49List').clientWidth,
        bad
      };
    }""")


def main():
    from playwright.sync_api import sync_playwright
    start_server()
    folder_id, main_id = seed_activity()
    SHOTS.mkdir(parents=True, exist_ok=True)
    all_console, all_page_errors = [], []

    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])

        # ── A. 桌面端：入口、面板、筛选、搜索、条目、时间线、深色、清空 ──
        ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
        page = ctx.new_page()
        console_errors, page_errors = [], []
        page.on('console', lambda m: console_errors.append(m.text) if m.type == 'error' else None)
        page.on('pageerror', lambda e: page_errors.append(str(e)))
        page.goto(base + '/', wait_until='domcontentloaded')
        page.wait_for_selector('.row', timeout=15000)
        page.wait_for_function("() => window.E49Activity && document.getElementById('activityTopBtn') && document.getElementById('activityNavBtn')", timeout=8000)

        def desktop_entries():
            ok(page.locator('#activityNavBtn').is_visible(), '侧栏流转账入口不可见')
            ok(page.locator('#activityTopBtn').is_visible(), '顶栏流转账入口不可见')
            open_desktop_ledger(page)
            page.wait_for_selector('#e49List .e49-entry', timeout=8000)
            page.wait_for_timeout(320)
            st = page.evaluate("() => ({ total: window.E49Activity.state.total, shown: document.querySelectorAll('#e49List .e49-entry').length, loading: window.E49Activity.state.loading })")
            ok(st['total'] >= 12, f"流转账总数偏少: {st}")
            eq(st['shown'], st['total'], '首屏应展示全部 30 笔以内的记录')
            cats = page.evaluate("() => [...new Set([...document.querySelectorAll('#e49List .e49-entry')].map(el => [...el.classList].find(c => c.startsWith('e49-cat-'))))]")
            for c in ['e49-cat-file', 'e49-cat-share', 'e49-cat-trash', 'e49-cat-version']:
                ok(c in cats, f'缺少分类 {c}: {cats}')
            ok(page.locator('.e49-day').count() >= 1, '缺少日期分组')
            ok(page.locator('[data-e49-stat="total"]').inner_text() == str(st['total']), '顶部累计数不对')
            ok('今天' in page.locator('#e49List').inner_text(), '日期分组缺少今天')
            ok('收到访客留言' in page.locator('#e49List').inner_text() or '在分享里留言' in page.locator('#e49List').inner_text(), '缺留言流水')
            ok('访客乙' in page.locator('#e49List').inner_text(), '留言访客名未显示')
            ok('这份方案很清楚' not in page.locator('#e49List').inner_text(), '账本不应显示留言正文')
            rep = overflow_report(page)
            ok(rep['docOverflow'] <= 1 and rep['paperOverflow'] <= 1 and rep['scrollOverflow'] <= 1 and rep['innerListOverflow'] <= 1 and not rep['bad'], f'桌面面板横向溢出: {rep}')
            page.screenshot(path=str(SHOTS / 'desktop-ledger.png'))
        test('桌面端：双入口、四类流水、日期分组、统计与无横向溢出', desktop_entries)

        def desktop_filters():
            page.locator('[data-e49-cat="share"]').click()
            page.wait_for_function("() => window.E49Activity.state.loading === false && window.E49Activity.state.category === 'share'", timeout=8000)
            page.wait_for_timeout(180)
            rows = page.locator('#e49List .e49-entry')
            ok(rows.count() >= 2, f'分享分类应至少 2 条，实际 {rows.count()}')
            cats = page.evaluate("() => [...document.querySelectorAll('#e49List .e49-entry')].map(el => [...el.classList].find(c => c.startsWith('e49-cat-')))")
            ok(all(c == 'e49-cat-share' for c in cats), f'分享筛选混入其他分类: {cats}')
            ok(page.locator('[data-e49-cat="share"]').get_attribute('aria-pressed') == 'true', '筛选 aria-pressed 未更新')
            page.locator('[data-e49-cat="all"]').click()
            page.wait_for_function("() => window.E49Activity.state.loading === false && window.E49Activity.state.category === 'all'", timeout=8000)
            page.locator('#e49Search').fill('终稿')
            page.wait_for_function("() => window.E49Activity.state.q === '终稿' && window.E49Activity.state.loading === false", timeout=8000)
            page.wait_for_timeout(160)
            rows = page.locator('#e49List .e49-entry')
            ok(rows.count() >= 3, f'搜索终稿结果偏少: {rows.count()}')
            text = page.locator('#e49List').inner_text()
            ok('终稿' in text, '搜索结果不含终稿')
            ok('待删除' not in text, '搜索混入无关记录')
            # Esc 清空搜索，再 Esc 关闭面板
            page.locator('#e49Search').focus()
            page.keyboard.press('Escape')
            page.wait_for_function("() => window.E49Activity.state.q === '' && window.E49Activity.state.loading === false", timeout=8000)
            ok(page.locator('#e49Ledger').is_visible(), '清空搜索不应关闭面板')
            page.keyboard.press('Escape')
            page.wait_for_function("() => document.getElementById('e49Ledger').hidden === true", timeout=3000)
        test('桌面端：分类筛选、文件名搜索、Esc 清空搜索与关闭', desktop_filters)

        def desktop_item_and_drawer():
            open_desktop_ledger(page)
            page.wait_for_selector('#e49List .e49-entry', timeout=8000)
            target = page.locator(f'#e49List [data-e49-open="{main_id}"]').first
            ok(target.count() == 1, '找不到可跳转的主文件流水')
            target.click()
            page.wait_for_function("() => document.getElementById('e49Ledger').hidden === true", timeout=3000)
            page.wait_for_selector('#content.with-drawer .drawer', timeout=5000)
            page.wait_for_function("() => document.getElementById('drawerName').textContent.includes('终稿')", timeout=5000)
            page.wait_for_function("() => document.querySelectorAll('#drawerTimeline .e49-tl-item').length >= 3", timeout=6000)
            tl = page.locator('#drawerTimeline').inner_text()
            ok('上传了' in tl and '重命名了' in tl and '还原了历史版本' in tl, f'抽屉时间线未接真实记录: {tl[:200]}')
            ok('林清' not in tl and '分享链接被访问' not in tl, '抽屉仍残留演示假数据')
            ok(page.locator('#drawerTimeline [data-e49-open-for]').count() == 1, '缺少查看全部流转入口')
            ok('e16Fetch is not defined' not in page.locator('#drawerVers').inner_text(), '抽屉版本记录出现 fetch 作用域错误')
            page.locator('#drawerTimeline').scroll_into_view_if_needed()
            page.wait_for_timeout(180)
            page.screenshot(path=str(SHOTS / 'desktop-drawer-timeline.png'))
            page.locator('#drawerTimeline [data-e49-open-for]').click()
            page.wait_for_selector('#e49Ledger.is-open', timeout=5000)
            wait_loaded(page)
            page.wait_for_timeout(200)
            ok(page.locator('#e49Scope').is_visible(), '限定项目条未显示')
            ok('E49-方案-终稿.txt' in page.locator('#e49ScopeName').inner_text(), '限定项目名称不对')
            scoped_total = page.evaluate("() => window.E49Activity.state.total")
            ok(scoped_total >= 3, f'限定项目记录偏少: {scoped_total}')
            opened = page.evaluate(f"() => [...document.querySelectorAll('#e49List [data-e49-open]')].every(el => el.getAttribute('data-e49-open') === '{main_id}')")
            ok(opened, '限定项目列表混入其他项目')
            page.screenshot(path=str(SHOTS / 'desktop-scoped.png'))
            page.locator('#e49ScopeClear').click()
            page.wait_for_function("() => window.E49Activity.state.itemId === '' && window.E49Activity.state.loading === false", timeout=8000)
            ok(not page.locator('#e49Scope').is_visible(), '清除限定后条未隐藏')
        test('桌面端：点击流水打开对应详情，抽屉时间线真实，限定项目可查看/清除', desktop_item_and_drawer)

        def desktop_dark():
            # 先关闭流转账，再关闭抽屉，切深色后重新打开
            if page.locator('#e49Ledger.is-open').count():
                page.keyboard.press('Escape')
                page.wait_for_function("() => document.getElementById('e49Ledger').hidden === true", timeout=3000)
            if page.locator('#content.with-drawer').count():
                page.locator('#drawerClose').click()
                page.wait_for_function("() => !document.getElementById('content').classList.contains('with-drawer')", timeout=3000)
            page.evaluate("() => { document.documentElement.dataset.theme = 'dark'; }")
            page.wait_for_timeout(220)
            open_desktop_ledger(page)
            page.wait_for_selector('#e49List .e49-entry', timeout=6000)
            page.wait_for_timeout(220)
            info = page.evaluate("""() => {
              const paper = document.querySelector('.e49-paper');
              const title = document.getElementById('e49LedgerTitle');
              const mat = getComputedStyle(paper).backgroundColor;
              const col = getComputedStyle(title).color;
              return { theme: document.documentElement.dataset.theme, mat, col, visible: !!paper.offsetParent };
            }""")
            eq(info['theme'], 'dark', 'deep theme not applied')
            ok(info['visible'], 'dark panel hidden')
            ok(info['mat'] != info['col'], 'dark color same as bg')
            rep = overflow_report(page)
            ok(rep['docOverflow'] <= 1 and rep['paperOverflow'] <= 1 and not rep['bad'], f'dark overflow: {rep}')
            page.screenshot(path=str(SHOTS / 'desktop-ledger-dark.png'))
            page.evaluate("() => { document.documentElement.dataset.theme = 'light'; }")
            page.wait_for_timeout(120)
        test('桌面端：深色主题可读且布局不溢出', desktop_dark)

        def desktop_clear():
            if not page.locator('#e49Ledger.is-open').count():
                open_desktop_ledger(page)
            page.wait_for_selector('#e49List .e49-entry', timeout=6000)
            page.locator('#e49ClearBtn').click()
            page.wait_for_selector('#e49Confirm:not([hidden])', timeout=3000)
            page.locator('#e49ConfirmCancel').click()
            page.wait_for_function("() => document.getElementById('e49Confirm').hidden === true", timeout=3000)
            ok(page.locator('#e49List .e49-entry').count() >= 1, '取消清空后条目不应消失')
            page.locator('#e49ClearBtn').click()
            page.wait_for_selector('#e49Confirm:not([hidden])', timeout=3000)
            page.locator('#e49ConfirmOk').click()
            page.wait_for_function("() => document.getElementById('e49Confirm').hidden === true && window.E49Activity.state.items.length === 0 && window.E49Activity.state.loaded === true && window.E49Activity.state.loading === false", timeout=8000)
            page.wait_for_selector('#e49Empty:not([hidden])', timeout=3000)
            ok('空白' in page.locator('#e49EmptyTitle').inner_text(), '清空后空状态不对')
            ok(page.locator('#e49ClearBtn').is_disabled(), '清空后按钮应禁用')
            st, js = api('GET', '/activity')
            eq(st, 200)
            eq(js.get('total'), 0, '服务端应已清空')
            page.screenshot(path=str(SHOTS / 'desktop-ledger-empty.png'))
        test('桌面端：清空二次确认，取消保留、确认后清空并显示空状态', desktop_clear)

        ok(not console_errors and not page_errors, f"desktop console/page errors: {console_errors} {page_errors}")
        all_console.extend(console_errors); all_page_errors.extend(page_errors)
        ctx.close()

        # 清空后重新灌入流水，供移动端/减弱动效/暗色复核
        # 注意：后端测试已覆盖清空；这里重新 seed 仅用于移动端真实数据展示
        folder_id, main_id = seed_activity()

        # ── B. 移动端 390×844 ──
        mctx = browser.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True)
        mpage = mctx.new_page()
        m_console, m_errors = [], []
        mpage.on('console', lambda m: m_console.append(m.text) if m.type == 'error' else None)
        mpage.on('pageerror', lambda e: m_errors.append(str(e)))
        mpage.goto(base + '/', wait_until='domcontentloaded')
        mpage.wait_for_selector('.row', timeout=15000)
        mpage.wait_for_function("() => window.E49Activity && document.getElementById('activityNavBtn')", timeout=8000)

        def mobile_ledger():
            eq(mpage.locator('#activityTopBtn').evaluate("el => getComputedStyle(el).display"), 'none', '移动端顶栏入口应隐藏')
            mpage.locator('#menuBtn').click()
            mpage.wait_for_function("() => document.body.classList.contains('nav-open')", timeout=3000)
            ok(mpage.locator('#activityNavBtn').is_visible(), '移动端侧栏流转账入口不可见')
            mpage.locator('#activityNavBtn').click()
            mpage.wait_for_selector('#e49Ledger.is-open', timeout=5000)
            wait_loaded(mpage)
            mpage.wait_for_selector('#e49List .e49-entry', timeout=8000)
            mpage.wait_for_timeout(300)
            rep = overflow_report(mpage)
            ok(rep['docOverflow'] <= 1 and rep['paperOverflow'] <= 1 and rep['scrollOverflow'] <= 1 and rep['innerListOverflow'] <= 1 and not rep['bad'], f'移动端横向溢出: {rep}')
            box = mpage.locator('#e49Ledger').bounding_box()
            ok(box and abs(box['x']) <= 1 and abs(box['width'] - 390) <= 1, f'移动端面板未满屏: {box}')
            ok(mpage.locator('#e49List .e49-entry').count() >= 10, '移动端流水数量不足')
            ok(not mpage.evaluate("() => document.body.classList.contains('nav-open')"), '打开流转账后移动侧栏应收起')
            mpage.screenshot(path=str(SHOTS / 'mobile-ledger.png'))
            mpage.locator(f'#e49List [data-e49-open="{main_id}"]').first.click()
            mpage.wait_for_function("() => document.getElementById('e49Ledger').hidden === true", timeout=3000)
            mpage.wait_for_selector('#content.with-drawer .drawer', timeout=5000)
            mpage.wait_for_function("() => document.querySelectorAll('#drawerTimeline .e49-tl-item').length >= 3", timeout=6000)
            mpage.wait_for_timeout(420)
            tl = mpage.locator('#drawerTimeline').inner_text()
            ok('上传了' in tl and '重命名了' in tl, f'移动端抽屉时间线不对: {tl[:120]}')
            rep2 = mpage.evaluate("() => ({ doc: document.documentElement.scrollWidth - innerWidth, drawer: document.getElementById('drawer').scrollWidth - document.getElementById('drawer').clientWidth })")
            ok(rep2['doc'] <= 1 and rep2['drawer'] <= 1, f'移动端抽屉横向溢出: {rep2}')
            mpage.screenshot(path=str(SHOTS / 'mobile-drawer.png'))
            mpage.locator('#drawerTimeline').scroll_into_view_if_needed()
            mpage.wait_for_timeout(180)
            mpage.screenshot(path=str(SHOTS / 'mobile-drawer-timeline.png'))
        test('移动端 390×844：侧栏入口、满屏面板、无横向溢出、抽屉真实时间线', mobile_ledger)

        ok(not m_console and not m_errors, f"mobile console/page errors: {m_console} {m_errors}")
        all_console.extend(m_console); all_page_errors.extend(m_errors)
        mctx.close()

        # ── C. reduced-motion ──
        rctx = browser.new_context(viewport={'width': 1280, 'height': 900}, reduced_motion='reduce')
        rpage = rctx.new_page()
        r_console, r_errors = [], []
        rpage.on('console', lambda m: r_console.append(m.text) if m.type == 'error' else None)
        rpage.on('pageerror', lambda e: r_errors.append(str(e)))
        rpage.goto(base + '/', wait_until='domcontentloaded')
        rpage.wait_for_selector('.row', timeout=15000)
        rpage.wait_for_function("() => window.E49Activity && document.getElementById('activityTopBtn')", timeout=8000)

        def reduced_motion():
            open_desktop_ledger(rpage)
            rpage.wait_for_selector('#e49List .e49-entry', timeout=6000)
            rpage.wait_for_timeout(180)
            info = rpage.evaluate("""() => {
              const entry = document.querySelector('#e49List .e49-entry');
              const paper = document.querySelector('.e49-paper');
              const scrim = document.getElementById('e49Scrim');
              const cs = getComputedStyle(entry);
              const ps = getComputedStyle(paper);
              const ss = getComputedStyle(scrim);
              return { entryAnim: cs.animationName, paperDur: ps.transitionDuration, paperAnim: ps.animationName, scrimDur: ss.transitionDuration };
            }""")
            ok(info['entryAnim'] == 'none', f"reduced-motion entry animation not off: {info}")
            ok('0s' in info['paperDur'].replace(' ', '') and info['paperAnim'] == 'none', f"reduced-motion paper transition not off: {info}")
            ok('0s' in info['scrimDur'].replace(' ', ''), f"reduced-motion scrim transition not off: {info}")
            rpage.keyboard.press('Escape')
            rpage.wait_for_function("() => document.getElementById('e49Ledger').hidden === true", timeout=1500)
        test('reduced-motion：面板、遮罩与条目动效关闭', reduced_motion)

        ok(not r_console and not r_errors, f"reduced console/page errors: {r_console} {r_errors}")
        all_console.extend(r_console); all_page_errors.extend(r_errors)
        rctx.close()

        browser.close()

    # 汇总：任何浏览器上下文都不允许 console error / pageerror
    test('全部浏览器上下文 console error / pageerror 为 0', lambda: ok(not all_console and not all_page_errors, f'errors: {all_console} {all_page_errors}'))


if __name__ == '__main__':
    failed = 0
    try:
        main()
    except Exception as e:
        print('suite fatal:', e)
        import traceback
        traceback.print_exc()
        failed += 1
    finally:
        stop_server()
        try:
            shutil.rmtree(TMP)
        except Exception:
            pass
    passed = sum(1 for r in results if r[1])
    failed += sum(1 for r in results if not r[1])
    print(f'\nE49 UI check: {passed}/{len(results)} passed' + (f', {failed} failed' if failed else ''))
    sys.exit(0 if failed == 0 and len(results) > 0 else 1)