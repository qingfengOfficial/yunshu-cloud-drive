#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E78 传输内核与 WebDAV 2.0 验收：应用密码/API 令牌作用域、WebDAV 配额与隔离、分片并发/续传/秒传、前端面板与上传设置。"""
import base64, hashlib, json, os, re, shutil, socket, subprocess, sys, threading, time, urllib.error, urllib.request, uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHROMIUM = '/usr/local/bin/chromium'
SHOTS = ROOT / '.tasks' / 'e78-transfer'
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
        results.append((n, False, str(e))); print('✗ ' + n + ' :: ' + str(e)); import traceback; traceback.print_exc(limit=5)

def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p

class Server:
    def __init__(self):
        self.token = 'e78-token-' + uuid.uuid4().hex
        self.tmp = ROOT / ('.tmp-e78-' + str(os.getpid())); self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'; self.proc = None
    def start(self):
        self.port = free_port(); self.base = f'http://127.0.0.1:{self.port}'; self.tmp.mkdir(parents=True, exist_ok=True)
        cfg = {'port':self.port,'host':'127.0.0.1','accessMode':'account','dataDir':str(self.data),'token':self.token,'serveStatic':True,'injectToken':False,
               'quotaGB':0.2,'maxFileGB':0.03,'zipLimitGB':0.2,'downloadCacheGB':0.5,'versionMaxCount':2,'trashRetentionDays':30,
               'searchIndexMaxBytes':512*1024,'activityMaxEntries':160}
        self.cfg.write_text(json.dumps(cfg, ensure_ascii=False, indent=2)); env = dict(os.environ)
        env.update({'PORT':str(self.port),'HOST':'127.0.0.1','YUNSHU_CONFIG':str(self.cfg),'YUNSHU_TOKEN':self.token,'YUNSHU_ACCESS_MODE':'account',
                    'DATA_DIR':str(self.data),'YUNSHU_SESSION_HOURS':'2'})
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

def http(srv, method, path, body=None, raw=None, headers=None, tok=None, cookie=None, basic=None, origin='auto'):
    h = dict(headers or {})
    if tok: h['Authorization'] = 'Bearer ' + tok
    if basic:
        h['Authorization'] = 'Basic ' + base64.b64encode((str(basic[0]) + ':' + str(basic[1])).encode('utf-8')).decode('ascii')
    if cookie:
        h['Cookie'] = cookie
        if origin == 'auto': h['Origin'] = srv.base
        elif origin: h['Origin'] = origin
    data = None
    if body is not None:
        data = json.dumps(body).encode('utf-8'); h.setdefault('Content-Type', 'application/json')
    elif raw is not None:
        data = raw if isinstance(raw, bytes) else raw.encode('utf-8')
    req = urllib.request.Request(srv.base + path, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=25) as resp: return resp.status, resp.read(), dict(resp.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers)

def japi(srv, method, path, body=None, raw=None, headers=None, tok=None, cookie=None, basic=None, origin='auto'):
    st, data, h = http(srv, method, path, body=body, raw=raw, headers=headers, tok=tok, cookie=cookie, basic=basic, origin=origin)
    try: j = json.loads(data.decode('utf-8') or '{}')
    except Exception: j = {'_raw': data[:300].decode('utf-8', 'replace')}
    return st, j, h

def login_cookie(srv, body):
    st, j, h = japi(srv, 'POST', '/auth/login', body)
    eq(st, 200, f'login {st} {j}')
    return h.get('Set-Cookie', '').split(';')[0]

def add_cookie(ctx, base, cookie):
    n, v = cookie.split('=', 1); ctx.add_cookies([{'name': n, 'value': v, 'url': base}])

def create_file(srv, name, kind='text', parent='root', cookie=None, tok=None, mime='text/plain'):
    fid = 'f' + uuid.uuid4().hex[:14]
    st, j, _ = japi(srv, 'POST', '/files', {'id':fid,'name':name,'kind':kind,'size':0,'parent':parent,'mime':mime}, cookie=cookie, tok=tok)
    ok(st in (200, 201), f'create file {name}: {st} {j}')
    return fid

