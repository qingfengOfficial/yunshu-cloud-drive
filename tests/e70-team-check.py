#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E70 团队空间验收：用户组、共享库、成员权限、文件锁、前端团队工作台、手机/英文/减弱动效。"""
import json, os, shutil, socket, subprocess, sys, time, urllib.request, urllib.error, uuid, hashlib
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; CHROMIUM = '/usr/local/bin/chromium'; SHOTS = ROOT / '.tasks' / 'e70-team'; results = []
def ok(c, m=''):
    if not c: raise AssertionError(m or 'assertion failed')
def eq(a, b, m=''):
    if a != b: raise AssertionError(f'{m}: got {a!r}, expected {b!r}')
def test(n, fn):
    try: fn(); results.append((n, True, '')); print('✓ ' + n)
    except Exception as e:
        results.append((n, False, str(e))); print('✗ ' + n + ' :: ' + str(e)); import traceback; traceback.print_exc(limit=5)
def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p
class Server:
    def __init__(self):
        self.token = 'e70-token-' + uuid.uuid4().hex; self.tmp = ROOT / ('.tmp-e70-' + str(os.getpid())); self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'; self.proc = None; self.port = 0; self.base = ''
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
    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try: self.proc.wait(timeout=4)
            except subprocess.TimeoutExpired: self.proc.kill(); self.proc.wait(timeout=2)
        shutil.rmtree(self.tmp, ignore_errors=True)
def api(srv, method, path, body=None, raw=None, headers=None, tok=None, cookie=None):
    h = dict(headers or {})
    if tok: h['Authorization'] = 'Bearer ' + tok
    if cookie: h['Cookie'] = cookie; h['Origin'] = srv.base
    data = None
    if body is not None: data = json.dumps(body).encode(); h['Content-Type'] = 'application/json'
    elif raw is not None: data = raw
    req = urllib.request.Request(srv.base + path, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=12) as r: return r.status, json.loads(r.read() or b'{}'), dict(r.headers)
    except urllib.error.HTTPError as e:
        try: j = json.loads(e.read() or b'{}')
        except Exception: j = {}
        return e.code, j, dict(e.headers)
def login_cookie(srv, body):
    st, j, h = api(srv, 'POST', '/auth/login', body); eq(st, 200, f'login {st} {j}'); return h.get('Set-Cookie', '').split(';')[0]
def add_cookie(ctx, base, cookie):
    n, v = cookie.split('=', 1); ctx.add_cookies([{'name': n, 'value': v, 'url': base}])
def upload_api(srv, name, data='E70 内容\n', kind='code', mime='text/plain', cookie=None, tok=None):
    fid = 'f' + uuid.uuid4().hex[:12]; buf = data.encode() if isinstance(data, str) else data
    kw = {'cookie': cookie} if cookie else {'tok': tok}
    st, j, _ = api(srv, 'POST', '/files', {'id':fid,'name':name,'kind':kind,'size':len(buf),'parent':'root','mime':mime}, **kw); ok(st in (200,201), f'create file {st} {j}')
    st, j, _ = api(srv, 'POST', f'/files/{fid}/uploads', {'size':len(buf),'parts':1,'mime':mime,'fingerprint':hashlib.sha256(buf).hexdigest()}, **kw); ok(st in (200,201), f'session {st} {j}')
    st, _, _ = api(srv, 'PUT', f'/uploads/{fid}/parts/0', raw=buf, headers={'Content-Type':'application/octet-stream'}, **kw); ok(st == 204, f'part {st}')
    st, j, _ = api(srv, 'POST', f'/uploads/{fid}/complete', {}, **kw); ok(st == 200, f'complete {st} {j}')
    return fid
