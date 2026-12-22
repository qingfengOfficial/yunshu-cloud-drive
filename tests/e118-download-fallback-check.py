#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E118 下载直链与保存框回退（隔离临时数据/随机端口，Playwright 真实浏览器）。
运行：python3 tests/e118-download-fallback-check.py
覆盖：
  1. 文件行“下载”按钮直接触发 /files/:id/content?download=1 浏览器下载（不再只 POST /downloads 入队）。
  2. 下载任务面板“下载 / 继续”在 showSaveFilePicker 不可用时回退普通下载 /downloads/:id/content。
  3. showSaveFilePicker 存在但抛 SecurityError（手机/内嵌浏览器拦截保存框）时同样回退普通下载。
"""
import hashlib, json, os, shutil, socket, subprocess, sys, time, urllib.error, urllib.request, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHROMIUM = '/usr/local/bin/chromium'
SHOTS = ROOT / '.tasks' / 'e118-download-direct-fallback'
SHOTS.mkdir(parents=True, exist_ok=True)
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
        import traceback; traceback.print_exc(limit=6)


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


class Server:
    def __init__(self, name='main'):
        self.name = name; self.token = 'e118-token-' + uuid.uuid4().hex
        self.tmp = ROOT / ('.tmp-e118-' + name + '-' + str(os.getpid()))
        self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'
        self.proc = None; self.port = 0; self.base = ''; self.log = None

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
            try: self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired: self.proc.kill(); self.proc.wait(timeout=2)
        if self.log:
            try: self.log.close()
            except Exception: pass
        shutil.rmtree(self.tmp, ignore_errors=True)


def http(srv, method, path, body=None, raw=None, headers=None, cookie=None, timeout=30):
    hd = dict(headers or {})
    if cookie:
        hd['Cookie'] = cookie
        hd.setdefault('Origin', srv.base); hd.setdefault('Referer', srv.base + '/'); hd.setdefault('Sec-Fetch-Site', 'same-origin')
    data = raw
    if body is not None:
        hd.setdefault('Content-Type', 'application/json'); data = json.dumps(body).encode('utf-8')
    req = urllib.request.Request(srv.base + path, data=data, headers=hd, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers)


def japi(srv, method, path, body=None, raw=None, headers=None, cookie=None, timeout=30):
    st, data, h = http(srv, method, path, body=body, raw=raw, headers=headers, cookie=cookie, timeout=timeout)
    try: j = json.loads(data.decode('utf-8') or '{}')
    except Exception: j = {'_raw': data[:300].decode('utf-8', 'replace')}
    return st, j, h


def login_cookie(srv, body):
    st, j, h = japi(srv, 'POST', '/auth/login', body)
    eq(st, 200, f'login {st} {j}')
    sc = h.get('Set-Cookie', '').split(';')[0]; ok(sc, 'login cookie')
    return sc


def add_cookie(ctx, base, cookie):
    n, v = cookie.split('=', 1); ctx.add_cookies([{'name': n, 'value': v, 'url': base}])


def upload_file(srv, cookie, name, content):
    buf = content if isinstance(content, bytes) else content.encode('utf-8')
    fid = 'f' + uuid.uuid4().hex[:14]
    st, j, _ = japi(srv, 'POST', '/files', {'id': fid, 'name': name, 'kind': 'code', 'size': 0, 'parent': 'root', 'mime': 'text/plain'}, cookie=cookie)
    ok(st in (200, 201), f'create file {name}: {st} {j}')
    st, j, _ = japi(srv, 'POST', f'/files/{fid}/uploads', {'size': len(buf), 'parts': 1, 'partSize': 512 * 1024, 'mime': 'text/plain', 'fingerprint': hashlib.sha256(buf).hexdigest()}, cookie=cookie)
    ok(st in (200, 201), f'init upload: {st} {j}')
    st, _, _ = http(srv, 'PUT', f'/uploads/{fid}/parts/0', raw=buf, headers={'Content-Type': 'application/octet-stream'}, cookie=cookie)
    eq(st, 204, 'put part')
    st, j, _ = japi(srv, 'POST', f'/uploads/{fid}/complete', {}, cookie=cookie)
    eq(st, 200, f'complete upload: {st} {j}')
    return fid


def wait_download_ready(srv, cookie, job_id):
    for _ in range(150):
        st, j, _ = japi(srv, 'GET', '/downloads/' + job_id, cookie=cookie)
        if st == 200 and j.get('status') == 'ready': return j
        time.sleep(0.08)
    raise AssertionError('download job not ready: ' + job_id)


def new_ctx(browser, srv, cookie, init_script=None):
    ctx = browser.new_context(viewport={'width': 1440, 'height': 900}, accept_downloads=True)
    add_cookie(ctx, srv.base, cookie)
    ctx.add_init_script("try{localStorage.setItem('yunshu.api',JSON.stringify({base:location.origin,token:''}));}catch(e){}")
    if init_script: ctx.add_init_script(init_script)
    errors, downloads_posts = [], []
    pg = ctx.new_page()
    pg.on('console', lambda m: errors.append('console:' + m.text) if m.type == 'error' else None)
    pg.on('pageerror', lambda e: errors.append('pageerror:' + str(e)))
    pg.on('request', lambda r: downloads_posts.append(r.method + ':' + r.url.split('?')[0]) if r.method == 'POST' and '/downloads' in r.url else None)
    return ctx, pg, errors, downloads_posts


def open_download_panel(pg, job_id):
    pg.wait_for_selector('#e30DownloadToggle', timeout=15000)
    pg.locator('#e30DownloadToggle').click()
    pg.wait_for_selector('#e30DownloadPanel.is-open', timeout=5000)
    pg.wait_for_selector(f'[data-e30-start="{job_id}"]', timeout=8000)


def main():
    from playwright.sync_api import sync_playwright
    srv = Server('main'); srv.start()
    try:
        c = login_cookie(srv, {'user': 'admin', 'token': srv.token})
        fid = upload_file(srv, c, 'e118-direct.txt', b'e118 direct download body')
        body = b'e118 direct download body'
        job_payload = b'e118 snapshot download body'
        fid2 = upload_file(srv, c, 'e118-snapshot.txt', job_payload)
        st, j, _ = japi(srv, 'POST', '/downloads', {'ids': [fid2]}, cookie=c)
        eq(st, 201, f'create download job {st} {j}')
        job_id = j['id']; wait_download_ready(srv, c, job_id)

        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])
            try:
                # 1. 文件行下载按钮 → 直接原文件直链
                def direct_row_download():
                    ctx, pg, errors, posts = new_ctx(browser, srv, c)
                    try:
                        pg.goto(srv.base + '/', wait_until='domcontentloaded')
                        btn = pg.locator(f'button[data-download="{fid}"]')
                        btn.wait_for(state='visible', timeout=15000)
                        with pg.expect_download(timeout=10000) as di:
                            btn.click()
                        dl = di.value; path = SHOTS / 'e118-direct.txt'; dl.save_as(str(path))
                        eq(path.read_bytes(), body, 'direct download bytes')
                        ok(f'/files/{fid}/content' in dl.url and 'download=1' in dl.url, f'direct url {dl.url}')
                        eq(posts, [], f'row download must not POST /downloads {posts}')
                        eq(errors, [], f'console/page errors {errors}')
                        pg.screenshot(path=str(SHOTS / 'e118-direct.png'))
                    finally:
                        ctx.close()
                test('E118-A 1. 文件行下载按钮直接触发 /files/:id/content?download=1', direct_row_download)

                # 2. showSaveFilePicker 不可用 → 面板下载回退普通下载
                def fallback_when_picker_unavailable():
                    init = "Object.defineProperty(window,'showSaveFilePicker',{value:undefined,configurable:true});"
                    ctx, pg, errors, posts = new_ctx(browser, srv, c, init)
                    try:
                        pg.goto(srv.base + '/', wait_until='domcontentloaded')
                        open_download_panel(pg, job_id)
                        with pg.expect_download(timeout=8000) as di:
                            pg.locator(f'[data-e30-start="{job_id}"]').click()
                        dl = di.value; path = SHOTS / 'e118-fallback-unavailable.txt'; dl.save_as(str(path))
                        eq(path.read_bytes(), job_payload, 'fallback (unavailable) bytes')
                        ok(f'/downloads/{job_id}/content' in dl.url, f'fallback url {dl.url}')
                        eq(errors, [], f'console/page errors {errors}')
                        ok(not any(':POST:' in p for p in posts), f'panel fallback must not POST {posts}')
                    finally:
                        ctx.close()
                test('E118-B 2. showSaveFilePicker 不可用时面板“下载 / 继续”回退普通下载', fallback_when_picker_unavailable)

                # 3. showSaveFilePicker 抛 SecurityError → 同样回退普通下载
                def fallback_when_picker_blocked():
                    init = "Object.defineProperty(window,'showSaveFilePicker',{configurable:true,value:function(){throw new DOMException('blocked by embedded browser','SecurityError');}});"
                    ctx, pg, errors, posts = new_ctx(browser, srv, c, init)
                    try:
                        pg.goto(srv.base + '/', wait_until='domcontentloaded')
                        open_download_panel(pg, job_id)
                        with pg.expect_download(timeout=8000) as di:
                            pg.locator(f'[data-e30-start="{job_id}"]').click()
                        dl = di.value; path = SHOTS / 'e118-fallback-blocked.txt'; dl.save_as(str(path))
                        eq(path.read_bytes(), job_payload, 'fallback (blocked) bytes')
                        ok(f'/downloads/{job_id}/content' in dl.url, f'blocked fallback url {dl.url}')
                        eq(errors, [], f'console/page errors {errors}')
                        ok(not any(':POST:' in p for p in posts), f'blocked fallback must not POST {posts}')
                    finally:
                        ctx.close()
                test('E118-C 3. 保存框被拦截抛 SecurityError 时自动回退普通下载', fallback_when_picker_blocked)
            finally:
                browser.close()
    finally:
        srv.stop()

    passed = sum(1 for _, okk, _ in results if okk); total = len(results)
    print(f'\nE118 结果: {passed}/{total} 组通过')
    if passed != total:
        print('失败组：' + '；'.join(n for n, okk, _ in results if not okk))
        sys.exit(1)


if __name__ == '__main__':
    main()