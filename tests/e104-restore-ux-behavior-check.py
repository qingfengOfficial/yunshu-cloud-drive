#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E104 后台导入安全确认与恢复后能力回归（隔离临时数据/随机端口）。
运行：python3 tests/e104-restore-ux-behavior-check.py
覆盖：
  1. 后台偏好设置「导入数据」：取消整库替换确认时不发任何请求；确认后真实上传备份、toast 成功、页面自动刷新并显示恢复后的文件；
  2. 恢复后行为：只读 API 令牌可用且不可访问管理端点、DAV 应用密码 PROPFIND 207、启用 TOTP 的成员恢复码可登录且剩余数扣减、
     导出响应头 no-store / nosniff、普通成员与只读令牌的导出/导入 403；
  3. 损坏备份经 UI 导入：确认后显示失败 toast、不刷新页面、当前数据仍可读；中文确认文案有正确英文译文。
"""
import base64, hashlib, hmac, json, os, shutil, socket, struct, subprocess, sys, time, urllib.error, urllib.parse, urllib.request, uuid, zipfile, zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHROMIUM = '/usr/local/bin/chromium'
SHOTS = ROOT / '.tasks' / 'e104-restore-ux'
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
        results.append((name, False, str(e))); print('✗ ' + name + '\n  ' + str(e).splitlines()[0]); import traceback; traceback.print_exc(limit=6)

def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p

class Server:
    def __init__(self, name):
        self.name = name; self.token = 'e104-token-' + uuid.uuid4().hex
        self.tmp = ROOT / ('.tmp-e104-' + name + '-' + str(os.getpid()))
        self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'
        self.proc = None; self.port = 0; self.base = ''
    def start(self):
        self.port = free_port(); self.base = f'http://127.0.0.1:{self.port}'
        self.tmp.mkdir(parents=True, exist_ok=True)
        cfg = {'port':self.port,'host':'127.0.0.1','accessMode':'account','dataDir':str(self.data),
               'token':self.token,'serveStatic':True,'injectToken':False,'quotaGB':0.3,'maxFileGB':0.1,
               'zipLimitGB':0.2,'downloadCacheGB':0.5,'versionMaxCount':3,'trashRetentionDays':30,
               'searchIndexMaxBytes':512*1024,'activityMaxEntries':160}
        self.cfg.write_text(json.dumps(cfg, ensure_ascii=False, indent=2))
        env = dict(os.environ); env.update({'PORT':str(self.port),'HOST':'127.0.0.1','YUNSHU_CONFIG':str(self.cfg),
            'YUNSHU_TOKEN':self.token,'YUNSHU_ACCESS_MODE':'account','DATA_DIR':str(self.data),'YUNSHU_SESSION_HOURS':'2'})
        self.log = open(SHOTS / ('server-' + self.name + '.log'), 'ab')
        self.proc = subprocess.Popen(['node','server.js'], cwd=str(ROOT), env=env, stdout=self.log, stderr=self.log)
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
        shutil.rmtree(self.tmp, ignore_errors=True)

def basic_hdr(user, pw):
    return 'Basic ' + base64.b64encode(f'{user}:{pw}'.encode()).decode()

def http(srv, method, path, body=None, raw=None, headers=None, tok=None, cookie=None, basic=None, timeout=40):
    hd = dict(headers or {})
    if tok: hd['Authorization'] = 'Bearer ' + tok
    if basic: hd['Authorization'] = basic_hdr(*basic)
    if cookie:
        hd['Cookie'] = cookie; hd.setdefault('Origin', srv.base); hd.setdefault('Referer', srv.base + '/'); hd.setdefault('Sec-Fetch-Site', 'same-origin')
    data = raw
    if body is not None:
        hd.setdefault('Content-Type', 'application/json'); data = json.dumps(body).encode('utf-8')
    req = urllib.request.Request(srv.base + path, data=data, headers=hd, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r: return r.status, r.read(), dict(r.headers)
    except urllib.error.HTTPError as e: return e.code, e.read(), dict(e.headers)

def japi(srv, method, path, body=None, raw=None, headers=None, tok=None, cookie=None, basic=None, timeout=40):
    st, data, h = http(srv, method, path, body=body, raw=raw, headers=headers, tok=tok, cookie=cookie, basic=basic, timeout=timeout)
    try: j = json.loads(data.decode('utf-8') or '{}')
    except Exception: j = {'_raw': data[:300].decode('utf-8', 'replace')}
    return st, j, h

def login_cookie(srv, body):
    st, j, h = japi(srv, 'POST', '/auth/login', body); eq(st, 200, f'login {st} {j}')
    return h.get('Set-Cookie', '').split(';')[0]

def mk_file(srv, name, kind='code', parent='root', mime='text/plain', tok=None, cookie=None):
    fid = 'f' + uuid.uuid4().hex[:12]
    st, j, _ = japi(srv, 'POST', '/files', {'id':fid,'name':name,'kind':kind,'size':0,'parent':parent,'mime':mime}, tok=tok, cookie=cookie)
    ok(st in (200, 201), f'create file {name}: {st} {j}')
    return fid

def upload_bytes(srv, name, content, kind='code', mime='text/plain', parent='root', tok=None, cookie=None):
    buf = content if isinstance(content, bytes) else content.encode('utf-8')
    fid = mk_file(srv, name, kind=kind, parent=parent, mime=mime, tok=tok, cookie=cookie)
    st, j, _ = japi(srv, 'POST', f'/files/{fid}/uploads', {'size':len(buf),'parts':1,'partSize':512*1024,'mime':mime,'fingerprint':hashlib.sha256(buf).hexdigest()}, tok=tok, cookie=cookie)
    ok(st in (200, 201), f'upload session {name}: {st} {j}')
    st, _, _ = http(srv, 'PUT', f'/uploads/{fid}/parts/0', raw=buf, headers={'Content-Type':'application/octet-stream'}, tok=tok, cookie=cookie); eq(st, 204, f'put part {name}')
    st, j, _ = japi(srv, 'POST', f'/uploads/{fid}/complete', {}, tok=tok, cookie=cookie); eq(st, 200, f'complete {name}: {j}')
    return fid

def totp_code(secret):
    rem = 30 - (time.time() % 30)
    if rem < 2.2: time.sleep(rem + 0.25)
    key = base64.b32decode(secret.upper() + '=' * ((8 - len(secret) % 8) % 8))
    counter = int(time.time() // 30)
    h = hmac.new(key, struct.pack('>Q', counter), hashlib.sha1).digest(); off = h[-1] & 0x0f
    return str((struct.unpack('>I', h[off:off+4])[0] & 0x7fffffff) % 1000000).zfill(6)

def add_cookie(ctx, base, cookie):
    n, v = cookie.split('=', 1); ctx.add_cookies([{'name': n, 'value': v, 'url': base}])

def attach(ctx, label, errs, bad, writes, allow_bad=None):
    def on_page(pg):
        def on_console(m):
            if m.type != 'error': return
            if 'Failed to load resource' in m.text: return  # 4xx 由 bad 精确记录
            errs.append(f'{label}:console:{m.text}')
        pg.on('console', on_console)
        pg.on('pageerror', lambda e: errs.append(f'{label}:pageerror:{e}'))
        def on_resp(r):
            if r.status >= 400:
                u = r.url.split('?')[0]
                if allow_bad and allow_bad(u, r.status): return
                bad.append(f'{label}:{r.status}:{r.request.method}:{u}')
        pg.on('response', on_resp)
        def on_req(r):
            if r.method not in ('GET', 'HEAD', 'OPTIONS'):
                writes.append(f'{label}:{r.method}:{r.url.split("?")[0]}')
        pg.on('request', on_req)
    ctx.on('page', on_page)

def open_settings(pg, base):
    pg.goto(base + '/', wait_until='domcontentloaded')
    pg.wait_for_function("() => window.YUNSHU_ME && window.YUNSHU_ME.role === 'admin' && document.querySelector('.topbar .avatar[data-pf-ready=\"1\"]') && document.getElementById('pfPop') && document.documentElement.dataset.e63Account === '1'", timeout=15000)
    pg.locator('.topbar .avatar').click(); pg.wait_for_selector('#pfPop.is-open', timeout=4000)
    pg.locator('#pfPop [data-pf-act="settings"]').click()
    pg.wait_for_function("() => document.getElementById('content').classList.contains('with-drawer') && /偏好设置/.test(document.getElementById('drawerPanel').innerText)", timeout=6000)
    pg.wait_for_selector('[data-p="data-import"]', timeout=5000)

def ui_import(pg, zip_path, accept):
    dialogs = []
    def on_dialog(d):
        dialogs.append((d.type, d.message)); d.accept() if accept else d.dismiss()
    pg.on('dialog', on_dialog)
    try:
        with pg.expect_file_chooser(timeout=6000) as fci:
            pg.locator('[data-p="data-import"]').click()
        fci.value.set_files(str(zip_path))
        if not accept:
            pg.wait_for_timeout(600)
        return dialogs
    finally:
        pg.remove_listener('dialog', on_dialog)

def main():
    from playwright.sync_api import sync_playwright
    srv = Server('src'); dst = Server('dst')
    for s in (srv, dst): s.start()
    try:
        admin = login_cookie(srv, {'user':'admin','token':srv.token})
        dst_admin = login_cookie(dst, {'user':'admin','token':dst.token})
        # ── 种子：文件、只读 API 令牌、DAV 令牌、启用 TOTP 的成员及其文件 ──
        restore_id = upload_bytes(srv, 'E104 恢复验证.txt', 'E104 restore payload 恢复后内容\n', kind='code', mime='text/plain', tok=srv.token)
        st, j, _ = japi(srv, 'POST', '/admin/users', {'email':'e104-member@example.com','password':'e104-member-pass-12345','role':'editor','quotaGB':0.1}, tok=srv.token)
        ok(st in (200, 201), f'create member {st} {j}')
        m_cookie = login_cookie(srv, {'email':'e104-member@example.com','password':'e104-member-pass-12345'})
        upload_bytes(srv, 'E104 成员文件.txt', 'member restore data\n', kind='code', cookie=m_cookie)
        st, j, _ = japi(srv, 'GET', '/security/totp', cookie=m_cookie); eq(st, 200, 'totp status')
        st, j, _ = japi(srv, 'POST', '/security/totp/setup', {}, cookie=m_cookie); eq(st, 200, f'totp setup {st} {j}')
        secret = j['secret']; eq(len(secret), 32, 'totp secret len')
        st, j, _ = japi(srv, 'POST', '/security/totp/enable', {'code':totp_code(secret)}, cookie=m_cookie); eq(st, 200, f'totp enable {st} {j}')
        recovery = j.get('recoveryCodes') or []; eq(len(recovery), 8, 'recovery codes'); m_recovery = recovery[0]
        st, j, _ = japi(srv, 'POST', '/tokens', {'name':'E104 只读令牌','scopes':['read'],'expiresDays':30}, cookie=admin); eq(st, 201, f'read token {st} {j}')
        read_tok = j['token']; ok(read_tok.startswith('ys_'), 'read token prefix')
        st, j, _ = japi(srv, 'POST', '/tokens', {'name':'E104 DAV','scopes':['dav','read'],'expiresDays':30}, cookie=admin); eq(st, 201, f'dav token {st} {j}')
        dav_tok = j['token']
        st, raw, hdr = http(srv, 'GET', '/export', cookie=admin, timeout=60); eq(st, 200, 'export')
        exp_path = SHOTS / 'e104-export.zip'; exp_path.write_bytes(raw)
        # 损坏备份：从真实导出中删除一个 blob（导入服务端应 400）
        bad_path = SHOTS / 'e104-export-missing-blob.zip'
        with zipfile.ZipFile(exp_path) as zin, zipfile.ZipFile(bad_path, 'w') as zout:
            entries = {n: zin.read(n) for n in zin.namelist()}
            k = next(n for n in entries if n.startswith('blobs/')); del entries[k]
            for n, data in entries.items(): zout.writestr(n, data)
        sentinel = upload_bytes(dst, 'E104 目标哨兵.txt', 'sentinel before ui import\n', kind='code', tok=dst.token)

        # ── 1. UI 导入：先取消确认（无请求/无改动），再确认导入并刷新显示恢复数据 ──
        def ui_import_flow():
            errors, bad, writes = [], [], []
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])
                ctx = browser.new_context(viewport={'width':1440,'height':900})
                add_cookie(ctx, dst.base, dst_admin); attach(ctx, 'import-ui', errors, bad, writes)
                pg = ctx.new_page(); open_settings(pg, dst.base)
                # 英文译文正确性（整站口径 + 确认文案）
                en_title = pg.evaluate("() => window.YunshuI18n.t('导出整站云盘备份（所有成员空间的元数据、全部文件、历史版本与保险箱密文），可在新机器或新空间整库导入恢复。')")
                ok('whole-site backup' in en_title and 'vault ciphertext' in en_title and 'current account' not in en_title, f'export description EN: {en_title}')
                en_confirm = pg.evaluate("() => window.YunshuI18n.t('导入是整库替换：将覆盖当前所有成员空间的文件、历史版本、账户、分享、保险箱与业务数据，且不可撤销。建议先点击「导出数据」留存当前备份。确定继续导入吗？')")
                ok('replaces the whole database' in en_confirm and 'cannot be undone' in en_confirm, f'confirm EN: {en_confirm}')
                # 取消：弹确认框、不发起任何请求、页面数据不变
                dialogs = ui_import(pg, exp_path, False)
                ok(len(dialogs) == 1 and dialogs[0][0] == 'confirm', f'cancel dialog {dialogs}')
                ok('整库替换' in dialogs[0][1] and '不可撤销' in dialogs[0][1] and '导出数据' in dialogs[0][1], f'confirm message: {dialogs[0][1]}')
                pg.wait_for_timeout(300)
                eq([w for w in writes if '/import' in w], [], f'cancel should not POST import: {writes}')
                st, fl, _ = japi(dst, 'GET', '/files', cookie=dst_admin); eq([x['name'] for x in fl], ['E104 目标哨兵.txt'], f'cancel kept files {fl}')
                # 确认：上传真实备份，toast 成功后自动刷新，恢复后的文件出现在界面
                dialogs2 = ui_import(pg, exp_path, True)
                ok(len(dialogs2) == 1 and dialogs2[0][0] == 'confirm', f'accept dialog {dialogs2}')
                pg.wait_for_function("() => { const t=document.getElementById('toasts'); return t && t.textContent.includes('导入完成：'); }", timeout=25000)
                toast_text = pg.locator('#toasts').inner_text()
                ok('导入完成：' in toast_text and '个条目' in toast_text, f'import success toast: {toast_text}')
                pg.wait_for_timeout(1200)
                pg.wait_for_function("() => document.body.innerText.includes('E104 恢复验证.txt')", timeout=15000)
                pg.wait_for_function("() => window.YUNSHU_ME && window.YUNSHU_ME.role === 'admin'", timeout=8000)
                pg.screenshot(path=str(SHOTS / 'e104-after-ui-import.png'))
                eq([w for w in writes if '/import' in w], ['import-ui:POST:' + dst.base + '/import'], f'only one import POST: {writes}')
                eq(errors, [], f'ui console/page errors: {errors}')
                eq(bad, [], f'ui bad responses: {bad}')
                browser.close()
        test('后台导入 UI：整站替换确认（取消无请求）→ 确认上传 → toast → 自动刷新展示恢复数据；英文译文正确', ui_import_flow)

        # ── 2. 恢复后能力：令牌、WebDAV、TOTP 恢复码、导出响应头与权限边界 ──
        def restored_behaviors():
            st, fl, _ = japi(dst, 'GET', '/files', cookie=dst_admin)
            names = {x['name'] for x in fl}
            ok('E104 恢复验证.txt' in names and 'E104 目标哨兵.txt' not in names, f'restored names {names}')
            row = next(x for x in fl if x['name'] == 'E104 恢复验证.txt')
            st, body, _ = http(dst, 'GET', f'/files/{row["id"]}/content?download=1', cookie=dst_admin); eq(st, 200, 'restored content status')
            eq(body.decode('utf-8'), 'E104 restore payload 恢复后内容\n', 'restored content')
            # 只读 API 令牌随备份恢复并保持作用域
            st, sf, _ = japi(dst, 'GET', '/files', tok=read_tok); eq(st, 200, f'restored read token GET /files {st} {sf}')
            ok(any(x['name'] == 'E104 恢复验证.txt' for x in sf), 'read token sees restored file')
            eq(japi(dst, 'GET', '/files', tok=read_tok)[0], 200, 'read token GET ok')
            st, _, _ = http(dst, 'POST', '/files', body={'id':'f' + uuid.uuid4().hex[:12], 'name':'x.txt','kind':'code','size':0,'parent':'root'}, tok=read_tok)
            eq(st, 403, f'read token still read-only {st}')
            eq(japi(dst, 'GET', '/tokens', tok=read_tok)[0], 403, 'read token cannot manage tokens')
            eq(japi(dst, 'GET', '/admin/spaces', tok=read_tok)[0], 403, 'read token cannot admin')
            # DAV 应用密码随备份恢复
            st, xml, _ = http(dst, 'PROPFIND', '/dav/', headers={'Depth':'0'}, basic=('admin', dav_tok)); eq(st, 207, f'restored dav token PROPFIND {st}')
            ok(b'<D:multistatus' in xml and b'quota-used-bytes' in xml and b'quota-available-bytes' in xml, 'dav quota props after restore')
            st, data, _ = http(dst, 'GET', '/dav/E104%20%E6%81%A2%E5%A4%8D%E9%AA%8C%E8%AF%81.txt', basic=('admin', dav_tok)); eq(st, 200, f'dav GET restored file {st}')
            eq(data.decode('utf-8'), 'E104 restore payload 恢复后内容\n', 'dav restored content')
            # TOTP 成员：密码登录需双因素，恢复码一次可用且计数减少
            st, j, _ = japi(dst, 'POST', '/auth/login', {'email':'e104-member@example.com','password':'e104-member-pass-12345'})
            eq(st, 401, f'member login without totp {st} {j}'); eq(j.get('code'), 'TOTP_REQUIRED', 'totp required after restore')
            st, j, h = japi(dst, 'POST', '/auth/login', {'email':'e104-member@example.com','password':'e104-member-pass-12345','totp':m_recovery})
            eq(st, 200, f'member login with restored recovery code {st} {j}')
            mc = h.get('Set-Cookie', '').split(';')[0]; ok(mc, 'member cookie after recovery login')
            st, j, _ = japi(dst, 'GET', '/security/totp', cookie=mc); eq(st, 200, 'totp status after restore')
            eq(j.get('enabled'), True, 'totp enabled after restore'); eq(j.get('recoveryRemaining'), 7, f'recovery remaining after use {j}')
            st, mf, _ = japi(dst, 'GET', '/files', cookie=mc); eq(st, 200, 'member files after restore')
            ok(any(x['name'] == 'E104 成员文件.txt' for x in mf), f'member file restored {mf}')
            # 导出响应头安全 + 权限边界
            st, raw, hdr = http(dst, 'GET', '/export', cookie=dst_admin, timeout=60); eq(st, 200, 'admin export status')
            low = {k.lower(): v for k, v in hdr.items()}
            eq(low.get('cache-control'), 'no-store', f'export Cache-Control {low.get("cache-control")}')
            eq(low.get('x-content-type-options'), 'nosniff', 'export nosniff')
            ok('attachment' in low.get('content-disposition', '') and raw[:2] == b'PK', 'export attachment zip')
            eq(http(dst, 'GET', '/export', cookie=mc)[0], 403, 'member export forbidden')
            eq(japi(dst, 'POST', '/import', raw=exp_path.read_bytes(), headers={'Content-Type':'application/zip'}, cookie=mc)[0], 403, 'member import forbidden')
            eq(http(dst, 'GET', '/export', tok=read_tok)[0], 403, 'read token export forbidden')
            eq(japi(dst, 'POST', '/import', raw=exp_path.read_bytes(), headers={'Content-Type':'application/zip'}, tok=read_tok)[0], 403, 'read token import forbidden')
        test('恢复后能力：只读令牌作用域、DAV PROPFIND、TOTP 恢复码登录与成员空间文件、导出 no-store、成员/令牌 403', restored_behaviors)

        # ── 3. UI 导入损坏备份：失败 toast、不刷新、数据不变 ──
        def ui_import_failure():
            errors, bad, writes = [], [], []
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])
                ctx = browser.new_context(viewport={'width':1440,'height':900})
                add_cookie(ctx, dst.base, dst_admin)
                attach(ctx, 'import-bad', errors, bad, writes, allow_bad=lambda u, s: u.endswith('/import') and s == 400)
                pg = ctx.new_page(); open_settings(pg, dst.base)
                pg.evaluate("() => { window.__e104Stay = 1; }")
                dialogs = ui_import(pg, bad_path, True)
                ok(len(dialogs) == 1 and dialogs[0][0] == 'confirm', f'bad import dialog {dialogs}')
                pg.wait_for_function("() => { const t=document.getElementById('toasts'); return t && t.textContent.includes('导入失败：'); }", timeout=20000)
                toast_text = pg.locator('#toasts').inner_text()
                ok('导入失败：' in toast_text and ('缺少文件内容' in toast_text or '备份' in toast_text), f'bad import toast: {toast_text}')
                pg.wait_for_timeout(1400)  # 超过成功后的 900ms 自动刷新等待
                eq(pg.evaluate("() => window.__e104Stay"), 1, 'page must not reload after failed import')
                st, fl, _ = japi(dst, 'GET', '/files', cookie=dst_admin); names = {x['name'] for x in fl}
                ok('E104 恢复验证.txt' in names and 'E104 目标哨兵.txt' not in names, f'data intact after bad import {names}')
                eq([w for w in writes if '/import' in w], ['import-bad:POST:' + dst.base + '/import'], f'one failed import POST: {writes}')
                eq(errors, [], f'bad import console/page errors: {errors}')
                eq(bad, [], f'bad import unexpected bad responses: {bad}')
                browser.close()
        test('UI 导入损坏备份：失败 toast、不自动刷新、当前恢复数据保持不变、无控制台/页面错误', ui_import_failure)
    finally:
        for s in (srv, dst): s.stop()
    bad = [r for r in results if not r[1]]
    print(f'\n{len(results) - len(bad)}/{len(results)} passed')
    if bad: sys.exit(1)

if __name__ == '__main__':
    main()