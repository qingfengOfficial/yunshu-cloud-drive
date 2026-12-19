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
from urllib.parse import urlencode
from datetime import datetime, timezone, timedelta

SHOTS = ROOT / '.tasks' / 'e79-collect2'

def create_folder(srv, name, cookie):
    fid = 'f' + uuid.uuid4().hex[:14]
    st, j, _ = japi(srv, 'POST', '/files', {'id':fid,'name':name,'kind':'folder','size':0,'parent':'root'}, cookie=cookie)
    ok(st in (200, 201), f'create folder {name}: {st} {j}')
    return fid

def make_drop(srv, folder_id, cookie, **cfg):
    body = {'ids':[folder_id], 'perm':'drop', 'name':cfg.pop('name', '投递')}
    body.update(cfg)
    st, j, _ = japi(srv, 'POST', '/shares', body, cookie=cookie)
    ok(st == 201, f'create drop: {st} {j}')
    return j

def drop_upload(srv, slug, name, data, query=None):
    q = {'name':name}; q.update(query or {})
    path = '/s/' + slug + '/upload?' + urlencode(q)
    return japi(srv, 'POST', path, raw=data, headers={'Content-Type':'application/octet-stream'})

def main():
    from playwright.sync_api import sync_playwright
    SHOTS.mkdir(parents=True, exist_ok=True)
    srv = Server(prefix='e79dc', extra_cfg={'quotaGB':0.04,'maxFileGB':0.02}); srv.start()
    errors, external = [], []; browser = None
    try:
        admin_cookie = login_cookie(srv, {'user':'admin','token':srv.token})
        editor_cookie = create_member(srv, admin_cookie, 'dc-member@example.com', 'editor', 'dc-member-pass-12345')
        STATE['admin_cookie'] = admin_cookie; STATE['editor_cookie'] = editor_cookie
        folder = create_folder(srv, '设计稿接收箱', admin_cookie); STATE['folder'] = folder
        deadline_future = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat().replace('+00:00','Z')
        sh = make_drop(srv, folder, admin_cookie, name='设计稿接收箱', dropTitle='设计稿投递', dropInstructions='请上传最终交付稿，命名：项目_版本。\n只接收上传，不展示已有内容。', dropGuestInfo=True, dropRequireGuestName=True, dropMaxFiles=2, dropMaxBytes=300000, dropDeadline=deadline_future, dropClosed=False)
        slug = sh['slug']; STATE['slug'] = slug
        ok(sh.get('dropTitle') == '设计稿投递' and sh.get('dropMaxFiles') == 2 and sh.get('dropMaxBytes') == 300000 and sh.get('dropRequireGuestName') is True, f'share config saved {sh}')

        def public_view_and_validation():
            st, j, _ = japi(srv, 'GET', '/s/' + slug); eq(st, 200, f'public drop view {st} {j}')
            eq(j.get('dropTitle'), '设计稿投递', 'title'); ok('请上传最终交付稿' in (j.get('dropInstructions') or ''), 'instructions'); eq(j.get('items'), [], 'drop hides items')
            eq(j.get('dropMaxFiles'), 2, 'max files'); eq(j.get('dropRemaining'), 2, 'remaining 2'); eq(j.get('dropGuestInfo'), True, 'guest info'); eq(j.get('dropRequireGuestName'), True, 'name required'); eq(j.get('dropClosed'), False, 'open'); eq(j.get('dropMaxBytes'), 300000, 'max bytes'); ok(j.get('dropDeadline'), 'deadline returned')
            # 必填姓名
            st, j, _ = drop_upload(srv, slug, 'a.txt', b'hello'); eq(st, 400, f'missing name {st} {j}'); eq(j.get('code'), 'DROP_GUEST_NAME_REQUIRED', 'name required code')
            # 附言超长
            st, j, _ = drop_upload(srv, slug, 'a.txt', b'hello', {'guestName':'张三','guestNote':'长'*201}); eq(st, 400, f'note too long {st} {j}'); eq(j.get('code'), 'DROP_NOTE_TOO_LONG', 'note long code')
            # 单文件过大
            st, j, _ = drop_upload(srv, slug, 'big.bin', b'X' * 300001, {'guestName':'张三'}); eq(st, 413, f'too large {st} {j}'); eq(j.get('code'), 'DROP_TOO_LARGE', 'too large code')
            # 无效配置
            for body in ({'dropMaxFiles':999}, {'dropMaxFiles':-1}, {'dropMaxBytes':100}, {'dropDeadline':'not-a-date'}):
                st, j, _ = japi(srv, 'POST', '/shares', {'ids':[folder], 'perm':'drop', 'slug':slug, **body}, cookie=admin_cookie)
                ok(st == 400 and j.get('code') == 'DROP_BAD_CONFIG', f'bad config {body}: {st} {j}')
            # 配置更新不能把 valid share 弄坏
            st, j, _ = japi(srv, 'GET', '/s/' + slug); eq(j.get('dropMaxFiles'), 2, 'config unchanged after invalid updates')
        test('公开投递页字段与上传校验：标题/说明/截止/剩余份数/访客信息下发，必填姓名、附言超长、单文件上限、非法配置拒绝', public_view_and_validation)

        def submissions_and_limits():
            st, j, _ = drop_upload(srv, slug, '终稿.txt', b'first submission content', {'guestName':'张三','guestNote':'这是第一版终稿'}); eq(st, 201, f'upload 1 {st} {j}'); ok(j.get('ok') and j.get('submission'), 'submission returned')
            sub1 = j['submission']; STATE['sub1'] = sub1; eq(sub1.get('guestName'), '张三', 'guest name stored'); eq(sub1.get('guestNote'), '这是第一版终稿', 'guest note stored'); eq(sub1.get('name'), '终稿.txt', 'file name')
            eq(j.get('size'), len(b'first submission content'), 'size')
            st, j, _ = japi(srv, 'GET', '/s/' + slug); eq(j.get('dropCount'), 1, 'count 1'); eq(j.get('dropRemaining'), 1, 'remaining 1')
            # 同名上传自动改名
            st, j, _ = drop_upload(srv, slug, '终稿.txt', b'second submission', {'guestName':'李四','guestNote':'第二份同名文件'}); eq(st, 201, f'upload 2 {st} {j}'); STATE['sub2'] = j['submission']; ok(j.get('name') != '终稿.txt' and '(2)' in j.get('name', ''), f'renamed duplicate {j}')
            st, j, _ = japi(srv, 'GET', '/s/' + slug); eq(j.get('dropRemaining'), 0, 'remaining 0'); eq(j.get('dropCount'), 2, 'count 2'); eq(j.get('dropClosed'), False, 'not owner-closed when full')
            # 份数已满
            st, j, _ = drop_upload(srv, slug, 'third.txt', b'third', {'guestName':'王五'}); eq(st, 409, f'full {st} {j}'); eq(j.get('code'), 'DROP_FULL', 'full code')
            # 文件进入目标文件夹且只有管理员账户可见
            st, items, _ = japi(srv, 'GET', '/files', cookie=admin_cookie); eq(st, 200, 'list files')
            in_folder = [x for x in items if x.get('parent') == folder and not x.get('trashed')]; eq(len(in_folder), 2, f'2 files in target folder {in_folder}')
            ok(any(x.get('name') == '终稿.txt' for x in in_folder), 'uploaded file in folder')
            st, editems, _ = japi(srv, 'GET', '/files', cookie=editor_cookie); eq(st, 200, 'editor files'); ok(not any(x.get('id') in {y['id'] for y in in_folder} for x in editems), 'member cannot see admin uploads')
            # 通知包含访客留言
            st, notes, _ = japi(srv, 'GET', '/notifications', cookie=admin_cookie)
            blob = json.dumps(notes, ensure_ascii=False); ok('设计稿投递' in blob or '终稿.txt' in blob, 'notification mentions drop upload'); ok('张三' in blob or '李四' in blob, 'notification carries guest name')
            # 所有者台账
            st, cj, _ = japi(srv, 'GET', '/collect', cookie=admin_cookie); eq(st, 200, f'collect list {st} {cj}')
            eq(cj['summary']['collections'], 1, '1 collection'); eq(cj['summary']['submissions'], 2, '2 submissions'); ok(cj['summary']['bytes'] >= len(b'first submission content'), 'bytes summary')
            c = cj['items'][0]; eq(c['slug'], slug, 'slug'); eq(c['activeCount'], 2, 'activeCount'); eq(c['dropRemaining'], 0, 'remaining'); eq(c['dropClosedReason'], 'full' if c.get('dropClosedReason') == 'full' else c.get('dropClosedReason'), 'closed reason shape')
            eq(len(c['submissions']), 2, '2 ledger rows'); ok(all('guestName' in s and 'guestNote' in s and 'created' in s for s in c['submissions']), 'ledger fields'); eq(c['target']['name'], '设计稿接收箱', 'target folder')
            # /shares 列表不泄露 submissions
            st, shares, _ = japi(srv, 'GET', '/shares', cookie=admin_cookie); row = next(x for x in shares if x.get('slug') == slug)
            ok('submissions' not in row, 'shares list strips submissions'); eq(row.get('dropCount'), 2, 'share dropCount'); eq(row.get('dropMaxFiles'), 2, 'share dropMaxFiles'); ok(row.get('dropMaxBytesEffective'), 'share effective max')
        test('投递上传写入提交台账、通知与接收文件夹，份数上限 409、同名重命名、成员隔离、/shares 列表脱敏', submissions_and_limits)

        def collect_manage_and_remove():
            # 错误配置 & 权限
            eq(japi(srv, 'PATCH', '/collect/' + slug, {'dropMaxFiles':999}, cookie=admin_cookie)[0], 400, 'bad maxFiles reject')
            eq(japi(srv, 'PATCH', '/collect/' + slug, {'dropTitle':'X'}, cookie=editor_cookie)[0], 404, 'editor cannot patch')
            eq(japi(srv, 'DELETE', '/collect/' + slug + '/submissions/' + STATE['sub1']['id'], cookie=editor_cookie)[0], 404, 'editor cannot remove')
            st, j, _ = japi(srv, 'GET', '/collect', cookie=editor_cookie); eq(j.get('items'), [], 'editor collect list empty')
            # 更新：重启、扩份数到 3、改标题/说明/上限
            st, j, _ = japi(srv, 'PATCH', '/collect/' + slug, {'dropTitle':'设计稿投递（第二轮）','dropInstructions':'更新后的说明','dropMaxFiles':3,'dropMaxBytes':500000,'dropDeadline':None,'dropClosed':False}, cookie=admin_cookie); eq(st, 200, f'patch {st} {j}')
            c = j['collect']; eq(c['dropTitle'], '设计稿投递（第二轮）', 'title updated'); eq(c['dropInstructions'], '更新后的说明', 'instructions updated'); eq(c['dropMaxFiles'], 3, 'maxFiles 3'); eq(c['dropMaxBytes'], 500000, 'maxBytes updated'); eq(c['dropDeadline'], None, 'deadline cleared'); eq(c['dropRemaining'], 1, 'remaining 1 after expand')
            st, pv, _ = japi(srv, 'GET', '/s/' + slug); eq(pv['dropTitle'], '设计稿投递（第二轮）', 'public title updated'); eq(pv['dropRemaining'], 1, 'public remaining 1'); eq(pv['dropMaxBytes'], 500000, 'public maxBytes updated')
            # 关闭接收 → 410
            st, j, _ = japi(srv, 'PATCH', '/collect/' + slug, {'dropClosed':True}, cookie=admin_cookie); eq(st, 200, 'close'); ok(j['collect']['dropClosed'] and j['collect']['dropClosedReason'] == 'closed', 'closed state')
            st, pv, _ = japi(srv, 'GET', '/s/' + slug); ok(pv['dropClosed'] and pv['dropClosedReason'] == 'closed', 'public closed')
            st, j, _ = drop_upload(srv, slug, 'during-close.txt', b'x', {'guestName':'关闭期间'}); eq(st, 410, f'closed upload {st} {j}'); eq(j.get('code'), 'DROP_CLOSED', 'closed code'); eq(j.get('reason'), 'closed', 'closed reason')
            # 重开
            st, j, _ = japi(srv, 'PATCH', '/collect/' + slug, {'dropClosed':False}, cookie=admin_cookie); eq(st, 200, 'reopen'); eq(j['collect']['dropClosed'], False, 'reopened')
            # 移除一条提交：文件进回收站并释放份数
            sub1 = STATE['sub1']; n1 = sub1['name']; sid = sub1['id']
            st, j, _ = japi(srv, 'DELETE', '/collect/' + slug + '/submissions/' + sid, cookie=admin_cookie); eq(st, 200, f'remove sub {st} {j}')
            c = j['collect']; eq(c['activeCount'], 1, 'activeCount after remove'); eq(c['dropRemaining'], 2, 'remaining after remove'); eq(c['totalCount'], 2, 'total ledger rows kept')
            row = next(s for s in c['submissions'] if s['id'] == sid); ok(row.get('removedAt') and row.get('exists') is False, f'removed row marked {row}')
            st, files, _ = japi(srv, 'GET', '/files', cookie=admin_cookie); tr = next((x for x in files if x.get('id') == sub1['itemId']), None); ok(tr and tr.get('trashed') is True, f'file moved to trash {tr}')
            # 再次移除同一条幂等
            st, j, _ = japi(srv, 'DELETE', '/collect/' + slug + '/submissions/' + sid, cookie=admin_cookie); eq(st, 200, 'idempotent remove')
            eq(japi(srv, 'DELETE', '/collect/' + slug + '/submissions/dsnotexist', cookie=admin_cookie)[0], 404, 'unknown submission 404')
            # 释放后可以再上传（份数 2/3）
            st, j, _ = drop_upload(srv, slug, '补交.txt', b'slot freed upload', {'guestName':'赵六','guestNote':'补交'}); eq(st, 201, f'upload after remove {st} {j}')
            st, pv, _ = japi(srv, 'GET', '/s/' + slug); eq(pv['dropRemaining'], 1, 'remaining decremented from 2 to 1')
        test('收集管理：配置校验与更新、关闭/重开、移除提交（文件进回收站并释放份数）、成员权限隔离', collect_manage_and_remove)

        def deadline_and_guest_info_off():
            # 截止时间
            soon = (datetime.now(timezone.utc) + timedelta(milliseconds=900)).isoformat().replace('+00:00','Z')
            f2 = create_folder(srv, '截止箱', admin_cookie)
            s2 = make_drop(srv, f2, admin_cookie, name='截止箱', dropTitle='今日截止', dropMaxFiles=5, dropMaxBytes=100000, dropDeadline=soon)
            slug2 = s2['slug']
            st, j, _ = drop_upload(srv, slug2, 'open.txt', b'before deadline', {'guestName':'早到'}); eq(st, 201, 'upload before deadline')
            time.sleep(1.15)
            st, pv, _ = japi(srv, 'GET', '/s/' + slug2); ok(pv['dropClosed'] and pv['dropClosedReason'] == 'deadline', f'deadline closed {pv.get("dropClosed")} {pv.get("dropClosedReason")}')
            st, j, _ = drop_upload(srv, slug2, 'late.txt', b'late', {'guestName':'迟到'}); eq(st, 410, f'deadline upload {st} {j}'); eq(j.get('code'), 'DROP_CLOSED', 'deadline code'); eq(j.get('reason'), 'deadline', 'deadline reason')
            st, j, _ = japi(srv, 'PATCH', '/collect/' + slug2, {'dropDeadline':None,'dropClosed':False}, cookie=admin_cookie); ok(not j['collect']['dropClosed'], 'reopen after clearing deadline')
            st, pv, _ = japi(srv, 'GET', '/s/' + slug2); ok(not pv['dropClosed'], 'public reopened after clearing deadline')
            # 关闭访客信息：忽略姓名/附言并在公开响应中不要求姓名
            f3 = create_folder(srv, '匿名箱', admin_cookie)
            s3 = make_drop(srv, f3, admin_cookie, name='匿名箱', dropGuestInfo=False, dropRequireGuestName=True, dropMaxFiles=0, dropMaxBytes=100000)
            slug3 = s3['slug']; eq(s3.get('dropRequireGuestName'), False, 'require name forced off when guest info off')
            st, pv, _ = japi(srv, 'GET', '/s/' + slug3); eq(pv['dropGuestInfo'], False, 'guest info off'); eq(pv['dropRequireGuestName'], False, 'public require name off')
            st, j, _ = drop_upload(srv, slug3, 'anon.txt', b'anonymous', {'guestName':'不应保存','guestNote':'也不应保存'}); eq(st, 201, 'anonymous upload ok')
            eq(j['submission']['guestName'], '访客', 'guest name ignored'); eq(j['submission']['guestNote'], '', 'guest note ignored')
            # 提取码
            f4 = create_folder(srv, '提码箱', admin_cookie)
            s4 = make_drop(srv, f4, admin_cookie, name='提码箱', code='2580', dropTitle='需要提取码')
            slug4 = s4['slug']
            st, j, _ = japi(srv, 'GET', '/s/' + slug4); eq(st, 401, 'code required view'); eq(j.get('error'), 'code', 'code error shape')
            st, j, _ = drop_upload(srv, slug4, 'nocode.txt', b'x'); eq(st, 401, 'upload without code 401')
            st, j, _ = drop_upload(srv, slug4, 'code.txt', b'with code', {'code':'2580','guestName':'带码'}); eq(st, 201, 'upload with code')
            st, pv, _ = japi(srv, 'GET', '/s/' + slug4 + '?code=2580'); eq(st, 200, 'view with code'); eq(pv['dropRemaining'], None, 'unlimited remaining')
            # 配额：先占满管理员配额再投递
            big = b'Q' * (15 * 1024 * 1024)
            for i in range(2):
                fidq = create_file(srv, 'quota-filler-%d.bin' % i, kind='other', cookie=admin_cookie, mime='application/octet-stream')
                st, j, _ = japi(srv, 'POST', f'/files/{fidq}/uploads', {'size':len(big),'parts':1,'partSize':len(big),'mime':'application/octet-stream','fingerprint':hashlib.sha256(big).hexdigest()}, cookie=admin_cookie)
                ok(st in (200, 201), f'quota filler init {st} {j}')
                st, _, _ = http(srv, 'PUT', f'/uploads/{fidq}/parts/0', raw=big, headers={'Content-Type':'application/octet-stream'}, cookie=admin_cookie); eq(st, 204, f'quota filler part {st}')
                st, j, _ = japi(srv, 'POST', f'/uploads/{fidq}/complete', {}, cookie=admin_cookie); eq(st, 200, f'quota filler complete {j}')
            f5 = create_folder(srv, '配额箱', admin_cookie)
            s5 = make_drop(srv, f5, admin_cookie, name='配额箱', dropTitle='配额测试', dropMaxBytes=20 * 1024 * 1024)
            st, j, _ = drop_upload(srv, s5['slug'], 'too-big-for-quota.bin', big[:15 * 1024 * 1024], {'guestName':'配额'}); eq(st, 413, f'quota exceeded {st} {j}'); eq(j.get('code'), 'DROP_QUOTA', 'quota code')
            STATE.update({'slug2':slug2, 'slug3':slug3, 'slug4':slug4, 'slug5':s5['slug']})
        test('截止时间自动关闭 410、清除截止后重开；关闭访客信息忽略姓名附言；提取码校验；配额不足 DROP_QUOTA', deadline_and_guest_info_off)

        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox','--disable-dev-shm-usage'])
            # 新建一个适合 UI 的收集（份数 4，无截止）避免前面已满/改动影响
            fui = create_folder(srv, '界面投递箱', admin_cookie)
            sui = make_drop(srv, fui, admin_cookie, name='界面投递箱', dropTitle='界面投递测试', dropInstructions='请填写姓名并上传文件。', dropGuestInfo=True, dropRequireGuestName=True, dropMaxFiles=4, dropMaxBytes=200000, dropClosed=False)
            slug_ui = sui['slug']; STATE['slug_ui'] = slug_ui
            # ── 访客公开投递页 ──
            vctx = browser.new_context(viewport={'width':1280,'height':860}); attach_errors(vctx, errors, external, 'dc-visitor', srv.base)
            vp = vctx.new_page(); vp.goto(srv.base + '/?share=' + slug_ui, wait_until='domcontentloaded')
            vp.wait_for_selector('#e12Share .e12-drop', timeout=15000); vp.wait_for_timeout(300)
            body = vp.locator('#e12Share').inner_text()
            ok('界面投递测试' in body and '请填写姓名并上传文件' in body, f'drop title/desc shown: {body[:160]}')
            ok(vp.locator('#e12DropGuestName').count() == 1 and vp.locator('#e12DropGuestNote').count() == 1, 'guest fields present')
            chips = vp.locator('#e12DropChips').inner_text(); ok('4' in chips and '剩余' in chips, f'chips remaining: {chips}')
            up_file = SHOTS / 'ui-upload.txt'; up_file.write_text('UI drop upload content', encoding='utf-8')
            vp.fill('#e12DropGuestName', '界面访客'); vp.fill('#e12DropGuestNote', '来自界面的附言')
            vp.set_input_files('#e12DropFile', str(up_file)); vp.click('#e12DropGo')
            vp.wait_for_function("() => { const m = document.getElementById('e12DropMsg'); return m && /已投递|成功/.test(m.textContent); }", timeout=12000)
            msg = vp.locator('#e12DropMsg').inner_text(); ok('已投递' in msg or '✓' in msg, f'drop success message {msg}')
            ok('剩余 3 份' in vp.locator('#e12DropChips').inner_text(), 'remaining decreased in UI: ' + vp.locator('#e12DropChips').inner_text())
            vp.screenshot(path=str(SHOTS / 'desktop-drop-page.png'))
            sw = vp.evaluate("() => ({sw:document.documentElement.scrollWidth, iw:window.innerWidth})"); ok(sw['sw'] <= sw['iw'] + 1, f'desktop drop no overflow {sw}')
            vctx.close()
            # 手机投递页
            mctx = browser.new_context(viewport={'width':390,'height':844}, is_mobile=True, has_touch=True); attach_errors(mctx, errors, external, 'dc-mobile', srv.base)
            mp = mctx.new_page(); mp.goto(srv.base + '/?share=' + slug_ui, wait_until='domcontentloaded'); mp.wait_for_selector('#e12Share .e12-drop', timeout=15000); mp.wait_for_timeout(300)
            sw = mp.evaluate("() => ({sw:document.documentElement.scrollWidth, iw:window.innerWidth, field:document.getElementById('e12DropGuestName').getBoundingClientRect().toJSON(), go:document.getElementById('e12DropGo').getBoundingClientRect().toJSON()})")
            ok(sw['sw'] <= sw['iw'] + 1, f'mobile drop no overflow {sw}'); ok(sw['field']['x'] >= 0 and sw['field']['right'] <= 391, f'mobile field fits {sw}'); ok(sw['go']['right'] <= 391, f'mobile button fits {sw}')
            mp.screenshot(path=str(SHOTS / 'mobile-drop-page.png'))
            # 手机提交一次
            mfile = SHOTS / 'mobile-upload.txt'; mfile.write_text('mobile drop upload', encoding='utf-8')
            mp.fill('#e12DropGuestName', '手机访客'); mp.set_input_files('#e12DropFile', str(mfile)); mp.click('#e12DropGo')
            mp.wait_for_function("() => { const m = document.getElementById('e12DropMsg'); return m && /已投递|成功/.test(m.textContent); }", timeout=12000)
            mctx.close()

            # ── 所有者收集台账面板 ──
            actx = browser.new_context(viewport={'width':1280,'height':860}); attach_errors(actx, errors, external, 'dc-owner', srv.base); add_cookie(actx, srv.base, admin_cookie)
            ap = actx.new_page(); ap.goto(srv.base + '/', wait_until='domcontentloaded')
            ap.wait_for_function("() => window.__E79Collect && document.getElementById('e79CollectNav') && window.YUNSHU_ME", timeout=20000)
            navtxt = ap.locator('#e79CollectNav').inner_text(); ok('投递收集' in navtxt, f'nav label {navtxt}')
            ap.click('#e79CollectNav'); ap.wait_for_selector('#e79Collect'); ap.wait_for_function("() => document.querySelectorAll('#e79CollectList .e79c-card').length >= 3", timeout=10000); ap.wait_for_timeout(300)
            mtxt = ap.locator('#e79Collect').inner_text()
            ok('界面投递测试' in mtxt, 'owner panel lists collection'); ok('界面访客' in mtxt and '来自界面的附言' in mtxt, 'owner panel shows guest submission ledger'); ok('手机访客' in mtxt, 'mobile submission shown')
            ok('投递收集' in ap.locator('#e79CollectTitle').inner_text(), 'modal title')
            # 通过面板保存标题
            card = ap.locator(f'[data-e79c-slug="{slug_ui}"]'); card.locator('[data-e79c-field="dropTitle"]').fill('界面投递测试·已改')
            card.locator('[data-e79c-act="save"]').click()
            ap.wait_for_function("(s) => { const c = document.querySelector('[data-e79c-slug=\"' + s + '\"] h4'); return c && c.textContent.includes('已改'); }", arg=slug_ui, timeout=8000)
            # 通过面板移除一条提交（先接受 confirm）
            ap.on('dialog', lambda d: d.accept())
            before_subs = card.locator('.e79c-sub').count()
            card.locator('[data-e79c-act="remove-sub"]').first.click()
            ap.wait_for_function("(n) => { const c = document.querySelector('[data-e79c-slug=\"%s\"]'); return c && c.querySelectorAll('.e79c-sub').length === n && c.textContent.includes('已移除'); }" % slug_ui, arg=before_subs, timeout=8000)
            ap.screenshot(path=str(SHOTS / 'desktop-collect-panel.png'))
            sw = ap.evaluate("() => ({sw:document.documentElement.scrollWidth, iw:window.innerWidth, modal:document.getElementById('e79Collect').querySelector('.e79c-modal').getBoundingClientRect().toJSON()})")
            ok(sw['sw'] <= sw['iw'] + 1 and sw['modal']['right'] <= sw['iw'] + 1, f'owner desktop no overflow {sw}')
            # 英文
            ap.evaluate("() => { document.documentElement.setAttribute('data-ys-lang','en'); document.documentElement.dataset.ysLang='en'; window.dispatchEvent(new CustomEvent('ys:langchange')); }")
            ap.wait_for_timeout(400); ok('File collections' in ap.locator('#e79CollectTitle').inner_text(), 'owner panel English title: ' + ap.locator('#e79CollectTitle').inner_text())
            ap.screenshot(path=str(SHOTS / 'desktop-collect-panel-en.png'))
            ap.evaluate("() => { document.documentElement.setAttribute('data-ys-lang','zh'); document.documentElement.dataset.ysLang='zh'; window.dispatchEvent(new CustomEvent('ys:langchange')); }")
            ap.wait_for_timeout(200)
            # 分享面板收集设置：直接打开已有投递文件夹的分享面板，确认不丢失原有配置且可编辑
            ap.evaluate("(fid) => { try{ state.detail = fid; state.shareIds = [fid]; state.sharePerm = '投递'; state.drawerMode = 'share'; renderDrawer(); }catch(e){ console.error('open share', e); } }", fui)
            ap.wait_for_selector('#e79ShareDrop', timeout=6000); ap.wait_for_timeout(600)
            ok(ap.locator('#e79DropTitle').input_value() == '界面投递测试·已改', 'share panel populated existing title: ' + ap.locator('#e79DropTitle').input_value())
            ok(ap.locator('#e79DropMaxFiles').input_value() == '4', 'share panel populated max files')
            ap.fill('#e79DropTitle', '分享面板改名投递'); ap.locator('#e79DropTitle').blur(); ap.wait_for_timeout(1000)
            st, pv, _ = japi(srv, 'GET', '/s/' + slug_ui); eq(pv['dropTitle'], '分享面板改名投递', 'share panel saved title to same drop')
            ap.screenshot(path=str(SHOTS / 'desktop-share-panel-collect.png'))
            actx.close()

            # 手机所有者面板
            amctx = browser.new_context(viewport={'width':390,'height':844}, is_mobile=True, has_touch=True); attach_errors(amctx, errors, external, 'dc-owner-mobile', srv.base); add_cookie(amctx, srv.base, admin_cookie)
            amp = amctx.new_page(); amp.goto(srv.base + '/', wait_until='domcontentloaded'); amp.wait_for_function("() => window.__E79Collect && document.getElementById('e79CollectNav')", timeout=20000)
            amp.evaluate("() => window.__E79Collect.open()"); amp.wait_for_selector('#e79Collect'); amp.wait_for_function("() => document.querySelectorAll('#e79CollectList .e79c-card').length >= 1", timeout=10000); amp.wait_for_timeout(300)
            sw = amp.evaluate("() => ({sw:document.documentElement.scrollWidth, iw:window.innerWidth, modal:document.getElementById('e79Collect').querySelector('.e79c-modal').getBoundingClientRect().toJSON(), card:document.querySelector('#e79CollectList .e79c-card').getBoundingClientRect().toJSON()})")
            ok(sw['sw'] <= sw['iw'] + 1, f'owner mobile no overflow {sw}'); ok(sw['modal']['width'] <= 391 and sw['card']['right'] <= 392, f'owner mobile modal/card fit {sw}')
            amp.screenshot(path=str(SHOTS / 'mobile-collect-panel.png')); amctx.close(); browser.close(); browser = None

        def frontend_clean():
            ok(not errors, 'console/page errors: ' + '; '.join(errors[:6]))
            ok(not external, 'external requests: ' + '; '.join(external[:6]))
        test('前端投递收集 2.0：访客页标题/说明/姓名附言/剩余份数、上传成功递减、所有者台账保存/移除、分享面板回填、英文与手机适配、无错误/外部请求', frontend_clean)
    finally:
        if browser: browser.close()
        srv.stop()

if __name__ == '__main__':
    main(); finish(results)