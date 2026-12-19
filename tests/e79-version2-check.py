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
SHOTS = ROOT / '.tasks' / 'e79-version2'

def put_text(srv, fid, text, cookie):
    body = text.encode('utf-8') if isinstance(text, str) else text
    return japi(srv, 'PUT', f'/files/{fid}/content', raw=body, headers={'Content-Type':'text/plain; charset=utf-8'}, cookie=cookie)

def get_versions(srv, fid, cookie):
    st, j, _ = japi(srv, 'GET', f'/files/{fid}/versions', cookie=cookie); eq(st, 200, f'list versions {st} {j}'); return j

def main():
    from playwright.sync_api import sync_playwright
    SHOTS.mkdir(parents=True, exist_ok=True)
    srv = Server(prefix='e79v', extra_cfg={'versionMaxCount':3}); srv.start()
    errors, external = [], []; browser = None
    try:
        admin_cookie = login_cookie(srv, {'user':'admin','token':srv.token})
        editor_cookie = create_member(srv, admin_cookie, 'v-member@example.com', 'editor', 'v-member-pass-12345')
        C0 = '第一版\nline2\n'; C1 = '第二版\nline2\n'; C2 = '第二版\nline2\n第三版\n'; C3 = '第二版\nline2\n第三版\n第四版\n'
        C4 = C3 + '第五版\n'; C5 = C4 + '第六版\n'; C6 = C5 + '第七版\n'; C7 = '当前版本\n界面测试\n'
        fid = upload_bytes(srv, '设计稿.txt', C0, cookie=admin_cookie, mime='text/plain', kind='text')
        STATE['fid'] = fid
        st, j, _ = put_text(srv, fid, C1, admin_cookie); eq(st, 200, f'put C1 {st} {j}')
        s1 = (j.get('version') or {}).get('id'); ok(s1, f'C1 snapshot {j}')
        st, j, _ = put_text(srv, fid, C2, admin_cookie); eq(st, 200, 'put C2'); s2 = (j.get('version') or {}).get('id'); ok(s2 and s2 != s1, 'C2 snapshot')
        st, j, _ = put_text(srv, fid, C3, admin_cookie); eq(st, 200, 'put C3'); s3 = (j.get('version') or {}).get('id'); ok(s3 and s3 not in (s1, s2), 'C3 snapshot')
        STATE.update({'s1':s1,'s2':s2,'s3':s3})

        def list_and_meta():
            d = get_versions(srv, fid, admin_cookie)
            eq([v['id'] for v in d['versions']], [s3, s2, s1], 'versions newest first')
            eq(d['totalBytes'], len(C2.encode()) + len(C1.encode()) + len(C0.encode()), 'totalBytes sum')
            eq(d['current']['size'], len(C3.encode()), 'current size')
            ok(all(v.get('note') == '' and v.get('tags') == [] and v.get('pinned') is False for v in d['versions']), 'new versions default note/tags/pinned')
            ok(d['enabled'] is True and d['globalMax'] == 3, f'enabled/globalMax {d.get("enabled")} {d.get("globalMax")}')
            # 部分更新 note/tags/pinned，清洗标签（去重、最多4、每个≤16字）
            st, j, _ = japi(srv, 'PATCH', f'/files/{fid}/versions/{s1}', {'note':'  初稿存档  ','tags':['终稿','客户确认','终稿','12345678901234567890','第四条','第五条'],'pinned':True}, cookie=admin_cookie)
            eq(st, 200, f'patch meta {st} {j}'); v = j['version']; eq(v['note'], '初稿存档', 'note trimmed'); eq(v['tags'], ['终稿','客户确认','1234567890123456','第四条'], 'tags cleaned'); eq(v['pinned'], True, 'pinned true')
            # 只更新 tags 保留 note/pinned
            st, j, _ = japi(srv, 'PATCH', f'/files/{fid}/versions/{s1}', {'tags':['仅改标签']}, cookie=admin_cookie); eq(st, 200, 'patch tags only'); eq(j['version']['tags'], ['仅改标签'], 'tags replaced'); eq(j['version']['note'], '初稿存档', 'note retained'); eq(j['version']['pinned'], True, 'pinned retained')
            st, j, _ = japi(srv, 'PATCH', f'/files/{fid}/versions/{s1}', {'note':'初稿 · 已确认'}, cookie=admin_cookie); eq(st, 200, 'patch note only'); eq(j['version']['note'], '初稿 · 已确认', 'note updated'); eq(j['version']['tags'], ['仅改标签'], 'tags retained'); eq(j['version']['pinned'], True, 'pinned retained')
            # 仅更新 pinned
            st, j, _ = japi(srv, 'PATCH', f'/files/{fid}/versions/{s2}', {'pinned':True}, cookie=admin_cookie); eq(st, 200, 'pin s2'); eq(j['version']['pinned'], True, 's2 pinned'); eq(j['version']['note'], '', 's2 note kept empty')
            st, j, _ = japi(srv, 'PATCH', f'/files/{fid}/versions/{s2}', {'pinned':False}, cookie=admin_cookie); eq(j['version']['pinned'], False, 's2 unpin')
            # 非法输入与权限
            st, j, _ = japi(srv, 'PATCH', f'/files/{fid}/versions/{s1}', {'tags':'not-array'}, cookie=admin_cookie); eq(st, 400, 'non-array tags 400'); eq(j.get('code'), 'VERSION_BAD_TAGS', 'bad tags code')
            eq(japi(srv, 'PATCH', f'/files/{fid}/versions/{s1}', {}, cookie=admin_cookie)[0], 400, 'empty patch 400')
            eq(japi(srv, 'PATCH', f'/files/{fid}/versions/nope', {'note':'x'}, cookie=admin_cookie)[0], 404, 'unknown version 404')
            eq(japi(srv, 'PATCH', f'/files/{fid}/versions/{s1}', {'note':'越权'}, cookie=editor_cookie)[0], 404, 'member cannot patch version')
            # 列表带回 tags/pinned/note
            d = get_versions(srv, fid, admin_cookie); row = next(v for v in d['versions'] if v['id'] == s1)
            eq(row['tags'], ['仅改标签'], 'list returns tags'); eq(row['pinned'], True, 'list returns pinned'); eq(row['note'], '初稿 · 已确认', 'list returns note')
        test('版本列表与元数据：note/tags/pinned 部分更新、标签清洗（去重/上限4/截断16）、非法标签与越权拒绝', list_and_meta)

        def diff_checks():
            st, j, _ = japi(srv, 'GET', f'/files/{fid}/versions/diff?from={s1}&to={s3}', cookie=admin_cookie)
            eq(st, 200, f'diff hist-hist {st} {j}'); ok(j.get('ok'), 'diff ok'); eq(j['from']['ref'], s1, 'from ref'); eq(j['to']['ref'], s3, 'to ref')
            eq(j.get('removed'), 1, f"removed count {j.get('removed')} lines={j.get('lines')}")
            eq(j.get('added'), 2, f"added count {j.get('added')}"); eq(j.get('truncated'), False, 'not truncated')
            lines = j.get('lines') or []; minus = [l['text'] for l in lines if l.get('t') == '-']; plus = [l['text'] for l in lines if l.get('t') == '+']
            eq(minus, ['第一版'], 'removed line'); eq(plus, ['第二版','第三版'], 'added lines'); ok(any(l.get('t') == ' ' and l.get('text') == 'line2' for l in lines), 'context line')
            # 历史 → 当前
            st, j, _ = japi(srv, 'GET', f'/files/{fid}/versions/diff?from={s3}&to=current', cookie=admin_cookie); eq(st, 200, 'diff hist-current')
            eq(j['from']['ref'], s3, 'from s3'); eq(j['to']['ref'], 'current', 'to current'); eq(j.get('added'), 1, 'one added'); eq(j.get('removed'), 0, 'none removed')
            ok(any(l.get('t') == '+' and l.get('text') == '第四版' for l in j.get('lines') or []), 'added 第四版')
            # 当前 → 历史（反向）
            st, j, _ = japi(srv, 'GET', f'/files/{fid}/versions/diff?from=current&to={s1}', cookie=admin_cookie); eq(st, 200, 'diff current-hist')
            ok(j.get('removed', 0) >= 1 and j.get('added', 0) >= 1, f'reverse diff counts {j.get("added")}/{j.get("removed")}')
            # 相同版本
            st, j, _ = japi(srv, 'GET', f'/files/{fid}/versions/diff?from={s1}&to={s1}', cookie=admin_cookie); eq(st, 200, 'diff same'); eq(j.get('added'), 0, 'same added 0'); eq(j.get('removed'), 0, 'same removed 0')
            # 默认 from/to = current
            st, j, _ = japi(srv, 'GET', f'/files/{fid}/versions/diff', cookie=admin_cookie); eq(st, 200, 'diff defaults'); eq(j['from']['ref'], 'current', 'default from current'); eq(j['to']['ref'], 'current', 'default to current')
            eq(japi(srv, 'GET', f'/files/{fid}/versions/diff?from={s1}&to=nope', cookie=admin_cookie)[0], 404, 'bad ref 404')
            eq(japi(srv, 'GET', f'/files/{fid}/versions/diff?from={s1}&to=current', cookie=editor_cookie)[0], 404, 'member diff 404')
            eq(japi(srv, 'GET', f'/files/f-not-exist/versions/diff')[0], 401, 'anonymous diff 401')
        test('任意版本对比：历史↔历史、历史↔当前、反向与相同版本、默认 current、无效引用/成员隔离', diff_checks)

        def batch_checks():
            st, j, _ = japi(srv, 'POST', f'/files/{fid}/versions/batch', {'action':'pin','ids':[s1,s2]}, cookie=admin_cookie); eq(st, 200, f'batch pin {st} {j}')
            eq(j.get('affected'), 2, 'pin affected 2'); eq(j.get('action'), 'pin', 'action pin'); rows = {v['id']:v for v in j['versions']}
            ok(rows[s1]['pinned'] and rows[s2]['pinned'] and not rows[s3]['pinned'], 'pins applied')
            st, j, _ = japi(srv, 'POST', f'/files/{fid}/versions/batch', {'action':'tag','ids':[s1,s2],'tags':['发布','候选','发布','12345678901234567890','第四']}, cookie=admin_cookie); eq(st, 200, f'batch tag {st} {j}')
            eq(j.get('affected'), 2, 'tag affected 2'); eq(j.get('tags'), ['发布','候选','1234567890123456','第四'], 'batch tags cleaned'); rows = {v['id']:v for v in j['versions']}
            ok(rows[s1]['tags'] == j['tags'] and rows[s2]['tags'] == j['tags'] and rows[s3]['tags'] == [], 'tags applied to selected only')
            st, j, _ = japi(srv, 'POST', f'/files/{fid}/versions/batch', {'action':'unpin','ids':[s2]}, cookie=admin_cookie); eq(st, 200, f'batch unpin {st} {j}'); rows = {v['id']:v for v in j['versions']}
            ok(rows[s1]['pinned'] and not rows[s2]['pinned'], 'unpin selected only')
            # 重新 pin s2，供后续保留策略跳过测试
            st, j, _ = japi(srv, 'POST', f'/files/{fid}/versions/batch', {'action':'pin','ids':[s2]}, cookie=admin_cookie); eq(st, 200, 're-pin s2')
            # 非法输入/权限
            st, j, _ = japi(srv, 'POST', f'/files/{fid}/versions/batch', {'action':'explode','ids':[s1]}, cookie=admin_cookie); eq(st, 400, 'bad action 400'); eq(j.get('code'), 'VERSION_BAD_ACTION', 'bad action code')
            st, j, _ = japi(srv, 'POST', f'/files/{fid}/versions/batch', {'action':'pin','ids':[]}, cookie=admin_cookie); eq(st, 400, 'empty ids 400'); eq(j.get('code'), 'VERSION_NO_IDS', 'empty ids code')
            eq(japi(srv, 'POST', f'/files/{fid}/versions/batch', {'action':'tag','ids':[s1],'tags':'x'}, cookie=admin_cookie)[0], 400, 'batch tag non-array 400')
            eq(japi(srv, 'POST', f'/files/{fid}/versions/batch', {'action':'pin','ids':['nope']}, cookie=admin_cookie)[0], 404, 'unknown ids 404')
            eq(japi(srv, 'POST', f'/files/{fid}/versions/batch', {'action':'pin','ids':[s1]}, cookie=editor_cookie)[0], 404, 'member batch 404')
            # 超过 50 个 id 去重截断不报错（用重复存在的 id，去重为 1）
            st, j, _ = japi(srv, 'POST', f'/files/{fid}/versions/batch', {'action':'pin','ids':[s1]*60}, cookie=admin_cookie); eq(st, 200, 'dedupe ids ok'); eq(j.get('affected'), 1, 'deduped one')
        test('版本批量管理：批量打标/锁定/解锁与清洗、非法动作/空选/非数组标签/未知版本/成员越权拒绝', batch_checks)

        def pin_retention_and_restore():
            # 当前已有 s1(pinned), s2(pinned), s3(unpinned)；maxCount=3 按“未锁定版本数”计
            st, j, _ = put_text(srv, fid, C4, admin_cookie); eq(st, 200, 'put C4'); s4 = (j.get('version') or {}).get('id'); ok(s4, 's4 snapshot')
            st, j, _ = put_text(srv, fid, C5, admin_cookie); eq(st, 200, 'put C5'); s5 = (j.get('version') or {}).get('id'); ok(s5, 's5 snapshot')
            st, j, _ = put_text(srv, fid, C6, admin_cookie); eq(st, 200, 'put C6'); s6 = (j.get('version') or {}).get('id'); ok(s6, 's6 snapshot')
            d = get_versions(srv, fid, admin_cookie); ids = [v['id'] for v in d['versions']]; STATE['after_growth'] = ids
            ok(s1 in ids and s2 in ids, f'pinned oldest versions survive trim despite newer unpinned: {ids}')
            ok(s6 in ids and s5 in ids and s4 in ids, f'kept unpinned versions {ids}')
            ok(s3 not in ids, f'oldest unpinned s3 dropped first while pinned skipped: {ids}')
            eq(len(ids), 5, f'2 pinned + 3 unpinned remain {ids}')
            rows = {v['id']:v for v in d['versions']}; ok(rows[s1]['pinned'] and rows[s2]['pinned'], 'still pinned')
            # 保留策略 maxCount=2：未锁定版本从 3 降到 2，锁定版本不删
            st, j, _ = japi(srv, 'POST', f'/files/{fid}/versions/policy', {'maxCount':2,'maxDays':0}, cookie=admin_cookie); eq(st, 200, f'policy maxCount 2 {st} {j}'); eq(j['policy']['maxCount'], 2, 'policy saved')
            d = get_versions(srv, fid, admin_cookie); ids = [v['id'] for v in d['versions']]
            ok(s1 in ids and s2 in ids, f'policy keeps pinned {ids}'); ok(s6 in ids and s5 in ids, f'policy keeps 2 newest unpinned {ids}'); ok(s4 not in ids, f'policy drops oldest unpinned s4 {ids}'); eq(len(ids), 4, f'policy total {ids}')
            # 重置策略并测试手动 prune 幂等（无超限）
            st, j, _ = japi(srv, 'POST', f'/files/{fid}/versions/policy', {'maxCount':0,'maxDays':0}, cookie=admin_cookie); eq(st, 200, 'policy reset')
            st, j, _ = japi(srv, 'POST', f'/files/{fid}/versions/prune', {}, cookie=admin_cookie); eq(st, 200, 'prune'); eq(j['pruned']['removed'], 0, 'prune no-op under limit')
            # 还原 s1（内容 C0）：当前 C6 会先快照
            st, before, _ = japi(srv, 'GET', f'/files/{fid}/versions', cookie=admin_cookie); before_ids = {v['id'] for v in before['versions']}
            st, j, _ = japi(srv, 'POST', f'/files/{fid}/versions/{s1}/restore', {}, cookie=admin_cookie); eq(st, 200, f'restore {st} {j}')
            eq(j.get('restoredVersion'), s1, 'restoredVersion returned'); eq(j['item']['size'], len(C0.encode()), 'restored size'); ok(j['item'].get('hasContent'), 'restored hasContent')
            after = j.get('versions') or []; new_snaps = [v for v in after if v['id'] not in before_ids]
            ok(len(new_snaps) == 1 and new_snaps[0]['size'] == len(C6.encode()), f'previous current snapshotted before restore {new_snaps} before={before_ids}')
            st, raw, _ = http(srv, 'GET', f'/files/{fid}/content', cookie=admin_cookie); eq(st, 200, 'get restored content'); eq(raw.decode('utf-8'), C0, 'current content is C0 after restore')
            ok(any(v['id'] == s1 for v in after), 'restored version still present')
            # 还原权限与无效版本
            eq(japi(srv, 'POST', f'/files/{fid}/versions/{s1}/restore', {}, cookie=editor_cookie)[0], 404, 'member restore 404')
            eq(japi(srv, 'POST', f'/files/{fid}/versions/nope/restore', {}, cookie=admin_cookie)[0], 404, 'unknown restore version 404')
            # 旧单条删除接口仍兼容；新批量删除与旧 DELETE 都保留
            st, j, _ = japi(srv, 'POST', f'/files/{fid}/versions/batch', {'action':'tag','ids':[s1,s2],'tags':['归档','已确认']}, cookie=admin_cookie); eq(st, 200, 'batch retag pinned')
            # 审计/活动：版本元数据与批量操作写入活动流
            st, act, _ = japi(srv, 'GET', f'/activity?itemId={fid}&limit=100', cookie=admin_cookie); eq(st, 200, f'activity {st}')
            types = {e.get('type') for e in (act.get('items') or [])}; ok('version_note' in types and 'version_batch' in types and 'version_restore' in types, f'activity types include version note/batch/restore: {types}')
            # 审计日志落盘：版本元数据/批量/策略/清理/还原均记录，且记录归属 admin
            audit_path = srv.data / 'audit.log'; ok(audit_path.exists(), 'audit.log exists')
            audit_rows = []
            for line in audit_path.read_text(encoding='utf-8').splitlines():
                line = line.strip()
                if not line: continue
                try: audit_rows.append(json.loads(line))
                except Exception: pass
            methods = [r.get('method') for r in audit_rows]
            for m in ('VERSION_META', 'VERSION_BATCH', 'VERSION_POLICY', 'VERSION_PRUNE'):
                hits = [r for r in audit_rows if r.get('method') == m]
                ok(hits, f'audit log has {m}'); ok(any(r.get('owner') == 'admin' or r.get('actor') == 'admin' for r in hits), f'audit {m} attributed to admin')
            batch_actions = {r.get('action') for r in audit_rows if r.get('method') == 'VERSION_BATCH'}
            ok({'pin','unpin','tag'} <= batch_actions, f'audit VERSION_BATCH covers pin/unpin/tag: {batch_actions}')
        test('保留策略跳过锁定版本、策略收紧与手动清理、还原前自动快照且恢复旧内容、旧接口兼容、活动记录', pin_retention_and_restore)

        # ── 浏览器：保留 E62 旧版本 UI + E79 版本时光机 ──
        # 让当前内容与历史版本明显不同，供 UI 对比
        st, j, _ = put_text(srv, fid, C7, admin_cookie); eq(st, 200, f'pre-ui put C7 {st} {j}')
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox','--disable-dev-shm-usage'])
            ctx = browser.new_context(viewport={'width':1280,'height':900}); attach_errors(ctx, errors, external, 'v-desktop', srv.base); add_cookie(ctx, srv.base, admin_cookie)
            page = ctx.new_page(); page.goto(srv.base + '/', wait_until='domcontentloaded')
            page.wait_for_function("() => window.__E79Version && Array.isArray(DB) && DB.length > 0 && window.YUNSHU_ME", timeout=20000)
            page.evaluate("(id) => { state.detail = id; state.drawerMode = 'detail'; renderDrawer(); }", fid)
            page.wait_for_selector('#e62VerTools .e62-ver-head .acts', timeout=12000)
            # 旧 E62 工具条与历史行仍存在
            ok(page.locator('#e62VerTools [data-e62-ver-act="policy"]').count() == 1 and page.locator('#e62VerTools [data-e62-ver-act="prune"]').count() == 1, 'E62 legacy version tools intact')
            page.wait_for_selector('#e79VersionBtn', timeout=10000)
            ok(page.locator('#drawerVers [data-e62-ver-row]').count() >= 2, 'E62 legacy version rows intact')
            btntxt = page.locator('#e79VersionBtn').inner_text(); ok('版本时光机' in btntxt, f'button label {btntxt}')
            page.click('#e79VersionBtn'); page.wait_for_selector('#e79Version'); page.wait_for_function("() => window.__E79Version.state().versions.length >= 3 && window.__E79Version.state().current", timeout=10000); page.wait_for_timeout(300)
            vs = page.evaluate("() => window.__E79Version.state()")
            ids_before = [v['id'] for v in vs['versions']]; STATE['ui_ids_before'] = ids_before
            stats = page.locator('#e79vStats').inner_text(); ok(str(len(ids_before)) in stats and '历史版本数' in stats and '已锁定版本' in stats, f'stats panel {stats}')
            ok(page.locator('#e79vFrom option').count() == len(ids_before) + 1 and page.locator('#e79vTo option').count() == len(ids_before) + 1, 'diff selects include current + all versions')
            ok(page.locator('#e79vTimeline .e79v-item').count() == len(ids_before), 'timeline row count')
            # UI 任意版本对比：最早版本 → 当前
            oldest = ids_before[-1]
            page.select_option('#e79vFrom', oldest); page.select_option('#e79vTo', 'current'); page.click('[data-e79v-act="run-diff"]')
            page.wait_for_selector('#e79vDiffResult', timeout=10000); page.wait_for_timeout(200)
            dtxt = page.locator('#e79vDiffResult').inner_text(); ok('当前版本' in dtxt and '第一版' in dtxt and '当前版本' in dtxt, f'diff result rendered {dtxt[:200]}')
            ok(page.locator('#e79vDiffResult .e79v-dl.e79v-del').count() >= 1 and page.locator('#e79vDiffResult .e79v-dl.e79v-add').count() >= 1, 'diff add/del lines rendered')
            page.screenshot(path=str(SHOTS / 'desktop-timemachine-diff.png'))
            # 单条编辑：备注/标签/锁定
            first_row = page.locator('#e79vTimeline .e79v-item').first; first_id = first_row.get_attribute('data-e79v-row')
            first_row.locator('[data-e79v-act="edit"]').click(); page.wait_for_selector('#e79vEditNote')
            page.fill('#e79vEditNote', '界面备注 E79'); page.fill('#e79vEditTags', '界面标签，E79，界面标签'); page.check('#e79vEditPinned'); page.click('[data-e79v-act="meta-save"]')
            page.wait_for_function("() => { const m = document.getElementById('e79vMsg'); return m && !m.hidden && m.textContent.includes('版本信息已保存'); }", timeout=8000); page.wait_for_timeout(200)
            rowtxt = page.locator(f'[data-e79v-row="{first_id}"]').inner_text(); ok('界面备注 E79' in rowtxt and '#界面标签' in rowtxt and '#E79' in rowtxt and '已锁定' in rowtxt, f'row shows edited meta {rowtxt[:220]}')
            st, chk, _ = japi(srv, 'GET', f'/files/{fid}/versions', cookie=admin_cookie); vrow = next(v for v in chk['versions'] if v['id'] == first_id); eq(vrow['note'], '界面备注 E79', 'UI note persisted'); eq(vrow['tags'], ['界面标签','E79'], 'UI tags persisted'); eq(vrow['pinned'], True, 'UI pinned persisted')
            # 批量打标
            page.locator(f'[data-e79v-select="{first_id}"]').check(); page.wait_for_timeout(100)
            page.fill('#e79vBatchTagsInput', '批量UI，E79'); page.click('[data-e79v-act="batch-tag"]')
            page.wait_for_function("() => { const m = document.getElementById('e79vMsg'); return m && !m.hidden && m.textContent.includes('设置标签'); }", timeout=8000); page.wait_for_timeout(200)
            rowtxt = page.locator(f'[data-e79v-row="{first_id}"]').inner_text(); ok('#批量UI' in rowtxt and '#界面标签' not in rowtxt, f'batch tag visible {rowtxt[:200]}')
            # 批量锁定 / 解锁（选第二行）
            second_id = ids_before[1]; page.locator(f'[data-e79v-select="{second_id}"]').check(); page.wait_for_timeout(100); page.click('[data-e79v-act="batch-pin"]')
            page.wait_for_function("() => { const m = document.getElementById('e79vMsg'); return m && !m.hidden && m.textContent.includes('已锁定'); }", timeout=8000); page.wait_for_timeout(200)
            st, chk, _ = japi(srv, 'GET', f'/files/{fid}/versions', cookie=admin_cookie); eq(next(v for v in chk['versions'] if v['id'] == second_id)['pinned'], True, 'batch pin persisted')
            page.locator(f'[data-e79v-select="{second_id}"]').check(); page.wait_for_timeout(100); page.click('[data-e79v-act="batch-unpin"]')
            page.wait_for_function("() => { const m = document.getElementById('e79vMsg'); return m && !m.hidden && m.textContent.includes('解除锁定'); }", timeout=8000); page.wait_for_timeout(200)
            st, chk, _ = japi(srv, 'GET', f'/files/{fid}/versions', cookie=admin_cookie); eq(next(v for v in chk['versions'] if v['id'] == second_id)['pinned'], False, 'batch unpin persisted')
            # 单条还原（选最早的 s1 行，内容应为 C0）
            page.on('dialog', lambda d: d.accept())
            page.locator(f'[data-e79v-row="{oldest}"] [data-e79v-act="restore"]').click()
            page.wait_for_function("() => { const m = document.getElementById('e79vMsg'); return m && !m.hidden && m.textContent.includes('已还原'); }", timeout=10000); page.wait_for_timeout(400)
            st, raw, _ = http(srv, 'GET', f'/files/{fid}/content', cookie=admin_cookie); eq(raw.decode('utf-8'), C0, 'UI restore changed file content')
            # 批量删除（选第一行）
            page.wait_for_function("() => window.__E79Version.state().loading === false", timeout=8000)
            before_n = page.evaluate("() => window.__E79Version.state().versions.length")
            page.locator(f'[data-e79v-select="{first_id}"]').check(); page.wait_for_timeout(100); page.click('[data-e79v-act="batch-delete"]')
            page.wait_for_function("(n) => { const st = window.__E79Version.state(); return st.loading === false && st.versions.length === n - 1; }", arg=before_n, timeout=10000); page.wait_for_timeout(300)
            ok(page.locator(f'[data-e79v-row="{first_id}"]').count() == 0, 'batch delete removed row')
            # 时间线截图（滚动到底部展示时间线卡片与标签）
            page.locator('#e79VersionBody').evaluate('(el) => { el.scrollTop = el.scrollHeight; }'); page.wait_for_timeout(250)
            page.screenshot(path=str(SHOTS / 'desktop-timemachine.png'))
            # 英文
            page.evaluate("() => { document.documentElement.setAttribute('data-ys-lang','en'); document.documentElement.dataset.ysLang='en'; window.dispatchEvent(new CustomEvent('ys:langchange')); }")
            page.wait_for_function("() => document.getElementById('e79VersionTitle').textContent.includes('Version time machine')", timeout=5000); page.wait_for_timeout(200)
            ok('Time machine' in page.locator('#e79VersionBtnLabel').inner_text(), 'button English label')
            ok(page.locator('#e79vTimeSec').inner_text().find('Version timeline') >= 0, 'English timeline heading')
            page.locator('#e79VersionBody').evaluate('(el) => { el.scrollTop = 0; }'); page.wait_for_timeout(200)
            page.screenshot(path=str(SHOTS / 'desktop-timemachine-en.png'))
            ctx.close()
            # 手机布局
            mctx = browser.new_context(viewport={'width':390,'height':844}, is_mobile=True, has_touch=True); attach_errors(mctx, errors, external, 'v-mobile', srv.base); add_cookie(mctx, srv.base, admin_cookie)
            mp = mctx.new_page(); mp.goto(srv.base + '/', wait_until='domcontentloaded'); mp.wait_for_function("() => window.__E79Version && window.YUNSHU_ME", timeout=20000)
            mp.evaluate("(id) => window.__E79Version.open(id, '设计稿.txt')", fid); mp.wait_for_selector('#e79Version'); mp.wait_for_function("() => window.__E79Version.state().versions.length >= 2 && window.__E79Version.state().loading === false", timeout=10000); mp.wait_for_timeout(300)
            dims = mp.evaluate("""() => { const m = document.querySelector('#e79Version .e79v-modal').getBoundingClientRect(); const b = document.getElementById('e79VersionBody'); const stCard = document.querySelector('#e79vStats .e79v-stat').getBoundingClientRect(); return {vw:window.innerWidth, sw:document.documentElement.scrollWidth, m:{x:m.x,w:m.width,h:m.height}, bodySW:b.scrollWidth, bodyCW:b.clientWidth, statRight:stCard.right}; }""")
            ok(dims['sw'] <= dims['vw'] + 1, f'mobile page no horizontal overflow {dims}'); ok(dims['m']['x'] >= -1 and dims['m']['w'] <= dims['vw'] + 1, f'mobile modal fits viewport {dims}'); ok(dims['bodySW'] <= dims['bodyCW'] + 1, f'mobile modal body no horizontal scroll {dims}'); ok(dims['statRight'] <= dims['vw'] + 1, f'mobile stats fit {dims}')
            mp.screenshot(path=str(SHOTS / 'mobile-timemachine.png')); mctx.close(); browser.close(); browser = None

        def frontend_clean():
            ok(not errors, 'console/page errors: ' + '; '.join(errors[:6]))
            ok(not external, 'external requests: ' + '; '.join(external[:6]))
        test('前端版本时光机 2.0：E62 旧面板保留、入口按钮、统计/选择器/时间线、任意版本对比、单条备注标签锁定、批量打标/锁定/解锁/删除、还原、英文与手机适配、无错误/外部请求', frontend_clean)
    finally:
        if browser: browser.close()
        srv.stop()

if __name__ == '__main__':
    main(); finish(results)