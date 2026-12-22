#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E113 上传失败恢复与完成后本地态收尾（隔离临时数据/随机端口）。
运行：python3 tests/e113-upload-recovery-lifecycle-check.py
覆盖：
  1. 上传完成后释放本地 blob: URL/_e43Restored；另一设备更新同一文件内容后 e10Pull，本地 blobUrl 切回服务端且读到远端新内容。
  2. 分片上传遇到可重试 500：服务端占位与本地记录保留，失败队列项留在队列并提供「重试」；解除故障后点击重试成功上传完整内容并清理快照。
  3. 可重试失败后刷新页面：E43 IndexedDB 快照恢复同一占位，自动续传完成，内容与字节一致，快照清除。
  4. 永久性 400 失败：删除服务端占位/本地记录时同步清理 IndexedDB 快照，不留幽灵任务。
"""
import hashlib, json, os, shutil, socket, subprocess, sys, time, urllib.error, urllib.request, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / '.tasks' / 'e113-upload-recovery-lifecycle'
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
        self.token = 'e113-token-' + uuid.uuid4().hex
        self.tmp = ROOT / ('.tmp-e113-' + name + '-' + str(os.getpid()))
        self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'
        self.proc = None; self.port = 0; self.base = ''

    def start(self):
        self.port = free_port(); self.base = f'http://127.0.0.1:{self.port}'
        self.tmp.mkdir(parents=True, exist_ok=True)
        cfg = {'port': self.port, 'host': '127.0.0.1', 'accessMode': 'account', 'dataDir': str(self.data),
               'token': self.token, 'serveStatic': True, 'injectToken': False, 'quotaGB': 0.4,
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


def find_item(base, cookie, name):
    return next((x for x in list_files(base, cookie) if x.get('name') == name), None)


def content_get(base, cookie, iid):
    return http(base, 'GET', f'/files/{iid}/content?download=1', cookie=cookie, headers=local_hdrs(base))


def wait_content(base, cookie, name, expected, timeout=15):
    end = time.time() + timeout
    last = None
    while time.time() < end:
        it = find_item(base, cookie, name)
        if it and it.get('hasContent'):
            st, raw, _ = content_get(base, cookie, it['id'])
            if st == 200 and raw == expected:
                return it
            last = (st, len(raw) if st == 200 else None)
        time.sleep(0.25)
    raise AssertionError(f'upload content not complete for {name}: last={last}')


def idb_rows(pg):
    return pg.evaluate("""async () => {
      const db = await new Promise((resolve, reject) => {
        const r = indexedDB.open('yunshu.uploads.v1', 1);
        r.onsuccess = () => resolve(r.result);
        r.onerror = () => reject(r.error || new Error('idb open failed'));
        r.onupgradeneeded = () => { if (!r.result.objectStoreNames.contains('files')) r.result.createObjectStore('files', {keyPath:'id'}); };
      });
      return await new Promise((resolve, reject) => {
        const tx = db.transaction('files', 'readonly'), req = tx.objectStore('files').getAll();
        req.onsuccess = () => resolve((req.result || []).map(r => ({id:r.id, name:r.name, size:r.size})));
        req.onerror = () => reject(req.error);
      });
    }""")


def open_browser(pw, base, cookie):
    browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])
    ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
    name, value = cookie.split('=', 1)
    ctx.add_cookies([{'name': name, 'value': value, 'url': base}])
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(base + '/', wait_until='domcontentloaded', timeout=30000)
    pg.wait_for_function("() => typeof DB !== 'undefined' && typeof e10Sync === 'function' && typeof e10Upload === 'function' && typeof enqueue === 'function'", timeout=15000)
    pg.wait_for_timeout(900)
    return browser, pg, errs


def enqueue_text_file(pg, name, unit, repeats):
    pg.evaluate("""([name, unit, repeats]) => {
      window.__e113File = new File([new TextEncoder().encode(unit.repeat(repeats))], name, {type:'application/octet-stream'});
      enqueue([window.__e113File], 'root');
    }""", [name, unit, repeats])


def queue_item_state(pg, name):
    return pg.evaluate("""(name) => {
      const el = [...document.querySelectorAll('#queueList .q-item')].find(e => e._name === name || (e._file && e._file.name === name));
      if (!el) return null;
      const b = el.querySelector('[data-pauseup]');
      return {state: el.dataset.e13sync || '', btn: b ? b.textContent.trim() : '', label: (el.querySelector('.qs') || {}).textContent || ''};
    }""", name)


def main():
    s = Server('browser'); s.start()
    try:
        from playwright.sync_api import sync_playwright
        c = login_admin(s)
        done_old = b'E113 original server content'
        done_id = create_content(s.base, c, 'E113 完成后远端更新.txt', done_old)
        unit = 'E113-retry-payload-'
        repeats = 30000
        retry_bytes = (unit * repeats).encode('ascii')

        with sync_playwright() as pw:
            browser, pg, errs = open_browser(pw, s.base, c)
            pg.wait_for_function("() => document.body.innerText.includes('E113 完成后远端更新.txt')", timeout=15000)

            def group_finalize_and_pull():
                local_text = 'E113 local uploaded version ' * 200
                pg.evaluate("""([id, text]) => {
                  const x = DB.find(i => i.id === id);
                  x.blobUrl = URL.createObjectURL(new Blob([text], {type:'text/plain'}));
                  x._e43Restored = true;
                  x._e16Paused = false;
                  window.__e113Ref = x;
                }""", [done_id, local_text])
                pg.evaluate("async (id) => { await e10Upload(DB.find(i => i.id === id)); }", done_id)
                br = pg.evaluate("""async (id) => {
                  const x = DB.find(i => i.id === id), txt = await (await fetch(x.blobUrl, {cache:'no-store'})).text();
                  return {same:x === window.__e113Ref, blob:x.blobUrl, expect:e10Content(id), flag:x._e43Restored,
                          paused:x._e16Paused, uploadId:x._uploadId, hasContent:x.hasContent, size:x.size, txt};
                }""", done_id)
                ok(br['same'], 'object identity remains for current page after upload')
                eq(br['hasContent'], True, 'upload completed sets hasContent')
                eq(br['size'], len(local_text.encode()), 'upload completed sets size')
                eq(br['flag'], None, f"completed upload must clear _e43Restored: {br['flag']}")
                eq(br['paused'], None, f"completed upload must clear _e16Paused: {br['paused']}")
                eq(br['uploadId'], None, f"completed upload must clear _uploadId: {br['uploadId']}")
                ok(not (br['blob'] or '').startswith('blob:'), f"completed upload must release local blob URL: {br['blob']}")
                eq(br['blob'], br['expect'], 'blobUrl switches to server content URL')
                eq(br['txt'], local_text, 'server content URL serves uploaded local content')
                # 另一设备更新同一文件内容，浏览器拉取后应切到远端新内容而不是继续持有旧本地 Blob
                remote_text = 'E113 newer content from another device ' * 120
                upload_simple(s.base, c, done_id, remote_text.encode())
                pg.evaluate("async () => { await e10Pull(); }")
                br2 = pg.evaluate("""async (id) => {
                  const x = DB.find(i => i.id === id), txt = await (await fetch(x.blobUrl, {cache:'no-store'})).text();
                  return {blob:x.blobUrl, size:x.size, flag:x._e43Restored, txt};
                }""", done_id)
                ok(not (br2['blob'] or '').startswith('blob:'), f"pull must not keep local blob after completion: {br2['blob']}")
                eq(br2['txt'], remote_text, 'pull after remote overwrite must surface remote new content')
                eq(br2['size'], len(remote_text.encode()), 'pull after remote overwrite updates size')
            test('1 上传完成释放本地 blob/恢复标记，远端更新后拉取读到新内容', group_finalize_and_pull)

            name_retry = 'E113 可重试失败重试.bin'
            def group_retry_in_page():
                def fail_part(route, request):
                    if request.method == 'PUT':
                        route.fulfill(status=500, content_type='application/json', body='{"error":"E113 simulated 500"}')
                    else:
                        route.continue_()
                pg.route('**/uploads/*/parts/*', fail_part)
                enqueue_text_file(pg, name_retry, unit, repeats)
                end = time.time() + 10
                while time.time() < end and not find_item(s.base, c, name_retry): time.sleep(0.15)
                it = find_item(s.base, c, name_retry)
                ok(it is not None, 'placeholder created on server')
                ok(not it.get('hasContent'), 'placeholder initially has no content')
                pg.wait_for_function("""(name) => {
                  const el = [...document.querySelectorAll('#queueList .q-item')].find(e => e._name === name);
                  return !!(el && el.dataset.e13sync === 'failed');
                }""", arg=name_retry, timeout=25000)
                pg.wait_for_timeout(1300)   # 越过 dismissQueueItem 的 900ms 检查
                eq(pg.locator('#queueList .q-item').filter(has_text=name_retry).count(), 1, 'exactly one queue item for the failed upload (no startup-restore duplicate)')
                st = queue_item_state(pg, name_retry)
                ok(st is not None, 'retryable failure must keep failed queue item for retry')
                eq(st['btn'], '重试', f"failed queue item button should be 重试: {st}")
                it = find_item(s.base, c, name_retry)
                ok(it is not None, 'retryable failure must keep server placeholder')
                ok(not it.get('hasContent'), 'placeholder stays contentless while pending')
                br = pg.evaluate("""(name) => {
                  const x = DB.find(i => i.name === name);
                  return x ? {blob:x.blobUrl, hasContent:!!x.hasContent} : null;
                }""", name_retry)
                ok(br is not None, 'retryable failure must keep local DB record')
                ok((br['blob'] or '').startswith('blob:'), f"local blobUrl kept for retry: {br}")
                rows = idb_rows(pg)
                ok(any(r['name'] == name_retry for r in rows), f'IndexedDB snapshot kept for retry: {rows}')
                # 解除故障后直接点击队列里的重试，不刷新页面
                pg.unroute('**/uploads/*/parts/*', fail_part)
                item = pg.locator('#queueList .q-item').filter(has_text=name_retry)
                item.locator('[data-pauseup]').click()
                done = wait_content(s.base, c, name_retry, retry_bytes, timeout=15)
                br = pg.evaluate("""(name) => {
                  const x = DB.find(i => i.name === name);
                  return {blob:x.blobUrl, hasContent:x.hasContent, size:x.size, flag:x._e43Restored, paused:x._e16Paused};
                }""", name_retry)
                eq(br['hasContent'], True, 'retry completes hasContent')
                eq(br['size'], len(retry_bytes), 'retry completes size')
                ok(not (br['blob'] or '').startswith('blob:'), f"retry success releases local blobUrl: {br['blob']}")
                eq(br['flag'], None, 'retry success clears _e43Restored')
                eq(br['paused'], None, 'retry success clears _e16Paused')
                pg.wait_for_timeout(1200)
                eq(queue_item_state(pg, name_retry), None, 'successful retry dismisses the queue item')
                rows = idb_rows(pg)
                ok(not any(r['name'] == name_retry for r in rows), f'retry success clears IndexedDB snapshot: {rows}')
            test('2 可重试失败保留占位/本地记录/快照与队列项，解除故障点击重试成功', group_retry_in_page)

            name_reload = 'E113 刷新恢复.bin'
            unit2 = 'E113-reload-payload-'
            reload_bytes = (unit2 * repeats).encode('ascii')
            def group_reload_restore():
                def fail_part2(route, request):
                    if request.method == 'PUT':
                        route.fulfill(status=500, content_type='application/json', body='{"error":"E113 simulated 500"}')
                    else:
                        route.continue_()
                pg.route('**/uploads/*/parts/*', fail_part2)
                enqueue_text_file(pg, name_reload, unit2, repeats)
                try:
                    pg.wait_for_function("""(name) => {
                      const el = [...document.querySelectorAll('#queueList .q-item')].find(e => e._name === name);
                      return !!(el && el.dataset.e13sync === 'failed');
                    }""", arg=name_reload, timeout=25000)
                except Exception:
                    print('DEBUG reload queue', pg.evaluate("() => [...document.querySelectorAll('#queueList .q-item')].map(e => ({name:e._name, state:e.dataset.e13sync, x:!!e._x}))"))
                    print('DEBUG reload server', [(x.get('name'), x.get('hasContent')) for x in list_files(s.base, c)])
                    print('DEBUG reload idb', idb_rows(pg))
                    raise
                pg.wait_for_timeout(1300)
                it = find_item(s.base, c, name_reload)
                ok(it is not None, 'reload case: placeholder kept before refresh')
                rows = idb_rows(pg)
                ok(any(r['name'] == name_reload for r in rows), 'reload case: snapshot saved')
                pg.unroute('**/uploads/*/parts/*', fail_part2)
                pg.reload(wait_until='domcontentloaded', timeout=30000)
                pg.wait_for_function("() => typeof DB !== 'undefined' && typeof e10Upload === 'function'", timeout=15000)
                wait_content(s.base, c, name_reload, reload_bytes, timeout=15)
                pg.wait_for_function("""(name) => {
                  const x = DB.find(i => i.name === name);
                  return !!(x && x.hasContent && x.size === %d);
                }""" % len(reload_bytes), arg=name_reload, timeout=8000)
                pg.wait_for_timeout(500)
                rows = idb_rows(pg)
                ok(not any(r['name'] == name_reload for r in rows), f'reload restore clears IndexedDB snapshot: {rows}')
            test('3 可重试失败后刷新页面，E43 恢复同一占位并自动续传完整内容、清理快照', group_reload_restore)

            name_perm = 'E113 永久失败清理.txt'
            def group_permanent_cleanup():
                def fail_init(route, request):
                    if request.method == 'POST':
                        route.fulfill(status=400, content_type='application/json', body='{"error":"E113 simulated 400"}')
                    else:
                        route.continue_()
                pg.route('**/files/*/uploads', fail_init)
                enqueue_text_file(pg, name_perm, 'small permanent fail payload ', 5)
                end = time.time() + 10
                while time.time() < end:
                    rows = idb_rows(pg)
                    if any(r['name'] == name_perm for r in rows): break
                    time.sleep(0.15)
                ok(any(r['name'] == name_perm for r in idb_rows(pg)), 'permanent case: snapshot initially saved')
                pg.wait_for_timeout(2500)
                pg.unroute('**/files/*/uploads', fail_init)
                it = find_item(s.base, c, name_perm)
                ok(it is None, f'permanent 400 failure removes server placeholder: {it}')
                br = pg.evaluate("(name) => !!DB.find(i => i.name === name)", name_perm)
                eq(br, False, 'permanent 400 failure removes local DB placeholder')
                rows = idb_rows(pg)
                ok(not any(r['name'] == name_perm for r in rows), f'permanent failure must clear IndexedDB snapshot: {rows}')
            test('4 永久性 400 失败删除占位时同步清理 IndexedDB 快照', group_permanent_cleanup)

            eq(errs, [], f'browser page errors: {errs}')
            browser.close()
    finally:
        s.stop()
    passed = sum(1 for _, okk, _ in results if okk)
    print(f'\nE113: {passed}/{len(results)} 通过')
    for name, okk, err in results:
        if not okk: print('FAIL:', name, '-', err)
    return 0 if passed == len(results) else 1


if __name__ == '__main__':
    sys.exit(main())