def attach_errors(ctx, errors, label, external, base):
    def on_page(page):
        page.on('pageerror', lambda e: errors.append(f'{label}:pageerror:{e}'))
        page.on('console', lambda m: errors.append(f'{label}:console:{m.text}') if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        page.on('request', lambda r: external.append(f'{label}:{r.url}') if not (r.url.startswith(base) or r.url.startswith('data:') or r.url.startswith('blob:') or r.url.startswith('chrome-extension:') or r.url.startswith('chrome:')) else None)
    ctx.on('page', on_page)

def main():
    from playwright.sync_api import sync_playwright
    SHOTS.mkdir(parents=True, exist_ok=True); srv = Server(); srv.start(); errors, external = [], []; browser = None; created = {}
    try:
        admin_cookie = login_cookie(srv, {'user':'admin','token':srv.token})
        users = {}
        for key, email, role, pw in [('alice','alice@example.com','editor','alice-pass-1234'),('bob','bob@example.com','viewer','bob-pass-12345'),('carol','carol@example.com','editor','carol-pass-1234')]:
            st, j, _ = api(srv, 'POST', '/admin/users', {'email':email,'password':pw,'role':role,'quotaGB':0.5}, tok=srv.token); ok(st == 201, f'create {key} {st} {j}')
            users[key] = {'id':j['user']['id'], 'email':email, 'pw':pw, 'role':role, 'cookie':login_cookie(srv, {'email':email,'password':pw})}
        f1 = upload_api(srv, '品牌指南.md', '# 品牌指南\n\n主色为朱砂红。\n', cookie=users['alice']['cookie'])
        f2 = upload_api(srv, '标识手册.pdf', b'%PDF-1.4\n%E70 sample\n', kind='pdf', mime='application/pdf', cookie=users['alice']['cookie'])
        upload_api(srv, '管理员素材A.md', '# 管理员素材\n\n用于界面验收。\n', tok=srv.token)
        upload_api(srv, '管理员素材B.pdf', b'%PDF-1.4\n%E70 admin sample\n', kind='pdf', mime='application/pdf', tok=srv.token)

        def api_flow():
            st, j, _ = api(srv, 'POST', '/groups', {'name':'设计组','description':'设计成员','members':[users['alice']['id'], users['bob']['id']]}, tok=srv.token); eq(st, 201, f'group create {st} {j}'); gid = j['group']['id']; created['gid'] = gid
            st, j, _ = api(srv, 'POST', '/groups', {'name':'设计组'}, cookie=users['alice']['cookie']); eq(st, 403, 'non-admin group create 403')
            st, j, _ = api(srv, 'GET', '/groups', cookie=users['alice']['cookie']); ok(any(g['id'] == gid for g in j['groups']), 'alice sees own group')
            st, j, _ = api(srv, 'POST', '/libraries', {'name':'品牌共享库','description':'品牌素材与规范','members':[{'type':'group','id':gid,'role':'viewer'},{'type':'user','id':users['carol']['id'],'role':'editor'}]}, cookie=users['alice']['cookie']); eq(st, 201, f'lib create {st} {j}'); lib = j['library']; lid = lib['id']; created['lid'] = lid
            eq(lib['myRole'], 'manager', 'alice manager'); ok(len(lib['members']) >= 3, f'members {lib["members"]}')
            st, j, _ = api(srv, 'GET', f'/libraries/{lid}', cookie=users['bob']['cookie']); eq(st, 200, f'bob lib view {st}'); eq(j['library']['myRole'], 'viewer', 'bob viewer via group')
            st, j, _ = api(srv, 'POST', f'/libraries/{lid}/items', {'itemIds':[f1, f2]}, cookie=users['alice']['cookie']); eq(st, 200, f'add items {st} {j}'); eq(j['added'], 2, 'added 2'); refs = {x['name']:x for x in j['library']['items']}; created['ref1'] = refs['品牌指南.md']['id']; created['ref2'] = refs['标识手册.pdf']['id']
            st, j, _ = api(srv, 'POST', f'/libraries/{lid}/items', {'itemIds':[f1]}, cookie=users['bob']['cookie']); eq(st, 403, 'viewer cannot add')
            st, j, _ = api(srv, 'GET', f'/libraries/{lid}', cookie=users['carol']['cookie']); eq(j['library']['myRole'], 'editor', 'carol editor')
            # content download as viewer
            req = urllib.request.Request(srv.base + f'/libraries/{lid}/items/{created["ref1"]}/content', headers={'Cookie':users['bob']['cookie']}); raw = urllib.request.urlopen(req, timeout=10).read(); ok('品牌指南'.encode() in raw, 'viewer downloads content')
            st, j, _ = api(srv, 'GET', '/libraries', cookie=users['bob']['cookie']); ok(any(x['id'] == lid for x in j['libraries']), 'bob lists lib')
            # non-member sees none
            st, j, _ = api(srv, 'POST', '/admin/users', {'email':'outsider@example.com','password':'outsider-pass-1','role':'editor','quotaGB':0.5}, tok=srv.token); outsider_c = login_cookie(srv, {'email':'outsider@example.com','password':'outsider-pass-1'})
            st, j, _ = api(srv, 'GET', f'/libraries/{lid}', cookie=outsider_c); eq(st, 403, 'outsider 403')
            # lock by alice -> carol conflict 409, bob viewer 403
            st, j, _ = api(srv, 'POST', f'/libraries/{lid}/items/{created["ref1"]}/lock', {'note':'校对中','minutes':30}, cookie=users['alice']['cookie']); eq(st, 200, f'lock {st} {j}'); lk = j['item']['lock']; ok(lk and lk['mine'] and lk['note'] == '校对中' and lk['until'] > time.time()*1000, f'lock data {lk}')
            st, j, _ = api(srv, 'POST', f'/libraries/{lid}/items/{created["ref1"]}/lock', {}, cookie=users['carol']['cookie']); eq(st, 409, 'carol lock conflict'); eq(j.get('code'), 'ITEM_LOCKED', 'code ITEM_LOCKED')
            st, j, _ = api(srv, 'POST', f'/libraries/{lid}/items/{created["ref1"]}/lock', {}, cookie=users['bob']['cookie']); eq(st, 403, 'bob viewer lock 403')
            st, j, _ = api(srv, 'DELETE', f'/libraries/{lid}/items/{created["ref1"]}/lock', cookie=users['alice']['cookie']); eq(st, 200, 'alice unlock'); ok(not j['item']['lock'], 'lock cleared')
            # manager patch members
            st, j, _ = api(srv, 'PATCH', f'/libraries/{lid}', {'members':[{'type':'user','id':users['carol']['id'],'role':'editor'}]}, cookie=users['alice']['cookie']); eq(st, 200, 'patch members'); ok(any(m['id'] == users['alice']['id'] for m in j['library']['members']), 'manager kept')
            # bad group / 404
            st, j, _ = api(srv, 'POST', '/libraries', {'name':''}, cookie=users['alice']['cookie']); eq(st, 400, 'empty name 400')
        test('API：用户组、共享库权限、跨组只读、添加/下载、锁冲突 409 与解锁', api_flow)

        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])
            ctx = browser.new_context(viewport={'width':1440,'height':900}); add_cookie(ctx, srv.base, admin_cookie); attach_errors(ctx, errors, 'admin', external, srv.base)
            page = ctx.new_page(); page.goto(srv.base + '/', wait_until='domcontentloaded')
            page.wait_for_function("() => window.__E70 && window.YUNSHU_ME && window.YUNSHU_ME.role==='admin'", timeout=15000); page.wait_for_timeout(500)

            def ui_group_and_library():
                ok(page.locator('#e70TeamNav').count() == 1, 'team nav injected')
                page.locator('#e70TeamNav').click(); page.wait_for_selector('#e70Team:not([hidden])'); page.wait_for_function("() => !window.__E70.state().loading", timeout=8000)
                ok('共享库' in page.locator('#e70Team').inner_text(), 'team modal zh')
                # create group in UI
                page.locator('[data-e70tab="groups"]').click(); page.wait_for_timeout(150)
                page.locator('[data-e70act="new-group"]').click(); page.wait_for_selector('#e70GroupForm')
                page.locator('#e70GroupForm [name="name"]').fill('视觉组'); page.locator('#e70GroupForm [name="description"]').fill('视觉与插画')
                page.locator('#e70GroupForm [data-e70gmember]').first.check()
                page.locator('[data-e70act="save-group"]').click(); page.wait_for_function("() => /视觉组/.test(document.querySelector('#e70Body').innerText)", timeout=8000)
                st, j, _ = api(srv, 'GET', '/groups', tok=srv.token); ok(any(g['name'] == '视觉组' for g in j['groups']), 'group created via UI'); eq(len([g for g in j['groups'] if g['name']=='视觉组'][0]['members']), 1, 'group member picked')
                page.screenshot(path=str(SHOTS / 'desktop-team-groups.png'))
                # libraries tab
                page.locator('[data-e70tab="libraries"]').click(); page.wait_for_timeout(150)
                page.locator('[data-e70act="new-lib"]').click(); page.wait_for_selector('#e70CreateLibForm')
                page.locator('#e70CreateLibForm [name="name"]').fill('管理员共享库'); page.locator('#e70CreateLibForm [name="description"]').fill('用于验收的共享库')
                page.locator('#e70CreateLibForm button[type="submit"]').click(); page.wait_for_function("() => window.__E70.state().libs.some(l => l.name==='管理员共享库')", timeout=8000)
                page.locator('[data-e70act="open-lib"]', has_text='管理员共享库').click(); page.wait_for_function("() => window.__E70.state().lib && window.__E70.state().lib.name==='管理员共享库'", timeout=8000)
                # add files
                page.locator('[data-e70act="toggle-add"]').click(); page.wait_for_selector('#e70AddBox')
                boxes = page.locator('#e70AddBox [data-e70file]'); ok(boxes.count() >= 2, f'available files {boxes.count()}')
                boxes.first.check(); page.locator('[data-e70act="save-add"]').click(); page.wait_for_function("() => window.__E70.state().lib && window.__E70.state().lib.items.length===1", timeout=8000)
                # lock and unlock
                page.locator('.e70-item [data-e70act="lock"]').first.click(); page.wait_for_selector('.e70-item .e70-lock', timeout=8000)
                ok('30 分钟' in page.locator('.e70-item .e70-lock').inner_text() or '锁定' in page.locator('.e70-item .e70-lock').inner_text(), 'lock pill visible')
                page.screenshot(path=str(SHOTS / 'desktop-team-library-locked.png'))
                page.locator('.e70-item [data-e70act="unlock"]').first.click(); page.wait_for_function("() => !document.querySelector('.e70-item .e70-lock')", timeout=8000)
                # edit members, add group row
                page.locator('[data-e70act="edit-members"]').click(); page.wait_for_selector('#e70MemberEditor')
                page.locator('[data-e70act="add-member-row"]').click(); page.wait_for_timeout(120); page.locator('[data-e70act="save-members"]').click(); page.wait_for_function("() => !document.querySelector('#e70MemberEditor')", timeout=8000)
                st, j, _ = api(srv, 'GET', '/libraries', tok=srv.token); ml = [x for x in j['libraries'] if x['name']=='管理员共享库'][0]; ok(any(m['type']=='group' for m in ml['members']), f'group member saved {ml["members"]}')
                # library detail visual
                page.screenshot(path=str(SHOTS / 'desktop-team-library.png'))
            test('前端：团队入口、用户组创建、共享库创建/添加文件/锁定解锁/成员编辑', ui_group_and_library)

            def ui_bilingual_mobile():
                page.locator('#e70Close').click(); page.wait_for_timeout(150); eq(page.locator('#e70Team').get_attribute('hidden'), '', 'modal closed')
                page.locator('#langBtn').click(); page.wait_for_timeout(450)
                eq(page.locator('#e70TeamNav').inner_text().strip(), 'Team', 'nav EN')
                page.locator('#e70TeamNav').click(); page.wait_for_selector('#e70Team:not([hidden])'); page.wait_for_function("() => !window.__E70.state().loading", timeout=8000); page.wait_for_timeout(250)
                txt = page.locator('#e70Team').inner_text(); ok('Team workspace' in txt and 'Libraries' in txt, f'english title missing: {txt[:120]}')
                ok('New library' in txt or 'Open' in txt or 'Libraries' in txt, 'english body controls')
                page.screenshot(path=str(SHOTS / 'desktop-team-en.png'))
                page.keyboard.press('Escape'); page.wait_for_timeout(180); eq(page.locator('#e70Team').get_attribute('hidden'), '', 'Esc closes modal')
                page.locator('#langBtn').click(); page.wait_for_timeout(350)
            test('前端：中英切换同步（标题、导航），Esc 关闭返回', ui_bilingual_mobile)
            ctx.close()

            def mobile_layout():
                mctx = browser.new_context(viewport={'width':390,'height':844}, is_mobile=True, has_touch=True); add_cookie(mctx, srv.base, admin_cookie); attach_errors(mctx, errors, 'mobile', external, srv.base)
                mp = mctx.new_page(); mp.goto(srv.base + '/', wait_until='domcontentloaded'); mp.wait_for_function("() => window.__E70 && window.YUNSHU_ME", timeout=15000); mp.wait_for_timeout(500)
                mp.evaluate("() => window.__E70.open()"); mp.wait_for_function("() => !window.__E70.state().loading", timeout=8000); mp.wait_for_timeout(250)
                ok(mp.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"), 'mobile no horizontal overflow')
                bb = mp.locator('.e70-card').bounding_box(); ok(bb and bb['x'] >= -1 and bb['x'] + bb['width'] <= 391, f'mobile card fits {bb}')
                eq(mp.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth + 1"), True, 'viewport fit')
                mp.screenshot(path=str(SHOTS / 'mobile-team.png'))
                mp.evaluate("() => window.__E70.close()")
                mctx.close()
            test('手机 390×844：团队工作台底部抽屉无横向溢出且卡片贴合视口', mobile_layout)

            def reduced_motion():
                rctx = browser.new_context(viewport={'width':1280,'height':800}, reduced_motion='reduce'); add_cookie(rctx, srv.base, admin_cookie); attach_errors(rctx, errors, 'reduced', external, srv.base)
                rp = rctx.new_page(); rp.goto(srv.base + '/', wait_until='domcontentloaded'); rp.wait_for_function("() => window.__E70 && window.YUNSHU_ME", timeout=15000)
                rp.evaluate("() => window.__E70.open()"); rp.wait_for_selector('#e70Team:not([hidden])'); rp.wait_for_timeout(200)
                anim = rp.locator('.e70-card').evaluate("el => getComputedStyle(el).animationName")
                eq(anim, 'none', 'reduced motion disables modal animation')
                rp.evaluate("() => window.__E70.close()"); rctx.close()
            test('减弱动效：prefers-reduced-motion 下弹层无入场动画', reduced_motion)
        ok(not errors, f'page errors: {errors[:5]}'); ok(not external, f'external requests: {external[:5]}')
    finally:
        try:
            if browser: browser.close()
        except Exception: pass
        srv.stop()
    passed = sum(1 for _, okk, _ in results if okk); print(f'\nE70 {passed}/{len(results)} passed')
    sys.exit(0 if passed == len(results) else 1)
if __name__ == '__main__': main()