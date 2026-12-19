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
import urllib.parse
SHOTS = ROOT / '.tasks' / 'e80-comments'
SHOTS.mkdir(parents=True, exist_ok=True)

def make_share(srv, cookie, ids, **kw):
    body = {'ids':ids, 'perm':'download', 'allowComments':True}; body.update(kw)
    st, j, _ = japi(srv, 'POST', '/shares', body, cookie=cookie)
    eq(st, 201, f'create share {st} {j}')
    return j

def post_comment(srv, slug, name, text):
    st, j, _ = japi(srv, 'POST', '/s/' + slug + '/comments', {'name':name, 'text':text})
    eq(st, 201, f'post comment {st} {j}')
    return j['comment']

def get_public(srv, slug):
    st, j, _ = japi(srv, 'GET', '/s/' + slug)
    eq(st, 200, f'public share {st} {j}')
    return j

def main():
    from playwright.sync_api import sync_playwright
    srv = Server(prefix='e80cmt', extra_cfg={'quotaGB':0.05}); srv.start()
    errors, external = [], []; browser = None
    try:
        admin = login_cookie(srv, {'user':'admin','token':srv.token})
        member = create_member(srv, admin, 'cmt-member@example.com', 'editor', 'cmt-member-pass-12345')
        fidA = upload_bytes(srv, 'comment-a.txt', b'comment share A' * 50, cookie=admin)
        fidB = upload_bytes(srv, 'comment-b.txt', b'comment share B' * 50, cookie=admin)
        sa = make_share(srv, admin, [fidA], expiryDays=7, allowComments=True, name='发票资料')
        sb = make_share(srv, admin, [fidB], expiryDays=7, allowComments=True, name='汇总资料')
        mfid = upload_bytes(srv, 'member-cmt.txt', b'member own share', cookie=member)
        sm = make_share(srv, member, [mfid], expiryDays=5)
        STATE.update(sa=sa['slug'], sb=sb['slug'], sm=sm['slug'], fidA=fidA)
        c1 = post_comment(srv, sa['slug'], '林小满', '发票抬头怎么填？需要写税号吗？')
        time.sleep(0.02)
        c2 = post_comment(srv, sa['slug'], '周先生', '第二条问题：可以补一张明细吗？')
        time.sleep(0.02)
        c3 = post_comment(srv, sb['slug'], '陈同学', '汇总表里的数据是最新的吗？')
        c4 = post_comment(srv, sm['slug'], '成员访客', '成员自己的留言')
        STATE.update(c1=c1['id'], c2=c2['id'], c3=c3['id'], c4=c4['id'])

        def list_api():
            st, j, _ = japi(srv, 'GET', '/comments', cookie=admin); eq(st, 200, f'comments list {st} {j}')
            eq(j['total'], 3, 'admin total comments'); eq(len(j['items']), 3, 'admin items')
            eq(j['totals'], {'comments':3, 'replied':0, 'pending':3}, f'totals {j["totals"]}')
            eq(len(j['shares']), 2, f'facets {j["shares"]}')
            byslug = {x['slug']:x for x in j['shares']}
            eq(byslug[sa['slug']]['count'], 2, 'facet A count'); eq(byslug[sa['slug']]['replied'], 0, 'facet A replied')
            eq(byslug[sb['slug']]['count'], 1, 'facet B count')
            ok(byslug[sa['slug']]['title'] == '发票资料', f'facet A title {byslug[sa["slug"]]}')
            for it in j['items']:
                for k in ('shareSlug','shareTitle','perm','id','name','text','created','reply','repliedAt'): ok(k in it, f'item missing {k}: {it}')
            # 倒序
            created = [it['created'] for it in j['items']]
            eq(created, sorted(created, reverse=True), f'items sorted desc {created}')
            # 搜索
            st, q, _ = japi(srv, 'GET', '/comments?q=' + urllib.parse.quote('汇总'), cookie=admin); eq(q['total'], 1, 'search text/title'); eq(q['items'][0]['id'], c3['id'], 'search hit c3')
            st, q2, _ = japi(srv, 'GET', '/comments?q=' + urllib.parse.quote('税号'), cookie=admin); eq(q2['total'], 1, 'search c1 text'); eq(q2['items'][0]['id'], c1['id'], 'search hit c1')
            st, q3, _ = japi(srv, 'GET', '/comments?q=' + urllib.parse.quote('周先生'), cookie=admin); eq(q3['total'], 1, 'search guest name')
            # 按分享筛选
            st, f, _ = japi(srv, 'GET', '/comments?share=' + sa['slug'], cookie=admin); eq(f['total'], 2, 'filter share A'); ok(all(it['shareSlug'] == sa['slug'] for it in f['items']), 'filter all A'); eq(len(f['shares']), 2, 'facets remain full')
            st, f2, _ = japi(srv, 'GET', '/comments?share=nope12345', cookie=admin); eq(f2['total'], 0, 'filter unknown share 0')
            # 成员隔离
            st, m, _ = japi(srv, 'GET', '/comments', cookie=member); eq(st, 200, 'member comments list'); eq(m['total'], 1, 'member sees only own'); eq(m['items'][0]['id'], c4['id'], 'member comment id'); eq(len(m['shares']), 1, 'member facets only own')
            st, _, _ = japi(srv, 'GET', '/comments'); eq(st, 401, 'anonymous comments 401')
            st, mm, _ = japi(srv, 'GET', '/comments?share=' + sa['slug'], cookie=member); eq(mm['total'], 0, 'member cannot filter admin share comments')
        test('E80-B 留言中心聚合：跨分享统计/已回复待回复/搜索/按分享筛选/跨成员隔离', list_api)

        def reply_flow():
            # 超长与非法
            long301 = '回' * 301
            st, j, _ = japi(srv, 'PATCH', '/shares/' + sa['slug'] + '/comments/' + c1['id'], {'reply':long301}, cookie=admin); eq(st, 400, f'301 chars rejected {st}'); eq(j.get('code'), 'REPLY_TOO_LONG', 'code too long')
            # 300 字边界且去控制字符
            ok300 = '回' * 300
            st, j, _ = japi(srv, 'PATCH', '/shares/' + sa['slug'] + '/comments/' + c1['id'], {'reply':ok300}, cookie=admin); eq(st, 200, f'reply 300 ok {st} {j}'); eq(len(j['comment']['reply']), 300, '300 chars stored'); ok(bool(j['comment']['repliedAt']), 'repliedAt set')
            st, j, _ = japi(srv, 'PATCH', '/shares/' + sa['slug'] + '/comments/' + c1['id'], {'reply':'\u0000  税号请填公司统一社会信用代码\u0007  '}, cookie=admin); eq(st, 200, f'reply sanitized {st} {j}'); eq(j['comment']['reply'], '税号请填公司统一社会信用代码', 'control chars trimmed')
            pub = get_public(srv, sa['slug']); cm = next(x for x in pub['comments'] if x['id'] == c1['id']); eq(cm.get('reply'), '税号请填公司统一社会信用代码', 'public share returns reply'); ok(bool(cm.get('repliedAt')), 'public repliedAt')
            # 成员跨属主操作 404
            st, j, _ = japi(srv, 'PATCH', '/shares/' + sa['slug'] + '/comments/' + c1['id'], {'reply':'越权'}, cookie=member); eq(st, 404, 'member cannot reply admin comment')
            st, j, _ = japi(srv, 'DELETE', '/shares/' + sa['slug'] + '/comments/' + c1['id'], cookie=member); eq(st, 404, 'member cannot delete admin comment')
            st, j, _ = japi(srv, 'PATCH', '/shares/' + sa['slug'] + '/comments/cmt_missing', {'reply':'x'}, cookie=admin); eq(st, 404, 'nonexistent comment 404')
            # 列表已回复/待回复
            st, l, _ = japi(srv, 'GET', '/comments', cookie=admin); eq(l['totals']['replied'], 1, 'replied 1'); eq(l['totals']['pending'], 2, 'pending 2'); eq(next(x for x in l['shares'] if x['slug'] == sa['slug'])['replied'], 1, 'facet replied 1')
            st, s, _ = japi(srv, 'GET', '/comments?q=' + urllib.parse.quote('税号'), cookie=admin); eq(s['total'], 1, 'search matches reply text')
            # 清空回复
            st, j, _ = japi(srv, 'PATCH', '/shares/' + sa['slug'] + '/comments/' + c1['id'], {'reply':'   '}, cookie=admin); eq(st, 200, 'clear reply'); ok(not j['comment'].get('reply'), 'reply removed'); ok(not j['comment'].get('repliedAt'), 'repliedAt removed')
            pub = get_public(srv, sa['slug']); cm = next(x for x in pub['comments'] if x['id'] == c1['id']); ok(not cm.get('reply'), 'public reply cleared')
            # 再回复供界面展示
            st, j, _ = japi(srv, 'PATCH', '/shares/' + sa['slug'] + '/comments/' + c1['id'], {'reply':'已补充说明，税号填写统一社会信用代码即可。'}, cookie=admin); eq(st, 200, 're-reply')
            # 删除留言
            st, j, _ = japi(srv, 'DELETE', '/shares/' + sa['slug'] + '/comments/' + c2['id'], cookie=admin); eq(st, 200, f'delete comment {st} {j}'); eq(j['commentCount'], 1, 'commentCount now 1')
            pub = get_public(srv, sa['slug']); ok(all(x['id'] != c2['id'] for x in pub['comments']), 'deleted comment absent public'); eq(pub['commentCount'], 1, 'public commentCount 1')
            st, l2, _ = japi(srv, 'GET', '/comments', cookie=admin); eq(l2['total'], 2, 'list total after delete 2'); eq(l2['totals']['replied'], 1, 'replied 1 after delete'); eq(l2['totals']['pending'], 1, 'pending 1 after delete')
            # 审计（回复内容不落日志）
            p = (srv.data / 'audit.log').read_text(encoding='utf-8'); ok('SHARE_COMMENT_REPLY' in p and 'SHARE_COMMENT_DELETE' in p, 'comment audit methods present'); ok('统一社会信用代码' not in p, 'reply text not logged in audit')
            ok('"comment_reply"' in p or 'comment_reply' in (srv.data / 'db.json').read_text(encoding='utf-8'), 'comment_reply activity recorded')
        test('E80-B 回复生命周期：300 字边界/控制字符清理/跨属主 404/清空/删除/公开页同步/审计不泄正文', reply_flow)

        def ui_flow():
            nonlocal browser
            # 清空既有管理员留言，重新准备：A 有已回复留言1 + 待回复留言2；B 有待回复留言3
            st, old, _ = japi(srv, 'GET', '/comments', cookie=admin); eq(st, 200, 'pre-clean comments')
            for it in old['items']:
                st, _, _ = japi(srv, 'DELETE', '/shares/' + it['shareSlug'] + '/comments/' + it['id'], cookie=admin); ok(st in (200, 404), f'clean comment {st}')
            st, j, _ = japi(srv, 'POST', '/s/' + sa['slug'] + '/comments', {'name':'林小满','text':'发票抬头怎么填？需要写税号吗？'}); eq(st, 201, 'ui comment A1')
            time.sleep(0.02)
            st, j, _ = japi(srv, 'POST', '/s/' + sa['slug'] + '/comments', {'name':'周先生','text':'第二条待回复：可以补一张明细吗？'}); eq(st, 201, 'ui comment A2'); cid_a2 = j['id'] if isinstance(j, dict) and j.get('id') else (j.get('comment') or {}).get('id')
            time.sleep(0.02)
            st, j, _ = japi(srv, 'POST', '/s/' + sb['slug'] + '/comments', {'name':'陈同学','text':'汇总表里的数据是最新的吗？'}); eq(st, 201, 'ui comment B'); cid_b = (j.get('comment') or j).get('id')
            # 给 A1 回复
            st, cur, _ = japi(srv, 'GET', '/comments?share=' + sa['slug'], cookie=admin)
            a1 = next(x for x in cur['items'] if '发票抬头' in x['text']); a2 = next(x for x in cur['items'] if '第二条待回复' in x['text']); cid_a2 = a2['id']
            st, _, _ = japi(srv, 'PATCH', '/shares/' + sa['slug'] + '/comments/' + a1['id'], {'reply':'税号填写统一社会信用代码即可。'}, cookie=admin); eq(st, 200, 'seed reply')
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox','--disable-dev-shm-usage'])
                ctx = browser.new_context(viewport={'width':1440,'height':900}); attach_errors(ctx, errors, external, 'cmt-desktop', srv.base); add_cookie(ctx, srv.base, admin)
                p = ctx.new_page(); p.on('dialog', lambda d: d.accept())
                p.goto(srv.base + '/', wait_until='domcontentloaded'); p.wait_for_function("() => window.__E80 && window.YUNSHU_ME && document.getElementById('e80HubNav')", timeout=25000)
                p.click('#e80HubNav'); p.wait_for_selector('#e80Hub:not([hidden])')
                p.click('#e80HubTabComments'); p.wait_for_selector('.e80-cmt', timeout=10000); p.wait_for_timeout(250)
                ok(p.locator('.e80-cmt').count() == 3, f'ui lists 3 comments, got {p.locator(".e80-cmt").count()}')
                cs = p.locator('#e80CmtSummary').inner_text(); ok('3' in cs and '已回复 1' in cs and '待回复 2' in cs, f'comment summary: {cs}')
                ok('税号填写统一社会信用代码即可' in p.locator('.e80-cmt-reply').first.inner_text(), 'existing reply rendered')
                # 搜索
                p.fill('#e80CmtQ', '林小满'); p.wait_for_function("() => document.querySelectorAll('#e80CmtList .e80-cmt').length === 1 && document.querySelector('#e80CmtList .e80-cmt').innerText.includes('发票抬头')", timeout=8000)
                p.fill('#e80CmtQ', '不存在关键字xyz'); p.wait_for_selector('#e80CmtList .e80-empty', timeout=8000)
                p.fill('#e80CmtQ', ''); p.wait_for_function("() => document.querySelectorAll('#e80CmtList .e80-cmt').length === 3", timeout=8000)
                # 按分享筛选
                p.select_option('#e80CmtShare', sa['slug']); p.wait_for_function("(slug) => { const cs=[...document.querySelectorAll('#e80CmtList .e80-cmt')]; return cs.length === 2 && cs.every(c => c.dataset.e80Slug === slug); }", arg=sa['slug'], timeout=8000)
                p.select_option('#e80CmtShare', ''); p.wait_for_function("() => document.querySelectorAll('#e80CmtList .e80-cmt').length === 3", timeout=8000)
                # 回复待回复留言
                card = p.locator('.e80-cmt', has_text='第二条待回复').first
                card.locator('.e80-reply-input').fill('可以，稍后补一份明细表。')
                card.locator('[data-e80-act="reply"]').click()
                p.wait_for_function("() => { const c=[...document.querySelectorAll('#e80CmtList .e80-cmt')].find(x => x.innerText.includes('第二条待回复')); return c && c.querySelector('.e80-cmt-reply') && c.innerText.includes('稍后补一份明细表'); }", timeout=8000)
                # 公开页确认
                pf = ctx.new_page(); pf.goto(srv.base + '/?share=' + sa['slug'], wait_until='domcontentloaded')
                pf.wait_for_selector('.e12-comment-reply', timeout=15000)
                ptext = pf.locator('#e12CommentList').inner_text(); ok('稍后补一份明细表' in ptext and '税号填写统一社会信用代码即可' in ptext, f'public page shows replies: {ptext}')
                pf.close()
                p.wait_for_timeout(250); p.screenshot(path=str(SHOTS / 'desktop-comments.png'))
                # 清空回复
                card = p.locator('.e80-cmt', has_text='第二条待回复').first
                card.locator('[data-e80-act="reply-clear"]').click()
                p.wait_for_function("() => { const c=[...document.querySelectorAll('#e80CmtList .e80-cmt')].find(x => x.innerText.includes('第二条待回复')); return c && !c.querySelector('.e80-cmt-reply'); }", timeout=8000)
                # 删除 B 分享的留言
                bcard = p.locator('.e80-cmt', has_text='汇总表里的数据').first
                bcard.locator('[data-e80-act="delete-comment"]').click()
                p.wait_for_function("() => document.querySelectorAll('#e80CmtList .e80-cmt').length === 2 && !document.querySelector('#e80CmtList').innerText.includes('汇总表里的数据')", timeout=8000)
                st, pubb, _ = japi(srv, 'GET', '/s/' + sb['slug']); ok(all('汇总表里的数据' not in x['text'] for x in pubb['comments']), 'deleted B comment gone public')
                # 英文
                p.evaluate("() => { document.documentElement.setAttribute('data-ys-lang','en'); document.documentElement.dataset.ysLang='en'; window.dispatchEvent(new CustomEvent('ys:langchange')); }")
                p.wait_for_timeout(350)
                ok('Comments' in p.locator('#e80HubTabComments').inner_text(), 'en comments tab'); ok('Reply' in p.locator('#e80CmtList').inner_text() or 'reply' in p.locator('#e80CmtList').inner_text(), 'en reply labels')
                p.screenshot(path=str(SHOTS / 'desktop-comments-en.png'))
                p.evaluate("() => { document.documentElement.setAttribute('data-ys-lang','zh'); document.documentElement.dataset.ysLang='zh'; window.dispatchEvent(new CustomEvent('ys:langchange')); }")
                p.wait_for_timeout(200); ctx.close()
                # 手机
                mctx = browser.new_context(viewport={'width':390,'height':844}, is_mobile=True, has_touch=True); attach_errors(mctx, errors, external, 'cmt-mobile', srv.base); add_cookie(mctx, srv.base, admin)
                mp = mctx.new_page(); mp.on('dialog', lambda d: d.accept()); mp.goto(srv.base + '/', wait_until='domcontentloaded')
                mp.wait_for_function("() => window.__E80 && window.YUNSHU_ME", timeout=20000)
                mp.evaluate("() => window.__E80.open({tab:'comments'})"); mp.wait_for_selector('#e80Hub:not([hidden])'); mp.wait_for_selector('.e80-cmt', timeout=10000); mp.wait_for_timeout(250)
                sw = mp.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: innerWidth, modal: document.querySelector('#e80Hub .e80-modal').getBoundingClientRect().toJSON(), cmt: document.querySelector('.e80-cmt').getBoundingClientRect().toJSON(), body: document.querySelector('#e80HubBody').scrollWidth, bodyW: document.querySelector('#e80HubBody').clientWidth})")
                ok(sw['sw'] <= sw['iw'] + 1, f'mobile comments no overflow {sw}'); ok(sw['modal']['width'] <= 391 and sw['cmt']['right'] <= 391 and sw['body'] <= sw['bodyW'] + 1, f'mobile comment fits {sw}')
                mp.screenshot(path=str(SHOTS / 'mobile-comments.png')); mctx.close(); browser.close(); browser = None
        test('E80-B 界面：留言标签汇总/搜索空态/按分享筛选/回复公开页展示/清空/删除/英文/手机 390×844', ui_flow)
        ok(not errors, f'page errors: {errors[:4]}'); ok(not external, f'external requests: {external[:4]}')
    finally:
        if browser:
            try: browser.close()
            except Exception: pass
        srv.stop()
    finish(results)

if __name__ == '__main__':
    main()