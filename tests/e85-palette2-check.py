#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import base64, hashlib, json, os, re, shutil, socket, struct, subprocess, sys, threading, time, urllib.error, urllib.request, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHROMIUM = '/usr/local/bin/chromium'
results = []
STATE = {}

def ok(c, m=''):
    if not c: raise AssertionError(m or 'assertion failed')
def eq(a, b, m=''):
    if a != b: raise AssertionError(f'{m}: got {a!r}, expected {b!r}')
def test(n, fn):
    try:
        fn(); results.append((n, True, '')); print('✓ ' + n)
    except Exception as e:
        results.append((n, False, str(e))); print('✗ ' + n + ' :: ' + str(e)); import traceback; traceback.print_exc(limit=8)

def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p

class Server:
    def __init__(self, prefix='e79', extra_cfg=None, token=None):
        self.token = token or (prefix + '-token-' + uuid.uuid4().hex)
        self.tmp = ROOT / ('.tmp-' + prefix + '-' + str(os.getpid())); self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'; self.proc = None; self.extra_cfg = dict(extra_cfg or {})
    def start(self):
        self.port = free_port(); self.base = f'http://127.0.0.1:{self.port}'; self.local = f'http://localhost:{self.port}'; self.tmp.mkdir(parents=True, exist_ok=True)
        cfg = {'port':self.port,'host':'127.0.0.1','accessMode':'account','dataDir':str(self.data),'token':self.token,'serveStatic':True,'injectToken':False,
               'quotaGB':0.05,'maxFileGB':0.02,'zipLimitGB':0.2,'downloadCacheGB':0.5,'versionMaxCount':6,'trashRetentionDays':30,
               'searchIndexMaxBytes':512*1024,'activityMaxEntries':160}
        cfg.update(self.extra_cfg)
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

