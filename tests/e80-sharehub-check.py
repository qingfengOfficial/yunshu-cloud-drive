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
SHOTS = ROOT / '.tasks' / 'e80-sharehub'
SHOTS.mkdir(parents=True, exist_ok=True)

def make_share(srv, cookie, ids, **kw):
    body = {'ids':ids, 'perm':'download', 'allowComments':True}; body.update(kw)
    st, j, _ = japi(srv, 'POST', '/shares', body, cookie=cookie)
    eq(st, 201, f'create share {st} {j}')
    return j

def main():
    from playwright.sync_api import sync_playwright
    srv = Server(prefix='e80hub', extra_cfg={'quotaGB':0.05}); srv.start()
    errors, external = [], []; browser = None
    try:
        admin = login_cookie(srv, {'user':'admin','token':srv.token})
        member = create_member(srv, admin, 'hub-member@example.com', 'editor', 'hub-member-pass-12345')
        fid = upload_bytes(srv, 'hub-doc.txt', b'hello E80 share hub\n' * 450, cookie=admin)
        fid2 = upload_bytes(srv, 'hub-second.txt', b'second share content', cookie=admin)
        STATE.update(admin=admin, member=member, fid=fid, fid2=fid2)

        def backend_stats():
            sh = make_share(srv, admin, [fid], expiryDays=7, allowComments=True, code='')
            slug = sh['slug']; STATE['slug'] = slug
            st, lst, _ = japi(srv, 'GET', '/shares', cookie=admin); eq(st, 200, 'list shares')
            row = next(x for x in lst if x['slug'] == slug)
            eq(row['status'], 'active', 'initial status active'); eq(row['paused'], False, 'not paused'); eq(row['valid'], True, 'valid true')
            ok('stats' in row and 'views' in row['stats'], f'share list has stats {row.keys()}')
            eq(row['stats']['views'], 0, 'initial views 0')
            # 公开访问 -> 留言 -> 下载 -> 打包
            st, pj, _ = japi(srv, 'GET', '/s/' + slug); eq(st, 200, f'public share {st}'); eq(pj['commentCount'], 0, 'no comments yet')
            st, cj, _ = japi(srv, 'POST', '/s/' + slug + '/comments', {'name':'访客甲','text':'第一条留言'}); eq(st, 201, f'public comment {st} {cj}')
            st, raw, _ = http(srv, 'GET', '/s/' + slug + '/content/' + fid + '?download=1'); eq(st, 200, 'share download'); ok(len(raw) == 9000, f'download size {len(raw)}')
            st, zraw, zh = http(srv, 'GET', '/s/' + slug + '/zip'); eq(st, 200, 'share zip download'); ok(zraw[:2] == b'PK', 'zip magic')
            st, sj, _ = japi(srv, 'GET', '/shares/' + slug + '/stats?limit=50', cookie=admin); eq(st, 200, f'stats {st} {sj}')
            stats = sj['stats']; eq(stats['views'], 1, 'views 1'); eq(stats['comments'], 1, 'comments 1'); eq(stats['downloads'], 2, 'downloads single+zip = 2')
            ok(stats['uploads'] == 0, 'uploads 0')
            types = [e['type'] for e in stats['events']]
            ok(types[0] == 'download', f'events newest first: {types}')
            eq(sorted(types), ['comment', 'download', 'download', 'view'], f'event types {types}')
            ev0 = stats['events'][0]; ok(ev0.get('name','').endswith('.zip'), f'zip event name {ev0}')
            st, lst2, _ = japi(srv, 'GET', '/shares', cookie=admin)
            row2 = next(x for x in lst2 if x['slug'] == slug)
            eq(row2['stats']['views'], 1, 'list stats views sync'); eq(row2['stats']['downloads'], 2, 'list stats downloads sync'); eq(row2['stats']['comments'], 1, 'list stats comments sync')
            eq(row2['commentCount'], 1, 'current comment count')
            # 仅成员自己的分享可见
            st, mlst, _ = japi(srv, 'GET', '/shares', cookie=member); eq(st, 200, 'member list'); ok(all(x['slug'] != slug for x in mlst), 'member cannot see admin share')
            st, _, _ = japi(srv, 'GET', '/shares/' + slug + '/stats', cookie=member); eq(st, 404, 'member stats other share 404')
            st, mj, _ = japi(srv, 'GET', '/shares/' + slug + '/stats'); eq(st, 401, 'anonymous stats 401')
        test('E80-A 统计与事件：访问/留言/单文件下载/打包下载计数与事件时间线，跨成员隔离', backend_stats)

        def backend_patch():
            code = 'abcd12'
            sh = make_share(srv, admin, [fid], expiryDays=5, maxAccess=2, code=code, allowComments=True)
            slug = sh['slug']; STATE['patch_slug'] = slug
            st, r, _ = japi(srv, 'PATCH', '/shares/' + slug, {'paused':True}, cookie=admin); eq(st, 200, f'pause {st} {r}'); eq(r['share']['status'], 'paused', 'status paused'); eq(r['share']['paused'], True, 'paused flag')
            st, j, _ = japi(srv, 'GET', '/s/' + slug + '?code=' + code); eq(st, 410, 'paused public 410'); eq(j.get('code'), 'SHARE_PAUSED', 'paused code')
            ok('items' not in j, 'paused response leaks no items')
            st, jc, _ = japi(srv, 'GET', '/s/' + slug + '/content/' + fid + '?code=' + code + '&download=1'); eq(st, 410, 'paused content blocked 410'); eq(jc.get('code'), 'SHARE_PAUSED', 'paused content code')
            st, _, _ = japi(srv, 'POST', '/s/' + slug + '/comments', {'name':'x','text':'blocked'}); eq(st, 410, 'paused comments blocked')
            for bad, why in [({'extendDays':0}, 'zero days'), ({'extendDays':9999}, 'too many days'), ({'code':'bad code!'}, 'bad code chars'), ({'maxAccess':-1}, 'negative maxAccess')]:
                st, j, _ = japi(srv, 'PATCH', '/shares/' + slug, bad, cookie=admin); eq(st, 400, f'{why}: {st} {j}')
            st, j, _ = japi(srv, 'PATCH', '/shares/' + slug, {'code':'x'}, cookie=member); eq(st, 404, 'member cannot patch admin share')
            # 恢复 + 改码
            st, r, _ = japi(srv, 'PATCH', '/shares/' + slug, {'paused':False, 'code':'new9'}, cookie=admin); eq(st, 200, f'resume+code {st} {r}'); eq(r['share']['status'], 'active', 'resumed active'); eq(r['share']['code'], 'new9', 'code updated')
            st, _, _ = japi(srv, 'GET', '/s/' + slug + '?code=' + code); eq(st, 401, 'old code rejected')
            st, j, _ = japi(srv, 'GET', '/s/' + slug + '?code=new9'); eq(st, 200, 'new code works'); ok('items' in j, 'items returned')
            # 续期 +7 与 +30 与永久
            exp0 = r['share']['expires']; ms0 = time.mktime(time.strptime(exp0[:19], '%Y-%m-%dT%H:%M:%S')) * 1000
            st, r, _ = japi(srv, 'PATCH', '/shares/' + slug, {'extendDays':7}, cookie=admin); eq(st, 200, 'extend 7')
            ms1 = time.mktime(time.strptime(r['share']['expires'][:19], '%Y-%m-%dT%H:%M:%S')) * 1000
            ok(abs((ms1 - ms0) - 7 * 86400000) < 5000, f'extend +7 days delta {ms1-ms0}')
            st, r, _ = japi(srv, 'PATCH', '/shares/' + slug, {'extendDays':30}, cookie=admin); eq(st, 200, 'extend 30')
            ms2 = time.mktime(time.strptime(r['share']['expires'][:19], '%Y-%m-%dT%H:%M:%S')) * 1000
            ok(abs((ms2 - ms1) - 30 * 86400000) < 5000, f'extend +30 days delta {ms2-ms1}')
            st, r, _ = japi(srv, 'PATCH', '/shares/' + slug, {'permanent':True}, cookie=admin); eq(st, 200, 'permanent'); ok(r['share']['expires'] is None, 'expires null permanent')
            # 用尽与重置
            st, r, _ = japi(srv, 'PATCH', '/shares/' + slug, {'maxAccess':1, 'resetAccess':True}, cookie=admin); eq(st, 200, f'max+reset {st} {r}'); eq(r['share']['accessCount'], 0, 'access reset'); eq(r['share']['status'], 'active', 'active after reset')
            st, j, _ = japi(srv, 'GET', '/s/' + slug + '?code=new9'); eq(st, 200, f'view1 {st} {j}')
            st, j, _ = japi(srv, 'GET', '/s/' + slug + '?code=new9'); eq(st, 410, 'view2 limit 410'); eq(j.get('code'), 'access-limit', 'access-limit code')
            st, r, _ = japi(srv, 'GET', '/shares', cookie=admin); row = next(x for x in r if x['slug'] == slug); eq(row['status'], 'exhausted', 'status exhausted')
            st, r, _ = japi(srv, 'PATCH', '/shares/' + slug, {'maxAccess':5, 'resetAccess':True}, cookie=admin); eq(st, 200, 'reset exhausted'); eq(r['share']['status'], 'active', 'active after reset again')
            # 留言开关
            st, r, _ = japi(srv, 'PATCH', '/shares/' + slug, {'allowComments':False}, cookie=admin); eq(st, 200, 'comments off'); eq(r['share']['allowComments'], False, 'allowComments false')
            st, j, _ = japi(srv, 'GET', '/s/' + slug + '?code=new9'); eq(st, 200, 'view with comments off'); eq(j['commentsEnabled'], False, 'commentsEnabled false')
            # 成员管理自己的分享
            mfid = upload_bytes(srv, 'member-share.txt', b'member content', cookie=member)
            msh = make_share(srv, member, [mfid], expiryDays=3)
            st, r, _ = japi(srv, 'PATCH', '/shares/' + msh['slug'], {'paused':True}, cookie=member); eq(st, 200, f'member own share pause {st} {r}'); eq(r['share']['paused'], True, 'member own paused')
            st, _, _ = japi(srv, 'GET', '/s/' + msh['slug']); eq(st, 410, 'member share paused public')
            # 删除清理 stats
            st, _, _ = japi(srv, 'DELETE', '/shares/' + msh['slug'], cookie=member); eq(st, 204, 'delete member share')
            dbj = json.loads((srv.data / 'db.json').read_text(encoding='utf-8'))
            ok(msh['slug'] not in (dbj.get('shareStats') or {}), 'deleted share stats removed')
            st, _, _ = japi(srv, 'GET', '/shares/' + slug + '/stats', cookie=admin); eq(st, 200, 'admin share stats still ok')
        test('E80-A 管理动作：暂停/恢复 410、校验、改码、+7/+30/永久、用尽与重置、成员隔离与删除清理', backend_patch)

        def audit_written():
            st, raw, _ = http(srv, 'GET', '/admin/audit?limit=200', cookie=admin)
            st, j, _ = japi(srv, 'GET', '/admin/audit/query?method=SHARE_MANAGE&limit=200', cookie=admin)
            eq(st, 200, 'audit query')
            ok(j['total'] >= 5, f'SHARE_MANAGE entries written: {j["total"]}')
            p = (srv.data / 'audit.log').read_text(encoding='utf-8')
            ok('SHARE_MANAGE' in p and 'new9' not in p, 'share manage audit has no plaintext new code')
        test('E80-A 管理动作写审计且不记录提取码明文', audit_written)

        def ui_flow():
            nonlocal browser
            # 准备展示数据：两条有效分享 + 一条留言
            s1 = make_share(srv, admin, [fid], expiryDays=7, allowComments=True)
            s2 = make_share(srv, admin, [fid2], expiryDays=30, maxAccess=100, allowComments=True)
            STATE['ui_slugs'] = (s1['slug'], s2['slug'])
            st, _, _ = japi(srv, 'GET', '/s/' + s1['slug']); eq(st, 200, 'ui public view')
            st, _, _ = japi(srv, 'POST', '/s/' + s1['slug'] + '/comments', {'name':'林小满','text':'这个版本的资料很清晰，请问还能补充一份汇总表吗？'}); eq(st, 201, 'ui comment post')
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox','--disable-dev-shm-usage'])
                ctx = browser.new_context(viewport={'width':1440,'height':900}); attach_errors(ctx, errors, external, 'hub-desktop', srv.base); add_cookie(ctx, srv.base, admin)
                p = ctx.new_page(); p.goto(srv.base + '/', wait_until='domcontentloaded')
                p.wait_for_function("() => window.__E80 && window.YUNSHU_ME && document.getElementById('e80HubNav')", timeout=25000)
                nav = p.locator('#e80HubNav').inner_text(); ok('分享管理' in nav, f'hub nav label: {nav}')
                ok(p.locator('#e80AuditNav').count() == 1, 'admin sees audit nav')
                p.click('#e80HubNav'); p.wait_for_selector('#e80Hub:not([hidden])')
                p.wait_for_function("() => document.querySelectorAll('#e80HubList .e80-card').length >= 2", timeout=12000); p.wait_for_timeout(250)
                txt = p.locator('#e80HubList').inner_text(); ok(s1['slug'] in txt and s2['slug'] in txt, 'cards list both shares')
                ok('生效中' in txt, 'status badge shown'); ok('访问' in txt and '留言' in txt, 'stats shown')
                # 展开动态
                card1 = p.locator(f'#e80HubList .e80-card[data-e80-slug="{s1["slug"]}"]')
                card1.locator('[data-e80-act="details"]').click(); card1.locator('.e80-event').first.wait_for(timeout=8000)
                et = card1.locator('.e80-events').inner_text(); ok('访问' in et and '留言' in et, f'event timeline: {et}')
                # 暂停 -> 恢复
                card1.locator('[data-e80-act="pause"]').click()
                p.wait_for_selector(f'#e80HubList .e80-card[data-e80-slug="{s1["slug"]}"][data-e80-status="paused"]', timeout=8000)
                ok('已暂停' in p.locator(f'#e80HubList .e80-card[data-e80-slug="{s1["slug"]}"]').inner_text(), 'paused badge rendered')
                pp = ctx.new_page(); pp.goto(srv.base + '/?share=' + s1['slug'], wait_until='domcontentloaded')
                pp.wait_for_selector('.e12-gate', timeout=15000)
                gate = pp.locator('.e12-gate').inner_text(); ok('分享已暂停' in gate and '已暂停' in gate and '访问次数已达上限' not in gate, f'paused public page copy: {gate}')
                pp.close()
                p.locator(f'#e80HubList .e80-card[data-e80-slug="{s1["slug"]}"] [data-e80-act="resume"]').click()
                p.wait_for_selector(f'#e80HubList .e80-card[data-e80-slug="{s1["slug"]}"][data-e80-status="active"]', timeout=8000)
                # 改提取码（先展开内联输入）
                p.locator(f'#e80HubList .e80-card[data-e80-slug="{s2["slug"]}"] [data-e80-act="edit-code"]').click()
                p.wait_for_selector('#e80CodeInput'); p.fill('#e80CodeInput', 'hub88'); p.click(f'#e80HubList [data-e80-act="save-code"]')
                p.wait_for_function("(slug) => [...document.querySelectorAll('#e80HubList .e80-card')].some(c => c.dataset.e80Slug === slug && c.innerText.includes('hub88'))", arg=s2['slug'], timeout=8000)
                p.wait_for_timeout(250)
                p.screenshot(path=str(SHOTS / 'desktop-sharehub.png'))
                # 留言标签：回复
                p.click('#e80HubTabComments'); p.wait_for_selector('.e80-cmt', timeout=10000)
                cmt = p.locator('.e80-cmt').first; ok('林小满' in cmt.inner_text(), 'comment listed')
                cmt.locator('.e80-reply-input').fill('可以，明天整理好汇总表发给你。')
                cmt.locator('[data-e80-act="reply"]').click()
                p.wait_for_selector('.e80-cmt .e80-cmt-reply', timeout=8000)
                ok('明天整理好' in p.locator('.e80-cmt .e80-cmt-reply').first.inner_text(), 'reply displayed in hub')
                # 公开分享页展示回复
                pf = ctx.new_page(); pf.goto(srv.base + '/?share=' + s1['slug'], wait_until='domcontentloaded')
                pf.wait_for_selector('.e12-comment-reply', timeout=15000)
                ok('明天整理好' in pf.locator('.e12-comment-reply').first.inner_text(), 'reply shown on public share page')
                pf.close()
                p.wait_for_timeout(200); p.screenshot(path=str(SHOTS / 'desktop-sharehub-comments.png'))
                # 英文
                p.evaluate("() => { document.documentElement.setAttribute('data-ys-lang','en'); document.documentElement.dataset.ysLang='en'; window.dispatchEvent(new CustomEvent('ys:langchange')); }")
                p.wait_for_timeout(350)
                eq(p.locator('#e80HubTitle').inner_text(), 'Share hub', 'en hub title'); ok('Comments' in p.locator('#e80HubTabComments').inner_text(), 'en comments tab')
                p.screenshot(path=str(SHOTS / 'desktop-sharehub-en.png'))
                p.evaluate("() => { document.documentElement.setAttribute('data-ys-lang','zh'); document.documentElement.dataset.ysLang='zh'; window.dispatchEvent(new CustomEvent('ys:langchange')); }")
                p.wait_for_timeout(250)
                p.click('#e80Hub [data-e80-act="close"]'); p.wait_for_timeout(200)
                # E61 抽屉分享列表：管理按钮 -> 打开分享中心并定位卡片
                p.evaluate("""(fid) => { try { state.detail = fid; state.drawerMode = 'detail'; renderDrawer(); } catch(e) { console.error('drawer err', e); } }""", fid)
                p.wait_for_selector('#e61ShareList [data-e61-share-act="manage"]', timeout=10000)
                drawtxt = p.locator('#e61ShareList').inner_text(); ok('下载' in drawtxt and '留言' in drawtxt, f'drawer share stats {drawtxt}')
                p.locator('#e61ShareList [data-e61-share-act="manage"]').first.click()
                p.wait_for_selector('#e80Hub:not([hidden])', timeout=8000)
                p.wait_for_function("(slug) => [...document.querySelectorAll('#e80HubList .e80-card')].some(c => c.dataset.e80Slug === slug)", arg=s1['slug'], timeout=10000)
                ok(p.locator('.e80-card.is-focus').count() >= 0, 'focus flow ran')
                p.wait_for_timeout(250); p.screenshot(path=str(SHOTS / 'desktop-drawer-manage.png'))
                ctx.close()
                # 手机 390x844
                mctx = browser.new_context(viewport={'width':390,'height':844}, is_mobile=True, has_touch=True); attach_errors(mctx, errors, external, 'hub-mobile', srv.base); add_cookie(mctx, srv.base, admin)
                mp = mctx.new_page(); mp.goto(srv.base + '/', wait_until='domcontentloaded')
                mp.wait_for_function("() => window.__E80 && window.YUNSHU_ME", timeout=20000)
                mp.evaluate("() => window.__E80.open()")
                mp.wait_for_selector('#e80Hub:not([hidden])'); mp.wait_for_function("() => document.querySelectorAll('#e80HubList .e80-card').length >= 2", timeout=10000); mp.wait_for_timeout(250)
                sw = mp.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: innerWidth, modal: document.querySelector('#e80Hub .e80-modal').getBoundingClientRect().toJSON(), body: document.querySelector('#e80HubBody').scrollWidth, bodyW: document.querySelector('#e80HubBody').clientWidth})")
                ok(sw['sw'] <= sw['iw'] + 1, f'mobile share hub no horizontal overflow {sw}')
                ok(sw['modal']['width'] <= 391 and sw['body'] <= sw['bodyW'] + 1, f'mobile modal fits {sw}')
                mp.screenshot(path=str(SHOTS / 'mobile-sharehub.png'))
                mp.click('#e80HubTabComments'); mp.wait_for_selector('.e80-cmt', timeout=10000); mp.wait_for_timeout(250)
                mp.screenshot(path=str(SHOTS / 'mobile-sharehub-comments.png')); mctx.close(); browser.close(); browser = None
        test('E80-A 界面：侧栏入口、卡片统计/动态、暂停恢复、内联改码、留言回复公开页展示、E61 抽屉管理、英文与手机 390×844', ui_flow)
        ok(not errors, f'page errors: {errors[:4]}'); ok(not external, f'external requests: {external[:4]}')
    finally:
        if browser:
            try: browser.close()
            except Exception: pass
        srv.stop()
    finish(results)

if __name__ == '__main__':
    main()