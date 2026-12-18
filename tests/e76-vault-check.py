#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E76 私人保险箱验收：scrypt+AES-256-GCM 加密落盘、锁定/解锁/重启、改口令、搜索隔离与前端模态。"""
import json, os, shutil, socket, stat, subprocess, sys, time, urllib.request, urllib.error, uuid
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; CHROMIUM = '/usr/local/bin/chromium'; SHOTS = ROOT / '.tasks' / 'e76-vault'; results = []
PASS1 = 'Correct Horse 2026'; PASS2 = 'Vault New Pass 2026!'; PASS3 = 'UI Final Pass 2026!'
SECRET_NAME = '机密-2026年终奖方案.txt'
SECRET_TEXT = 'SECRET-CONTENT-E76::奖金名单与金额只应存在于密文之中::' + ('甲' * 37) + '\n'
SECRET = SECRET_TEXT.encode('utf-8')

def ok(c, m=''):
    if not c: raise AssertionError(m or 'assertion failed')
def eq(a, b, m=''):
    if a != b: raise AssertionError(f'{m}: got {a!r}, expected {b!r}')
def test(n, fn):
    try: fn(); results.append((n, True, '')); print('✓ ' + n)
    except Exception as e:
        results.append((n, False, str(e))); print('✗ ' + n + ' :: ' + str(e)); import traceback; traceback.print_exc(limit=6)

def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p

