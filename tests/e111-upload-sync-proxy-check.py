#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E111 前端并发冲突与反向代理下上传/下载复核（隔离临时数据/随机端口）。
运行：python3 tests/e111-upload-sync-proxy-check.py
覆盖：
  1. 秒传 If-Match：陈旧 ETag 返回 409 UPLOAD_CONFLICT 且不改写目标；新鲜 ETag 秒传并返回 etag/revision；
  2. E16 前端元数据同步：PATCH 携带 If-Match、成功后回写 etag/revision；并发修改触发 SYNC_CONFLICT 并保留冲突副本；
  3. E16 前端上传：秒传/分片初始化携带 If-Match，409 刷新当前版本并明确提示、重试成功；上传/秒传成功回写 hasContent/size/etag/revision；
  4. 真实本地 HTTP 反向代理（Host 改写为内部地址 + 公网 Origin trustedOrigins）：大文件分片上传、中断续传、Range 下载与冲突保护。
"""
import base64, hashlib, http.client as httpclient, json, os, shutil, socket, subprocess, sys, threading, time, urllib.error, urllib.request, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / '.tasks' / 'e111-upload-sync-proxy'
SHOTS.mkdir(parents=True, exist_ok=True)
CHROMIUM = '/usr/local/bin/chromium'
results = []
PUBLIC_ORIGIN = 'https://proxy.example.test'


def ok(cond, msg=''):
    if not cond: raise AssertionError(msg or 'assertion failed')


def eq(a, b, msg=''):
    if a != b: raise AssertionError(f'{msg}: got {a!r}, expected {b!r}')


def test(name, fn):
    try:
        fn(); results.append((name, True, '')); print('✓ ' + name)
    except Exception as e:
        results.append((name, False, str(e))); print('✗ ' + name + '\n  ' + str(e).splitlines()[0])
        import traceback; traceback.print_exc(limit=8)


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


class Server:
    def __init__(self, name):
        self.name = name
        self.token = 'e111-token-' + uuid.uuid4().hex
        self.tmp = ROOT / ('.tmp-e111-' + name + '-' + str(os.getpid()))
        self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'
        self.proc = None; self.port = 0; self.base = ''

    def start(self, trusted=None):
        self.port = free_port(); self.base = f'http://127.0.0.1:{self.port}'
        self.tmp.mkdir(parents=True, exist_ok=True)
        cfg = {'port': self.port, 'host': '127.0.0.1', 'accessMode': 'account', 'dataDir': str(self.data),
               'token': self.token, 'serveStatic': True, 'injectToken': False, 'quotaGB': 0.3,
               'maxFileGB': 0.1, 'zipLimitGB': 0.2, 'downloadCacheGB': 0.5, 'versionMaxCount': 3,
               'trashRetentionDays': 30, 'searchIndexMaxBytes': 512 * 1024, 'activityMaxEntries': 160}
        if trusted: cfg['trustedOrigins'] = trusted
        self.cfg.write_text(json.dumps(cfg, ensure_ascii=False, indent=2))
        env = dict(os.environ); env.update({'PORT': str(self.port), 'HOST': '127.0.0.1',
            'YUNSHU_CONFIG': str(self.cfg), 'YUNSHU_TOKEN': self.token,
            'YUNSHU_ACCESS_MODE': 'account', 'DATA_DIR': str(self.data), 'YUNSHU_SESSION_HOURS': '2'})
        env.pop('YUNSHU_TRUSTED_ORIGINS', None)
        self.log = open(SHOTS / ('server-' + self.name + '.log'), 'ab')
        self.proc = subprocess.Popen(['node', 'server.js'], cwd=str(ROOT), env=env, stdout=self.log, stderr=self.log)
        for _ in range(160):
            try:
                with urllib.request.urlopen(self.base + '/health', timeout=1) as r:
                    if r.status == 200: return
            except Exception: time.sleep(0.1)
        raise RuntimeError('server not healthy: ' + self.name)

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try: self.proc.wait(timeout=4)
            except subprocess.TimeoutExpired: self.proc.kill(); self.proc.wait(timeout=2)
        self.proc = None
        shutil.rmtree(self.tmp, ignore_errors=True)


class Proxy:
    """本地反向代理：模拟平台把 Host 改写为内部地址，同时浏览器仍用公网 Origin。"""
    def __init__(self, target_port):
        self.target_port = target_port
        self.port = free_port()
        self.base = f'http://127.0.0.1:{self.port}'
        outer = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'
            def log_message(self, *a): pass
            def _forward(self):
                ln = int(self.headers.get('Content-Length') or 0)
                body = self.rfile.read(ln) if ln else None
                hdrs = {}
                for k, v in self.headers.items():
                    if k.lower() in ('host', 'connection', 'proxy-connection', 'keep-alive', 'transfer-encoding', 'content-length'):
                        continue
                    hdrs[k] = v
                hdrs['Host'] = f'127.0.0.1:{outer.target_port}'
                hdrs['X-Forwarded-Host'] = PUBLIC_ORIGIN.split('://', 1)[1]
                hdrs['X-Forwarded-Proto'] = 'https'
                if body is not None: hdrs['Content-Length'] = str(len(body))
                conn = httpclient.HTTPConnection('127.0.0.1', outer.target_port, timeout=60)
                conn.request(self.command, self.path, body=body, headers=hdrs)
                resp = conn.getresponse(); data = resp.read()
                self.send_response_only(resp.status, resp.reason)
                orig_cl = None
                for k, v in resp.getheaders():
                    if k.lower() == 'content-length':
                        orig_cl = v; continue
                    if k.lower() in ('connection', 'transfer-encoding'):
                        continue
                    self.send_header(k, v)
                if orig_cl is not None:
                    self.send_header('Content-Length', orig_cl)
                elif self.command != 'HEAD':
                    self.send_header('Content-Length', str(len(data)))
                self.send_header('Connection', 'close')
                self.close_connection = True
                self.end_headers()
                if self.command != 'HEAD': self.wfile.write(data)
                conn.close()
            do_GET = do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = _forward

        self.srv = ThreadingHTTPServer(('127.0.0.1', self.port), Handler)
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
    def start(self): self.thread.start()
    def stop(self):
        self.srv.shutdown(); self.srv.server_close()


def http(base, method, path, body=None, raw=None, headers=None, cookie=None, timeout=60):
    hd = dict(headers or {})
    if cookie: hd['Cookie'] = cookie
    data = raw
    if body is not None:
        hd.setdefault('Content-Type', 'application/json'); data = json.dumps(body).encode('utf-8')
    req = urllib.request.Request(base + path, data=data, headers=hd, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers)


def japi(base, method, path, body=None, raw=None, headers=None, cookie=None, timeout=60):
    st, data, h = http(base, method, path, body=body, raw=raw, headers=headers, cookie=cookie, timeout=timeout)
    try: j = json.loads(data.decode('utf-8') or '{}')
    except Exception: j = {'_raw': data[:300].decode('utf-8', 'replace')}
    return st, j, h


def local_hdrs(base):
    return {'Origin': base, 'Referer': base + '/', 'Sec-Fetch-Site': 'same-origin'}


def proxy_hdrs():
    return {'Origin': PUBLIC_ORIGIN, 'Referer': PUBLIC_ORIGIN + '/', 'Sec-Fetch-Site': 'same-origin'}



def login_admin_with_token(srv, base=None):
    base = base or srv.base
    st, j, h = japi(base, 'POST', '/auth/login', {'user': 'admin', 'token': srv.token}, headers=local_hdrs(base))
    eq(st, 200, f'admin login {st} {j}')
    sc = h.get('Set-Cookie', '').split(';')[0]
    ok(sc, 'admin cookie')
    return sc


def new_id(): return 'f' + uuid.uuid4().hex[:12]


def create_item(base, cookie, name, kind='code', mime='text/plain', headers=None):
    iid = new_id()
    hd = local_hdrs(base) if headers is None else headers
    st, j, _ = japi(base, 'POST', '/files', {'id': iid, 'name': name, 'kind': kind, 'size': 0, 'parent': 'root', 'mime': mime}, cookie=cookie, headers=hd)
    ok(st in (200, 201), f'create {name}: {st} {j}')
    return iid, j


def init_upload(base, cookie, iid, content, part_size=None, parts=1, headers=None, fingerprint=True):
    body = {'size': len(content), 'parts': parts, 'mime': 'text/plain'}
    if part_size is not None: body['partSize'] = part_size
    if fingerprint: body['fingerprint'] = hashlib.sha256(content).hexdigest()
    hd = local_hdrs(base) if headers is None else headers
    return japi(base, 'POST', f'/files/{iid}/uploads', body, cookie=cookie, headers=hd)


def upload_simple(base, cookie, iid, content, headers=None):
    st, j, _ = init_upload(base, cookie, iid, content, headers=headers)
    ok(st in (200, 201), f'init upload {iid}: {st} {j}')
    hd = local_hdrs(base) if headers is None else dict(headers)
    hd['Content-Type'] = 'application/octet-stream'
    st, _, _ = http(base, 'PUT', f'/uploads/{iid}/parts/0', raw=content, headers=hd, cookie=cookie)
    eq(st, 204, f'put part {iid}')
    st, comp, _ = japi(base, 'POST', f'/uploads/{iid}/complete', {}, cookie=cookie, headers=(local_hdrs(base) if headers is None else headers))
    eq(st, 200, f'complete upload {iid}: {st} {comp}')
    return comp


def create_content(base, cookie, name, content, headers=None):
    iid, item = create_item(base, cookie, name, headers=headers)
    upload_simple(base, cookie, iid, content, headers=headers)
    return iid


def list_files(base, cookie, headers=None):
    st, j, _ = japi(base, 'GET', '/files', cookie=cookie, headers=(local_hdrs(base) if headers is None else headers))
    eq(st, 200, f'list files {st}')
    return j.get('items', j) if isinstance(j, dict) else j


def get_item(base, cookie, iid, headers=None):
    st, j, _ = japi(base, 'GET', '/files', cookie=cookie, headers=(local_hdrs(base) if headers is None else headers))
    eq(st, 200, 'list for item')
    items = j.get('items', j) if isinstance(j, dict) else j
    x = next((x for x in items if x.get('id') == iid), None)
    ok(x is not None, f'item {iid} present')
    return x


def patch_item(base, cookie, iid, body, headers=None, if_match=None):
    hd = dict(local_hdrs(base) if headers is None else headers)
    if if_match: hd['If-Match'] = if_match
    return japi(base, 'PATCH', f'/files/{iid}', body, cookie=cookie, headers=hd)


def content_get(base, cookie, iid, headers=None):
    hd = dict(local_hdrs(base) if headers is None else headers)
    return http(base, 'GET', f'/files/{iid}/content?download=1', cookie=cookie, headers=hd)


def wait_hash_dedup(base, cookie, sha, size, headers=None, timeout=6):
    end = time.time() + timeout
    probe, _ = create_item(base, cookie, 'e111-dedup-probe-' + uuid.uuid4().hex[:6] + '.txt', headers=headers)
    hd = local_hdrs(base) if headers is None else headers
    while time.time() < end:
        st, j, _ = japi(base, 'POST', '/uploads/check', {'sha256': sha, 'size': size, 'targetId': probe}, cookie=cookie, headers=hd)
        if st == 200 and j.get('deduped'): return
        time.sleep(0.1)
    raise AssertionError('hash index not ready in time')


def browser_cookie_context(pw, base, cookie):
    browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])
    ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
    name, value = cookie.split('=', 1)
    ctx.add_cookies([{'name': name, 'value': value, 'url': base}])
    return browser, ctx


def open_page(ctx, base):
    pg = ctx.new_page()
    page_errors = []
    pg.on('pageerror', lambda e: page_errors.append(str(e)))
    pg.goto(base + '/', wait_until='domcontentloaded', timeout=30000)
    pg.wait_for_function("() => typeof DB !== 'undefined' && typeof e10Sync === 'function'", timeout=15000)
    pg.wait_for_timeout(900)
    return pg, page_errors


def main():
    # ── 1. 秒传 If-Match 与响应元数据 ─────────────────────────
    s1 = Server('dedup'); s1.start()
    def group_dedup_ifmatch():
        c = login_admin_with_token(s1)
        A = ('E111 shared content ' + 'x' * 40000).encode()
        B = ('E111 target old content ' + 'y' * 30000).encode()
        src = create_content(s1.base, c, '秒传源.txt', A)
        tgt = create_content(s1.base, c, '秒传目标.txt', B)
        wait_hash_dedup(s1.base, c, hashlib.sha256(A).hexdigest(), len(A))
        cur = get_item(s1.base, c, tgt)
        stale = cur['etag']
        st, renamed, _ = patch_item(s1.base, c, tgt, {'name': '秒传目标-云端.txt'}, if_match=stale)
        eq(st, 200, f'rename target {st} {renamed}')
        fresh = renamed['etag']; ok(fresh != stale, 'etag must change after PATCH')
        # 陈旧 If-Match：409 UPLOAD_CONFLICT，目标内容/版本不变
        st, j, _ = japi(s1.base, 'POST', '/uploads/check', {'sha256': hashlib.sha256(A).hexdigest(), 'size': len(A), 'targetId': tgt},
                        cookie=c, headers={**local_hdrs(s1.base), 'If-Match': stale})
        eq(st, 409, f'stale dedup status {st} {j}')
        eq(j.get('code'), 'UPLOAD_CONFLICT', 'dedup conflict code')
        eq((j.get('current') or {}).get('etag'), fresh, 'conflict returns current etag')
        eq((j.get('current') or {}).get('name'), '秒传目标-云端.txt', 'conflict returns current name')
        st, raw, _ = content_get(s1.base, c, tgt)
        eq(st, 200, 'target content readable'); eq(raw, B, 'stale dedup must not overwrite target')
        eq(get_item(s1.base, c, tgt).get('etag'), fresh, 'stale dedup must not bump target rev')
        # 新鲜 If-Match：秒传成功并返回 etag/revision
        st, j, h = japi(s1.base, 'POST', '/uploads/check', {'sha256': hashlib.sha256(A).hexdigest(), 'size': len(A), 'targetId': tgt},
                        cookie=c, headers={**local_hdrs(s1.base), 'If-Match': fresh})
        eq(st, 200, f'fresh dedup {st} {j}')
        ok(j.get('deduped') is True, 'fresh dedup hit')
        now = get_item(s1.base, c, tgt)
        ok(j.get('etag') and j.get('etag') == now.get('etag'), f'dedup response etag {j.get("etag")} vs {now.get("etag")}')
        eq(j.get('revision'), now.get('revision'), 'dedup response revision')
        eq(content_get(s1.base, c, tgt)[1], A, 'fresh dedup wrote source content')
        # 无 If-Match 仍兼容旧客户端
        tgt2 = create_content(s1.base, c, '秒传旧客户端.txt', B)
        st, j, _ = japi(s1.base, 'POST', '/uploads/check', {'sha256': hashlib.sha256(A).hexdigest(), 'size': len(A), 'targetId': tgt2}, cookie=c, headers=local_hdrs(s1.base))
        eq(st, 200, 'legacy dedup no If-Match'); ok(j.get('deduped') is True, 'legacy dedup hit')
        # 分片初始化陈旧 If-Match 同样拒绝
        cur2 = get_item(s1.base, c, tgt2); stale2 = cur2['etag']
        rn = patch_item(s1.base, c, tgt2, {'name': '秒传旧客户端-云端.txt'}, if_match=stale2)[1]
        st, j, _ = init_upload(s1.base, c, tgt2, B, headers={**local_hdrs(s1.base), 'If-Match': stale2})
        eq(st, 409, f'stale init status {st} {j}'); eq(j.get('code'), 'UPLOAD_CONFLICT', 'init conflict code')
        eq((j.get('current') or {}).get('etag'), rn['etag'], 'init conflict current etag')
    try: test('1 秒传 If-Match 冲突保护与 etag/revision 回传', group_dedup_ifmatch)
    finally: s1.stop()

    # ── 2/3. E16 前端并发同步与上传冲突 ──────────────────────
    s2 = Server('browser'); s2.start()
    try:
        from playwright.sync_api import sync_playwright
        c2 = login_admin_with_token(s2)
        seed_content = ('sync seed ' + 'a' * 1000).encode()
        sync_id = create_content(s2.base, c2, '并发同步.txt', seed_content)
        dedup_src_content = ('dedup source ' + 's' * 60000).encode()
        dedup_src = create_content(s2.base, c2, '前端秒传源.txt', dedup_src_content)
        dedup_old = ('dedup target old ' + 'o' * 20000).encode()
        dedup_tgt = create_content(s2.base, c2, '前端秒传目标.txt', dedup_old)
        wait_hash_dedup(s2.base, c2, hashlib.sha256(dedup_src_content).hexdigest(), len(dedup_src_content))
        chunk_old = b'chunk target old content'
        chunk_id = create_content(s2.base, c2, '前端分片目标.txt', chunk_old)

        with sync_playwright() as pw:
            browser, ctx = browser_cookie_context(pw, s2.base, c2)
            pg, page_errors = open_page(ctx, s2.base)
            pg.wait_for_function("() => document.body.innerText.includes('并发同步.txt') && document.body.innerText.includes('前端秒传目标.txt')", timeout=15000)

            def group_sync():
                # 正常 PATCH 后回写 etag：连续两次改名都应成功且不产生冲突副本
                info0 = pg.evaluate("() => { const x=DB.find(i=>i.name==='并发同步.txt'); return x ? {id:x.id,etag:x.etag} : null; }")
                ok(info0 and info0['etag'], f'browser loaded etag {info0}')
                pg.evaluate("() => { const x=DB.find(i=>i.id===%r); x.name='前端第一次改名.txt'; persist(); }" % sync_id)
                pg.wait_for_function("() => { const x=DB.find(i=>i.id===%r); return x && x.name==='前端第一次改名.txt' && window.__e111_check === undefined; }" % sync_id)
                # 轮询直到服务端改名且浏览器回写 etag
                end = time.time() + 8
                while time.time() < end:
                    srv_item = get_item(s2.base, c2, sync_id)
                    br = pg.evaluate("() => { const x=DB.find(i=>i.id===%r); return {etag:x.etag, name:x.name}; }" % sync_id)
                    if srv_item.get('name') == '前端第一次改名.txt' and br.get('etag') == srv_item.get('etag'): break
                    time.sleep(0.15)
                srv_item = get_item(s2.base, c2, sync_id)
                eq(srv_item.get('name'), '前端第一次改名.txt', 'first rename server name')
                br = pg.evaluate("() => { const x=DB.find(i=>i.id===%r); return {etag:x.etag, name:x.name}; }" % sync_id)
                eq(br.get('etag'), srv_item.get('etag'), 'frontend must write back etag after PATCH')
                # 第二次立即改名：若 etag 未回写会被误判冲突并产生副本
                pg.evaluate("() => { const x=DB.find(i=>i.id===%r); x.name='前端第二次改名.txt'; persist(); }" % sync_id)
                end = time.time() + 8
                while time.time() < end:
                    if get_item(s2.base, c2, sync_id).get('name') == '前端第二次改名.txt': break
                    time.sleep(0.15)
                eq(get_item(s2.base, c2, sync_id).get('name'), '前端第二次改名.txt', 'second rename server name')
                names = [x['name'] for x in list_files(s2.base, c2)]
                ok(not any('冲突副本' in n for n in names), f'normal consecutive rename must not create conflict copies: {names}')
                # 并发：服务端先改名，浏览器用旧 etag PATCH -> 409 SYNC_CONFLICT + 自动保留副本
                cur = get_item(s2.base, c2, sync_id)
                st, rn, _ = patch_item(s2.base, c2, sync_id, {'name': '服务端并发改名.txt'}, if_match=cur['etag'])
                eq(st, 200, 'server concurrent rename')
                pg.evaluate("() => { const x=DB.find(i=>i.id===%r); x.name='浏览器并发改名.txt'; persist(); }" % sync_id)
                pg.wait_for_function("() => (document.getElementById('toasts')||{}).textContent.includes('冲突副本')", timeout=10000)
                end = time.time() + 8
                while time.time() < end:
                    files = list_files(s2.base, c2)
                    if any('冲突副本' in x['name'] for x in files): break
                    time.sleep(0.15)
                files = list_files(s2.base, c2)
                orig = next(x for x in files if x['id'] == sync_id)
                eq(orig.get('name'), '服务端并发改名.txt', 'conflict must keep server current name')
                copies = [x for x in files if '冲突副本' in x['name']]
                ok(len(copies) == 1, f'expected one conflict copy, got {[x["name"] for x in files]}')
                br = pg.evaluate("() => { const x=DB.find(i=>i.id===%r); return {etag:x.etag,name:x.name,db:DB.filter(i=>i.name.includes('冲突副本')).length}; }" % sync_id)
                eq(br['name'], '服务端并发改名.txt', 'browser object refreshed to server current')
                eq(br['etag'], orig['etag'], 'browser etag refreshed from conflict current')
                eq(br['db'], 1, 'browser DB contains conflict copy')
            test('2 E16 同步 PATCH If-Match/etag 回写与 SYNC_CONFLICT 冲突副本', group_sync)

            def group_upload():
                # (a) 秒传冲突：陈旧 etag 的 dedup 必须被 409 拦截，前端刷新 etag 后重试成功
                # 先让浏览器加载到旧 etag
                pg.evaluate("() => e10Pull ? e10Pull().then(()=>true) : true")
                pg.wait_for_timeout(500)
                cur = get_item(s2.base, c2, dedup_tgt)
                st, rn, _ = patch_item(s2.base, c2, dedup_tgt, {'name': '前端秒传目标-云端.txt'}, if_match=cur['etag'])
                eq(st, 200, 'server rename dedup target')
                ok(get_item(s2.base, c2, dedup_tgt)['etag'] != cur['etag'], 'server etag bumped')
                res = pg.evaluate("""async (id) => {
                  const x = DB.find(i => i.id === id);
                  const before = { etag:x.etag, name:x.name };
                  const r = await fetch('/api/files/' + encodeURIComponent(id) + '/content?token=' + encodeURIComponent((window.YUNSHU_TOKEN||''))).catch(()=>null);
                  return before;
                }""", dedup_tgt)
                # 用页面内 Blob 作为本地待上传内容，并保留浏览器当前陈旧 etag
                pg.evaluate("""(id) => {
                  const x = DB.find(i => i.id === id);
                  x.blobUrl = URL.createObjectURL(new Blob(['dedup source ' + 's'.repeat(60000)], {type:'text/plain'}));
                }""", dedup_tgt)
                toast_before = pg.locator('#toasts').inner_text()
                pg.evaluate("""(id) => { const x=DB.find(i=>i.id===id); window.__e111UploadErr = null; e10Upload(x).catch(e => { window.__e111UploadErr = { status:e.e10Status, code:e.data && e.data.code }; }); }""", dedup_tgt)
                pg.wait_for_function("() => window.__e111UploadErr !== null", timeout=10000)
                err = pg.evaluate("() => window.__e111UploadErr")
                eq(err and err.get('status'), 409, f'dedup stale upload must 409: {err}')
                eq(err and err.get('code'), 'UPLOAD_CONFLICT', 'dedup stale code')
                eq(content_get(s2.base, c2, dedup_tgt)[1], dedup_old, 'frontend stale dedup must not overwrite server content')
                br = pg.evaluate("() => { const x=DB.find(i=>i.id===%r); return {etag:x.etag, name:x.name}; }" % dedup_tgt)
                srv = get_item(s2.base, c2, dedup_tgt)
                eq(br['name'], '前端秒传目标-云端.txt', 'frontend refreshed name after dedup conflict')
                eq(br['etag'], srv['etag'], 'frontend refreshed etag after dedup conflict')
                ok('已刷新版本信息' in pg.locator('#toasts').inner_text(), 'conflict toast shown')
                # 重试成功：秒传并回写 etag/revision/hasContent/size
                pg.evaluate("""async (id) => { const x=DB.find(i=>i.id===id); await e10Upload(x); }""", dedup_tgt)
                eq(content_get(s2.base, c2, dedup_tgt)[1], dedup_src_content, 'retry dedup wrote source content')
                srv = get_item(s2.base, c2, dedup_tgt)
                br = pg.evaluate("() => { const x=DB.find(i=>i.id===%r); return {etag:x.etag,revision:x.revision,hasContent:x.hasContent,size:x.size}; }" % dedup_tgt)
                eq(br['etag'], srv['etag'], 'dedup success writes back etag')
                eq(br['revision'], srv['revision'], 'dedup success writes back revision')
                eq(br['hasContent'], True, 'dedup success sets hasContent')
                eq(br['size'], len(dedup_src_content), 'dedup success sets size')

                # (b) 分片上传：陈旧 etag 冲突 -> 刷新提示 -> 重试成功 -> 回写 etag/size/hasContent -> 可继续改名
                pg.evaluate("() => e10Pull ? e10Pull().then(()=>true) : true")
                pg.wait_for_timeout(400)
                cur = get_item(s2.base, c2, chunk_id)
                st, rn, _ = patch_item(s2.base, c2, chunk_id, {'name': '前端分片目标-云端.txt'}, if_match=cur['etag'])
                eq(st, 200, 'server rename chunk target')
                blob_data = os.urandom(1100 * 1024 + 137)
                local = Path(SHOTS / 'chunk-input.bin'); local.write_bytes(blob_data)
                b64 = base64.b64encode(blob_data).decode()
                pg.evaluate("""([id, b64]) => {
                  const bin = atob(b64); const bytes = new Uint8Array(bin.length);
                  for (let i=0;i<bin.length;i++) bytes[i]=bin.charCodeAt(i);
                  const x = DB.find(i => i.id === id);
                  x.blobUrl = URL.createObjectURL(new Blob([bytes], {type:'application/octet-stream'}));
                }""", [chunk_id, b64])
                pg.evaluate("""(id) => { const x=DB.find(i=>i.id===id); window.__e111UploadErr = null; e10Upload(x).catch(e => { window.__e111UploadErr = { status:e.e10Status, code:e.data && e.data.code }; }); }""", chunk_id)
                pg.wait_for_function("() => window.__e111UploadErr !== null", timeout=10000)
                err = pg.evaluate("() => window.__e111UploadErr")
                eq(err and err.get('status'), 409, f'chunk stale init must 409: {err}')
                eq(err and err.get('code'), 'UPLOAD_CONFLICT', 'chunk stale code')
                eq(content_get(s2.base, c2, chunk_id)[1], chunk_old, 'stale chunk upload must not overwrite server')
                br = pg.evaluate("() => { const x=DB.find(i=>i.id===%r); return {etag:x.etag, name:x.name}; }" % chunk_id)
                srv = get_item(s2.base, c2, chunk_id)
                eq(br['etag'], srv['etag'], 'frontend refreshed etag after upload conflict')
                eq(br['name'], '前端分片目标-云端.txt', 'frontend refreshed name after upload conflict')
                # 重试分片上传成功（模拟用户保留本地待传文件后重试）
                pg.evaluate("""([id, b64]) => {
                  const bin = atob(b64); const bytes = new Uint8Array(bin.length);
                  for (let i=0;i<bin.length;i++) bytes[i]=bin.charCodeAt(i);
                  const x = DB.find(i => i.id === id);
                  x.blobUrl = URL.createObjectURL(new Blob([bytes], {type:'application/octet-stream'}));
                }""", [chunk_id, b64])
                pg.evaluate("""async (id) => { const x=DB.find(i=>i.id===id); await e10Upload(x); }""", chunk_id)
                st_debug, raw_debug, _ = content_get(s2.base, c2, chunk_id)
                eq(hashlib.sha256(raw_debug).hexdigest(), hashlib.sha256(blob_data).hexdigest(), 'retry chunk upload content sha len=' + str(len(raw_debug)))
                srv = get_item(s2.base, c2, chunk_id)
                br = pg.evaluate("() => { const x=DB.find(i=>i.id===%r); return {etag:x.etag,revision:x.revision,hasContent:x.hasContent,size:x.size}; }" % chunk_id)
                eq(br['etag'], srv['etag'], 'chunk success writes back etag')
                eq(br['revision'], srv['revision'], 'chunk success writes back revision')
                eq(br['hasContent'], True, 'chunk success sets hasContent')
                eq(br['size'], len(blob_data), 'chunk success sets size')
                # 上传完成后立即改名：使用 complete 回写的新 etag，不应冲突
                pg.evaluate("() => { const x=DB.find(i=>i.id===%r); x.name='前端分片目标-上传后改名.txt'; persist(); }" % chunk_id)
                end = time.time() + 8
                while time.time() < end:
                    if get_item(s2.base, c2, chunk_id).get('name') == '前端分片目标-上传后改名.txt': break
                    time.sleep(0.15)
                eq(get_item(s2.base, c2, chunk_id).get('name'), '前端分片目标-上传后改名.txt', 'rename after upload succeeds')
                srv_after = get_item(s2.base, c2, chunk_id)
                leaked = [k for k in srv_after.keys() if k.startswith('_')]
                eq(leaked, [], f'client runtime fields must not leak to server: {leaked}')
                names = [x['name'] for x in list_files(s2.base, c2)]
                ok(sum(1 for n in names if '冲突副本' in n) == 1, f'no extra conflict copies expected: {names}')
            test('3 E16 上传/秒传 If-Match、409 刷新重试与成功元数据回写', group_upload)
            eq(page_errors, [], f'browser page errors: {page_errors}')
            browser.close()
    finally:
        s2.stop()

    # ── 4. 真实本地反向代理：大文件分片、续传与 Range 下载 ──
    s3 = Server('proxy'); s3.start(trusted=[PUBLIC_ORIGIN])
    px = Proxy(s3.port); px.start()
    def group_proxy():
        c = login_admin_with_token(s3, px.base)
        PH = proxy_hdrs()
        # 带公网 Origin 的 PATCH 穿过改写 Host 的代理应通过 CSRF（E109 trustedOrigins）
        p_id, p_created = create_item(px.base, c, '反代分片测试.bin', kind='file', mime='application/octet-stream', headers=PH)
        etag0 = get_item(px.base, c, p_id, headers=PH)['etag']
        st, rn, _ = patch_item(px.base, c, p_id, {'name': '反代分片测试-改名.bin'}, headers=PH, if_match=etag0)
        eq(st, 200, f'proxy PATCH with public Origin {st} {rn}')
        etag1 = rn['etag']
        data = os.urandom(2 * 1024 * 1024 + 12345)
        CH = 512 * 1024
        parts = (len(data) + CH - 1) // CH
        eq(parts, 5, 'part count')
        sha = hashlib.sha256(data).hexdigest()
        # 陈旧 If-Match 通过代理仍拒绝
        st, j, _ = init_upload(px.base, c, p_id, data, part_size=CH, parts=parts, headers={**PH, 'If-Match': etag0})
        eq(st, 409, f'proxy stale upload init {st} {j}'); eq(j.get('code'), 'UPLOAD_CONFLICT', 'proxy init conflict code')
        st, up, _ = init_upload(px.base, c, p_id, data, part_size=CH, parts=parts, headers={**PH, 'If-Match': etag1})
        ok(st in (200, 201), f'proxy init upload {st} {up}')
        # 先传 0/1 片，模拟中断后重新发起：服务端返回 received 并续传
        for idx in (0, 1):
            st, _, _ = http(px.base, 'PUT', f'/uploads/{p_id}/parts/{idx}', raw=data[idx*CH:(idx+1)*CH],
                            headers={**PH, 'Content-Type': 'application/octet-stream'}, cookie=c)
            eq(st, 204, f'proxy put part {idx}')
        st, up2, _ = init_upload(px.base, c, p_id, data, part_size=CH, parts=parts, headers={**PH, 'If-Match': etag1})
        eq(st, 200, f'proxy resume init {st} {up2}')
        ok(up2.get('resumed') is True, 'proxy resume flag')
        eq(sorted(up2.get('received') or []), [0, 1], 'proxy resume received parts')
        for idx in (2, 3, 4):
            st, _, _ = http(px.base, 'PUT', f'/uploads/{p_id}/parts/{idx}', raw=data[idx*CH:(idx+1)*CH],
                            headers={**PH, 'Content-Type': 'application/octet-stream'}, cookie=c)
            eq(st, 204, f'proxy put part {idx}')
        st, comp, _ = japi(px.base, 'POST', f'/uploads/{p_id}/complete', {}, cookie=c, headers=PH)
        eq(st, 200, f'proxy complete {st} {comp}')
        cur = get_item(px.base, c, p_id, headers=PH)
        eq(comp.get('etag'), cur['etag'], 'complete etag matches item')
        eq(comp.get('revision'), cur['revision'], 'complete revision matches item')
        # Range 下载经代理：精确切片
        start, end = 1048576, 2097151
        st, part, h = http(px.base, 'GET', f'/files/{p_id}/content?download=1',
                           headers={**PH, 'Range': f'bytes={start}-{end}'}, cookie=c)
        eq(st, 206, f'proxy range status {st}')
        eq(part, data[start:end+1], 'proxy range bytes exact')
        eq(h.get('Content-Range'), f'bytes {start}-{end}/{len(data)}', 'proxy range content-range')
        # HEAD + 完整下载校验
        st, _, hh = http(px.base, 'HEAD', f'/files/{p_id}/content?download=1', headers=PH, cookie=c)
        eq(st, 200, 'proxy HEAD status'); eq(int(hh.get('Content-Length') or -1), len(data), 'proxy HEAD length')
        st, full, _ = http(px.base, 'GET', f'/files/{p_id}/content?download=1', headers=PH, cookie=c)
        eq(st, 200, 'proxy full download'); eq(hashlib.sha256(full).hexdigest(), sha, 'proxy full download sha')
    try: test('4 反向代理(Host 改写+公网 Origin)下分片上传/续传/冲突保护/Range 下载', group_proxy)
    finally:
        px.stop(); s3.stop()

    passed = sum(1 for _, okk, _ in results if okk)
    print(f'\nE111: {passed}/{len(results)} 通过')
    for name, okk, err in results:
        if not okk: print('FAIL:', name, '-', err)
    return 0 if passed == len(results) else 1


if __name__ == '__main__':
    sys.exit(main())