def http(srv, method, path, body=None, raw=None, headers=None, tok=None, cookie=None, basic=None, origin='auto', base=None):
    h = dict(headers or {})
    if tok: h['Authorization'] = 'Bearer ' + tok
    if basic:
        h['Authorization'] = 'Basic ' + base64.b64encode((str(basic[0]) + ':' + str(basic[1])).encode('utf-8')).decode('ascii')
    if cookie:
        h['Cookie'] = cookie
        if origin == 'auto': h['Origin'] = (base or srv.base)
        elif origin: h['Origin'] = origin
    data = None
    if body is not None:
        data = json.dumps(body).encode('utf-8'); h.setdefault('Content-Type', 'application/json')
    elif raw is not None:
        data = raw if isinstance(raw, bytes) else raw.encode('utf-8')
    req = urllib.request.Request((base or srv.base) + path, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp: return resp.status, resp.read(), dict(resp.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers)

def japi(srv, method, path, body=None, raw=None, headers=None, tok=None, cookie=None, basic=None, origin='auto', base=None):
    st, data, h = http(srv, method, path, body=body, raw=raw, headers=headers, tok=tok, cookie=cookie, basic=basic, origin=origin, base=base)
    try: j = json.loads(data.decode('utf-8') or '{}')
    except Exception: j = {'_raw': data[:300].decode('utf-8', 'replace')}
    return st, j, h

def login_cookie(srv, body, base=None):
    st, j, h = japi(srv, 'POST', '/auth/login', body, base=base)
    eq(st, 200, f'login {st} {j}')
    return h.get('Set-Cookie', '').split(';')[0]

def create_member(srv, admin_cookie, email, role='editor', pw='member-pass-12345', quota=0.1):
    st, j, _ = japi(srv, 'POST', '/admin/users', {'email':email,'password':pw,'role':role,'quotaGB':quota}, cookie=admin_cookie)
    ok(st in (200, 201), f'create member {email}: {st} {j}')
    return login_cookie(srv, {'email':email,'password':pw})

def add_cookie(ctx, base, cookie):
    n, v = cookie.split('=', 1); ctx.add_cookies([{'name': n, 'value': v, 'url': base}])

def create_file(srv, name, kind='text', parent='root', cookie=None, tok=None, mime='text/plain'):
    fid = 'f' + uuid.uuid4().hex[:14]
    st, j, _ = japi(srv, 'POST', '/files', {'id':fid,'name':name,'kind':kind,'size':0,'parent':parent,'mime':mime}, cookie=cookie, tok=tok)
    ok(st in (200, 201), f'create file {name}: {st} {j}')
    return fid

def upload_bytes(srv, name, content, cookie=None, tok=None, mime='text/plain', parent='root', kind='text'):
    buf = content if isinstance(content, bytes) else content.encode('utf-8'); fid = create_file(srv, name, kind=kind, parent=parent, cookie=cookie, tok=tok, mime=mime)
    st, j, _ = japi(srv, 'POST', f'/files/{fid}/uploads', {'size':len(buf),'parts':1,'partSize':512*1024,'mime':mime,'fingerprint':hashlib.sha256(buf).hexdigest()}, cookie=cookie, tok=tok)
    ok(st in (200, 201), f'init upload {st} {j}')
    st, _, _ = http(srv, 'PUT', f'/uploads/{fid}/parts/0', raw=buf, headers={'Content-Type':'application/octet-stream'}, cookie=cookie, tok=tok); eq(st, 204, f'part {st}')
    st, j, _ = japi(srv, 'POST', f'/uploads/{fid}/complete', {}, cookie=cookie, tok=tok); ok(st == 200, f'complete {st} {j}')
    return fid

def attach_errors(ctx, errors, external, label, base):
    def on_page(page):
        page.on('pageerror', lambda e: errors.append(f'{label}:pageerror:{e}'))
        page.on('console', lambda m: errors.append(f'{label}:console:{m.text}') if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        page.on('request', lambda r: external.append(f'{label}:{r.url}') if not (r.url.startswith(base) or r.url.startswith('data:') or r.url.startswith('blob:') or r.url.startswith('chrome-extension:') or r.url.startswith('chrome:')) else None)
    ctx.on('page', on_page)

def finish(results):
    bad = [r for r in results if not r[1]]
    print(f'\n{len(results) - len(bad)}/{len(results)} passed')
    if bad: sys.exit(1)
import shutil, subprocess, urllib.parse
from types import SimpleNamespace

SHOTS = ROOT / '.tasks' / 'e85-palette2'
SHOTS.mkdir(parents=True, exist_ok=True)


def start_public_server():
    tmp = ROOT / ('.tmp-e85pub-' + str(os.getpid())); data = tmp / 'data'; tmp.mkdir(parents=True, exist_ok=True)
    port = free_port(); base = f'http://127.0.0.1:{port}'
    cfg = {'port':port, 'host':'127.0.0.1', 'accessMode':'public', 'dataDir':str(data), 'token':'e85-pub-token', 'serveStatic':True, 'injectToken':True, 'publicName':'云枢 · 公共投递', 'publicOwner':'public'}
    (tmp / 'config.json').write_text(json.dumps(cfg, ensure_ascii=False))
    env = dict(os.environ); env.update({'PORT':str(port), 'HOST':'127.0.0.1', 'YUNSHU_CONFIG':str(tmp / 'config.json'), 'YUNSHU_ACCESS_MODE':'public', 'DATA_DIR':str(data)})
    proc = subprocess.Popen(['node', 'server.js'], cwd=str(ROOT), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(150):
        try:
            with urllib.request.urlopen(base + '/health', timeout=1) as r:
                if r.status == 200: return proc, tmp, SimpleNamespace(base=base)
        except Exception: time.sleep(0.1)
    proc.kill(); shutil.rmtree(tmp, ignore_errors=True); raise RuntimeError('public server not healthy')


def create_share(srv, cookie, ids, perm='edit', code=None, allow_comments=True):
    body = {'ids':ids, 'perm':perm, 'expiryDays':7}
    if code: body['code'] = code
    if perm == 'edit': body['allowComments'] = allow_comments
    st, j, _ = japi(srv, 'POST', '/shares', body, cookie=cookie)
    ok(st == 201, f'create share {perm} {st} {j}')
    return j['slug']


def post_comment(srv, slug, code, name, text):
    st, j, _ = japi(srv, 'POST', f'/s/{slug}/comments?code={code}', {'name':name, 'text':text}, tok=False)
    ok(st == 201, f'comment {name} {st} {j}')
    return j


def create_approval(srv, cookie, title, item_id, reviewer_id):
    st, j, _ = japi(srv, 'POST', '/approvals', {'title':title, 'note':'E85 调阅台测试', 'itemIds':[item_id], 'reviewers':[reviewer_id]}, cookie=cookie)
    ok(st == 201, f'create approval {title} {st} {j}')
    return j['approval']['id']


def no_overflow(page):
    return page.evaluate("""() => ({ doc: document.documentElement.scrollWidth - document.documentElement.clientWidth,
      body: document.body.scrollWidth - document.body.clientWidth })""")


def pstate(page):
    return page.evaluate("() => window.__E85.state()")


def wait_async(page, q, cond='groups.shares >= 1'):
    cond2 = re.sub(r'(?<![\w.])groups\.', 's.groups.', cond)
    page.wait_for_function("() => { const s = window.__E85.state(); return s.query.toLowerCase() === %s && !s.loading && s.hasAsync && (%s); }" % (json.dumps(q.lower()), cond2), timeout=15000)


def open_palette_js(page):
    page.evaluate("() => window.__E85.open()")
    page.wait_for_selector('#e55Cmdk:not([hidden])', timeout=4000)
    page.wait_for_timeout(120)


def close_palette(page):
    if page.evaluate("() => window.__E85.isOpen()"):
        page.keyboard.press('Escape')
    page.wait_for_function("() => document.getElementById('e55Cmdk').hidden === true", timeout=4000)


def main():
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    srv = Server(prefix='e85', extra_cfg={'quotaGB':0.1}); srv.start()
    errors, external = [], []; browser = None
    try:
        admin = login_cookie(srv, {'user':'admin','token':srv.token})
        ui_c = create_member(srv, admin, 'e85-ui@example.com', 'editor', 'e85-ui-pass-12345')
        st, ul, _ = japi(srv, 'GET', '/admin/users', cookie=admin); eq(st, 200, 'admin users')
        id_by_email = {(u.get('email') or u.get('username')): u.get('id') for u in ul.get('users', [])}
        ui_id = id_by_email.get('e85-ui@example.com'); ok(ui_id, 'ui id')

        seed = {}
        def static_and_sources():
            html_text = (ROOT / 'index.html').read_text(encoding='utf-8')
            ok('id="e85-palette-style"' in html_text, 'E85 style present')
            ok('window.__E85' in html_text and 'e85ScopeBar' in html_text, 'E85 script markers present')
            ok(html_text.index('id="e85-palette-style"') < html_text.index('<script id="ys-i18n-engine">'), 'E85 before i18n engine')
            m = re.search(r'<style id="e85-palette-style">([\s\S]*?)</style>\s*<script>([\s\S]*?)</script>', html_text)
            ok(m is not None, 'E85 style+script extractable')
            for blob in m.groups():
                ok('http://' not in blob and 'https://' not in blob and 'src=' not in blob and '@import' not in blob, 'E85 no external refs')
            js = r'''
const fs=require('fs'); const s=fs.readFileSync(process.argv[1],'utf8');
const re=/<script\b([^>]*)>([\s\S]*?)<\/script>/gi; let m,c=0,bad=[];
while((m=re.exec(s))){ if(/\bsrc\s*=/.test(m[1])) continue; c++; try{ new Function(m[2]); }catch(e){ bad.push([c,e.message]); } }
console.log(JSON.stringify({c,bad}));
'''
            cp = subprocess.run(['node', '-e', js, str(ROOT / 'index.html')], capture_output=True, text=True, check=True)
            info = json.loads(cp.stdout.strip()); eq(info['bad'], [], f'inline compile bad {info}')
            eq(info['c'], 53, f'inline scripts now 53 (E55 upgraded in place; E86 added one; E130 added e130-mcp-script) {info["c"]}')
            subprocess.run(['node', '--check', 'server.js'], cwd=str(ROOT), check=True, capture_output=True, text=True)

            st, h, _ = japi(srv, 'GET', '/health'); eq(st, 200, 'health')
            feat = h.get('features') or {}
            ok(feat.get('palette2') is True and feat.get('paletteGlobal') is True, f'health palette features {feat.get("palette2")} {feat.get("paletteGlobal")}')

            # seed corpus for aggregation
            roadmap_body = '# 星港路线图\n\n季度里程碑：星港量子交付节点与验收清单。\n'.encode('utf-8')
            seed['roadmap'] = upload_bytes(srv, 'E85 星港路线图.md', roadmap_body, cookie=ui_c, mime='text/markdown')
            seed['blueprint'] = upload_bytes(srv, '星港蓝图.txt', b'blueprint plain body\n', cookie=ui_c)
            seed['other'] = upload_bytes(srv, '普通季度记录.txt', b'no keyword here\n', cookie=ui_c)
            seed['trash'] = upload_bytes(srv, '星港废稿.md', b'draft to delete\n', cookie=ui_c, mime='text/markdown')
            seed['slug'] = create_share(srv, ui_c, [seed['roadmap']], perm='edit', code='2468')
            seed['comment'] = post_comment(srv, seed['slug'], '2468', '星港访客', '星港发布前请复核这份路线图')
            st, j, _ = japi(srv, 'POST', '/files/batch', {'action':'trash', 'ids':[seed['trash']]}, cookie=ui_c)
            eq(st, 200, f'trash seed {st} {j}')
            seed['admin_file'] = upload_bytes(srv, '星港审批附件.txt', b'approval attachment\n', cookie=admin)
            seed['aid'] = create_approval(srv, admin, '星港发布审批', seed['admin_file'], ui_id)

            # existing APIs that E85 reuses
            st, j, _ = japi(srv, 'GET', '/search?q=' + urllib.parse.quote('星港量子') + '&limit=10', cookie=ui_c); eq(st, 200, f'search {st}')
            hits = j.get('results') or []
            ok(any(x.get('id') == seed['roadmap'] for x in hits), f'search content hit roadmap {hits[:2]}')
            ok(any(x.get('match') == 'content' for x in hits if x.get('id') == seed['roadmap']), f'search match=content {hits[:2]}')
            st, shares, _ = japi(srv, 'GET', '/shares', cookie=ui_c); eq(st, 200, f'shares {st}')
            ok(any(sh.get('slug') == seed['slug'] for sh in shares), 'shares includes seed')
            st, cm, _ = japi(srv, 'GET', '/comments?q=' + urllib.parse.quote('星港'), cookie=ui_c); eq(st, 200, f'comments q {st}')
            ok(any('星港访客' in (c.get('name') or '') for c in (cm.get('items') or [])), f'comment q hit {cm}')
            st, ap, _ = japi(srv, 'GET', '/approvals?scope=todo&q=' + urllib.parse.quote('星港') + '&limit=10', cookie=ui_c); eq(st, 200, f'approvals q {st}')
            ok(any(a.get('id') == seed['aid'] for a in (ap.get('items') or [])), f'approval q hit {ap.get("items", [])[:1]}')
            st, nt, _ = japi(srv, 'GET', '/notifications?q=' + urllib.parse.quote('星港') + '&limit=20', cookie=ui_c); eq(st, 200, f'notif q {st}')
            ok(nt.get('total', 0) >= 1 and len(nt.get('items') or []) >= 1, f'notif q hit {nt.get("total")}')
            st, tr, _ = japi(srv, 'GET', '/trash?q=' + urllib.parse.quote('星港') + '&limit=10', cookie=ui_c); eq(st, 200, f'trash q {st}')
            ok(any(x.get('id') == seed['trash'] for x in (tr.get('items') or [])), f'trash q hit {tr.get("items", [])[:2]}')
        test('E85-A 静态检查、特性开关与既有聚合数据源', static_and_sources)

        def desktop_ui():
            nonlocal browser
            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox','--disable-dev-shm-usage'])
            ctx = browser.new_context(viewport={'width':1440,'height':900}); attach_errors(ctx, errors, external, 'desktop', srv.base); add_cookie(ctx, srv.base, ui_c)
            page = ctx.new_page(); page.goto(srv.base + '/', wait_until='domcontentloaded')
            page.wait_for_function("() => window.__E85 && window.__E80 && window.__E81 && window.__E82 && window.__E84 && window.YUNSHU_ME", timeout=20000)
            for sel in ('#e80HubNav', '#e81ApprovalNav', '#e82TrashNav', '#e84NotifNav'):
                page.wait_for_selector(sel, state='visible', timeout=15000)

            # shortcut open, default layout and scope bar
            page.keyboard.press('Control+k')
            page.wait_for_selector('#e55Cmdk:not([hidden])', timeout=4000); page.wait_for_timeout(320)
            eq(page.evaluate('document.activeElement.id'), 'e55CmdInput', 'Ctrl+K focus input')
            ok(page.locator('#e85ScopeBar').is_visible(), 'scope bar visible')
            eq(page.locator('#e85ScopeBar .e85-scope').count(), 4, 'four scope chips')
            st0 = pstate(page); eq(st0['scope'], 'all', 'default scope all'); eq(st0['query'], '', 'default query empty'); eq(st0['recents'], 0, 'fresh recents 0')
            ok(st0['groups'].get('files', 0) >= 3 and st0['groups'].get('actions', 0) >= 10, f'default groups {st0["groups"]}')
            ok(page.locator('#e55CmdList').inner_text().find('最近在册') >= 0, 'default keeps 最近在册')

            # aggregate query
            page.locator('#e55CmdInput').fill('星港')
            wait_async(page, '星港', 'groups.shares >= 1 && groups.comments >= 1 && groups.approvals >= 1 && groups.notifications >= 1 && groups.trash >= 1')
            s1 = pstate(page)
            ok(s1['groups'].get('files', 0) >= 2, f'local files matched {s1["groups"]}')
            for g in ('shares', 'comments', 'approvals', 'notifications', 'trash'):
                ok(s1['groups'].get(g, 0) >= 1, f'missing async group {g}: {s1["groups"]}')
            ok(page.locator('#e55CmdList mark.e85-hl').count() > 0, 'highlight marks present')
            txt = page.locator('#e55CmdList').inner_text()
            for word in ('分享', '留言', '审批', '通知', '回收站', '星港访客', '星港发布审批', '星港废稿.md', '星港蓝图.txt'):
                ok(word in txt, f'result text missing {word}')
            eq(page.locator('#e55CmdList .e55-cmd-row[data-e85-kind="share"]').count() >= 1, True, 'share rows')
            eq(page.locator('#e55CmdList .e55-cmd-row[data-e85-kind="comment"]').count() >= 1, True, 'comment rows')
            eq(page.locator('#e55CmdList .e55-cmd-row[data-e85-kind="approval"]').count() >= 1, True, 'approval rows')
            eq(page.locator('#e55CmdList .e55-cmd-row[data-e85-kind="notification"]').count() >= 1, True, 'notification rows')
            eq(page.locator('#e55CmdList .e55-cmd-row[data-e85-kind="trash"]').count() >= 1, True, 'trash rows')
            page.wait_for_timeout(300); page.screenshot(path=str(SHOTS / 'desktop-palette2-all.png'))

            # scope filters
            page.locator('#e85ScopeBar [data-e85-scope="files"]').click(); page.wait_for_timeout(120)
            sf = pstate(page); eq(sf['scope'], 'files', 'files scope'); ok(all(k in ('file', 'search') for k in sf['kinds']), f'files kinds {sf["kinds"]}')
            ok('shares' not in sf['groups'] and 'comments' not in sf['groups'] and 'actions' not in sf['groups'], f'files scope groups {sf["groups"]}')
            page.locator('#e85ScopeBar [data-e85-scope="workspace"]').click(); page.wait_for_timeout(220)
            sw = pstate(page); eq(sw['scope'], 'workspace', 'workspace scope')
            ok(all(k in ('share', 'comment', 'approval', 'notification', 'trash') for k in sw['kinds']), f'workspace kinds {sw["kinds"]}')
            ok(sw['groups'].get('files', 0) == 0 and sw['groups'].get('actions', 0) == 0 and sw['groups'].get('search', 0) == 0, f'workspace excludes files/actions/search {sw["groups"]}')
            page.screenshot(path=str(SHOTS / 'desktop-palette2-workspace.png'))
            page.locator('#e85ScopeBar [data-e85-scope="actions"]').click(); page.wait_for_timeout(120)
            sa = pstate(page); eq(sa['scope'], 'actions', 'actions scope'); eq(sa['total'], 0, 'no action matches 星港'); ok('没有匹配的指令' in page.locator('#e55CmdList').inner_text(), 'empty actions hint')
            page.locator('#e55CmdInput').fill(''); page.wait_for_timeout(220)
            sa2 = pstate(page); ok(sa2['groups'].get('actions', 0) >= 10 and all(k == 'action' for k in sa2['kinds']), f'empty query actions only {sa2["groups"]} {sa2["kinds"][:3]}')
            act_labels = page.locator('.e55-cmd-row .e55-cmd-label').all_inner_texts()
            for want in ('打开分享管理中心', '打开访客留言中心', '打开审批中心', '打开回收站中心', '打开通知中心'):
                ok(want in act_labels, f'missing new action {want}')
            page.locator('#e85ScopeBar [data-e85-scope="all"]').click(); page.wait_for_timeout(120)

            # content-only hit + open file detail
            page.locator('#e55CmdInput').fill('星港量子'); wait_async(page, '星港量子', 'groups.filesRemote >= 1')
            sc = pstate(page); ok(sc['groups'].get('filesRemote', 0) >= 1, f'content group {sc["groups"]}'); eq(sc['groups'].get('files', 0), 0, 'content-only no local file group')
            row_txt = page.locator('#e55CmdList .e55-cmd-row[data-e85-kind="file"]').first.inner_text()
            ok('星港量子' in row_txt and '星港量子交付节点' in row_txt.replace('\n', ' '), f'content snippet row {row_txt[:120]}')
            ok(page.locator('#e55CmdList mark.e85-hl').count() > 0, 'content mark present')
            page.wait_for_timeout(250); page.screenshot(path=str(SHOTS / 'desktop-palette2-content.png'))
            page.locator('#e55CmdList .e55-cmd-row[data-e85-kind="file"]').first.click()
            page.wait_for_function("() => document.getElementById('e55Cmdk').hidden === true", timeout=4000)
            page.wait_for_selector('#content.with-drawer', timeout=5000); page.wait_for_timeout(320)
            eq(page.locator('#drawerName').inner_text(), 'E85 星港路线图.md', 'content hit opens detail')
            page.keyboard.press('Escape'); page.wait_for_timeout(260)
            if page.locator('#content.with-drawer').count(): page.keyboard.press('Escape'); page.wait_for_timeout(240)

            # workspace deep links
            def reopen_search():
                open_palette_js(page)
                page.locator('#e55CmdInput').fill('星港'); wait_async(page, '星港', 'groups.shares >= 1 && groups.comments >= 1 && groups.approvals >= 1 && groups.notifications >= 1 && groups.trash >= 1')
            reopen_search()
            page.locator('#e55CmdList .e55-cmd-row[data-e85-kind="share"]').first.click()
            page.wait_for_function("() => document.getElementById('e55Cmdk').hidden === true", timeout=4000)
            page.wait_for_function("() => window.__E80.state().hub.open === true && window.__E80.state().hub.tab === 'shares'", timeout=8000)
            page.wait_for_selector('#e80Hub:not([hidden])', timeout=4000)
            page.evaluate("() => window.__E80.close()"); page.wait_for_timeout(260)

            reopen_search()
            page.locator('#e55CmdList .e55-cmd-row[data-e85-kind="comment"]').first.click()
            page.wait_for_function("() => document.getElementById('e55Cmdk').hidden === true", timeout=4000)
            page.wait_for_function("() => window.__E80.state().hub.open === true && window.__E80.state().hub.tab === 'comments'", timeout=8000)
            page.evaluate("() => window.__E80.close()"); page.wait_for_timeout(260)

            reopen_search()
            page.locator('#e55CmdList .e55-cmd-row[data-e85-kind="approval"]').first.click()
            page.wait_for_function("() => document.getElementById('e55Cmdk').hidden === true", timeout=4000)
            page.wait_for_function("() => window.__E81.state().open === true", timeout=8000)
            page.wait_for_selector('#e81Approvals:not([hidden])', timeout=4000); page.wait_for_timeout(450)
            ok('星港发布审批' in page.locator('#e81Approvals').inner_text(), 'approval modal shows seed')
            page.evaluate("() => window.__E81.close()"); page.wait_for_timeout(260)

            reopen_search()
            page.locator('#e55CmdList .e55-cmd-row[data-e85-kind="notification"]').first.click()
            page.wait_for_function("() => document.getElementById('e55Cmdk').hidden === true", timeout=4000)
            page.wait_for_function("() => window.__E84.state().open === true", timeout=8000)
            page.wait_for_selector('#e84NotifCenter:not([hidden])', timeout=4000); page.wait_for_timeout(300)
            page.evaluate("() => window.__E84.close()"); page.wait_for_timeout(320)

            reopen_search()
            page.locator('#e55CmdList .e55-cmd-row[data-e85-kind="trash"]').first.click()
            page.wait_for_function("() => document.getElementById('e55Cmdk').hidden === true", timeout=4000)
            page.wait_for_function("() => window.__E82.state().open === true", timeout=8000)
            page.wait_for_selector('#e82Trash:not([hidden])', timeout=4000); page.wait_for_timeout(300)
            page.evaluate("() => window.__E82.close()"); page.wait_for_timeout(260)

            # recents persisted and clearable
            open_palette_js(page); page.wait_for_timeout(220)
            sr = pstate(page); ok(sr['recents'] >= 5 and sr['groups'].get('recent', 0) >= 5, f'recents recorded {sr["recents"]} {sr["groups"]}')
            ok('最近使用' in page.locator('#e55CmdList').inner_text(), 'recent group heading')
            page.wait_for_timeout(220); page.screenshot(path=str(SHOTS / 'desktop-palette2-recent.png'))
            ok(page.locator('#e85ClearRecent').is_visible(), 'clear recent visible')
            page.locator('#e85ClearRecent').click(); page.wait_for_timeout(220)
            sc2 = pstate(page); eq(sc2['recents'], 0, 'recents cleared'); ok(sc2['groups'].get('recent', 0) == 0, 'recent group gone')
            eq(page.evaluate("() => localStorage.getItem('yunshu.e85.recent.v1')"), None, 'recent storage removed')
            ok(page.locator('#e85ClearRecent').is_hidden(), 'clear recent hidden after clear')
            page.keyboard.press('Escape'); page.wait_for_function("() => document.getElementById('e55Cmdk').hidden === true", timeout=4000)
            ctx.close()
        test('E85-B 桌面调阅台 2.0：聚合检索/作用域/高亮/深链/最近使用', desktop_ui)

        def lang_reduced_mobile_public():
            nonlocal browser
            # English
            ectx = browser.new_context(viewport={'width':1440,'height':900}); attach_errors(ectx, errors, external, 'en', srv.base); add_cookie(ectx, srv.base, ui_c)
            ep = ectx.new_page(); ep.goto(srv.base + '/', wait_until='domcontentloaded')
            ep.wait_for_function("() => window.__E85 && window.YunshuI18n && window.YUNSHU_ME", timeout=20000)
            ep.wait_for_function("() => { const n = document.getElementById('e84NotifNav'); return n && n.offsetParent !== null; }", timeout=15000)
            ep.evaluate("() => window.YunshuI18n.setLang('en')"); ep.wait_for_timeout(450)
            open_palette_js(ep)
            chips = ep.locator('#e85ScopeBar .e85-scope .e85-scope-label').all_inner_texts()
            eq(chips, ['All', 'Files', 'Workspace', 'Actions'], 'English scope chips')
            ok(ep.locator('#e55CmdInput').get_attribute('placeholder').startswith('Search files'), 'English placeholder')
            ep.locator('#e55CmdInput').fill('星港'); wait_async(ep, '星港', 'groups.shares >= 1 && groups.comments >= 1 && groups.approvals >= 1 && groups.notifications >= 1 && groups.trash >= 1')
            txt = ep.locator('#e55CmdList').inner_text()
            for word in ('Shares', 'Comments', 'Approvals', 'Notifications', 'Trash'):
                ok(word in txt, f'English group missing {word}')
            ep.wait_for_timeout(260); ep.screenshot(path=str(SHOTS / 'desktop-palette2-en.png'))
            ectx.close()

            # reduced motion
            rctx = browser.new_context(viewport={'width':1440,'height':900}, reduced_motion='reduce'); attach_errors(rctx, errors, external, 'reduced', srv.base); add_cookie(rctx, srv.base, ui_c)
            rp = rctx.new_page(); rp.goto(srv.base + '/', wait_until='domcontentloaded')
            rp.wait_for_function("() => window.__E85 && window.YUNSHU_ME", timeout=20000)
            open_palette_js(rp)
            rp.locator('#e55CmdInput').fill('星港'); rp.wait_for_timeout(50)
            spin = rp.evaluate("() => { const s = document.querySelector('#e85Status .e85-spin'); return s ? getComputedStyle(s).animationName : 'missing'; }")
            eq(spin, 'none', f'reduced spinner animation {spin}')
            wait_async(rp, '星港', 'groups.shares >= 1')
            ranim = rp.evaluate("() => { const r = document.querySelector('.e55-cmd-row'); const p = document.querySelector('.e55-cmd-panel'); return { row:getComputedStyle(r).animationName, panel:getComputedStyle(p).transitionDuration }; }")
            eq(ranim['row'], 'none', f'reduced row anim {ranim}')
            ok(ranim['panel'] in ('0s', '0.001ms', '1e-06s'), f'reduced panel transition {ranim}')
            rctx.close()

            # mobile 390x844
            mctx = browser.new_context(viewport={'width':390,'height':844}, is_mobile=True, has_touch=True, device_scale_factor=2); attach_errors(mctx, errors, external, 'mobile', srv.base); add_cookie(mctx, srv.base, ui_c)
            mp = mctx.new_page(); mp.goto(srv.base + '/', wait_until='domcontentloaded')
            mp.wait_for_function("() => window.__E85 && window.__E80 && window.__E84 && window.YUNSHU_ME", timeout=20000)
            mp.wait_for_selector('#e84NotifNav', state='attached', timeout=15000)
            mp.locator('#menuBtn').click(); mp.wait_for_timeout(420)
            mp.locator('#e55SideCmd').click(); mp.wait_for_timeout(420)
            ok(mp.locator('#e55Cmdk').is_visible(), 'mobile palette visible')
            box = mp.locator('.e55-cmd-panel').bounding_box(); ok(box, 'mobile panel box')
            ok(abs((box['y'] + box['height']) - 844) <= 2, f'mobile panel bottom {box}')
            ok(abs(box['width'] - 390) <= 1 and abs(box['x']) <= 1, f'mobile panel full width {box}')
            sb = mp.evaluate("""() => { const b = document.getElementById('e85ScopeBar'); const r = b.getBoundingClientRect(); return { w:Math.round(r.width), sw:b.scrollWidth, cw:b.clientWidth, h:Math.round(r.height), chips:b.querySelectorAll('.e85-scope').length }; }""")
            ok(sb['w'] <= 390 and sb['sw'] <= sb['cw'] + 1 and sb['h'] >= 28 and sb['chips'] == 4, f'mobile scope bar fit {sb}')
            ov = no_overflow(mp); ok(ov['doc'] <= 1 and ov['body'] <= 1, f'mobile palette overflow {ov}')
            mp.locator('#e55CmdInput').fill('星港'); wait_async(mp, '星港', 'groups.shares >= 1 && groups.comments >= 1 && groups.approvals >= 1 && groups.notifications >= 1 && groups.trash >= 1')
            ov = no_overflow(mp); ok(ov['doc'] <= 1 and ov['body'] <= 1, f'mobile results overflow {ov}')
            mp.wait_for_timeout(280); mp.screenshot(path=str(SHOTS / 'mobile-palette2.png'))
            mp.locator('#e55CmdList .e55-cmd-row[data-e85-kind="share"]').first.click()
            mp.wait_for_function("() => document.getElementById('e55Cmdk').hidden === true", timeout=4000)
            mp.wait_for_function("() => window.__E80.state().hub.open === true", timeout=8000)
            mp.evaluate("() => window.__E80.close()"); mp.wait_for_timeout(200)
            mctx.close()

            # public server boundary
            proc, tmp, psrv = start_public_server()
            try:
                st, ph, _ = japi(psrv, 'GET', '/health'); eq(st, 200, 'public health')
                pf = ph.get('features') or {}
                ok(pf.get('palette2') is True and pf.get('paletteGlobal') is False, f'public palette features {pf.get("palette2")} {pf.get("paletteGlobal")}')
                pctx = browser.new_context(viewport={'width':1440,'height':900}); attach_errors(pctx, errors, external, 'public', psrv.base)
                pp = pctx.new_page(); pp.goto(psrv.base + '/', wait_until='domcontentloaded')
                pp.wait_for_function("() => window.__E85 && window.YUNSHU_BOOT", timeout=20000); pp.wait_for_timeout(700)
                open_palette_js(pp)
                labels = pp.locator('.e55-cmd-row .e55-cmd-label').all_inner_texts()
                ok('上传文件' in labels and '新建文件夹' in labels, f'public base actions missing {labels[:6]}')
                for bad_act in ('打开分享管理中心', '打开审批中心', '打开回收站中心', '打开通知中心'):
                    ok(bad_act not in labels, f'public should hide {bad_act}')
                pp.locator('#e55CmdInput').fill('星港'); pp.wait_for_timeout(420)
                sp = pstate(pp)
                eq(sp['loading'], False, 'public no async loading'); eq(sp['hasAsync'], False, 'public no async data')
                eq(sp['groups'], {'search': 1}, f'public only global search row {sp["groups"]} {sp["labels"]}')
                pp.screenshot(path=str(SHOTS / 'public-palette2.png'))
                pctx.close()
            finally:
                proc.terminate()
                try: proc.wait(timeout=4)
                except Exception: proc.kill()
                shutil.rmtree(tmp, ignore_errors=True)
        test('E85-C 英文/减弱动效/手机 390×844/公共版边界', lang_reduced_mobile_public)

        browser.close(); browser = None
        eq(errors, [], f'console/page errors {errors[:6]}')
        eq(external, [], f'external requests {external[:6]}')
    finally:
        if browser:
            try: browser.close()
            except Exception: pass
        srv.stop()
        try: pw.stop()
        except Exception: pass

    passed = sum(1 for _, okk, _ in results if okk)
    print(f'\nE85 结果：{passed}/{len(results)} 通过')
    if passed != len(results): sys.exit(1)

if __name__ == '__main__':
    main()
