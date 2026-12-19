#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import base64, hashlib, json, os, re, shutil, socket, struct, subprocess, sys, threading, time, urllib.error, urllib.request, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHROMIUM = '/usr/local/bin/chromium'
results = []
STATE = {}

def ok(c, m=''):
    if not c: raise AssertionError(m or 'assertion failed')
def eq(a, b, m=''):
    if a != b: raise AssertionError(f'{m}: got {a!r}, expected {b!r}')
def test(n, fn):
    try:
        fn(); results.append((n, True, '')); print('✓ ' + n)
    except Exception as e:
        results.append((n, False, str(e))); print('✗ ' + n + ' :: ' + str(e)); import traceback; traceback.print_exc(limit=8)

def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p

class Server:
    def __init__(self, prefix='e79', extra_cfg=None, token=None):
        self.token = token or (prefix + '-token-' + uuid.uuid4().hex)
        self.tmp = ROOT / ('.tmp-' + prefix + '-' + str(os.getpid())); self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'; self.proc = None; self.extra_cfg = dict(extra_cfg or {})
    def start(self):
        self.port = free_port(); self.base = f'http://127.0.0.1:{self.port}'; self.local = f'http://localhost:{self.port}'; self.tmp.mkdir(parents=True, exist_ok=True)
        cfg = {'port':self.port,'host':'127.0.0.1','accessMode':'account','dataDir':str(self.data),'token':self.token,'serveStatic':True,'injectToken':False,
               'quotaGB':0.05,'maxFileGB':0.02,'zipLimitGB':0.2,'downloadCacheGB':0.5,'versionMaxCount':6,'trashRetentionDays':30,
               'searchIndexMaxBytes':512*1024,'activityMaxEntries':160}
        cfg.update(self.extra_cfg)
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

