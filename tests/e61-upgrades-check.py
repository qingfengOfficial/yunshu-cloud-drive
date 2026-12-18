#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E61 四项增强验收（Playwright / Chromium，隔离临时数据与随机端口）。
运行：python3 tests/e61-upgrades-check.py
覆盖：批量下载/移动冲突三态/进度撤销/部分失败重试；抽屉分段页签与真实分享数据；
      真实文本/CSV/Office/压缩包/图片/不支持/失败重试预览；上传配额提示；
      只读成员 UI 拦截与接口 403；中英文切换；桌面/手机截图与零意外报错。
"""
import base64, hashlib, io, json, os, shutil, socket, subprocess, sys, time, urllib.request, urllib.error, uuid, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHROMIUM = '/usr/local/bin/chromium'
SHOTS = ROOT / '.tasks' / 'e61-four-upgrades'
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
        import traceback; traceback.print_exc(limit=3)


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


class Server:
    def __init__(self):
        self.token = 'e61-token-' + uuid.uuid4().hex
        self.tmp = ROOT / ('.tmp-e61-' + str(os.getpid()))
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


def api(srv, method, path, body=None, raw=None, headers=None, token=True):
    hd = dict(headers or {})
    if token: hd['Authorization'] = 'Bearer ' + srv.token
    data = raw
    if body is not None:
        hd.setdefault('Content-Type', 'application/json'); data = json.dumps(body).encode()
    req = urllib.request.Request(srv.base + path, data=data, headers=hd, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            buf = r.read(); ct = r.headers.get('Content-Type', '')
            return r.status, (json.loads(buf) if ('json' in ct and buf) else buf)
    except urllib.error.HTTPError as e:
        buf = e.read()
        try: return e.code, json.loads(buf)
        except Exception: return e.code, buf


def api_cookie(srv, cookie, method, path, body=None, raw=None, headers=None):
    hd = dict(headers or {}); hd['Cookie'] = cookie
    hd.setdefault('Origin', srv.base); hd.setdefault('Referer', srv.base + '/'); hd.setdefault('Sec-Fetch-Site', 'same-origin')
    data = raw
    if body is not None:
        hd.setdefault('Content-Type', 'application/json'); data = json.dumps(body).encode()
    req = urllib.request.Request(srv.base + path, data=data, headers=hd, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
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


def mk_file(srv, name, parent='root', kind='code', size=0, mime='text/plain'):
    fid = 'f' + uuid.uuid4().hex[:12]
    st, js = api(srv, 'POST', '/files', {'id': fid, 'name': name, 'kind': kind, 'size': size, 'parent': parent, 'mime': mime})
    ok(st in (200, 201), f'mk_file {st} {js}')
    return fid


def upload_api(srv, name, kind, data, mime='application/octet-stream', parent='root', fid=None, cookie=None):
    if fid is None: fid = 'f' + uuid.uuid4().hex[:12]
    buf = data if isinstance(data, bytes) else data.encode('utf-8')
    if cookie is None:
        st, js = api(srv, 'POST', '/files', {'id': fid, 'name': name, 'kind': kind, 'size': len(buf), 'parent': parent, 'mime': mime})
    else:
        st, js = api_cookie(srv, cookie, 'POST', '/files', {'id': fid, 'name': name, 'kind': kind, 'size': len(buf), 'parent': parent, 'mime': mime})
    ok(st in (200, 201), f'create file {st} {js}')
    payload = {'size': len(buf), 'parts': 1, 'mime': mime, 'fingerprint': hashlib.sha256(buf).hexdigest()}
    if cookie is None:
        st, js = api(srv, 'POST', f'/files/{fid}/uploads', payload)
    else:
        st, js = api_cookie(srv, cookie, 'POST', f'/files/{fid}/uploads', payload)
    ok(st in (200, 201), f'upload session {st} {js}')
    if cookie is None:
        st, _ = api(srv, 'PUT', f'/uploads/{fid}/parts/0', raw=buf, headers={'Content-Type': 'application/octet-stream'})
        ok(st == 204, f'put part {st}')
        st, js = api(srv, 'POST', f'/uploads/{fid}/complete', {})
    else:
        st, _ = api_cookie(srv, cookie, 'PUT', f'/uploads/{fid}/parts/0', raw=buf, headers={'Content-Type': 'application/octet-stream'})
        ok(st == 204, f'put part {st}')
        st, js = api_cookie(srv, cookie, 'POST', f'/uploads/{fid}/complete', {})
    ok(st == 200, f'complete {st} {js}')
    return fid


def make_docx(text):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
            '</Types>')
        z.writestr('_rels/.rels', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
            '</Relationships>')
        z.writestr('word/document.xml', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>'
            + text + '</w:t></w:r></w:p></w:body></w:document>')
    return buf.getvalue()


def make_zip():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('说明.txt', '这是压缩包里的说明文件')
        z.writestr('目录/清单.csv', 'name,value\na,1\n')
    return buf.getvalue()


PNG_1X1 = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==')


def attach_errors(ctx, errors, label, external, base):
    def on_page(page):
        page.on('pageerror', lambda e: errors.append(f'{label}:pageerror:{e}'))
        page.on('console', lambda m: errors.append(f'{label}:console:{m.text}') if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        page.on('request', lambda r: external.append(f'{label}:{r.url}') if not (r.url.startswith(base) or r.url.startswith('data:') or r.url.startswith('blob:')) else None)
    ctx.on('page', on_page)


def wait_text(page, sel, txt, timeout=8000):
    page.wait_for_function("""([s,t]) => { const el=document.querySelector(s); return el && (el.textContent||el.value||'').includes(t); }""", arg=[sel, txt], timeout=timeout)


def no_overflow(page):
    return page.evaluate("() => document.documentElement.scrollWidth - innerWidth")


def main():
    from playwright.sync_api import sync_playwright
    SHOTS.mkdir(parents=True, exist_ok=True)
    srv = Server(); errors = []; external = []
    ids = {}
    try:
        srv.start()
        # ── 种子数据 ─────────────────────────────────────
        ids['target'] = mk_folder(srv, '目标')
        ids['dup'] = mk_file(srv, '同名.txt', parent=ids['target'])
        ids['src'] = mk_file(srv, '同名.txt')
        ids['text'] = upload_api(srv, '笔记.md', 'code', '# 标题\n这是一段中文正文，用来验证真实文本预览。\n第二行内容。\n', 'text/markdown')
        ids['csv'] = upload_api(srv, '数据.csv', 'code', '名称,数量\n苹果,3\n香蕉,5\n', 'text/csv')
        ids['docx'] = upload_api(srv, '方案.docx', 'doc', make_docx('云枢方案正文内容'), 'application/vnd.openxmlformats-officedocument.wordprocessingml.document')
        ids['zip'] = upload_api(srv, '素材包.zip', 'archive', make_zip(), 'application/zip')
        ids['png'] = upload_api(srv, '像素.png', 'image', PNG_1X1, 'image/png')
        ids['unknown'] = upload_api(srv, '未知格式.xyz', 'file', b'\x00\x01\x02\x03', 'application/octet-stream')
        ids['pdf'] = upload_api(srv, '合同.pdf', 'pdf', b'%PDF-1.4\n%%EOF\n', 'application/pdf')
        ids['longtext'] = upload_api(srv, '长文.txt', 'text', '长文内容：重试后应该出现这段文字。\n', 'text/plain')
        ids['version'] = upload_api(srv, '版本.txt', 'text', '第一版正文', 'text/plain')
        upload_api(srv, '版本.txt', 'text', '第二版正文', 'text/plain', fid=ids['version'])
        ids['retryA'] = upload_api(srv, '重试A.txt', 'text', 'AAAA', 'text/plain')
        ids['retryB'] = upload_api(srv, '重试B.txt', 'text', 'BBBB', 'text/plain')
        # 验证 Office 预览接口确实可用
        st, pv = api(srv, 'GET', f'/files/{ids["docx"]}/preview')
        eq(st, 200, f'docx preview status {pv}')
        eq(pv.get('previewKind'), 'office-text', f'docx preview kind {pv}')

        admin_cookie = login_cookie(srv, {'user': 'admin', 'token': srv.token})

        # reviewer 成员：先 editor 上传自己的文件，再降为 viewer 并重新登录
        st, V = api(srv, 'POST', '/admin/users', {'email': 'viewer@example.com', 'password': 'viewer-pass-1234', 'role': 'editor', 'quotaGB': 0.5})
        ok(st == 201, f'create viewer {st} {V}')
        vid = V['user']['id']
        st, _ = api(srv, 'PATCH', f'/admin/users/{vid}', {'role': 'editor'})
        eq(st, 200, 'set editor')
        vc_editor = login_cookie(srv, {'email': 'viewer@example.com', 'password': 'viewer-pass-1234'})
        vfile = upload_api(srv, '只读可见.txt', 'text', '只读成员可预览和下载这段内容。\n', 'text/plain', cookie=vc_editor)
        st, _ = api(srv, 'PATCH', f'/admin/users/{vid}', {'role': 'viewer'})
        eq(st, 200, 'set viewer')
        viewer_cookie = login_cookie(srv, {'email': 'viewer@example.com', 'password': 'viewer-pass-1234'})

        # ── 接口级：冲突三态与只读 403 ───────────────────
        def t_api_conflicts():
            tgt = mk_folder(srv, '冲突目标')
            existing = mk_file(srv, '同名.txt', parent=tgt)
            a = mk_file(srv, '同名.txt')
            st, js = api(srv, 'POST', '/files/batch', {'action': 'move', 'ids': [a], 'parent': tgt})
            eq(st, 409, f'conflict http {st} {js}'); eq(js.get('code'), 'NAME_CONFLICT', f'code {js}')
            st, js = api(srv, 'POST', '/files/batch', {'action': 'move', 'ids': [a], 'parent': tgt, 'onConflict': 'skip'})
            eq(st, 200, 'skip status'); eq(js['summary']['skipped'], 1, 'skip summary'); eq(js['summary']['applied'], 0, 'skip applied')
            st, js = api(srv, 'POST', '/files/batch', {'action': 'move', 'ids': [a], 'parent': tgt, 'onConflict': 'rename'})
            eq(st, 200, 'rename status'); eq(js['summary']['applied'], 1, 'rename applied')
            st, js = api(srv, 'GET', '/files'); it = [x for x in js if x['id'] == a][0]
            eq(it['parent'], tgt, 'rename moved parent'); ok('（2）' in it['name'], f'rename suffix {it["name"]}')
            b = mk_file(srv, '同名.txt')
            st, js = api(srv, 'POST', '/files/batch', {'action': 'move', 'ids': [b], 'parent': tgt, 'onConflict': 'overwrite'})
            eq(st, 200, 'overwrite status'); eq(js['summary']['applied'], 1, 'overwrite applied')
            eq(js['results'][0].get('replacedId'), existing, 'overwrite replacedId')
            st, js = api(srv, 'GET', '/files'); ex = [x for x in js if x['id'] == existing][0]
            ok(ex.get('trashed') is True, 'overwrite trashed existing')

        def t_api_viewer():
            st, js = api_cookie(srv, viewer_cookie, 'GET', '/files')
            eq(st, 200, f'viewer list {st} {js}'); ok(any(x['id'] == vfile for x in js), 'viewer list own file')
            st, js = api_cookie(srv, viewer_cookie, 'GET', f'/files/{vfile}/preview')
            eq(st, 200, 'viewer preview allowed')
            eq(js.get('previewKind'), 'text', 'viewer preview kind')
            st, raw = api_cookie(srv, viewer_cookie, 'GET', f'/files/{vfile}/content?download=1')
            eq(st, 200, 'viewer download allowed'); ok('只读成员可预览' in raw.decode('utf-8'), 'viewer download content')
            st, js = api_cookie(srv, viewer_cookie, 'PATCH', f'/files/{vfile}', {'name': 'x.txt'})
            eq(st, 403, f'viewer patch blocked {st} {js}')
            st, js = api_cookie(srv, viewer_cookie, 'POST', '/files/batch', {'action': 'trash', 'ids': [vfile]})
            eq(st, 403, f'viewer batch blocked {st} {js}')
            st, js = api_cookie(srv, viewer_cookie, 'POST', '/files', {'id': 'vx1', 'name': 'x.txt', 'kind': 'text', 'size': 0, 'parent': 'root'})
            eq(st, 403, f'viewer create blocked {st} {js}')
            st, js = api_cookie(srv, viewer_cookie, 'DELETE', f'/files/{vfile}')
            eq(st, 403, f'viewer delete blocked {st} {js}')

        test('接口：批量移动同名冲突三态（跳过/自动编号/覆盖）', t_api_conflicts)
        test('接口：只读成员可预览下载、写入与批量接口 403', t_api_viewer)

        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])
            actx = browser.new_context(viewport={'width': 1440, 'height': 900}, accept_downloads=True)
            attach_errors(actx, errors, 'desktop', external, srv.base)
            add_cookie(actx, srv.base, admin_cookie)
            page = actx.new_page()
            page.goto(srv.base + '/', wait_until='domcontentloaded')
            page.wait_for_function("() => window.__E61 && window.__E61.active && window.YUNSHU_ME && window.YUNSHU_ME.role === 'admin'", timeout=12000)
            page.wait_for_timeout(800)

            def row(fid):
                return page.locator(f'#list .row[data-id="{fid}"]')

            def open_file(fid):
                if page.locator('#drawer').is_visible() and page.locator('#drawerDetail').is_visible():
                    page.locator('#drawerClose').click(); page.wait_for_timeout(220)
                row(fid).locator('.fname').click(); page.wait_for_timeout(450)

            def close_drawer():
                if not page.locator('#drawerDetail').is_hidden():
                    page.locator('#drawerClose').click(); page.wait_for_timeout(220)

            def t_shell():
                ok(page.evaluate('window.__E61.active') is True, 'E61 not active')
                ok(page.locator('#list .row').count() >= 8, 'seed rows missing')
                eq(no_overflow(page), 0, 'desktop overflow')
                page.screenshot(path=str(SHOTS / 'desktop-main.png'))

            def t_download():
                close_drawer()
                page.locator(f'[data-check="{ids["text"]}"]').click()
                page.locator(f'[data-check="{ids["csv"]}"]').click()
                page.wait_for_timeout(200)
                ok(page.locator('#selectionBar').is_visible(), 'selection bar hidden')
                with page.expect_download(timeout=12000) as dl:
                    page.locator('#selectionBar [data-act="download"]').click()
                d = dl.value
                path = SHOTS / 'batch-download.zip'
                d.save_as(str(path))
                with zipfile.ZipFile(path) as z:
                    names = z.namelist()
                ok(len(names) >= 2, f'zip entries {names}')
                ok(any('笔记.md' in n for n in names) and any('数据.csv' in n for n in names), f'zip missing names {names}')
                path.unlink(missing_ok=True)
                page.wait_for_timeout(300)

            def t_batch_undo():
                close_drawer()
                page.locator(f'[data-check="{ids["csv"]}"]').click(); page.wait_for_timeout(180)
                page.locator('#selectionBar [data-act="delete"]').click()
                page.wait_for_selector('#e61Batch:not([hidden])', timeout=5000)
                wait_text(page, '#e61bMsg', '已完成 1 项')
                ok(row(ids['csv']).count() == 0, 'csv row still visible after trash')
                ok(page.locator('#e61bUndo').is_visible(), 'undo button missing')
                page.screenshot(path=str(SHOTS / 'batch-done.png'))
                page.locator('#e61bUndo').click()
                wait_text(page, '#e61bMsg', '已撤销上一步批量操作')
                page.wait_for_timeout(400)
                ok(row(ids['csv']).count() == 1, 'csv row not restored by undo')
                page.locator('#e61bClose').click(); page.wait_for_timeout(200)
                ok(page.locator('#e61Batch').is_hidden(), 'batch overlay did not hide')

            def t_conflict_ui():
                close_drawer()
                page.locator(f'[data-check="{ids["src"]}"]').click(); page.wait_for_timeout(180)
                page.locator('#selectionBar [data-act="move"]').click(); page.wait_for_timeout(320)
                page.locator(f'.tree-row[data-tid="{ids["target"]}"]').click(); page.wait_for_timeout(150)
                page.locator('[data-p="moveConfirm"]').click()
                page.wait_for_selector('#e61Batch:not([hidden])', timeout=5000)
                page.wait_for_selector('#e61bConflict:not([hidden])', timeout=5000)
                eq(page.locator('#e61Batch [data-e61-strategy]').count(), 3, 'strategy buttons')
                ok(page.locator('#e61Batch [data-e61-strategy="rename"]').is_visible(), 'rename strategy missing')
                ok(page.locator('#e61Batch [data-e61-strategy="skip"]').is_visible(), 'skip strategy missing')
                ok(page.locator('#e61Batch [data-e61-strategy="overwrite"]').is_visible(), 'overwrite strategy missing')
                ok('同名' in page.locator('#e61bConflict').inner_text(), 'conflict wording missing')
                page.screenshot(path=str(SHOTS / 'batch-conflict.png'))
                page.locator('#e61Batch [data-e61-strategy="rename"]').click()
                wait_text(page, '#e61bMsg', '已完成 1 项')
                page.wait_for_timeout(350)
                ok(page.locator(f'[data-check="{ids["src"]}"]').count() == 0, 'moved row still in root')
                st, js = api(srv, 'GET', '/files')
                moved = [x for x in js if x['id'] == ids['src']][0]
                eq(moved['parent'], ids['target'], 'moved parent')
                ok('（2）' in moved['name'], f'moved renamed {moved["name"]}')
                page.locator('#e61bClose').click(); page.wait_for_timeout(200)

            def t_partial_retry():
                close_drawer()
                # 真实部分失败：A 合法重命名，B 传空名称被服务端拒绝
                page.evaluate("""([a,b]) => window.__E61.batchRun('rename', [a,b], {names:{[a]:'重试A-已改.txt',[b]:''}})""", [ids['retryA'], ids['retryB']])
                page.wait_for_selector('#e61Batch:not([hidden])', timeout=5000)
                wait_text(page, '#e61bMsg', '失败 1 项', timeout=8000)
                ok(page.locator('#e61bRetry').is_visible(), 'retry button missing')
                st, js = api(srv, 'GET', '/files')
                ra = [x for x in js if x['id'] == ids['retryA']][0]
                eq(ra['name'], '重试A-已改.txt', 'partial applied A')
                page.screenshot(path=str(SHOTS / 'batch-partial.png'))
                # 修正 B 的名称后点「重试失败项」
                page.evaluate("""(b) => { const r = window.__E61.getRetry(); if (r && r.opts) { r.opts.names = r.opts.names || {}; r.opts.names[b] = '重试B-已改.txt'; } }""", ids['retryB'])
                page.locator('#e61bRetry').click()
                wait_text(page, '#e61bMsg', '已完成 1 项', timeout=8000)
                page.wait_for_timeout(350)
                st, js = api(srv, 'GET', '/files')
                rb = [x for x in js if x['id'] == ids['retryB']][0]
                eq(rb['name'], '重试B-已改.txt', 'retry B renamed')
                page.locator('#e61bClose').click(); page.wait_for_timeout(200)

            def t_drawer_tabs():
                close_drawer()
                open_file(ids['text'])
                tabs = page.locator('#e61DrawerTabs')
                ok(tabs.is_visible(), 'drawer tabs missing')
                tt = tabs.inner_text()
                ok(all(x in tt for x in ['概览', '版本', '动态', '分享']), f'tabs text {tt}')
                # 清理演示数据：无假协作者区块、无假创建时间
                ok(page.evaluate("() => document.querySelector('#drawerFaces').closest('.drawer-sec').hidden") is True, 'fake faces section visible')
                meta = page.locator('#drawerMeta').inner_text()
                ok('创建时间' not in meta, f'fake created time still present: {meta}')
                ok('admin' in meta, f'real owner missing: {meta}')
                drawer_txt = page.locator('#drawer').inner_text()
                ok('林清' not in drawer_txt and '周越' not in drawer_txt, 'fake collaborators remain in drawer')
                ok('这是一段中文正文' in page.locator('#drawerPreview').inner_text(), 'real text preview missing')
                page.screenshot(path=str(SHOTS / 'drawer-text.png'))
                # 动态页签
                tabs.locator('[data-e61-tab="activity"]').click(); page.wait_for_timeout(800)
                ok(page.locator('#drawerTimeline li').count() >= 1, 'activity timeline empty')
                # 分享页签：创建真实分享 → 关闭重开 → 列表显示真实链接 → 撤销
                tabs.locator('[data-e61-tab="shares"]').click(); page.wait_for_timeout(500)
                ok(page.locator('#e61ShareList [data-e61-share-act="create"]').is_visible(), 'create share button missing')
                page.locator('#e61ShareList [data-e61-share-act="create"]').click()
                page.wait_for_selector('#shareLink', timeout=5000)
                page.wait_for_function("""(b) => { const i=document.querySelector('#shareLink'); return i && i.value && i.value.startsWith(b + '/?share='); }""", arg=srv.base, timeout=8000)
                real_link = page.locator('#shareLink').input_value()
                ok('yun.sh' not in real_link and real_link.startswith(srv.base + '/?share='), f'fake share link {real_link}')
                page.locator('#drawerClose').click(); page.wait_for_timeout(300)
                open_file(ids['text'])
                page.locator('#e61DrawerTabs [data-e61-tab="shares"]').click(); page.wait_for_timeout(900)
                page.wait_for_selector('.e61-share-item', timeout=6000)
                txt = page.locator('#e61ShareList').inner_text()
                ok(srv.base + '/?share=' in txt and 'yun.sh' not in txt, f'real shares list {txt}')
                ok('复制链接' in txt and '撤销' in txt, 'share actions missing')
                page.screenshot(path=str(SHOTS / 'drawer-shares.png'))
                page.once('dialog', lambda d: d.accept())
                page.locator('.e61-share-item [data-e61-share-act="revoke"]').click()
                page.wait_for_function("() => { const l=document.querySelector('#e61ShareList'); return l && l.textContent.includes('暂无分享链接'); }", timeout=6000)
                # 版本页签：打开有历史版本的文件
                close_drawer(); open_file(ids['version'])
                page.locator('#e61DrawerTabs [data-e61-tab="versions"]').click(); page.wait_for_timeout(900)
                vtxt = page.locator('#drawerVers').inner_text()
                ok('当前版本' in vtxt and '第一版正文' not in vtxt, f'versions panel {vtxt}')
                ok(page.locator('#drawerVers li').count() >= 2, f'versions count {page.locator("#drawerVers li").count()}')
                # 文件夹：版本页签禁用提示
                close_drawer(); open_file(ids['target'])
                ok(page.locator('#e61DrawerTabs [data-e61-tab="versions"]').get_attribute('aria-disabled') == 'true', 'folder versions not disabled')
                ok('文件夹不记录版本历史' in page.locator('#drawerVers').inner_text(), 'folder version note missing')
                close_drawer()

            def t_previews():
                close_drawer(); open_file(ids['csv'])
                page.wait_for_selector('#drawerPreview table', timeout=6000)
                ok('苹果' in page.locator('#drawerPreview').inner_text(), 'csv content missing')
                ok(page.locator('#drawerPreview .e22-csv').count() == 1, 'csv renderer missing')
                close_drawer(); open_file(ids['docx'])
                page.wait_for_selector('#drawerPreview .e61-pv-tag', timeout=6000)
                ok('Office 只读文本提取' in page.locator('#drawerPreview').inner_text(), 'office label missing')
                ok('云枢方案正文内容' in page.locator('#drawerPreview .e61-pre').inner_text(), 'office text missing')
                page.screenshot(path=str(SHOTS / 'drawer-docx.png'))
                close_drawer(); open_file(ids['zip'])
                page.wait_for_selector('#drawerPreview .e61-zip-list li', timeout=6000)
                zt = page.locator('#drawerPreview').inner_text()
                ok('说明.txt' in zt and '清单.csv' in zt, f'zip list {zt}')
                close_drawer(); open_file(ids['png'])
                page.wait_for_selector('#drawerPreview img.e61-pv-media', timeout=6000)
                page.wait_for_function("() => { const i=document.querySelector('#drawerPreview img.e61-pv-media'); return i && i.complete && i.naturalWidth > 0; }", timeout=5000)
                close_drawer(); open_file(ids['unknown'])
                page.wait_for_function("() => { const p=document.querySelector('#drawerPreview'); return p && p.textContent.includes('该格式暂不支持在线预览'); }", timeout=5000)
                ok(page.locator(f'#drawerPreview [data-download="{ids["unknown"]}"]').is_visible(), 'download fallback missing')
                page.screenshot(path=str(SHOTS / 'drawer-unsupported.png'))
                # 错误态与重试
                state = {'forced': 0}
                def handler(route):
                    state['forced'] += 1
                    route.fulfill(status=500, content_type='application/json', body=json.dumps({'error': 'forced preview failure'}))
                page.route(f'**/files/{ids["longtext"]}/preview', handler)
                close_drawer(); open_file(ids['longtext'])
                page.wait_for_function("() => { const p=document.querySelector('#drawerPreview'); return p && p.textContent.includes('预览读取失败'); }", timeout=6000)
                ok(page.locator('#drawerPreview [data-e61-pv-retry]').is_visible(), 'preview retry button missing')
                page.screenshot(path=str(SHOTS / 'drawer-preview-error.png'))
                page.unroute(f'**/files/{ids["longtext"]}/preview')
                page.locator('#drawerPreview [data-e61-pv-retry]').click()
                page.wait_for_function("() => { const p=document.querySelector('#drawerPreview'); return p && p.textContent.includes('重试后应该出现这段文字'); }", timeout=6000)
                ok(state['forced'] >= 1, 'forced failure not hit')
                close_drawer()

            def t_quota_hint():
                page.evaluate("""() => {
                  const q = document.querySelector('#queue');
                  const l = document.querySelector('#queueList');
                  q.classList.add('is-on');
                  const el = document.createElement('div'); el.className='q-item'; el._file={size: 2 * 1024 * 1024 * 1024}; el.innerHTML='<div class="qs">x</div>';
                  l.appendChild(el); el.id='e61-fake-q';
                }""")
                page.wait_for_function("() => { const b=document.querySelector('#e61Quota'); return b && !b.hidden && b.classList.contains('is-warn') && b.textContent.includes('超出'); }", timeout=3000)
                ok('超出剩余' in page.locator('#e61Quota').inner_text(), 'quota warn text missing')
                page.evaluate("""() => { const e=document.querySelector('#e61-fake-q'); if(e) e.remove(); const q=document.querySelector('#queue'); q.classList.remove('is-on'); }""")

            def t_i18n_en():
                en = actx.new_page(); en.goto(srv.base + '/?lang=en', wait_until='domcontentloaded'); en.wait_for_timeout(1500)
                en.locator(f'#list .row[data-id="{ids["text"]}"] .fname').click(); en.wait_for_timeout(700)
                tt = en.locator('#e61DrawerTabs').inner_text()
                ok(all(x in tt for x in ['Overview', 'Version', 'Activity', 'Share']), f'en tabs {tt}')
                ok('概览' not in tt and '动态' not in tt, f'en tabs still zh {tt}')
                eq(no_overflow(en), 0, 'en desktop overflow')
                en.screenshot(path=str(SHOTS / 'drawer-en.png'))
                en.close()
                en2 = actx.new_page(); en2.goto(srv.base + '/?lang=en', wait_until='domcontentloaded'); en2.wait_for_timeout(1300)
                en2.locator(f'#list .row[data-id="{ids["unknown"]}"] .fname').click(); en2.wait_for_timeout(700)
                ok('Online preview is not supported for this format' in en2.locator('#drawerPreview').inner_text(), 'en unsupported text not translated')
                en2.close()

            def t_mobile():
                mctx = browser.new_context(viewport={'width': 390, 'height': 844}, accept_downloads=True)
                attach_errors(mctx, errors, 'mobile', external, srv.base)
                add_cookie(mctx, srv.base, admin_cookie)
                mp = mctx.new_page(); mp.goto(srv.base + '/', wait_until='domcontentloaded'); mp.wait_for_timeout(1600)
                eq(no_overflow(mp), 0, 'mobile main overflow')
                mp.locator(f'#list .row[data-id="{ids["text"]}"] .fname').click(); mp.wait_for_timeout(800)
                ok(mp.locator('#e61DrawerTabs').is_visible(), 'mobile drawer tabs missing')
                eq(no_overflow(mp), 0, 'mobile drawer overflow')
                mp.screenshot(path=str(SHOTS / 'drawer-mobile.png'))
                mctx.close()

            test('桌面主界面：E61 激活、种子数据与无横向溢出', t_shell)
            test('批量下载：多选打包真实 ZIP 并含全部文件', t_download)
            test('批量移入回收站：进度浮层、撤销还原与关闭', t_batch_undo)
            test('批量移动同名冲突：三态选择 UI 与自动编号落地', t_conflict_ui)
            test('批量部分失败：失败项保留、重试成功', t_partial_retry)
            test('详情抽屉：分段页签、真实数据清理、真实分享创建重开撤销、版本与文件夹禁用', t_drawer_tabs)
            test('真实预览：CSV/Office/压缩包/图片/不支持/失败重试', t_previews)
            test('上传队列：配额余量与超限预警', t_quota_hint)
            test('英文界面：E61 页签与预览文案翻译', t_i18n_en)
            test('手机端：详情抽屉页签与无横向溢出', t_mobile)

            def t_viewer_ui():
                vctx = browser.new_context(viewport={'width': 1440, 'height': 900}, accept_downloads=True)
                attach_errors(vctx, errors, 'viewer', external, srv.base)
                add_cookie(vctx, srv.base, viewer_cookie)
                vp = vctx.new_page(); vp.goto(srv.base + '/', wait_until='domcontentloaded')
                vp.wait_for_function("() => window.YUNSHU_ME && window.YUNSHU_ME.role === 'viewer' && document.body.classList.contains('ys-readonly')", timeout=12000)
                vp.wait_for_timeout(500)
                ok(vp.locator('#e61ReadOnly').is_visible(), 'readonly banner missing')
                ok('只读成员' in vp.locator('#e61ReadOnly').inner_text(), 'banner text missing')
                ok(not vp.locator('#uploadBtn').is_visible(), 'upload button visible in read-only')
                ok(not vp.locator('#newFolderBtn').is_visible(), 'new folder visible in read-only')
                vp.locator(f'[data-check="{vfile}"]').click(); vp.wait_for_timeout(220)
                ok(vp.locator('#selectionBar').is_visible(), 'selection bar not visible for viewer')
                for act in ['share', 'move', 'rename', 'star', 'delete']:
                    ok(not vp.locator(f'#selectionBar [data-act="{act}"]').is_visible(), f'write batch {act} visible in read-only')
                ok(vp.locator('#selectionBar [data-act="download"]').is_visible(), 'download hidden in read-only')
                with vp.expect_download(timeout=10000) as dl:
                    vp.locator('#selectionBar [data-act="download"]').click()
                ok(dl.value.suggested_filename.endswith('.txt'), f'viewer download name {dl.value.suggested_filename}')
                vp.wait_for_timeout(250)
                vp.locator(f'#list .row[data-id="{vfile}"] .fname').click(); vp.wait_for_timeout(700)
                ok('只读成员可预览' in vp.locator('#drawerPreview').inner_text(), 'viewer preview missing')
                for qa in ['share', 'star', 'move']:
                    ok(not vp.locator(f'#drawerQA [data-qa="{qa}"]').is_visible(), f'drawer write action {qa} visible')
                ok(not vp.locator('#drawerShare').is_visible(), 'drawer share settings visible')
                vp.locator('#drawerClose').click(); vp.wait_for_timeout(250)
                # 拖放拦截
                vp.evaluate("() => window.dispatchEvent(new DragEvent('drop', {bubbles:true, cancelable:true, dataTransfer:new DataTransfer()}))")
                vp.wait_for_timeout(200)
                ok('只读成员不能上传文件' in vp.locator('#toasts').inner_text(), 'readonly drop toast missing')
                eq(no_overflow(vp), 0, 'viewer desktop overflow')
                vp.screenshot(path=str(SHOTS / 'readonly-desktop.png'))
                # 手机只读
                vmctx = browser.new_context(viewport={'width': 390, 'height': 844})
                attach_errors(vmctx, errors, 'viewer-mobile', external, srv.base)
                add_cookie(vmctx, srv.base, viewer_cookie)
                vmp = vmctx.new_page(); vmp.goto(srv.base + '/', wait_until='domcontentloaded')
                vmp.wait_for_function("() => document.body.classList.contains('ys-readonly')", timeout=10000)
                vmp.wait_for_timeout(500)
                ok(vmp.locator('#e61ReadOnly').is_visible(), 'mobile readonly banner missing')
                eq(no_overflow(vmp), 0, 'viewer mobile overflow')
                vmp.screenshot(path=str(SHOTS / 'readonly-mobile.png'))
                vmctx.close(); vctx.close()

            test('只读成员界面：横幅、写操作隐藏/拦截、下载与预览可用', t_viewer_ui)

            # 关闭主页面后检查错误与外链
            actx.close()

            def t_errors():
                ok(not errors, 'page/console errors: ' + ' | '.join(errors[:5]))
                ok(not external, 'external requests: ' + ' | '.join(external[:5]))

            test('零 pageerror/console error 与零外部请求', t_errors)
            browser.close()

    finally:
        srv.stop()
    failed = [x for x in results if not x[1]]
    print(f'\nE61 验收：{len(results)-len(failed)}/{len(results)} 通过')
    if failed:
        sys.exit(1)


if __name__ == '__main__':
    main()
