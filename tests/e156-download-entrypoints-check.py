#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E156 全下载入口回归（隔离临时数据/随机端口，Playwright 真实浏览器）。
运行：python3 tests/e156-download-entrypoints-check.py
覆盖（全部要求直接触发原文件直链，不得只 POST /downloads 入队）：
  1. 桌面文件行下载图标 [data-download]
  2. 桌面详情抽屉“下载” [data-qa=download]
  3. 桌面全屏预览“下载” [data-lb=download]
  4. 桌面多选操作条“下载”（文件夹被排除，只下载文件）
  5. 手机视口 390×844：点开文件详情后点“下载”
"""
import hashlib, json, os, shutil, socket, subprocess, sys, time, urllib.error, urllib.request, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHROMIUM = '/usr/local/bin/chromium'
SHOTS = ROOT / '.tasks' / 'e156-download-entrypoints'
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
    def __init__(self):
        self.token = 'e156-token-' + uuid.uuid4().hex
        self.tmp = ROOT / ('.tmp-e156-' + str(os.getpid()))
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
        self.log = open(SHOTS / 'server.log', 'ab')
        self.proc = subprocess.Popen(['node', 'server.js'], cwd=str(ROOT), env=env, stdout=self.log, stderr=self.log)
        for _ in range(160):
            try:
                with urllib.request.urlopen(self.base + '/health', timeout=1) as r:
                    if r.status == 200: return
            except Exception: time.sleep(0.1)
        raise RuntimeError('server not healthy')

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
        hd['Cookie'] = cookie; hd.setdefault('Origin', srv.base); hd.setdefault('Referer', srv.base + '/')
    data = raw
    if body is not None:
        hd.setdefault('Content-Type', 'application/json'); data = json.dumps(body).encode('utf-8')
    req = urllib.request.Request(srv.base + path, data=data, headers=hd, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers)


def japi(srv, method, path, body=None, cookie=None):
    st, data, h = http(srv, method, path, body=body, cookie=cookie)
    try: j = json.loads(data.decode('utf-8') or '{}')
    except Exception: j = {'_raw': data[:300].decode('utf-8', 'replace')}
    return st, j, h


def login_cookie(srv):
    st, j, h = japi(srv, 'POST', '/auth/login', {'user': 'admin', 'token': srv.token})
    eq(st, 200, f'login {st} {j}')
    return h.get('Set-Cookie', '').split(';')[0]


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


def new_ctx(browser, srv, cookie, mobile=False):
    if mobile:
        ctx = browser.new_context(viewport={'width': 390, 'height': 844}, accept_downloads=True,
                                  device_scale_factor=2, is_mobile=True, has_touch=True)
    else:
        ctx = browser.new_context(viewport={'width': 1440, 'height': 900}, accept_downloads=True)
    n, v = cookie.split('=', 1)
    ctx.add_cookies([{'name': n, 'value': v, 'url': srv.base}])
    ctx.add_init_script("try{localStorage.setItem('yunshu.api',JSON.stringify({base:location.origin,token:''}));}catch(e){}")
    errors, dl_posts = [], []
    pg = ctx.new_page()
    pg.on('console', lambda m: errors.append('console:' + m.text) if m.type == 'error' else None)
    pg.on('pageerror', lambda e: errors.append('pageerror:' + str(e)))
    pg.on('request', lambda r: dl_posts.append(r.method + ':' + r.url.split('?')[0]) if r.method == 'POST' and '/downloads' in r.url else None)
    pg.goto(srv.base + '/', wait_until='domcontentloaded')
    pg.wait_for_selector('.app', timeout=15000)
    pg.wait_for_timeout(1200)
    return ctx, pg, errors, dl_posts


def wait_one_download(pg, trigger, filename, expected_body, timeout=10000):
    with pg.expect_download(timeout=timeout) as di:
        trigger()
    dl = di.value; p = SHOTS / filename; dl.save_as(str(p))
    eq(p.read_bytes(), expected_body, 'download bytes')
    ok('/files/' in dl.url and 'download=1' in dl.url, f'direct url {dl.url}')
    return dl


def main():
    from playwright.sync_api import sync_playwright
    srv = Server(); srv.start()
    try:
        c = login_cookie(srv)
        body = b'e156 direct entry body'
        fid = upload_file(srv, c, 'e156-entry.txt', body)
        # 再建一个文件夹，供多选排除测试
        folder_id = 'd' + uuid.uuid4().hex[:14]
        st, j, _ = japi(srv, 'POST', '/files', {'id': folder_id, 'name': 'e156-folder', 'kind': 'folder', 'parent': 'root'}, cookie=c)
        ok(st in (200, 201), f'create folder {st} {j}')

        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])
            try:
                def row_download():
                    ctx, pg, errs, posts = new_ctx(browser, srv, c)
                    try:
                        wait_one_download(pg, lambda: pg.locator(f'button[data-download="{fid}"]').click(), 'row.txt', body)
                        eq(posts, [], f'row must not POST /downloads: {posts}')
                        eq(errs, [], f'errors {errs}')
                    finally: ctx.close()
                test('1. 桌面文件行下载图标直接下载', row_download)

                def detail_download():
                    ctx, pg, errs, posts = new_ctx(browser, srv, c)
                    try:
                        pg.locator(f'.row[data-id="{fid}"]').first.click()
                        pg.wait_for_selector('[data-qa="download"]:visible', timeout=8000)
                        wait_one_download(pg, lambda: pg.locator('[data-qa="download"]:visible').first.click(), 'detail.txt', body)
                        eq(posts, [], f'detail must not POST /downloads: {posts}')
                        eq(errs, [], f'errors {errs}')
                    finally: ctx.close()
                test('2. 桌面详情抽屉下载直接下载', detail_download)

                def lightbox_download():
                    ctx, pg, errs, posts = new_ctx(browser, srv, c)
                    try:
                        pg.locator(f'.row[data-id="{fid}"]').first.dblclick()
                        pg.wait_for_selector('[data-lb="download"]:visible', timeout=8000)
                        wait_one_download(pg, lambda: pg.locator('[data-lb="download"]:visible').first.click(), 'lightbox.txt', body)
                        eq(posts, [], f'lightbox must not POST /downloads: {posts}')
                        eq(errs, [], f'errors {errs}')
                    finally: ctx.close()
                test('3. 桌面全屏预览下载直接下载', lightbox_download)

                def multi_download():
                    ctx, pg, errs, posts = new_ctx(browser, srv, c)
                    try:
                        pg.locator(f'[data-check="{fid}"]').first.click()
                        pg.locator(f'[data-check="{folder_id}"]').first.click()
                        pg.wait_for_selector('#selectionBar [data-act="download"]', state='visible', timeout=5000)
                        with pg.expect_download(timeout=8000) as di:
                            pg.locator('#selectionBar [data-act="download"]').first.click()
                        dl = di.value; p = SHOTS / 'multi.txt'; dl.save_as(str(p))
                        eq(p.read_bytes(), body, 'multi download bytes')
                        ok('/files/' in dl.url and 'download=1' in dl.url, f'direct url {dl.url}')
                        eq(posts, [], f'multi must not POST /downloads: {posts}')
                        eq(errs, [], f'errors {errs}')
                    finally: ctx.close()
                test('4. 桌面多选下载直接下载且排除文件夹', multi_download)

                def mobile_detail_download():
                    ctx, pg, errs, posts = new_ctx(browser, srv, c, mobile=True)
                    try:
                        pg.locator(f'.row[data-id="{fid}"]').first.tap()
                        pg.wait_for_selector('[data-qa="download"]:visible', timeout=8000)
                        wait_one_download(pg, lambda: pg.locator('[data-qa="download"]:visible').first.tap(), 'mobile-detail.txt', body)
                        eq(posts, [], f'mobile detail must not POST /downloads: {posts}')
                        eq(errs, [], f'errors {errs}')
                        pg.screenshot(path=str(SHOTS / 'mobile-detail.png'))
                    finally: ctx.close()
                test('5. 手机视口详情下载直接下载', mobile_detail_download)
            finally:
                browser.close()
    finally:
        srv.stop()

    failed = [r for r in results if not r[1]]
    print(f'\n{len(results) - len(failed)}/{len(results)} passed')
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
