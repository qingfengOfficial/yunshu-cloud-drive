#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E66 协作分享与通知闭环验收（API + Playwright/Chromium 隔离环境）。
覆盖：分享在线编辑（版本、活动、通知、权限）、编辑冲突摘要与载入/覆盖、限定登录账户、
      通知列表/未读/标记已读/点击跳转、个人中心入口、E64 另存副本、英文、手机、只读成员、动效降级。
"""
import hashlib, json, os, shutil, socket, subprocess, sys, time, urllib.request, urllib.error, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHROMIUM = '/usr/local/bin/chromium'
SHOTS = ROOT / '.tasks' / 'e66-collab-notify'
results = []

def ok(cond, msg=''):
    if not cond: raise AssertionError(msg or 'assertion failed')
def eq(a, b, msg=''):
    if a != b: raise AssertionError(f'{msg}: got {a!r}, expected {b!r}')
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
        self.token = 'e66-token-' + uuid.uuid4().hex
        self.tmp = ROOT / ('.tmp-e66-' + str(os.getpid()))
        self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'
        self.proc = None; self.port = 0; self.base = ''
    def start(self):
        self.port = free_port(); self.base = f'http://127.0.0.1:{self.port}'
        self.tmp.mkdir(parents=True, exist_ok=True)
        cfg = {'port': self.port, 'host': '127.0.0.1', 'accessMode': 'account', 'dataDir': str(self.data),
               'token': self.token, 'serveStatic': True, 'injectToken': False, 'quotaGB': 0.5,
               'maxFileGB': 0.1, 'zipLimitGB': 0.2, 'downloadCacheGB': 0.5, 'versionMaxCount': 3,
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
        shutil.rmtree(self.tmp, ignore_errors=True)

def api(srv, method, path, body=None, raw=None, headers=None, token=True, cookie=None):
    hd = dict(headers or {})
    if token: hd['Authorization'] = 'Bearer ' + srv.token
    if cookie: hd['Cookie'] = cookie
    data = raw.encode() if isinstance(raw, str) else raw
    if body is not None:
        hd.setdefault('Content-Type', 'application/json'); data = json.dumps(body).encode()
    req = urllib.request.Request(srv.base + path, data=data, headers=hd, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            buf = r.read(); ct = r.headers.get('Content-Type', '')
            val = json.loads(buf) if ('json' in ct and buf) else buf
            return r.status, val, dict(r.headers)
    except urllib.error.HTTPError as e:
        buf = e.read()
        try: return e.code, json.loads(buf), dict(e.headers)
        except Exception: return e.code, buf, dict(e.headers)

def login_cookie(srv, body):
    req = urllib.request.Request(srv.base + '/auth/login', data=json.dumps(body).encode(),
                                 headers={'Content-Type': 'application/json'}, method='POST')
    with urllib.request.urlopen(req, timeout=10) as r:
        sc = r.headers.get('Set-Cookie', '')
    ok(sc, 'login did not return Set-Cookie')
    return sc.split(';')[0]
def add_cookie(ctx, base, cookie):
    name, val = cookie.split('=', 1); ctx.add_cookies([{'name': name, 'value': val, 'url': base}])
def upload_api(srv, name, data='E66 内容\n', parent='root', kind='code', mime='text/plain'):
    fid = 'f' + uuid.uuid4().hex[:12]
    buf = data.encode('utf-8') if isinstance(data, str) else data
    st, js, _ = api(srv, 'POST', '/files', {'id': fid, 'name': name, 'kind': kind, 'size': len(buf), 'parent': parent, 'mime': mime})
    ok(st in (200, 201), f'create file {st} {js}')
    st, js, _ = api(srv, 'POST', f'/files/{fid}/uploads', {'size': len(buf), 'parts': 1, 'mime': mime, 'fingerprint': hashlib.sha256(buf).hexdigest()})
    ok(st in (200, 201), f'upload session {st} {js}')
    st, _, _ = api(srv, 'PUT', f'/uploads/{fid}/parts/0', raw=buf, headers={'Content-Type': 'application/octet-stream'})
    ok(st == 204, f'put part {st}')
    st, js, _ = api(srv, 'POST', f'/uploads/{fid}/complete', {}); ok(st == 200, f'complete {st} {js}')
    return fid
def attach_errors(ctx, errors, label, external, base):
    def on_page(page):
        page.on('pageerror', lambda e: errors.append(f'{label}:pageerror:{e}'))
        page.on('console', lambda m: errors.append(f'{label}:console:{m.text}') if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        page.on('request', lambda r: external.append(f'{label}:{r.url}') if not (r.url.startswith(base) or r.url.startswith('data:') or r.url.startswith('blob:') or r.url.startswith('chrome-extension:') or r.url.startswith('chrome:')) else None)
    ctx.on('page', on_page)

def main():
    from playwright.sync_api import sync_playwright
    SHOTS.mkdir(parents=True, exist_ok=True)
    srv = Server(); srv.start()
    errors, external = [], []
    browser = None
    try:
        admin_cookie = login_cookie(srv, {'user': 'admin', 'token': srv.token})
        st, V, _ = api(srv, 'POST', '/admin/users', {'email': 'viewer@example.com', 'password': 'viewer-pass-1234', 'role': 'viewer', 'quotaGB': 0.5})
        ok(st == 201, f'create viewer {st} {V}')
        viewer_cookie = login_cookie(srv, {'email': 'viewer@example.com', 'password': 'viewer-pass-1234'})
        doc_id = upload_api(srv, 'E66-协作.md', '# 协作文档\n\n初始正文。\n')
        doc2_id = upload_api(srv, 'E66-副本冲突.md', '# 副本冲突\n\n原始内容。\n')

        # ── 1 API: 分享在线编辑 / 版本 / 活动 / 通知 ──
        share_slug = {}
        def api_share_edit():
            st, sh, _ = api(srv, 'POST', '/shares', {'ids':[doc_id], 'code':'2468', 'perm':'edit', 'allowComments':True, 'expiryDays':7})
            ok(st == 201, f'create edit share {st} {sh}')
            eq(sh['perm'], 'edit', 'share perm edit'); eq(sh['requireLogin'], False, 'requireLogin default false')
            slug = sh['slug']; share_slug['edit'] = slug
            st, got, _ = api(srv, 'GET', f'/s/{slug}?code=2468', token=False)
            eq(st, 200, f'guest get share {st} {got}'); eq(got['perm'], 'edit', 'guest sees perm edit')
            st, _, _ = api(srv, 'PUT', f'/s/{slug}/content/{doc_id}', raw='no code', headers={'Content-Type':'text/plain'}, token=False)
            eq(st, 401, 'guest PUT without code 401')
            st, r, hdr = api(srv, 'PUT', f'/s/{slug}/content/{doc_id}?code=2468', raw='# 协作文档\n\n访客第一次编辑。\n'.encode(), headers={'Content-Type':'text/plain'}, token=False)
            eq(st, 200, f'guest edit {st} {r}'); ok(r.get('etag'), 'etag returned'); ok(r.get('version'), 'version snapshot created')
            st, body, _ = api(srv, 'GET', f'/s/{slug}/content/{doc_id}?code=2468', token=False)
            ok('访客第一次编辑' in body.decode('utf-8'), 'content updated on disk')
            # 冲突：旧 ETag → 409 含 current.size/etag
            old_etag = r['etag']
            st, r2, _ = api(srv, 'PUT', f'/s/{slug}/content/{doc_id}?code=2468', raw='第二次编辑'.encode(), headers={'Content-Type':'text/plain','If-Match':old_etag}, token=False)
            eq(st, 200, 'same etag edit ok'); new_etag = r2['etag']
            st, conf, _ = api(srv, 'PUT', f'/s/{slug}/content/{doc_id}?code=2468', raw='冲突写入'.encode(), headers={'Content-Type':'text/plain','If-Match':old_etag}, token=False)
            eq(st, 409, 'stale etag conflict 409'); eq(conf.get('code'), 'EDIT_CONFLICT', 'conflict code'); ok(conf.get('current',{}).get('size',0) > 0, 'conflict current size')
            st, act, _ = api(srv, 'GET', '/activity?limit=20')
            ok(st == 200 and any(a.get('type') == 'edit' for a in act.get('items', [])), f'activity edit recorded {st}')
            st, nt, _ = api(srv, 'GET', '/notifications?limit=30')
            eq(st, 200, 'notifications get'); ok(nt['unread'] >= 2, f'unread after edits {nt}')
            ok(any(n['type'] == 'share_edit' and n.get('itemId') == doc_id and n.get('share') == slug for n in nt['items']), 'share_edit notification')
        test('API 分享在线编辑：权限/版本/ETag 冲突 409/活动/通知', api_share_edit)

        # ── 2 API: 限定登录账户分享 ──
        def api_require_login():
            st, sh, _ = api(srv, 'POST', '/shares', {'ids':[doc_id], 'code':'1357', 'perm':'view', 'requireLogin':True, 'expiryDays':7})
            eq(st, 201, f'create login share {st} {sh}'); eq(sh['requireLogin'], True, 'requireLogin saved')
            slug = sh['slug']; share_slug['login'] = slug
            st, js, _ = api(srv, 'GET', f'/s/{slug}?code=1357', token=False)
            eq(st, 401, 'guest without cookie 401'); eq(js.get('code'), 'login-required', 'login-required code')
            st, js, _ = api(srv, 'GET', f'/s/{slug}?code=1357', token=False, cookie=admin_cookie)
            eq(st, 200, f'logged-in cookie can open {st} {js}')
            st, js, _ = api(srv, 'GET', f'/s/{slug}?code=1357', token=False, cookie=viewer_cookie)
            eq(st, 200, 'other signed-in account can open')
            # 通知已读 + viewer 可标已读（写入门例外）
            st, nt, _ = api(srv, 'GET', '/notifications?limit=30')
            ids = [n['id'] for n in nt['items'][:2]]
            st, rr, _ = api(srv, 'POST', '/notifications/read', {'ids': ids})
            eq(st, 200, f'mark read {st} {rr}'); ok(rr['changed'] >= 1, 'changed count')
            st, vr, _ = api(srv, 'POST', '/notifications/read', {'all': True}, token=False, cookie=viewer_cookie, headers={'Origin': srv.base})
            eq(st, 200, f'viewer mark read allowed {st} {vr}')
            # 留言 & 投递通知
            st, c, _ = api(srv, 'POST', f'/s/{share_slug["edit"]}/comments?code=2468', {'name':'留言访客','text':'协作留言'}, token=False)
            eq(st, 201, f'comment post {st} {c}')
            st, fld, _ = api(srv, 'POST', '/files', {'id':'f'+uuid.uuid4().hex[:12], 'name':'E66-接收箱', 'kind':'folder', 'size':0, 'parent':'root', 'mime':''})
            eq(st, 201, f'create folder {st}')
            folder_id = fld['id']
            st, drop, _ = api(srv, 'POST', '/shares', {'ids':[folder_id], 'perm':'drop', 'expiryDays':7})
            eq(st, 201, f'create drop {st} {drop}')
            st, up, _ = api(srv, 'POST', f'/s/{drop["slug"]}/upload?name=drop-%s.txt' % uuid.uuid4().hex[:4], raw=b'drop body', headers={'Content-Type':'application/octet-stream'}, token=False)
            eq(st, 201, f'drop upload {st} {up}')
            st, nt, _ = api(srv, 'GET', '/notifications?limit=50')
            types = [n['type'] for n in nt['items']]
            ok('comment' in types, f'comment notification missing {types}'); ok('drop' in types, f'drop notification missing {types}')
        test('API 限定登录账户、留言/投递通知与只读成员标已读', api_require_login)

        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])
            ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
            attach_errors(ctx, errors, 'admin', external, srv.base)
            add_cookie(ctx, srv.base, admin_cookie)
            page = ctx.new_page()
            page.goto(srv.base + '/', wait_until='domcontentloaded')
            page.wait_for_function("() => window.__E64 && window.__E64.active && window.__E66 && window.__E66.version === 'E66' && window.YUNSHU_ME && window.YUNSHU_ME.role === 'admin'", timeout=15000)
            page.wait_for_selector('#e66NotifBtn:not([hidden])', timeout=8000)
            page.wait_for_timeout(400)

            # fresh notifications for unread UI
            api(srv, 'POST', f'/s/{share_slug["edit"]}/comments?code=2468', {'name':'界面访客','text':'给主人一条未读通知'}, token=False)

            def ui_bell_and_jump():
                page.evaluate("() => window.__E66.refresh()")
                page.wait_for_function("() => window.__E66.state().unread > 0 && !document.getElementById('e66NotifBadge').hidden", timeout=5000)
                before = page.evaluate("() => window.__E66.state().unread")
                badge = page.locator('#e66NotifBadge').text_content().strip()
                ok(badge and badge != '0', f'badge visible: {badge}')
                page.locator('#e66NotifBtn').click()
                page.wait_for_selector('#e66NotifPanel:not([hidden])', timeout=2000)
                page.wait_for_timeout(250)
                info = page.evaluate("""() => { const p=document.getElementById('e66NotifPanel'); const r=p.getBoundingClientRect();
                  return { title: document.getElementById('e66NpTitle').textContent, count: p.querySelectorAll('.e66-np-item').length,
                    unread: p.querySelectorAll('.e66-np-item.is-unread').length, w: Math.round(r.width), right: Math.round(innerWidth - r.right), readAll: document.getElementById('e66NpReadAll').textContent, expanded: document.getElementById('e66NotifBtn').getAttribute('aria-expanded') }; }""")
                eq(info['title'], '消息通知', 'panel title'); ok(info['count'] >= 3, f'notification items {info}')
                ok(info['unread'] >= 1, f'unread items {info}'); ok(info['w'] >= 300 and info['w'] <= 400, f'panel width {info}')
                eq(info['unread'] if False else info['expanded'], 'true', 'bell aria-expanded')
                page.screenshot(path=str(SHOTS / 'desktop-notifications.png'))
                # 点击第一条未读通知 → 标记已读并跳转打开该项目抽屉
                page.locator('.e66-np-item.is-unread').first.click()
                page.wait_for_function("() => document.getElementById('content').classList.contains('with-drawer') && document.getElementById('drawerName').textContent === 'E66-协作.md'", timeout=4000)
                eq(page.locator('#e66NotifPanel').is_visible(), False, 'panel closes after jump')
                page.evaluate("() => window.__E66.refresh()")
                page.wait_for_timeout(350)
                after = page.evaluate("() => window.__E66.state().unread")
                ok(after < before, f'clicked notification marked read: {before} -> {after}')
                # 全部标为已读
                page.locator('#e66NotifBtn').click(); page.wait_for_selector('#e66NotifPanel:not([hidden])', timeout=2000)
                page.locator('#e66NpReadAll').click()
                page.wait_for_function("() => window.__E66.state().unread === 0 && document.getElementById('e66NotifBadge').hidden", timeout=4000)
                page.keyboard.press('Escape')
                page.wait_for_function("() => document.getElementById('e66NotifPanel').hidden", timeout=2000)
            test('UI 顶栏通知：未读数、面板列表、点击标记已读并打开对应文件、全部已读、Esc', ui_bell_and_jump)

            def ui_account_center():
                page.locator('.topbar .avatar').click()
                page.wait_for_selector('#pfPop:not([hidden])', timeout=2500)
                page.wait_for_selector('#e66PfNotif', timeout=2500)
                txt = page.locator('#e66PfNotifLabel').text_content()
                eq(txt, '消息通知', 'account notification entry label')
                page.screenshot(path=str(SHOTS / 'desktop-account-entry.png'))
                page.locator('#e66PfNotif').click()
                page.wait_for_selector('#e66NotifPanel:not([hidden])', timeout=2500)
                page.wait_for_function("() => document.getElementById('pfPop').hidden || document.getElementById('pfPop').getAttribute('data-open') !== '1'", timeout=2000)
                page.keyboard.press('Escape')
                page.wait_for_timeout(120)
            test('UI 个人中心：消息通知入口与未读徽标，点击打开通知面板', ui_account_center)

            share_ui = {'slug': ''}
            def ui_share_settings():
                # 打开文件抽屉 → 分享设置
                page.locator('.row', has_text='E66-协作.md').first.click()
                page.wait_for_function("() => document.getElementById('drawerName') && document.getElementById('drawerName').textContent === 'E66-协作.md'", timeout=4000)
                page.locator('#drawerShare').click()
                page.wait_for_selector('#e66LoginField', timeout=3000)
                page.wait_for_selector('.e66-perm-edit', timeout=2000)
                eq(page.locator('.e66-perm-edit').text_content().strip(), '在线编辑', 'edit perm button')
                page.locator('.e66-perm-edit').click()
                page.wait_for_function("() => document.querySelector('.e66-perm-edit') && document.querySelector('.e66-perm-edit').classList.contains('is-on')", timeout=3000)
                page.wait_for_selector('#e66RequireLogin', timeout=2000)
                page.locator('#e66RequireLogin').check()
                page.wait_for_function("() => { const c=document.getElementById('e66RequireLogin'); return c && c.checked; }", timeout=3000)
                page.wait_for_function("() => { const i=document.getElementById('shareLink'); return i && /\\/\\?share=[a-f0-9]+/.test(i.value); }", timeout=4000)
                link = page.locator('#shareLink').input_value()
                import re
                m = re.search(r'share=([a-f0-9]+)', link); ok(m, 'share link parsed')
                slug = m.group(1); share_ui['slug'] = slug
                page.wait_for_timeout(300)
                st, shares, _ = api(srv, 'GET', '/shares')
                got = next((x for x in shares if x['slug'] == slug), None)
                ok(got, f'ui share exists {slug}'); eq(got['perm'], 'edit', 'ui share perm edit'); eq(got['requireLogin'], True, 'ui share requireLogin true')
                share_ui['code'] = got.get('code') or ''
                page.screenshot(path=str(SHOTS / 'desktop-share-settings.png'))
                page.locator('#drawerPanel [data-p="close"]').first.click()
                page.keyboard.press('Escape')
                page.wait_for_timeout(200)
            test('UI 分享设置：在线编辑权限与限定登录账户开关写入分享', ui_share_settings)

            # ── 访客编辑分享页（新上下文，无登录） ──
            gctx = browser.new_context(viewport={'width': 1280, 'height': 860})
            attach_errors(gctx, errors, 'guest', external, srv.base)
            gpage = gctx.new_page()
            slug = share_ui.get('slug') or share_slug['edit']
            # 因为上面 UI 分享已开启 requireLogin，访客应看到登录门槛
            def ui_guest_login_gate():
                gpage.goto(srv.base + '/?share=' + slug, wait_until='domcontentloaded')
                gpage.wait_for_selector('.e12-gate', timeout=8000)
                gpage.wait_for_timeout(300)
                txt = gpage.locator('.e12-gate').inner_text()
                ok('仅登录账户可访问' in txt, f'login gate text: {txt[:120]}')
                ok(gpage.locator('#e66LoginRetry').is_visible(), 'retry button visible')
                gpage.screenshot(path=str(SHOTS / 'guest-login-gate.png'))
                # 登录后的 owner 上下文打开应正常显示列表
                c = share_ui.get('code') or ''
                p2 = ctx.new_page(); p2.goto(srv.base + '/?share=' + slug + (('&code=' + c) if c else ''), wait_until='domcontentloaded')
                p2.wait_for_selector('.e12-wrap .e12-ledger', timeout=8000)
                ok(p2.locator('.e12-title').inner_text().strip() != '', 'logged-in sees share page')
                p2.close()
            test('UI 限定登录分享：未登录显示登录门槛，已登录可正常打开', ui_guest_login_gate)
            gctx.close()

            # 关闭 requireLogin 后再测试编辑冲突流程（复用 API 创建公开 edit share 新文件）
            edit_doc = upload_api(srv, 'E66-协同编辑.md', '# 协同编辑\n\n第一版正文。\n')
            st, sh2, _ = api(srv, 'POST', '/shares', {'ids':[edit_doc], 'code':'8642', 'perm':'edit', 'allowComments':True, 'expiryDays':7})
            eq(st, 201, f'create edit share2 {st} {sh2}')
            slug2 = sh2['slug']

            g2 = browser.new_context(viewport={'width': 1280, 'height': 860})
            attach_errors(g2, errors, 'guestA', external, srv.base)
            ga = g2.new_page(); ga.goto(srv.base + '/?share=' + slug2 + '&code=8642', wait_until='domcontentloaded')
            g3 = browser.new_context(viewport={'width': 1280, 'height': 860})
            attach_errors(g3, errors, 'guestB', external, srv.base)
            gb = g3.new_page(); gb.goto(srv.base + '/?share=' + slug2 + '&code=8642', wait_until='domcontentloaded')
            def ui_guest_edit():
                ga.wait_for_selector('[data-e12edit]', timeout=8000); gb.wait_for_selector('[data-e12edit]', timeout=8000)
                sub = ga.locator('.e12-sub').inner_text(); ok('可在线编辑与保存' in sub, f'edit sub label: {sub}')
                ga.locator('[data-e12edit]').first.click(); ga.wait_for_selector('#e66ShareEdit:not([hidden]) .e66-se-card', timeout=4000)
                ga.wait_for_function("() => document.querySelector('.e66-se-card textarea') && document.querySelector('.e66-se-card textarea').value.includes('第一版正文')", timeout=4000)
                ga.screenshot(path=str(SHOTS / 'guest-share-edit.png'))
                # B 与 A 同时打开旧版本
                gb.locator('[data-e12edit]').first.click(); gb.wait_for_selector('#e66ShareEdit .e66-se-card', timeout=4000)
                gb.wait_for_function("() => document.querySelector('.e66-se-card textarea').value.includes('第一版正文')", timeout=4000)
                ta = ga.locator('#e66SeText'); ta.fill('# 协同编辑\n\n访客A更新后的正文。\n')
                ga.locator('#e66SeSave').click()
                ga.wait_for_function("() => !document.getElementById('e66ShareEdit')", timeout=5000)
                ga.wait_for_timeout(300)
                st, body, _ = api(srv, 'GET', f'/s/{slug2}/content/{edit_doc}?code=8642', token=False)
                ok('访客A更新后的正文' in body.decode('utf-8'), 'guest A saved content')
                # B 仍持有旧 ETag → 点击保存冲突
                gb.locator('#e66SeText').fill('# 协同编辑\n\n访客B的修改。\n')
                gb.locator('#e66SeSave').click()
                gb.wait_for_selector('#e66SeConflict:not([hidden])', timeout=4000)
                ctext = gb.locator('#e66SeConflictTxt').text_content()
                ok('你的修改' in ctext and '云端最新' in ctext, f'conflict summary: {ctext}')
                gb.screenshot(path=str(SHOTS / 'guest-share-conflict.png'))
                gb.locator('#e66SeReload').click()
                gb.wait_for_timeout(150)
                val = gb.locator('#e66SeText').input_value(); ok('访客A更新后的正文' in val, f'conflict reload latest: {val[:60]}')
                eq(gb.locator('#e66SeConflict').is_visible(), False, 'conflict bar hides after reload')
                # 仍可继续保存
                gb.locator('#e66SeSave').click()
                gb.wait_for_function("() => !document.getElementById('e66ShareEdit')", timeout=5000)
            test('UI 访客在线编辑：保存生成版本、冲突双方字数摘要、载入最新版后保存', ui_guest_edit)
            g2.close(); g3.close()

            # ── E64 冲突另存副本 ──
            def ui_e64_copy():
                page.goto(srv.base + '/', wait_until='domcontentloaded')
                page.wait_for_function("() => window.__E64 && window.__E64.active && window.__E66", timeout=12000)
                page.wait_for_timeout(300)
                page.locator('.row', has_text='E66-副本冲突.md').first.click()
                page.wait_for_function("() => document.getElementById('drawerName') && document.getElementById('drawerName').textContent === 'E66-副本冲突.md'", timeout=4000)
                page.locator('#drawerEdit').click()
                page.wait_for_function("() => document.getElementById('e64Editor').classList.contains('is-open') && window.__E65.snapshot().modalOpen", timeout=4000)
                page.wait_for_timeout(200)
                # 外部修改云端 → 页面内保存触发 409
                st, _, _ = api(srv, 'PUT', f'/files/{doc2_id}/content', raw='# 副本冲突\n\n来自另一设备的新正文。\n'.encode(), headers={'Content-Type':'text/plain'})
                ok(st == 200, f'external edit {st}')
                page.locator('#e64Text').fill('# 副本冲突\n\n我本机的珍贵修改。\n')
                page.locator('#e64Save').click()
                page.wait_for_selector('#e64ConflictBar:not([hidden])', timeout=4000)
                txt = page.locator('#e64ConflictBar .e64-banner-txt').text_content()
                ok('你的修改' in txt and '云端最新' in txt, f'e64 conflict summary {txt}')
                ok(page.locator('#e64ConflictCopy').is_visible(), 'save copy button visible')
                page.screenshot(path=str(SHOTS / 'desktop-conflict-copy.png'))
                page.locator('#e64ConflictCopy').click()
                page.wait_for_function("() => { const e=document.getElementById('e64Editor'); return e && e.hidden && !e.classList.contains('is-open'); }", timeout=6000)
                page.wait_for_timeout(400)
                page.wait_for_function("() => document.getElementById('drawerName') && document.getElementById('drawerName').textContent.includes('副本冲突-副本')", timeout=5000)
                st, files, _ = api(srv, 'GET', '/files?parent=root')
                items = files if isinstance(files, list) else files.get('items', [])
                copy_item = next((i for i in items if i['name'].startswith('E66-副本冲突-副本')), None)
                ok(copy_item, f'copy file created: {[i["name"] for i in items]}')
                st, body, _ = api(srv, 'GET', f'/files/{copy_item["id"]}/content')
                ok('我本机的珍贵修改' in body.decode('utf-8'), 'copy contains local edits')
            test('UI E64 编辑冲突：双方摘要显示与另存副本生成新文件', ui_e64_copy)

            # ── 英文 ──
            def ui_english():
                page.evaluate("() => window.YunshuI18n && window.YunshuI18n.setLang('en')")
                page.wait_for_timeout(350)
                page.evaluate("() => window.__E66.refresh()")
                page.wait_for_timeout(300)
                eq(page.locator('#e66NotifBtn').get_attribute('aria-label'), 'Notifications', 'bell aria en')
                # 生成一条新通知以便查看英文文案
                api(srv, 'POST', f'/s/{share_slug["edit"]}/comments?code=2468', {'name':'Guest EN','text':'english notice'}, token=False)
                page.evaluate("() => window.__E66.refresh()"); page.wait_for_timeout(350)
                page.locator('#e66NotifBtn').click(); page.wait_for_selector('#e66NotifPanel:not([hidden])', timeout=2000)
                page.wait_for_timeout(250)
                info = page.evaluate("""() => ({ title: document.getElementById('e66NpTitle').textContent, readAll: document.getElementById('e66NpReadAll').textContent,
                  first: document.querySelector('.e66-np-item .e66-np-txt')?.textContent || '', foot: document.getElementById('e66NpFoot').textContent })""")
                eq(info['title'], 'Notifications', 'en panel title'); eq(info['readAll'], 'Mark all read', 'en read all')
                ok('left a new comment' in info['first'] or 'edited document' in info['first'] or 'delivered' in info['first'], f'en item text: {info}')
                ok('Comments' in info['foot'], f'en footer: {info}')
                page.screenshot(path=str(SHOTS / 'desktop-en.png'))
                page.keyboard.press('Escape')
                page.evaluate("() => window.YunshuI18n && window.YunshuI18n.setLang('zh')")
                page.wait_for_timeout(300)
            test('英文切换：通知面板、铃铛与动态通知文案实时切换', ui_english)

            # ── 只读成员 ──
            vctx = browser.new_context(viewport={'width': 1280, 'height': 800})
            attach_errors(vctx, errors, 'viewer', external, srv.base); add_cookie(vctx, srv.base, viewer_cookie)
            vp = vctx.new_page(); vp.goto(srv.base + '/', wait_until='domcontentloaded')
            def ui_viewer():
                vp.wait_for_function("() => window.__E64 && window.__E64.active && window.__E66", timeout=12000)
                vp.wait_for_timeout(700)
                ok(vp.locator('#e66NotifBtn').is_visible(), 'viewer sees bell')
                vp.locator('#e66NotifBtn').click(); vp.wait_for_selector('#e66NotifPanel:not([hidden])', timeout=2000)
                vp.wait_for_timeout(200)
                eq(vp.locator('#e66NotifPanel').is_visible(), True, 'viewer opens notifications')
                eq(vp.evaluate("() => window.__E66.state().unread"), 0, 'viewer has no unread')
                vp.screenshot(path=str(SHOTS / 'viewer-notifications.png'))
                vp.keyboard.press('Escape')
            test('只读成员：可查看通知面板、无未读、无报错', ui_viewer)
            vctx.close()

            # ── 手机 390 ──
            mctx = browser.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
            attach_errors(mctx, errors, 'mobile', external, srv.base); add_cookie(mctx, srv.base, admin_cookie)
            mp = mctx.new_page(); mp.goto(srv.base + '/', wait_until='domcontentloaded')
            def ui_mobile():
                mp.wait_for_function("() => window.__E66 && window.__E66.version === 'E66' && window.__E64 && window.__E64.active", timeout=12000)
                mp.wait_for_selector('#e66NotifBtn:not([hidden])', timeout=6000)
                api(srv, 'POST', f'/s/{share_slug["edit"]}/comments?code=2468', {'name':'手机访客','text':'mobile notice'}, token=False)
                mp.evaluate("() => window.__E66.refresh()"); mp.wait_for_timeout(350)
                mp.locator('#e66NotifBtn').click(); mp.wait_for_selector('#e66NotifPanel:not([hidden])', timeout=2500)
                mp.wait_for_timeout(300)
                info = mp.evaluate("""() => { const p=document.getElementById('e66NotifPanel'), r=p.getBoundingClientRect();
                  return { left: Math.round(r.left), right: Math.round(r.right), bottom: Math.round(innerHeight - r.bottom), w: Math.round(r.width), win: innerWidth, sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth, items: p.querySelectorAll('.e66-np-item').length }; }""")
                ok(info['left'] == 0 and info['w'] == info['win'] and info['bottom'] <= 1, f'mobile sheet layout {info}')
                ok(info['sw'] <= info['cw'] + 1, f'mobile no horizontal overflow {info}')
                ok(info['items'] >= 1, 'mobile items present')
                mp.screenshot(path=str(SHOTS / 'mobile-notifications.png'))
                # 手机分享编辑弹层全屏
                mp.keyboard.press('Escape'); mp.wait_for_timeout(150)
                mp.goto(srv.base + '/?share=' + slug2 + '&code=8642', wait_until='domcontentloaded')
                mp.wait_for_selector('[data-e12edit]', timeout=8000)
                mp.locator('[data-e12edit]').first.click()
                mp.wait_for_selector('#e66ShareEdit .e66-se-card', timeout=3000)
                mp.wait_for_function("() => document.querySelector('#e66SeText') && document.querySelector('#e66SeText').value.length > 0", timeout=3000)
                mi = mp.evaluate("""() => { const c=document.querySelector('#e66ShareEdit .e66-se-card'), r=c.getBoundingClientRect(); return { w: Math.round(r.width), h: Math.round(r.height), win: innerWidth, hin: innerHeight, sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth }; }""")
                ok(mi['w'] == mi['win'] and mi['h'] == mi['hin'], f'mobile share edit fullscreen {mi}')
                ok(mi['sw'] <= mi['cw'] + 1, f'mobile share edit no overflow {mi}')
                mp.screenshot(path=str(SHOTS / 'mobile-share-edit.png'))
            test('手机 390×844：通知底部弹层全宽、分享编辑全屏、无横向溢出', ui_mobile)
            mctx.close()

            # ── 动效降级 ──
            rctx = browser.new_context(viewport={'width': 1280, 'height': 800}, reduced_motion='reduce')
            attach_errors(rctx, errors, 'reduced', external, srv.base); add_cookie(rctx, srv.base, admin_cookie)
            rp = rctx.new_page(); rp.goto(srv.base + '/', wait_until='domcontentloaded')
            def ui_reduced():
                rp.wait_for_function("() => window.__E66 && window.__E64 && window.__E64.active", timeout=12000)
                rp.wait_for_selector('#e66NotifBtn:not([hidden])', timeout=6000)
                rp.locator('#e66NotifBtn').click(); rp.wait_for_selector('#e66NotifPanel:not([hidden])', timeout=2000)
                rp.evaluate("() => { document.documentElement.dataset.anim = 'off'; }")
                anim = rp.evaluate("() => getComputedStyle(document.getElementById('e66NotifPanel')).animationName")
                eq(anim, 'none', f'reduced motion panel animation: {anim}')
                rp.keyboard.press('Escape')
            test('动效降级：reduced-motion 与 data-anim=off 下通知面板无动画', ui_reduced)
            rctx.close(); ctx.close()
        ok(not errors, 'browser errors: ' + ' | '.join(errors[:5]))
        ok(not external, 'external requests: ' + ' | '.join(external[:5]))
        print('no console/page errors, no external requests')
    finally:
        try:
            if browser: browser.close()
        except Exception: pass
        srv.stop()
    passed = sum(1 for _, okk, _ in results if okk)
    print(f'\nE66 result: {passed}/{len(results)} passed')
    sys.exit(0 if passed == len(results) else 1)

if __name__ == '__main__':
    main()
