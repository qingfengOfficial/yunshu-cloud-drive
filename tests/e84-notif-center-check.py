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

SHOTS = ROOT / '.tasks' / 'e84-notification-center'
SHOTS.mkdir(parents=True, exist_ok=True)


def start_public_server():
    tmp = ROOT / ('.tmp-e84pub-' + str(os.getpid())); data = tmp / 'data'; tmp.mkdir(parents=True, exist_ok=True)
    port = free_port(); base = f'http://127.0.0.1:{port}'
    cfg = {'port':port, 'host':'127.0.0.1', 'accessMode':'public', 'dataDir':str(data), 'token':'e84-pub-token', 'serveStatic':False, 'injectToken':False}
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


def put_share_edit(srv, slug, doc_id, code, content):
    st, data, _ = http(srv, 'PUT', f'/s/{slug}/content/{doc_id}?code={code}', raw=content.encode('utf-8'), headers={'Content-Type':'text/plain'})
    ok(st == 200, f'share edit {st} {data[:120]}')
    return data


def drop_upload(srv, slug, name, content=b'drop body'):
    st, j, _ = japi(srv, 'POST', f'/s/{slug}/upload?name={urllib.parse.quote(name)}', raw=content, headers={'Content-Type':'application/octet-stream'}, tok=False)
    ok(st == 201, f'drop upload {name} {st} {j}')
    return j


def create_approval(srv, cookie, title, item_id, reviewer_id):
    st, j, _ = japi(srv, 'POST', '/approvals', {'title':title, 'note':'E84 通知测试', 'itemIds':[item_id], 'reviewers':[reviewer_id]}, cookie=cookie)
    ok(st == 201, f'create approval {title} {st} {j}')
    return j['approval']['id']


def notif_get(srv, cookie, qs=''):
    st, j, _ = japi(srv, 'GET', '/notifications' + qs, cookie=cookie)
    eq(st, 200, f'GET /notifications{qs} {st} {j}')
    return j


def notif_all(srv, cookie, qs='limit=100'):
    return notif_get(srv, cookie, ('?' if not qs.startswith('?') else '') + qs)