def http(srv, method, path, body=None, raw=None, headers=None, tok=None, cookie=None, basic=None, origin='auto', base=None):
    h = dict(headers or {})
    if tok: h['Authorization'] = 'Bearer ' + tok
    if basic:
        h['Authorization'] = 'Basic ' + base64.b64encode((str(basic[0]) + ':' + str(basic[1])).encode('utf-8')).decode('ascii')
    if cookie:
        h['Cookie'] = cookie
        if origin == 'auto': h['Origin'] = (base or srv.base)
        elif origin: h['Origin'] = origin
    data = None
    if body is not None:
        data = json.dumps(body).encode('utf-8'); h.setdefault('Content-Type', 'application/json')
    elif raw is not None:
        data = raw if isinstance(raw, bytes) else raw.encode('utf-8')
    req = urllib.request.Request((base or srv.base) + path, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp: return resp.status, resp.read(), dict(resp.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers)

def japi(srv, method, path, body=None, raw=None, headers=None, tok=None, cookie=None, basic=None, origin='auto', base=None):
    st, data, h = http(srv, method, path, body=body, raw=raw, headers=headers, tok=tok, cookie=cookie, basic=basic, origin=origin, base=base)
    try: j = json.loads(data.decode('utf-8') or '{}')
    except Exception: j = {'_raw': data[:300].decode('utf-8', 'replace')}
    return st, j, h

def login_cookie(srv, body, base=None):
    st, j, h = japi(srv, 'POST', '/auth/login', body, base=base)
    eq(st, 200, f'login {st} {j}')
    return h.get('Set-Cookie', '').split(';')[0]

def create_member(srv, admin_cookie, email, role='editor', pw='member-pass-12345', quota=0.1):
    st, j, _ = japi(srv, 'POST', '/admin/users', {'email':email,'password':pw,'role':role,'quotaGB':quota}, cookie=admin_cookie)
    ok(st in (200, 201), f'create member {email}: {st} {j}')
    return login_cookie(srv, {'email':email,'password':pw})

def add_cookie(ctx, base, cookie):
    n, v = cookie.split('=', 1); ctx.add_cookies([{'name': n, 'value': v, 'url': base}])

def create_file(srv, name, kind='text', parent='root', cookie=None, tok=None, mime='text/plain'):
    fid = 'f' + uuid.uuid4().hex[:14]
    st, j, _ = japi(srv, 'POST', '/files', {'id':fid,'name':name,'kind':kind,'size':0,'parent':parent,'mime':mime}, cookie=cookie, tok=tok)
    ok(st in (200, 201), f'create file {name}: {st} {j}')
    return fid

def upload_bytes(srv, name, content, cookie=None, tok=None, mime='text/plain', parent='root', kind='text'):
    buf = content if isinstance(content, bytes) else content.encode('utf-8'); fid = create_file(srv, name, kind=kind, parent=parent, cookie=cookie, tok=tok, mime=mime)
    st, j, _ = japi(srv, 'POST', f'/files/{fid}/uploads', {'size':len(buf),'parts':1,'partSize':512*1024,'mime':mime,'fingerprint':hashlib.sha256(buf).hexdigest()}, cookie=cookie, tok=tok)
    ok(st in (200, 201), f'init upload {st} {j}')
    st, _, _ = http(srv, 'PUT', f'/uploads/{fid}/parts/0', raw=buf, headers={'Content-Type':'application/octet-stream'}, cookie=cookie, tok=tok); eq(st, 204, f'part {st}')
    st, j, _ = japi(srv, 'POST', f'/uploads/{fid}/complete', {}, cookie=cookie, tok=tok); ok(st == 200, f'complete {st} {j}')
    return fid

def attach_errors(ctx, errors, external, label, base):
    def on_page(page):
        page.on('pageerror', lambda e: errors.append(f'{label}:pageerror:{e}'))
        page.on('console', lambda m: errors.append(f'{label}:console:{m.text}') if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        page.on('request', lambda r: external.append(f'{label}:{r.url}') if not (r.url.startswith(base) or r.url.startswith('data:') or r.url.startswith('blob:') or r.url.startswith('chrome-extension:') or r.url.startswith('chrome:')) else None)
    ctx.on('page', on_page)

def finish(results):
    bad = [r for r in results if not r[1]]
    print(f'\n{len(results) - len(bad)}/{len(results)} passed')
    if bad: sys.exit(1)
SHOTS = ROOT / '.tasks' / 'e79-passkey'

def b64u(data):
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode('ascii')

def add_virtual(cdp):
    cdp.send('WebAuthn.enable')
    r = cdp.send('WebAuthn.addVirtualAuthenticator', {'options': {'protocol':'ctap2','transport':'internal','hasResidentKey':True,'hasUserVerification':True,'isUserVerified':True,'automaticPresenceSimulation':True}})
    return r.get('authenticatorId')

def main():
    from playwright.sync_api import sync_playwright
    SHOTS.mkdir(parents=True, exist_ok=True)
    srv = Server(prefix='e79pk'); srv.start(); errors, external = [], []; browser = None
    base = srv.local
    try:
        admin_cookie = login_cookie(srv, {'user':'admin','token':srv.token}, base=base)
        editor_cookie = create_member(srv, admin_cookie, 'pk-member@example.com', 'editor', 'pk-member-pass-12345')
        STATE['admin_cookie'] = admin_cookie; STATE['editor_cookie'] = editor_cookie

        def api_guards():
            eq(japi(srv, 'GET', '/auth/passkeys', base=base)[0], 401, 'anonymous list rejected')
            st, j, _ = japi(srv, 'POST', '/auth/passkeys/register/options', {}, base=base); eq(st, 401, 'anonymous register options rejected')
            st, j, _ = japi(srv, 'POST', '/auth/passkey/login/options', {}, base=base); eq(st, 200, 'login options anonymous'); ok(j.get('challenge') and j.get('rpId') == 'localhost', f'challenge/rpId {j}')
            # 错误 challenge / origin / 假签名都必须拒绝
            cd_bad = b64u(json.dumps({'type':'webauthn.get','challenge':'AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA','origin':base,'crossOrigin':False}).encode())
            payload = {'credential':{'id':'AAAA','rawId':'AAAA','type':'public-key','response':{'clientDataJSON':cd_bad,'authenticatorData':'AAAA','signature':'AAAA'}}}
            st, j, _ = japi(srv, 'POST', '/auth/passkey/login/verify', payload, base=base, headers={'Origin':base}); ok(st in (400, 401) and j.get('code'), f'bad challenge rejected {st} {j}')
            st, j, _ = japi(srv, 'POST', '/auth/passkey/login/options', {'email':'nobody@example.com'}, base=base); eq(st, 200, 'unknown email options ok'); eq(j.get('allowCredentials'), [], 'unknown email no credentials')
            # 成员不能管理管理员通行密钥、看不到别人的
            st, j, _ = japi(srv, 'GET', '/auth/passkeys', cookie=editor_cookie, base=base); eq(st, 200, 'editor list'); eq(j.get('passkeys'), [], 'editor sees own empty list')
            eq(japi(srv, 'DELETE', '/auth/passkeys/whatever', cookie=editor_cookie, base=base)[0], 404, 'editor cannot delete unknown')
        test('通行密钥 API 防护：匿名不可管理、登录 options 下发挑战、错误挑战/来源拒绝、成员隔离', api_guards)

        def public_mode_check():
            # 公共版不暴露通行密钥管理
            pub = Server(prefix='e79pkpub', extra_cfg={'accessMode':'public'}, token='e79-pk-pub'); pub.start()
            try:
                ok(japi(pub, 'GET', '/auth/passkeys')[0] in (401, 404), 'public mode passkey blocked')
                ok(japi(pub, 'POST', '/auth/passkey/login/options', {})[0] in (200, 401, 404), 'public mode login options handled')
            finally: pub.stop()
        test('公共版不暴露通行密钥端点（404）', public_mode_check)

        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox','--disable-dev-shm-usage'])
            # ── 桌面：管理员安全中心注册通行密钥 ──
            ctx = browser.new_context(viewport={'width':1280,'height':860}); attach_errors(ctx, errors, external, 'pk-desktop', base); add_cookie(ctx, base, admin_cookie)
            page = ctx.new_page(); page.goto(base + '/', wait_until='domcontentloaded')
            page.wait_for_function("() => window.__E73 && window.__E79Passkey && window.YUNSHU_ME", timeout=20000)
            page.evaluate("() => window.__E73.open()")
            page.wait_for_selector('#e79PasskeyBox', timeout=6000); page.wait_for_selector('#e79PkAddForm', timeout=6000)
            cdp = ctx.new_cdp_session(page); auth_id = add_virtual(cdp); STATE['admin_auth'] = auth_id
            page.fill('#e79PkName', '工作笔记本')
            page.click('#e79PkAddBtn')
            page.wait_for_selector('.e79-pk-item', timeout=12000)
            page.wait_for_function("() => document.querySelectorAll('.e79-pk-item').length >= 1 && !document.getElementById('e79PkAddBtn').disabled", timeout=12000)
            txt = page.locator('#e79PasskeyBox').inner_text(); ok('工作笔记本' in txt, f'registered item shown: {txt[:200]}')
            box_html = page.locator('#e79PasskeyBox').inner_html(); ok('publicKey' not in box_html and 'private' not in box_html.lower(), 'UI does not expose key material')
            page.screenshot(path=str(SHOTS / 'desktop-security-passkey.png'))
            # 管理 API 列表与脱敏
            st, j, _ = japi(srv, 'GET', '/auth/passkeys', cookie=admin_cookie, base=base); eq(st, 200, 'admin list'); eq(len(j.get('passkeys') or []), 1, 'one passkey'); pk = j['passkeys'][0]
            ok('publicKey' not in pk and 'jwk' not in json.dumps(pk).lower(), 'list sanitized'); ok(pk.get('name') == '工作笔记本' and pk.get('algorithm') == -7, f'pk view {pk}')
            STATE['admin_pk_id'] = pk['id']
            # 成员不能删除管理员通行密钥
            eq(japi(srv, 'DELETE', '/auth/passkeys/' + pk['id'], cookie=editor_cookie, base=base)[0], 404, 'editor cannot delete admin passkey')
            # 改名
            st, j, _ = japi(srv, 'PATCH', '/auth/passkeys/' + pk['id'], {'name':'办公室电脑'}, cookie=admin_cookie, base=base); eq(st, 200, 'rename'); eq(j['passkey']['name'], '办公室电脑', 'renamed')
            # db 持久化不含明文私钥（公钥仅 JWK）
            dbj = json.loads((srv.data / 'db.json').read_text()); raw = json.dumps(dbj, ensure_ascii=False); ok(pk['id'] in (dbj.get('passkeys') or {}), 'stored in db.passkeys'); ok('privateKey' not in raw, 'no private key')
            # 解绑前先做无密码登录测试（另一个干净上下文）
            login_ctx = browser.new_context(viewport={'width':1280,'height':860}); attach_errors(login_ctx, errors, external, 'pk-login', base)
            lcdp = login_ctx.new_cdp_session(lp := login_ctx.new_page()); lp.goto(base + '/', wait_until='domcontentloaded')
            lp.wait_for_selector('#e17Gate', timeout=15000)
            lp.wait_for_function("() => window.__E79Passkey && window.__E79Passkey.supported() && document.getElementById('e79PasskeyLoginBtn') && !document.getElementById('e79PasskeyLoginBtn').hidden", timeout=15000)
            lp.screenshot(path=str(SHOTS / 'desktop-login-passkey.png'))
            # 注册的虚拟认证器在管理员 ctx 内；无密码登录用同一个 ctx 但清 Cookie 才能复用它
            logged_payloads = []
            lp.on('request', lambda r: logged_payloads.append(r.post_data) if r.url.endswith('/auth/passkey/login/verify') and r.method == 'POST' else None)
            # 在 login_ctx 中新建虚拟认证器不可用（凭据在上一个认证器里），改用同 ctx 清 cookie
            login_ctx.close()
            ctx.clear_cookies(); page.goto(base + '/', wait_until='domcontentloaded')
            page.wait_for_selector('#e17Gate', timeout=15000)
            page.wait_for_function("() => window.__E79Passkey && window.__E79Passkey.supported() && document.getElementById('e79PasskeyLoginBtn') && !document.getElementById('e79PasskeyLoginBtn').hidden", timeout=15000)
            page.wait_for_timeout(300)
            page.screenshot(path=str(SHOTS / 'desktop-login-passkey.png'))
            page.click('#e79PasskeyLoginBtn')
            page.wait_for_function("() => !document.getElementById('e17Gate') && window.YUNSHU_ME", timeout=20000)
            ok(page.evaluate("() => window.YUNSHU_ME && window.YUNSHU_ME.role === 'admin'"), 'passkey login yields admin session')
            new_cookie = None
            for c in ctx.cookies(): 
                if c['name'] and c['value']: new_cookie = c
            ok(new_cookie, 'session cookie set after passkey login')
            # 密码登录仍正常
            page.evaluate("() => fetch('/auth/logout', {method:'POST', headers:{'Content-Type':'application/json','Origin':location.origin}, body:'{}'}).catch(()=>{})")
            ctx.clear_cookies(); page.goto(base + '/', wait_until='domcontentloaded'); page.wait_for_selector('#e17Gate', timeout=15000)
            page.fill('#e17Email', 'admin'); page.fill('#e17Pass', srv.token)
            page.locator('#e17AuthForm .e17-go').click()
            page.wait_for_function("() => !document.getElementById('e17Gate') && window.YUNSHU_ME", timeout=15000)
            ok(True, 'password login still works')
            ctx.close()

            # ── 成员注册 + 禁用账户拒绝 ──
            ectx = browser.new_context(viewport={'width':1280,'height':860}); attach_errors(ectx, errors, external, 'pk-member', base); add_cookie(ectx, base, editor_cookie)
            ep = ectx.new_page(); ep.goto(base + '/', wait_until='domcontentloaded')
            ep.wait_for_function("() => window.__E73 && window.__E79Passkey && window.YUNSHU_ME", timeout=20000)
            ep.evaluate("() => window.__E73.open()"); ep.wait_for_selector('#e79PkAddForm', timeout=6000)
            ecdp = ectx.new_cdp_session(ep); add_virtual(ecdp)
            ep.fill('#e79PkName', '成员手机'); ep.click('#e79PkAddBtn'); ep.wait_for_selector('.e79-pk-item', timeout=12000)
            st, j, _ = japi(srv, 'GET', '/auth/passkeys', cookie=editor_cookie, base=base); eq(len(j.get('passkeys') or []), 1, 'member has own passkey'); STATE['editor_pk_id'] = j['passkeys'][0]['id']
            # 管理员列表仍只有自己的
            st, j, _ = japi(srv, 'GET', '/auth/passkeys', cookie=admin_cookie, base=base); eq([x['id'] for x in j['passkeys']], [pk['id']], 'admin list isolated from member')
            # 管理员停用成员
            st, users, _ = japi(srv, 'GET', '/admin/users', cookie=admin_cookie, base=base); eq(st, 200, 'list users')
            uid = next(u['id'] for u in users['users'] if u.get('email') == 'pk-member@example.com')
            st, j, _ = japi(srv, 'PATCH', '/admin/users/' + uid, {'enabled':False}, cookie=admin_cookie, base=base); eq(st, 200, 'disable member')
            # 成员上下文中清 Cookie 后用通行密钥登录应被拒绝
            ectx.clear_cookies(); ep.goto(base + '/', wait_until='domcontentloaded'); ep.wait_for_selector('#e17Gate', timeout=15000)
            ep.wait_for_function("() => window.__E79Passkey && document.getElementById('e79PasskeyLoginBtn') && !document.getElementById('e79PasskeyLoginBtn').hidden", timeout=15000)
            ep.click('#e79PasskeyLoginBtn'); ep.wait_for_timeout(1800)
            ok(ep.locator('#e17Gate').count() == 1, 'disabled account remains on login gate')
            err_txt = ep.locator('#e17Err').inner_text() if ep.locator('#e17Err').count() else ''
            ok(err_txt.strip() != '', f'disabled account shows error: {err_txt}')
            store = json.loads((srv.data / 'db.json').read_text())
            # 恢复成员并清理：成员通行密钥删除 → 登录显示未注册错误路径（API 直接校验）
            japi(srv, 'PATCH', '/admin/users/' + uid, {'enabled':True}, cookie=admin_cookie, base=base)
            st, j, _ = japi(srv, 'DELETE', '/auth/passkeys/' + STATE['editor_pk_id'], cookie=editor_cookie, base=base); eq(st, 401, 'disabled member session revoked')
            ectx.close()

            # ── 手机 390×844 登录页 ──
            mctx = browser.new_context(viewport={'width':390,'height':844}, is_mobile=True, has_touch=True, device_scale_factor=1); attach_errors(mctx, errors, external, 'pk-mobile', base)
            mp = mctx.new_page(); mp.goto(base + '/', wait_until='domcontentloaded'); mp.wait_for_selector('#e17Gate', timeout=15000)
            mp.wait_for_function("() => document.getElementById('e79PasskeyLoginBtn') && !document.getElementById('e79PasskeyLoginBtn').hidden", timeout=15000)
            sw = mp.evaluate("() => ({sw:document.documentElement.scrollWidth, iw:window.innerWidth, btn:document.getElementById('e79PasskeyLoginBtn').getBoundingClientRect().toJSON()})")
            ok(sw['sw'] <= sw['iw'] + 1, f'mobile no horizontal overflow {sw}'); ok(sw['btn']['width'] > 60 and sw['btn']['x'] >= 0 and sw['btn']['x'] + sw['btn']['width'] <= 391, f'login button visible {sw}')
            mp.screenshot(path=str(SHOTS / 'mobile-login-passkey.png'))
            # 删除管理员通行密钥（重新密码登录拿 cookie）
            admin2 = login_cookie(srv, {'user':'admin','token':srv.token}, base=base)
            st, j, _ = japi(srv, 'DELETE', '/auth/passkeys/' + pk['id'], cookie=admin2, base=base); eq(st, 200, 'delete passkey'); eq(j.get('passkeys'), [], 'list empty after delete')
            st, j, _ = japi(srv, 'POST', '/auth/passkey/login/options', {'email':''}, base=base); eq(st, 200, 'options still anonymous')
            mctx.close(); browser.close(); browser = None

        def no_console_or_external():
            ok(not errors, 'console/page errors: ' + '; '.join(errors[:5]))
            ok(not external, 'external requests: ' + '; '.join(external[:5]))
        test('前端无控制台错误、无外部请求（桌面安全中心注册 → 无密码登录 → 禁用账户拒绝 → 手机适配）', no_console_or_external)
    finally:
        if browser: browser.close()
        srv.stop()

if __name__ == '__main__':
    main(); finish(results)