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

SHOTS = ROOT / '.tasks' / 'e82-trash'
SHOTS.mkdir(parents=True, exist_ok=True)


def start_public_server():
    tmp = ROOT / ('.tmp-e82pub-' + str(os.getpid())); data = tmp / 'data'; tmp.mkdir(parents=True, exist_ok=True)
    port = free_port(); base = f'http://127.0.0.1:{port}'
    cfg = {'port':port, 'host':'127.0.0.1', 'accessMode':'public', 'dataDir':str(data), 'token':'e82-pub-token', 'serveStatic':False, 'injectToken':False}
    (tmp / 'config.json').write_text(json.dumps(cfg, ensure_ascii=False))
    env = dict(os.environ); env.update({'PORT':str(port), 'HOST':'127.0.0.1', 'YUNSHU_CONFIG':str(tmp / 'config.json'), 'YUNSHU_ACCESS_MODE':'public', 'DATA_DIR':str(data)})
    proc = subprocess.Popen(['node', 'server.js'], cwd=str(ROOT), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(150):
        try:
            with urllib.request.urlopen(base + '/health', timeout=1) as r:
                if r.status == 200: return proc, tmp, SimpleNamespace(base=base)
        except Exception: time.sleep(0.1)
    proc.kill(); shutil.rmtree(tmp, ignore_errors=True); raise RuntimeError('public server not healthy')


def trash_ids(srv, cookie, ids):
    st, j, _ = japi(srv, 'POST', '/files/batch', {'action':'trash', 'ids':ids}, cookie=cookie)
    eq(st, 200, f'batch trash {ids} {st} {j}')
    eq(j.get('summary', {}).get('applied'), len(ids), f'batch trash applied {j.get("summary")}')
    return j


def set_retention(srv, admin, n):
    st, j, _ = japi(srv, 'PATCH', '/admin/settings', {'trashRetentionDays':n}, cookie=admin)
    eq(st, 200, f'set retention {n}: {st} {j}')
    eq(j.get('settings', {}).get('trashRetentionDays'), n, 'retention saved')


def all_files(srv, cookie):
    st, j, _ = japi(srv, 'GET', '/files', cookie=cookie); eq(st, 200, f'GET files {st}')
    return {x['id']:x for x in j}


def active_files(srv, cookie):
    return {k:v for k, v in all_files(srv, cookie).items() if not v.get('trashed')}


def list_trash(srv, cookie, qs=''):
    st, j, _ = japi(srv, 'GET', '/trash' + qs, cookie=cookie); eq(st, 200, f'GET /trash{qs} {st} {j}')
    return j


def main():
    from playwright.sync_api import sync_playwright
    srv = Server(prefix='e82', extra_cfg={'quotaGB':0.1}); srv.start()
    errors, external = [], []; browser = None
    try:
        admin = login_cookie(srv, {'user':'admin','token':srv.token})
        api_c = create_member(srv, admin, 'e82-api@example.com', 'editor', 'e82-api-pass-12345')
        ui_c = create_member(srv, admin, 'e82-ui@example.com', 'editor', 'e82-ui-pass-12345')
        other_c = create_member(srv, admin, 'e82-other@example.com', 'editor', 'e82-other-pass-12345')
        viewer_c = create_member(srv, admin, 'e82-viewer@example.com', 'viewer', 'e82-viewer-pass-12345')

        # API 测试数据
        api_alpha = upload_bytes(srv, 'api-alpha.txt', b'a' * 120, cookie=api_c)
        api_beta = upload_bytes(srv, 'api-beta.bin', b'b' * 900, cookie=api_c, mime='application/octet-stream')
        api_folder = create_file(srv, 'api-folder', kind='folder', parent='root', cookie=api_c)
        api_child = upload_bytes(srv, 'api-child.txt', b'c' * 300, cookie=api_c, parent=api_folder)
        for fid in (api_alpha, api_beta, api_folder, api_child):
            trash_ids(srv, api_c, [fid]); time.sleep(0.03)

        # ── 1 API: 列表/摘要/筛选/搜索/排序/分页/校验/隔离/保留策略 ──
        def api_validation():
            st, h, _ = japi(srv, 'GET', '/health'); eq(st, 200, 'health')
            feat = h.get('features') or {}
            ok(feat.get('trashCenter') is True and feat.get('trashPurge') is True, f'health trash features {feat}')
            st, j, _ = japi(srv, 'GET', '/trash'); ok(st in (401, 403), f'anonymous trash blocked {st} {j}')
            st, j, _ = japi(srv, 'GET', '/trash', cookie=api_c); eq(st, 200, 'list trash')
            eq(j['total'], 4, 'total 4'); eq(j['summary']['total'], 4, 'summary total 4')
            eq(j['summary']['files'], 3, 'summary files 3'); eq(j['summary']['folders'], 1, 'summary folders 1')
            eq(j['summary']['bytes'], 1320, 'summary bytes 1320'); eq(j['summary']['enabled'], True, 'enabled true')
            eq(j['summary']['retentionDays'], 30, 'retention 30'); eq(j['summary']['expiringSoon'], 0, 'expiringSoon 0')
            by_id = {x['id']:x for x in j['items']}
            ok(set(by_id) == {api_alpha, api_beta, api_folder, api_child}, f'items ids {set(by_id)}')
            for it in j['items']:
                for key in ('id','name','kind','isFolder','size','mime','parent','parentName','trashedAt','ageDays','expiresAt','daysLeft','expiringSoon','expired'):
                    ok(key in it, f'item field {key} in {it}')
                ok(it['trashedAt'] and it['expiresAt'] and it['daysLeft'] == 30 and it['expiringSoon'] is False and it['expired'] is False, f'item timing {it}')
            eq(by_id[api_folder]['isFolder'], True, 'folder isFolder'); eq(by_id[api_child]['parentName'], 'api-folder', 'child parentName')
            eq([x['id'] for x in j['items']][0], api_child, 'default deleted_desc newest first')
            # kind / q / sort / pagination
            jf = list_trash(srv, api_c, '?kind=file'); eq(jf['total'], 3, 'kind file total 3'); ok(all(not x['isFolder'] for x in jf['items']), 'all files')
            jd = list_trash(srv, api_c, '?kind=folder'); eq(jd['total'], 1, 'kind folder total 1'); eq(jd['items'][0]['id'], api_folder, 'folder id')
            ja = list_trash(srv, api_c, '?q=' + urllib.parse.quote('api-ALPHA')); eq(ja['total'], 1, 'q case-insensitive'); eq(ja['items'][0]['id'], api_alpha, 'q alpha')
            jp = list_trash(srv, api_c, '?q=' + urllib.parse.quote('api-folder')); eq(jp['total'], 2, 'q matches parentName children'); ok(any(x['id'] == api_child for x in jp['items']), 'q finds child by parentName')
            jz = list_trash(srv, api_c, '?q=zzz-no-such-82'); eq(jz['total'], 0, 'q no match'); eq(jz['items'], [], 'q empty list')
            js = list_trash(srv, api_c, '?sort=size_desc'); eq(js['items'][0]['id'], api_beta, 'size_desc beta first'); ok(js['items'][0]['size'] >= js['items'][-1]['size'], 'size desc order')
            jn = list_trash(srv, api_c, '?sort=name_asc'); eq([x['name'] for x in jn['items']], sorted(x['name'] for x in jn['items']), 'name_asc order')
            jasc = list_trash(srv, api_c, '?sort=deleted_asc'); eq(jasc['items'][0]['id'], api_alpha, 'deleted_asc first is earliest')
            jp1 = list_trash(srv, api_c, '?limit=2&offset=0'); eq(len(jp1['items']), 2, 'page1 len 2'); ok(jp1['hasMore'] is True, 'page1 hasMore')
            eq(jp1['offset'], 0, 'offset 0'); eq(jp1['limit'], 2, 'limit 2')
            jp2 = list_trash(srv, api_c, '?limit=2&offset=2'); eq(len(jp2['items']), 2, 'page2 len 2'); ok(jp2['hasMore'] is False, 'page2 no more')
            ok(not ({x['id'] for x in jp1['items']} & {x['id'] for x in jp2['items']}), 'pages disjoint')
            # invalid params
            for qs, code in (('?kind=bogus', 'TRASH_KIND_INVALID'), ('?filter=bogus', 'TRASH_FILTER_INVALID'), ('?sort=bogus', 'TRASH_SORT_INVALID')):
                st, x, _ = japi(srv, 'GET', '/trash' + qs, cookie=api_c); eq(st, 400, f'invalid {qs} 400 {x}'); eq(x.get('code'), code, f'invalid {qs} code')
            # retention disabled
            set_retention(srv, admin, 0)
            j0 = list_trash(srv, api_c)
            eq(j0['summary']['enabled'], False, 'retention 0 enabled false'); eq(j0['summary']['retentionDays'], 0, 'retention 0 days'); eq(j0['summary']['expiringSoon'], 0, 'retention 0 expiringSoon 0')
            ok(all(x['expiresAt'] is None and x['daysLeft'] is None and x['expiringSoon'] is False for x in j0['items']), f'retention 0 null timing {j0["items"][:1]}')
            eq(list_trash(srv, api_c, '?filter=soon')['total'], 0, 'retention 0 soon empty')
            set_retention(srv, admin, 30)
            j30 = list_trash(srv, api_c); eq(j30['summary']['enabled'], True, 'restored retention enabled'); eq(list_trash(srv, api_c, '?filter=soon')['total'], 0, '30d soon empty')
            # retention 3 → expiringSoon / filter=soon
            set_retention(srv, admin, 3)
            j3 = list_trash(srv, api_c, '?filter=soon')
            eq(j3['total'], 4, '3d soon total 4'); eq(j3['summary']['expiringSoon'], 4, '3d summary expiringSoon 4')
            ok(all(x['expiringSoon'] is True and 0 <= x['daysLeft'] <= 3 for x in j3['items']), f'3d items expiring {j3["items"][:1]}')
            set_retention(srv, admin, 30)
            eq(list_trash(srv, api_c, '?filter=soon')['total'], 0, 'back to 30 soon empty')
            # isolation: other member & admin
            other_file = upload_bytes(srv, 'other-only.txt', b'other secret', cookie=other_c); trash_ids(srv, other_c, [other_file])
            jo = list_trash(srv, other_c); eq(jo['total'], 1, 'other sees own 1'); eq(jo['items'][0]['id'], other_file, 'other own id')
            ja2 = list_trash(srv, api_c); ok(all(x['id'] != other_file for x in ja2['items']), 'api cannot see other trash'); eq(ja2['total'], 4, 'api total still 4')
            jadm = list_trash(srv, admin); eq(jadm['total'], 0, 'admin sees own trash only'); ok(all(x['id'] != other_file for x in jadm['items']), 'admin cannot see other trash')
            st, pa, _ = japi(srv, 'POST', '/trash/purge', {'ids':[api_alpha]}, cookie=admin); eq(st, 200, 'admin purge api item 200'); eq(pa['summary']['removed'], 0, 'admin cannot remove api item'); eq(pa['summary']['failed'], 1, 'admin purge failed 1'); eq(pa['results'][0]['error'], 'not-found', 'admin purge error not-found')
            eq(list_trash(srv, api_c)['total'], 4, 'api item intact after admin attempt')
            st, _, _ = http(srv, 'POST', '/trash/purge', raw='{}', headers={'Content-Type':'text/plain'}, cookie=api_c); eq(st, 415, f'non-json purge 415 got {st}')
            st, _, _ = http(srv, 'POST', '/trash/empty', raw='{}', headers={'Content-Type':'text/plain'}, cookie=api_c); eq(st, 415, f'non-json empty 415 got {st}')
        test('E82-A API 列表/摘要/筛选搜索排序分页/隔离/保留策略关闭与即将到期', api_validation)

        # ── 2 API: 恢复冲突三态/purge/empty/审计/活动/只读权限 ──
        def api_flow():
            # 简单恢复复用 /files/batch
            simple = upload_bytes(srv, 'api-restore-simple.txt', b'simple restore', cookie=api_c); trash_ids(srv, api_c, [simple])
            eq(list_trash(srv, api_c)['total'], 5, 'after simple trash total 5')
            st, j, _ = japi(srv, 'POST', '/files/batch', {'action':'restore', 'ids':[simple]}, cookie=api_c); eq(st, 200, f'restore simple {st} {j}'); eq(j['summary']['applied'], 1, 'simple applied 1')
            ok(simple in active_files(srv, api_c), 'simple restored active'); eq(list_trash(srv, api_c)['total'], 4, 'after restore total 4')

            def conflict_pair(base):
                old = upload_bytes(srv, base, ('old-' + base).encode(), cookie=api_c); trash_ids(srv, api_c, [old])
                new = upload_bytes(srv, base, ('new-' + base).encode(), cookie=api_c)
                return old, new
            ren_old, ren_new = conflict_pair('pair-rename.txt')
            skip_old, skip_new = conflict_pair('pair-skip.txt')
            ov_old, ov_new = conflict_pair('pair-overwrite.txt')
            # rename
            st, x, _ = japi(srv, 'POST', '/files/batch', {'action':'restore', 'ids':[ren_old]}, cookie=api_c); eq(st, 409, f'rename conflict 409 {st} {x}'); eq(x.get('code'), 'NAME_CONFLICT', 'rename conflict code'); ok(any(c.get('id') == ren_old for c in x.get('conflicts', [])), 'rename conflicts payload')
            st, x, _ = japi(srv, 'POST', '/files/batch', {'action':'restore', 'ids':[ren_old], 'onConflict':'rename'}, cookie=api_c); eq(st, 200, f'rename retry {st} {x}'); eq(x['summary']['applied'], 1, 'rename applied 1'); r0 = x['results'][0]; ok(r0.get('renamedTo') and r0['renamedTo'] != 'pair-rename.txt', f'renamedTo {r0}')
            act = active_files(srv, api_c); ok(ren_old in act and ren_new in act, 'rename keeps both'); ok('pair-rename' in act[ren_old]['name'], f'renamed keeps base {act[ren_old]["name"]}')
            # skip
            st, x, _ = japi(srv, 'POST', '/files/batch', {'action':'restore', 'ids':[skip_old]}, cookie=api_c); eq(st, 409, 'skip conflict 409')
            st, x, _ = japi(srv, 'POST', '/files/batch', {'action':'restore', 'ids':[skip_old], 'onConflict':'skip'}, cookie=api_c); eq(st, 200, f'skip retry {st} {x}'); eq(x['summary']['applied'], 0, 'skip applied 0'); eq(x['summary']['skipped'], 1, 'skip skipped 1')
            ok(skip_old not in active_files(srv, api_c) and skip_new in active_files(srv, api_c), 'skip keeps active untouched and old in trash')
            ok(any(it['id'] == skip_old for it in list_trash(srv, api_c, '?q=pair-skip')['items']), 'skip old still in trash')
            # overwrite
            st, x, _ = japi(srv, 'POST', '/files/batch', {'action':'restore', 'ids':[ov_old]}, cookie=api_c); eq(st, 409, 'overwrite conflict 409')
            st, x, _ = japi(srv, 'POST', '/files/batch', {'action':'restore', 'ids':[ov_old], 'onConflict':'overwrite'}, cookie=api_c); eq(st, 200, f'overwrite retry {st} {x}'); eq(x['summary']['applied'], 1, 'overwrite applied 1'); eq(x['results'][0].get('replacedId'), ov_new, 'overwrite replacedId old active')
            act = active_files(srv, api_c); ok(ov_old in act and ov_new not in act, 'overwrite restores old and displaces new'); eq(act[ov_old]['name'], 'pair-overwrite.txt', 'overwrite keeps name')
            ok(any(it['id'] == ov_new for it in list_trash(srv, api_c, '?q=pair-overwrite')['items']), 'overwrite displaced item now in trash')
            # purge validations
            st, x, _ = japi(srv, 'POST', '/trash/purge', {}, cookie=api_c); eq(st, 400, f'purge empty ids 400 {st} {x}'); eq(x.get('code'), 'TRASH_IDS_REQUIRED', 'purge empty code')
            st, x, _ = japi(srv, 'POST', '/trash/purge', {'ids':[]}, cookie=api_c); eq(st, 400, 'purge [] 400'); eq(x.get('code'), 'TRASH_IDS_REQUIRED', 'purge [] code')
            st, x, _ = japi(srv, 'POST', '/trash/purge', {'ids':['x%03d' % i for i in range(201)]}, cookie=api_c); eq(st, 400, f'purge >200 400 {st} {x}'); eq(x.get('code'), 'TRASH_PURGE_LIMIT', 'purge limit code')
            st, x, _ = japi(srv, 'POST', '/trash/purge', {'ids':['a' * 16]}, cookie=api_c); eq(st, 200, f'purge nonexistent 200 {st}'); eq(x['summary']['removed'], 0, 'nonexistent removed 0'); eq(x['summary']['failed'], 1, 'nonexistent failed 1')
            keep_active = upload_bytes(srv, 'api-active-keep.txt', b'keep active', cookie=api_c)
            st, x, _ = japi(srv, 'POST', '/trash/purge', {'ids':[keep_active]}, cookie=api_c); eq(st, 200, 'purge active 200'); eq(x['summary']['failed'], 1, 'purge active failed 1'); eq(x['results'][0]['error'], 'not-in-trash', 'purge active error'); ok(keep_active in active_files(srv, api_c), 'active remains intact')
            # purge folder subtree incl. active child
            tree_folder = create_file(srv, 'api-tree-folder', kind='folder', parent='root', cookie=api_c)
            tree_child = upload_bytes(srv, 'api-tree-child.txt', b'z' * 77, cookie=api_c, parent=tree_folder)
            trash_ids(srv, api_c, [tree_folder])
            before_tree = list_trash(srv, api_c); ok(any(it['id'] == tree_folder for it in before_tree['items']) and all(it['id'] != tree_child for it in before_tree['items']), 'only folder listed in trash, active child not listed')
            st, x, _ = japi(srv, 'POST', '/trash/purge', {'ids':[tree_folder]}, cookie=api_c); eq(st, 200, f'purge folder tree {st} {x}'); s = x['summary']; eq((s['requested'], s['removed'], s['items'], s['files'], s['bytes'], s['failed']), (1, 1, 2, 1, 77, 0), f'purge tree summary {s}')
            aft = all_files(srv, api_c); ok(tree_folder not in aft and tree_child not in aft, 'purge tree removes folder and child')
            # purge displaced item cleanup
            st, x, _ = japi(srv, 'POST', '/trash/purge', {'ids':[ov_new]}, cookie=api_c); eq(st, 200, 'purge displaced'); eq(x['summary']['removed'], 1, 'displaced removed')
            # empty validation
            for bad in ({}, {'confirm':False}, {'confirm':'true'}):
                st, x, _ = japi(srv, 'POST', '/trash/empty', bad, cookie=api_c); eq(st, 400, f'empty bad confirm {bad} 400 {st} {x}'); eq(x.get('code'), 'TRASH_CONFIRM_REQUIRED', f'empty bad code {bad}')
            # seed more trash + active folder child, capture before
            empty_folder = create_file(srv, 'api-empty-folder', kind='folder', parent='root', cookie=api_c)
            empty_child = upload_bytes(srv, 'api-empty-child.txt', b'y' * 55, cookie=api_c, parent=empty_folder)
            trash_ids(srv, api_c, [empty_folder])
            eb = list_trash(srv, api_c, '?limit=100'); before_total = eb['summary']['total']; before_files = eb['summary']['files']; before_bytes = eb['summary']['bytes']
            ok(before_total >= 5, f'before empty total {before_total}')
            st, x, _ = japi(srv, 'POST', '/trash/empty', {'confirm':True}, cookie=api_c); eq(st, 200, f'empty ok {st} {x}'); ok(x.get('ok') is True, 'empty ok true'); es = x['summary']
            ok(1 <= es['roots'] <= before_total, f'empty roots cover trashed tree roots {es} vs total={before_total}'); ok(es['items'] >= before_total and es['files'] >= before_files and es['bytes'] >= before_bytes, f'empty summary includes subtrees {es} vs total={before_total} files={before_files} bytes={before_bytes}')
            je = list_trash(srv, api_c); eq(je['total'], 0, 'after empty total 0'); eq(je['summary'], {'total':0,'files':0,'folders':0,'bytes':0,'expiringSoon':0,'retentionDays':30,'enabled':True}, f'empty summary zeros {je["summary"]}')
            act = active_files(srv, api_c); ok(keep_active in act, 'keep active survives empty'); ok(tree_child not in all_files(srv, api_c) and empty_child not in all_files(srv, api_c), 'empty removes subtree children')
            st, x, _ = japi(srv, 'POST', '/trash/empty', {'confirm':True}, cookie=api_c); eq(st, 200, 'empty again 200'); eq(x['summary'], {'roots':0,'items':0,'files':0,'bytes':0}, f'empty on empty zeros {x["summary"]}')
            # viewer read-only
            st, x, _ = japi(srv, 'GET', '/trash', cookie=viewer_c); eq(st, 200, 'viewer GET trash 200'); eq(x['total'], 0, 'viewer empty')
            st, x, _ = japi(srv, 'POST', '/trash/purge', {'ids':['x']}, cookie=viewer_c); eq(st, 403, f'viewer purge 403 {st} {x}')
            st, x, _ = japi(srv, 'POST', '/trash/empty', {'confirm':True}, cookie=viewer_c); eq(st, 403, f'viewer empty 403 {st} {x}')
            st, x, _ = japi(srv, 'POST', '/files/batch', {'action':'restore', 'ids':['x']}, cookie=viewer_c); eq(st, 403, f'viewer restore 403 {st} {x}')
            # activity + audit
            st, a, _ = japi(srv, 'GET', '/activity?limit=100', cookie=api_c); items = a.get('items', [])
            ok(any(x.get('type') == 'delete' for x in items), f'activity delete present types {[x.get("type") for x in items[:12]]}')
            st, au, _ = japi(srv, 'GET', '/admin/audit/query?limit=200&q=TRASH_', cookie=admin); eq(st, 200, f'audit query {st}')
            entries = au.get('entries', []); methods = {e.get('method') for e in entries}
            ok('TRASH_PURGE' in methods and 'TRASH_EMPTY' in methods, f'audit methods {methods}')
            pe = [e for e in entries if e.get('method') == 'TRASH_PURGE']; ee = [e for e in entries if e.get('method') == 'TRASH_EMPTY']
            ok(any(all(k in e for k in ('requested','removed','items','bytes','failed')) for e in pe), f'audit purge fields {pe[:1]}')
            ok(any(all(k in e for k in ('roots','items','files','bytes')) for e in ee), f'audit empty fields {ee[:1]}')
        test('E82-B API 恢复冲突三态/彻底删除/清空/审计活动/只读权限', api_flow)

        # ── 3 API: 公共版不暴露 ──
        def api_public():
            proc, tmp, psrv = start_public_server()
            try:
                st, h, _ = japi(psrv, 'GET', '/health'); eq(st, 200, 'public health')
                feat = h.get('features') or {}; eq(feat.get('trashCenter'), False, 'public trashCenter false'); eq(feat.get('trashPurge'), False, 'public trashPurge false')
                st, j, _ = japi(psrv, 'GET', '/trash'); eq(st, 404, f'public GET /trash 404 {st} {j}')
                st, j, _ = japi(psrv, 'POST', '/trash/purge', {'ids':['x']}); eq(st, 404, f'public POST purge 404 {st} {j}')
                st, j, _ = japi(psrv, 'POST', '/trash/empty', {'confirm':True}); eq(st, 404, f'public POST empty 404 {st} {j}')
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try: proc.wait(timeout=4)
                    except Exception: proc.kill()
                shutil.rmtree(tmp, ignore_errors=True)
        test('E82-C 公共版不暴露 /trash 且 features 为 false', api_public)

        # ── 4 UI: 桌面主流程（入口/摘要/筛选搜索/恢复/冲突三态/批量/彻底删除/清空/英文） ──
        def ui_flow():
            nonlocal browser
            set_retention(srv, admin, 30)
            ui_quarter = upload_bytes(srv, '季度总结.md', b'quarter summary\n' * 40, cookie=ui_c, mime='text/markdown')
            ui_budget = upload_bytes(srv, '预算表.txt', b'budget 2027\n' * 30, cookie=ui_c)
            ui_design = upload_bytes(srv, '设计稿说明.txt', b'design notes\n' * 20, cookie=ui_c)
            ui_folder = create_file(srv, '项目归档', kind='folder', parent='root', cookie=ui_c)
            ui_child = upload_bytes(srv, '归档清单.txt', b'checklist\n' * 12, cookie=ui_c, parent=ui_folder)
            ui_weekly_old = upload_bytes(srv, '周报.txt', b'weekly old\n', cookie=ui_c); trash_ids(srv, ui_c, [ui_weekly_old])
            ui_weekly_new = upload_bytes(srv, '周报.txt', b'weekly new\n', cookie=ui_c)
            ui_keep = upload_bytes(srv, '保留文件.txt', b'keep forever\n', cookie=ui_c)
            for fid in (ui_quarter, ui_budget, ui_design, ui_folder):
                trash_ids(srv, ui_c, [fid]); time.sleep(0.03)
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox','--disable-dev-shm-usage'])
                ctx = browser.new_context(viewport={'width':1440,'height':900}); attach_errors(ctx, errors, external, 'ui', srv.base); add_cookie(ctx, srv.base, ui_c)
                page = ctx.new_page(); page.goto(srv.base + '/', wait_until='domcontentloaded')
                page.wait_for_function("() => window.__E82 && window.YUNSHU_ME", timeout=20000)
                page.wait_for_selector('#e82TrashNav', timeout=15000)
                ok('回收站中心' in page.locator('#e82TrashNav').inner_text(), 'nav label')
                page.wait_for_function("() => { const b = document.querySelector('#e82TrashBadge'); return b && !b.hidden && b.textContent === '5'; }", timeout=12000)
                page.click('#e82TrashNav'); page.wait_for_selector('#e82Trash:not([hidden])', timeout=8000)
                page.wait_for_function("() => { const s = window.__E82.state(); return !s.loading && s.total === 5 && s.items.length === 5; }", timeout=12000)
                ok(page.locator('#e82Title').inner_text() == '回收站中心', 'modal title zh')
                ok(page.locator('#e82Summary .e82-stat').count() == 6, 'six summary cards')
                rows = page.locator('#e82List .e82-row'); eq(rows.count(), 5, 'five rows')
                txt = page.locator('#e82List').inner_text()
                for nm in ('季度总结.md', '预算表.txt', '设计稿说明.txt', '项目归档', '周报.txt'): ok(nm in txt, f'row contains {nm}')
                ok('天后清理' in txt, 'life countdown text'); eq(rows.first.get_attribute('data-e82-urgent'), '0', '30d not urgent')
                ok(page.locator('#e82List .e82-row[data-e82-kind="folder"]').count() == 1, 'folder row present')
                page.wait_for_timeout(200); page.screenshot(path=str(SHOTS / 'desktop-trash.png'))
                # 类型筛选
                page.select_option('#e82Kind', 'folder')
                page.wait_for_function("() => { const s = window.__E82.state(); return s.kind === 'folder' && !s.loading; }", timeout=10000)
                eq(page.locator('#e82List .e82-row').count(), 1, 'folder filter one row'); ok('项目归档' in page.locator('#e82List').inner_text(), 'folder filter content')
                page.select_option('#e82Kind', 'all')
                page.wait_for_function("() => { const s = window.__E82.state(); return s.kind === 'all' && !s.loading && s.total === 5; }", timeout=10000)
                # 搜索防抖
                page.fill('#e82Q', '预算')
                page.wait_for_function("() => { const s = window.__E82.state(); return s.q === '预算' && !s.loading && s.total === 1 && document.querySelectorAll('#e82List .e82-row').length === 1; }", timeout=10000)
                ok('预算表.txt' in page.locator('#e82List').inner_text(), 'search result')
                page.fill('#e82Q', '')
                page.wait_for_function("() => { const s = window.__E82.state(); return s.q === '' && !s.loading && s.total === 5; }", timeout=10000)
                # 排序 size_desc
                page.select_option('#e82Sort', 'size_desc')
                page.wait_for_function("() => { const s = window.__E82.state(); return s.sort === 'size_desc' && !s.loading; }", timeout=10000)
                sizes = page.evaluate("() => window.__E82.state().items.map(x => x.size)")
                ok(all(sizes[i] >= sizes[i+1] for i in range(len(sizes)-1)), f'size_desc sorted {sizes}')
                page.select_option('#e82Sort', 'deleted_desc')
                page.wait_for_function("() => { const s = window.__E82.state(); return s.sort === 'deleted_desc' && !s.loading && s.total === 5; }", timeout=10000)
                # 30 天内即将到期筛选应为空
                page.select_option('#e82Filter', 'soon')
                page.wait_for_function("() => { const s = window.__E82.state(); return s.filter === 'soon' && !s.loading && s.total === 0; }", timeout=10000)
                ok('没有匹配' in page.locator('#e82List').inner_text(), 'soon empty hint')
                page.select_option('#e82Filter', 'all')
                page.wait_for_function("() => { const s = window.__E82.state(); return s.filter === 'all' && !s.loading && s.total === 5; }", timeout=10000)
                # 单条恢复
                page.locator('#e82List .e82-row', has_text='季度总结.md').first.locator('[data-e82-act="restore"]').click()
                page.wait_for_function("() => { const m = document.querySelector('#e82Msg'); return m && !m.hidden && m.textContent.includes('恢复完成'); }", timeout=10000)
                page.wait_for_function("() => { const s = window.__E82.state(); return !s.loading && s.total === 4 && ![...document.querySelectorAll('#e82List .e82-row')].some(r => r.textContent.includes('季度总结.md')); }", timeout=12000)
                ok(ui_quarter in active_files(srv, ui_c), 'quarter restored active')
                # 同名冲突三态面板 → rename
                page.locator('#e82List .e82-row', has_text='周报.txt').first.locator('[data-e82-act="restore"]').click()
                page.wait_for_selector('#e82Conflict:not([hidden])', timeout=10000)
                cstate = page.evaluate("() => window.__E82.state().conflict"); ok(cstate and ui_weekly_old in cstate['ids'] and '周报.txt' in cstate['names'], f'conflict state {cstate}')
                ok('周报.txt' in page.locator('#e82ConflictText').inner_text(), 'conflict text names file')
                eq(page.locator('#e82Conflict [data-e82-choice]').count(), 4, 'four conflict choices')
                page.wait_for_timeout(200); page.screenshot(path=str(SHOTS / 'desktop-trash-conflict.png'))
                page.click('#e82Conflict [data-e82-choice="rename"]')
                page.wait_for_function("() => document.querySelector('#e82Conflict').hidden && (() => { const m = document.querySelector('#e82Msg'); return m && !m.hidden && m.textContent.includes('恢复完成'); })()", timeout=12000)
                page.wait_for_function("() => { const s = window.__E82.state(); return !s.loading && s.total === 3 && ![...document.querySelectorAll('#e82List .e82-row')].some(r => r.textContent.includes('周报.txt')); }", timeout=12000)
                act = active_files(srv, ui_c); ok(ui_weekly_old in act and ui_weekly_new in act and act[ui_weekly_old]['name'] != '周报.txt', 'rename kept both with new name')
                # 批量恢复（先勾选两项）
                page.locator('#e82List .e82-row', has_text='预算表.txt').first.locator('input[data-e82-select]').click()
                page.locator('#e82List .e82-row', has_text='设计稿说明.txt').first.locator('input[data-e82-select]').click()
                page.wait_for_function("() => window.__E82.state().selected.length === 2", timeout=8000)
                ok(page.locator('#e82Batch').is_visible(), 'batch bar visible'); ok('已选 2 项' in page.locator('#e82SelCount').inner_text(), 'sel count text')
                ok(not page.locator('#e82RestoreSel').is_disabled() and not page.locator('#e82PurgeSel').is_disabled(), 'batch buttons enabled')
                page.click('#e82RestoreSel')
                page.wait_for_function("() => { const s = window.__E82.state(); return !s.loading && s.total === 1 && s.selected.length === 0; }", timeout=12000)
                page.wait_for_function("() => { const m = document.querySelector('#e82Msg'); return m && !m.hidden && m.textContent.includes('恢复完成'); }", timeout=8000)
                ok(ui_budget in active_files(srv, ui_c) and ui_design in active_files(srv, ui_c), 'batch restored active')
                # 单条彻底删除（API 造一条新回收站项）
                tmp_purge = upload_bytes(srv, '临时清理.txt', b'purge me\n' * 8, cookie=ui_c); trash_ids(srv, ui_c, [tmp_purge])
                page.click('#e82Refresh'); page.wait_for_function("() => { const s = window.__E82.state(); return !s.loading && s.total === 2; }", timeout=12000)
                page.once('dialog', lambda d: d.accept())
                page.locator('#e82List .e82-row', has_text='临时清理.txt').first.locator('[data-e82-act="purge"]').click()
                page.wait_for_function("() => { const m = document.querySelector('#e82Msg'); return m && !m.hidden && m.textContent.includes('已永久删除'); }", timeout=12000)
                page.wait_for_function("() => { const s = window.__E82.state(); return !s.loading && s.total === 1 && ![...document.querySelectorAll('#e82List .e82-row')].some(r => r.textContent.includes('临时清理.txt')); }", timeout=12000)
                ok(tmp_purge not in all_files(srv, ui_c), 'purged item gone from db')
                # 即将到期（保留期 3 天）与筛选 + 截图
                last_item = upload_bytes(srv, '最后一个文件.txt', b'last item\n' * 6, cookie=ui_c); trash_ids(srv, ui_c, [last_item])
                set_retention(srv, admin, 3)
                page.click('#e82Refresh'); page.wait_for_function("() => { const s = window.__E82.state(); return !s.loading && s.total === 2 && s.summary.expiringSoon === 2; }", timeout=12000)
                ok(all(page.locator('#e82List .e82-row').nth(i).get_attribute('data-e82-urgent') == '1' for i in range(2)), 'urgent rows marked')
                page.select_option('#e82Filter', 'soon')
                page.wait_for_function("() => { const s = window.__E82.state(); return s.filter === 'soon' && !s.loading && s.total === 2; }", timeout=10000)
                page.wait_for_timeout(200); page.screenshot(path=str(SHOTS / 'desktop-trash-soon.png'))
                page.select_option('#e82Filter', 'all')
                page.wait_for_function("() => { const s = window.__E82.state(); return s.filter === 'all' && !s.loading && s.total === 2; }", timeout=10000)
                # 英文界面
                page.evaluate("() => { window.YunshuI18n.setLang('en'); }")
                page.wait_for_function("() => document.querySelector('#e82Title') && document.querySelector('#e82Title').textContent === 'Trash center'", timeout=8000)
                en_txt = page.locator('#e82Trash').inner_text()
                for kw in ('Items', 'Files', 'Folders', 'Space used', 'Expiring soon', 'Retention', 'Refresh', 'Empty trash', 'Restore', 'Delete forever', 'Expires in'):
                    ok(kw in en_txt, f'english UI keyword {kw}')
                ok('Folders' in page.locator('#e82Kind').inner_text(), 'english kind options')
                page.wait_for_timeout(200); page.screenshot(path=str(SHOTS / 'desktop-trash-en.png'))
                page.evaluate("() => { window.YunshuI18n.setLang('zh'); }")
                page.wait_for_function("() => document.querySelector('#e82Title').textContent === '回收站中心'", timeout=8000)
                # 清空回收站确认
                page.once('dialog', lambda d: d.accept())
                page.click('#e82Empty')
                page.wait_for_function("() => { const m = document.querySelector('#e82Msg'); return m && !m.hidden && m.textContent.includes('回收站已清空'); }", timeout=12000)
                page.wait_for_function("() => { const s = window.__E82.state(); return !s.loading && s.total === 0 && s.items.length === 0; }", timeout=12000)
                ok('回收站是空的' in page.locator('#e82List').inner_text(), 'empty state hint visible')
                ok(ui_keep in active_files(srv, ui_c), 'keep file survives empty'); ok(ui_child not in all_files(srv, ui_c), 'folder child removed by empty subtree')
                eq(list_trash(srv, ui_c)['total'], 0, 'API trash empty after UI empty')
                page.wait_for_timeout(700); page.screenshot(path=str(SHOTS / 'desktop-trash-empty.png'))
                page.keyboard.press('Escape'); page.wait_for_function("() => document.querySelector('#e82Trash').hidden", timeout=5000)
                page.wait_for_function("() => document.querySelector('#e82TrashBadge').hidden", timeout=5000)
                ctx.close()
        test('E82-D 界面：入口/摘要/筛选搜索/恢复/冲突三态/批量/彻底删除/清空/英文/截图', ui_flow)

        # ── 5 UI: 只读成员 + 手机 390×844 ──
        def ui_viewer_mobile():
            nonlocal browser
            set_retention(srv, admin, 30)
            m1 = upload_bytes(srv, '手机报告.txt', b'mobile report\n' * 16, cookie=ui_c)
            m2 = upload_bytes(srv, '手机照片说明.txt', b'mobile photo notes\n' * 22, cookie=ui_c)
            mf = create_file(srv, '手机归档', kind='folder', parent='root', cookie=ui_c)
            mchild = upload_bytes(srv, '手机归档清单.txt', b'mobile checklist\n' * 9, cookie=ui_c, parent=mf)
            for fid in (m1, m2, mf): trash_ids(srv, ui_c, [fid]); time.sleep(0.03)
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox','--disable-dev-shm-usage'])
                # 只读成员：可查看、不可操作
                vctx = browser.new_context(viewport={'width':1280,'height':860}); attach_errors(vctx, errors, external, 'viewer', srv.base); add_cookie(vctx, srv.base, viewer_c)
                vp = vctx.new_page(); vp.goto(srv.base + '/', wait_until='domcontentloaded'); vp.wait_for_function("() => window.__E82 && window.YUNSHU_ME", timeout=20000)
                vp.evaluate("() => window.__E82.open()"); vp.wait_for_selector('#e82Trash:not([hidden])', timeout=8000)
                vp.wait_for_function("() => !window.__E82.state().loading", timeout=10000)
                eq(vp.locator('#e82Summary .e82-stat').count(), 6, 'viewer sees summary'); eq(vp.evaluate("() => window.__E82.state().total"), 0, 'viewer trash empty')
                ok(vp.locator('#e82Empty').is_disabled(), 'viewer empty disabled'); ok(vp.locator('#e82Batch').is_hidden(), 'viewer batch hidden'); eq(vp.locator('#e82List .e82-row').count(), 0, 'viewer no rows')
                vp.wait_for_timeout(150); vp.screenshot(path=str(SHOTS / 'desktop-trash-viewer.png'))
                vctx.close()
                # 手机 390×844
                mctx = browser.new_context(viewport={'width':390,'height':844}, is_mobile=True, has_touch=True); attach_errors(mctx, errors, external, 'mobile', srv.base); add_cookie(mctx, srv.base, ui_c)
                mp = mctx.new_page(); mp.goto(srv.base + '/', wait_until='domcontentloaded'); mp.wait_for_function("() => window.__E82 && window.YUNSHU_ME", timeout=20000)
                mp.evaluate("() => window.__E82.open()"); mp.wait_for_selector('#e82Trash:not([hidden])', timeout=8000)
                mp.wait_for_function("() => { const s = window.__E82.state(); return !s.loading && s.total === 3 && s.items.length === 3; }", timeout=12000)
                sw = mp.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: innerWidth, modal: document.querySelector('.e82-modal').getBoundingClientRect().toJSON(), body: document.querySelector('#e82Body').scrollWidth, bodyW: document.querySelector('#e82Body').clientWidth})")
                ok(sw['sw'] <= sw['iw'] + 1, f'mobile no horizontal overflow {sw}')
                ok(sw['modal']['width'] <= 391 and sw['body'] <= sw['bodyW'] + 1, f'mobile modal fits {sw}')
                ok(mp.locator('#e82Summary .e82-stat').count() == 6, 'mobile six summary cards')
                mp.click('#e82SelAll'); mp.wait_for_function("() => window.__E82.state().selected.length === 3", timeout=8000)
                sw2 = mp.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: innerWidth, body: document.querySelector('#e82Body').scrollWidth, bodyW: document.querySelector('#e82Body').clientWidth, batch: document.querySelector('#e82Batch').getBoundingClientRect().toJSON()})")
                ok(sw2['sw'] <= sw2['iw'] + 1 and sw2['body'] <= sw2['bodyW'] + 1, f'mobile selected no overflow {sw2}')
                mp.wait_for_timeout(200); mp.screenshot(path=str(SHOTS / 'mobile-trash.png'))
                mctx.close(); browser.close(); browser = None
        test('E82-E 界面：只读成员不可操作 + 手机 390×844 无溢出', ui_viewer_mobile)
        ok(not errors, f'page errors: {errors[:4]}'); ok(not external, f'external requests: {external[:4]}')
    finally:
        if browser:
            try: browser.close()
            except Exception: pass
        srv.stop()
    finish(results)


if __name__ == '__main__':
    main()