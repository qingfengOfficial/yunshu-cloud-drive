#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E48 云枢网盘动效验收（真实 Chromium / Playwright，隔离临时数据与随机端口）。
运行：python3 tests/e48-motion-check.py
覆盖：移动端抽屉跟手拖动/回弹/距离关闭/速度关闭、reduced-motion 关闭手势、
公开分享页入场与留言反馈、搜索摘要/mark 动效、按压反馈 transition、控制台零错误。
"""
import hashlib, json, os, shutil, socket, subprocess, sys, time, urllib.request, urllib.error, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TMP = ROOT / ('.tmp-e48-' + str(os.getpid()))
DATA_DIR = TMP / 'data'
CONFIG = TMP / 'config.json'
TOKEN = 'e48-test-token-' + uuid.uuid4().hex
CHROMIUM = '/usr/local/bin/chromium'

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
        traceback.print_exc(limit=3)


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
            st, js = api('GET', '/health', token=False)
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
        'versionMaxCount': 2, 'trashRetentionDays': 30, 'searchIndexMaxBytes': 1024 * 1024,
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


def upload_text_file(name, text):
    fid = 'f' + uuid.uuid4().hex[:12]
    buf = text.encode('utf-8')
    st, js = api('POST', '/files', {
        'id': fid, 'name': name, 'kind': 'code', 'size': 0, 'parent': 'root', 'mime': 'text/plain'
    })
    ok(st in (200, 201), f'create record {st} {js}')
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
    return fid


def create_share(fid):
    st, js = api('POST', '/shares', {
        'ids': [fid], 'perm': 'view', 'expiryDays': 7, 'name': 'E48 动效分享', 'allowComments': True
    })
    eq(st, 201, f'create share {js}')
    return js['slug']


def main():
    from playwright.sync_api import sync_playwright
    start_server()
    file_id = upload_text_file('E48-动效验收.txt', '云枢动效精修 e48needle 文本命中测试。')
    share_slug = create_share(file_id)
    shots = ROOT / '.tasks' / 'e48-motion'
    shots.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])

        # ── A. 移动端主界面：tokens / 抽屉手势 / 搜索动效 / 按压反馈 ──
        ctx = browser.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True)
        page = ctx.new_page()
        console_errors, page_errors = [], []
        page.on('console', lambda m: console_errors.append(m.text) if m.type == 'error' else None)
        page.on('pageerror', lambda e: page_errors.append(str(e)))
        page.goto(base + '/', wait_until='domcontentloaded')
        page.wait_for_selector('.row', timeout=15000)
        page.wait_for_timeout(350)

        def mobile_tokens():
            vals = page.evaluate("""() => {
              const cs = getComputedStyle(document.documentElement);
              const icon = document.querySelector('.icon-btn');
              return {
                ready: document.documentElement.classList.contains('e48-motion-ready'),
                press: cs.getPropertyValue('--dur-press').trim(),
                sheet: cs.getPropertyValue('--dur-sheet').trim(),
                drawerEase: cs.getPropertyValue('--ease-drawer').trim(),
                grip: !!document.querySelector('#drawer .e48-drawer-grip'),
                gripDisplay: document.querySelector('#drawer .e48-drawer-grip') ? getComputedStyle(document.querySelector('#drawer .e48-drawer-grip')).display : '',
                iconTransition: icon ? getComputedStyle(icon).transitionProperty : '',
                searchSummary: document.getElementById('searchSummary') ? true : false
              };
            }""")
            ok(vals['ready'], 'e48-motion-ready class missing')
            eq(vals['press'], '130ms', '--dur-press')
            eq(vals['sheet'], '360ms', '--dur-sheet')
            ok(('0.32' in vals['drawerEase'] or '.32' in vals['drawerEase']) and ('0.72' in vals['drawerEase'] or '.72' in vals['drawerEase']), '--ease-drawer missing: ' + vals['drawerEase'])
            ok(vals['grip'], 'real drawer grip not inserted')
            eq(vals['gripDisplay'], 'block', 'grip display on mobile')
            ok('scale' in vals['iconTransition'], 'icon-btn transition lacks scale: ' + vals['iconTransition'])
        test('移动端：E48 tokens、拖动手柄与按压缩放过渡生效', mobile_tokens)

        def open_drawer():
            page.locator('.row').first.locator('.fname').click()
            page.wait_for_selector('#content.with-drawer .drawer', timeout=5000)
            page.wait_for_timeout(420)
            ok(page.locator('#content.with-drawer').count() == 1, 'drawer did not open')
        test('移动端：点击文件打开详情抽屉', open_drawer)

        def grip_box():
            return page.locator('#drawer .e48-drawer-grip').bounding_box()

        def swipe(dy, steps=8, step_delay=0.012, hold=0.0):
            box = grip_box()
            ok(box and box['height'] > 0, 'grip not visible')
            x = box['x'] + box['width'] / 2
            y = box['y'] + box['height'] / 2
            page.mouse.move(x, y)
            page.mouse.down()
            page.wait_for_timeout(32)  # 让 pointerdown/捕获先落稳，避免并发负载下丢首帧
            for i in range(1, steps + 1):
                page.mouse.move(x, y + dy * i / steps)
                if step_delay:
                    page.wait_for_timeout(int(step_delay * 1000))
            if hold:
                page.wait_for_timeout(int(hold * 1000))
            else:
                page.wait_for_timeout(28)  # 末次 move 与 pointerup 之间留事件处理时间（<90ms 空闲阈值）
            page.mouse.up()

        def snap_back_small():
            top0 = page.locator('#drawer').bounding_box()['y']
            swipe(42, steps=6, step_delay=0.03)
            # E56：等回弹清理定时器真正执行完（固定 480ms 与 420ms 清理点贴近时，Chromium 合成层取消瞬间会把下一次 pointerdown 命中到 html）
            page.wait_for_function("() => { const d=document.getElementById('drawer'); return d.style.transform === '' && !d.classList.contains('is-e48-dragging'); }", timeout=2000)
            page.wait_for_timeout(60)
            ok(page.locator('#content.with-drawer').count() == 1, 'small drag should not close drawer')
            st = page.evaluate("() => { const d=document.getElementById('drawer'); return {tr:d.style.transform, cl:d.className, top:d.getBoundingClientRect().top, gripTouch:getComputedStyle(document.querySelector('.e48-drawer-grip')).touchAction}; }")
            eq(st['tr'], '', 'inline transform should clear after snap-back')
            ok('is-e48-dragging' not in st['cl'], 'dragging class should clear')
            ok(abs(st['top'] - top0) < 3, f"drawer should return to top {top0}, got {st['top']}")
            eq(st['gripTouch'], 'none', 'grip touch-action')
        test('移动端：小位移慢拖后回弹并保持打开', snap_back_small)

        def drag_live():
            box = grip_box()
            x = box['x'] + box['width'] / 2
            y = box['y'] + box['height'] / 2
            page.mouse.move(x, y)
            page.mouse.down()
            page.mouse.move(x, y + 30)
            page.wait_for_timeout(30)
            mid = page.evaluate("() => { const d=document.getElementById('drawer'); return {tr:d.style.transform, drag:d.classList.contains('is-e48-dragging')}; }")
            page.mouse.move(x, y, steps=2)
            page.wait_for_timeout(30)
            page.mouse.up()
            # E56：等待回弹 420ms 清理定时器结束再加一点余量，避免固定 420ms 与清理点撞车
            page.wait_for_function("() => { const d=document.getElementById('drawer'); return d.style.transform === '' && !d.classList.contains('is-e48-dragging'); }", timeout=2000)
            page.wait_for_timeout(60)
            ok(mid['drag'], 'drag class not applied while dragging')
            ok('translate3d' in mid['tr'] or 'matrix' in mid['tr'], 'drawer not following pointer: ' + mid['tr'])
            ok(page.locator('#content.with-drawer').count() == 1, 'return drag should keep drawer open')
        test('移动端：拖动时抽屉跟手位移，归位后保持打开', drag_live)

        def close_by_distance():
            swipe(230, steps=10, step_delay=0.02)
            page.wait_for_function("() => !document.querySelector('#content.with-drawer')", timeout=2500)
            page.wait_for_timeout(60)
            eq(page.locator('#content.with-drawer').count(), 0, 'large drag should close drawer')
            st = page.evaluate("() => { const d=document.getElementById('drawer'); return {tr:d.style.transition, tf:d.style.transform}; }")
            eq(st['tr'], '', 'inline transition should clear after close')
            eq(st['tf'], '', 'inline transform should clear after close')
        test('移动端：下滑超过阈值关闭抽屉并清理内联样式', close_by_distance)

        def close_by_velocity():
            page.locator('.row').first.locator('.fname').click()
            page.wait_for_selector('#content.with-drawer .drawer', timeout=5000)
            page.wait_for_timeout(420)
            # E56：58px/约100ms 贴近 0.55px/ms 速度阈值，在并发负载下偶发变慢；改用 76px 保持短距离快滑语义并留出余量
            swipe(76, steps=2, step_delay=0.002)
            page.wait_for_function("() => !document.querySelector('#content.with-drawer')", timeout=2500)
            page.wait_for_timeout(60)
            eq(page.locator('#content.with-drawer').count(), 0, 'fast flick should close drawer')
        test('移动端：短距离快速下滑（速度判定）也可关闭抽屉', close_by_velocity)

        def drawer_close_btn():
            page.locator('.row').first.locator('.fname').click()
            page.wait_for_selector('#content.with-drawer .drawer', timeout=5000)
            page.wait_for_timeout(420)
            page.screenshot(path=str(shots / 'mobile-drawer-after.png'))
            page.locator('#drawerClose').click()
            page.wait_for_timeout(320)
            eq(page.locator('#content.with-drawer').count(), 0, 'close button should still close drawer')
        test('移动端：拖拽改造后原关闭按钮仍可用', drawer_close_btn)

        def data_anim_off():
            page.evaluate("() => { document.documentElement.dataset.anim = 'off'; }")
            page.locator('.row').first.locator('.fname').click()
            page.wait_for_selector('#content.with-drawer .drawer', timeout=5000)
            page.wait_for_timeout(100)
            swipe(230, steps=5, step_delay=0.01)
            page.wait_for_timeout(180)
            eq(page.locator('#content.with-drawer').count(), 1, 'data-anim=off should disable drag-dismiss')
            page.locator('#drawerClose').click()
            page.wait_for_timeout(80)
            eq(page.locator('#content.with-drawer').count(), 0, 'close button should still work with data-anim=off')
            page.evaluate("() => { document.documentElement.dataset.anim = 'on'; }")
        test('偏好设置：data-anim=off 时关闭抽屉手势', data_anim_off)

        def search_motion():
            page.fill('#search', 'e48needle')
            page.wait_for_selector('.search-summary:not([hidden])', timeout=8000)
            page.wait_for_selector('.row.has-snippet .search-snippet-text mark', timeout=8000)
            vals = page.evaluate("""() => {
              const s = document.getElementById('searchSummary');
              const m = document.querySelector('.row.has-snippet .search-snippet-text mark');
              const q = document.createElement('div'); q.className='q-item';
              document.getElementById('queueList').appendChild(q);
              const qa = getComputedStyle(q).animationName;
              q.remove();
              return {
                summary: getComputedStyle(s).animationName,
                mark: m ? getComputedStyle(m).animationName : '',
                queue: qa,
                markText: m ? m.textContent : ''
              };
            }""")
            eq(vals['summary'], 'e48SummaryIn', 'search summary animation')
            eq(vals['mark'], 'e48MarkIn', 'search mark animation')
            ok('e48needle' in vals['markText'], 'mark text expected')
            eq(vals['queue'], 'e48QueueIn', 'queue item animation')
        test('搜索：摘要滑入、命中 mark 揭示与队列项入场动效生效', search_motion)

        def console_clean():
            eq(console_errors, [], 'console errors')
            eq(page_errors, [], 'page errors')
        test('移动端主界面：无 console error / pageerror', console_clean)
        ctx.close()

        # ── A2. 桌面视口：E48 拖拽不干扰侧边抽屉 ──
        dctx0 = browser.new_context(viewport={'width': 1280, 'height': 900})
        dpg = dctx0.new_page()
        dpg.goto(base + '/', wait_until='domcontentloaded')
        dpg.wait_for_selector('.row', timeout=15000)
        dpg.wait_for_timeout(300)

        def desktop_drawer():
            dpg.locator('.row').first.locator('.fname').click()
            dpg.wait_for_selector('#content.with-drawer .drawer', timeout=5000)
            dpg.wait_for_timeout(480)
            vals = dpg.evaluate("""() => { const g=document.querySelector('#drawer .e48-drawer-grip'); return {mobile:matchMedia('(max-width: 760px)').matches, grip:getComputedStyle(g).display}; }""")
            eq(vals['mobile'], False, 'desktop media query')
            eq(vals['grip'], 'none', 'grip hidden on desktop')
            box = dpg.locator('#drawer .drawer-head').bounding_box()
            x = box['x'] + 40; y = box['y'] + 24
            dpg.mouse.move(x, y); dpg.mouse.down(); dpg.mouse.move(x, y + 180, steps=6); dpg.mouse.up()
            dpg.wait_for_timeout(200)
            eq(dpg.locator('#content.with-drawer').count(), 1, 'desktop drawer should stay open after header drag')
        test('桌面视口：抽屉保持侧边布局，拖拽逻辑不介入', desktop_drawer)
        dctx0.close()

        # ── B. 减弱动效偏好：关闭抽屉手势，动画近似即时 ──
        rctx = browser.new_context(viewport={'width': 390, 'height': 844}, has_touch=True,
                                   is_mobile=True, reduced_motion='reduce')
        rpage = rctx.new_page()
        rpage.goto(base + '/', wait_until='domcontentloaded')
        rpage.wait_for_selector('.row', timeout=15000)
        rpage.wait_for_timeout(250)

        def reduced_motion():
            rpage.locator('.row').first.locator('.fname').click()
            rpage.wait_for_selector('#content.with-drawer .drawer', timeout=5000)
            rpage.wait_for_timeout(80)
            box = rpage.locator('#drawer .e48-drawer-grip').bounding_box()
            x = box['x'] + box['width'] / 2
            y = box['y'] + box['height'] / 2
            rpage.mouse.move(x, y)
            rpage.mouse.down()
            rpage.mouse.move(x, y + 230, steps=5)
            mid = rpage.evaluate("() => { const d=document.getElementById('drawer'); return {tr:d.style.transform, drag:d.classList.contains('is-e48-dragging')}; }")
            rpage.mouse.up()
            rpage.wait_for_timeout(120)
            ok(not mid['drag'] and mid['tr'] == '', 'reduced-motion should not start drag gesture')
            eq(rpage.locator('#content.with-drawer').count(), 1, 'reduced-motion drag should not close drawer')
            anim = rpage.evaluate("() => { const i=document.querySelector('.icon-btn'); return {dur:getComputedStyle(i).transitionDuration, gripAnim:getComputedStyle(document.querySelector('.e48-drawer-grip'),'::before').animationName}; }")
            ok(anim['dur'] in ('0s', '1e-05s', '1e-06s', '0.001ms'), 'reduced motion duration should collapse: ' + anim['dur'])
            rpage.goto(base + '/?share=' + share_slug, wait_until='domcontentloaded')
            rpage.wait_for_selector('#e12Share .e12-wrap .e12-title', timeout=15000)
            rpage.wait_for_selector('#e12Share .e12-row', timeout=15000)
            rpage.wait_for_selector('#e12Share .e12-comments', timeout=15000)
            names = rpage.evaluate("""() => ({title:getComputedStyle(document.querySelector('.e12-title')).animationName, row:getComputedStyle(document.querySelector('.e12-row')).animationName, comments:getComputedStyle(document.querySelector('.e12-comments')).animationName})""")
            eq(names['title'], 'none', 'reduced-motion share title should not animate')
            eq(names['row'], 'none', 'reduced-motion share row should not animate')
            eq(names['comments'], 'none', 'reduced-motion share comments should not animate')
        test('可访问性：prefers-reduced-motion 下不启用手势/入场，过渡即时', reduced_motion)
        rctx.close()

        # ── C. 公开分享页：入场编排 + 留言发布反馈 ──
        dctx = browser.new_context(viewport={'width': 1280, 'height': 900})
        sp = dctx.new_page()
        s_err, sp_err = [], []
        sp.on('console', lambda m: s_err.append(m.text) if m.type == 'error' else None)
        sp.on('pageerror', lambda e: sp_err.append(str(e)))
        sp.goto(base + '/?share=' + share_slug, wait_until='domcontentloaded')
        sp.wait_for_selector('#e12Share .e12-wrap .e12-title', timeout=15000)
        sp.wait_for_selector('#e12Share .e12-row', timeout=15000)
        sp.wait_for_selector('#e12Share .e12-comments', timeout=15000)
        sp.wait_for_timeout(500)

        def share_entrance():
            vals = sp.evaluate("""() => {
              const g = s => { const el=document.querySelector(s); return el ? getComputedStyle(el).animationName : null; };
              return {
                title: g('.e12-title'),
                ledger: g('.e12-ledger'),
                row: g('.e12-row'),
                comments: g('.e12-comments'),
                seal: g('.e12-seal')
              };
            }""")
            ok('e48Rise' in (vals['title'] or ''), 'share title entrance: ' + str(vals['title']))
            ok('e48Rise' in (vals['ledger'] or ''), 'share ledger entrance')
            ok('e48Rise' in (vals['row'] or ''), 'share row entrance')
            ok('e48Rise' in (vals['comments'] or ''), 'share comments entrance')
            ok('e12-stamp' in (vals['seal'] or ''), 'share seal stamp kept')
        test('公开分享页：标题/列表/留言区错峰入场与印章动效', share_entrance)

        def share_comment():
            sp.fill('#e12CommentName', '动效验收')
            sp.focus('#e12CommentText')
            focus_glow = sp.evaluate("() => { const f=document.querySelector('.e12-comment-form'); const cs=getComputedStyle(f); return {shadow:cs.boxShadow, border:cs.borderColor}; }")
            ok(focus_glow['shadow'] and focus_glow['shadow'] != 'none', 'comment form focus-within glow missing')
            sp.fill('#e12CommentText', '留言入场反馈检查')
            sp.locator('#e12CommentForm button[type=submit]').click()
            sp.wait_for_function("() => document.querySelector('#e12CommentList .e12-comment') && document.querySelector('#e12CommentList .e12-comment').textContent.includes('留言入场反馈检查')", timeout=8000)
            vals = sp.evaluate("""() => {
              const c = document.querySelector('#e12CommentList .e12-comment');
              const n = document.getElementById('e12CommentCount');
              const m = document.getElementById('e12CommentMsg');
              return {
                commentAnim: getComputedStyle(c).animationName,
                countAnim: getComputedStyle(n).animationName,
                countPop: n.classList.contains('e48-count-pop'),
                msg: m ? m.textContent : ''
              };
            }""")
            ok('e48CommentIn' in (vals['commentAnim'] or ''), 'new comment entrance animation missing: ' + str(vals['commentAnim']))
            ok(vals['countPop'] and 'e48CountPop' in (vals['countAnim'] or ''), 'comment count pulse missing')
            eq(vals['msg'], '留言已发布', 'comment status message')
            sp.screenshot(path=str(shots / 'share-after.png'), full_page=True)
        test('公开分享页：发布留言后新留言入场 + 计数脉冲 + 表单聚焦反馈', share_comment)

        def share_console():
            eq(s_err, [], 'share console errors')
            eq(sp_err, [], 'share page errors')
        test('公开分享页：无 console error / pageerror', share_console)
        dctx.close()
        browser.close()


if __name__ == '__main__':
    try:
        main()
    finally:
        stop_server()
        shutil.rmtree(TMP, ignore_errors=True)
    failed = [r for r in results if not r[1]]
    print(f'\nE48 动效验收：{len(results) - len(failed)}/{len(results)} 通过')
    if failed:
        for name, _, err in failed:
            print('  FAIL:', name, '-', err)
        sys.exit(1)
