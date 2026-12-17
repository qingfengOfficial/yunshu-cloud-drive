#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E54 访客分享页 2.0 验收（Playwright / Chromium，隔离临时数据与随机端口）。
运行：python3 tests/e54-share2-check.py
覆盖：整包 ZIP API 与权限/提取码边界、文件夹嵌套路径、桌面/手机检索筛选与空态、
      下载全部、只读分享无下载入口、加载失败重试、小分享保持简洁、零异常、截图。
"""
import hashlib, io, json, os, re, shutil, socket, subprocess, sys, time, urllib.request, urllib.error, urllib.parse, uuid, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHROMIUM = '/usr/local/bin/chromium'
SHOTS = ROOT / '.tasks' / 'e54-share2'
results = []


def ok(cond, msg):
    if not cond:
        raise AssertionError(msg or 'assertion failed')


def eq(a, b, msg=''):
    if a != b:
        raise AssertionError(f'{msg}: got {a!r}, expected {b!r}')


def test(name, fn):
    try:
        fn(); results.append((name, True, '')); print('✓ ' + name)
    except Exception as e:
        results.append((name, False, str(e))); print('✗ ' + name + '\n  ' + str(e).splitlines()[0])
        import traceback; traceback.print_exc(limit=4)


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


class Server:
    def __init__(self, name, mode='account'):
        self.name = name; self.mode = mode
        self.token = 'e54-token-' + uuid.uuid4().hex
        self.tmp = ROOT / ('.tmp-e54-' + name + '-' + str(os.getpid()))
        self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'
        self.proc = None; self.port = 0; self.base = ''

    def start(self):
        self.port = free_port(); self.base = f'http://127.0.0.1:{self.port}'
        self.tmp.mkdir(parents=True, exist_ok=True)
        cfg = {'port': self.port, 'host': '127.0.0.1', 'accessMode': self.mode, 'dataDir': str(self.data),
               'token': self.token, 'serveStatic': True, 'injectToken': True, 'quotaGB': 1,
               'maxFileGB': 0.1, 'zipLimitGB': 0.2, 'downloadCacheGB': 0.5, 'versionMaxCount': 2,
               'trashRetentionDays': 30, 'searchIndexMaxBytes': 512 * 1024, 'activityMaxEntries': 120}
        self.cfg.write_text(json.dumps(cfg, ensure_ascii=False, indent=2))
        env = dict(os.environ); env.update({'PORT': str(self.port), 'HOST': '127.0.0.1',
            'YUNSHU_CONFIG': str(self.cfg), 'YUNSHU_TOKEN': self.token,
            'YUNSHU_ACCESS_MODE': self.mode, 'DATA_DIR': str(self.data), 'YUNSHU_SESSION_HOURS': '1'})
        self.proc = subprocess.Popen(['node', 'server.js'], cwd=str(ROOT), env=env,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(120):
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


def api(srv, method, path, body=None, raw=None, headers=None, token=True):
    hd = dict(headers or {})
    if token: hd['Authorization'] = 'Bearer ' + srv.token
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


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def raw_get(srv, path, accept=None):
    hd = {'Accept': accept} if accept else {}
    req = urllib.request.Request(srv.base + path, headers=hd, method='GET')
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(req, timeout=20) as r:
            buf = r.read(); return r.status, dict(r.headers), buf
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def hget(hd, key):
    low = key.lower()
    for k, v in hd.items():
        if k.lower() == low: return v
    return ''


def create_folder(srv, name, parent='root'):
    fid = 'd' + uuid.uuid4().hex[:12]
    st, js = api(srv, 'POST', '/files', {'id': fid, 'name': name, 'kind': 'folder', 'size': 0, 'parent': parent})
    ok(st in (200, 201), f'create folder {st} {js}')
    return fid


def upload_file(srv, name, data, parent='root', kind='code', mime='text/plain'):
    buf = data.encode('utf-8') if isinstance(data, str) else data
    fid = 'f' + uuid.uuid4().hex[:12]
    st, js = api(srv, 'POST', '/files', {'id': fid, 'name': name, 'kind': kind, 'size': 0, 'parent': parent, 'mime': mime})
    ok(st in (200, 201), f'add file {st} {js}')
    fp = hashlib.sha256(buf).hexdigest()
    st, js = api(srv, 'POST', f'/files/{fid}/uploads', {'size': len(buf), 'parts': 1, 'mime': mime, 'fingerprint': fp})
    ok(st in (200, 201), f'create upload {st} {js}')
    up = js.get('uploadId') or fid
    st, _ = api(srv, 'PUT', f'/uploads/{up}/parts/0', raw=buf, headers={'Content-Type': 'application/octet-stream'})
    eq(st, 204, 'put part')
    st, js = api(srv, 'POST', f'/uploads/{up}/complete', {})
    eq(st, 200, f'complete {js}')
    return fid


def attach_errors(ctx, collector, label, ignore_network=False):
    def on_page(page):
        page.on('console', lambda m: collector.append(f'{label}:console:{m.text}')
                if m.type == 'error' and not (ignore_network and m.text.startswith('Failed to load resource')) else None)
        page.on('pageerror', lambda e: collector.append(f'{label}:pageerror:{e}'))
    ctx.on('page', on_page)


def no_overflow(page):
    return page.evaluate("() => ({doc: document.documentElement.scrollWidth - innerWidth, body: document.body.scrollWidth - innerWidth})")


def main():
    from playwright.sync_api import sync_playwright
    SHOTS.mkdir(parents=True, exist_ok=True)
    acct = Server('acct', 'account')
    errors = []
    try:
        acct.start()
        files = [
            ('季度报告.md', '# 季度报告\n\nE54 检索与整包下载验收正文。', 'code', 'text/plain'),
            ('会议纪要.txt', '会议纪要\n- 确认整包下载\n- 确认检索条', 'code', 'text/plain'),
            ('封面图.png', b'\x89PNG\r\n\x1a\n' + b'e54-image-bytes', 'image', 'image/png'),
            ('演示视频.mp4', b'e54-video-bytes', 'video', 'video/mp4'),
            ('访谈录音.mp3', b'e54-audio-bytes', 'audio', 'audio/mpeg'),
            ('资料备份.zip', b'e54-archive-bytes', 'archive', 'application/zip'),
            ('预算表.csv', '项目,金额\n检索,120\n打包,80\n', 'sheet', 'text/csv'),
        ]
        fids = {}
        contents = {}
        for name, data, kind, mime in files:
            fids[name] = upload_file(acct, name, data, kind=kind, mime=mime)
            contents[name] = data.encode('utf-8') if isinstance(data, str) else data
        ids = [fids[name] for name, *_ in files]

        st, sh = api(acct, 'POST', '/shares', {'ids': ids, 'perm': 'download', 'expiryDays': 7,
                                               'allowComments': True, 'name': 'E54 多文件验收'})
        eq(st, 201, 'create multi share'); slug = sh['slug']
        st, shv = api(acct, 'POST', '/shares', {'ids': ids, 'perm': 'view', 'expiryDays': 7,
                                                'allowComments': True, 'name': 'E54 只读验收'})
        eq(st, 201, 'create view share'); vslug = shv['slug']
        st, shc = api(acct, 'POST', '/shares', {'ids': ids, 'perm': 'download', 'expiryDays': 7,
                                                'allowComments': False, 'code': '2468', 'name': 'E54 提取码多文件'})
        eq(st, 201, 'create code share'); cslug = shc['slug']
        st, shr = api(acct, 'POST', '/shares', {'ids': ids[:1], 'perm': 'download', 'expiryDays': 7, 'name': 'E54 撤销'})
        eq(st, 201, 'create revoked share'); rslug = shr['slug']
        st, _ = api(acct, 'DELETE', '/shares/' + rslug); eq(st, 204, 'revoke share')

        st, shs = api(acct, 'POST', '/shares', {'ids': [fids['季度报告.md']], 'perm': 'download', 'expiryDays': 7,
                                                'allowComments': True, 'name': 'E54 单文件验收'})
        eq(st, 201, 'create small share'); sslug = shs['slug']

        folder = create_folder(acct, '项目资料')
        f1 = upload_file(acct, '说明.txt', '项目说明正文：整包下载需要保留嵌套目录。', parent=folder)
        sub = create_folder(acct, '附件', parent=folder)
        f2 = upload_file(acct, '清单.csv', '名称,数量\n说明,1\n', parent=sub, kind='sheet', mime='text/csv')
        st, shf = api(acct, 'POST', '/shares', {'ids': [folder], 'perm': 'download', 'expiryDays': 7,
                                                'allowComments': False, 'name': 'E54 文件夹验收'})
        eq(st, 201, 'create folder share'); fslug = shf['slug']

        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])

            def t_zip_api():
                st, hd, buf = raw_get(acct, '/s/' + slug + '/zip')
                eq(st, 200, 'multi zip status')
                ok('application/zip' in hget(hd, 'Content-Type'), 'zip content-type: ' + hget(hd, 'Content-Type'))
                cd = hget(hd, 'Content-Disposition')
                ok(cd.startswith("attachment; filename*=UTF-8''"), 'zip content-disposition: ' + cd)
                ok(urllib.parse.unquote(cd.split("UTF-8''", 1)[1]).endswith('.zip'), 'zip filename')
                ok('E54 多文件验收.zip' in urllib.parse.unquote(cd), 'zip filename uses share name')
                zf = zipfile.ZipFile(io.BytesIO(buf))
                names = zf.namelist()
                eq(sorted(names), sorted(contents.keys()), 'zip entry names')
                for name, data in contents.items():
                    eq(zf.read(name), data, 'zip content ' + name)
                ok(zf.testzip() is None, 'zip crc check')
                # JSON 契约不变
                st, js = api(acct, 'GET', '/s/' + slug, token=False)
                eq(st, 200, 'share json still works')
                eq(len(js.get('items') or []), 7, 'share json item count')
                ok('zip' not in js, 'share json contract must not gain fields')
                # 只读/无效/撤销/提取码边界
                st, js = api(acct, 'GET', '/s/' + vslug + '/zip', token=False)
                eq(st, 403, 'view share zip 403'); ok('不能下载' in str(js.get('error', '')), 'view zip error')
                st, js = api(acct, 'GET', '/s/nonexistentx/zip', token=False)
                eq(st, 404, 'missing share zip 404')
                st, js = api(acct, 'GET', '/s/' + rslug + '/zip', token=False)
                eq(st, 404, 'revoked share zip 404')
                st, js = api(acct, 'GET', '/s/' + cslug + '/zip', token=False)
                eq(st, 401, 'code zip without code 401')
                st, buf2 = api(acct, 'GET', '/s/' + cslug + '/zip?code=2468', token=False)
                eq(st, 200, 'code zip with right code 200')
                eq(sorted(zipfile.ZipFile(io.BytesIO(buf2)).namelist()), sorted(contents.keys()), 'code zip names')
            test('API：整包 ZIP 内容/文件名、只读 403、无效/撤销 404、提取码 401→200，JSON 契约不变', t_zip_api)

            def t_zip_folder_api():
                st, hd, buf = raw_get(acct, '/s/' + fslug + '/zip')
                eq(st, 200, 'folder zip status')
                zf = zipfile.ZipFile(io.BytesIO(buf))
                names = zf.namelist()
                for expect in ['项目资料/', '项目资料/说明.txt', '项目资料/附件/', '项目资料/附件/清单.csv']:
                    ok(expect in names, 'folder zip missing ' + expect + ' in ' + str(names))
                eq(zf.read('项目资料/说明.txt'), '项目说明正文：整包下载需要保留嵌套目录。'.encode(), 'nested txt')
                eq(zf.read('项目资料/附件/清单.csv'), '名称,数量\n说明,1\n'.encode(), 'nested csv')
                ok(zf.testzip() is None, 'folder zip crc check')
            test('API：文件夹分享 ZIP 保留目录与嵌套子文件路径，内容逐字一致', t_zip_folder_api)

            def new_page(label, viewport=None, ignore_network=False, **ctx_opts):
                opts = {'viewport': viewport or {'width': 1440, 'height': 900}}
                opts.update(ctx_opts)
                ctx = browser.new_context(**opts); attach_errors(ctx, errors, label, ignore_network=ignore_network)
                return ctx, ctx.new_page()

            def t_desktop_filter():
                ctx, page = new_page('share2-desktop')
                page.goto(acct.base + '/s/' + slug, wait_until='domcontentloaded')
                page.wait_for_selector('#e12Share .e12-title', timeout=15000); page.wait_for_timeout(450)
                ok('?share=' + slug in page.url, 'redirect to share page')
                eq(page.locator('.e12-title').inner_text(), 'E54 多文件验收', 'share title')
                eq(page.locator('.e12-row').count(), 7, 'all rows visible')
                ok(page.locator('#e12Filter').is_visible(), 'filter visible')
                eq(page.locator('#e12FilterCount').inner_text(), '显示 7 / 共 7 项', 'initial count')
                chips = page.locator('.e12-chip').all_inner_texts()
                for label in ['全部', '文档', '图片', '视频', '音频', '压缩包']:
                    ok(label in chips, 'chip missing ' + label + ': ' + str(chips))
                ok('文件夹' not in chips and '其他' not in chips, 'chips only for present kinds: ' + str(chips))
                eq(page.locator('#e12Zip').count(), 1, 'zip button exists')
                ok('/s/' + slug + '/zip' in (page.locator('#e12Zip').get_attribute('href') or ''), 'zip href')
                page.screenshot(path=str(SHOTS / 'share2-desktop-all.png'), full_page=True)
                # 类型筛选
                page.locator('.e12-chip[data-e12-kind="image"]').click(); page.wait_for_timeout(150)
                eq(page.locator('.e12-row').count(), 1, 'image filter row count')
                ok('封面图.png' in page.locator('#e12Rows').inner_text(), 'image filter row')
                eq(page.locator('#e12FilterCount').inner_text(), '显示 1 / 共 7 项', 'image count')
                eq(page.locator('.e12-chip[data-e12-kind="image"]').get_attribute('aria-pressed'), 'true', 'chip pressed')
                # 切回全部后按名称搜索（匹配文件名）
                page.locator('.e12-chip[data-e12-kind="all"]').click(); page.fill('#e12Q', '报告'); page.wait_for_timeout(180)
                eq(page.locator('.e12-row').count(), 1, 'search row count')
                ok('季度报告.md' in page.locator('#e12Rows').inner_text(), 'search row')
                eq(page.locator('#e12FilterCount').inner_text(), '显示 1 / 共 7 项', 'search count')
                ok(page.locator('#e12FilterClear').is_visible(), 'clear button visible')
                page.screenshot(path=str(SHOTS / 'share2-desktop-filtered.png'), full_page=True)
                # 组合筛选无结果 → 空态 → 一键清除
                page.locator('.e12-chip[data-e12-kind="image"]').click(); page.wait_for_timeout(180)
                eq(page.locator('.e12-row').count(), 0, 'combined filter no rows')
                ok('没有匹配的档案' in page.locator('.e12-filter-empty').inner_text(), 'empty filter state')
                eq(page.locator('#e12FilterCount').inner_text(), '显示 0 / 共 7 项', 'empty count')
                page.screenshot(path=str(SHOTS / 'share2-desktop-empty.png'), full_page=True)
                page.locator('.e12-filter-empty [data-e12-clear]').click(); page.wait_for_timeout(180)
                eq(page.locator('.e12-row').count(), 7, 'clear restores all rows')
                eq(page.input_value('#e12Q'), '', 'clear empties input')
                eq(page.locator('#e12FilterCount').inner_text(), '显示 7 / 共 7 项', 'clear restores count')
                eq(page.locator('.e12-chip[data-e12-kind="all"]').get_attribute('aria-pressed'), 'true', 'clear restores all chip')
                eq(page.locator('#e12FilterClear').is_visible(), False, 'clear hidden when no filter')
                # 搜索路径（分享文件夹内文件的 path）
                ctx.close()
            test('桌面多文件：检索条/类型筛选/名称搜索/组合无结果空态/清除恢复', t_desktop_filter)

            def t_desktop_download_and_keep():
                ctx, page = new_page('share2-download', accept_downloads=True)
                page.goto(acct.base + '/s/' + slug, wait_until='domcontentloaded')
                page.wait_for_selector('#e12Share .e12-title', timeout=15000); page.wait_for_timeout(350)
                eq(page.locator('#e12Zip').inner_text().strip(), '下载全部', 'zip label')
                with page.expect_download(timeout=10000) as di:
                    page.locator('#e12Zip').click()
                dl = di.value
                ok((dl.suggested_filename or '').endswith('.zip'), 'download filename: ' + str(dl.suggested_filename))
                path = dl.path()
                zf = zipfile.ZipFile(path)
                eq(sorted(zf.namelist()), sorted(contents.keys()), 'browser zip names')
                eq(zf.read('季度报告.md'), contents['季度报告.md'], 'browser zip content')
                # 筛选重绘后预览与留言表单仍可用
                page.wait_for_selector('.e12-row', timeout=8000)
                page.fill('#e12Q', '报告'); page.wait_for_timeout(150)
                page.locator('.e12-row [data-e12pv]').click()
                page.wait_for_selector('#e12Lb #e12TextBody pre', timeout=8000)
                ok('E54 检索与整包下载验收正文' in page.locator('#e12Lb #e12TextBody').inner_text(), 'preview after filter')
                page.locator('#e12Lb [data-e12close]').click(); page.wait_for_timeout(100)
                ok(page.locator('#e12CommentForm').count() == 1, 'comment form preserved after filtering')
                page.fill('#e12CommentName', 'E54访客'); page.fill('#e12CommentText', '筛选后留言仍可用')
                page.locator('#e12CommentForm button[type=submit]').click()
                page.wait_for_function("() => document.querySelector('#e12CommentList').textContent.includes('筛选后留言仍可用')", timeout=8000)
                eq(page.locator('#e12CommentMsg').inner_text(), '留言已发布', 'comment still works')
                ctx.close()
            test('桌面整包下载：浏览器实际下载 ZIP 且内容一致，筛选后预览与留言仍可用', t_desktop_download_and_keep)

            def t_view_only():
                ctx, page = new_page('share2-view')
                page.goto(acct.base + '/s/' + vslug, wait_until='domcontentloaded')
                page.wait_for_selector('#e12Share .e12-title', timeout=15000); page.wait_for_timeout(350)
                eq(page.locator('.e12-row').count(), 7, 'view rows')
                ok('仅可在线查看' in page.locator('.e12-sub').inner_text(), 'view perm label')
                eq(page.locator('#e12Zip').count(), 0, 'view share has no zip button')
                eq(page.locator('.e12-row a.e12-btn.primary').count(), 0, 'view share has no row download links')
                ok(page.locator('#e12Filter').is_visible(), 'view share still filterable')
                page.locator('.e12-chip[data-e12-kind="audio"]').click(); page.wait_for_timeout(150)
                eq(page.locator('.e12-row').count(), 1, 'view filter works')
                ok('访谈录音.mp3' in page.locator('#e12Rows').inner_text(), 'view filter row')
                ctx.close()
            test('只读分享：无下载全部与行内下载，检索仍可用', t_view_only)

            def t_mobile():
                ctx, page = new_page('share2-mobile', viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True)
                page.goto(acct.base + '/s/' + slug, wait_until='domcontentloaded')
                page.wait_for_selector('#e12Share .e12-title', timeout=15000); page.wait_for_timeout(420)
                ok(page.locator('#e12Filter').is_visible(), 'mobile filter visible')
                ok(page.locator('#e12Zip').is_visible(), 'mobile zip visible')
                ov = no_overflow(page)
                ok(ov['doc'] <= 1 and ov['body'] <= 1, f'mobile share overflow: {ov}')
                page.fill('#e12Q', '访谈'); page.wait_for_timeout(180)
                eq(page.locator('.e12-row').count(), 1, 'mobile search row')
                ok('访谈录音.mp3' in page.locator('#e12Rows').inner_text(), 'mobile search match')
                ov2 = no_overflow(page)
                ok(ov2['doc'] <= 1 and ov2['body'] <= 1, f'mobile filtered overflow: {ov2}')
                page.screenshot(path=str(SHOTS / 'share2-mobile.png'), full_page=True)
                ctx.close()
            test('手机 390×844：检索条/筛选/下载全部可见，搜索生效且无横向溢出', t_mobile)

            def t_code_share():
                ctx, page = new_page('share2-code', ignore_network=True)
                page.goto(acct.base + '/?share=' + cslug, wait_until='domcontentloaded')
                page.wait_for_selector('#e12Code', timeout=15000)
                page.fill('#e12Code', '2468'); page.click('#e12CodeGo')
                page.wait_for_selector('.e12-row', timeout=8000); page.wait_for_timeout(300)
                eq(page.locator('.e12-row').count(), 7, 'code share rows')
                href = page.locator('#e12Zip').get_attribute('href') or ''
                ok('code=2468' in href, 'zip href keeps code: ' + href)
                ok(page.locator('#e12Filter').is_visible(), 'code share filter visible')
                with page.expect_download(timeout=10000) as di:
                    page.locator('#e12Zip').click()
                ok((di.value.suggested_filename or '').endswith('.zip'), 'code zip download filename')
                ctx.close()
            test('提取码多文件分享：解锁后检索与整包下载可用，ZIP 链接携带提取码', t_code_share)

            def t_retry():
                ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
                attach_errors(ctx, errors, 'share2-retry', ignore_network=True)
                page = ctx.new_page()
                fired = {'n': 0}
                def handler(route):
                    if route.request.method == 'GET' and fired['n'] == 0:
                        fired['n'] += 1
                        route.fulfill(status=503, content_type='application/json', body='{"error":"temporary"}')
                    else:
                        route.continue_()
                page.route(re.compile(r'/s/' + re.escape(slug) + r'$'), handler)
                page.goto(acct.base + '/?share=' + slug, wait_until='domcontentloaded')
                page.wait_for_selector('#e12Share .e12-gate #e12Retry', timeout=15000); page.wait_for_timeout(650)
                ok('无法加载分享' in page.locator('.e12-gate').inner_text(), 'failure title')
                ok(page.locator('#e12Retry').is_visible(), 'retry button visible')
                page.screenshot(path=str(SHOTS / 'share2-retry.png'))
                page.locator('#e12Retry').click()
                page.wait_for_selector('.e12-row', timeout=10000); page.wait_for_timeout(350)
                eq(page.locator('.e12-row').count(), 7, 'rows after retry')
                ok(page.locator('#e12Filter').is_visible(), 'filter visible after retry')
                eq(page.locator('#e12FilterCount').inner_text(), '显示 7 / 共 7 项', 'filter count after retry')
                ok(fired['n'] == 1, 'initial request failed once')
                ctx.close()
            test('加载失败重试：首次 503 显示失败页与重新加载，点击后恢复列表与检索条', t_retry)

            def t_small_share():
                ctx, page = new_page('share2-small')
                page.goto(acct.base + '/s/' + sslug, wait_until='domcontentloaded')
                page.wait_for_selector('#e12Share .e12-title', timeout=15000); page.wait_for_timeout(350)
                eq(page.locator('.e12-row').count(), 1, 'small share row')
                eq(page.locator('#e12Filter').count(), 0, 'small share has no filter bar')
                eq(page.locator('#e12Zip').count(), 0, 'single file share has no zip button')
                eq(page.locator('.e12-row a.e12-btn.primary').count(), 1, 'single file row download kept')
                page.locator('.e12-row [data-e12pv]').click()
                page.wait_for_selector('#e12Lb #e12TextBody pre', timeout=8000)
                ok('E54 检索与整包下载验收正文' in page.locator('#e12Lb #e12TextBody').inner_text(), 'small share preview kept')
                ctx.close()
            test('单文件小分享：不渲染检索条/下载全部，原有下载/预览入口保持不变', t_small_share)

            browser.close()

        for e in errors[:10]: print(' -', e)
        passed_err = 0 if errors else 1
        if errors: print('✗ 全部浏览器上下文 console error / pageerror 为 0')
        else: print('✓ 全部浏览器上下文 console error / pageerror 为 0')
        passed = sum(1 for _, okk, _ in results if okk) + passed_err
        total = len(results) + 1
        print(f'\nE54 分享页 2.0 验收：{passed}/{total} 通过' if not errors else f'\nE54 分享页 2.0 验收：{passed}/{total} 通过（含错误项失败）')
        sys.exit(0 if passed == total else 1)
    finally:
        acct.stop()


if __name__ == '__main__':
    main()