def main():
    from playwright.sync_api import sync_playwright
    srv = Server(prefix='e84', extra_cfg={'quotaGB':0.1}); srv.start()
    errors, external = [], []; browser = None
    try:
        admin = login_cookie(srv, {'user':'admin','token':srv.token})
        api_c = create_member(srv, admin, 'e84-api@example.com', 'editor', 'e84-api-pass-12345')
        other_c = create_member(srv, admin, 'e84-other@example.com', 'editor', 'e84-other-pass-12345')
        viewer_c = create_member(srv, admin, 'e84-viewer@example.com', 'viewer', 'e84-viewer-pass-12345')
        ui_c = create_member(srv, admin, 'e84-ui@example.com', 'editor', 'e84-ui-pass-12345')
        deep_c = create_member(srv, admin, 'e84-deep@example.com', 'editor', 'e84-deep-pass-12345')
        mobile_c = create_member(srv, admin, 'e84-mobile@example.com', 'editor', 'e84-mobile-pass-12345')
        st, ul, _ = japi(srv, 'GET', '/admin/users', cookie=admin); eq(st, 200, f'admin users {st} {ul}')
        id_by_email = {(u.get('email') or u.get('username')): u.get('id') for u in ul.get('users', [])}
        api_id = id_by_email.get('e84-api@example.com'); other_id = id_by_email.get('e84-other@example.com')
        viewer_id = id_by_email.get('e84-viewer@example.com'); ui_id = id_by_email.get('e84-ui@example.com')
        deep_id = id_by_email.get('e84-deep@example.com'); mobile_id = id_by_email.get('e84-mobile@example.com')
        ok(all([api_id, other_id, viewer_id, ui_id, deep_id, mobile_id]), f'member ids {id_by_email}')

        # ── 1 静态 + API 查询筛选 ──
        def static_and_seed_api():
            html = (ROOT / 'index.html').read_text(encoding='utf-8')
            ok('id="e84-notif-style"' in html and 'id="e84-notif-script"' in html, 'E84 blocks present')
            ok(html.index('id="e84-notif-style"') < html.index('<script id="ys-i18n-engine">'), 'E84 before i18n engine')
            m = re.search(r'<style id="e84-notif-style">([\s\S]*?)</style>\s*<script id="e84-notif-script">([\s\S]*?)</script>', html)
            ok(m is not None, 'E84 block extractable')
            for blob in m.groups():
                ok('http://' not in blob and 'https://' not in blob and 'src=' not in blob and '@import' not in blob, 'E84 no external refs')
            js = r'''
const fs=require('fs'); const s=fs.readFileSync(process.argv[1],'utf8');
const re=/<script\b([^>]*)>([\s\S]*?)<\/script>/gi; let m,c=0,bad=[];
while((m=re.exec(s))){ if(/\bsrc\s*=/.test(m[1])) continue; c++; try{ new Function(m[2]); }catch(e){ bad.push([c,e.message]); } }
console.log(JSON.stringify({c,bad}));
'''
            cp = subprocess.run(['node', '-e', js, str(ROOT / 'index.html')], capture_output=True, text=True, check=True)
            info = json.loads(cp.stdout.strip()); eq(info['bad'], [], f'inline compile bad {info}')
            ok(info['c'] >= 51, f'inline scripts count {info["c"]}')
            subprocess.run(['node', '--check', 'server.js'], cwd=str(ROOT), check=True, capture_output=True, text=True)

            st, h, _ = japi(srv, 'GET', '/health'); eq(st, 200, 'health')
            feat = h.get('features') or {}
            ok(feat.get('notifCenter') is True and feat.get('notifManage') is True, f'health notif features {feat}')

            doc = upload_bytes(srv, 'E84-ALPHA.md', b'# E84 alpha\n\nbody\n', cookie=api_c, mime='text/markdown')
            slug = create_share(srv, api_c, [doc], perm='edit', code='2468')
            for i in range(1, 16):
                post_comment(srv, slug, '2468', f'访客-{i:02d}', f'留言正文 {i}')
            put_share_edit(srv, slug, doc, '2468', '# E84 alpha\n\n访客编辑 1\n')
            put_share_edit(srv, slug, doc, '2468', '# E84 alpha\n\n访客编辑 2\n')
            drop_folder = create_file(srv, 'E84 投递箱', kind='folder', cookie=api_c)
            drop_slug = create_share(srv, api_c, [drop_folder], perm='drop')
            drop_upload(srv, drop_slug, '投递回传.txt', b'drop e84 body')
            admin_file = upload_bytes(srv, 'E84-admin-source.txt', b'admin source', cookie=admin)
            aid = create_approval(srv, admin, 'E84 审批-API', admin_file, api_id)
            nt = notif_all(srv, api_c)
            eq(nt['total'], 19, f'seed total 19 {nt.get("counts")}')
            eq(nt['items'][0]['type'], 'approval', 'newest is approval')
            eq(nt['items'][0].get('approvalId'), aid, 'approval id matches')
            eq(nt['unread'], 19, 'all unread'); eq(nt['counts']['total'], 19, 'counts total')
            eq(nt['counts']['unread'], 19, 'counts unread'); eq(nt['counts']['read'], 0, 'counts read')
            bt = nt['counts']['byType']
            eq(bt.get('comment'), 15, 'byType comment'); eq(bt.get('share_edit'), 2, 'byType share_edit')
            eq(bt.get('drop'), 1, 'byType drop'); eq(bt.get('approval'), 1, 'byType approval')
            eq(bt.get('share_access'), 0, 'byType share_access'); eq(bt.get('remote'), 0, 'byType remote'); eq(bt.get('share'), 0, 'byType share')
            ok(nt['offset'] == 0 and nt['limit'] == 100 and nt['hasMore'] is False and nt['allTotal'] == 19, f'legacy+page fields {nt.get("offset")} {nt.get("limit")} {nt.get("hasMore")} {nt.get("allTotal")}')
            # legacy call compatibility
            legacy = notif_get(srv, api_c, '?limit=30')
            eq(legacy['total'], 19, 'legacy total'); eq(legacy['unread'], 19, 'legacy unread'); eq(len(legacy['items']), 19, 'legacy items 19')
            ok(all(k in legacy['items'][0] for k in ('id','at','type','read','actor','name')), 'legacy item fields')
            # status / type / q
            eq(notif_get(srv, api_c, '?status=unread')['total'], 19, 'status unread 19')
            eq(notif_get(srv, api_c, '?status=read')['total'], 0, 'status read 0')
            eq(notif_get(srv, api_c, '?type=comment')['total'], 15, 'type comment 15')
            eq(notif_get(srv, api_c, '?type=share_edit')['total'], 2, 'type share_edit 2')
            eq(notif_get(srv, api_c, '?type=drop')['total'], 1, 'type drop 1')
            ja = notif_get(srv, api_c, '?type=approval'); eq(ja['total'], 1, 'type approval 1'); eq(ja['items'][0].get('approvalId'), aid, 'approval filter id')
            eq(notif_get(srv, api_c, '?type=share_access')['total'], 0, 'type share_access 0')
            eq(notif_get(srv, api_c, '?type=remote')['total'], 0, 'type remote 0')
            jq = notif_get(srv, api_c, '?q=' + urllib.parse.quote('访客-07'))
            eq(jq['total'], 1, 'q actor exact 1'); eq(jq['items'][0]['actor'], '访客-07', 'q actor item')
            jq2 = notif_get(srv, api_c, '?q=' + urllib.parse.quote('e84-alpha'))
            eq(jq2['total'], 17, f'q doc lowercase 17 got {jq2["total"]}')
            ok({x['type'] for x in jq2['items']} <= {'comment','share_edit'}, 'q doc types')
            jq3 = notif_get(srv, api_c, '?q=zzz-no-such-e84')
            eq(jq3['total'], 0, 'q no match total 0'); eq(jq3['items'], [], 'q no match items'); eq(jq3['hasMore'], False, 'q no match hasMore')
            eq(jq3['counts']['total'], 19, 'q keeps global counts total'); eq(jq3['unread'], 19, 'q keeps global unread')
            jcomb = notif_get(srv, api_c, '?status=unread&type=comment&q=' + urllib.parse.quote('访客-07'))
            eq(jcomb['total'], 1, 'combined filter 1')
            eq(notif_get(srv, api_c, '?status=unread&type=approval')['total'], 1, 'combined unread approval 1')
            # pagination
            seen = []; pages = []
            for off in (0, 7, 14, 21):
                p = notif_get(srv, api_c, f'?limit=7&offset={off}'); pages.append(p); seen += [x['id'] for x in p['items']]
            eq([len(p['items']) for p in pages], [7, 7, 5, 0], 'page sizes 7/7/5/0')
            eq([p['hasMore'] for p in pages], [True, True, False, False], 'hasMore flags')
            eq(len(seen), 19, 'paged unique 19'); eq(len(set(seen)), 19, 'paged distinct ids')
            eq([p['offset'] for p in pages], [0, 7, 14, 21], 'page offsets'); ok(all(p['limit'] == 7 for p in pages), 'page limit')
            ats = [x['at'] for x in pages[0]['items'] + pages[1]['items'] + pages[2]['items']]
            ok(ats == sorted(ats, reverse=True), 'items sorted by at desc')
            # clamps
            big = notif_get(srv, api_c, '?limit=1000&offset=-5'); eq(big['limit'], 100, 'limit clamp 100'); eq(big['offset'], 0, 'negative offset clamp 0')
            # invalid params
            for qs, code in (('?status=bogus', 'NOTIF_STATUS_INVALID'), ('?type=bogus', 'NOTIF_TYPE_INVALID')):
                st, x, _ = japi(srv, 'GET', '/notifications' + qs, cookie=api_c); eq(st, 400, f'invalid {qs} 400 {x}'); eq(x.get('code'), code, f'invalid {qs} code')
        test('E84-A 静态检查与通知查询筛选/分页/统计 API', static_and_seed_api)

        # ── 2 API 管理：已读/删除/隔离/只读/校验/公共版 ──
        def api_manage():
            # seed other & isolation
            other_doc = upload_bytes(srv, 'E84-other.txt', b'other private', cookie=other_c)
            other_slug = create_share(srv, other_c, [other_doc], perm='edit', code='9753')
            post_comment(srv, other_slug, '9753', '他人访客', 'only for other')
            on = notif_all(srv, other_c); eq(on['total'], 1, 'other has 1'); other_nid = on['items'][0]['id']
            an = notif_all(srv, api_c); eq(an['total'], 19, 'api still 19 before mutate')
            eq(notif_all(srv, admin)['total'], 0, 'admin sees own empty, not api notifications')
            # non-json delete
            st, _, _ = http(srv, 'POST', '/notifications/delete', raw='{}', headers={'Content-Type':'text/plain'}, cookie=api_c)
            eq(st, 415, f'non-json delete 415 got {st}')
            # invalid deletes keep data
            for body, code in (({}, 'NOTIF_DELETE_INVALID'), ({'ids':[]}, 'NOTIF_DELETE_INVALID'), ({'ids':['x'] * 501}, 'NOTIF_DELETE_INVALID'), ({'mode':'bogus'}, 'NOTIF_DELETE_INVALID'), ({'mode':'all'}, 'NOTIF_CONFIRM_REQUIRED'), ({'mode':'all', 'confirm':False}, 'NOTIF_CONFIRM_REQUIRED')):
                st, x, _ = japi(srv, 'POST', '/notifications/delete', body, cookie=api_c)
                eq(st, 400, f'invalid delete {body if len(str(body)) < 40 else "501 ids"} 400 {x}'); eq(x.get('code'), code, f'invalid delete code {code}')
            eq(notif_all(srv, api_c)['total'], 19, 'invalid delete leaves 19')
            # read + delete read
            ids = [x['id'] for x in an['items'][:3]]
            st, rr, _ = japi(srv, 'POST', '/notifications/read', {'ids':ids}, cookie=api_c); eq(st, 200, f'mark read {st} {rr}')
            eq(rr.get('changed'), 3, 'read changed 3'); eq(rr.get('unread'), 16, 'read unread 16')
            r16 = notif_all(srv, api_c); eq(r16['unread'], 16, 'unread 16'); eq(r16['counts']['unread'], 16, 'counts unread 16'); eq(r16['counts']['read'], 3, 'counts read 3')
            eq(notif_get(srv, api_c, '?status=read')['total'], 3, 'status read 3'); eq(notif_get(srv, api_c, '?status=unread')['total'], 16, 'status unread 16')
            st, dr, _ = japi(srv, 'POST', '/notifications/delete', {'mode':'read'}, cookie=api_c); eq(st, 200, f'delete read {st} {dr}')
            eq(dr.get('removed'), 3, 'delete read removed 3'); eq(dr.get('remaining'), 16, 'delete read remaining 16'); eq(dr.get('unread'), 16, 'delete read unread 16')
            after = notif_all(srv, api_c); eq(after['total'], 16, 'after delete read total 16')
            ok(not all(x['id'] in {n['id'] for n in after['items']} for x in an['items'] if x['id'] in ids), 'deleted read ids gone')
            eq(notif_get(srv, api_c, '?status=read')['total'], 0, 'no read left')
            # delete ids: own + unknown + other's id
            victim = after['items'][0]; vid = victim['id']
            st, dx, _ = japi(srv, 'POST', '/notifications/delete', {'ids':[vid, 'nt-does-not-exist', other_nid, vid]}, cookie=api_c)
            eq(st, 200, f'delete ids {st} {dx}'); eq(dx.get('removed'), 1, 'delete ids removed 1 (dedupe/unknown/other ignored)')
            eq(dx.get('remaining'), 15, 'delete ids remaining 15'); eq(dx.get('unread'), 15 if not victim.get('read') else 16, 'delete ids unread')
            ok(vid not in {n['id'] for n in notif_all(srv, api_c)['items']}, 'victim gone')
            eq(notif_all(srv, other_c)['total'], 1, 'other untouched by cross delete'); eq(notif_all(srv, other_c)['items'][0]['id'], other_nid, 'other id intact')
            eq(notif_all(srv, api_c)['total'], 15, 'api total 15')
            # viewer read-only can read/delete own scope, but cannot write files (control)
            st, x, _ = japi(srv, 'POST', '/files', {'id':'f' + uuid.uuid4().hex[:10], 'name':'viewer.txt', 'kind':'text', 'size':0, 'parent':'root', 'mime':'text/plain'}, cookie=viewer_c)
            eq(st, 403, f'viewer write file still 403 {st} {x}')
            st, vr, _ = japi(srv, 'POST', '/notifications/read', {'all':True}, cookie=viewer_c); eq(st, 200, f'viewer read allowed {st} {vr}')
            st, vd, _ = japi(srv, 'POST', '/notifications/delete', {'ids':['nt-viewer-none']}, cookie=viewer_c); eq(st, 200, f'viewer delete ids allowed {st} {vd}'); eq(vd.get('removed'), 0, 'viewer removed 0')
            st, vd2, _ = japi(srv, 'POST', '/notifications/delete', {'mode':'read'}, cookie=viewer_c); eq(st, 200, f'viewer delete read allowed {st} {vd2}')
            st, vd3, _ = japi(srv, 'POST', '/notifications/delete', {'mode':'all', 'confirm':True}, cookie=viewer_c); eq(st, 200, f'viewer delete all allowed {st} {vd3}')
            st, _, _ = http(srv, 'POST', '/notifications/delete', raw='{}', headers={'Content-Type':'text/plain'}, cookie=viewer_c); eq(st, 415, f'viewer delete non-json 415 got {st}')
            # delete all requires confirm and then clears api
            st, da, _ = japi(srv, 'POST', '/notifications/delete', {'mode':'all', 'confirm':True}, cookie=api_c); eq(st, 200, f'delete all {st} {da}')
            eq(da.get('removed'), 15, 'delete all removed 15'); eq(da.get('remaining'), 0, 'delete all remaining 0'); eq(da.get('unread'), 0, 'delete all unread 0')
            empty = notif_all(srv, api_c); eq(empty['total'], 0, 'api empty'); eq(empty['items'], [], 'api items []'); eq(empty['counts']['total'], 0, 'api counts 0'); eq(empty['counts']['byType']['comment'], 0, 'api byType comment 0')
            eq(notif_all(srv, other_c)['total'], 1, 'other still 1 after api all delete')
            # public features false
            proc, tmp, psrv = start_public_server()
            try:
                st, h, _ = japi(psrv, 'GET', '/health'); eq(st, 200, 'public health')
                feat = h.get('features') or {}
                eq(feat.get('notifCenter'), False, 'public notifCenter false'); eq(feat.get('notifManage'), False, 'public notifManage false')
                st, _, _ = japi(psrv, 'POST', '/notifications/delete', {'mode':'all', 'confirm':True}); eq(st, 404, f'public delete not exposed {st}')
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try: proc.wait(timeout=4)
                    except Exception: proc.kill()
                shutil.rmtree(tmp, ignore_errors=True)
        test('E84-B API 已读/删除/隔离/只读成员/校验与公共版隔离', api_manage)

        # ── 3 UI 桌面主流程 ──
        def seed_big_notifs(cookie, owner_id, doc_name, comment_n, edit_n, actor_prefix='同事'):
            doc = upload_bytes(srv, doc_name, ('# ' + doc_name + '\n\nbody\n').encode('utf-8'), cookie=cookie, mime='text/markdown')
            slug = create_share(srv, cookie, [doc], perm='edit', code='2468')
            for i in range(1, comment_n + 1):
                post_comment(srv, slug, '2468', f'{actor_prefix}-{i:02d}', f'{actor_prefix}留言 {i}')
            for i in range(1, edit_n + 1):
                put_share_edit(srv, slug, doc, '2468', '# ' + doc_name + '\n\n访客编辑 ' + str(i) + '\n')
            folder = create_file(srv, doc_name + '-投递箱', kind='folder', cookie=cookie)
            dslug = create_share(srv, cookie, [folder], perm='drop')
            drop_upload(srv, dslug, doc_name + '-回传.txt', b'drop body e84')
            admin_file = upload_bytes(srv, 'E84-admin-' + doc_name + '.txt', b'admin e84', cookie=admin)
            aid = create_approval(srv, admin, 'E84 发布审批', admin_file, owner_id)
            return doc, slug, aid

        def ui_desktop():
            nonlocal browser
            ui_doc, ui_slug, ui_aid = seed_big_notifs(ui_c, ui_id, 'E84 季度计划.md', 4, 18, '同事')
            nt = notif_all(srv, ui_c)
            eq(nt['total'], 24, f'ui seeded total 24 got {nt["total"]} {nt["counts"]}')
            eq(nt['counts']['byType'].get('comment'), 4, 'ui comments 4'); eq(nt['counts']['byType'].get('share_edit'), 18, 'ui edits 18')
            eq(nt['counts']['byType'].get('drop'), 1, 'ui drop 1'); eq(nt['counts']['byType'].get('approval'), 1, 'ui approval 1')
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox','--disable-dev-shm-usage'])
                ctx = browser.new_context(viewport={'width':1440,'height':900}); attach_errors(ctx, errors, external, 'ui', srv.base); add_cookie(ctx, srv.base, ui_c)
                page = ctx.new_page(); page.goto(srv.base + '/', wait_until='domcontentloaded')
                page.wait_for_function("() => window.__E84 && window.__E66 && window.YUNSHU_ME", timeout=20000)
                page.wait_for_selector('#e84NotifNav', timeout=15000)
                ok('通知中心' in page.locator('#e84NotifNav').inner_text(), 'E84 nav label zh')
                page.wait_for_function("() => { const b = document.querySelector('#e84NotifBadge'); return b && !b.hidden && b.textContent === '24'; }", timeout=12000)
                page.wait_for_function("() => window.__E66.state().unread === 24", timeout=12000)
                # E66 old panel compatibility + center link
                page.click('#e66NotifBtn'); page.wait_for_selector('#e66NotifPanel:not([hidden])', timeout=4000)
                page.wait_for_selector('#e84NpCenterBtn', timeout=3000)
                ok('查看全部通知' in page.locator('#e84NpCenterBtn').inner_text(), f'E66 footer link zh {page.locator("#e84NpCenterBtn").inner_text()}')
                ok('留言' in page.locator('#e66NpFoot').inner_text(), 'E66 footer keeps share comments text')
                page.click('#e84NpCenterBtn'); page.wait_for_selector('#e84NotifCenter:not([hidden])', timeout=4000)
                page.wait_for_function("() => { const s = window.__E84.state(); return !s.loading && s.total === 24 && s.items.length === 20 && s.hasMore; }", timeout=12000)
                eq(page.evaluate("() => window.__E66.state().open"), False, 'E66 popup closed after center link')
                eq(page.locator('#e84Title').inner_text(), '通知中心', 'E84 title zh')
                eq(page.locator('#e84Kicker').inner_text(), '站内协作', 'E84 kicker zh')
                eq(page.locator('#e84Stats .e84-stat').count(), 6, 'six stats')
                eq(page.locator('#e84Types .e84-chip').count(), 7, 'seven type chips')
                eq(page.locator('#e84Status button').count(), 3, 'three status tabs')
                eq(page.locator('#e84List .e84-row').count(), 20, '20 rows first page')
                eq(page.locator('#e84List .e84-row.is-unread').count(), 20, '20 unread rows first page')
                meta = page.locator('#e84Meta').inner_text(); ok('显示 20 / 24' in meta and '未读 24' in meta, f'meta {meta}')
                ok(page.locator('#e84More').is_visible(), 'load more visible')
                anim = page.evaluate("""() => ({ modal:getComputedStyle(document.querySelector('#e84NotifCenter .e84-modal')).animationName,
                  scrim:getComputedStyle(document.querySelector('#e84NotifCenter')).animationName,
                  row:getComputedStyle(document.querySelector('#e84List .e84-row')).animationName })""")
                ok('e84ModalIn' in anim['modal'] and 'e84ScrimIn' in anim['scrim'] and 'e84RowIn' in anim['row'], f'E84 animations {anim}')
                page.wait_for_timeout(380); page.screenshot(path=str(SHOTS / 'desktop-notif-center.png'))
                # load more
                page.click('#e84More')
                page.wait_for_function("() => { const s = window.__E84.state(); return !s.loading && !s.loadingMore && s.items.length === 24 && s.hasMore === false; }", timeout=10000)
                eq(page.locator('#e84List .e84-row').count(), 24, '24 rows after more'); eq(page.locator('#e84More').is_visible(), False, 'more hidden at end')
                # type chip filter
                page.click('#e84Types [data-e84-type="comment"]')
                page.wait_for_function("() => { const s = window.__E84.state(); return !s.loading && s.type === 'comment' && s.total === 4 && s.items.length === 4; }", timeout=10000)
                eq(page.locator('#e84List .e84-tag').first.inner_text(), '留言', 'comment filter tags')
                ok(page.locator('#e84Types [data-e84-type="comment"]').get_attribute('class').find('is-on') >= 0, 'comment chip active')
                eq(page.locator('#e84List .e84-row').count(), 4, 'comment rows 4')
                # stat approval filter
                page.click('#e84Stats [data-e84-stat="approval"]')
                page.wait_for_function("() => { const s = window.__E84.state(); return !s.loading && s.type === 'approval' && s.status === 'all' && s.total === 1 && s.items.length === 1; }", timeout=10000)
                rowtxt = page.locator('#e84List .e84-row').inner_text()
                ok('E84 发布审批' in rowtxt and '文件审批' in rowtxt, f'approval row text {rowtxt}')
                ok('is-on' in (page.locator('#e84Stats [data-e84-stat="approval"]').get_attribute('class') or ''), 'approval stat active')
                page.wait_for_timeout(200); page.screenshot(path=str(SHOTS / 'desktop-notif-approval.png'))
                # reset & status read empty
                page.click('#e84Stats [data-e84-stat="total"]')
                page.wait_for_function("() => { const s = window.__E84.state(); return !s.loading && s.type === 'all' && s.status === 'all' && s.total === 24 && s.items.length === 20; }", timeout=10000)
                page.click('#e84Status [data-e84-status="read"]')
                page.wait_for_function("() => { const s = window.__E84.state(); return !s.loading && s.status === 'read' && s.total === 0 && s.items.length === 0; }", timeout=10000)
                ok(page.locator('#e84Empty').is_visible() and '没有符合条件的通知' in page.locator('#e84Empty').inner_text(), 'read empty state')
                page.click('#e84Status [data-e84-status="all"]')
                page.wait_for_function("() => { const s = window.__E84.state(); return !s.loading && s.status === 'all' && s.total === 24 && s.items.length === 20; }", timeout=10000)
                # search
                page.fill('#e84Q', '同事-02')
                page.wait_for_function("() => { const s = window.__E84.state(); return !s.loading && s.q === '同事-02' && s.total === 1 && s.items.length === 1; }", timeout=10000)
                stxt = page.locator('#e84List .e84-row').inner_text(); ok('同事-02' in stxt and '留言' in stxt, f'search row {stxt}')
                page.wait_for_timeout(220); page.screenshot(path=str(SHOTS / 'desktop-notif-search.png'))
                page.fill('#e84Q', 'zzz-no-such-e84')
                page.wait_for_function("() => { const s = window.__E84.state(); return !s.loading && s.q === 'zzz-no-such-e84' && s.total === 0 && s.items.length === 0; }", timeout=10000)
                ok(page.locator('#e84Empty').is_visible() and '没有符合条件的通知' in page.locator('#e84Empty').inner_text(), 'search empty state')
                page.fill('#e84Q', '')
                page.wait_for_function("() => { const s = window.__E84.state(); return !s.loading && s.q === '' && s.total === 24 && s.items.length === 20; }", timeout=10000)
                # mark one read
                first = page.locator('#e84List .e84-row').first; first_id = first.get_attribute('data-e84-id')
                first.locator('[data-e84-act="read"]').click()
                page.wait_for_function("() => { const s = window.__E84.state(); return !s.loading && !s.busy && s.unread === 23 && s.total === 24; }", timeout=10000)
                page.wait_for_function("() => window.__E66.state().unread === 23", timeout=8000)
                page.wait_for_function("() => { const b = document.querySelector('#e84NotifBadge'); return b && b.textContent === '23'; }", timeout=5000)
                eq(page.locator(f'#e84List .e84-row[data-e84-id="{first_id}"]').get_attribute('class').find('is-unread') >= 0, False, 'marked row no longer unread')
                # read filter shows it, delete it
                page.click('#e84Status [data-e84-status="read"]')
                page.wait_for_function("() => { const s = window.__E84.state(); return !s.loading && s.status === 'read' && s.total === 1 && s.items.length === 1; }", timeout=10000)
                eq(page.locator('#e84List .e84-row').get_attribute('data-e84-id'), first_id, 'read filter has marked row')
                page.locator('#e84List .e84-row [data-e84-act="del"]').click()
                page.wait_for_function("() => { const s = window.__E84.state(); return !s.loading && !s.busy && s.status === 'read' && s.total === 0 && s.items.length === 0; }", timeout=10000)
                eq(page.evaluate("() => window.__E84.state().counts.total"), 23, 'counts total 23 after delete one')
                page.wait_for_function("() => window.__E66.state().unread === 23", timeout=8000)
                page.click('#e84Status [data-e84-status="all"]')
                page.wait_for_function("() => { const s = window.__E84.state(); return !s.loading && s.status === 'all' && s.total === 23 && s.items.length === 20 && s.hasMore; }", timeout=10000)
                # mark all read
                page.click('#e84ReadAll')
                page.wait_for_function("() => { const s = window.__E84.state(); return !s.loading && !s.busy && s.unread === 0 && s.total === 23; }", timeout=10000)
                page.wait_for_function("() => window.__E66.state().unread === 0", timeout=8000)
                page.wait_for_function("() => { const b = document.querySelector('#e84NotifBadge'); return b && b.hidden; }", timeout=5000)
                eq(page.locator('#e84List .e84-row.is-unread').count(), 0, 'no unread rows after mark all'); eq(page.locator('#e84ReadAll').is_disabled(), True, 'read all disabled')
                eq(notif_get(srv, ui_c, '?status=unread')['total'], 0, 'API no unread after UI mark all')
                # delete read with confirm
                seen_dialog = []
                def on_dialog(d):
                    seen_dialog.append(d.message); d.accept()
                page.once('dialog', on_dialog)
                page.click('#e84DelRead')
                page.wait_for_function("() => { const s = window.__E84.state(); return !s.loading && !s.busy && s.total === 0 && s.items.length === 0; }", timeout=10000)
                ok(seen_dialog and '删除全部已读' in seen_dialog[0], f'confirm dialog {seen_dialog}')
                ok(page.locator('#e84Empty').is_visible() and '还没有通知' in page.locator('#e84Empty').inner_text(), 'empty state after delete read')
                eq(notif_all(srv, ui_c)['total'], 0, 'API empty after UI delete read')
                page.wait_for_timeout(220); page.screenshot(path=str(SHOTS / 'desktop-notif-empty.png'))
                # Escape closes
                page.keyboard.press('Escape'); page.wait_for_function("() => window.__E84.state().open === false", timeout=3000)
                eq(page.locator('#e84NotifCenter').is_visible(), False, 'Escape hides E84 modal')
                ctx.close(); browser.close(); browser = None
            eq(errors, [], f'UI desktop console errors {errors[:5]}'); eq(external, [], f'UI desktop external {external[:5]}')
        test('E84-C UI 桌面：入口/统计/筛选搜索/分页/已读/删除/E66 同步', ui_desktop)

        # ── 4 UI 深链 + 英文 + reduced-motion + 手机 ──
        def ui_deeplink_lang_mobile():
            nonlocal browser
            # seed deep user
            doc = upload_bytes(srv, 'E84 深链文档.md', '# E84 深链\n\nbody\n'.encode('utf-8'), cookie=deep_c, mime='text/markdown')
            slug = create_share(srv, deep_c, [doc], perm='edit', code='2468')
            post_comment(srv, slug, '2468', '深链访客', '深链留言')
            put_share_edit(srv, slug, doc, '2468', '# E84 深链\n\n访客编辑\n')
            folder = create_file(srv, 'E84 深链投递箱', kind='folder', cookie=deep_c)
            dslug = create_share(srv, deep_c, [folder], perm='drop')
            drop_upload(srv, dslug, '深链回传.txt', b'drop deep')
            admin_file = upload_bytes(srv, 'E84-admin-deep.txt', b'admin deep', cookie=admin)
            deep_aid = create_approval(srv, admin, 'E84 审批深链', admin_file, deep_id)
            dn = notif_all(srv, deep_c)
            eq(dn['total'], 4, f'deep seeded total 4 got {dn["total"]} {dn["counts"]}')
            eq(dn['counts']['byType'].get('comment'), 1, 'deep comment 1'); eq(dn['counts']['byType'].get('share_edit'), 1, 'deep edit 1')
            eq(dn['counts']['byType'].get('drop'), 1, 'deep drop 1'); eq(dn['counts']['byType'].get('approval'), 1, 'deep approval 1')
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox','--disable-dev-shm-usage'])
                ctx = browser.new_context(viewport={'width':1440,'height':900}); attach_errors(ctx, errors, external, 'deep', srv.base); add_cookie(ctx, srv.base, deep_c)
                page = ctx.new_page(); page.goto(srv.base + '/', wait_until='domcontentloaded')
                page.wait_for_function("() => window.__E84 && window.__E81 && window.__E80 && window.__E66 && window.YUNSHU_ME", timeout=20000)
                page.wait_for_function("() => { const b = document.querySelector('#e84NotifBadge'); return b && !b.hidden && b.textContent === '4'; }", timeout=12000)
                # 1) approval deep link
                page.click('#e84NotifNav'); page.wait_for_function("() => { const s = window.__E84.state(); return s.open && !s.loading && s.total === 4 && s.items.length === 4; }", timeout=10000)
                page.locator('#e84List .e84-row[data-e84-type="approval"] .e84-row-main').click()
                page.wait_for_selector('#e81Approvals:not([hidden])', timeout=8000)
                page.wait_for_function("() => window.__E81.state().open && !!document.querySelector('#e81Approvals .e81-card.is-focus')", timeout=10000)
                ok('E84 审批深链' in page.locator('#e81Approvals .e81-card.is-focus').inner_text(), 'E81 focus card title')
                eq(page.locator('#e84NotifCenter').is_visible(), False, 'E84 closed before E81')
                page.wait_for_timeout(320); page.screenshot(path=str(SHOTS / 'desktop-deeplink-approval.png'))
                page.evaluate("() => window.__E81.close()"); page.wait_for_function("() => window.__E81.state().open === false", timeout=3000)
                # 2) comment deep link -> E80 comments hub
                page.click('#e84NotifNav'); page.wait_for_function("() => { const s = window.__E84.state(); return !s.loading && s.total === 4 && s.items.length === 4; }", timeout=10000)
                page.locator('#e84List .e84-row[data-e84-type="comment"] .e84-row-main').click()
                page.wait_for_selector('#e80Hub:not([hidden])', timeout=8000)
                page.wait_for_function("() => window.__E80.state().hub.open && window.__E80.state().hub.tab === 'comments'", timeout=8000)
                ok(page.locator('#e84NotifCenter').is_visible() is False, 'E84 closed before E80')
                page.evaluate("() => window.__E80.close()"); page.wait_for_function("() => window.__E80.state().hub.open === false", timeout=3000)
                # 3) share_edit deep link -> file detail drawer
                page.click('#e84NotifNav'); page.wait_for_function("() => { const s = window.__E84.state(); return !s.loading && s.total === 4 && s.items.length === 4; }", timeout=10000)
                page.locator('#e84List .e84-row[data-e84-type="share_edit"] .e84-row-main').click()
                page.wait_for_function("() => document.getElementById('content').classList.contains('with-drawer') && document.getElementById('drawerName').textContent === 'E84 深链文档.md'", timeout=8000)
                eq(page.locator('#e84NotifCenter').is_visible(), False, 'E84 closed before detail')
                page.click('#drawerClose'); page.wait_for_function("() => !document.getElementById('content').classList.contains('with-drawer')", timeout=4000)
                # 4) drop deep link -> item detail drawer
                page.click('#e84NotifNav'); page.wait_for_function("() => { const s = window.__E84.state(); return !s.loading && s.total === 4 && s.items.length === 4; }", timeout=10000)
                page.locator('#e84List .e84-row[data-e84-type="drop"] .e84-row-main').click()
                page.wait_for_function("() => document.getElementById('content').classList.contains('with-drawer') && document.getElementById('drawerName').textContent.includes('深链回传')", timeout=8000)
                page.click('#drawerClose'); page.wait_for_function("() => !document.getElementById('content').classList.contains('with-drawer')", timeout=4000)
                page.wait_for_function("() => window.__E66.state().unread === 0", timeout=8000)
                eq(notif_get(srv, deep_c, '?status=unread')['total'], 0, 'API all 4 read by deep links')
                page.wait_for_function("() => document.querySelector('#e84NotifBadge').hidden", timeout=4000)
                # 5) English switch
                post_comment(srv, slug, '2468', 'English Guest', 'english comment')
                page.evaluate("() => window.__E66.refresh()")
                page.wait_for_function("() => window.__E66.state().unread === 1", timeout=8000)
                page.click('#e84NotifNav'); page.wait_for_function("() => { const s = window.__E84.state(); return s.open && !s.loading && s.total === 5 && s.items.length === 5 && s.unread === 1; }", timeout=10000)
                page.evaluate("() => window.YunshuI18n && window.YunshuI18n.setLang('en')")
                page.wait_for_function("() => document.getElementById('e84Title').textContent === 'Notification center'", timeout=5000)
                eq(page.locator('#e84Kicker').inner_text(), 'INBOX', 'en kicker')
                ok(page.locator('#e84Q').get_attribute('placeholder').startswith('Search notifications'), 'en search placeholder')
                eq(page.locator('#e84ReadAll').inner_text(), 'Mark all read', 'en readall'); eq(page.locator('#e84DelRead').inner_text(), 'Delete read', 'en delread')
                eq(page.locator('#e84Status [data-e84-status="unread"]').inner_text(), 'Unread', 'en unread tab')
                eq(page.locator('#e84Types [data-e84-type="comment"]').inner_text().split('\n')[0], 'Comments', 'en comment chip')
                st1 = page.locator('#e84List .e84-row').first.inner_text(); ok('left a new comment' in st1 and 'English Guest' in st1, f'en row text {st1}')
                st_lab = page.locator('#e84Stats').inner_text(); ok('All' in st_lab and 'Approvals' in st_lab and 'Share access' in st_lab, f'en stats {st_lab}')
                page.wait_for_timeout(250); page.screenshot(path=str(SHOTS / 'desktop-notif-en.png'))
                page.keyboard.press('Escape'); page.wait_for_function("() => window.__E84.state().open === false", timeout=3000)
                page.click('#e66NotifBtn'); page.wait_for_selector('#e66NotifPanel:not([hidden])', timeout=4000)
                page.wait_for_selector('#e84NpCenterBtn', timeout=3000)
                ok('Open notification center' in page.locator('#e84NpCenterBtn').inner_text(), f'E66 footer link en {page.locator("#e84NpCenterBtn").inner_text()}')
                ok('Comments' in page.locator('#e66NpFoot').inner_text(), 'E66 footer en still has Comments')
                page.keyboard.press('Escape')
                page.evaluate("() => window.YunshuI18n && window.YunshuI18n.setLang('zh')")
                page.wait_for_timeout(300)
                ctx.close()

                # 6) reduced motion
                rctx = browser.new_context(viewport={'width':1440,'height':900}, reduced_motion='reduce'); attach_errors(rctx, errors, external, 'reduced', srv.base); add_cookie(rctx, srv.base, deep_c)
                rp = rctx.new_page(); rp.goto(srv.base + '/', wait_until='domcontentloaded')
                rp.wait_for_function("() => window.__E84 && window.YUNSHU_ME", timeout=20000); rp.wait_for_selector('#e84NotifNav', timeout=15000)
                rp.click('#e84NotifNav'); rp.wait_for_function("() => { const s = window.__E84.state(); return !s.loading && s.total === 5 && s.items.length === 5; }", timeout=10000)
                ranim = rp.evaluate("""() => ({ modal:getComputedStyle(document.querySelector('#e84NotifCenter .e84-modal')).animationName,
                  scrim:getComputedStyle(document.querySelector('#e84NotifCenter')).animationName,
                  row:getComputedStyle(document.querySelector('#e84List .e84-row')).animationName })""")
                eq(ranim['modal'], 'none', f'reduced modal anim {ranim}'); eq(ranim['scrim'], 'none', f'reduced scrim anim {ranim}'); eq(ranim['row'], 'none', f'reduced row anim {ranim}')
                rp.keyboard.press('Escape'); rctx.close()

                # 7) mobile 390x844
                mdoc = upload_bytes(srv, 'E84 手机文档.md', '# 手机\n\nbody\n'.encode('utf-8'), cookie=mobile_c, mime='text/markdown')
                mslug = create_share(srv, mobile_c, [mdoc], perm='edit', code='2468')
                post_comment(srv, mslug, '2468', '手机访客甲', '手机留言一')
                post_comment(srv, mslug, '2468', '手机访客乙', '手机留言二')
                put_share_edit(srv, mslug, mdoc, '2468', '# 手机\n\n访客编辑一\n')
                put_share_edit(srv, mslug, mdoc, '2468', '# 手机\n\n访客编辑二\n')
                mfolder = create_file(srv, 'E84 手机投递箱', kind='folder', cookie=mobile_c)
                mdslug = create_share(srv, mobile_c, [mfolder], perm='drop')
                drop_upload(srv, mdslug, '手机回传.txt', b'drop mobile')
                mn = notif_all(srv, mobile_c); eq(mn['total'], 5, f'mobile seeded 5 got {mn["total"]}')
                mctx = browser.new_context(viewport={'width':390,'height':844}, is_mobile=True, has_touch=True); attach_errors(mctx, errors, external, 'mobile', srv.base); add_cookie(mctx, srv.base, mobile_c)
                mp = mctx.new_page(); mp.goto(srv.base + '/', wait_until='domcontentloaded')
                mp.wait_for_function("() => window.__E84 && window.__E66 && window.YUNSHU_ME", timeout=20000); mp.wait_for_selector('#e84NotifNav', timeout=15000)
                mp.wait_for_function("() => { const b = document.querySelector('#e84NotifBadge'); return b && !b.hidden && b.textContent === '5'; }", timeout=12000)
                mp.evaluate("() => window.__E84.open()"); mp.wait_for_selector('#e84NotifCenter:not([hidden])', timeout=5000)
                mp.wait_for_function("() => { const s = window.__E84.state(); return !s.loading && s.total === 5 && s.items.length === 5; }", timeout=10000)
                mp.wait_for_timeout(420)
                mob = mp.evaluate("""() => { const m = document.querySelector('#e84NotifCenter .e84-modal'); const r = m.getBoundingClientRect(); const body = m.querySelector('.e84-body');
                  return { x:Math.round(r.left), y:Math.round(r.top), w:Math.round(r.width), h:Math.round(r.height), win:innerWidth, hin:innerHeight,
                    sw:document.documentElement.scrollWidth, cw:document.documentElement.clientWidth, bodySW:body.scrollWidth, bodyCW:body.clientWidth,
                    stats:document.querySelectorAll('#e84Stats .e84-stat').length, rows:document.querySelectorAll('#e84List .e84-row').length }; }""")
                eq(mob['x'], 0, f'mobile modal left {mob}'); eq(mob['y'], 0, f'mobile modal top {mob}'); eq(mob['w'], 390, f'mobile modal width {mob}'); ok(abs(mob['h'] - 844) <= 2, f'mobile modal height {mob}')
                ok(mob['sw'] <= mob['cw'] and mob['bodySW'] <= mob['bodyCW'] + 1, f'mobile no horizontal overflow {mob}')
                eq(mob['stats'], 6, 'mobile six stats'); eq(mob['rows'], 5, 'mobile five rows')
                mp.wait_for_timeout(320); mp.screenshot(path=str(SHOTS / 'mobile-notif-center.png'))
                # mobile mark read + delete read
                mp.locator('#e84List .e84-row [data-e84-act="read"]').first.tap()
                mp.wait_for_function("() => { const s = window.__E84.state(); return !s.loading && !s.busy && s.unread === 4 && s.total === 5; }", timeout=10000)
                mp.once('dialog', lambda d: d.accept())
                mp.tap('#e84DelRead')
                mp.wait_for_function("() => { const s = window.__E84.state(); return !s.loading && !s.busy && s.total === 4 && s.unread === 4; }", timeout=10000)
                mp.wait_for_timeout(200); mp.screenshot(path=str(SHOTS / 'mobile-notif-after-actions.png'))
                mctx.close(); browser.close(); browser = None
            eq(errors, [], f'UI deep/lang/mobile console errors {errors[:5]}'); eq(external, [], f'UI deep/lang/mobile external {external[:5]}')
        test('E84-D UI 深链跳转/英文切换/减弱动效/手机 390×844', ui_deeplink_lang_mobile)

        finish(results)
    finally:
        if browser:
            try: browser.close()
            except Exception: pass
        srv.stop()


if __name__ == '__main__':
    main()