#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E63 个人中心增强与 UI 动效验收（Playwright / Chromium，隔离临时数据与随机端口）。
运行：python3 tests/e63-account-center-check.py
覆盖：桌面锚定展开/收起、内部错峰与配额条揭示、真实最近动态、流转账跳转、
      存储/偏好/后台入口、退出登录接线、键盘与焦点管理、快速切换可中断、
      手机底部弹层+遮罩无溢出、reduced-motion 与 data-anim=off、英文动态文案、只读成员、零报错零外链。
"""
import hashlib, json, os, re, shutil, socket, subprocess, sys, time, urllib.request, urllib.error, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHROMIUM = '/usr/local/bin/chromium'
SHOTS = ROOT / '.tasks' / 'e63-account-center'
results = []


def ok(cond, msg=''):
    if not cond:
        raise AssertionError(msg or 'assertion failed')


def eq(a, b, msg=''):
    if a != b:
        raise AssertionError(f'{msg}: got {a!r}, expected {b!r}')


def test(name, fn):
    try:
        fn(); results.append((name, True, '')); print('✓ ' + name)
    except Exception as e:
        results.append((name, False, str(e))); print('✗ ' + name + ' :: ' + str(e))
        import traceback; traceback.print_exc(limit=4)


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


class Server:
    def __init__(self):
        self.token = 'e63-token-' + uuid.uuid4().hex
        self.tmp = ROOT / ('.tmp-e63-' + str(os.getpid()))
        self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'
        self.proc = None; self.port = 0; self.base = ''

    def start(self):
        self.port = free_port(); self.base = f'http://127.0.0.1:{self.port}'
        self.tmp.mkdir(parents=True, exist_ok=True)
        cfg = {'port': self.port, 'host': '127.0.0.1', 'accessMode': 'account', 'dataDir': str(self.data),
               'token': self.token, 'serveStatic': True, 'injectToken': False, 'quotaGB': 1,
               'maxFileGB': 0.1, 'zipLimitGB': 0.2, 'downloadCacheGB': 0.5, 'versionMaxCount': 2,
               'trashRetentionDays': 30, 'searchIndexMaxBytes': 512 * 1024, 'activityMaxEntries': 160}
        self.cfg.write_text(json.dumps(cfg, ensure_ascii=False, indent=2))
        env = dict(os.environ); env.update({'PORT': str(self.port), 'HOST': '127.0.0.1',
            'YUNSHU_CONFIG': str(self.cfg), 'YUNSHU_TOKEN': self.token,
            'YUNSHU_ACCESS_MODE': 'account', 'DATA_DIR': str(self.data), 'YUNSHU_SESSION_HOURS': '2'})
        self.proc = subprocess.Popen(['node', 'server.js'], cwd=str(ROOT), env=env,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(150):
            try:
                with urllib.request.urlopen(self.base + '/health', timeout=1) as r:
                    if r.status == 200: return
            except Exception: time.sleep(0.1)
        raise RuntimeError('server not healthy')

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try: self.proc.wait(timeout=4)
            except subprocess.TimeoutExpired: self.proc.kill(); self.proc.wait(timeout=2)
        self.proc = None
        shutil.rmtree(self.tmp, ignore_errors=True)


def api(srv, method, path, body=None, raw=None, headers=None, token=True, cookie=None):
    hd = dict(headers or {})
    if token: hd['Authorization'] = 'Bearer ' + srv.token
    if cookie: hd['Cookie'] = cookie
    if cookie and body is not None:
        hd.setdefault('Origin', srv.base); hd.setdefault('Referer', srv.base + '/'); hd.setdefault('Sec-Fetch-Site', 'same-origin')
    data = raw
    if body is not None:
        hd.setdefault('Content-Type', 'application/json'); data = json.dumps(body).encode()
    req = urllib.request.Request(srv.base + path, data=data, headers=hd, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            buf = r.read(); ct = r.headers.get('Content-Type', '')
            return r.status, (json.loads(buf) if ('json' in ct and buf) else buf)
    except urllib.error.HTTPError as e:
        buf = e.read()
        try: return e.code, json.loads(buf)
        except Exception: return e.code, buf


def login_cookie(srv, body):
    req = urllib.request.Request(srv.base + '/auth/login', data=json.dumps(body).encode(),
                                 headers={'Content-Type': 'application/json'}, method='POST')
    with urllib.request.urlopen(req, timeout=10) as r:
        sc = r.headers.get('Set-Cookie', '')
    ok(sc, 'login did not return Set-Cookie')
    return sc.split(';')[0]


def add_cookie(ctx, base, cookie):
    name, val = cookie.split('=', 1)
    ctx.add_cookies([{'name': name, 'value': val, 'url': base}])


def mk_folder(srv, name, parent='root'):
    fid = 'd' + uuid.uuid4().hex[:12]
    st, js = api(srv, 'POST', '/files', {'id': fid, 'name': name, 'kind': 'folder', 'size': 0, 'parent': parent})
    ok(st in (200, 201), f'mk_folder {st} {js}')
    return fid


def upload_api(srv, name, data='E63 内容\n', parent='root', cookie=None):
    fid = 'f' + uuid.uuid4().hex[:12]
    buf = data.encode('utf-8')
    st, js = api(srv, 'POST', '/files', {'id': fid, 'name': name, 'kind': 'text', 'size': len(buf), 'parent': parent, 'mime': 'text/plain'}, cookie=cookie)
    ok(st in (200, 201), f'create file {st} {js}')
    st, js = api(srv, 'POST', f'/files/{fid}/uploads', {'size': len(buf), 'parts': 1, 'mime': 'text/plain', 'fingerprint': hashlib.sha256(buf).hexdigest()}, cookie=cookie)
    ok(st in (200, 201), f'upload session {st} {js}')
    st, _ = api(srv, 'PUT', f'/uploads/{fid}/parts/0', raw=buf, headers={'Content-Type': 'application/octet-stream'}, cookie=cookie)
    ok(st == 204, f'put part {st}')
    st, js = api(srv, 'POST', f'/uploads/{fid}/complete', {}, cookie=cookie)
    ok(st == 200, f'complete {st} {js}')
    return fid


def attach_errors(ctx, errors, label, external, base):
    def on_page(page):
        page.on('pageerror', lambda e: errors.append(f'{label}:pageerror:{e}'))
        page.on('console', lambda m: errors.append(f'{label}:console:{m.text}') if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        page.on('request', lambda r: external.append(f'{label}:{r.url}') if not (r.url.startswith(base) or r.url.startswith('data:') or r.url.startswith('blob:')) else None)
    ctx.on('page', on_page)


def main():
    from playwright.sync_api import sync_playwright
    SHOTS.mkdir(parents=True, exist_ok=True)
    srv = Server(); srv.start()
    errors, external = [], []
    browser = None
    try:
        admin_cookie = login_cookie(srv, {'user': 'admin', 'token': srv.token})
        # 先建文件夹再上传三份文件：最近 3 条真实动态应全是 upload，最新为英文名文件
        mk_folder(srv, 'E63资料')
        upload_api(srv, 'E63-设计归档.txt', 'E63 设计归档内容\n')
        upload_api(srv, 'E63-会议纪要.txt', 'E63 会议纪要内容\n')
        upload_api(srv, 'E63-budget-note.txt', 'E63 budget note content\n')
        st, act = api(srv, 'GET', '/activity?limit=3')
        ok(st == 200 and len(act.get('items', [])) == 3, f'seed activity failed: {st} {act}')
        # viewer 成员用于只读验证
        st, V = api(srv, 'POST', '/admin/users', {'email': 'viewer@example.com', 'password': 'viewer-pass-1234', 'role': 'viewer', 'quotaGB': 0.5})
        ok(st == 201, f'create viewer {st} {V}')
        viewer_cookie = login_cookie(srv, {'email': 'viewer@example.com', 'password': 'viewer-pass-1234'})

        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])

            # ── 主桌面上下文（管理员） ──
            ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
            attach_errors(ctx, errors, 'admin', external, srv.base)
            add_cookie(ctx, srv.base, admin_cookie)
            page = ctx.new_page()
            page.goto(srv.base + '/', wait_until='domcontentloaded')
            page.wait_for_function("() => window.YUNSHU_ME && window.YUNSHU_ME.role === 'admin' && document.querySelector('.topbar .avatar[data-pf-ready=\"1\"]') && document.getElementById('pfPop') && document.documentElement.dataset.e63Account === '1'", timeout=15000)
            page.wait_for_timeout(300)

            def open_pop(trigger='avatar', via_keyboard=False):
                panel = page.locator('#pfPop')
                if trigger == 'avatar':
                    av = page.locator('.topbar .avatar')
                    if via_keyboard:
                        av.focus(); page.keyboard.press('Enter')
                    else:
                        av.click()
                elif trigger == 'card':
                    page.locator('#pfCard').click()
                elif trigger == 'keyboard-card':
                    page.locator('#pfCard').focus(); page.keyboard.press('Space')
                page.wait_for_selector('#pfPop.is-open', timeout=3000)

            def wait_closed():
                page.wait_for_function("() => { const p = document.getElementById('pfPop'); return p.hidden && !p.classList.contains('is-open'); }", timeout=3000)

            # 1. 桌面锚定动效与错峰
            def desktop_motion():
                st0 = page.evaluate("""() => {
                  const pop = document.getElementById('pfPop');
                  return { hidden: pop.hidden, hasOpen: pop.classList.contains('is-open'), expanded: document.querySelector('.topbar .avatar').getAttribute('aria-expanded') };
                }""")
                ok(st0['hidden'] and not st0['hasOpen'], f'panel should start hidden: {st0}')
                eq(st0['expanded'], 'false', 'initial aria-expanded')
                page.locator('.topbar .avatar').click()
                page.wait_for_selector('#pfPop.is-open', timeout=3000)
                page.wait_for_timeout(320)
                info = page.evaluate("""() => {
                  const pop = document.getElementById('pfPop');
                  const av = document.querySelector('.topbar .avatar');
                  const pr = pop.getBoundingClientRect(), ar = av.getBoundingClientRect();
                  const cs = getComputedStyle(pop);
                  const stats = pop.querySelector('.pf-stats');
                  const qbar = pop.querySelector('#pfQbar');
                  const after = getComputedStyle(qbar, '::after');
                  const styleTxt = document.getElementById('e63-account-style').textContent;
                  const stagger = [...pop.querySelectorAll('.pf-stagger')].map(el => getComputedStyle(el).animationName + '@' + getComputedStyle(el).animationDelay);
                  return {
                    open: pop.classList.contains('is-open'), expanded: av.getAttribute('aria-expanded'), pfOpen: av.dataset.pfOpen,
                    opacity: cs.opacity, visibility: cs.visibility, transform: cs.transform, pointer: cs.pointerEvents,
                    transition: cs.transitionProperty + '|' + cs.transitionDuration,
                    originCss: /transform-origin:top right/.test(styleTxt),
                    rightDiff: Math.abs(pr.right - ar.right), topDiff: Math.abs(pr.top - (ar.bottom + 10)),
                    inside: pop.getBoundingClientRect().right <= innerWidth && pr.left >= 0,
                    statsAnim: getComputedStyle(stats).animationName, statsDelay: getComputedStyle(stats).animationDelay,
                    qbarAnim: getComputedStyle(qbar).animationName, sheenAnim: after.animationName,
                    stagger, focusIn: pop.contains(document.activeElement), activeId: document.activeElement && document.activeElement.id,
                    scrimDisplay: getComputedStyle(document.querySelector('.pf-scrim')).display
                  };
                }""")
                ok(info['open'] and info['expanded'] == 'true' and info['pfOpen'] == '1', f'open state wrong: {info}')
                eq(info['opacity'], '1', 'pop opacity'); eq(info['visibility'], 'visible', 'pop visibility'); eq(info['transform'], 'none', 'pop transform'); eq(info['pointer'], 'auto', 'pop pointer-events')
                ok('opacity' in info['transition'] and 'transform' in info['transition'] and ('0.18s' in info['transition'] or '0.2s' in info['transition']), 'transition not declared: ' + info['transition'])
                ok(info['originCss'], 'transform-origin top right missing')
                ok(info['rightDiff'] <= 2 and info['topDiff'] <= 2, f'pop not anchored to avatar: {info}')
                ok(info['inside'], 'pop outside desktop viewport')
                eq(info['statsAnim'], 'pfRise', 'stagger animation'); eq(info['statsDelay'], '0.076s', 'stagger delay')
                eq(info['qbarAnim'], 'pfBar', 'qbar reveal animation'); eq(info['sheenAnim'], 'pfSheen', 'qbar sheen animation')
                ok(len(info['stagger']) >= 6 and any('0.154s' in x for x in info['stagger']), f'stagger groups missing: {info["stagger"]}')
                ok(info['focusIn'] and info['activeId'] == 'pfPop', f'focus not moved into dialog: {info}')
                eq(info['scrimDisplay'], 'none', 'desktop scrim display')
            test('桌面：锚定缩放淡入、内部错峰与配额条揭示动效生效', desktop_motion)

            # 2. 内容与最近动态
            def desktop_content():
                page.wait_for_function("() => document.querySelectorAll('#pfRecentList .pf-recent-row').length === 3", timeout=5000)
                info = page.evaluate("""() => {
                  const pop = document.getElementById('pfPop');
                  const txt = id => (document.getElementById(id) || {}).textContent || '';
                  const rows = [...pop.querySelectorAll('#pfRecentList .pf-recent-row')].map(r => ({
                    act: r.querySelector('.pf-recent-act').textContent, name: r.querySelector('.pf-recent-name').textContent, time: r.querySelector('time').textContent,
                    icon: r.querySelector('use') && r.querySelector('use').getAttribute('href')
                  }));
                  const safe = document.getElementById('pfSafe');
                  const qbar = document.getElementById('pfQbar');
                  return {
                    email: txt('pfEmail'), safe: txt('pfSafeText'), safeOk: safe.dataset.ok,
                    files: txt('pfFiles'), folders: txt('pfFolders'), trash: txt('pfTrash'),
                    used: txt('pfUsed'), quota: txt('pfQuota'), pct: txt('pfPct'),
                    qbarW: qbar.style.width, qbarLabel: qbar.parentElement.getAttribute('aria-label'),
                    rows, primary: txt('pfPrimary'), primaryAct: document.getElementById('pfPrimary').dataset.pfAct,
                    logout: txt('pfLogout'), facts: pop.querySelector('.pf-facts').innerText
                  };
                }""")
                ok(info['email'] in ('未绑定邮箱', '已绑定邮箱'), 'email text unexpected: ' + info['email'])
                eq(info['safe'], info['email'], 'security status should mirror email binding')
                eq(info['safeOk'], '1' if info['email'] == '已绑定邮箱' else '0', 'security dot data-ok')
                eq(info['files'], '3', 'files count'); eq(info['folders'], '1', 'folders count'); eq(info['trash'], '0', 'trash count')
                ok(info['quota'].startswith('/ ') and 'GB' in info['quota'], 'quota text: ' + info['quota'])
                ok(info['used'] not in ('—', ''), 'used text missing'); ok(re.match(r'^(\d+(\.\d+)?|<1)%$', info['pct']), 'pct text: ' + info['pct'])
                ok(info['qbarW'].endswith('%') and float(info['qbarW'][:-1]) > 0, 'qbar width: ' + info['qbarW'])
                ok('已用' in info['qbarLabel'] and '共' in info['qbarLabel'], 'qbar aria-label: ' + info['qbarLabel'])
                eq(len(info['rows']), 3, 'recent rows'); eq(info['rows'][0]['act'], '上传了', 'latest activity action')
                eq(info['rows'][0]['name'], 'E63-budget-note.txt', 'latest activity name')
                ok(info['rows'][0]['time'] and all(r['icon'] for r in info['rows']), 'activity time/icon missing: ' + str(info['rows']))
                eq(info['primaryAct'], 'admin', 'admin primary action'); eq(info['primary'], '后台总览', 'admin primary label')
                eq(info['logout'], '退出登录', 'logout label')
                ok('安全状态' in info['facts'] and '空间类型' in info['facts'] and '登录邮箱' in info['facts'], 'facts missing: ' + info['facts'])
                page.screenshot(path=str(SHOTS / 'desktop-open.png'))
            test('桌面：邮箱/安全状态/统计与真实最近动态展示', desktop_content)

            # 3. 最近动态与查看全部打开流转账
            def recent_to_ledger():
                page.locator('#pfRecentList .pf-recent-row').first.click()
                page.wait_for_selector('#e49Ledger:not([hidden])', timeout=4000)
                page.wait_for_timeout(260)
                ok(page.locator('#e49Ledger').is_visible(), 'ledger did not open from recent row')
                page.locator('#e49CloseBtn').click()
                page.wait_for_function("() => document.getElementById('e49Ledger').hidden", timeout=3000)
                wait_closed()
                open_pop()
                page.wait_for_function("() => document.querySelectorAll('#pfRecentList .pf-recent-row').length === 3", timeout=5000)
                page.locator('#pfPop .pf-link[data-pf-act="activity"]').click()
                page.wait_for_selector('#e49Ledger:not([hidden])', timeout=4000)
                page.wait_for_timeout(260)
                ok(page.locator('#e49Ledger').is_visible(), 'ledger did not open from View all')
                page.locator('#e49CloseBtn').click()
                page.wait_for_function("() => document.getElementById('e49Ledger').hidden", timeout=3000)
                wait_closed()
            test('桌面：最近动态行与「查看全部」都能打开流转账', recent_to_ledger)

            # 4. 四个入口逐项可用
            def entries_work():
                open_pop()
                page.locator('#pfPop [data-pf-act="storage"]').click()
                page.wait_for_selector('#e62Storage:not([hidden])', timeout=5000)
                ok('存储清理助手' in page.locator('#e62Storage').inner_text(), 'storage panel content missing')
                wait_closed()
                page.locator('#e62Storage [data-e62-st-close]').click()
                page.wait_for_function("() => document.getElementById('e62Storage').hidden", timeout=3000)

                open_pop()
                page.locator('#pfPop [data-pf-act="settings"]').click()
                page.wait_for_function("() => document.getElementById('content').classList.contains('with-drawer') && !document.getElementById('drawerPanel').hidden && /偏好设置/.test(document.getElementById('drawerPanel').innerText)", timeout=4000)
                ok(page.locator('#drawerPanel .help-tab[data-v="settings"].is-on').count() == 1, 'settings tab not active')
                wait_closed()
                page.locator('#drawerPanel [data-p="close"]').click()
                page.wait_for_function("() => !document.getElementById('content').classList.contains('with-drawer')", timeout=3000)

                open_pop()
                page.locator('#pfPrimary').click()
                page.wait_for_selector('#e17Admin', timeout=5000)
                ok('后台管理' in page.locator('#e17Admin').inner_text(), 'admin panel content missing')
                wait_closed()
                page.locator('#e17Admin [data-e17close]').click()
                page.wait_for_function("() => !document.getElementById('e17Admin')", timeout=3000)
            test('桌面：存储分析、偏好设置、后台总览入口逐项可用', entries_work)

            # 5. 退出登录接线
            def logout_wire():
                page.evaluate("""() => {
                  window.__e63OrigHandle = window.handlePanel;
                  window.__e63LogoutCount = 0; window.__e63LogoutClosed = null;
                  window.handlePanel = function(act, el){
                    if (act === 'logout'){ window.__e63LogoutCount++; window.__e63LogoutClosed = !document.getElementById('pfPop').classList.contains('is-open'); return; }
                    return window.__e63OrigHandle.call(window, act, el);
                  };
                }""")
                try:
                    open_pop(); page.locator('#pfLogout').click()
                    page.wait_for_function("() => window.__e63LogoutCount === 1", timeout=2000)
                    eq(page.evaluate("window.__e63LogoutClosed"), True, 'panel should close before logout')
                    wait_closed()
                finally:
                    page.evaluate("() => { window.handlePanel = window.__e63OrigHandle; }")
            test('桌面：退出登录入口接线并先收起面板', logout_wire)

            # 6. 键盘、焦点归还与三种关闭方式
            def keyboard_focus_close():
                open_pop('avatar', via_keyboard=True)
                page.wait_for_timeout(280)
                ok(page.evaluate("document.getElementById('pfPop').contains(document.activeElement)"), 'focus should be inside panel')
                page.keyboard.press('Escape'); wait_closed()
                eq(page.evaluate("document.activeElement === document.querySelector('.topbar .avatar')"), True, 'Esc should return focus to avatar')
                eq(page.locator('.topbar .avatar').get_attribute('aria-expanded'), 'false', 'Esc aria-expanded')

                open_pop('card'); page.wait_for_timeout(280)
                ok(page.locator('#pfCard .pf-chev').evaluate("el => getComputedStyle(el).transform !== 'none'"), 'chevron should rotate when card expanded')
                page.locator('#pfClose').click(); wait_closed()
                eq(page.evaluate("document.activeElement === document.getElementById('pfCard')"), True, 'close button should return focus to card')

                open_pop(); page.wait_for_timeout(260)
                page.evaluate("document.querySelector('.topbar').dispatchEvent(new MouseEvent('click', {bubbles:true}))")
                wait_closed()
                eq(page.locator('.topbar .avatar').get_attribute('aria-expanded'), 'false', 'outside click aria-expanded')
            test('桌面：键盘打开、Esc/关闭按钮/外部点击关闭与焦点归还', keyboard_focus_close)

            # 7. 快速开关可中断
            def rapid_toggle():
                av = page.locator('.topbar .avatar')
                av.click(); page.wait_for_selector('#pfPop.is-open', timeout=2000)
                av.click(); av.click()
                page.wait_for_timeout(30)
                page.wait_for_selector('#pfPop.is-open', timeout=2000)
                page.wait_for_timeout(330)
                info = page.evaluate("""() => { const p = document.getElementById('pfPop'), cs = getComputedStyle(p); return { hidden: p.hidden, open: p.classList.contains('is-open'), opacity: cs.opacity, expanded: document.querySelector('.topbar .avatar').getAttribute('aria-expanded') }; }""")
                ok(not info['hidden'] and info['open'] and info['opacity'] == '1' and info['expanded'] == 'true', f'rapid toggle left inconsistent state: {info}')
                page.keyboard.press('Escape'); wait_closed()
            test('桌面：快速连续开关能中断并重定向到正确终态', rapid_toggle)

            ctx.close()

            # ── reduced-motion 与 data-anim=off ──
            rctx = browser.new_context(viewport={'width': 1440, 'height': 900}, reduced_motion='reduce')
            attach_errors(rctx, errors, 'reduced', external, srv.base)
            add_cookie(rctx, srv.base, admin_cookie)
            rp = rctx.new_page(); rp.goto(srv.base + '/', wait_until='domcontentloaded')
            rp.wait_for_function("() => window.YUNSHU_ME && window.YUNSHU_ME.role === 'admin' && document.getElementById('pfPop')", timeout=15000)
            rp.wait_for_timeout(200)

            def reduced_motion():
                rp.locator('.topbar .avatar').click(); rp.wait_for_selector('#pfPop.is-open', timeout=2000)
                info = rp.evaluate("""() => { const p = document.getElementById('pfPop'), s = p.querySelector('.pf-stats'), q = p.querySelector('#pfQbar'); return { transform: getComputedStyle(p).transform, transition: getComputedStyle(p).transitionDuration, statsAnim: getComputedStyle(s).animationName, qAnim: getComputedStyle(q).animationName }; }""")
                eq(info['transform'], 'none', 'reduced transform'); eq(info['statsAnim'], 'none', 'reduced stagger none'); eq(info['qAnim'], 'none', 'reduced qbar none')
                ok(all(x.strip() in ('0s', '0ms') for x in info['transition'].split(',')), 'reduced transition should be none: ' + info['transition'])
                rp.locator('#pfClose').click()
                eq(rp.evaluate("document.getElementById('pfPop').hidden"), True, 'reduced close should be immediate')
                # data-anim=off 同样即时收起
                rp.evaluate("document.documentElement.dataset.anim = 'off'")
                rp.locator('.topbar .avatar').click(); rp.wait_for_selector('#pfPop.is-open', timeout=2000)
                rp.keyboard.press('Escape')
                eq(rp.evaluate("document.getElementById('pfPop').hidden"), True, 'data-anim off close should be immediate')
            test('无障碍：prefers-reduced-motion 与 data-anim=off 零动画且即时收起', reduced_motion)
            rctx.close()

            # ── 手机 390×844 ──
            mctx = browser.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True)
            attach_errors(mctx, errors, 'mobile', external, srv.base)
            add_cookie(mctx, srv.base, admin_cookie)
            mp = mctx.new_page(); mp.goto(srv.base + '/', wait_until='domcontentloaded')
            mp.wait_for_function("() => window.YUNSHU_ME && window.YUNSHU_ME.role === 'admin' && document.querySelector('.topbar .avatar[data-pf-ready=\"1\"]') && document.getElementById('pfPop')", timeout=15000)
            mp.wait_for_timeout(250)

            def mobile_sheet():
                mp.locator('.topbar .avatar').tap()
                mp.wait_for_selector('#pfPop.is-open', timeout=3000)
                mp.wait_for_function("() => document.querySelectorAll('#pfRecentList .pf-recent-row').length === 3", timeout=5000)
                mp.wait_for_timeout(340)
                info = mp.evaluate("""() => {
                  const pop = document.getElementById('pfPop'), sc = document.querySelector('.pf-scrim'), pr = pop.getBoundingClientRect(), cs = getComputedStyle(pop), scs = getComputedStyle(sc);
                  return {
                    vw: innerWidth, vh: innerHeight, sw: document.documentElement.scrollWidth,
                    left: pr.left, right: pr.right, top: pr.top, bottom: pr.bottom, width: pr.width, height: pr.height,
                    bottomGap: innerHeight - pr.bottom, radius: cs.borderRadius, transformOrigin: cs.transformOrigin,
                    overflowY: cs.overflowY, scrollH: pop.scrollHeight, clientH: pop.clientHeight,
                    scrimHidden: sc.hidden, scrimOpacity: scs.opacity, scrimDisplay: scs.display, scrimPos: scs.position, scrimZ: scs.zIndex,
                    popZ: cs.zIndex, actMinH: parseFloat(getComputedStyle(pop.querySelector('.pf-act')).minHeight),
                    logoutMinH: parseFloat(getComputedStyle(pop.querySelector('#pfLogout')).minHeight)
                  };
                }""")
                ok(info['sw'] <= info['vw'] + 1, f'mobile horizontal overflow: {info}')
                ok(info['left'] >= 10 and info['right'] <= info['vw'] - 10, f'sheet horizontal bounds wrong: {info}')
                ok(info['bottomGap'] >= 8 and info['bottomGap'] <= 18, f'sheet should sit at bottom: {info}')
                ok(info['top'] >= 0 and info['height'] <= info['vh'] - 20, f'sheet exceeds viewport: {info}')
                ok(info['radius'] in ('16px',), 'sheet radius: ' + info['radius']); eq(info['overflowY'], 'auto', 'sheet internal scroll')
                ok(info['scrollH'] <= info['clientH'] + 1, f'sheet content should fit without needing scroll on 390x844: {info}')
                ok(not info['scrimHidden'] and info['scrimOpacity'] == '1' and info['scrimDisplay'] != 'none' and info['scrimPos'] == 'fixed' and int(info['scrimZ']) < int(info['popZ']), f'scrim wrong: {info}')
                ok(info['actMinH'] >= 42 and info['logoutMinH'] >= 36, f'mobile touch target too small: {info}')
                mp.screenshot(path=str(SHOTS / 'mobile-open.png'))
                # 点遮罩关闭
                mp.locator('.pf-scrim').tap(position={'x': 20, 'y': 20})
                mp.wait_for_function("() => document.getElementById('pfPop').hidden", timeout=3000)
                ok(not mp.locator('#pfPop').is_visible(), 'sheet did not close on scrim tap')
                # 再开一次，确认无残留内联 top/left 导致错位
                mp.locator('.topbar .avatar').tap(); mp.wait_for_selector('#pfPop.is-open', timeout=3000)
                pos = mp.evaluate("""() => { const p = document.getElementById('pfPop'); const r = p.getBoundingClientRect(); return { sw: document.documentElement.scrollWidth, vw: innerWidth, left: r.left, right: r.right, bottomGap: innerHeight - r.bottom }; }""")
                ok(pos['sw'] <= pos['vw'] + 1 and pos['left'] >= 10 and pos['right'] <= pos['vw'] - 10, f'reopen sheet overflow: {pos}')
                mp.keyboard.press('Escape'); mp.wait_for_function("() => document.getElementById('pfPop').hidden", timeout=3000)
            test('手机 390×844：底部弹层+遮罩、无横向溢出、内部布局与触控目标', mobile_sheet)
            mctx.close()

            # ── 英文切换 ──
            ectx = browser.new_context(viewport={'width': 1440, 'height': 900})
            attach_errors(ectx, errors, 'en', external, srv.base)
            add_cookie(ectx, srv.base, admin_cookie)
            ep = ectx.new_page(); ep.goto(srv.base + '/?lang=en', wait_until='domcontentloaded')
            ep.wait_for_function("() => window.YUNSHU_ME && window.YUNSHU_ME.role === 'admin' && document.querySelector('.topbar .avatar[data-pf-ready=\"1\"]') && document.getElementById('pfPop')", timeout=15000)
            ep.wait_for_timeout(250)

            def english_panel():
                ep.locator('.topbar .avatar').click(); ep.wait_for_selector('#pfPop.is-open', timeout=3000)
                ep.wait_for_function("() => document.querySelectorAll('#pfRecentList .pf-recent-row').length === 3", timeout=5000)
                ep.wait_for_timeout(250)
                info = ep.evaluate("""() => {
                  const pop = document.getElementById('pfPop'); const q = s => (pop.querySelector(s) || {}).textContent || '';
                  const rows = [...pop.querySelectorAll('.pf-recent-row')].map(r => ({ act: r.querySelector('.pf-recent-act').textContent, name: r.querySelector('.pf-recent-name').textContent }));
                  return {
                    lang: document.documentElement.lang, role: q('#pfPopRole'), safeLabel: (pop.querySelector('.pf-facts dt:nth-of-type(1)') || {}).textContent || '',
                    facts: pop.querySelector('.pf-facts').innerText, recentTitle: q('.pf-recent-title'), link: q('.pf-link'), logout: q('#pfLogout'),
                    storage: q('[data-pf-act="storage"]'), settings: q('[data-pf-act="settings"]'), primary: q('#pfPrimary'),
                    rows, recentLabel: pop.querySelector('.pf-recent').getAttribute('aria-label'), note: q('.pf-note')
                  };
                }""")
                eq(info['lang'], 'en', 'html lang'); ok('Administrator' in info['role'] and 'Personal Drive' in info['role'], 'english role: ' + info['role'])
                ok('Security status' in info['facts'] and ('Email linked' in info['facts'] or 'Email not linked' in info['facts']), 'english facts: ' + info['facts'])
                eq(info['recentTitle'], 'Recent activity', 'recent title en'); ok('View all' in info['link'], 'view all en: ' + info['link'])
                eq(info['logout'], 'Sign out', 'logout en'); ok('Storage analytics' in info['storage'], 'storage en: ' + info['storage'])
                ok('Preferences' in info['settings'], 'settings en: ' + info['settings']); eq(info['primary'], 'Admin overview', 'primary en')
                eq(info['rows'][0]['act'], 'Uploaded', 'activity label en'); eq(info['rows'][0]['name'], 'E63-budget-note.txt', 'activity name en')
                eq(info['recentLabel'], 'Recent activity', 'recent aria-label en')
                ok('not other members' in info['note'], 'note en: ' + info['note'])
                for r in info['rows']:
                    ok(not re.search(r'[\u4e00-\u9fff]', r['act']), 'untranslated activity label: ' + r['act'])
                side = ep.evaluate("""() => ({ count: document.getElementById('pfCount').textContent, cardLabel: document.getElementById('pfCard').getAttribute('aria-label'), avTitle: document.querySelector('.topbar .avatar').title })""")
                eq(side['count'], '3 files', 'sidebar file count en')
                ok(not re.search(r'[\u4e00-\u9fff]', side['cardLabel']) and 'Open profile' in side['cardLabel'], 'sidebar aria-label en: ' + side['cardLabel'])
                ok(not re.search(r'[\u4e00-\u9fff]', side['avTitle']) and 'Click to open profile' in side['avTitle'], 'avatar title en: ' + side['avTitle'])
                ep.screenshot(path=str(SHOTS / 'desktop-en.png'))
                ep.wait_for_timeout(2700)
                stable = ep.evaluate("""() => ({ count: document.getElementById('pfCount').textContent, role: document.getElementById('pfPopRole').textContent, safe: document.getElementById('pfSafeText').textContent, logout: document.getElementById('pfLogout').textContent, first: (document.querySelector('.pf-recent-row .pf-recent-act') || {}).textContent || '' })""")
                ok(stable['count'] == '3 files' and 'Administrator' in stable['role'] and stable['safe'] in ('Email linked', 'Email not linked') and stable['logout'] == 'Sign out' and stable['first'] == 'Uploaded', f'EN text not stable across render tick: {stable}')
                ep.keyboard.press('Escape'); ep.wait_for_function("() => document.getElementById('pfPop').hidden", timeout=3000)
                # 点击顶栏语言按钮切回中文再开面板
                ep.locator('#langBtn').click()
                ep.wait_for_function("() => document.documentElement.lang === 'zh-CN'", timeout=3000)
                ep.locator('.topbar .avatar').click(); ep.wait_for_selector('#pfPop.is-open', timeout=3000)
                ep.wait_for_function("() => document.querySelectorAll('#pfRecentList .pf-recent-row').length === 3", timeout=5000)
                ep.wait_for_timeout(200)
                zh = ep.evaluate("""() => { const p = document.getElementById('pfPop'); return { title: p.querySelector('.pf-recent-title').textContent, link: p.querySelector('.pf-link').textContent, logout: p.querySelector('#pfLogout').textContent, act: p.querySelector('.pf-recent-act').textContent, primary: p.querySelector('#pfPrimary').textContent }; }""")
                ok(zh['title'] == '最近动态' and '查看全部' in zh['link'] and zh['logout'] == '退出登录' and zh['act'] == '上传了' and zh['primary'] == '后台总览', f'zh switch back failed: {zh}')
            test('双语：英文切换后静态与动态文案即时翻译，切回中文正确还原', english_panel)
            ectx.close()

            # ── 只读成员 ──
            vctx = browser.new_context(viewport={'width': 1440, 'height': 900})
            attach_errors(vctx, errors, 'viewer', external, srv.base)
            add_cookie(vctx, srv.base, viewer_cookie)
            vp = vctx.new_page(); vp.goto(srv.base + '/', wait_until='domcontentloaded')
            vp.wait_for_function("() => window.YUNSHU_ME && window.YUNSHU_ME.role === 'viewer' && document.body.classList.contains('ys-readonly') && document.querySelector('.topbar .avatar[data-pf-ready=\"1\"]') && document.getElementById('pfPop')", timeout=15000)
            vp.wait_for_timeout(250)

            def viewer_panel():
                vp.locator('.topbar .avatar').click(); vp.wait_for_selector('#pfPop.is-open', timeout=3000)
                vp.wait_for_function("() => document.getElementById('pfSafeText').textContent === '已绑定邮箱' && /暂无动态记录/.test(document.getElementById('pfRecentList').innerText)", timeout=5000)
                info = vp.evaluate("""() => { const p = document.getElementById('pfPop'); return {
                  email: p.querySelector('#pfEmail').textContent, safe: p.querySelector('#pfSafeText').textContent, safeOk: p.querySelector('#pfSafe').dataset.ok,
                  primary: p.querySelector('#pfPrimary').textContent, primaryAct: p.querySelector('#pfPrimary').dataset.pfAct,
                  logout: p.querySelector('#pfLogout').textContent, recent: p.querySelector('#pfRecentList').innerText,
                  files: p.querySelector('#pfFiles').textContent, role: p.querySelector('#pfPopRole').textContent
                }; }""")
                eq(info['email'], 'viewer@example.com', 'viewer email'); eq(info['safe'], '已绑定邮箱', 'viewer security'); eq(info['safeOk'], '1', 'viewer dot ok')
                ok('只读成员' in info['role'], 'viewer role text: ' + info['role'])
                eq(info['primaryAct'], 'security', 'viewer primary action'); eq(info['primary'], '账户安全与设备管理', 'viewer primary label')
                eq(info['logout'], '退出登录', 'viewer logout'); ok('暂无动态记录' in info['recent'], 'viewer empty recent: ' + info['recent'])
                eq(info['files'], '0', 'viewer files count')
                vp.wait_for_timeout(340)
                vp.screenshot(path=str(SHOTS / 'viewer-open.png'))
                vp.keyboard.press('Escape'); vp.wait_for_function("() => document.getElementById('pfPop').hidden", timeout=3000)
            test('只读成员：邮箱已绑定安全态、专属入口与空动态占位', viewer_panel)
            vctx.close()

            # ── 最近动态读取失败：温和占位，面板其余功能仍可用 ──
            fctx = browser.new_context(viewport={'width': 1440, 'height': 900})
            attach_errors(fctx, errors, 'activity-fail', external, srv.base)
            add_cookie(fctx, srv.base, admin_cookie)
            fp = fctx.new_page()
            fp.route('**/activity?limit=3*', lambda route: route.fulfill(status=500, content_type='application/json', body='{"error":"boom"}'))
            fp.goto(srv.base + '/', wait_until='domcontentloaded')
            fp.wait_for_function("() => window.YUNSHU_ME && window.YUNSHU_ME.role === 'admin' && document.querySelector('.topbar .avatar[data-pf-ready=\"1\"]') && document.getElementById('pfPop')", timeout=15000)
            fp.wait_for_timeout(200)

            def activity_failure_placeholder():
                fp.locator('.topbar .avatar').click(); fp.wait_for_selector('#pfPop.is-open', timeout=3000)
                fp.wait_for_function("() => /暂无动态记录/.test(document.getElementById('pfRecentList').innerText)", timeout=5000)
                info = fp.evaluate("""() => { const p = document.getElementById('pfPop'); return { recent: p.querySelector('#pfRecentList').innerText, logout: p.querySelector('#pfLogout').textContent, primary: p.querySelector('#pfPrimary').textContent, acts: p.querySelectorAll('.pf-act').length }; }""")
                ok('暂无动态记录' in info['recent'] and '正在读取' not in info['recent'], 'failure placeholder wrong: ' + info['recent'])
                ok(info['logout'] == '退出登录' and info['primary'] == '后台总览' and info['acts'] >= 3, 'panel unusable after activity failure: ' + str(info))
                fp.keyboard.press('Escape'); fp.wait_for_function("() => document.getElementById('pfPop').hidden", timeout=3000)
            test('最近动态读取失败：显示温和占位且其余入口仍可用', activity_failure_placeholder)
            fctx.close()

        eq(external, [], 'unexpected external requests')
        ok(not errors, 'console/page errors: ' + json.dumps(errors, ensure_ascii=False))
    finally:
        try:
            if browser: browser.close()
        except Exception:
            pass
        srv.stop()
        for d in ROOT.glob('.tmp-e63-*'):
            shutil.rmtree(d, ignore_errors=True)
    passed = sum(1 for _, okk, _ in results if okk)
    print(f'\nE63 account center: {passed}/{len(results)} passed')
    if passed != len(results):
        sys.exit(1)


if __name__ == '__main__':
    main()
