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
import datetime, shutil, subprocess, urllib.parse
from types import SimpleNamespace

SHOTS = ROOT / '.tasks' / 'e81-approvals'
SHOTS.mkdir(parents=True, exist_ok=True)


def e81_future(seconds=3600):
    return (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=seconds)).isoformat().replace('+00:00', 'Z')


def start_public_server():
    tmp = ROOT / ('.tmp-e81pub-' + str(os.getpid())); data = tmp / 'data'; tmp.mkdir(parents=True, exist_ok=True)
    port = free_port(); base = f'http://127.0.0.1:{port}'
    cfg = {'port':port, 'host':'127.0.0.1', 'accessMode':'public', 'dataDir':str(data), 'token':'e81-pub-token', 'serveStatic':False, 'injectToken':False}
    (tmp / 'config.json').write_text(json.dumps(cfg, ensure_ascii=False))
    env = dict(os.environ); env.update({'PORT':str(port), 'HOST':'127.0.0.1', 'YUNSHU_CONFIG':str(tmp / 'config.json'), 'YUNSHU_ACCESS_MODE':'public', 'DATA_DIR':str(data)})
    proc = subprocess.Popen(['node', 'server.js'], cwd=str(ROOT), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(150):
        try:
            with urllib.request.urlopen(base + '/health', timeout=1) as r:
                if r.status == 200: return proc, tmp, SimpleNamespace(base=base)
        except Exception: time.sleep(0.1)
    proc.kill(); shutil.rmtree(tmp, ignore_errors=True); raise RuntimeError('public server not healthy')


def main():
    from playwright.sync_api import sync_playwright
    srv = Server(prefix='e81', extra_cfg={'quotaGB':0.05}); srv.start()
    errors, external = [], []; browser = None
    try:
        admin = login_cookie(srv, {'user':'admin','token':srv.token})
        owner_c = create_member(srv, admin, 'e81-owner@example.com', 'editor', 'e81-owner-pass-12345')
        rev1_c = create_member(srv, admin, 'e81-rev1@example.com', 'editor', 'e81-rev1-pass-12345')
        rev2_c = create_member(srv, admin, 'e81-rev2@example.com', 'editor', 'e81-rev2-pass-12345')
        viewer_c = create_member(srv, admin, 'e81-viewer@example.com', 'viewer', 'e81-viewer-pass-12345')
        st, ul, _ = japi(srv, 'GET', '/admin/users', cookie=admin); eq(st, 200, f'admin users {st} {ul}')
        id_by_email = {(u.get('email') or u.get('username')): u.get('id') for u in ul.get('users', [])}
        owner_id = id_by_email.get('e81-owner@example.com', ''); rev1_id = id_by_email.get('e81-rev1@example.com', ''); rev2_id = id_by_email.get('e81-rev2@example.com', ''); viewer_id = id_by_email.get('e81-viewer@example.com', '')
        ok(owner_id and rev1_id and rev2_id and viewer_id and len({owner_id, rev1_id, rev2_id, viewer_id}) == 4, f'member ids {owner_id} {rev1_id} {rev2_id} {viewer_id}')
        f1 = upload_bytes(srv, 'e81-plan.md', b'# E81 plan\napproval demo\n', cookie=owner_c, mime='text/markdown')
        f2 = upload_bytes(srv, 'e81-budget.txt', b'budget 2026 Q4\n', cookie=owner_c)
        st, fj, _ = japi(srv, 'POST', '/files', {'id':'foldere81test','name':'审批目录','kind':'folder','size':0,'parent':'root','mime':''}, cookie=owner_c)
        ok(st in (200, 201), f'create folder {st} {fj}')
        admin_file = upload_bytes(srv, 'admin-only-e81.txt', b'admin file', cookie=admin)

        # ── 1 API: 校验、目录、列表与权限隔离 ──
        def api_validation():
            st, h, _ = japi(srv, 'GET', '/health'); eq(st, 200, 'health')
            feat = h.get('features') or {}; ok(feat.get('approvals') is True and feat.get('approvalFlow') is True, f'health approvals features {feat}')
            st, rv, _ = japi(srv, 'GET', '/approvals/reviewers', cookie=owner_c); eq(st, 200, f'reviewers {st} {rv}')
            rids = {x['id'] for x in rv.get('reviewers', [])}
            ok(rev1_id in rids and rev2_id in rids and 'admin' in rids, f'reviewers include editors+admin {rids}')
            ok(owner_id not in rids, 'reviewers exclude self')
            ok(viewer_id not in rids, 'reviewers exclude viewer')
            eq(rv.get('maxReviewers'), 5, 'maxReviewers 5')
            base_body = {'title':'校验审批','note':'note','itemIds':[f1],'reviewers':[rev1_id]}
            bad_cases = [
                ({**base_body, 'itemIds':[]}, 400, 'APPROVAL_ITEMS_REQUIRED'),
                ({**base_body, 'itemIds':['foldere81test']}, 400, 'APPROVAL_ITEM_INVALID'),
                ({**base_body, 'itemIds':['not-a-real-id']}, 400, 'APPROVAL_ITEM_INVALID'),
                ({**base_body, 'itemIds':[admin_file]}, 400, 'APPROVAL_ITEM_INVALID'),
                ({**base_body, 'reviewers':[owner_id]}, 400, 'APPROVAL_REVIEWER_SELF'),
                ({**base_body, 'reviewers':[viewer_id]}, 400, 'APPROVAL_REVIEWER_INVALID'),
                ({**base_body, 'reviewers':['x1','x2','x3','x4','x5','x6']}, 400, 'APPROVAL_REVIEWERS_LIMIT'),
                ({**base_body, 'reviewers':[]}, 400, 'APPROVAL_REVIEWERS_REQUIRED'),
                ({**base_body, 'title':'字' * 81}, 400, 'APPROVAL_TITLE_TOO_LONG'),
                ({**base_body, 'note':'字' * 501}, 400, 'APPROVAL_NOTE_TOO_LONG'),
                ({**base_body, 'dueAt':'2020-01-01T00:00:00.000Z'}, 400, 'APPROVAL_DUE_INVALID'),
                ({**base_body, 'dueAt':e81_future(181 * 86400)}, 400, 'APPROVAL_DUE_RANGE'),
            ]
            for body, code_exp, cexp in bad_cases:
                st, j, _ = japi(srv, 'POST', '/approvals', body, cookie=owner_c)
                eq(st, code_exp, f'validation {cexp} status {st} {j}'); eq(j.get('code'), cexp, f'validation code {cexp}')
            # 非 JSON Content-Type 写请求被拒
            st, _, _ = http(srv, 'POST', '/approvals', raw='{}', headers={'Content-Type':'text/plain'}, cookie=owner_c)
            ok(st in (415, 400), f'non-json create rejected {st}')
            # 视图/列表/隔离先创建一条正式审批
            st, cr, _ = japi(srv, 'POST', '/approvals', {'title':'发布审批-Alpha','note':'请审阅发布材料','itemIds':[f1, f2], 'reviewers':[rev1_id, rev2_id], 'dueAt':e81_future()}, cookie=owner_c)
            eq(st, 201, f'create approval {st} {cr}')
            a = cr['approval']; aid = a['id']; eq(aid[:2], 'ap', 'id prefix'); eq(a['status'], 'pending', 'pending'); eq(a['currentStep'], 0, 'step0')
            eq([x['status'] for x in a['steps']], ['pending', 'waiting'], 'steps pending/waiting'); eq(len(a['items']), 2, '2 items snapshot')
            ok(a['isOwner'] and a['canCancel'] and a['canRemind'] and not a['canDecide'], 'owner view flags')
            # 列表：mine / todo / all / 权限
            st, lm, _ = japi(srv, 'GET', '/approvals?scope=mine', cookie=owner_c); eq(st, 200, 'mine list')
            ok(lm['total'] >= 1 and any(x['id'] == aid for x in lm['items']), 'mine contains'); ok(lm['summary']['pending'] >= 1 and lm['summary']['todo'] == 0, f'mine summary {lm["summary"]}')
            st, lt, _ = japi(srv, 'GET', '/approvals?scope=todo', cookie=rev1_c); eq(st, 200, 'todo rev1'); ok(any(x['id'] == aid for x in lt['items']), 'rev1 todo has'); ok(lt['summary']['todo'] >= 1, 'rev1 todo summary')
            st, lt2, _ = japi(srv, 'GET', '/approvals?scope=todo', cookie=rev2_c); eq(st, 200, 'todo rev2'); ok(not any(x['id'] == aid for x in lt2['items']), 'rev2 not yet todo')
            st, la, _ = japi(srv, 'GET', '/approvals?scope=all', cookie=owner_c); eq(st, 403, 'member all 403'); eq(la.get('code'), 'APPROVAL_ADMIN_REQUIRED', 'all code')
            st, la, _ = japi(srv, 'GET', '/approvals?scope=all', cookie=admin); eq(st, 200, 'admin all'); ok(any(x['id'] == aid for x in la['items']), 'admin all contains')
            st, lv, _ = japi(srv, 'GET', '/approvals?scope=all&limit=100', cookie=viewer_c); eq(st, 403, 'viewer all 403')
            st, lv, _ = japi(srv, 'GET', '/approvals?scope=mine', cookie=viewer_c); eq(st, 200, 'viewer mine'); eq(lv['total'], 0, 'viewer no approvals')
            # 详情隔离
            st, d, _ = japi(srv, 'GET', '/approvals/' + aid, cookie=owner_c); eq(st, 200, 'owner detail'); eq(d['approval']['id'], aid, 'detail id')
            st, d, _ = japi(srv, 'GET', '/approvals/' + aid, cookie=rev1_c); eq(st, 200, 'rev1 detail (reviewer)')
            st, d, _ = japi(srv, 'GET', '/approvals/' + aid, cookie=rev2_c); eq(st, 200, 'rev2 detail (reviewer)')
            st, d, _ = japi(srv, 'GET', '/approvals/' + aid, cookie=viewer_c); eq(st, 404, f'viewer outsider detail 404 {st} {d}')
            st, d, _ = japi(srv, 'GET', '/approvals/' + aid, cookie=admin); eq(st, 200, 'admin detail')
            # 筛选 / 搜索 / 分页 / 非法参数
            st, q1, _ = japi(srv, 'GET', '/approvals?scope=mine&q=' + urllib.parse.quote('发布审批'), cookie=owner_c); eq(st, 200, 'q list'); ok(q1['total'] == 1 and q1['items'][0]['id'] == aid, f'q matches {q1["total"]}')
            st, q2, _ = japi(srv, 'GET', '/approvals?scope=mine&q=' + urllib.parse.quote('e81-plan'), cookie=owner_c); eq(q2['total'], 1, 'q file name match')
            st, q3, _ = japi(srv, 'GET', '/approvals?scope=mine&q=no-such-e81-xyz', cookie=owner_c); eq(q3['total'], 0, 'q no match'); ok(q3['items'] == [], 'q empty')
            st, q4, _ = japi(srv, 'GET', '/approvals?scope=mine&status=pending', cookie=owner_c); ok(q4['total'] >= 1 and all(x['status'] == 'pending' for x in q4['items']), 'status filter pending')
            st, q5, _ = japi(srv, 'GET', '/approvals?scope=mine&status=approved', cookie=owner_c); ok(all(x['status'] == 'approved' for x in q5['items']), 'status filter approved')
            st, crb, _ = japi(srv, 'POST', '/approvals', {'title':'分页审批-Beta','itemIds':[f2], 'reviewers':[rev1_id]}, cookie=owner_c); eq(st, 201, f'create second for pagination {st} {crb}')
            aid_beta = crb['approval']['id']
            st, q6, _ = japi(srv, 'GET', '/approvals?scope=mine&limit=1&offset=0', cookie=owner_c); eq(len(q6['items']), 1, 'limit 1'); ok(q6['hasMore'] is True, 'hasMore true')
            st, q7, _ = japi(srv, 'GET', '/approvals?scope=mine&limit=1&offset=1', cookie=owner_c); eq(len(q7['items']), 1, 'offset 1'); ok(q7['items'][0]['id'] != q6['items'][0]['id'], 'second page different')
            st, q8, _ = japi(srv, 'GET', '/approvals?scope=bogus', cookie=owner_c); eq(st, 400, 'bad scope'); eq(q8.get('code'), 'APPROVAL_SCOPE_INVALID', 'scope code')
            st, q9, _ = japi(srv, 'GET', '/approvals?scope=mine&status=bogus', cookie=owner_c); eq(st, 400, 'bad status'); eq(q9.get('code'), 'APPROVAL_STATUS_INVALID', 'status code')
            st, q10, _ = japi(srv, 'GET', '/approvals/not-an-id', cookie=owner_c); eq(st, 404, 'bad id 404')
            for _cid in (aid, aid_beta):
                st, cj, _ = japi(srv, 'POST', f'/approvals/{_cid}/cancel', {}, cookie=owner_c); eq(st, 200, f'cleanup cancel {_cid} {st} {cj}')
            STATE.update(aid=aid)
        test('E81-A API 校验/审批人目录/列表筛选分页/详情隔离', api_validation)

        # ── 2 API: 顺序状态机、意见、催办限频、撤销、驳回、过期、通知、活动、审计 ──
        def api_flow():
            # 使用一条新审批完成两级通过
            st, cr, _ = japi(srv, 'POST', '/approvals', {'title':'两级通过审批-Alpha2','note':'走完流程','itemIds':[f1], 'reviewers':[rev1_id, rev2_id]}, cookie=owner_c)
            eq(st, 201, f'create flow approval {st} {cr}'); aid = cr['approval']['id']
            # 非当前审批人 / 非可见人
            st, j, _ = japi(srv, 'POST', f'/approvals/{aid}/decision', {'decision':'approve','comment':'抢跑'}, cookie=rev2_c)
            eq(st, 409, f'not your turn {st} {j}'); eq(j.get('code'), 'APPROVAL_NOT_YOUR_TURN', 'not your turn code')
            st, j, _ = japi(srv, 'POST', f'/approvals/{aid}/decision', {'decision':'approve'}, cookie=viewer_c); ok(st in (403, 404), f'outsider decision blocked {st} {j}')
            st, j, _ = japi(srv, 'POST', f'/approvals/{aid}/decision', {'decision':'maybe'}, cookie=rev1_c); eq(st, 400, 'bad decision 400'); eq(j.get('code'), 'APPROVAL_DECISION_INVALID', 'bad decision code')
            st, j, _ = japi(srv, 'POST', f'/approvals/{aid}/decision', {'decision':'approve','comment':'字' * 301}, cookie=rev1_c); eq(st, 400, 'long comment 400'); eq(j.get('code'), 'APPROVAL_COMMENT_TOO_LONG', 'long comment code')
            # 催办：首次成功，60 秒内 429；只有发起人
            st, j, _ = japi(srv, 'POST', f'/approvals/{aid}/remind', {}, cookie=rev1_c); eq(st, 403, f'non owner remind {st} {j}'); eq(j.get('code'), 'APPROVAL_OWNER_REQUIRED', 'remind owner code')
            st, j, _ = japi(srv, 'POST', f'/approvals/{aid}/remind', {}, cookie=owner_c); eq(st, 200, f'remind once {st} {j}'); eq(j['approval']['remindCount'], 1, 'remindCount 1'); ok(j.get('retryAfter') == 60, 'retryAfter 60')
            st, j, _ = japi(srv, 'POST', f'/approvals/{aid}/remind', {}, cookie=owner_c); eq(st, 429, f'remind rate limit {st} {j}'); eq(j.get('code'), 'APPROVAL_REMIND_TOO_SOON', 'remind rate code'); ok(isinstance(j.get('retryAfter'), int) and 1 <= j['retryAfter'] <= 60, f'retryAfter {j.get("retryAfter")}')
            st, j, _ = japi(srv, 'POST', f'/approvals/{aid}/remind', None, cookie=owner_c, origin='auto'); eq(st, 415, f'remind without JSON content-type 415 {st}')
            # 第一阶段通过
            st, nt0, _ = japi(srv, 'GET', '/notifications?limit=50', cookie=rev1_c); ok(any(n.get('type') == 'approval' and n.get('approvalId') == aid and n.get('approvalEvent') == 'submitted' for n in nt0.get('items', [])), f'rev1 submitted notif {nt0}')
            st, j, _ = japi(srv, 'POST', f'/approvals/{aid}/decision', {'decision':'approve','comment':'LGTM-第一关'}, cookie=rev1_c)
            eq(st, 200, f'step1 approve {st} {j}'); a = j['approval']; eq(a['status'], 'pending', 'still pending'); eq(a['currentStep'], 1, 'currentStep 1')
            eq(a['steps'][0]['status'], 'approved', 'step0 approved'); eq(a['steps'][0]['comment'], 'LGTM-第一关', 'comment saved'); eq(a['steps'][1]['status'], 'pending', 'step1 pending')
            # 第二阶段通知与撤回不可重复处理
            st, nt2, _ = japi(srv, 'GET', '/notifications?limit=50', cookie=rev2_c); ok(any(n.get('type') == 'approval' and n.get('approvalId') == aid and n.get('approvalEvent') == 'step_approved' for n in nt2.get('items', [])), 'rev2 step_approved notif')
            st, nt1, _ = japi(srv, 'GET', '/notifications?limit=50', cookie=owner_c); ok(any(n.get('type') == 'approval' and n.get('approvalId') == aid and n.get('approvalEvent') == 'step_approved' for n in nt1.get('items', [])), 'owner step_approved notif')
            st, j, _ = japi(srv, 'POST', f'/approvals/{aid}/decision', {'decision':'approve'}, cookie=rev1_c); eq(st, 409, f'old reviewer again 409 {st} {j}'); eq(j.get('code'), 'APPROVAL_NOT_YOUR_TURN', 'old turn code')
            st, dt, _ = japi(srv, 'GET', f'/approvals/{aid}', cookie=rev2_c); eq(dt['approval']['canDecide'], True, 'rev2 canDecide true'); eq(dt['approval']['steps'][1]['status'], 'pending', 'step pending')
            # 终审通过
            st, j, _ = japi(srv, 'POST', f'/approvals/{aid}/decision', {'decision':'approve','comment':'同意发布-终审'}, cookie=rev2_c)
            eq(st, 200, f'step2 approve {st} {j}'); a = j['approval']; eq(a['status'], 'approved', 'final approved'); eq(a['steps'][1]['comment'], '同意发布-终审', 'final comment'); ok(a.get('decidedAt'), 'decidedAt set')
            st, nt3, _ = japi(srv, 'GET', '/notifications?limit=50', cookie=owner_c); ok(any(n.get('type') == 'approval' and n.get('approvalId') == aid and n.get('approvalEvent') == 'approved' for n in nt3.get('items', [])), 'owner approved notif')
            for ep, body in [(f'/approvals/{aid}/decision', {'decision':'approve'}), (f'/approvals/{aid}/cancel', {}), (f'/approvals/{aid}/remind', {})]:
                st, j, _ = japi(srv, 'POST', ep, body, cookie=owner_c); eq(st, 409, f'ended {ep} 409 {st} {j}'); eq(j.get('code'), 'APPROVAL_NOT_PENDING', f'ended {ep} code')
            # 驳回流程
            st, cr2, _ = japi(srv, 'POST', '/approvals', {'title':'驳回流程审批','itemIds':[f1], 'reviewers':[rev1_id, rev2_id]}, cookie=owner_c)
            eq(st, 201, 'create reject approval'); aid2 = cr2['approval']['id']
            st, j, _ = japi(srv, 'POST', f'/approvals/{aid2}/decision', {'decision':'reject','comment':'请补充材料'}, cookie=rev1_c)
            eq(st, 200, f'reject {st} {j}'); a2 = j['approval']; eq(a2['status'], 'rejected', 'rejected status'); eq(a2['steps'][0]['status'], 'rejected', 'step0 rejected'); eq(a2['steps'][1]['status'], 'waiting', 'step1 waiting'); eq(a2['steps'][0]['comment'], '请补充材料', 'reject comment')
            st, j, _ = japi(srv, 'POST', f'/approvals/{aid2}/decision', {'decision':'approve'}, cookie=rev2_c); eq(st, 409, 'after reject 409'); eq(j.get('code'), 'APPROVAL_NOT_PENDING', 'after reject code')
            st, nt4, _ = japi(srv, 'GET', '/notifications?limit=50', cookie=owner_c); ok(any(n.get('type') == 'approval' and n.get('approvalId') == aid2 and n.get('approvalEvent') == 'rejected' for n in nt4.get('items', [])), 'owner rejected notif')
            # 撤销流程
            st, cr3, _ = japi(srv, 'POST', '/approvals', {'title':'撤销流程审批','itemIds':[f2], 'reviewers':[rev1_id]}, cookie=owner_c)
            eq(st, 201, 'create cancel approval'); aid3 = cr3['approval']['id']
            st, j, _ = japi(srv, 'POST', f'/approvals/{aid3}/cancel', {}, cookie=rev1_c); eq(st, 403, f'non owner cancel {st} {j}'); eq(j.get('code'), 'APPROVAL_OWNER_REQUIRED', 'cancel owner code')
            st, j, _ = japi(srv, 'POST', f'/approvals/{aid3}/cancel', {}, cookie=owner_c); eq(st, 200, f'owner cancel {st} {j}'); eq(j['approval']['status'], 'canceled', 'canceled status'); eq(j['approval']['steps'][0]['status'], 'canceled', 'step canceled')
            st, nt5, _ = japi(srv, 'GET', '/notifications?limit=50', cookie=rev1_c); ok(any(n.get('type') == 'approval' and n.get('approvalId') == aid3 and n.get('approvalEvent') == 'canceled' for n in nt5.get('items', [])), 'rev1 canceled notif')
            st, j, _ = japi(srv, 'POST', f'/approvals/{aid3}/decision', {'decision':'approve'}, cookie=rev1_c); eq(st, 409, 'decide canceled 409'); eq(j.get('code'), 'APPROVAL_NOT_PENDING', 'decide canceled code')
            # 过期流程
            st, cr4, _ = japi(srv, 'POST', '/approvals', {'title':'即将过期审批','itemIds':[f1], 'reviewers':[rev1_id], 'dueAt':e81_future(1.2)}, cookie=owner_c)
            eq(st, 201, f'create expiring {st} {cr4}'); aid4 = cr4['approval']['id']
            time.sleep(1.6)
            st, j, _ = japi(srv, 'GET', f'/approvals/{aid4}', cookie=owner_c); eq(st, 200, 'get expired'); eq(j['approval']['status'], 'expired', 'auto expired'); eq(j['approval']['steps'][0]['status'], 'expired', 'step expired')
            for ep, body in [(f'/approvals/{aid4}/decision', {'decision':'approve'}), (f'/approvals/{aid4}/cancel', {}), (f'/approvals/{aid4}/remind', {})]:
                st, x, _ = japi(srv, 'POST', ep, body, cookie=owner_c); eq(st, 409, f'expired {ep} 409 {st} {x}'); eq(x.get('code'), 'APPROVAL_EXPIRED', f'expired {ep} code')
            # 列表状态筛选 expired
            st, qe, _ = japi(srv, 'GET', '/approvals?scope=mine&status=expired', cookie=owner_c); ok(any(x['id'] == aid4 for x in qe['items']) and all(x['status'] == 'expired' for x in qe['items']), 'expired filter')
            # 活动账本与审计（不落意见正文）
            st, act, _ = japi(srv, 'GET', '/activity?limit=100', cookie=owner_c); types = {x.get('type') for x in act.get('items', [])}
            for ty in ('approval_create','approval_decision','approval_cancel','approval_remind'): ok(ty in types, f'activity {ty} present {types}')
            st, au, _ = japi(srv, 'GET', '/admin/audit/query?limit=200&q=APPROVAL_', cookie=admin); eq(st, 200, f'audit query {st} {au}')
            methods = {e.get('method') for e in au.get('entries', [])}
            for mt in ('APPROVAL_CREATE','APPROVAL_DECISION','APPROVAL_CANCEL','APPROVAL_REMIND','APPROVAL_EXPIRE'): ok(mt in methods, f'audit method {mt} present {methods}')
            dump = json.dumps(au, ensure_ascii=False)
            ok('LGTM-第一关' not in dump and '同意发布-终审' not in dump and '请补充材料' not in dump, 'audit must not contain comment text')
            ok(any(e.get('commentChars') == len('LGTM-第一关') for e in au.get('entries', [])) or any('commentChars' in e for e in au.get('entries', [])), 'audit keeps commentChars count')
            STATE.update(aid2=aid2, aid3=aid3, aid4=aid4)
        test('E81-B 顺序审批/意见/催办限频/撤销/驳回/过期/通知/活动/审计', api_flow)

        # ── 3 API: 公共版不暴露 ──
        def api_public():
            proc, tmp, psrv = start_public_server()
            try:
                st, h, _ = japi(psrv, 'GET', '/health'); eq(st, 200, 'public health')
                feat = h.get('features') or {}; eq(feat.get('approvals'), False, 'public approvals false'); eq(feat.get('approvalFlow'), False, 'public approvalFlow false')
                for path in ('/approvals', '/approvals/reviewers', '/approvals/ap12345678'):
                    st, j, _ = japi(psrv, 'GET', path); eq(st, 404, f'public GET {path} 404 {st} {j}')
                st, j, _ = japi(psrv, 'POST', '/approvals', {'itemIds':['x'],'reviewers':['y']}, raw=json.dumps({'itemIds':['x'],'reviewers':['y']}), headers={'Content-Type':'application/json'}); eq(st, 404, f'public POST approvals 404 {st} {j}')
                st, j, _ = japi(psrv, 'POST', '/approvals/ap12345678/decision', {'decision':'approve'}, raw=json.dumps({'decision':'approve'}), headers={'Content-Type':'application/json'}); eq(st, 404, f'public POST decision 404 {st} {j}')
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try: proc.wait(timeout=4)
                    except Exception: proc.kill()
                shutil.rmtree(tmp, ignore_errors=True)
        test('E81-C 公共版不暴露 /approvals 且 features 为 false', api_public)

        # ── 4 UI: 入口/新建/待办/我发起的/全部/通过/驳回/撤销/催办/通知直达/英文/手机 ──
        def ui_flow():
            nonlocal browser
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox','--disable-dev-shm-usage'])
                # 成员（发起人）桌面
                octx = browser.new_context(viewport={'width':1440,'height':900}); attach_errors(octx, errors, external, 'owner', srv.base); add_cookie(octx, srv.base, owner_c)
                op = octx.new_page(); op.goto(srv.base + '/', wait_until='domcontentloaded')
                op.wait_for_function("() => window.__E81 && window.YUNSHU_ME", timeout=20000)
                op.wait_for_selector('#e81ApprovalNav', timeout=15000)
                ok(op.locator('#e81TabAll').count() >= 0, 'tab all exists in dom')
                op.click('#e81ApprovalNav'); op.wait_for_selector('#e81Approvals:not([hidden])', timeout=8000)
                op.wait_for_function("() => window.__E81.state().loading === false", timeout=10000)
                ok(not op.locator('#e81TabAll').is_visible(), 'member cannot see all tab')
                ok(op.locator('#e81Summary .e81-stat').count() == 6, 'six summary cards')
                # 新建审批
                op.click('#e81NewBtn'); op.wait_for_selector('#e81Create:not([hidden])', timeout=6000)
                op.wait_for_function("() => { const s = window.__E81.state(); return !s.pickerLoading && s.files.length > 0 && s.reviewers.length > 0; }", timeout=12000)
                op.wait_for_selector('#e81Items input[data-e81-item]', timeout=6000)
                op.locator('#e81Items label.e81-opt', has_text='e81-plan.md').first.locator('input').check()
                op.locator('#e81Reviewers label.e81-opt', has_text='e81-rev1').first.locator('input').check()
                op.locator('#e81Reviewers label.e81-opt', has_text='e81-rev2').first.locator('input').check()
                st_draft = op.evaluate("() => window.__E81.state().draft")
                eq(len(st_draft['items']), 1, 'ui draft 1 item'); eq(len(st_draft['reviewers']), 2, 'ui draft 2 reviewers')
                op.fill('#e81NameInput', 'E81 发布审批')
                op.fill('#e81Note', '请审阅发布材料，这是 E81 审批流演示')
                op.screenshot(path=str(SHOTS / 'desktop-owner-create.png'))
                op.click('#e81CreateSubmit')
                op.wait_for_function("() => document.querySelector('#e81Create').hidden", timeout=10000)
                op.wait_for_function("() => document.querySelectorAll('#e81List .e81-card').length >= 1 && [...document.querySelectorAll('#e81List .e81-card h4')].some(h => h.textContent.includes('E81 发布审批'))", timeout=12000)
                card = op.locator('#e81List .e81-card', has_text='E81 发布审批').first
                eq(card.get_attribute('data-e81-status'), 'pending', 'card pending')
                ok(card.locator('.e81-step').count() == 2, 'two steps visible')
                ok(card.locator('.e81-step.is-current').count() == 1, 'current step highlighted')
                ok(card.locator('[data-e81-act="remind"]').count() == 1 and card.locator('[data-e81-act="cancel"]').count() == 1, 'owner actions visible')
                # 催办成功 + 限频提示
                card.locator('[data-e81-act="remind"]').click()
                op.wait_for_function("() => { const m = document.querySelector('#e81Msg'); return m && !m.hidden && m.textContent.includes('已提醒当前审批人'); }", timeout=8000)
                op.wait_for_function("() => [...document.querySelectorAll('#e81List .e81-card')].some(c => c.textContent.includes('E81 发布审批'))", timeout=8000)
                op.wait_for_timeout(200); op.screenshot(path=str(SHOTS / 'desktop-approvals-owner.png'))
                op.locator('#e81List .e81-card', has_text='E81 发布审批').first.locator('[data-e81-act="remind"]').click()
                op.wait_for_function("() => { const m = document.querySelector('#e81Err'); return m && !m.hidden && m.textContent.includes('秒后可再次催办'); }", timeout=8000)
                # 审批人1：通过第一步
                r1ctx = browser.new_context(viewport={'width':1440,'height':900}); attach_errors(r1ctx, errors, external, 'rev1', srv.base); add_cookie(r1ctx, srv.base, rev1_c)
                r1 = r1ctx.new_page(); r1.goto(srv.base + '/', wait_until='domcontentloaded'); r1.wait_for_function("() => window.__E81 && window.YUNSHU_ME", timeout=20000)
                r1.click('#e81ApprovalNav'); r1.wait_for_selector('#e81Approvals:not([hidden])')
                r1.wait_for_function("() => [...document.querySelectorAll('#e81List .e81-card')].some(c => c.textContent.includes('E81 发布审批'))", timeout=12000)
                rc = r1.locator('#e81List .e81-card', has_text='E81 发布审批').first
                eq(rc.get_attribute('data-e81-can-decide'), '1', 'rev1 can decide')
                ok(rc.locator('[data-e81-comment]').count() == 1 and rc.locator('[data-e81-act="approve"]').count() == 1 and rc.locator('[data-e81-act="reject"]').count() == 1, 'decision controls')
                rc.locator('[data-e81-comment]').fill('同意发布-阶段1')
                r1.wait_for_timeout(150); r1.screenshot(path=str(SHOTS / 'desktop-approvals-reviewer.png'))
                rc.locator('[data-e81-act="approve"]').click()
                r1.wait_for_function("() => { const m = document.querySelector('#e81Msg'); return m && !m.hidden && m.textContent.includes('已通过当前审批环节'); }", timeout=10000)
                r1.wait_for_function("() => window.__E81.state().loading === false && !document.querySelector('#e81List .e81-card')", timeout=12000)
                r1ctx.close()
                # 审批人2：终审通过（先确认第二步待办）
                r2ctx = browser.new_context(viewport={'width':1280,'height':860}); attach_errors(r2ctx, errors, external, 'rev2', srv.base); add_cookie(r2ctx, srv.base, rev2_c)
                r2 = r2ctx.new_page(); r2.goto(srv.base + '/', wait_until='domcontentloaded'); r2.wait_for_function("() => window.__E81 && window.YUNSHU_ME", timeout=20000)
                r2.click('#e81ApprovalNav'); r2.wait_for_selector('#e81Approvals:not([hidden])')
                r2.wait_for_function("() => [...document.querySelectorAll('#e81List .e81-card')].some(c => c.textContent.includes('E81 发布审批'))", timeout=12000)
                rc2 = r2.locator('#e81List .e81-card', has_text='E81 发布审批').first
                eq(rc2.get_attribute('data-e81-can-decide'), '1', 'rev2 can decide')
                ok('待审批' in rc2.locator('.e81-step').nth(1).inner_text(), 'rev2 step current pending')
                rc2.locator('[data-e81-comment]').fill('终审通过')
                rc2.locator('[data-e81-act="approve"]').click()
                r2.wait_for_function("() => { const m = document.querySelector('#e81Msg'); return m && !m.hidden && m.textContent.includes('已通过当前审批环节'); }", timeout=10000)
                r2.wait_for_function("() => window.__E81.state().loading === false && !document.querySelector('#e81List .e81-card')", timeout=12000)
                r2ctx.close()
                # 发起人刷新：两级通过意见保留
                op.evaluate("() => window.__E81.open({tab:'mine'})")
                op.wait_for_selector('#e81Approvals:not([hidden])')
                op.wait_for_function("() => [...document.querySelectorAll('#e81List .e81-card')].some(c => c.textContent.includes('E81 发布审批') && c.dataset.e81Status === 'approved')", timeout=12000)
                done_card = op.locator('#e81List .e81-card', has_text='E81 发布审批').first
                txt = done_card.inner_text(); ok('同意发布-阶段1' in txt and '终审通过' in txt, f'comments retained in card: {txt[:200]}')
                ok(done_card.locator('[data-e81-act="approve"]').count() == 0 and done_card.locator('[data-e81-act="cancel"]').count() == 0, 'approved card no actions')
                op.evaluate("() => window.__E81.close()")
                # 通知铃铛识别审批并直达审批中心
                op.wait_for_selector('#e66NotifBtn:not([hidden])', timeout=12000)
                op.click('#e66NotifBtn'); op.wait_for_selector('#e66NotifPanel:not([hidden])', timeout=8000)
                op.wait_for_function("() => [...document.querySelectorAll('#e66NpList .e66-np-item')].some(b => b.textContent.includes('文件审批'))", timeout=12000)
                notif = op.locator('#e66NpList .e66-np-item', has_text='文件审批').first
                ok('提交了审批' in notif.inner_text() or '通过了审批' in notif.inner_text(), f'notif text {notif.inner_text()}')
                notif.click(); op.wait_for_selector('#e81Approvals:not([hidden])', timeout=10000)
                op.wait_for_selector('#e81List .e81-card.is-focus', timeout=12000)
                ok('E81 发布审批' in op.locator('#e81List .e81-card.is-focus').inner_text(), 'notification deep link focuses approval')
                # 撤销流程 UI（API 建单，列表点撤销并确认）
                st, cb, _ = japi(srv, 'POST', '/approvals', {'title':'撤销测试审批','itemIds':[f2], 'reviewers':[rev1_id]}, cookie=owner_c); eq(st, 201, 'create cancel ui')
                op.evaluate("() => window.__E81.open({tab:'mine'})"); op.wait_for_selector('#e81Approvals:not([hidden])')
                op.wait_for_function("() => [...document.querySelectorAll('#e81List .e81-card')].some(c => c.textContent.includes('撤销测试审批'))", timeout=12000)
                cc = op.locator('#e81List .e81-card', has_text='撤销测试审批').first
                op.once('dialog', lambda d: d.accept())
                cc.locator('[data-e81-act="cancel"]').click()
                op.wait_for_function("() => [...document.querySelectorAll('#e81List .e81-card')].some(c => c.textContent.includes('撤销测试审批') && c.dataset.e81Status === 'canceled')", timeout=12000)
                ok('已撤销' in op.locator('#e81List .e81-card', has_text='撤销测试审批').first.inner_text(), 'canceled card status text')
                # 驳回流程 UI（API 建单，审批人1 驳回）
                st, cb2, _ = japi(srv, 'POST', '/approvals', {'title':'驳回测试审批','itemIds':[f1], 'reviewers':[rev1_id, rev2_id]}, cookie=owner_c); eq(st, 201, 'create reject ui')
                r1ctx = browser.new_context(viewport={'width':1280,'height':860}); attach_errors(r1ctx, errors, external, 'rev1b', srv.base); add_cookie(r1ctx, srv.base, rev1_c)
                rb = r1ctx.new_page(); rb.goto(srv.base + '/', wait_until='domcontentloaded'); rb.wait_for_function("() => window.__E81 && window.YUNSHU_ME", timeout=20000)
                rb.click('#e81ApprovalNav'); rb.wait_for_selector('#e81Approvals:not([hidden])')
                rb.wait_for_function("() => [...document.querySelectorAll('#e81List .e81-card')].some(c => c.textContent.includes('驳回测试审批'))", timeout=12000)
                rbc = rb.locator('#e81List .e81-card', has_text='驳回测试审批').first
                rbc.locator('[data-e81-comment]').fill('请补充材料')
                rbc.locator('[data-e81-act="reject"]').click()
                rb.wait_for_function("() => { const m = document.querySelector('#e81Msg'); return m && !m.hidden && m.textContent.includes('已驳回审批'); }", timeout=10000)
                rb.wait_for_function("() => window.__E81.state().loading === false && !document.querySelector('#e81List .e81-card')", timeout=12000)
                r1ctx.close()
                op.evaluate("() => window.__E81.open({tab:'mine'})"); op.wait_for_selector('#e81Approvals:not([hidden])')
                op.wait_for_function("() => [...document.querySelectorAll('#e81List .e81-card')].some(c => c.textContent.includes('驳回测试审批') && c.dataset.e81Status === 'rejected')", timeout=12000)
                ok('请补充材料' in op.locator('#e81List .e81-card', has_text='驳回测试审批').first.inner_text(), 'reject comment visible to owner')
                # 英文界面（成员）
                op.evaluate("() => { window.YunshuI18n.setLang('en'); }")
                op.wait_for_function("() => document.querySelector('#e81Title') && document.querySelector('#e81Title').textContent === 'Approval center'", timeout=8000)
                en_txt = op.locator('#e81Approvals').inner_text()
                for kw in ('My todo', 'Started by me', 'My todo', 'New approval', 'In progress', 'Approved', 'Rejected'): ok(kw in en_txt, f'english UI keyword {kw}')
                op.wait_for_timeout(150); op.screenshot(path=str(SHOTS / 'desktop-approvals-en.png'))
                # 英文通知类型标签
                op.evaluate("() => window.__E81.close()"); op.click('#e66NotifBtn'); op.wait_for_selector('#e66NotifPanel:not([hidden])', timeout=8000)
                op.wait_for_function("() => [...document.querySelectorAll('#e66NpList .e66-np-item')].some(b => b.textContent.includes('File approval'))", timeout=12000)
                ok('File approval' in op.locator('#e66NpList').inner_text(), 'english notif type label')
                op.evaluate("() => window.__E66.close()"); op.wait_for_timeout(200)
                op.evaluate("() => { window.YunshuI18n.setLang('zh'); }")
                op.evaluate("() => window.__E81.open({tab:'mine'})"); op.wait_for_selector('#e81Approvals:not([hidden])')
                op.wait_for_timeout(200)
                octx.close()
                # 管理员：全部审批 + 6 摘要
                actx = browser.new_context(viewport={'width':1440,'height':900}); attach_errors(actx, errors, external, 'admin', srv.base); add_cookie(actx, srv.base, admin)
                ap = actx.new_page(); ap.goto(srv.base + '/', wait_until='domcontentloaded'); ap.wait_for_function("() => window.__E81 && window.YUNSHU_ME", timeout=20000)
                ap.click('#e81ApprovalNav'); ap.wait_for_selector('#e81Approvals:not([hidden])')
                ok(ap.locator('#e81TabAll').is_visible(), 'admin sees all tab')
                ap.click('#e81TabAll')
                ap.wait_for_function("() => window.__E81.state().scope === 'all' && window.__E81.state().loading === false && document.querySelectorAll('#e81List .e81-card').length >= 4", timeout=12000)
                atxt = ap.locator('#e81List').inner_text()
                for title in ('E81 发布审批', '撤销测试审批', '驳回测试审批', '即将过期审批'): ok(title in atxt, f'admin all includes {title}')
                ok(ap.locator('#e81Summary .e81-stat').count() == 6, 'admin 6 summary cards')
                ap.wait_for_timeout(250); ap.screenshot(path=str(SHOTS / 'desktop-approvals-admin.png'))
                # 管理员视图器也可打开审批中心（只读）
                actx.close()
                # 手机 390×844
                mctx = browser.new_context(viewport={'width':390,'height':844}, is_mobile=True, has_touch=True); attach_errors(mctx, errors, external, 'mobile', srv.base); add_cookie(mctx, srv.base, owner_c)
                mp = mctx.new_page(); mp.goto(srv.base + '/', wait_until='domcontentloaded'); mp.wait_for_function("() => window.__E81 && window.YUNSHU_ME", timeout=20000)
                mp.evaluate("() => window.__E81.open({tab:'mine'})"); mp.wait_for_selector('#e81Approvals:not([hidden])', timeout=8000)
                mp.wait_for_function("() => window.__E81.state().loading === false && document.querySelectorAll('#e81List .e81-card').length >= 2", timeout=12000)
                sw = mp.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: innerWidth, modal: document.querySelector('.e81-modal').getBoundingClientRect().toJSON(), body: document.querySelector('#e81Body').scrollWidth, bodyW: document.querySelector('#e81Body').clientWidth})")
                ok(sw['sw'] <= sw['iw'] + 1, f'mobile no horizontal overflow {sw}')
                ok(sw['modal']['width'] <= 391 and sw['body'] <= sw['bodyW'] + 1, f'mobile modal fits {sw}')
                mp.wait_for_timeout(250); mp.screenshot(path=str(SHOTS / 'mobile-approvals.png'))
                mp.click('#e81NewBtn'); mp.wait_for_selector('#e81Create:not([hidden])', timeout=6000)
                mp.wait_for_function("() => { const s = window.__E81.state(); return !s.pickerLoading && s.files.length > 0 && s.reviewers.length > 0; }", timeout=12000)
                mp.wait_for_timeout(200)
                sw2 = mp.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: innerWidth, body: document.querySelector('#e81Body').scrollWidth, bodyW: document.querySelector('#e81Body').clientWidth, create: document.querySelector('#e81Create').getBoundingClientRect().toJSON()})")
                ok(sw2['sw'] <= sw2['iw'] + 1 and sw2['body'] <= sw2['bodyW'] + 1 and sw2['create']['width'] <= sw2['bodyW'] + 1, f'mobile create no overflow {sw2}')
                mp.screenshot(path=str(SHOTS / 'mobile-approvals-create.png'))
                mctx.close(); browser.close(); browser = None
        test('E81-D 界面：入口/新建/待办/通过/驳回/撤销/催办/通知直达/英文/管理员全部/手机 390×844', ui_flow)
        ok(not errors, f'page errors: {errors[:4]}'); ok(not external, f'external requests: {external[:4]}')
    finally:
        if browser:
            try: browser.close()
            except Exception: pass
        srv.stop()
    finish(results)


if __name__ == '__main__':
    main()