class Server:
    def __init__(self):
        self.token = 'e76-token-' + uuid.uuid4().hex; self.tmp = ROOT / ('.tmp-e76-' + str(os.getpid())); self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'; self.proc = None
    def start(self):
        self.port = free_port(); self.base = f'http://127.0.0.1:{self.port}'; self.tmp.mkdir(parents=True, exist_ok=True)
        cfg = {'port':self.port,'host':'127.0.0.1','accessMode':'account','dataDir':str(self.data),'token':self.token,'serveStatic':True,'injectToken':False,'quotaGB':0.6,'maxFileGB':0.1,'zipLimitGB':0.2,'downloadCacheGB':0.5,'versionMaxCount':2,'trashRetentionDays':30,'searchIndexMaxBytes':512*1024,'activityMaxEntries':160}
        self.cfg.write_text(json.dumps(cfg, ensure_ascii=False, indent=2)); env = dict(os.environ)
        env.update({'PORT':str(self.port),'HOST':'127.0.0.1','YUNSHU_CONFIG':str(self.cfg),'YUNSHU_TOKEN':self.token,'YUNSHU_ACCESS_MODE':'account','DATA_DIR':str(self.data),'YUNSHU_SESSION_HOURS':'2'})
        self.proc = subprocess.Popen(['node', 'server.js'], cwd=str(ROOT), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(150):
            try:
                with urllib.request.urlopen(self.base + '/health', timeout=1) as r:
                    if r.status == 200: return
            except Exception: time.sleep(0.1)
        raise RuntimeError('server not healthy')
    def halt(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try: self.proc.wait(timeout=4)
            except subprocess.TimeoutExpired: self.proc.kill(); self.proc.wait(timeout=2)
        self.proc = None
    def restart(self): self.halt(); self.start()
    def stop(self):
        self.halt(); shutil.rmtree(self.tmp, ignore_errors=True)

def req(srv, method, path, body=None, raw=None, headers=None, tok=None, cookie=None):
    h = dict(headers or {})
    if tok: h['Authorization'] = 'Bearer ' + tok
    if cookie: h['Cookie'] = cookie; h['Origin'] = srv.base
    data = None
    if raw is not None: data = raw
    elif body is not None: data = json.dumps(body).encode('utf-8'); h['Content-Type'] = 'application/json'
    r = urllib.request.Request(srv.base + path, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(r, timeout=15) as resp:
            b = resp.read(); hs = dict(resp.headers)
            try: j = json.loads(b.decode('utf-8')) if b else {}
            except Exception: j = b
            return resp.status, j, hs
    except urllib.error.HTTPError as e:
        b = e.read(); hs = dict(e.headers)
        try: j = json.loads(b.decode('utf-8')) if b else {}
        except Exception: j = b
        return e.code, j, hs

def login_cookie(srv, body):
    st, j, h = req(srv, 'POST', '/auth/login', body); eq(st, 200, f'login {st} {j}'); return h.get('Set-Cookie', '').split(';')[0]
def add_cookie(ctx, base, cookie):
    n, v = cookie.split('=', 1); ctx.add_cookies([{'name': n, 'value': v, 'url': base}])
def attach_errors(ctx, errors, external, label, base):
    def on_page(page):
        page.on('pageerror', lambda e: errors.append(f'{label}:pageerror:{e}'))
        page.on('console', lambda m: errors.append(f'{label}:console:{m.text}') if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        page.on('request', lambda r: external.append(f'{label}:{r.url}') if not (r.url.startswith(base) or r.url.startswith('data:') or r.url.startswith('blob:') or r.url.startswith('chrome-extension:') or r.url.startswith('chrome:')) else None)
    ctx.on('page', on_page)

def open_vault(page):
    page.locator('.topbar .avatar').click(); page.wait_for_selector('#pfPop.is-open', timeout=5000)
    page.wait_for_selector('#e76VaultBtn', timeout=6000)
    page.locator('#e76VaultBtn').click(); page.wait_for_selector('#e76Vault:not([hidden])', timeout=5000)
    page.wait_for_function("() => window.__E76.state().status && !window.__E76.state().loading", timeout=9000); page.wait_for_timeout(180)

def main():
    from playwright.sync_api import sync_playwright
    SHOTS.mkdir(parents=True, exist_ok=True)
    srv = Server(); srv.start(); errors, external = [], []; browser = None
    try:
        admin_cookie = login_cookie(srv, {'user':'admin','token':srv.token})
        st, ed, _ = req(srv, 'POST', '/admin/users', {'email':'editor@example.com','password':'editor-pass-12345','role':'editor','quotaGB':0.5}, tok=srv.token); eq(st, 201, f'create editor {st} {ed}')
        editor_cookie = login_cookie(srv, {'email':'editor@example.com','password':'editor-pass-12345'})
        state = {}

        def api_setup_and_encrypt():
            st, j, _ = req(srv, 'GET', '/vault/status', cookie=admin_cookie); eq(st, 200, 'status'); eq(j.get('enabled'), False, 'init disabled'); eq(j.get('unlocked'), False, 'init locked'); eq(j.get('itemCount'), 0, 'init count'); eq(j.get('usedBytes'), 0, 'init used'); ok(j.get('autoLockMinutes') == 10, f'ttl minutes {j}')
            st, j, _ = req(srv, 'GET', '/vault/items', cookie=admin_cookie); eq(st, 404, 'items before setup'); eq(j.get('code'), 'VAULT_NOT_SETUP', 'not setup code')
            st, j, _ = req(srv, 'POST', '/vault/unlock', {'passphrase':PASS1}, cookie=admin_cookie); eq(st, 404, 'unlock before setup'); eq(j.get('code'), 'VAULT_NOT_SETUP', 'unlock not setup')
            st, j, _ = req(srv, 'POST', '/vault/setup', {'passphrase':'short'}, cookie=admin_cookie); eq(st, 400, 'weak pass 400'); eq(j.get('code'), 'VAULT_WEAK_PASSPHRASE', 'weak code')
            st, j, _ = req(srv, 'POST', '/vault/setup', {'passphrase':'        '}, cookie=admin_cookie); eq(st, 400, 'blank pass 400')
            st, j, _ = req(srv, 'POST', '/vault/setup', {'passphrase':PASS1}, cookie=admin_cookie); eq(st, 200, f'setup {st} {j}'); ok(j.get('ok') is True and j.get('enabled') is True and j.get('itemCount') == 0, f'setup resp {j}')
            tok1 = j.get('vaultToken'); ok(isinstance(tok1, str) and len(tok1) >= 24, 'vaultToken issued'); ok(j.get('expiresAt'), 'expiresAt'); state['tok1'] = tok1
            # 状态：带 token 已解锁，不带 token 锁定
            st, js, _ = req(srv, 'GET', '/vault/status', headers={'X-Vault-Token':tok1}, cookie=admin_cookie); ok(js.get('enabled') is True and js.get('unlocked') is True and js.get('itemCount') == 0, f'status with token {js}')
            st, js, _ = req(srv, 'GET', '/vault/status', cookie=admin_cookie); ok(js.get('enabled') is True and js.get('unlocked') is False, f'status without token {js}')
            st, j, _ = req(srv, 'POST', '/vault/setup', {'passphrase':'Another Pass 2026'}, cookie=admin_cookie); eq(st, 409, 'setup again conflict'); eq(j.get('code'), 'VAULT_EXISTS', 'exists code')
            # 错误口令 401
            st, j, _ = req(srv, 'POST', '/vault/unlock', {'passphrase':'Wrong Pass 123'}, cookie=admin_cookie); eq(st, 401, f'wrong unlock {st} {j}'); eq(j.get('code'), 'VAULT_BAD_PASSPHRASE', 'bad pass code')
            # 上传校验
            H = {'X-Vault-Token':tok1}
            st, j, _ = req(srv, 'POST', '/vault/items?name=empty.txt', raw=b'', headers={**H, 'Content-Type':'application/octet-stream'}, cookie=admin_cookie); eq(st, 400, 'empty upload'); eq(j.get('code'), 'VAULT_EMPTY', 'empty code')
            st, j, _ = req(srv, 'POST', '/vault/items?name=..', raw=b'abc', headers={**H, 'Content-Type':'application/octet-stream'}, cookie=admin_cookie); eq(st, 400, 'bad name upload')
            st, j, _ = req(srv, 'POST', '/vault/items?name=no-token.txt', raw=b'abc', headers={'Content-Type':'application/octet-stream'}, cookie=admin_cookie); eq(st, 401, 'upload no token'); eq(j.get('code'), 'VAULT_LOCKED', 'no token locked')
            # 正常上传
            st, up, _ = req(srv, 'POST', '/vault/items?name=' + urllib.parse.quote(SECRET_NAME), raw=SECRET, headers={**H, 'Content-Type':'application/octet-stream'}, cookie=admin_cookie); eq(st, 201, f'vault upload {st} {up}'); item = up.get('item') or {}; state['item_id'] = item.get('id'); ok(item.get('id', '').startswith('vi') and item.get('name') == SECRET_NAME and item.get('size') == len(SECRET) and item.get('mime', '').startswith('text/'), f'item shape {item}')
            st, lst, _ = req(srv, 'GET', '/vault/items', headers=H, cookie=admin_cookie); eq(st, 200, 'list'); eq(len(lst.get('items', [])), 1, 'one item'); eq(lst['items'][0]['name'], SECRET_NAME, 'listed original name'); eq(lst['items'][0]['size'], len(SECRET), 'listed size'); eq(lst.get('usedBytes'), len(SECRET), 'usedBytes')
            # 下载
            st, raw, hdr = req(srv, 'GET', f"/vault/items/{item['id']}/download", headers=H, cookie=admin_cookie); eq(st, 200, 'download'); eq(raw, SECRET, 'download plaintext roundtrip'); ok('no-store' in hdr.get('Cache-Control', ''), 'no-store cache'); ok("UTF-8''" in hdr.get('Content-Disposition', '') and urllib.parse.quote(SECRET_NAME) in hdr.get('Content-Disposition', ''), f'disposition {hdr.get("Content-Disposition")}')
            st, j, _ = req(srv, 'GET', f"/vault/items/{item['id']}/download", cookie=admin_cookie); eq(st, 401, 'download without token 401'); eq(j.get('code'), 'VAULT_LOCKED', 'download locked code')
            st, j, _ = req(srv, 'GET', f"/vault/items/{item['id']}/download", headers={'X-Vault-Token':'bogus'}, cookie=admin_cookie); eq(st, 401, 'bogus token 401')
            # 落盘静态加密检查
            vdir = srv.data / 'vault'; enc = vdir / (item['id'] + '.enc'); ok(enc.exists(), f'enc file exists {list(vdir.iterdir())}')
            ok(stat.S_IMODE(vdir.stat().st_mode) == 0o700, f'vault dir 0700 got {oct(stat.S_IMODE(vdir.stat().st_mode))}')
            ok(stat.S_IMODE(enc.stat().st_mode) == 0o600, f'enc file 0600 got {oct(stat.S_IMODE(enc.stat().st_mode))}')
            enc_raw = enc.read_bytes(); ok(len(enc_raw) == len(SECRET), 'ciphertext length == plaintext length'); ok(enc_raw != SECRET, 'ciphertext differs'); ok(SECRET_TEXT.encode('utf-8') not in enc_raw and 'SECRET-CONTENT-E76'.encode() not in enc_raw, 'ciphertext contains no plaintext')
            db_raw = (srv.data / 'db.json').read_text(encoding='utf-8'); ok('SECRET-CONTENT-E76' not in db_raw and '年终奖' not in db_raw and SECRET_NAME not in db_raw, 'db.json contains no plaintext filename/content')
            db = json.loads(db_raw); v = (db.get('vaults') or {}).get('admin') or {}; ok(v.get('enabled') is True and len(v.get('salt', '')) == 32 and set(v.get('wrapped', {}).keys()) >= {'iv','tag','ct'}, f'vault record shape {list(v.keys())}')
            rec = (v.get('items') or {}).get(item['id']) or {}; ok('name' not in rec and set(rec.get('meta', {}).keys()) >= {'iv','tag','ct'} and set(rec.get('content', {}).keys()) == {'iv','tag'}, f'item record meta-only {list(rec.keys())}'); ok(not any(it.get('name') == SECRET_NAME for it in (db.get('items') or {}).values()), 'vault item must not enter normal items')
            # token 不落盘
            ok(tok1 not in db_raw, 'vault token not persisted in db.json'); 
            for f in srv.data.rglob('*'):
                if f.is_file() and f != enc and f.stat().st_size < 5_000_000:
                    try:
                        txt = f.read_text(encoding='utf-8', errors='ignore')
                        ok(tok1 not in txt, f'vault token leaked to {f.name}')
                    except Exception: pass
            # 普通搜索 / 本地 AI 搜索 / AI 问答均搜不到保险箱
            for q in ['SECRET-CONTENT-E76', '年终奖', '机密']:
                st, sr, _ = req(srv, 'GET', '/search?q=' + urllib.parse.quote(q), cookie=admin_cookie); eq(st, 200, f'normal search {q}'); srt = json.dumps(sr, ensure_ascii=False); ok(SECRET_NAME not in srt and 'SECRET-CONTENT' not in srt, f'normal search leaks vault for {q}: {srt[:200]}')
                st, ar, _ = req(srv, 'POST', '/ai/search', {'query':q}, cookie=admin_cookie); eq(st, 200, f'ai search {q}'); eq(ar.get('total'), 0, f'ai search must not hit vault for {q}: {ar}'); eq(ar.get('results'), [], f'ai search results empty {q}')
            st, ov, _ = req(srv, 'GET', '/ai/overview', cookie=admin_cookie); eq(st, 200, 'ai overview'); eq(ov.get('docs'), 0, 'ai overview docs excludes vault'); eq(ov.get('indexed'), 0, 'ai indexed excludes vault')
            st, ask, _ = req(srv, 'POST', '/ai/ask', {'question':'年终奖方案的机密内容是什么'}, cookie=admin_cookie); eq(st, 200, 'ai ask'); eq(ask.get('sources'), [], f'ai ask sources empty {ask}'); ok('SECRET-CONTENT' not in json.dumps(ask, ensure_ascii=False), 'ai ask no vault content')
        import urllib.parse
        test('API 创建与加密落盘：口令校验、setup/status、错误口令 401、上传/列表/下载原文一致、磁盘 0700/0600 密文与 db 元数据无明文、令牌不落盘、搜索与本地 AI 零泄漏', api_setup_and_encrypt)

        def api_lock_unlock_pass_restart_delete():
            tok1 = state['tok1']; iid = state['item_id']; H = {'X-Vault-Token':tok1}
            # 删除条目流程：再传一个临时文件并删除
            st, up2, _ = req(srv, 'POST', '/vault/items?name=' + urllib.parse.quote('临时删除.txt'), raw=b'to-delete-e76', headers={**H, 'Content-Type':'application/octet-stream'}, cookie=admin_cookie); eq(st, 201, 'upload temp'); tid = up2['item']['id']
            st, before, _ = req(srv, 'GET', '/vault/items', headers=H, cookie=admin_cookie); eq(len(before['items']), 2, 'two items'); eq(before.get('usedBytes'), len(SECRET) + len(b'to-delete-e76'), 'used bytes includes both')
            st, dl, _ = req(srv, 'DELETE', f'/vault/items/{tid}', headers=H, cookie=admin_cookie); eq(st, 200, 'delete item'); ok(dl.get('ok') is True, 'delete ok')
            ok(not (srv.data / 'vault' / (tid + '.enc')).exists(), 'enc file removed'); st, j, _ = req(srv, 'GET', f'/vault/items/{tid}/download', headers=H, cookie=admin_cookie); eq(st, 404, 'deleted download 404')
            st, after, _ = req(srv, 'GET', '/vault/items', headers=H, cookie=admin_cookie); eq(len(after['items']), 1, 'one item after delete'); eq(after.get('usedBytes'), len(SECRET), 'used bytes after delete')
            # 锁定使旧 token 失效
            st, lk, _ = req(srv, 'POST', '/vault/lock', {}, headers=H, cookie=admin_cookie); eq(st, 200, 'lock'); ok(lk.get('ok') is True, 'lock ok')
            st, j, _ = req(srv, 'GET', '/vault/items', headers=H, cookie=admin_cookie); eq(st, 401, 'locked items 401'); eq(j.get('code'), 'VAULT_LOCKED', 'locked code')
            st, j, _ = req(srv, 'GET', f'/vault/items/{iid}/download', headers=H, cookie=admin_cookie); eq(st, 401, 'locked download 401')
            st, j, _ = req(srv, 'GET', '/vault/status', headers=H, cookie=admin_cookie); eq(j.get('unlocked'), False, 'locked status false'); eq(j.get('itemCount'), 1, 'locked itemCount still 1')
            # 解锁
            st, un, _ = req(srv, 'POST', '/vault/unlock', {'passphrase':PASS1}, cookie=admin_cookie); eq(st, 200, f'unlock {st} {un}'); tok2 = un.get('vaultToken'); ok(tok2 and tok2 != tok1, 'new token after unlock'); state['tok2'] = tok2
            st, j, _ = req(srv, 'GET', '/vault/items', headers={'X-Vault-Token':tok1}, cookie=admin_cookie); eq(st, 401, 'old token still revoked')
            st, raw, _ = req(srv, 'GET', f'/vault/items/{iid}/download', headers={'X-Vault-Token':tok2}, cookie=admin_cookie); eq(raw, SECRET, 'download after relock/unlock')
            # 修改主密码：错旧口令 401，正确旧口令成功，旧 token 失效
            st, j, _ = req(srv, 'POST', '/vault/passphrase', {'oldPassphrase':'Wrong Old 2026','newPassphrase':PASS2}, headers={'X-Vault-Token':tok2}, cookie=admin_cookie); eq(st, 401, 'change with wrong old 401'); eq(j.get('code'), 'VAULT_BAD_PASSPHRASE', 'change wrong old code')
            st, ch, _ = req(srv, 'POST', '/vault/passphrase', {'oldPassphrase':PASS1,'newPassphrase':PASS2}, headers={'X-Vault-Token':tok2}, cookie=admin_cookie); eq(st, 200, f'change pass {st} {ch}'); tok3 = ch.get('vaultToken'); ok(tok3 and tok3 != tok2 and ch.get('expiresAt'), 'new token after passphrase change'); state['tok3'] = tok3
            st, j, _ = req(srv, 'GET', '/vault/items', headers={'X-Vault-Token':tok2}, cookie=admin_cookie); eq(st, 401, 'token revoked after pass change')
            st, lst, _ = req(srv, 'GET', '/vault/items', headers={'X-Vault-Token':tok3}, cookie=admin_cookie); eq(st, 200, 'list after pass change'); eq(len(lst['items']), 1, 'items kept'); eq(lst['items'][0]['name'], SECRET_NAME, 'name decrypts with new key-wrap')
            st, raw, _ = req(srv, 'GET', f'/vault/items/{iid}/download', headers={'X-Vault-Token':tok3}, cookie=admin_cookie); eq(raw, SECRET, 'download after pass change')
            # 旧口令失效、新口令解锁
            req(srv, 'POST', '/vault/lock', {}, cookie=admin_cookie)
            st, j, _ = req(srv, 'POST', '/vault/unlock', {'passphrase':PASS1}, cookie=admin_cookie); eq(st, 401, 'old pass after change 401'); eq(j.get('code'), 'VAULT_BAD_PASSPHRASE', 'old pass code')
            st, un2, _ = req(srv, 'POST', '/vault/unlock', {'passphrase':PASS2}, cookie=admin_cookie); eq(st, 200, 'new pass unlock'); tok4 = un2.get('vaultToken'); state['tok4'] = tok4
            st, raw, _ = req(srv, 'GET', f'/vault/items/{iid}/download', headers={'X-Vault-Token':tok4}, cookie=admin_cookie); eq(raw, SECRET, 'download with new pass token')
            ok(tok3 not in (srv.data / 'db.json').read_text(encoding='utf-8') and tok4 not in (srv.data / 'db.json').read_text(encoding='utf-8'), 'new tokens not persisted')
            # 重启：会话只存内存，重启后旧 token 失效且默认锁定；数据仍在
            srv.restart()
            cookie2 = login_cookie(srv, {'user':'admin','token':srv.token}); state['admin_cookie_after'] = cookie2
            st, j, _ = req(srv, 'GET', '/vault/status', headers={'X-Vault-Token':tok4}, cookie=cookie2); eq(st, 200, 'status after restart'); ok(j.get('enabled') is True and j.get('unlocked') is False, f'locked after restart {j}'); eq(j.get('itemCount'), 1, 'itemCount persisted'); eq(j.get('usedBytes'), len(SECRET), 'used persisted')
            st, j, _ = req(srv, 'GET', '/vault/items', headers={'X-Vault-Token':tok4}, cookie=cookie2); eq(st, 401, 'old token invalid after restart'); eq(j.get('code'), 'VAULT_LOCKED', 'restart locked code')
            st, un3, _ = req(srv, 'POST', '/vault/unlock', {'passphrase':PASS2}, cookie=cookie2); eq(st, 200, 'unlock after restart'); tok5 = un3.get('vaultToken'); state['tok5'] = tok5
            st, raw, _ = req(srv, 'GET', f'/vault/items/{iid}/download', headers={'X-Vault-Token':tok5}, cookie=cookie2); eq(raw, SECRET, 'download after restart + unlock')
            # 其他成员隔离：看不到管理员保险箱，也不能复用管理员 token
            st, est, _ = req(srv, 'GET', '/vault/status', cookie=editor_cookie); ok(est.get('enabled') is False and est.get('unlocked') is False, f'editor vault independent {est}')
            st, j, _ = req(srv, 'GET', '/vault/items', headers={'X-Vault-Token':tok5}, cookie=editor_cookie); eq(st, 404, 'admin vault token rejected for editor (editor has no vault)'); eq(j.get('code'), 'VAULT_NOT_SETUP', 'editor no setup')
            # 保持一个内存会话用于 UI，但稍后显示 UI 前再锁定（这里显式锁定让 UI 验证默认锁态）
            st, j, _ = req(srv, 'POST', '/vault/lock', {}, cookie=cookie2); eq(st, 200, 'final lock for UI')
            state['cookie_ui'] = cookie2
        test('API 生命周期：删除条目与密文清理、锁定撤销 token、解锁、改口令旧失效/新有效且条目保留、重启后旧 token 失效默认锁定并可重新解锁、跨成员隔离', api_lock_unlock_pass_restart_delete)

        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])
            ctx = browser.new_context(viewport={'width':1440,'height':900}); add_cookie(ctx, srv.base, state['cookie_ui']); attach_errors(ctx, errors, external, 'desktop', srv.base)
            page = ctx.new_page(); page.goto(srv.base + '/', wait_until='domcontentloaded')
            page.wait_for_function("() => window.__E76 && window.YUNSHU_ME && window.YUNSHU_ME.role==='admin'", timeout=15000); page.wait_for_timeout(650)
            state['page'] = page

            def ui_locked_unlock_download():
                ok(page.locator('#e76VaultBtn').count() == 1, 'personal center entry injected once'); ok('私人保险箱' in page.locator('#e76VaultBtn').inner_text(), f'entry label {page.locator("#e76VaultBtn").inner_text()}')
                open_vault(page)
                eq(page.locator('#e76Title').inner_text(), '私人保险箱', 'modal title'); ok('E76' in page.locator('#e76Eyebrow').inner_text(), 'eyebrow')
                ok(page.locator('#e76LockedBox').count() == 1 and page.locator('#e76SetupBox').count() == 0, 'existing vault shows locked state, not setup')
                ok('已锁定' in page.locator('#e76LockedBox').inner_text(), 'locked badge'); ok('10 分钟' in page.locator('#e76LockedBox').inner_text(), 'auto lock minutes')
                page.screenshot(path=str(SHOTS / 'desktop-vault-locked.png'))
                # 错误口令
                page.locator('#e76UnlockPass').fill('Definitely Wrong Pass'); page.locator('#e76UnlockBtn').click()
                page.wait_for_function("() => window.__E76.state().err && !window.__E76.state().busy", timeout=8000); page.wait_for_timeout(150)
                ok('主密码错误' in page.locator('#e76Err').inner_text(), f'wrong pass error ui: {page.locator("#e76Err").inner_text()}'); ok(page.locator('#e76LockedBox').count() == 1, 'stays locked after wrong pass')
                # 正确口令解锁
                page.locator('#e76UnlockPass').fill(PASS2); page.locator('#e76UnlockBtn').click()
                page.wait_for_selector('#e76UnlockedBox', timeout=9000)
                page.wait_for_function("() => window.__E76.state().items.length === 1 && !window.__E76.state().uploading && !window.__E76.state().busy", timeout=8000); page.wait_for_timeout(200)
                ok('已解锁' in page.locator('#e76UnlockedBox').inner_text(), 'unlocked badge'); ok(SECRET_NAME in page.locator('#e76List').inner_text(), 'item listed with decrypted name'); eq(page.locator('.e76-item').count(), 1, 'one item row')
                ok('条目 1' in page.locator('#e76UnlockedBox').inner_text() or '1 条' in page.locator('#e76UnlockedBox').inner_text(), 'stats count')
                page.screenshot(path=str(SHOTS / 'desktop-vault-unlocked.png'))
                # 下载原文
                with page.expect_download(timeout=10000) as dl_info:
                    page.locator('.e76-item [data-e76act="download"]').first.click()
                dl = dl_info.value; saved = Path(dl.path()).read_bytes(); eq(saved, SECRET, 'UI download plaintext exact'); eq(dl.suggested_filename, SECRET_NAME, 'UI download filename')
                page.wait_for_function("() => window.__E76.state().msg.includes('已开始下载')", timeout=4000)
            test('UI 锁定/解锁/下载：个人中心入口、已有保险箱显示已锁定与自动锁定说明、错误口令提示、正确口令解锁并列出解密文件名、下载得到原文', ui_locked_unlock_download)

            def ui_upload_change_delete_lock():
                # 拖入/选择上传
                page.locator('#e76File').set_input_files(files=[{'name':'UI-保险箱笔记.md','mimeType':'text/markdown','buffer':'# 私密笔记\n\nUI 上传内容 E76'.encode('utf-8')}])
                page.locator('#e76UploadBtn').click()
                page.wait_for_function("() => window.__E76.state().items.length === 2 && window.__E76.state().items.some(x => x.name === 'UI-保险箱笔记.md') && !window.__E76.state().uploading", timeout=10000); page.wait_for_timeout(200)
                ok('已加密存入保险箱' in page.locator('#e76Msg').inner_text(), f'upload msg {page.locator("#e76Msg").inner_text()}'); ok('UI-保险箱笔记.md' in page.locator('#e76List').inner_text(), 'uploaded item listed'); eq(page.locator('.e76-item').count(), 2, 'two rows')
                page.screenshot(path=str(SHOTS / 'desktop-vault-uploaded.png'))
                # 修改主密码：校验不一致/错误原口令/成功
                page.locator('#e76ChangeBtn').click(); page.wait_for_selector('#e76ChangeBox', timeout=3000)
                page.locator('#e76OldPass').fill(PASS2); page.locator('#e76NewPass').fill(PASS3); page.locator('#e76NewPass2').fill('Mismatch Pass 2026'); page.locator('#e76ChangeSubmit').click()
                page.wait_for_function("() => window.__E76.state().err && !window.__E76.state().busy", timeout=4000); ok('不一致' in page.locator('#e76Err').inner_text(), f'mismatch error {page.locator("#e76Err").inner_text()}')
                # 校验失败后会重绘表单（输入框被清空），重新填写三项再测错误原口令
                page.locator('#e76OldPass').fill('Wrong Old 2026!'); page.locator('#e76NewPass').fill(PASS3); page.locator('#e76NewPass2').fill(PASS3); page.locator('#e76ChangeSubmit').click()
                page.wait_for_function("() => window.__E76.state().err && !window.__E76.state().busy && window.__E76.state().err.includes('原主密码错误')", timeout=6000); ok(page.locator('#e76ChangeBox').count() == 1, 'change box stays after wrong old')
                page.locator('#e76OldPass').fill(PASS2); page.locator('#e76NewPass').fill(PASS3); page.locator('#e76NewPass2').fill(PASS3); page.locator('#e76ChangeSubmit').click()
                page.wait_for_function("() => !window.__E76.state().changeOpen && window.__E76.state().msg.includes('主密码已更新') && window.__E76.state().items.length === 2", timeout=10000); page.wait_for_timeout(250)
                ok(page.locator('#e76ChangeBox').count() == 0, 'change box closes'); ok('UI-保险箱笔记.md' in page.locator('#e76List').inner_text(), 'items remain after pass change')
                page.screenshot(path=str(SHOTS / 'desktop-vault-changed.png'))
                # 删除 UI 项（确认对话框）
                page.once('dialog', lambda d: d.accept())
                page.locator('.e76-item', has_text='UI-保险箱笔记.md').locator('[data-e76act="delete"]').click()
                page.wait_for_function("() => window.__E76.state().items.length === 1 && !window.__E76.state().items.some(x => x.name === 'UI-保险箱笔记.md')", timeout=8000); page.wait_for_timeout(200)
                ok('条目已删除' in page.locator('#e76Msg').inner_text(), 'delete msg'); eq(page.locator('.e76-item').count(), 1, 'one row after delete')
                # 锁定
                page.locator('#e76LockBtn').click(); page.wait_for_selector('#e76LockedBox', timeout=8000); page.wait_for_function("() => !window.__E76.state().loading && window.__E76.state().token === false", timeout=6000); page.wait_for_timeout(150)
                eq(page.locator('#e76UnlockedBox').count(), 0, 'unlocked box gone'); eq(page.locator('.e76-item').count(), 0, 'items hidden in locked state'); ok('已锁定' in page.locator('#e76LockedBox').inner_text(), 'locked after click')
                page.screenshot(path=str(SHOTS / 'desktop-vault-relocked.png'))
            test('UI 上传/改口令/删除/锁定：加密上传并显示成功、改口令前端校验与成功保留条目、确认删除、立即锁定隐藏内容', ui_upload_change_delete_lock)

            def ui_reload_and_english():
                page.locator('#e76Close').click(); page.wait_for_timeout(150)
                page.reload(wait_until='domcontentloaded'); page.wait_for_function("() => window.__E76 && window.YUNSHU_ME", timeout=15000); page.wait_for_timeout(600)
                open_vault(page); ok(page.locator('#e76LockedBox').count() == 1, 'after page reload vault is locked (token memory only)')
                ok('条目 1' in page.locator('#e76LockedBox').inner_text() or '1 条' in page.locator('#e76LockedBox').inner_text(), 'locked stats still show item count')
                # 用新口令（UI 修改后的 PASS3）解锁
                page.locator('#e76UnlockPass').fill(PASS3); page.locator('#e76UnlockBtn').click(); page.wait_for_selector('#e76UnlockedBox', timeout=9000)
                page.wait_for_function("() => window.__E76.state().items.length === 1 && window.__E76.state().items[0].name.includes('机密')", timeout=7000); page.wait_for_timeout(200)
                # 英文
                page.locator('#e76Close').click(); page.wait_for_timeout(150); page.locator('#langBtn').click(); page.wait_for_timeout(500)
                ok('Private vault' in page.locator('#e76VaultBtn').inner_text(), f'entry EN {page.locator("#e76VaultBtn").inner_text()}')
                open_vault(page); eq(page.locator('#e76Title').inner_text(), 'Private vault', 'title EN'); ok('Unlocked' in page.locator('#e76UnlockedBox').inner_text(), 'badge EN'); ok('Unlock state is kept in page memory' in page.locator('#e76Foot').inner_text(), 'foot EN'); ok('Change passphrase' in page.locator('#e76ChangeBtn').inner_text(), 'change btn EN')
                page.screenshot(path=str(SHOTS / 'desktop-vault-en.png'))
                page.locator('#e76Close').click(); page.wait_for_timeout(150); page.locator('#langBtn').click(); page.wait_for_timeout(450)
                ok('私人保险箱' in page.locator('#e76VaultBtn').inner_text(), 'entry zh restored')
            test('UI 刷新与英文：刷新页面后保险箱默认锁定且条目仍在、用改后新口令可解锁；英文入口/标题/徽标/按钮同步', ui_reload_and_english)
            ctx.close()

            def ui_mobile():
                mctx = browser.new_context(viewport={'width':390,'height':844}, is_mobile=True, has_touch=True); add_cookie(mctx, srv.base, state['cookie_ui']); attach_errors(mctx, errors, external, 'mobile', srv.base)
                mp = mctx.new_page(); mp.goto(srv.base + '/', wait_until='domcontentloaded'); mp.wait_for_function("() => window.__E76 && window.YUNSHU_ME", timeout=15000); mp.wait_for_timeout(600)
                mp.evaluate("() => window.__E76.open()"); mp.wait_for_selector('#e76Vault:not([hidden])', timeout=4000)
                mp.wait_for_function("() => window.__E76.state().status && !window.__E76.state().loading", timeout=8000); mp.wait_for_timeout(200)
                ok(mp.locator('#e76LockedBox').count() == 1, 'mobile new context is locked')
                ok(mp.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"), 'mobile page no overflow')
                card = mp.locator('.e76-card').bounding_box(); ok(card and card['width'] <= 391 and card['x'] >= -1 and card['y'] >= -1, f'mobile card fits {card}')
                mp.screenshot(path=str(SHOTS / 'mobile-vault-locked.png'))
                mp.locator('#e76UnlockPass').fill(PASS3); mp.locator('#e76UnlockBtn').tap()
                mp.wait_for_selector('#e76UnlockedBox', timeout=9000); mp.wait_for_function("() => window.__E76.state().items.length === 1", timeout=7000); mp.wait_for_timeout(250)
                ok(SECRET_NAME in mp.locator('#e76List').inner_text(), 'mobile item name visible')
                ok(mp.locator('#e76UploadBtn').bounding_box()['x'] + mp.locator('#e76UploadBtn').bounding_box()['width'] <= 391, 'mobile upload button fits')
                ok(mp.evaluate("() => { const b = document.querySelector('.e76-card'); return b.scrollWidth <= b.clientWidth + 1; }"), 'mobile card no inner overflow')
                mp.screenshot(path=str(SHOTS / 'mobile-vault-unlocked.png'))
                mp.locator('#e76Close').tap(); mp.wait_for_function("() => document.getElementById('e76Vault').hidden", timeout=3000)
                mctx.close()
            test('手机 390×844：保险箱模态全屏适配、锁定与解锁表单及条目列表不横向溢出、可关闭', ui_mobile)

        ok(not errors, f'page errors: {errors[:5]}'); ok(not external, f'external requests: {external[:5]}')
    finally:
        try:
            if browser: browser.close()
        except Exception: pass
        srv.stop()
    passed = sum(1 for _, okk, _ in results if okk); print(f'\nE76 {passed}/{len(results)} passed')
    sys.exit(0 if passed == len(results) else 1)
if __name__ == '__main__': main()