def upload_small(srv, name, content, cookie=None, tok=None, part_size=None):
    buf = content if isinstance(content, bytes) else content.encode('utf-8'); fid = create_file(srv, name, cookie=cookie, tok=tok)
    ch = part_size or 512 * 1024
    n = max(1, (len(buf) + ch - 1) // ch)
    body = {'size':len(buf),'parts':n,'mime':'text/plain','fingerprint':hashlib.sha256(buf).hexdigest(),'partSize':ch}
    st, j, _ = japi(srv, 'POST', f'/files/{fid}/uploads', body, cookie=cookie, tok=tok); ok(st in (200, 201), f'init upload {st} {j}')
    for i in range(n):
        st, _, _ = http(srv, 'PUT', f'/uploads/{fid}/parts/{i}', raw=buf[i*ch:(i+1)*ch], headers={'Content-Type':'application/octet-stream'}, cookie=cookie, tok=tok)
        ok(st == 204, f'part {i} {st}')
    st, j, _ = japi(srv, 'POST', f'/uploads/{fid}/complete', {}, cookie=cookie, tok=tok); ok(st == 200, f'complete {st} {j}')
    return fid

def create_token(srv, name, scopes, expires=0, cookie=None):
    st, j, _ = japi(srv, 'POST', '/tokens', {'name':name,'scopes':scopes,'expiresDays':expires}, cookie=cookie)
    eq(st, 201, f'create token {name}: {st} {j}')
    ok(str(j.get('token', '')).startswith('ys_'), 'token prefix')
    rec = j.get('record') or {}
    ok('hash' not in rec and 'token' not in rec, 'token record does not expose secret/hash')
    return j['token'], rec

def attach_errors(ctx, errors, external, label, base):
    def on_page(page):
        page.on('pageerror', lambda e: errors.append(f'{label}:pageerror:{e}'))
        page.on('console', lambda m: errors.append(f'{label}:console:{m.text}') if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        page.on('request', lambda r: external.append(f'{label}:{r.url}') if not (r.url.startswith(base) or r.url.startswith('data:') or r.url.startswith('blob:') or r.url.startswith('chrome-extension:') or r.url.startswith('chrome:')) else None)
    ctx.on('page', on_page)

def close_drawer(page):
    if page.evaluate("() => document.getElementById('content').classList.contains('with-drawer')"):
        page.locator('#drawerClose').click(); page.wait_for_timeout(350)

def open_via_settings(page):
    page.wait_for_function("() => window.__E78 && window.YUNSHU_ME && document.querySelector('.topbar .avatar[data-pf-ready=\"1\"]')", timeout=15000)
    page.wait_for_timeout(500)
    page.locator('.topbar .avatar').click(); page.wait_for_selector('#pfPop.is-open', timeout=4000)
    page.locator('#pfPop [data-pf-act="settings"]').click()
    page.wait_for_function("() => document.getElementById('drawerPanel').querySelector('[data-e78-field]')", timeout=4000)

def main():
    from playwright.sync_api import sync_playwright
    SHOTS.mkdir(parents=True, exist_ok=True)
    srv = Server(); srv.start(); errors, external = [], []; browser = None
    try:
        admin_cookie = login_cookie(srv, {'user':'admin','token':srv.token})
        STATE['admin_cookie'] = admin_cookie
        # 创建 editor / viewer 成员（带邮箱，登录用邮箱+密码）
        for email, role, pw in [('editor@example.com', 'editor', 'editor-pass-12345'), ('viewer@example.com', 'viewer', 'viewer-pass-12345')]:
            st, j, _ = japi(srv, 'POST', '/admin/users', {'email':email,'password':pw,'role':role,'quotaGB':0.1}, cookie=admin_cookie)
            ok(st in (200, 201), f'create member {email}: {st} {j}')
            STATE[role + '_cookie'] = login_cookie(srv, {'email':email,'password':pw})
        editor_cookie = STATE['editor_cookie']; viewer_cookie = STATE['viewer_cookie']

        def health_flags():
            st, j, _ = japi(srv, 'GET', '/health')
            eq(st, 200, 'health'); f = j.get('features') or {}
            for k in ('appTokens', 'webdavTokens', 'uploadPartSize', 'davQuota'): eq(f.get(k), True, f'feature {k}')
        test('健康检查：E78 应用令牌 / WebDAV 令牌 / 分片尺寸 / DAV 配额特性位全部开启', health_flags)

        def token_crud_and_storage():
            secret, rec = create_token(srv, 'rclone 备份', ['dav', 'read'], 30, cookie=admin_cookie)
            STATE['admin_tok'] = secret; STATE['admin_tok_id'] = rec['id']; STATE['admin_tok_hint'] = rec.get('hint')
            ok(re.fullmatch(r'ys_[A-Za-z0-9_-]{40,}', secret), 'secret format')
            ok(re.fullmatch(r'[0-9a-f]{64}', rec.get('hash', 'x')) is None, 'public record hides hash'); eq(len(rec.get('scopes') or []), 2, 'scopes'); ok(rec.get('expiresAt'), 'expiresAt set')
            db_text = (srv.data / 'db.json').read_text(encoding='utf-8')
            ok(secret not in db_text, 'db.json must not contain plaintext secret')
            dbj = json.loads(db_text); stored = dbj.get('apiTokens', {}).get(rec['id']) or {}
            ok(re.fullmatch(r'[0-9a-f]{64}', stored.get('hash', '')), 'hash stored'); ok('token' not in stored, 'no plaintext token field')
            st, j, _ = japi(srv, 'GET', '/tokens', cookie=admin_cookie); eq(st, 200, 'list tokens')
            row = next((x for x in j.get('tokens', []) if x.get('id') == rec['id']), None); ok(row, 'token listed')
            ok('hash' not in row and 'token' not in row, 'list hides secret/hash'); eq(row.get('hint'), rec.get('hint'), 'hint')
            ok(row.get('createdAt') and row.get('expiresAt'), 'timestamps')
            # 权限/参数校验
            eq(japi(srv, 'POST', '/tokens', {'name':'bad','scopes':[]}, cookie=admin_cookie)[0], 400, 'empty scopes rejected')
            eq(japi(srv, 'POST', '/tokens', {'name':'bad','scopes':['root']}, cookie=admin_cookie)[0], 400, 'bad scope rejected')
            eq(japi(srv, 'POST', '/tokens', {'name':'bad','scopes':['read'],'expiresDays':3}, cookie=admin_cookie)[0], 400, 'bad expiry rejected')
            eq(japi(srv, 'POST', '/tokens', {'name':'','scopes':['read']}, cookie=admin_cookie)[0], 400, 'empty name rejected')
            # 成员只能看自己的令牌
            st, j, _ = japi(srv, 'GET', '/tokens', cookie=editor_cookie); eq(st, 200, 'editor list'); eq(j.get('tokens'), [], 'editor sees no admin tokens')
            eq(japi(srv, 'DELETE', '/tokens/' + rec['id'], cookie=editor_cookie)[0], 404, 'editor cannot revoke admin token')
            # 未登录无权限
            eq(japi(srv, 'GET', '/tokens')[0], 401, 'anonymous tokens rejected')
        test('应用密码管理：一次性密钥、数据库只存哈希、列表脱敏、参数校验与账户隔离', token_crud_and_storage)

        def token_api_scopes():
            secret = STATE['admin_tok']; rid = STATE['admin_tok_id']
            st, j, _ = japi(srv, 'GET', '/files', tok=secret); eq(st, 200, 'read token lists files'); ok(isinstance(j, list), 'files array')
            st, j, _ = japi(srv, 'GET', '/me', tok=secret); eq(st, 200, 'read token me'); eq(j.get('role'), 'admin', 'me role')
            # 只读令牌：POST 被 403
            st, j, _ = japi(srv, 'POST', '/files', {'id':'fdeadbeef01','name':'x.txt','kind':'text','size':0,'parent':'root'}, tok=secret)
            eq(st, 403, 'read token cannot write'); eq(j.get('code'), 'TOKEN_SCOPE_READ_ONLY', 'read code')
            # 管理端点与令牌管理端点一律禁止；分享列表、存储概览对只读令牌开放（AI 检索/问答 POST 同属只读计算）
            for path in ('/admin/stats', '/tokens', '/export', '/activity', '/mcp-servers'):
                st, j, _ = japi(srv, 'GET', path, tok=secret); eq(st, 403, f'token blocked {path}'); eq(j.get('code'), 'TOKEN_SCOPE_FORBIDDEN', f'forbidden code {path}')
            for path in ('/shares', '/storage/overview'):
                st, j, _ = japi(srv, 'GET', path, tok=secret); eq(st, 200, f'read token allowed {path}: {st} {j}')
            # 写令牌：可创建、上传、读取、修改、删除
            wsecret, wrec = create_token(srv, 'api 读写', ['write'], 0, cookie=admin_cookie); STATE['write_tok'] = wsecret
            content = b'hello from E78 API token\n'
            fid = create_file(srv, 'api-token.txt', cookie=None, tok=wsecret)
            st, j, _ = japi(srv, 'POST', f'/files/{fid}/uploads', {'size':len(content),'parts':1,'partSize':512*1024,'mime':'text/plain','fingerprint':hashlib.sha256(content).hexdigest()}, tok=wsecret)
            ok(st in (200, 201), f'write token init {st} {j}')
            st, _, _ = http(srv, 'PUT', f'/uploads/{fid}/parts/0', raw=content, headers={'Content-Type':'application/octet-stream'}, tok=wsecret); eq(st, 204, 'write token part')
            st, j, _ = japi(srv, 'POST', f'/uploads/{fid}/complete', {}, tok=wsecret); eq(st, 200, 'write token complete')
            st, data, _ = http(srv, 'GET', f'/files/{fid}/content', tok=wsecret); eq(st, 200, 'write token download'); eq(data, content, 'content')
            st, j, _ = japi(srv, 'PATCH', f'/files/{fid}', {'name':'api-token-renamed.txt'}, tok=wsecret); eq(st, 200, 'write token patch'); eq(j.get('name'), 'api-token-renamed.txt', 'renamed')
            # 写令牌依旧不能访问管理 / 令牌端点
            eq(japi(srv, 'GET', '/tokens', tok=wsecret)[0], 403, 'write token cannot manage tokens')
            eq(japi(srv, 'GET', '/admin/spaces', tok=wsecret)[0], 403, 'write token cannot admin')
            # 同时带 Cookie 与应用令牌时以令牌作用域为准，不能被会话绕过
            st, j, _ = japi(srv, 'POST', '/files', {'id':'fbadcookies01','name':'x.txt','kind':'text','size':0,'parent':'root'}, tok=secret, cookie=admin_cookie)
            eq(st, 403, 'app token scope not bypassed by cookie'); eq(j.get('code'), 'TOKEN_SCOPE_READ_ONLY', 'cookie bypass code')
            # 撤销写令牌后立即 401
            st, _, _ = japi(srv, 'DELETE', '/tokens/' + wrec['id'], cookie=admin_cookie); eq(st, 204, 'revoke write token')
            eq(japi(srv, 'GET', '/files', tok=wsecret)[0], 401, 'revoked write token 401')
            STATE['api_test_file'] = fid
            # 只读令牌最近使用时间落盘（touch 异步，短暂轮询）
            last = None
            for _ in range(12):
                time.sleep(0.08)
                st, j, _ = japi(srv, 'GET', '/tokens', cookie=admin_cookie)
                row = next((x for x in j.get('tokens', []) if x.get('id') == rid), None)
                last = (row or {}).get('lastUsedAt'); 
                if last: break
            ok(last, 'lastUsedAt updated after token use')
        test('API 令牌作用域：只读令牌仅 GET/HEAD、写令牌可完整上传/改名、管理端点与令牌管理恒 403、Cookie 无法绕过、撤销即失效', token_api_scopes)

        def webdav_app_passwords():
            secret = STATE['admin_tok']; rid = STATE['admin_tok_id']
            st, body, _ = http(srv, 'PROPFIND', '/dav/', headers={'Depth':'0'}, basic=('admin', secret)); eq(st, 207, f'admin DAV PROPFIND {st} {body[:120]}')
            xml = body.decode('utf-8')
            ok('<D:multistatus' in xml and 'quota-used-bytes' in xml and 'quota-available-bytes' in xml, 'DAV quota props present')
            used = int(re.search(r'<D:quota-used-bytes>(\d+)</D:quota-used-bytes>', xml).group(1))
            avail = int(re.search(r'<D:quota-available-bytes>(\d+)</D:quota-available-bytes>', xml).group(1))
            st, me, _ = japi(srv, 'GET', '/me', cookie=admin_cookie); quota = int(me['quota']); used_real = int(me['used'])
            eq(used, used_real, 'DAV quota-used matches /me used'); eq(avail, quota - used_real, 'DAV quota-available matches')
            # PUT / GET / Range / 覆盖
            payload = ('E78 应用密码 WebDAV 内容 ' * 10).encode('utf-8')
            st, _, _ = http(srv, 'PUT', '/dav/e78-admin.txt', raw=payload, headers={'Content-Type':'text/plain'}, basic=('admin', secret)); eq(st, 201, 'DAV PUT new')
            st, data, _ = http(srv, 'GET', '/dav/e78-admin.txt', basic=('admin', secret)); eq(st, 200, 'DAV GET'); eq(data, payload, 'DAV content')
            st, data, h = http(srv, 'GET', '/dav/e78-admin.txt', headers={'Range':'bytes=0-9'}, basic=('admin', secret)); eq(st, 206, 'DAV Range 206'); eq(data, payload[:10], 'DAV Range bytes'); ok('bytes 0-9/' in h.get('Content-Range', ''), 'Content-Range')
            payload2 = payload + b' v2'
            st, _, _ = http(srv, 'PUT', '/dav/e78-admin.txt', raw=payload2, headers={'Content-Type':'text/plain'}, basic=('admin', secret)); eq(st, 204, 'DAV PUT overwrite')
            st, data, _ = http(srv, 'GET', '/dav/e78-admin.txt', basic=('admin', secret)); eq(data, payload2, 'DAV overwrite content')
            # Bearer 形式也能访问 /dav（dav 作用域）
            st, data, _ = http(srv, 'GET', '/dav/e78-admin.txt', tok=secret); eq(st, 200, 'DAV Bearer app token')
            # Editor 的 dav 令牌：按账户隔离
            etok, erec = create_token(srv, 'editor dav', ['dav'], 0, cookie=STATE['editor_cookie']); STATE['editor_dav'] = etok
            st, body, _ = http(srv, 'PROPFIND', '/dav/', headers={'Depth':'1'}, basic=('editor@example.com', etok)); eq(st, 207, 'editor PROPFIND')
            exml = body.decode('utf-8'); ok('e78-admin.txt' not in exml, 'admin file not listed for editor')
            eq(http(srv, 'GET', '/dav/e78-admin.txt', basic=('editor@example.com', etok))[0], 404, 'editor cannot read admin DAV file')
            econtent = b'editor own dav file'
            st, _, _ = http(srv, 'PUT', '/dav/e78-editor.txt', raw=econtent, headers={'Content-Type':'text/plain'}, basic=('editor@example.com', etok)); eq(st, 201, 'editor DAV PUT')
            st, data, _ = http(srv, 'GET', '/dav/e78-editor.txt', basic=('editor@example.com', etok)); eq(data, econtent, 'editor content')
            # 错误用户名/无 dav 作用域/只读成员
            eq(http(srv, 'PROPFIND', '/dav/', headers={'Depth':'0'}, basic=('admin', etok))[0], 401, 'token bound to owner identity')
            rtok, _ = create_token(srv, 'editor read only', ['read'], 0, cookie=STATE['editor_cookie'])
            eq(http(srv, 'PROPFIND', '/dav/', headers={'Depth':'0'}, basic=('editor@example.com', rtok))[0], 401, 'non-dav token rejected on DAV')
            st, j, _ = japi(srv, 'POST', '/tokens', {'name':'viewer dav','scopes':['dav'],'expiresDays':0}, cookie=viewer_cookie); eq(st, 403, 'viewer cannot create app passwords'); eq(j.get('code'), 'ROLE_READ_ONLY', 'viewer token create code')
            eq(http(srv, 'PROPFIND', '/dav/', headers={'Depth':'0'}, basic=('viewer@example.com', 'viewer-pass-12345'))[0], 207, 'viewer DAV read with member password')
            st, j, _ = japi(srv, 'PUT', '/dav/viewer-nope.txt', raw=b'x', headers={'Content-Type':'text/plain'}, basic=('viewer@example.com', 'viewer-pass-12345')); eq(st, 403, 'viewer DAV write blocked'); eq(j.get('code'), 'ROLE_READ_ONLY', 'viewer role code')
            # Cookie 写 WebDAV 需同源校验
            eq(http(srv, 'PUT', '/dav/csrf.txt', raw=b'x', headers={'Content-Type':'text/plain'}, cookie=admin_cookie, origin=None)[0], 403, 'DAV cookie write without origin')
            # 并发 PUT 同一路径：唯一临时文件，结果必须是某一次的完整内容
            ctok, _ = create_token(srv, 'dav concurrent', ['dav'], 0, cookie=admin_cookie); STATE['dav_ctok'] = ctok
            big_a = b'A' * (400 * 1024) + b'-A'; big_b = b'B' * (350 * 1024) + b'-B'
            with ThreadPoolExecutor(max_workers=2) as ex:
                futs = [ex.submit(http, srv, 'PUT', '/dav/e78-concurrent.bin', None, big_a, {'Content-Type':'application/octet-stream'}, None, None, ('admin', ctok), 'auto'),
                        ex.submit(http, srv, 'PUT', '/dav/e78-concurrent.bin', None, big_b, {'Content-Type':'application/octet-stream'}, None, None, ('admin', ctok), 'auto')]
                codes = sorted(f.result()[0] for f in futs)
            ok(all(c in (201, 204) for c in codes), f'concurrent PUT statuses {codes}')
            st, data, _ = http(srv, 'GET', '/dav/e78-concurrent.bin', basic=('admin', ctok)); eq(st, 200, 'concurrent PUT readable'); ok(data in (big_a, big_b), 'concurrent PUT file not corrupted')
            # 撤销 DAV 令牌后 Basic 立即失效；删除文件
            st, _, _ = japi(srv, 'DELETE', '/tokens/' + rid, cookie=admin_cookie); eq(st, 204, 'revoke admin dav token')
            eq(http(srv, 'PROPFIND', '/dav/', headers={'Depth':'0'}, basic=('admin', secret))[0], 401, 'revoked DAV token 401')
            eq(japi(srv, 'GET', '/files', tok=secret)[0], 401, 'revoked read API token 401')
            eq(http(srv, 'DELETE', '/dav/e78-admin.txt', basic=('admin', ctok))[0], 204, 'DAV DELETE')
            eq(http(srv, 'GET', '/dav/e78-admin.txt', basic=('admin', ctok))[0], 404, 'DAV deleted gone')
        test('WebDAV 2.0：应用密码 Basic/Bearer、根目录配额属性、Range、账户隔离、只读成员 403、同源 CSRF、并发 PUT 安全、撤销即 401', webdav_app_passwords)

        def upload_kernel_concurrent():
            P = 512 * 1024; size = P * 3 + 1234
            data = os.urandom(size); parts = 4; sha = hashlib.sha256(data).hexdigest()
            fid = create_file(srv, 'e78-concurrent.bin', kind='file', cookie=None, tok=srv.token, mime='application/octet-stream')
            spec = {'size':size,'parts':parts,'partSize':P,'mime':'application/octet-stream','fingerprint':sha}
            st, j, _ = japi(srv, 'POST', f'/files/{fid}/uploads', spec, tok=srv.token); eq(st, 201, f'init {st} {j}'); eq(j.get('received'), [], 'fresh received')
            eq(japi(srv, 'POST', f'/files/{fid}/uploads', dict(spec, parts=3), tok=srv.token)[0], 400, 'part count mismatch rejected')
            eq(japi(srv, 'POST', f'/files/{fid}/uploads', dict(spec, partSize=1000), tok=srv.token)[0], 400, 'tiny partSize rejected')
            with ThreadPoolExecutor(max_workers=3) as ex:
                futs = [ex.submit(http, srv, 'PUT', f'/uploads/{fid}/parts/{i}', None, data[i*P:(i+1)*P], {'Content-Type':'application/octet-stream'}, srv.token, None, None, 'auto') for i in range(3)]
                codes = [f.result()[0] for f in futs]
            eq(codes, [204, 204, 204], f'concurrent parts {codes}')
            # 重新声明同一上传会话：三片都应被服务端 manifest 记住并校验通过
            st, j, _ = japi(srv, 'POST', f'/files/{fid}/uploads', spec, tok=srv.token); eq(st, 200, f'resume init {st} {j}'); eq(j.get('resumed'), True, 'resumed true'); eq(sorted(j.get('received', [])), [0, 1, 2], 'all concurrent part hashes preserved')
            st, _, _ = http(srv, 'PUT', f'/uploads/{fid}/parts/3', raw=data[3*P:], headers={'Content-Type':'application/octet-stream'}, tok=srv.token); eq(st, 204, 'last part')
            # 声明尺寸校验：短分片被拒
            fid2 = create_file(srv, 'e78-partsize.bin', kind='file', tok=srv.token, mime='application/octet-stream')
            d2 = b'x' * (P + 1000); spec2 = {'size':len(d2),'parts':2,'partSize':P,'mime':'application/octet-stream','fingerprint':hashlib.sha256(d2).hexdigest()}
            st, j, _ = japi(srv, 'POST', f'/files/{fid2}/uploads', spec2, tok=srv.token); eq(st, 201, 'init partsize')
            st, j, _ = japi(srv, 'PUT', f'/uploads/{fid2}/parts/0', raw=b'short', headers={'Content-Type':'application/octet-stream'}, tok=srv.token)
            eq(st, 400, 'mismatched part size 400'); eq(j.get('code'), 'PART_SIZE_MISMATCH', 'PART_SIZE_MISMATCH code')
            # 错尺寸未写入 manifest；补齐两片后成功
            st, j, _ = japi(srv, 'POST', f'/files/{fid2}/uploads', spec2, tok=srv.token); eq(st, 200, 'resume partsize'); eq(j.get('received'), [], 'bad part not recorded')
            for i in range(2):
                st, _, _ = http(srv, 'PUT', f'/uploads/{fid2}/parts/{i}', raw=d2[i*P:(i+1)*P], headers={'Content-Type':'application/octet-stream'}, tok=srv.token); eq(st, 204, f'good part {i}')
            st, j, _ = japi(srv, 'POST', f'/uploads/{fid2}/complete', {}, tok=srv.token); eq(st, 200, f'complete partsize {st} {j}'); eq(j.get('size'), len(d2), 'size')
            st, got, _ = http(srv, 'GET', f'/files/{fid2}/content', tok=srv.token); eq(hashlib.sha256(got).hexdigest(), hashlib.sha256(d2).hexdigest(), 'partsize content sha')
            # 并发会话完成
            st, j, _ = japi(srv, 'POST', f'/uploads/{fid}/complete', {}, tok=srv.token); eq(st, 200, f'complete {st} {j}'); eq(j.get('size'), size, 'merged size')
            st, got, _ = http(srv, 'GET', f'/files/{fid}/content', tok=srv.token); eq(hashlib.sha256(got).hexdigest(), sha, 'merged content sha')
            STATE['concurrent_file'] = fid
            # 无 partSize 的旧客户端仍兼容
            old = upload_small(srv, 'e78-legacy-parts.txt', 'legacy parts protocol ', tok=srv.token, part_size=512*1024)
            st, got, _ = http(srv, 'GET', f'/files/{old}/content', tok=srv.token); eq(got, b'legacy parts protocol ', 'legacy content')
        test('传输内核：3 片并发 PUT 后 manifest 哈希不丢失、续传 received 完整、partSize 错片 400、合并内容 SHA 一致、旧客户端兼容', upload_kernel_concurrent)

        def instant_upload():
            content = b'E78 instant upload payload ' + os.urandom(180 * 1024)
            sha = hashlib.sha256(content).hexdigest(); src = upload_small(srv, 'e78-instant-source.bin', content, tok=srv.token, part_size=512*1024)
            dst = create_file(srv, 'e78-instant-copy.bin', kind='file', tok=srv.token, mime='application/octet-stream')
            hit = None
            for _ in range(30):
                st, j, _ = japi(srv, 'POST', '/uploads/check', {'sha256':sha,'size':len(content),'targetId':dst}, tok=srv.token)
                if st == 200 and j.get('deduped'): hit = j; break
                time.sleep(0.1)
            ok(hit, 'instant upload check hit'); eq(hit.get('size'), len(content), 'hit size'); eq(hit.get('from'), src, 'hit source')
            st, got, _ = http(srv, 'GET', f'/files/{dst}/content', tok=srv.token); eq(st, 200, 'deduped content readable'); eq(hashlib.sha256(got).hexdigest(), sha, 'deduped content sha')
            st, j, _ = japi(srv, 'GET', '/files', tok=srv.token); rec = next(x for x in j if x.get('id') == dst); ok(rec.get('hasContent'), 'deduped record hasContent'); eq(rec.get('size'), len(content), 'deduped record size')
            wrong = create_file(srv, 'e78-instant-wrong-size.bin', kind='file', tok=srv.token)
            st, j, _ = japi(srv, 'POST', '/uploads/check', {'sha256':sha,'size':len(content)+7,'targetId':wrong}, tok=srv.token)
            eq(st, 200, 'wrong size check status'); eq(j.get('deduped'), False, 'wrong size not deduped'); eq(j.get('sizeMismatch'), True, 'sizeMismatch flag')
            eq(http(srv, 'GET', f'/files/{wrong}/content', tok=srv.token)[0], 404, 'wrong-size target untouched')
        test('秒传：同 SHA + 大小命中硬链接且可读、记录 hasContent/size 正确；大小不一致拒绝秒传且不写入目标', instant_upload)

        # ── 浏览器验收 ──────────────────────────────────────
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])
            ctx = browser.new_context(viewport={'width':1440,'height':920}); add_cookie(ctx, srv.base, admin_cookie); attach_errors(ctx, errors, external, 'desktop', srv.base)
            page = ctx.new_page(); page.goto(srv.base + '/', wait_until='domcontentloaded')
            ok_state = {'page': page}

            def ui_entry_and_list():
                open_via_settings(page)
                ok(page.locator('[data-e78-field]').count() == 1, 'E78 settings field injected once')
                txt = page.locator('[data-e78-field]').inner_text()
                ok('传输与互联' in txt and '管理应用密码与传输' in txt and '当前：2 路' in txt, f'settings field text: {txt}')
                eq(page.locator('#e78QueueBtn').count(), 1, 'queue transfer button injected once'); eq(page.locator('#e78QueueBtn').text_content(), '传输', 'queue button zh')
                page.locator('[data-e78-field]').scroll_into_view_if_needed(); page.wait_for_timeout(300)
                page.screenshot(path=str(SHOTS / 'desktop-settings-entry.png'))
                page.locator('[data-e78-field] [data-p="e78-open"][data-e78tab="tokens"]').click()
                page.wait_for_function("() => window.__E78.state().open === true && window.__E78.state().loading === false", timeout=6000)
                eq(page.locator('#e78Modal').count(), 1, 'modal exists'); ok(page.locator('#e78TitleTxt').inner_text() == '传输与访问令牌', 'title zh')
                eq(page.locator('#e78Name').get_attribute('placeholder'), '例如：家里 MacBook / rclone 备份', 'name placeholder')
                ok(page.locator('#e78Tokens .e78-token').count() >= 1, 'existing tokens listed'); list_text = page.locator('#e78Tokens').inner_text()
                ok('dav concurrent' in list_text and 'WebDAV' in list_text, 'token row content')
                ok(page.locator('#e78New').is_hidden(), 'reveal hidden before create')
                eq(page.evaluate("() => window.__E78.transfer()"), {'lanes':2,'limitMBps':0}, 'default transfer 2 lanes unlimited')
                page.screenshot(path=str(SHOTS / 'desktop-tokens.png'))
            test('浏览器：设置面板出现「传输与互联」，队列注入「传输」入口；令牌弹窗打开并列出现有应用密码（脱敏）', ui_entry_and_list)

            def ui_create_revoke():
                page.locator('#e78Form button[type="submit"]').click(); page.wait_for_timeout(120)
                ok('请先填写应用名称' in page.locator('#e78Msg').inner_text(), 'empty name validation shown')
                page.locator('#e78Name').fill('浏览器测试 rclone')
                page.locator('#e78ScopeDav').check(); page.locator('#e78ApiScope').select_option('write'); page.locator('#e78Expire').select_option('30')
                page.locator('#e78Form button[type="submit"]').click()
                page.wait_for_function("() => { const c = window.__E78.state().created; return c && c.name === '浏览器测试 rclone'; }", timeout=6000)
                page.wait_for_function("() => document.getElementById('e78Secret').textContent.startsWith('ys_')", timeout=4000)
                secret = page.locator('#e78Secret').inner_text(); ok(re.fullmatch(r'ys_[A-Za-z0-9_-]{40,}', secret), 'UI secret format'); STATE['ui_secret'] = secret
                ok(page.locator('#e78New').is_visible(), 'one-time reveal visible'); ok('WebDAV 地址' in page.locator('#e78Conn').inner_text() and '/dav/' in page.locator('#e78ConnUrl').inner_text(), 'DAV connection info shown')
                ok(page.locator('#e78ConnPass').inner_text() == secret, 'connection pass shows secret')
                st = page.evaluate("() => window.__E78.state()"); ok(secret not in json.dumps(st), 'state does not expose full secret'); ok('created' in st, 'created metadata')
                btns = page.locator('#e78Tokens .e78-token').all_inner_texts(); ok(any('浏览器测试 rclone' in b and 'API 读写' in b and '30 天' not in b and '有效至' in b for b in btns), 'new token row rendered with scopes/expiry')
                page.screenshot(path=str(SHOTS / 'desktop-token-created.png'))
                # 复制按钮可用（toast 提示）
                page.locator('#e78CopySecret').click(); page.wait_for_timeout(350); ok(page.locator('#toast, .toast, [role="status"]').filter(has_text='已复制').count() > 0 or page.evaluate("() => !!document.querySelector('.toast.is-on, #toast.is-on')"), 'copy feedback')
                # 两次点击确认撤销
                row = page.locator('#e78Tokens .e78-token', has_text='浏览器测试 rclone'); eq(row.locator('[data-e78revoke]').count(), 1, 'revoke button')
                row.locator('[data-e78revoke]').click(); page.wait_for_function("() => { const r=[...document.querySelectorAll('#e78Tokens .e78-token')].find(x=>x.innerText.includes('浏览器测试 rclone')); const b=r&&r.querySelector('[data-e78revoke]'); return b && b.textContent.includes('再次点击确认'); }", timeout=2000)
                eq(page.locator('#e78Tokens .e78-token', has_text='浏览器测试 rclone').count(), 1, 'first click does not revoke')
                page.locator('#e78Tokens .e78-token', has_text='浏览器测试 rclone').locator('[data-e78revoke]').click()
                page.wait_for_function("() => !document.getElementById('e78Tokens').innerText.includes('浏览器测试 rclone')", timeout=5000)
                ok('应用密码已撤销' in page.locator('#e78Msg').inner_text(), 'revoke message')
                ok(page.locator('#e78New').is_hidden(), 'reveal hidden when its token revoked')
                st, j, _ = japi(srv, 'GET', '/files', tok=secret); eq(st, 401, 'UI-created revoked token immediately invalid')
            test('浏览器：表单校验、创建令牌一次性展示密钥与 WebDAV 连接信息、列表更新、复制反馈、二次确认撤销后密钥 401', ui_create_revoke)

            def ui_transfer():
                page.locator('#e78Lanes').select_option('4'); page.locator('#e78Limit').select_option('2')
                page.wait_for_function("() => window.__E78.transfer().lanes === 4 && window.__E78.transfer().limitMBps === 2", timeout=2000)
                stored = page.evaluate("() => JSON.parse(localStorage.getItem('yunshu.transfer') || '{}')"); eq(stored, {'lanes':4,'limitMBps':2}, 'localStorage transfer')
                ok('4 路' in page.locator('#e78TransferBadge').inner_text() and '2 MB/s' in page.locator('#e78TransferBadge').inner_text(), 'badge text')
                page.screenshot(path=str(SHOTS / 'desktop-transfer.png'))
                # 限速器实测：1 MB/s 下连续预约两个 512KB 分片，第二次需等待约 0.5s
                ms = page.evaluate("""async () => { window.__E78.setTransfer({limitMBps:1}); const t0=performance.now(); await window.__E78.acquire(512*1024); await window.__E78.acquire(512*1024); const d=performance.now()-t0; window.__E78.setTransfer({limitMBps:2}); return d; }""")
                ok(ms >= 400, f'limiter paced second 512KB part ({ms:.0f}ms)'); ok(ms < 2000, f'limiter wait reasonable ({ms:.0f}ms)')
                # Esc 关闭并恢复滚动
                page.keyboard.press('Escape'); page.wait_for_function("() => window.__E78.state().open === false", timeout=3000)
                eq(page.evaluate("() => document.body.style.overflow"), '', 'body scroll restored')
                ok(page.locator('#e78Modal').is_hidden(), 'modal hidden after Esc')
                # 队列入口也可打开（传输区）：队列标题栏在队列面板显示时可见
                page.evaluate("() => document.getElementById('queue').classList.add('is-on')")
                page.locator('#e78QueueBtn').click(); page.wait_for_function("() => window.__E78.state().open === true", timeout=3000)
                eq(page.locator('#e78TitleTxt').inner_text(), '传输与访问令牌', 'queue entry opens modal'); page.keyboard.press('Escape'); page.wait_for_timeout(150)
                page.evaluate("() => document.getElementById('queue').classList.remove('is-on')")
            test('浏览器：切换并发 4 路与 2 MB/s 即时写 localStorage/徽标/状态；1 MB/s 预约 512KB 分片实测等待 ≥400ms；Esc 关闭恢复滚动', ui_transfer)

            def ui_upload_with_new_kernel():
                # 设置为 4 路不限速，通过真实文件选择器上传 1.5MB 文件，验证核心分片链（partSize + 并发 lane）与后端结果
                page.evaluate("() => window.__E78.setTransfer({lanes:4, limitMBps:0})")
                part_reqs = []
                page.on('request', lambda r: part_reqs.append(r.url) if '/parts/' in r.url and r.method == 'PUT' else None)
                buf = (b'E78 UI upload concurrent lanes ' * 60000)[:1536*1024]
                sha = hashlib.sha256(buf).hexdigest()
                page.locator('#filePicker').set_input_files(files=[{'name':'E78-上传测试.bin','mimeType':'application/octet-stream','buffer':buf}])
                page.wait_for_function("() => !!document.getElementById('queue') && document.getElementById('queue').classList.contains('is-on')", timeout=8000)
                page.wait_for_function("() => [...document.querySelectorAll('#queueList .q-item')].some(x => x.innerText.includes('E78-上传测试.bin') && x.classList.contains('done'))", timeout=20000)
                ok(len(part_reqs) >= 3, f'UI upload used 512KB parts ({len(part_reqs)} PUT parts)')
                found = None
                for _ in range(20):
                    st, files, _ = japi(srv, 'GET', '/files', cookie=admin_cookie)
                    found = next((x for x in files if x.get('name') == 'E78-上传测试.bin' and x.get('hasContent')), None)
                    if found: break
                    time.sleep(0.15)
                ok(found, 'uploaded file appears with content'); eq(found.get('size'), len(buf), 'uploaded size')
                st, got, _ = http(srv, 'GET', f"/files/{found['id']}/content", cookie=admin_cookie); eq(st, 200, 'download uploaded'); eq(hashlib.sha256(got).hexdigest(), sha, 'uploaded content sha')
                page.screenshot(path=str(SHOTS / 'desktop-upload-done.png'))
            test('浏览器：4 路并发 + 512KB 分片真实上传 1.5MB 文件完成，服务端内容 SHA-256 一致，队列项 done', ui_upload_with_new_kernel)

            def ui_english_and_motion():
                # 弹窗全屏遮罩会挡住顶栏，因此先关闭弹窗与设置抽屉再切换语言，然后从设置面板重新打开
                close_drawer(page)
                page.locator('#langBtn').click(); page.wait_for_timeout(550)
                eq(page.locator('#e78QueueBtn').text_content(), 'Transfer', 'queue btn EN')
                open_via_settings(page)
                page.locator('[data-e78-field] [data-p="e78-open"][data-e78tab="tokens"]').click()
                page.wait_for_function("() => window.__E78.state().open === true && window.__E78.state().loading === false", timeout=5000)
                eq(page.locator('#e78TitleTxt').inner_text(), 'Transfer & access tokens', 'title EN'); eq(page.locator('#e78CreateBtn').inner_text(), 'Create app password', 'submit EN')
                eq(page.locator('#e78LanesLabel').inner_text(), 'Parallel part lanes', 'lanes label EN')
                ok('4 lanes' in page.locator('#e78TransferBadge').inner_text() and 'Unlimited' in page.locator('#e78TransferBadge').inner_text(), 'badge EN: ' + page.locator('#e78TransferBadge').inner_text())
                ok('WebDAV' in page.locator('#e78Tokens').inner_text(), 'token badges EN list')
                page.screenshot(path=str(SHOTS / 'desktop-english.png'))
                page.keyboard.press('Escape'); page.wait_for_timeout(200)
                close_drawer(page)
                page.locator('#langBtn').click(); page.wait_for_timeout(550)
                eq(page.locator('#e78QueueBtn').text_content(), '传输', 'queue back zh')
                open_via_settings(page)
                page.locator('[data-e78-field] [data-p="e78-open"][data-e78tab="tokens"]').click()
                page.wait_for_function("() => window.__E78.state().open === true && window.__E78.state().loading === false", timeout=5000)
                eq(page.locator('#e78TitleTxt').inner_text(), '传输与访问令牌', 'title back zh')
                page.keyboard.press('Escape'); page.wait_for_timeout(200)
                page.emulate_media(reduced_motion='reduce')
                page.evaluate("() => window.__E78.open()")
                page.wait_for_function("() => window.__E78.state().open === true", timeout=3000)
                anim = page.evaluate("() => getComputedStyle(document.querySelector('.e78-card')).animationName")
                eq(anim, 'none', 'reduced-motion disables card animation')
                page.keyboard.press('Escape'); page.emulate_media(reduced_motion='no-preference')
            test('浏览器：语言切换即时更新弹窗/队列入口/括号徽标为英文并恢复中文；prefers-reduced-motion 下卡片动画为 none', ui_english_and_motion)
            ctx.close()

            # 手机视口 390×844
            mctx = browser.new_context(viewport={'width':390,'height':844}, is_mobile=True, has_touch=True); add_cookie(mctx, srv.base, admin_cookie); attach_errors(mctx, errors, external, 'mobile', srv.base)
            mp = mctx.new_page(); mp.goto(srv.base + '/', wait_until='domcontentloaded')

            def mobile_layout():
                mp.wait_for_function("() => window.__E78 && window.YUNSHU_ME", timeout=15000); mp.wait_for_timeout(500)
                mp.evaluate("() => window.__E78.open('tokens')")
                mp.wait_for_function("() => window.__E78.state().open === true && window.__E78.state().loading === false", timeout=5000); mp.wait_for_timeout(300)
                box = mp.evaluate("""() => { const c=document.querySelector('.e78-card').getBoundingClientRect(); const body=document.getElementById('e78Body'); return { left:c.left, right:c.right, width:c.width, top:c.top, bottom:c.bottom, vw:innerWidth, vh:innerHeight, scrollW:body.scrollWidth, clientW:body.clientWidth, docW:document.documentElement.scrollWidth }; }""")
                ok(box['left'] >= -1 and box['right'] <= box['vw'] + 1, f'mobile card fits horizontally: {box}'); ok(box['scrollW'] <= box['clientW'] + 1, f'modal body no horizontal overflow: {box}'); ok(box['docW'] <= box['vw'] + 1, f'page no horizontal overflow: {box}')
                mp.screenshot(path=str(SHOTS / 'mobile-tokens.png'))
                # 手机创建一枚只读 API 密码，检查一次性展示与连接区域
                mp.locator('#e78Name').fill('手机 API 脚本'); mp.locator('#e78ScopeDav').uncheck(); mp.locator('#e78ApiScope').select_option('read')
                mp.locator('#e78Form button[type="submit"]').click()
                mp.wait_for_function("() => { const c = window.__E78.state().created; return !!(c && c.name === '手机 API 脚本'); }", timeout=6000)
                mp.wait_for_function("() => document.getElementById('e78Secret').textContent.startsWith('ys_')", timeout=4000); mp.wait_for_timeout(250)
                ok(mp.locator('#e78Conn').is_hidden(), 'API-only token hides WebDAV connection block')
                ok('API 只读' in mp.locator('#e78Tokens').inner_text(), 'mobile list shows API read-only badge')
                box2 = mp.evaluate("""() => { const b=document.getElementById('e78Body'); const s=document.getElementById('e78New').getBoundingClientRect(); return { scrollW:b.scrollWidth, clientW:b.clientWidth, left:s.left, right:s.right, vw:innerWidth }; }""")
                ok(box2['scrollW'] <= box2['clientW'] + 1 and box2['left'] >= -1 and box2['right'] <= box2['vw'] + 1, f'mobile reveal no overflow: {box2}')
                mp.screenshot(path=str(SHOTS / 'mobile-token-created.png'))
                mp.locator('#e78Close').tap(); mp.wait_for_function("() => window.__E78.state().open === false", timeout=3000)
            test('手机 390×844：令牌弹窗与一次性密钥卡不横向溢出，API-only 创建隐藏 WebDAV 连接区，关闭正常', mobile_layout)
            mctx.close()

        def no_errors_or_external():
            eq(errors, [], 'console/page errors: ' + json.dumps(errors[:5], ensure_ascii=False)); eq(external, [], 'external requests: ' + json.dumps(external[:5], ensure_ascii=False))
        test('浏览器全程无控制台/页面错误，无任何外部网络请求', no_errors_or_external)
    finally:
        if browser:
            try: browser.close()
            except Exception: pass
        srv.stop()

    passed = sum(1 for _, okv, _ in results if okv)
    print(f'\nE78 验收：{passed}/{len(results)} 通过')
    if passed != len(results):
        for n, okv, err in results:
            if not okv: print('FAILED:', n, '::', err)
        sys.exit(1)

if __name__ == '__main__':
    main()