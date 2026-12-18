#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E64 在线文档创作与编辑验收（API + Playwright/Chromium，隔离临时数据与随机端口）。
运行：python3 tests/e64-editor-check.py
覆盖：新建文档/扩展名/重名/配额；PUT 保存自动历史版本与保留上限；ETag 冲突 409；
      权限/类型/大小/NUL/回收站/跨账户边界；新建弹层动效与 Markdown 预览；已有文档编辑保存；
      草稿恢复/丢弃/清除；冲突重载与覆盖；键盘与焦点；英文切换；只读成员；手机布局；动效降级；零报错零外链。
"""
import hashlib, json, os, re, shutil, socket, subprocess, sys, time, urllib.request, urllib.error, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHROMIUM = '/usr/local/bin/chromium'
SHOTS = ROOT / '.tasks' / 'e64-doc-editor'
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
        import traceback; traceback.print_exc(limit=4)


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


class Server:
    def __init__(self):
        self.token = 'e64-token-' + uuid.uuid4().hex
        self.tmp = ROOT / ('.tmp-e64-' + str(os.getpid()))
        self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'
        self.proc = None; self.port = 0; self.base = ''

    def start(self):
        self.port = free_port(); self.base = f'http://127.0.0.1:{self.port}'
        self.tmp.mkdir(parents=True, exist_ok=True)
        cfg = {'port': self.port, 'host': '127.0.0.1', 'accessMode': 'account', 'dataDir': str(self.data),
               'token': self.token, 'serveStatic': True, 'injectToken': False, 'quotaGB': 0.00003,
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


def api(srv, method, path, body=None, raw=None, headers=None, token=True, cookie=None):
    hd = dict(headers or {})
    if token: hd['Authorization'] = 'Bearer ' + srv.token
    if cookie: hd['Cookie'] = cookie
    if cookie and method not in ('GET', 'HEAD'):
        hd.setdefault('Origin', srv.base); hd.setdefault('Referer', srv.base + '/'); hd.setdefault('Sec-Fetch-Site', 'same-origin')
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


def upload_api(srv, name, data='E64 内容\n', parent='root', kind='code', mime='text/plain'):
    fid = 'f' + uuid.uuid4().hex[:12]
    buf = data.encode('utf-8') if isinstance(data, str) else data
    st, js = api(srv, 'POST', '/files', {'id': fid, 'name': name, 'kind': kind, 'size': len(buf), 'parent': parent, 'mime': mime})
    ok(st in (200, 201), f'create file {st} {js}')
    st, js = api(srv, 'POST', f'/files/{fid}/uploads', {'size': len(buf), 'parts': 1, 'mime': mime, 'fingerprint': hashlib.sha256(buf).hexdigest()})
    ok(st in (200, 201), f'upload session {st} {js}')
    st, _ = api(srv, 'PUT', f'/uploads/{fid}/parts/0', raw=buf, headers={'Content-Type': 'application/octet-stream'})
    ok(st == 204, f'put part {st}')
    st, js = api(srv, 'POST', f'/uploads/{fid}/complete', {})
    ok(st == 200, f'complete {st} {js}')
    return fid


def attach_errors(ctx, errors, label, external, base):
    def on_page(page):
        page.on('pageerror', lambda e: errors.append(f'{label}:pageerror:{e}'))
        page.on('console', lambda m: errors.append(f'{label}:console:{m.text}') if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        page.on('request', lambda r: external.append(f'{label}:{r.url}') if not (r.url.startswith(base) or r.url.startswith('data:') or r.url.startswith('blob:') or r.url.startswith('chrome-extension:') or r.url.startswith('chrome:')) else None)
    ctx.on('page', on_page)


def get_item(srv, name):
    st, items = api(srv, 'GET', '/files')
    ok(st == 200, f'get files {st}')
    for it in items:
        if it.get('name') == name:
            return it
    raise AssertionError(f'item not found: {name}')


def main():
    from playwright.sync_api import sync_playwright
    SHOTS.mkdir(parents=True, exist_ok=True)
    srv = Server(); srv.start()
    errors, external = [], []
    browser = None
    try:
        admin_cookie = login_cookie(srv, {'user': 'admin', 'token': srv.token})
        st, V = api(srv, 'POST', '/admin/users', {'email': 'viewer@example.com', 'password': 'viewer-pass-1234', 'role': 'viewer', 'quotaGB': 0.5})
        ok(st == 201, f'create viewer {st} {V}')
        viewer_cookie = login_cookie(srv, {'email': 'viewer@example.com', 'password': 'viewer-pass-1234'})
        st, E = api(srv, 'POST', '/admin/users', {'email': 'editor@example.com', 'password': 'editor-pass-1234', 'role': 'editor', 'quotaGB': 0.5})
        ok(st == 201, f'create editor {st} {E}')
        editor_cookie = login_cookie(srv, {'email': 'editor@example.com', 'password': 'editor-pass-1234'})

        # 预置真实文件：可编辑文本、不可编辑 PDF、回收站文本
        meeting_id = upload_api(srv, 'E64-会议纪要.md', '# 会议纪要\n\n- 第一项\n- 第二项\n')
        pdf_id = upload_api(srv, 'E64-二进制.pdf', b'%PDF-1.4\nE64 dummy\n', kind='pdf', mime='application/pdf')
        trashed_id = upload_api(srv, 'E64-已回收.txt', '回收站文本\n')
        st, _ = api(srv, 'DELETE', f'/files/{trashed_id}')
        ok(st in (200, 204), f'trash file {st}')

        # ══════════ A. 服务端 API 验收 ══════════
        created = {}

        def api_create():
            st, js = api(srv, 'POST', '/files/doc', {'name': 'API笔记', 'content': '# API 笔记\n\n第一版', 'ext': '.txt'})
            ok(st == 201, f'create doc {st} {js}')
            it = js['item']; created['api'] = it
            eq(it['name'], 'API笔记.txt', 'auto ext .txt'); eq(it['kind'], 'code', 'doc kind')
            ok(it['size'] == len('# API 笔记\n\n第一版'.encode('utf-8')), 'size'); ok(it['etag'], 'etag missing')
            st, body = api(srv, 'GET', f"/files/{it['id']}/content")
            eq(body.decode('utf-8'), '# API 笔记\n\n第一版', 'stored content')
            st, js2 = api(srv, 'POST', '/files/doc', {'name': 'API笔记.txt', 'content': '副本', 'ext': '.txt'})
            ok(st == 201, f'dup create {st}')
            eq(js2['item']['name'], 'API笔记 (2).txt', 'duplicate doc name')
            st, js3 = api(srv, 'POST', '/files/doc', {'name': '默认文档', 'content': 'm'})
            ok(st == 201 and js3['item']['name'] == '默认文档.md', f'default md ext: {st} {js3}')
            st, js4 = api(srv, 'POST', '/files/doc', {'name': '太长的文档', 'content': 'x' * 2000000})
            ok(st == 413, f'2MiB create cap should be 413, got {st}')
            st, js5 = api(srv, 'POST', '/files/doc', {'name': '超过配额', 'content': 'x' * 40000})
            ok(st == 413, f'quota create should be 413, got {st}')
            st, act = api(srv, 'GET', '/activity?limit=10')
            ok(st == 200 and any(a.get('type') == 'file_create' and a.get('name') == 'API笔记.txt' for a in act.get('items', [])), 'create activity missing')
        test('服务端：新建文档、自动扩展名、重名避让、大小与配额上限', api_create)

        def api_edit_versions():
            fid = created['api']['id']; v1 = '# API 笔记\n\n第一版'
            it = get_item(srv, 'API笔记.txt'); e1 = it['etag']
            st, r2 = api(srv, 'PUT', f'/files/{fid}/content', raw='# 第二版\n\n更新内容'.encode(), headers={'Content-Type': 'text/plain; charset=utf-8', 'If-Match': e1})
            ok(st == 200, f'edit v2 {st} {r2}')
            ok(r2.get('version') and r2['version'].get('id'), 'snapshot version missing on first edit')
            ok(r2['etag'] != e1, 'etag should change')
            eq(r2['item']['size'], len('# 第二版\n\n更新内容'.encode()), 'updated size')
            st, old = api(srv, 'GET', f"/files/{fid}/versions/{r2['version']['id']}/content")
            eq(old.decode('utf-8'), v1, 'old snapshot content')
            e2 = r2['etag']
            st, r3 = api(srv, 'PUT', f'/files/{fid}/content', raw='# 第三版\n\n再更新'.encode(), headers={'Content-Type': 'text/plain', 'If-Match': e2})
            ok(st == 200 and r3.get('version'), f'edit v3 {st}')
            st, r4 = api(srv, 'PUT', f'/files/{fid}/content', raw='# 第四版\n\n继续更新'.encode(), headers={'Content-Type': 'text/plain', 'If-Match': r3['etag']})
            ok(st == 200, f'edit v4 {st}')
            st, vl = api(srv, 'GET', f'/files/{fid}/versions')
            eq(len(vl['versions']), 2, 'versionMaxCount=2 should trim oldest')
            # 陈旧 ETag 冲突
            st, c = api(srv, 'PUT', f'/files/{fid}/content', raw='冲突写入'.encode(), headers={'Content-Type': 'text/plain', 'If-Match': e1})
            eq(st, 409, 'stale If-Match status'); eq(c.get('code'), 'EDIT_CONFLICT', 'conflict code')
            eq(c.get('etag'), r4['etag'], 'conflict returns latest etag')
            st, cur = api(srv, 'GET', f'/files/{fid}/content')
            eq(cur.decode('utf-8'), '# 第四版\n\n继续更新', 'conflict must not overwrite content')
            # 旧上传文件同样保存快照
            it = get_item(srv, 'E64-会议纪要.md')
            st, rm = api(srv, 'PUT', f"/files/{meeting_id}/content", raw='# 会议纪要\n\n- 第一项\n- 第二项\n- 第三项\n'.encode(), headers={'Content-Type': 'text/plain', 'If-Match': it['etag']})
            ok(st == 200 and rm.get('version'), f'meeting edit {st} {rm}')
            st, oldm = api(srv, 'GET', f"/files/{meeting_id}/versions/{rm['version']['id']}/content")
            ok('- 第三项' not in oldm.decode('utf-8'), 'snapshot should hold pre-edit content')
            st, act = api(srv, 'GET', '/activity?limit=10')
            ok(any(a.get('type') == 'edit' and a.get('name') == 'E64-会议纪要.md' for a in act.get('items', [])), 'edit activity missing')
        test('服务端：编辑保存自动快照、版本保留上限与 ETag 冲突 409', api_edit_versions)

        def api_guards():
            # 不可编辑格式
            st, js = api(srv, 'PUT', f'/files/{pdf_id}/content', raw=b'text', headers={'Content-Type': 'text/plain'})
            eq(st, 415, 'binary file edit should be 415')
            # NUL 与大体积
            st, _ = api(srv, 'PUT', f'/files/{meeting_id}/content', raw=b'abc\x00def', headers={'Content-Type': 'text/plain'})
            eq(st, 400, 'NUL should be 400')
            st, _ = api(srv, 'PUT', f'/files/{meeting_id}/content', raw=b'x' * (2 * 1024 * 1024 + 1), headers={'Content-Type': 'text/plain'})
            eq(st, 413, 'oversize edit should be 413')
            # 回收站与跨账户
            st, _ = api(srv, 'PUT', f'/files/{trashed_id}/content', raw=b'x', headers={'Content-Type': 'text/plain'})
            ok(st in (404, 409), f'trashed edit should be rejected, got {st}')
            st, _ = api(srv, 'PUT', f'/files/{meeting_id}/content', raw=b'hack', headers={'Content-Type': 'text/plain'}, token=False, cookie=editor_cookie)
            eq(st, 404, 'cross-owner edit should 404')
            # 只读成员与编辑者
            st, _ = api(srv, 'POST', '/files/doc', {'name': 'v', 'content': 'x'}, token=False, cookie=viewer_cookie)
            eq(st, 403, 'viewer create should 403')
            st, _ = api(srv, 'PUT', f'/files/{meeting_id}/content', raw=b'v', headers={'Content-Type': 'text/plain'}, token=False, cookie=viewer_cookie)
            eq(st, 403, 'viewer edit should 403')
            # 只读成员自己的空空间也不可新建
            st, _ = api(srv, 'POST', '/files/doc', {'name': 'viewer-doc', 'content': 'nope'}, token=False, cookie=viewer_cookie)
            eq(st, 403, 'viewer create own should 403')
            # 编辑者可以在自己的空间创建
            st, r = api(srv, 'POST', '/files/doc', {'name': '编辑者文档', 'content': 'editor'}, token=False, cookie=editor_cookie)
            ok(st == 201, f'editor create should work: {st} {r}')
            # 文件夹父级与类型
            st, r = api(srv, 'POST', '/files/doc', {'name': 'bad parent', 'content': 'x', 'parent': 'missing-folder'})
            ok(st == 409, f'missing parent should 409, got {st}')
            st, _ = api(srv, 'POST', '/files/doc', {'name': '目录穿越', 'content': 'x', 'parent': '../etc'})
            ok(st in (400, 409), f'bad parent path should reject, got {st}')
        test('服务端：权限、类型、输入边界、回收站与跨账户保护', api_guards)

        # ══════════ B. 浏览器 UI 验收 ══════════
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])

            ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
            attach_errors(ctx, errors, 'admin', external, srv.base)
            add_cookie(ctx, srv.base, admin_cookie)
            page = ctx.new_page()
            page.goto(srv.base + '/', wait_until='domcontentloaded')
            page.wait_for_function("() => window.__E64 && window.__E64.active && window.YUNSHU_ME && window.YUNSHU_ME.role === 'admin' && document.getElementById('newDocBtn') && document.documentElement.dataset.e63Account === '1'", timeout=15000)
            page.wait_for_timeout(350)

            def wait_modal_closed():
                page.wait_for_function("() => { const e = document.getElementById('e64Editor'); return e && e.hidden && !e.classList.contains('is-open'); }", timeout=4000)

            def open_existing_drawer(name):
                # 点击列表行打开详情抽屉（若当前抽屉是其他文件先关掉搜索等状态）
                row = page.locator('.row', has_text=name).first
                row.wait_for(state='visible', timeout=8000)
                row.click()
                page.wait_for_function("(nm) => { const el = document.getElementById('drawerName'); return document.getElementById('content').classList.contains('with-drawer') && el && el.textContent === nm; }", arg=name, timeout=5000)
                page.wait_for_timeout(250)

            doc_name_for_ui = 'UI 复盘文档.md'
            doc_content = '# 季度复盘\n\n- 营收增长 18%\n- 客户留存 92%\n\n**重点**：下一季度保持节奏，推进重点客户。'

            def ui_new_doc():
                eq(page.locator('#newDocBtn').is_visible(), True, 'newDocBtn should be visible on desktop')
                page.locator('#newDocBtn').click()
                page.wait_for_selector('#e64Editor:not([hidden])', timeout=3000)
                page.wait_for_timeout(320)
                info = page.evaluate("""() => {
                  const ed = document.getElementById('e64Editor'), card = ed.querySelector('.e64-card'), sc = ed.querySelector('.e64-scrim');
                  const cs = getComputedStyle(card), scs = getComputedStyle(sc);
                  const r = card.getBoundingClientRect();
                  return { open: ed.classList.contains('is-open'), hidden: ed.hidden, opacity: cs.opacity, transform: cs.transform,
                    cardTransition: cs.transitionDuration, scrimTransition: scs.transitionDuration,
                    active: document.activeElement && document.activeElement.id, focusIn: card.contains(document.activeElement),
                    newRowHidden: document.getElementById('e64NewRow').hidden, target: document.getElementById('e64Target').textContent,
                    previewHidden: document.getElementById('e64PreviewBtn').hidden,
                    title: document.getElementById('e64Title').textContent,
                    inView: r.left >= 0 && r.right <= innerWidth && r.top >= 0 && r.bottom <= innerHeight };
                }""")
                ok(info['open'] and not info['hidden'], f'modal not open: {info}')
                eq(info['opacity'], '1', 'card opacity'); eq(info['transform'], 'none', 'card transform')
                ok('0.2' in info['cardTransition'] or '0.24' in info['cardTransition'], 'card transition missing: ' + str(info['cardTransition']))
                ok(info['focusIn'], 'focus should be inside modal: ' + str(info))
                eq(info['newRowHidden'], False, 'new doc row should show')
                eq(info['target'], '我的文件', 'new doc target')
                eq(info['previewHidden'], False, 'markdown preview button should show')
                ok(info['inView'], 'modal outside desktop viewport')
                # 填写内容
                page.locator('#e64DocName').fill('UI 复盘文档')
                page.locator('#e64DocExt').select_option('.md')
                page.locator('#e64Text').fill(doc_content)
                page.wait_for_timeout(420)
                cnt = page.locator('#e64Count').text_content()
                ok('字符' in cnt and '行' in cnt and 'B' in cnt, 'count text missing: ' + cnt)
                # 本机草稿写入
                draft = page.evaluate("""() => { const out = {}; for (let i=0;i<localStorage.length;i++){ const k=localStorage.key(i); if(k.indexOf('yunshu.e64.draft.')===0) out[k]=localStorage.getItem(k); } return out; }""")
                ok(len(draft) >= 1, 'draft should be stored in localStorage')
                page.locator('#e64PreviewBtn').click()
                page.wait_for_selector('#e64Body.show-preview', timeout=1500)
                page.wait_for_timeout(120)
                pv = page.evaluate("""() => { const p = document.getElementById('e64PreviewInner'); return { h1: p.querySelector('h1') && p.querySelector('h1').textContent, lis: [...p.querySelectorAll('li')].map(x=>x.textContent), strong: p.querySelector('strong') && p.querySelector('strong').textContent, imgs: p.querySelectorAll('img,script').length }; }""")
                eq(pv['h1'], '季度复盘', 'markdown h1'); eq(len(pv['lis']), 2, 'markdown list items'); eq(pv['strong'], '重点', 'markdown strong'); eq(pv['imgs'], 0, 'no injected html')
                page.screenshot(path=str(SHOTS / 'desktop-new.png'))
                page.locator('#e64Save').click()
                wait_modal_closed()
                page.wait_for_function("() => document.getElementById('drawerName') && document.getElementById('drawerName').textContent === 'UI 复盘文档.md'", timeout=6000)
                page.wait_for_timeout(600)
                item = get_item(srv, 'UI 复盘文档.md')
                st, body = api(srv, 'GET', f"/files/{item['id']}/content")
                eq(body.decode('utf-8'), doc_content, 'saved new doc content')
                draft_after = page.evaluate("""() => { for (let i=0;i<localStorage.length;i++){ if(String(localStorage.key(i)).indexOf('yunshu.e64.draft.')===0) return localStorage.getItem(localStorage.key(i)); } return null; }""")
                ok(draft_after is None, 'draft should clear after save')
                eq(page.locator('#drawerEdit').is_visible(), True, 'edit button should show for saved new doc')
                page.wait_for_timeout(300)
                page.screenshot(path=str(SHOTS / 'desktop-saved.png'))
                info2 = page.evaluate("() => ({ name: document.getElementById('drawerName').textContent, pv: (document.getElementById('drawerPreview').innerText || '').slice(0,300) })")
                ok('季度复盘' in info2['pv'], 'drawer preview should include saved content: ' + str(info2))
            test('UI 桌面：新建弹层动效、实时预览、字数统计、草稿暂存与保存闭环', ui_new_doc)

            def ui_edit_existing():
                open_existing_drawer('E64-会议纪要.md')
                eq(page.locator('#drawerEdit').is_visible(), True, 'edit button visible for md')
                page.locator('#drawerEdit').click()
                page.wait_for_selector('#e64Editor:not([hidden])', timeout=3000)
                page.wait_for_timeout(280)
                eq(page.locator('#e64Title').text_content(), 'E64-会议纪要.md', 'existing title')
                val = page.locator('#e64Text').input_value()
                ok('# 会议纪要' in val and '- 第一项' in val, 'existing content should load: ' + val[:80])
                ok(page.evaluate("() => document.querySelector('.e64-card').contains(document.activeElement)"), 'focus should be inside modal')
                page.locator('#e64Text').fill(val.rstrip() + '\n- 第四项（在线补充）\n')
                page.screenshot(path=str(SHOTS / 'desktop-existing.png'))
                page.locator('#e64Save').click()
                wait_modal_closed()
                page.wait_for_function("() => document.getElementById('drawerName') && document.getElementById('drawerName').textContent === 'E64-会议纪要.md'", timeout=5000)
                page.wait_for_function("() => document.getElementById('drawerPreview').innerText.includes('第四项（在线补充）')", timeout=7000)
                st, vl = api(srv, 'GET', f'/files/{meeting_id}/versions')
                ok(len(vl['versions']) >= 2, 'version list should grow after edit: ' + str(len(vl['versions'])))
                page.wait_for_function("() => { const l = document.getElementById('drawerVers'); return l && /历史版本/.test(l.innerText); }", timeout=6000)
                page.wait_for_timeout(300)
                page.screenshot(path=str(SHOTS / 'desktop-version-after-edit.png'))
                # 不可编辑文件不应显示编辑入口
                open_existing_drawer('E64-二进制.pdf')
                eq(page.locator('#drawerEdit').is_visible(), False, 'pdf should not show edit button')
                open_existing_drawer('E64-会议纪要.md')
            test('UI 已有文档：编辑加载内容、保存刷新预览并新增历史版本；PDF 无编辑入口', ui_edit_existing)

            def ui_draft():
                open_existing_drawer('E64-会议纪要.md')
                page.locator('#drawerEdit').click()
                page.wait_for_selector('#e64Editor:not([hidden])', timeout=3000); page.wait_for_timeout(250)
                base = page.locator('#e64Text').input_value()
                draft_text = base.rstrip() + '\n本机未保存草稿内容 E64\n'
                page.locator('#e64Text').fill(draft_text)
                page.wait_for_timeout(450)
                page.once('dialog', lambda d: d.accept())
                page.locator('#e64Cancel').click()
                wait_modal_closed()
                # 再次打开：发现草稿
                page.locator('#drawerEdit').click()
                page.wait_for_selector('#e64Editor:not([hidden])', timeout=3000); page.wait_for_timeout(250)
                eq(page.locator('#e64DraftBar').is_visible(), True, 'draft bar should be visible after reopen')
                ok('字符' in page.locator('#e64DraftMeta').text_content(), 'draft meta missing')
                page.screenshot(path=str(SHOTS / 'desktop-draft.png'))
                page.locator('#e64DraftRestore').click()
                page.wait_for_timeout(150)
                eq(page.locator('#e64DraftBar').is_visible(), False, 'draft bar hides after restore')
                ok('本机未保存草稿内容 E64' in page.locator('#e64Text').input_value(), 'draft content not restored')
                # 再关闭后重新打开 -> 丢弃草稿
                page.once('dialog', lambda d: d.accept())
                page.locator('#e64Cancel').click(); wait_modal_closed()
                page.locator('#drawerEdit').click()
                page.wait_for_selector('#e64Editor:not([hidden])', timeout=3000); page.wait_for_timeout(250)
                eq(page.locator('#e64DraftBar').is_visible(), True, 'draft bar should reappear')
                page.locator('#e64DraftDiscard').click(); page.wait_for_timeout(120)
                eq(page.locator('#e64DraftBar').is_visible(), False, 'draft bar hides after discard')
                cur = page.locator('#e64Text').input_value()
                ok('本机未保存草稿内容 E64' not in cur and '第四项（在线补充）' in cur, 'discard should revert to saved content')
                st, vl = api(srv, 'GET', f'/files/{meeting_id}/versions')
                ok(page.evaluate("() => window.__E64.snapshot().dirty") is False, 'discard should reset dirty')
                page.keyboard.press('Escape'); wait_modal_closed()
            test('UI 草稿：本机保存、重开提示、恢复草稿与丢弃回退', ui_draft)

            def ui_conflict():
                open_existing_drawer('E64-会议纪要.md')
                page.locator('#drawerEdit').click()
                page.wait_for_selector('#e64Editor:not([hidden])', timeout=3000); page.wait_for_timeout(250)
                # 外部设备直接更新
                it = get_item(srv, 'E64-会议纪要.md')
                ext_text = '# 云端外部更新\n\n- 另一台设备写入\n'
                st, rr = api(srv, 'PUT', f"/files/{meeting_id}/content", raw=ext_text.encode(), headers={'Content-Type': 'text/plain', 'If-Match': it['etag']})
                ok(st == 200, f'external update failed {st} {rr}')
                page.locator('#e64Text').fill(page.locator('#e64Text').input_value() + '\n本机待保存（冲突）\n')
                page.locator('#e64Save').click()
                page.wait_for_selector('#e64ConflictBar:not([hidden])', timeout=5000)
                eq(page.locator('#e64Save').is_visible(), False, 'save button hides while conflict unresolved')
                ok('本机待保存（冲突）' in page.locator('#e64Text').input_value(), 'local text must remain during conflict')
                eq(page.evaluate("() => window.__E64.snapshot().conflict"), True, 'snapshot conflict flag')
                page.screenshot(path=str(SHOTS / 'desktop-conflict.png'))
                # 重新载入最新
                page.locator('#e64ConflictReload').click()
                page.wait_for_function("() => document.getElementById('e64ConflictBar').hidden", timeout=3000)
                page.wait_for_timeout(150)
                eq(page.locator('#e64Text').input_value(), ext_text, 'reload should show latest cloud text')
                eq(page.locator('#e64Save').is_visible(), True, 'save visible after reload')
                ok(page.evaluate("() => !window.__E64.snapshot().conflict && !window.__E64.snapshot().dirty"), 'reload should clear conflict/dirty')
                page.locator('#e64Text').fill(ext_text + '\n重载后继续编辑\n')
                page.locator('#e64Save').click(); wait_modal_closed()
                st, cur = api(srv, 'GET', f'/files/{meeting_id}/content')
                ok('重载后继续编辑' in cur.decode('utf-8'), 'edit after reload should save')
                # 覆盖保存路径
                open_existing_drawer('E64-会议纪要.md')
                page.locator('#drawerEdit').click(); page.wait_for_selector('#e64Editor:not([hidden])', timeout=3000); page.wait_for_timeout(250)
                it = get_item(srv, 'E64-会议纪要.md')
                ext2 = '# 第二次外部更新\n\n- 用于覆盖保存测试\n'
                st, _ = api(srv, 'PUT', f"/files/{meeting_id}/content", raw=ext2.encode(), headers={'Content-Type': 'text/plain', 'If-Match': it['etag']})
                ok(st == 200, 'second external update')
                local2 = '# 本地覆盖版本\n\n- 保留本机修改\n'
                page.locator('#e64Text').fill(local2)
                page.locator('#e64Save').click()
                page.wait_for_selector('#e64ConflictBar:not([hidden])', timeout=5000)
                page.locator('#e64ConflictForce').click()
                wait_modal_closed()
                st, cur2 = api(srv, 'GET', f'/files/{meeting_id}/content')
                eq(cur2.decode('utf-8'), local2, 'force save should overwrite with local text')
                st, vl = api(srv, 'GET', f'/files/{meeting_id}/versions')
                ok(any(v.get('size') == len(ext2.encode('utf-8')) for v in vl['versions']), 'force save should snapshot external version')
            test('UI ETag 冲突：外部更新触发冲突条、重新载入与覆盖保存', ui_conflict)

            def ui_keyboard_focus():
                open_existing_drawer('E64-会议纪要.md')
                page.locator('#drawerEdit').click(); page.wait_for_selector('#e64Editor:not([hidden])', timeout=3000); page.wait_for_timeout(250)
                # 焦点陷阱：Tab 多次仍停留在弹层内
                for _ in range(18):
                    page.keyboard.press('Tab')
                    ok(page.evaluate("() => document.querySelector('.e64-card').contains(document.activeElement)"), 'focus escaped modal during Tab')
                # Ctrl+S 保存
                cur = page.locator('#e64Text').input_value()
                page.locator('#e64Text').fill(cur + '\n键盘快捷键保存\n')
                page.keyboard.press('Control+s')
                wait_modal_closed()
                st, saved = api(srv, 'GET', f'/files/{meeting_id}/content')
                ok('键盘快捷键保存' in saved.decode('utf-8'), 'Ctrl+S did not save')
                # Esc 关闭（无修改）并归还焦点
                page.wait_for_function("() => document.getElementById('drawerName') && document.getElementById('drawerName').textContent === 'E64-会议纪要.md'", timeout=5000)
                page.wait_for_timeout(250)
                page.locator('#drawerEdit').click(); page.wait_for_selector('#e64Editor:not([hidden])', timeout=3000); page.wait_for_timeout(250)
                page.keyboard.press('Escape'); wait_modal_closed()
                page.wait_for_function("() => document.getElementById('drawerEdit') && document.activeElement === document.getElementById('drawerEdit')", timeout=3000)
            test('UI 键盘与焦点：Tab 陷阱、Ctrl+S 保存、Esc 关闭并归还焦点', ui_keyboard_focus)

            def ui_english():
                open_existing_drawer('UI 复盘文档.md')
                page.locator('#langBtn').click()
                page.wait_for_function("() => localStorage.getItem('yunshu.lang') === 'en'", timeout=3000)
                page.wait_for_timeout(300)
                page.locator('#newDocBtn').click()
                page.wait_for_selector('#e64Editor:not([hidden])', timeout=3000)
                page.wait_for_timeout(280)
                page.wait_for_function("() => document.getElementById('e64Title').textContent.trim() === 'New document'", timeout=3000)
                info = page.evaluate("""() => ({ title: document.getElementById('e64Title').textContent.trim(), save: document.getElementById('e64Save').textContent.trim(),
                  cancel: document.getElementById('e64Cancel').textContent.trim(), prev: document.getElementById('e64PreviewLabel').textContent.trim(),
                  target: document.getElementById('e64Target').textContent.trim(), eyebrow: document.getElementById('e64Eyebrow').textContent.trim() })""")
                eq(info['title'], 'New document', 'en title'); eq(info['save'], 'Save', 'en save'); eq(info['cancel'], 'Cancel', 'en cancel')
                eq(info['prev'], 'Preview', 'en preview'); eq(info['target'], 'My files', 'en target folder')
                page.locator('#e64Text').fill('# Weekly\n\n- Item one\n- Item two')
                page.locator('#e64PreviewBtn').click()
                page.wait_for_selector('#e64Body.show-preview', timeout=1500); page.wait_for_timeout(200)
                bar = page.locator('.e64-preview-bar span').first.text_content()
                ok(bar.strip() == 'Live preview', 'en preview bar: ' + str(bar))
                cnt = page.locator('#e64Count').text_content()
                ok('Chars' in cnt and 'Lines' in cnt, 'en counts not translated: ' + cnt)
                page.screenshot(path=str(SHOTS / 'desktop-en.png'))
                page.once('dialog', lambda d: d.accept())
                page.keyboard.press('Escape'); wait_modal_closed()
                page.locator('#langBtn').click()
                page.wait_for_function("() => localStorage.getItem('yunshu.lang') === 'zh'", timeout=3000)
                page.wait_for_timeout(250)
            test('UI 英文：弹层标题、按钮、预览栏与动态字数统计随语言切换', ui_english)

            def ui_reduced():
                page.evaluate("() => { document.documentElement.dataset.anim = 'off'; }")
                page.locator('#newDocBtn').click()
                page.wait_for_selector('#e64Editor:not([hidden])', timeout=3000); page.wait_for_timeout(80)
                info = page.evaluate("""() => { const c = document.querySelector('.e64-card'), s = document.querySelector('.e64-scrim'); return { ct: getComputedStyle(c).transitionDuration, st: getComputedStyle(s).transitionDuration, op: getComputedStyle(c).opacity }; }""")
                ok(info['ct'] in ('0s', '0s, 0s') or info['ct'].replace('0s','').strip() == '', 'data-anim=off card transition: ' + str(info))
                ok(info['st'].replace('0s','').strip() == '', 'data-anim=off scrim transition: ' + str(info))
                eq(info['op'], '1', 'data-anim=off should show instantly')
                page.keyboard.press('Escape')
                page.wait_for_function("() => document.getElementById('e64Editor').hidden", timeout=800)
                page.evaluate("() => { delete document.documentElement.dataset.anim; }")
            test('UI 动效降级：data-anim=off 关闭过渡并即时显隐', ui_reduced)

            # 零错误检查（主上下文）
            def ui_noerrors_admin():
                ok(not errors, 'console/page errors: ' + str(errors))
                ok(not external, 'external requests: ' + str(external))
            test('管理员上下文：零 console/pageerror、零外部请求', ui_noerrors_admin)
            ctx.close()

            # ── 英文初始加载（lang=en）也验证一次静态入口翻译 ──
            # ── 只读成员上下文 ──
            def ui_viewer():
                vctx = browser.new_context(viewport={'width': 1280, 'height': 800})
                attach_errors(vctx, errors, 'viewer', external, srv.base)
                add_cookie(vctx, srv.base, viewer_cookie)
                vp = vctx.new_page()
                vp.goto(srv.base + '/', wait_until='domcontentloaded')
                vp.wait_for_function("() => window.__E64 && window.__E64.active && window.YUNSHU_ME && window.YUNSHU_ME.role === 'viewer' && document.body.classList.contains('ys-readonly')", timeout=15000)
                vp.wait_for_timeout(350)
                eq(vp.locator('#newDocBtn').is_visible(), False, 'viewer must not see newDocBtn')
                vp.evaluate("() => window.__E64.openNew()")
                vp.wait_for_timeout(200)
                eq(vp.evaluate("() => !window.__E64.snapshot().open && document.getElementById('e64Editor') === null"), True, 'viewer openNew must not open modal')
                vp.screenshot(path=str(SHOTS / 'readonly.png'))
                vctx.close()
            test('只读成员：隐藏新建入口、脚本调用被拦截、界面只读条可见', ui_viewer)

            # ── 手机 390×844 ──
            def ui_mobile():
                mctx = browser.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
                attach_errors(mctx, errors, 'mobile', external, srv.base)
                add_cookie(mctx, srv.base, admin_cookie)
                mp = mctx.new_page()
                mp.goto(srv.base + '/', wait_until='domcontentloaded')
                mp.wait_for_function("() => window.__E64 && window.__E64.active && window.YUNSHU_ME && window.YUNSHU_ME.role === 'admin' && document.getElementById('newDocBtn')", timeout=15000)
                mp.wait_for_timeout(350)
                eq(mp.locator('#newDocBtn').is_visible(), True, 'mobile newDocBtn visible')
                box = mp.locator('#newDocBtn').bounding_box()
                ok(box and box['width'] >= 36 and box['height'] >= 36, f'mobile newDocBtn too small: {box}')
                mp.locator('#newDocBtn').click()
                mp.wait_for_selector('#e64Editor:not([hidden])', timeout=3000); mp.wait_for_timeout(320)
                info = mp.evaluate("""() => { const ed=document.getElementById('e64Editor'), card=ed.querySelector('.e64-card'), ta=document.getElementById('e64Text'); const r=card.getBoundingClientRect();
                  return { w: r.width, h: r.height, vw: innerWidth, vh: innerHeight, sw: document.documentElement.scrollWidth, csw: card.scrollWidth, cw: card.clientWidth,
                    saveVisible: document.getElementById('e64Save').getBoundingClientRect().right <= innerWidth + 1, nameVisible: document.getElementById('e64DocName').getBoundingClientRect().width > 60,
                    taVisible: ta.getBoundingClientRect().height > 120, active: document.activeElement && document.activeElement.id }; }""")
                ok(abs(info['w'] - info['vw']) <= 1 and abs(info['h'] - info['vh']) <= 1, f'mobile modal not full screen: {info}')
                ok(info['sw'] <= info['vw'] and info['csw'] <= info['cw'] + 1, f'mobile horizontal overflow: {info}')
                ok(info['saveVisible'] and info['nameVisible'] and info['taVisible'], f'mobile controls missing: {info}')
                mp.locator('#e64DocName').fill('移动端笔记')
                mp.locator('#e64Text').fill('# 移动端笔记\n\n- 列表一\n- 列表二\n')
                mp.wait_for_timeout(250)
                mp.screenshot(path=str(SHOTS / 'mobile-editor.png'))
                mp.locator('#e64PreviewBtn').click()
                mp.wait_for_selector('#e64Body.show-preview', timeout=1500); mp.wait_for_timeout(280)
                pinfo = mp.evaluate("""() => { const p=document.getElementById('e64Preview'), back=document.getElementById('e64PreviewBack'); const r=p.getBoundingClientRect();
                  return { display: getComputedStyle(p).display, w: r.width, vw: innerWidth, h1: p.querySelector('h1') && p.querySelector('h1').textContent,
                    backVisible: getComputedStyle(back).display !== 'none', overflow: document.documentElement.scrollWidth <= innerWidth, csw: p.scrollWidth, cw: p.clientWidth }; }""")
                eq(pinfo['display'], 'block', 'mobile preview display'); ok(abs(pinfo['w'] - pinfo['vw']) <= 2, f'mobile preview width: {pinfo}')
                eq(pinfo['h1'], '移动端笔记', 'mobile preview h1'); ok(pinfo['backVisible'], 'mobile back-to-editor missing')
                ok(pinfo['overflow'] and pinfo['csw'] <= pinfo['cw'] + 1, f'mobile preview overflow: {pinfo}')
                mp.screenshot(path=str(SHOTS / 'mobile-preview.png'))
                mp.locator('#e64PreviewBack').click(); mp.wait_for_timeout(200)
                eq(mp.evaluate("() => !document.getElementById('e64Body').classList.contains('show-preview')"), True, 'mobile back should hide preview')
                mp.locator('#e64Save').click()
                mp.wait_for_function("() => document.getElementById('e64Editor').hidden", timeout=5000)
                item = get_item(srv, '移动端笔记.md')
                st, body = api(srv, 'GET', f"/files/{item['id']}/content")
                ok('列表二' in body.decode('utf-8'), 'mobile created doc content')
                mctx.close()
            test('UI 手机 390×844：满屏编辑弹层、预览覆盖切换、保存成功且无横向溢出', ui_mobile)

            # ── prefers-reduced-motion ──
            def ui_reduced_motion():
                rctx = browser.new_context(viewport={'width': 1280, 'height': 800}, reduced_motion='reduce')
                attach_errors(rctx, errors, 'reduced', external, srv.base)
                add_cookie(rctx, srv.base, admin_cookie)
                rp = rctx.new_page()
                rp.goto(srv.base + '/', wait_until='domcontentloaded')
                rp.wait_for_function("() => window.__E64 && window.__E64.active && window.YUNSHU_ME && window.YUNSHU_ME.role === 'admin'", timeout=15000)
                rp.wait_for_timeout(300)
                rp.locator('#newDocBtn').click()
                rp.wait_for_selector('#e64Editor:not([hidden])', timeout=3000); rp.wait_for_timeout(100)
                info = rp.evaluate("""() => { const c=document.querySelector('.e64-card'), s=document.querySelector('.e64-scrim'); return { ct: getComputedStyle(c).transitionDuration, st: getComputedStyle(s).transitionDuration, op: getComputedStyle(c).opacity, anim: getComputedStyle(c).animationName }; }""")
                ok(info['ct'].replace('0s','').strip() == '' and info['st'].replace('0s','').strip() == '', f'reduced motion transition not disabled: {info}')
                eq(info['op'], '1', 'reduced motion card should be visible immediately')
                rp.keyboard.press('Escape')
                rp.wait_for_function("() => document.getElementById('e64Editor').hidden", timeout=400)
                rctx.close()
            test('UI 减少动效：prefers-reduced-motion 下零过渡并即时关闭', ui_reduced_motion)

            # 最终零错误检查
            def ui_noerrors_all():
                ok(not errors, 'console/page errors: ' + str(errors))
                ok(not external, 'external requests: ' + str(external))
            test('全上下文：零 console/pageerror、零外部请求', ui_noerrors_all)
    finally:
        try:
            if browser: browser.close()
        except Exception:
            pass
        srv.stop()

    passed = sum(1 for _, okk, _ in results if okk)
    print(f'\n=== E64 结果：{passed}/{len(results)} 通过 ===')
    sys.exit(0 if passed == len(results) else 1)


if __name__ == '__main__':
    main()
