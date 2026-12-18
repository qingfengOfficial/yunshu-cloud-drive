#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E73 企业安全验收：TOTP 双因素（启用/登录/恢复码/关闭）、管理员公告与横幅、权限与响应式。"""
import base64, hashlib, hmac, json, os, shutil, socket, struct, subprocess, sys, time, urllib.request, urllib.error, uuid
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; CHROMIUM = '/usr/local/bin/chromium'; SHOTS = ROOT / '.tasks' / 'e73-security'; results = []
def ok(c, m=''):
    if not c: raise AssertionError(m or 'assertion failed')
def eq(a, b, m=''):
    if a != b: raise AssertionError(f'{m}: got {a!r}, expected {b!r}')
def test(n, fn):
    try: fn(); results.append((n, True, '')); print('✓ ' + n)
    except Exception as e:
        results.append((n, False, str(e))); print('✗ ' + n + ' :: ' + str(e)); import traceback; traceback.print_exc(limit=5)
def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p
class Server:
    def __init__(self):
        self.token = 'e73-token-' + uuid.uuid4().hex; self.tmp = ROOT / ('.tmp-e73-' + str(os.getpid())); self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'; self.proc = None
    def start(self):
        self.port = free_port(); self.base = f'http://127.0.0.1:{self.port}'; self.tmp.mkdir(parents=True, exist_ok=True)
        cfg = {'port':self.port,'host':'127.0.0.1','accessMode':'account','dataDir':str(self.data),'token':self.token,'serveStatic':True,'injectToken':False,'quotaGB':0.6,'maxFileGB':0.1,'zipLimitGB':0.2,'downloadCacheGB':0.5,'versionMaxCount':2,'trashRetentionDays':30,'searchIndexMaxBytes':512*1024,'activityMaxEntries':160}
        self.cfg.write_text(json.dumps(cfg, ensure_ascii=False, indent=2)); env = dict(os.environ)
        env.update({'PORT':str(self.port),'HOST':'127.0.0.1','YUNSHU_CONFIG':str(self.cfg),'YUNSHU_TOKEN':self.token,'YUNSHU_ACCESS_MODE':'account','DATA_DIR':str(self.data),'YUNSHU_SESSION_HOURS':'2'})
        self.proc = subprocess.Popen(['node', 'server.js'], cwd=str(ROOT), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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
        shutil.rmtree(self.tmp, ignore_errors=True)
def api(srv, method, path, body=None, headers=None, tok=None, cookie=None):
    h = dict(headers or {})
    if tok: h['Authorization'] = 'Bearer ' + tok
    if cookie: h['Cookie'] = cookie; h['Origin'] = srv.base
    data = None
    if body is not None: data = json.dumps(body).encode(); h['Content-Type'] = 'application/json'
    req = urllib.request.Request(srv.base + path, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=12) as r:
            raw = r.read(); return r.status, (json.loads(raw) if raw else {}), dict(r.headers)
    except urllib.error.HTTPError as e:
        try: j = json.loads(e.read() or b'{}')
        except Exception: j = {}
        return e.code, j, dict(e.headers)
def login_cookie(srv, body):
    st, j, h = api(srv, 'POST', '/auth/login', body); eq(st, 200, f'login {st} {j}'); return h.get('Set-Cookie', '').split(';')[0]
def add_cookie(ctx, base, cookie):
    n, v = cookie.split('=', 1); ctx.add_cookies([{'name': n, 'value': v, 'url': base}])
def totp_code(secret):
    rem = 30 - (time.time() % 30)
    if rem < 2.2: time.sleep(rem + 0.25)
    key = base64.b32decode(secret.upper() + '=' * ((8 - len(secret) % 8) % 8))
    counter = int(time.time() // 30)
    h = hmac.new(key, struct.pack('>Q', counter), hashlib.sha1).digest(); off = h[-1] & 0x0f
    return str((struct.unpack('>I', h[off:off+4])[0] & 0x7fffffff) % 1000000).zfill(6)
def wrong_code(secret):
    c = totp_code(secret); return '000000' if c != '000000' else '111111'
def attach_errors(ctx, errors, external, label, base):
    def on_page(page):
        page.on('pageerror', lambda e: errors.append(f'{label}:pageerror:{e}'))
        page.on('console', lambda m: errors.append(f'{label}:console:{m.text}') if m.type == 'error' and 'Failed to load resource' not in m.text and '双因素' not in m.text and '密码' not in m.text and 'Failed to fetch' not in m.text else None)
        page.on('request', lambda r: external.append(f'{label}:{r.url}') if not (r.url.startswith(base) or r.url.startswith('data:') or r.url.startswith('blob:') or r.url.startswith('chrome-extension:') or r.url.startswith('chrome:')) else None)
    ctx.on('page', on_page)
def open_sec(page):
    page.locator('.topbar .avatar').click(); page.wait_for_selector('#pfPop.is-open', timeout=4000)
    page.wait_for_selector('#e73SecBtn', timeout=5000)
    page.locator('#e73SecBtn').click(); page.wait_for_selector('#e73Sec:not([hidden])', timeout=5000)
    page.wait_for_function("() => window.__E73.state().status && !window.__E73.state().loading", timeout=8000); page.wait_for_timeout(150)

def main():
    from playwright.sync_api import sync_playwright
    SHOTS.mkdir(parents=True, exist_ok=True); srv = Server(); srv.start(); errors, external = [], []; browser = None
    state = {}
    try:
        admin_cookie = login_cookie(srv, {'user':'admin','token':srv.token}); state['admin_cookie'] = admin_cookie
        st, j, _ = api(srv, 'POST', '/admin/users', {'email':'alice@example.com','password':'alice-pass-12345','role':'editor','quotaGB':0.5}, tok=srv.token); eq(st, 201, f'create alice {st} {j}')
        alice_cookie = login_cookie(srv, {'email':'alice@example.com','password':'alice-pass-12345'}); state['alice_cookie'] = alice_cookie
        final_ann_id = [None]

        def api_totp():
            st, j, _ = api(srv, 'GET', '/security/totp', cookie=alice_cookie); eq(st, 200, 'status'); ok(j.get('enabled') is False and j.get('recoveryRemaining') == 0, f'initial totp status {j}')
            st, j, _ = api(srv, 'POST', '/security/totp/setup', {}, cookie=alice_cookie); eq(st, 200, f'setup {st} {j}'); secret = j.get('secret', ''); ok(len(secret) == 32 and secret.isalnum(), f'secret shape {secret}'); ok(j.get('uri', '').startswith('otpauth://totp/') and secret in j['uri'] and 'issuer=Yunshu' in j['uri'], 'otpauth uri'); eq(j.get('digits'), 6, 'digits'); eq(j.get('period'), 30, 'period')
            st, j, _ = api(srv, 'POST', '/security/totp/enable', {'code':wrong_code(secret)}, cookie=alice_cookie); eq(st, 400, f'bad enable code status {st}'); eq(j.get('code'), 'TOTP_INVALID', 'bad enable code')
            st, j, _ = api(srv, 'POST', '/security/totp/enable', {'code':totp_code(secret)}, cookie=alice_cookie); eq(st, 200, f'enable {st} {j}'); codes = j.get('recoveryCodes', []); ok(len(codes) == 8 and len(set(codes)) == 8, f'8 unique recovery codes {codes}'); ok(all(len(c) == 9 and '-' in c for c in codes), 'code format'); state['alice_codes'] = codes
            st, j, _ = api(srv, 'GET', '/security/totp', cookie=alice_cookie); ok(j.get('enabled') is True and j.get('recoveryRemaining') == 8, f'status after enable {j}')
            st, j, _ = api(srv, 'POST', '/security/totp/setup', {}, cookie=alice_cookie); eq(st, 409, 'setup while enabled conflict')
            st, j, _ = api(srv, 'POST', '/auth/login', {'email':'alice@example.com','password':'alice-pass-12345'}); eq(st, 401, f'login without totp {st}'); eq(j.get('code'), 'TOTP_REQUIRED', 'TOTP_REQUIRED'); ok(j.get('totpRequired') is True and '双因素' in j.get('error', ''), 'totpRequired flag & message')
            st, j, _ = api(srv, 'POST', '/auth/login', {'email':'alice@example.com','password':'alice-pass-12345','totp':wrong_code(secret)}); eq(st, 401, 'login wrong totp'); eq(j.get('code'), 'TOTP_INVALID', 'TOTP_INVALID'); ok(j.get('totpRequired') is True, 'invalid flag')
            st, j, h = api(srv, 'POST', '/auth/login', {'email':'alice@example.com','password':'alice-pass-12345','totp':totp_code(secret)}); eq(st, 200, f'login with totp {st} {j}'); ok(h.get('Set-Cookie'), 'session cookie set')
            st, j, h = api(srv, 'POST', '/auth/login', {'email':'alice@example.com','password':'alice-pass-12345','totp':codes[0]}); eq(st, 200, f'login with recovery code {st} {j}'); ok(h.get('Set-Cookie'), 'recovery session cookie')
            st, j, _ = api(srv, 'GET', '/security/totp', cookie=alice_cookie); ok(j.get('recoveryRemaining') == 7, f'recovery consumed remaining {j}')
            st, j, _ = api(srv, 'POST', '/auth/login', {'email':'alice@example.com','password':'alice-pass-12345','totp':codes[0]}); eq(st, 401, 'reused recovery rejected'); eq(j.get('code'), 'TOTP_INVALID', 'reuse code')
            st, j, _ = api(srv, 'POST', '/security/totp/disable', {'password':'wrong-password-123','code':totp_code(secret)}, cookie=alice_cookie); eq(st, 403, f'disable wrong password {st}'); eq(j.get('code'), 'BAD_PASSWORD', 'BAD_PASSWORD')
            st, j, _ = api(srv, 'POST', '/security/totp/disable', {'password':'alice-pass-12345','code':wrong_code(secret)}, cookie=alice_cookie); eq(st, 400, f'disable wrong code {st}'); eq(j.get('code'), 'TOTP_INVALID', 'disable bad code')
            st, j, _ = api(srv, 'POST', '/security/totp/disable', {'password':'alice-pass-12345','code':codes[1]}, cookie=alice_cookie); eq(st, 200, f'disable with recovery {st} {j}'); ok(j.get('enabled') is False, 'disabled')
            st, j, _ = api(srv, 'GET', '/security/totp', cookie=alice_cookie); ok(j.get('enabled') is False and j.get('recoveryRemaining') == 0, f'status after disable {j}')
            st, j, _ = api(srv, 'POST', '/auth/login', {'email':'alice@example.com','password':'alice-pass-12345'}); eq(st, 200, f'login after disable {st} {j}')
            state['alice_secret'] = secret
        test('API TOTP：setup→错误码拒绝→启用返回 8 个恢复码→登录挑战/错误/正确码→恢复码一次性→关闭需密码与验证码', api_totp)

        def api_ann():
            st, j, _ = api(srv, 'GET', '/auth/announcements'); eq(st, 200, 'public list'); eq(j.get('announcements'), [], 'public initially empty'); ok(isinstance(j.get('now'), (int, float)), 'server now')
            st, j, _ = api(srv, 'GET', '/admin/announcements', cookie=alice_cookie); eq(st, 403, f'non-admin list 403 {st}')
            st, j, _ = api(srv, 'POST', '/admin/announcements', {'text':'越权公告','level':'info'}, cookie=alice_cookie); eq(st, 403, f'non-admin create 403 {st}')
            st, j, _ = api(srv, 'GET', '/admin/announcements', tok=srv.token); eq(st, 200, 'admin list'); eq(j.get('announcements'), [], 'admin list empty')
            st, j, _ = api(srv, 'POST', '/admin/announcements', {'text':'   ','level':'info'}, tok=srv.token); eq(st, 400, 'blank text 400')
            st, j, _ = api(srv, 'POST', '/admin/announcements', {'text':'过期公告','level':'warn','expiresAt':'2020-01-01T00:00:00Z'}, tok=srv.token); eq(st, 400, 'past expiry 400')
            st, j, _ = api(srv, 'POST', '/admin/announcements', {'text':'系统维护通知：周六 23:00 例行维护','level':'warn'}, tok=srv.token); eq(st, 201, f'create ann1 {st} {j}'); a1 = j['announcement']; ok(a1.get('id') and a1.get('level') == 'warn' and a1.get('createdBy') == 'admin', f'ann1 shape {a1}'); eq(a1.get('expiresAt'), None, 'no expiry')
            st, j, _ = api(srv, 'POST', '/admin/announcements', {'text':'请所有成员尽快启用双因素认证','level':'critical','expiresAt':time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(time.time()+86400))}, tok=srv.token); eq(st, 201, 'create ann2'); a2 = j['announcement']; ok(a2.get('expiresAt') and a2.get('level') == 'critical', 'ann2 expiry/level')
            st, j, _ = api(srv, 'GET', '/auth/announcements'); eq(st, 200, 'public two'); eq(len(j['announcements']), 2, 'public count 2'); ok(j['announcements'][0]['id'] == a2['id'], 'newest first'); ok(all(set(x.keys()) == {'id','text','level','created','expiresAt'} for x in j['announcements']), 'public fields only')
            st, j, _ = api(srv, 'GET', '/admin/announcements', tok=srv.token); eq(len(j['announcements']), 2, 'admin list 2')
            st, j, _ = api(srv, 'DELETE', '/admin/announcements/' + a1['id'], tok=srv.token); eq(st, 200, f'delete ann1 {st}'); ok(j.get('ok') is True, 'delete ok')
            st, j, _ = api(srv, 'DELETE', '/admin/announcements/' + a1['id'], tok=srv.token); eq(st, 404, 'delete missing 404')
            st, j, _ = api(srv, 'GET', '/auth/announcements'); eq([x['id'] for x in j['announcements']], [a2['id']], 'public only ann2')
            st, j, _ = api(srv, 'DELETE', '/admin/announcements/' + a2['id'], tok=srv.token); eq(st, 200, 'delete ann2')
            st, j, _ = api(srv, 'GET', '/auth/announcements'); eq(j['announcements'], [], 'public empty after cleanup')
        test('API 公告：公开读取、管理员 CRUD、校验（空/过期）、非管理员 403 与排序', api_ann)

        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])
            ctx = browser.new_context(viewport={'width':1440,'height':900}); add_cookie(ctx, srv.base, admin_cookie); attach_errors(ctx, errors, external, 'desktop', srv.base)
            page = ctx.new_page(); page.goto(srv.base + '/', wait_until='domcontentloaded')
            page.wait_for_function("() => window.YUNSHU_ME && window.YUNSHU_ME.role==='admin' && window.__E73", timeout=15000); page.wait_for_timeout(700)
            state['page'] = page; state['ctx'] = ctx

            def ui_setup():
                ok(page.locator('#e73SecBtn').count() == 1, 'entry button injected into personal center')
                open_sec(page)
                eq(page.locator('#e73Title').inner_text(), '账号安全', 'modal title'); eq(page.locator('#e73TotpStatus').inner_text(), '未启用', 'initial badge'); eq(page.locator('#e73AnnBox').count(), 1, 'admin sees ann box')
                ok(page.locator('[data-e73act="start-setup"]').count() == 1, 'start setup button')
                page.locator('[data-e73act="start-setup"]').click(); page.wait_for_selector('#e73Secret', timeout=6000); page.wait_for_timeout(200)
                secret = page.locator('#e73Secret').inner_text().strip(); ok(len(secret) == 32, f'ui secret {secret}'); uri = page.locator('#e73Uri').inner_text().strip(); ok(uri.startswith('otpauth://totp/') and secret in uri, 'ui uri')
                state['admin_secret'] = secret
                page.screenshot(path=str(SHOTS / 'desktop-security-setup.png'))
                page.locator('#e73EnableCode').fill(wrong_code(secret)); page.locator('#e73EnableBtn').click(); page.wait_for_function("() => window.__E73.state().error && !window.__E73.state().busy", timeout=6000); page.wait_for_timeout(150)
                ok('验证码不正确' in page.locator('#e73Body').inner_text(), 'wrong code error shown'); ok(page.locator('#e73Secret').count() == 1, 'setup stays open after bad code')
                page.locator('#e73EnableCode').fill(totp_code(secret)); page.locator('#e73EnableBtn').click(); page.wait_for_selector('#e73RecoveryCodes', timeout=8000); page.wait_for_timeout(200)
                eq(page.locator('#e73RecoveryCodes code').count(), 8, '8 recovery codes rendered'); codes = [x.inner_text().strip() for x in page.locator('#e73RecoveryCodes code').all()]; ok(len(set(codes)) == 8 and all(len(c) == 9 for c in codes), 'recovery code cells'); state['admin_codes'] = codes
                ok('请立即保存恢复码' in page.locator('#e73Recovery').inner_text(), 'recovery warning'); ok('只显示一次' in page.locator('#e73Recovery').inner_text(), 'recovery one-time note')
                page.screenshot(path=str(SHOTS / 'desktop-security-recovery.png'))
                page.locator('[data-e73act="saved-codes"]').click(); page.wait_for_function("() => !window.__E73.state().recovery && window.__E73.state().status.enabled===true", timeout=5000); page.wait_for_timeout(150)
                eq(page.locator('#e73TotpStatus').inner_text(), '已启用', 'badge enabled'); ok(page.locator('#e73DisableForm').count() == 1 and page.locator('#e73Pass').count() == 1, 'disable form shown'); ok('剩余恢复码：8' in page.locator('#e73TotpBox').inner_text(), 'remaining 8 shown')
                page.screenshot(path=str(SHOTS / 'desktop-security-enabled.png'))
            test('UI 开启双因素：账号安全模态→生成密钥/otpauth→错误码提示→验证码启用→一次性展示 8 个恢复码→我已保存', ui_setup)

            def ui_ann():
                # 空内容校验（仅空格绕过原生 required）
                page.locator('#e73AnnText').fill('   '); page.locator('#e73AnnBtn').click(); page.wait_for_selector('#e73AnnBox .e73-err', timeout=5000); page.wait_for_timeout(150)
                ok('请填写公告内容' in page.locator('#e73AnnBox .e73-err').inner_text(), 'empty ann validation')
                # 过期校验
                page.locator('#e73AnnText').fill('测试过期时间'); page.locator('#e73AnnExpire').fill('2020-01-01T10:00'); page.locator('#e73AnnBtn').click(); page.wait_for_timeout(200)
                ok('到期时间必须晚于当前时间' in page.locator('#e73AnnBox').inner_text(), 'past expiry validation')
                # 正常发布
                page.locator('#e73AnnExpire').fill(''); page.locator('#e73AnnText').fill('系统将于周六 23:00 进行例行维护'); page.locator('#e73AnnLevel').select_option('warn'); page.locator('#e73AnnBtn').click()
                page.wait_for_function("() => window.__E73.state().lastAction==='announce' && !window.__E73.state().busy && document.querySelectorAll('.e73-annrow').length===1", timeout=8000); page.wait_for_timeout(250)
                row = page.locator('.e73-annrow').first; ok('系统将于周六 23:00 进行例行维护' in row.inner_text() and '提醒' in row.inner_text(), f'ann row {row.inner_text()}')
                eq(row.locator('.e73-lvl').get_attribute('data-l'), 'warn', 'ann level badge')
                ok(page.locator('#e73AnnBar.is-inapp').count() == 1, 'in-app announcement bar inserted'); ok('系统将于周六 23:00 进行例行维护' in page.locator('#e73AnnBar').inner_text(), 'banner text')
                ok(page.locator('.app .main > #e73AnnBar').count() == 1, 'in-app bar is first in main')
                state['ann_text'] = '系统将于周六 23:00 进行例行维护'
                page.screenshot(path=str(SHOTS / 'desktop-security-announcement.png'))
                # 删除（确认对话框）
                page.once('dialog', lambda d: d.accept())
                page.locator('.e73-annrow [data-e73act="del-ann"]').first.click()
                page.wait_for_function("() => window.__E73.state().lastAction==='announce-del' && window.__E73.state().annCount===0 && document.querySelectorAll('.e73-annrow').length===0", timeout=8000); page.wait_for_timeout(250)
                ok(page.locator('#e73AnnBar').count() == 0, 'banner removed after delete'); ok('公告已删除' in page.locator('#e73AnnBox').inner_text(), 'deleted msg')
                # 再发布一条留在服务端供登录页横幅与后续测试（API 发布）
                st, j, _ = api(srv, 'POST', '/admin/announcements', {'text':'请所有成员尽快启用双因素认证','level':'critical'}, tok=srv.token); eq(st, 201, 'final ann create'); final_ann_id[0] = j['announcement']['id']; state['final_ann_id'] = final_ann_id[0]
                page.evaluate("() => window.__E73.loadBanner()"); page.wait_for_function("() => window.__E73.banner().present && window.__E73.banner().cls.includes('is-inapp')", timeout=5000); page.wait_for_timeout(150)
                ok('请所有成员尽快启用双因素认证' in page.locator('#e73AnnBar').inner_text(), 'updated banner text')
            test('UI 管理员公告：空内容/过期校验、发布、列表级别与主页顶部横幅、确认删除后横幅消失', ui_ann)

            def non_admin():
                actx = browser.new_context(viewport={'width':1280,'height':800}); add_cookie(actx, srv.base, alice_cookie); attach_errors(actx, errors, external, 'alice', srv.base)
                ap = actx.new_page(); ap.goto(srv.base + '/', wait_until='domcontentloaded'); ap.wait_for_function("() => window.YUNSHU_ME && window.__E73", timeout=15000); ap.wait_for_timeout(600)
                open_sec(ap); eq(ap.locator('#e73AnnBox').count(), 0, 'non-admin has no ann admin box'); eq(ap.locator('#e73TotpStatus').inner_text(), '未启用', 'alice totp disabled after API cleanup'); ok(ap.locator('[data-e73act="start-setup"]').count() == 1, 'alice can still set up TOTP')
                ok(ap.evaluate("() => !document.querySelector('#e73AnnForm')"), 'no ann form for non-admin')
                ap.locator('#e73Close').click(); ap.wait_for_timeout(150); ok(ap.locator('#e73Sec').get_attribute('hidden') is not None, 'close works')
                actx.close()
            test('非管理员：可打开账号安全设置 TOTP，但看不到管理员公告区', non_admin)

            def english():
                if page.locator('#e73Sec:not([hidden])').count(): page.locator('#e73Close').click(); page.wait_for_timeout(150)
                page.locator('#langBtn').click(); page.wait_for_timeout(450)
                ok('2FA & notices' in page.locator('#e73SecBtn').inner_text(), 'entry label EN')
                open_sec(page); eq(page.locator('#e73Title').inner_text(), 'Account security', 'title EN'); ok('Two-factor auth' in page.locator('#e73Eyebrow').inner_text(), 'eyebrow EN'); eq(page.locator('#e73TotpStatus').inner_text(), 'Enabled', 'badge EN'); ok('Admin announcements' in page.locator('#e73AnnBox').inner_text(), 'ann title EN'); eq(page.locator('#e73AnnBtn').inner_text(), 'Publish notice', 'publish EN'); eq(page.locator('#e73AnnLevel option').nth(1).inner_text(), 'Warning', 'level EN'); ok('E73 · Security & notices' in page.locator('#e73Foot').inner_text(), 'foot EN'); ok('请所有成员尽快启用双因素认证' in page.locator('#e73AnnBar').inner_text(), 'banner remains')
                page.screenshot(path=str(SHOTS / 'desktop-security-en.png'))
                page.locator('#e73Close').click(); page.wait_for_timeout(150); page.locator('#langBtn').click(); page.wait_for_timeout(400)
                ok('双因素与公告' in page.locator('#e73SecBtn').inner_text(), 'entry label restored zh')
            test('英文：个人中心入口、模态标题/徽标/公告区/级别与页脚同步英文', english)
            ctx.close()

            def login_page_banner_and_totp():
                bctx = browser.new_context(viewport={'width':1440,'height':900}); attach_errors(bctx, errors, external, 'login', srv.base)
                bp = bctx.new_page(); bp.goto(srv.base + '/', wait_until='domcontentloaded')
                bp.wait_for_function("() => window.__E73 && document.getElementById('e17Gate')", timeout=15000)
                bp.wait_for_selector('#e73AnnBar.is-floating', timeout=8000); bp.wait_for_timeout(300)
                ok('请所有成员尽快启用双因素认证' in bp.locator('#e73AnnBar').inner_text(), 'login banner text')
                pos = bp.locator('#e73AnnBar').evaluate("el => { const c=getComputedStyle(el), r=el.getBoundingClientRect(); return {pos:c.position, z:c.zIndex, top:r.top, w:r.width, vw:innerWidth}; }")
                eq(pos['pos'], 'fixed', 'floating fixed'); ok(pos['top'] >= 0 and pos['top'] < 60 and pos['w'] <= 600 and pos['w'] <= pos['vw'] - 20, f'floating geometry {pos}')
                ok(bp.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"), 'login no overflow')
                bp.screenshot(path=str(SHOTS / 'login-announcement.png'))
                bp.locator('#e73AnnBar .e73-annx').first.click(); bp.wait_for_timeout(250)
                ok(bp.locator('#e73AnnBar').count() == 0, 'dismiss hides banner'); ok(final_ann_id[0] in bp.evaluate("() => sessionStorage.getItem('yunshu.e73.ann.dismissed') || ''"), 'dismissal persisted in sessionStorage')
                # 登录：先触发 TOTP_REQUIRED
                bp.locator('#e17Email').fill('admin'); bp.locator('#e17Pass').fill(srv.token); bp.locator('.e17-go').click()
                bp.wait_for_function("() => !document.getElementById('e73TotpWrap').hidden && !document.getElementById('e17Err').hidden", timeout=8000); bp.wait_for_timeout(150)
                ok('需要输入双因素验证码' in bp.locator('#e17Err').inner_text(), f'TOTP_REQUIRED ui msg {bp.locator("#e17Err").inner_text()}'); ok(bp.locator('#e73Totp').is_visible(), 'totp input visible'); ok(bp.evaluate("() => document.activeElement && document.activeElement.id==='e73Totp'"), 'totp input focused')
                bp.screenshot(path=str(SHOTS / 'login-totp.png'))
                # 错误验证码
                bp.locator('#e73Totp').fill(wrong_code(state['admin_secret'])); bp.locator('.e17-go').click()
                bp.wait_for_function("() => document.getElementById('e17Err').textContent.includes('双因素验证码不正确') && document.getElementById('e73Totp').value===''", timeout=8000); bp.wait_for_timeout(150)
                ok(bp.locator('#e73Totp').is_visible(), 'totp input stays visible after invalid')
                # 正确验证码 → 登录并刷新
                bp.locator('#e73Totp').fill(totp_code(state['admin_secret']))
                with bp.expect_navigation(timeout=15000): bp.locator('.e17-go').click()
                bp.wait_for_function("() => window.__E73 && window.YUNSHU_ME && window.YUNSHU_ME.role==='admin'", timeout=15000); bp.wait_for_timeout(700)
                ok(bp.locator('#e17Gate').count() == 0 or not bp.locator('#e17Gate').is_visible(), 'gate gone after login')
                state['bp'] = bp; state['bctx'] = bctx
                # 登录后已 dismissed 的公告不再显示
                eq(bp.evaluate("() => window.__E73.banner().present"), False, 'dismissed notice stays hidden after login')
            test('登录页公告与 TOTP 登录：浮动横幅、关闭并记忆、TOTP 字段按需显示、错误码清空、正确码登录', login_page_banner_and_totp)

            def ui_disable():
                bp = state['bp']
                open_sec(bp)
                eq(bp.locator('#e73TotpStatus').inner_text(), '已启用', 'enabled after login'); ok('剩余恢复码：8' in bp.locator('#e73TotpBox').inner_text(), 'remaining 8')
                bp.locator('#e73Pass').fill('wrong-password-123'); bp.locator('#e73DisableCode').fill(totp_code(state['admin_secret'])); bp.locator('#e73DisableBtn').click()
                bp.wait_for_function("() => window.__E73.state().error && !window.__E73.state().busy", timeout=6000); bp.wait_for_timeout(150)
                ok('当前密码不正确' in bp.locator('#e73Body').inner_text(), 'wrong password err'); eq(bp.evaluate("() => window.__E73.state().status.enabled"), True, 'still enabled after wrong pass')
                bp.locator('#e73Pass').fill(srv.token); bp.locator('#e73DisableCode').fill(state['admin_codes'][0]); bp.locator('#e73DisableBtn').click()
                bp.wait_for_function("() => window.__E73.state().status && window.__E73.state().status.enabled===false && window.__E73.state().lastAction==='disable'", timeout=8000); bp.wait_for_timeout(200)
                eq(bp.locator('#e73TotpStatus').inner_text(), '未启用', 'badge disabled'); ok('双因素认证已关闭' in bp.locator('#e73TotpBox').inner_text(), 'disabled msg'); ok(bp.locator('#e73DisableForm').count() == 0 and bp.locator('[data-e73act="start-setup"]').count() == 1, 'back to setup state')
                eq(bp.evaluate("() => fetch('/security/totp',{credentials:'same-origin'}).then(r=>r.json()).then(j=>j.enabled)"), False, 'server reports disabled')
                bp.locator('#e73Close').click(); bp.wait_for_timeout(150); state['bctx'].close()
            test('UI 关闭双因素：错误密码提示并保持开启，用恢复码成功关闭后状态归零', ui_disable)

            def mobile():
                mctx = browser.new_context(viewport={'width':390,'height':844}, is_mobile=True, has_touch=True); add_cookie(mctx, srv.base, admin_cookie); attach_errors(mctx, errors, external, 'mobile', srv.base)
                mp = mctx.new_page(); mp.goto(srv.base + '/', wait_until='domcontentloaded'); mp.wait_for_function("() => window.__E73 && window.YUNSHU_ME", timeout=15000); mp.wait_for_timeout(700)
                ok(mp.locator('#e73AnnBar.is-inapp').count() == 1, 'mobile in-app banner'); ok(mp.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"), 'mobile app no overflow')
                mp.locator('.topbar .avatar').tap(); mp.wait_for_selector('#pfPop.is-open', timeout=4000); mp.wait_for_selector('#e73SecBtn', timeout=5000); mp.locator('#e73SecBtn').tap(); mp.wait_for_selector('#e73Sec:not([hidden])', timeout=5000)
                mp.wait_for_function("() => window.__E73.state().status && !window.__E73.state().loading && window.__E73.state().annCount>=1", timeout=8000); mp.wait_for_timeout(300)
                ok(mp.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"), 'mobile modal no overflow')
                bb = mp.locator('.e73-card').bounding_box(); ok(bb and bb['width'] <= 391 and bb['x'] >= -1 and bb['y'] >= 0, f'mobile sheet fits {bb}')
                ok(mp.locator('#e73AnnText').bounding_box()['width'] > 300, 'textarea full width'); ok(mp.locator('#e73AnnBtn').bounding_box()['x'] + mp.locator('#e73AnnBtn').bounding_box()['width'] <= 391, 'publish btn fits')
                mp.screenshot(path=str(SHOTS / 'mobile-security.png'))
                mp.locator('#e73Close').tap(); mp.wait_for_timeout(150); eq(mp.locator('#e73Sec').get_attribute('hidden') is not None, True, 'mobile close')
                mctx.close()
            test('手机 390×844：应用内公告条与账号安全底部表单不溢出、可关闭', mobile)

            def reduced():
                rctx = browser.new_context(viewport={'width':1280,'height':800}, reduced_motion='reduce'); add_cookie(rctx, srv.base, admin_cookie); attach_errors(rctx, errors, external, 'reduced', srv.base)
                rp = rctx.new_page(); rp.goto(srv.base + '/', wait_until='domcontentloaded'); rp.wait_for_function("() => window.__E73 && window.YUNSHU_ME", timeout=15000); rp.wait_for_timeout(500)
                open_sec(rp); eq(rp.locator('.e73-card').evaluate("el => getComputedStyle(el).animationName"), 'none', 'reduced disables dialog animation')
                rctx.close()
            test('减弱动效：prefers-reduced-motion 下账号安全模态禁用入场动画', reduced)

            # 清理最终公告
            if final_ann_id[0]:
                st, j, _ = api(srv, 'DELETE', '/admin/announcements/' + final_ann_id[0], tok=srv.token); eq(st, 200, 'cleanup final ann')
            st, j, _ = api(srv, 'GET', '/auth/announcements'); eq(j['announcements'], [], 'public empty at end')
        ok(not errors, f'page errors: {errors[:5]}'); ok(not external, f'external requests: {external[:5]}')
    finally:
        try:
            if browser: browser.close()
        except Exception: pass
        srv.stop()
    passed = sum(1 for _, okk, _ in results if okk); print(f'\nE73 {passed}/{len(results)} passed')
    sys.exit(0 if passed == len(results) else 1)
if __name__ == '__main__': main()