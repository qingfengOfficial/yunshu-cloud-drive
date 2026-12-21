#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E112 待重试/暂停上传的本地文件与运行时状态在增量拉取后的保留验证（隔离临时数据/随机端口）。
运行：python3 tests/e112-pending-upload-pull-check.py
覆盖：
  1. 上传冲突 409 刷新后，服务端再次改名并触发 e10Pull：目标 DB 对象身份、本地 blobUrl 与 _e16Ctl 保留；
     不重建 blobUrl 直接重试，上传的是本地新内容而非被服务端旧内容替换。
  2. 暂停中的上传遇到远端改名，e10Pull 合并新元数据时保留同一对象、本地 blobUrl、_e16Paused/_e16Ctl；
     解除暂停后使用新 etag 直接续传完成，内容正确且不产生冲突副本。
"""
import hashlib, json, os, shutil, socket, subprocess, sys, time, urllib.error, urllib.request, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / '.tasks' / 'e112-pending-upload-pull'
SHOTS.mkdir(parents=True, exist_ok=True)
CHROMIUM = '/usr/local/bin/chromium'
results = []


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
        self.token = 'e112-token-' + uuid.uuid4().hex
        self.tmp = ROOT / ('.tmp-e112-' + name + '-' + str(os.getpid()))
        self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'
        self.proc = None; self.port = 0; self.base = ''

    def start(self):
        self.port = free_port(); self.base = f'http://127.0.0.1:{self.port}'
        self.tmp.mkdir(parents=True, exist_ok=True)
        cfg = {'port': self.port, 'host': '127.0.0.1', 'accessMode': 'account', 'dataDir': str(self.data),
               'token': self.token, 'serveStatic': True, 'injectToken': False, 'quotaGB': 0.3,
               'maxFileGB': 0.1, 'zipLimitGB': 0.2, 'downloadCacheGB': 0.5, 'versionMaxCount': 3,
               'trashRetentionDays': 30, 'searchIndexMaxBytes': 512 * 1024, 'activityMaxEntries': 160}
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


def japi(base, method, path, body=None, raw=None, headers=None, cookie=None):
    st, data, h = http(base, method, path, body=body, raw=raw, headers=headers, cookie=cookie)
    try: j = json.loads(data.decode('utf-8') or '{}')
    except Exception: j = {'_raw': data[:300].decode('utf-8', 'replace')}
    return st, j, h


def local_hdrs(base):
    return {'Origin': base, 'Referer': base + '/', 'Sec-Fetch-Site': 'same-origin'}


def login_admin(srv):
    st, j, h = japi(srv.base, 'POST', '/auth/login', {'user': 'admin', 'token': srv.token}, headers=local_hdrs(srv.base))
    eq(st, 200, f'admin login {st} {j}')
    sc = h.get('Set-Cookie', '').split(';')[0]
    ok(sc, 'admin cookie')
    return sc


def create_item(base, cookie, name, mime='text/plain'):
    iid = 'f' + uuid.uuid4().hex[:12]
    st, j, _ = japi(base, 'POST', '/files', {'id': iid, 'name': name, 'kind': 'code', 'size': 0, 'parent': 'root', 'mime': mime}, cookie=cookie, headers=local_hdrs(base))
    ok(st in (200, 201), f'create {name}: {st} {j}')
    return iid


def upload_simple(base, cookie, iid, content):
    st, j, _ = japi(base, 'POST', f'/files/{iid}/uploads',
                    {'size': len(content), 'parts': 1, 'mime': 'text/plain', 'fingerprint': hashlib.sha256(content).hexdigest()},
                    cookie=cookie, headers=local_hdrs(base))
    ok(st in (200, 201), f'init upload {iid}: {st} {j}')
    hd = local_hdrs(base); hd['Content-Type'] = 'application/octet-stream'
    st, _, _ = http(base, 'PUT', f'/uploads/{iid}/parts/0', raw=content, headers=hd, cookie=cookie)
    eq(st, 204, f'put part {iid}')
    st, comp, _ = japi(base, 'POST', f'/uploads/{iid}/complete', {}, cookie=cookie, headers=local_hdrs(base))
    eq(st, 200, f'complete upload {iid}: {st} {comp}')
    return comp


def create_content(base, cookie, name, content):
    iid = create_item(base, cookie, name)
    upload_simple(base, cookie, iid, content)
    return iid


def list_files(base, cookie):
    st, j, _ = japi(base, 'GET', '/files', cookie=cookie, headers=local_hdrs(base))
    eq(st, 200, f'list files {st}')
    return j.get('items', j) if isinstance(j, dict) else j


def get_item(base, cookie, iid):
    x = next((x for x in list_files(base, cookie) if x.get('id') == iid), None)
    ok(x is not None, f'item {iid} present')
    return x


def patch_name(base, cookie, iid, name):
    cur = get_item(base, cookie, iid)
    hd = local_hdrs(base); hd['If-Match'] = cur['etag']
    st, j, _ = japi(base, 'PATCH', f'/files/{iid}', {'name': name}, cookie=cookie, headers=hd)
    eq(st, 200, f'patch name {name}: {st} {j}')
    return j


def content_get(base, cookie, iid):
    return http(base, 'GET', f'/files/{iid}/content?download=1', cookie=cookie, headers=local_hdrs(base))


def open_browser(pw, base, cookie):
    browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])
    ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
    name, value = cookie.split('=', 1)
    ctx.add_cookies([{'name': name, 'value': value, 'url': base}])
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(base + '/', wait_until='domcontentloaded', timeout=30000)
    pg.wait_for_function("() => typeof DB !== 'undefined' && typeof e10Sync === 'function' && typeof e10Upload === 'function'", timeout=15000)
    pg.wait_for_timeout(900)
    return browser, pg, errs


def main():
    s = Server('browser'); s.start()
    try:
        from playwright.sync_api import sync_playwright
        c = login_admin(s)
        conflict_old = b'e112 conflict old content'
        conflict_id = create_content(s.base, c, 'E112 待重试冲突.txt', conflict_old)
        paused_old = b'e112 paused old content'
        paused_id = create_content(s.base, c, 'E112 暂停上传.txt', paused_old)
        new_conflict = os.urandom(70000 + 321)
        new_paused = os.urandom(80000 + 123)

        with sync_playwright() as pw:
            browser, pg, errs = open_browser(pw, s.base, c)
            pg.wait_for_function("() => document.body.innerText.includes('E112 待重试冲突.txt') && document.body.innerText.includes('E112 暂停上传.txt')", timeout=15000)

            def group_conflict_pull_retry():
                # 给浏览器目标挂本地待传 Blob（不改 etag），随后服务端改名制造 If-Match 409
                pg.evaluate("""(id) => {
                  const x = DB.find(i => i.id === id);
                  x.blobUrl = URL.createObjectURL(new Blob([new Uint8Array(%r)], {type:'application/octet-stream'}));
                  window.__e112Ref = x;
                  window.__e112Blob = x.blobUrl;
                }""" % list(new_conflict), conflict_id)
                ok(pg.evaluate("() => window.__e112Blob.startsWith('blob:')"), 'local blob url created')
                patch_name(s.base, c, conflict_id, 'E112 冲突第一次云端改名.txt')
                pg.evaluate("""(id) => { const x=DB.find(i=>i.id===id); window.__e112Err=null;
                  e10Upload(x).catch(e => { window.__e112Err = { status:e.e10Status, code:e.data && e.data.code }; }); }""", conflict_id)
                pg.wait_for_function("() => window.__e112Err !== null", timeout=10000)
                err = pg.evaluate("() => window.__e112Err")
                eq(err and err.get('status'), 409, f'stale upload must 409: {err}')
                eq(err and err.get('code'), 'UPLOAD_CONFLICT', 'stale upload code')
                # 409 刷新后，服务端再次改名并显式拉取：旧实现会把 DB 项替换成服务端对象（blobUrl=内容地址）
                patch_name(s.base, c, conflict_id, 'E112 冲突第二次云端改名.txt')
                pg.evaluate("() => e10Pull().then(() => true)")
                br = pg.evaluate("""(id) => { const x=DB.find(i=>i.id===id); return {
                  same: x === window.__e112Ref, blob: x && x.blobUrl, origBlob: window.__e112Blob,
                  name: x && x.name, etag: x && x.etag, hasCtl: !!(x && x._e16Ctl) }; }""", conflict_id)
                srv = get_item(s.base, c, conflict_id)
                eq(br['name'], 'E112 冲突第二次云端改名.txt', 'pull merges latest server name')
                eq(br['etag'], srv['etag'], 'pull merges latest server etag')
                ok(br['same'], 'pull must keep the same local DB object for pending upload')
                eq(br['blob'], br['origBlob'], 'pull must preserve local pending blobUrl')
                ok((br['blob'] or '').startswith('blob:'), f"pull kept server content URL instead of local blob: {br['blob']}")
                ok(br['hasCtl'], 'pull must preserve local upload control state')
                # 关键：不重建 blobUrl，直接用 DB 中当前对象重试，上传内容必须是本地新 Blob
                pg.evaluate("async (id) => { const x=DB.find(i=>i.id===id); await e10Upload(x); }", conflict_id)
                st, raw, _ = content_get(s.base, c, conflict_id)
                eq(st, 200, 'content after direct retry')
                eq(hashlib.sha256(raw).hexdigest(), hashlib.sha256(new_conflict).hexdigest(), 'direct retry must upload local new blob content')
                srv = get_item(s.base, c, conflict_id)
                br = pg.evaluate("""(id) => { const x=DB.find(i=>i.id===id); return {
                  same: x === window.__e112Ref, etag:x.etag, revision:x.revision, hasContent:x.hasContent, size:x.size }; }""", conflict_id)
                ok(br['same'], 'object identity preserved after retry')
                eq(br['etag'], srv['etag'], 'retry writes back etag')
                eq(br['revision'], srv['revision'], 'retry writes back revision')
                eq(br['hasContent'], True, 'retry sets hasContent')
                eq(br['size'], len(new_conflict), 'retry sets size')
                names = [x['name'] for x in list_files(s.base, c)]
                ok(not any('冲突副本' in n for n in names), f'direct retry should not create conflict copies: {names}')
            test('1 冲突刷新后 e10Pull 保留本地 blobUrl/对象与 _e16Ctl，无需重建 Blob 直接重试成功', group_conflict_pull_retry)

            def group_paused_pull_resume():
                # 挂本地 Blob 并暂停，让 e10Upload 停在 gate；随后服务端改名并拉取
                pg.evaluate("""(id) => {
                  const x = DB.find(i => i.id === id);
                  x.blobUrl = URL.createObjectURL(new Blob([new Uint8Array(%r)], {type:'application/octet-stream'}));
                  x._e16Paused = true;
                  window.__e112PausedRef = x;
                  window.__e112PausedBlob = x.blobUrl;
                  window.__e112PausedErr = null;
                  window.__e112PausedDone = false;
                  e10Upload(x).then(() => { window.__e112PausedDone = true; })
                    .catch(e => { window.__e112PausedErr = { status:e.e10Status, code:e.data && e.data.code, message:String(e && e.message) }; });
                }""" % list(new_paused), paused_id)
                pg.wait_for_function("""(id) => { const x=DB.find(i=>i.id===id); return !!(x && x._e16Ctl && x._e16Ctl.paused); }""", arg=paused_id, timeout=10000)
                patch_name(s.base, c, paused_id, 'E112 暂停期间云端改名.txt')
                pg.evaluate("() => e10Pull().then(() => true)")
                br = pg.evaluate("""(id) => { const x=DB.find(i=>i.id===id); return {
                  same: x === window.__e112PausedRef, blob: x && x.blobUrl, origBlob: window.__e112PausedBlob,
                  name: x && x.name, etag: x && x.etag,
                  paused: !!(x && x._e16Ctl && x._e16Ctl.paused), flag: !!(x && x._e16Paused) }; }""", paused_id)
                srv = get_item(s.base, c, paused_id)
                eq(br['name'], 'E112 暂停期间云端改名.txt', 'paused upload pull merged server name')
                eq(br['etag'], srv['etag'], 'paused upload pull merged server etag')
                ok(br['same'], 'paused upload pull must keep same object')
                eq(br['blob'], br['origBlob'], 'paused upload pull must keep local blobUrl')
                ok((br['blob'] or '').startswith('blob:'), 'paused upload local blob must not be replaced by content URL')
                ok(br['paused'] and br['flag'], 'paused upload control flags preserved')
                # 解除暂停：同一对象和 ctl 继续，使用合并后的新 etag 初始化上传并完成
                pg.evaluate("""(id) => { const x=DB.find(i=>i.id===id); x._e16Ctl.paused=false; x._e16Paused=false; }""", paused_id)
                end = time.time() + 15
                while time.time() < end:
                    done = pg.evaluate("() => ({done:window.__e112PausedDone, err:window.__e112PausedErr})")
                    if done['done'] or done['err']: break
                    time.sleep(0.15)
                state = pg.evaluate("() => ({done:window.__e112PausedDone, err:window.__e112PausedErr})")
                eq(state['err'], None, f"resumed upload error: {state['err']}")
                ok(state['done'], 'resumed upload should complete')
                st, raw, _ = content_get(s.base, c, paused_id)
                eq(st, 200, 'content after paused resume')
                eq(hashlib.sha256(raw).hexdigest(), hashlib.sha256(new_paused).hexdigest(), 'resumed upload must upload local new blob')
                srv = get_item(s.base, c, paused_id)
                br = pg.evaluate("""(id) => { const x=DB.find(i=>i.id===id); return {same:x===window.__e112PausedRef,etag:x.etag,revision:x.revision,hasContent:x.hasContent,size:x.size}; }""", paused_id)
                ok(br['same'], 'paused upload object identity preserved through completion')
                eq(br['etag'], srv['etag'], 'resumed upload writes back etag')
                eq(br['revision'], srv['revision'], 'resumed upload writes back revision')
                eq(br['hasContent'], True, 'resumed upload sets hasContent')
                eq(br['size'], len(new_paused), 'resumed upload sets size')
                names = [x['name'] for x in list_files(s.base, c)]
                ok(not any('冲突副本' in n for n in names), f'paused pull+resume should not create conflict copies: {names}')
            test('2 暂停上传期间远端改名+e10Pull 保留对象/blobUrl/_e16Ctl，解除暂停直接续传完成', group_paused_pull_resume)

            eq(errs, [], f'browser page errors: {errs}')
            browser.close()
    finally:
        s.stop()
    passed = sum(1 for _, okk, _ in results if okk)
    print(f'\nE112: {passed}/{len(results)} 通过')
    for name, okk, err in results:
        if not okk: print('FAIL:', name, '-', err)
    return 0 if passed == len(results) else 1


if __name__ == '__main__':
    sys.exit(main())