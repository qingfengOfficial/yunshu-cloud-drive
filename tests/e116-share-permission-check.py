#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E116 分享/投递链接权限失效联动（隔离临时数据/随机端口）。
运行：python3 tests/e116-share-permission-check.py
覆盖：
  1. 分享暂停/改提取码/文件移出/移入回收站/撤销后旧分享页、内容、ZIP、留言入口立即失效。
  2. 投递(drop)分享不暴露接收文件夹内已有文件；下载改投递后旧内容链接失效，投递上传仍可用。
  3. 成员停用后其下载/投递分享立即失效，重新启用恢复。
  4. 成员删除后其分享被清理，公开页/内容/旧投递上传全部 404 且不写入已删除账户目录。
  5. 嵌套目录/文件分享的 path 与 ZIP 条目不泄露共享根之外的祖先目录名。
"""
import hashlib, io, json, os, shutil, socket, subprocess, sys, time, urllib.error, urllib.parse, urllib.request, uuid, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / '.tasks' / 'e116-share-permission-invalidation'
SHOTS.mkdir(parents=True, exist_ok=True)
results = []


def ok(cond, msg=''):
    if not cond: raise AssertionError(msg or 'assertion failed')


def eq(a, b, msg=''):
    if a != b: raise AssertionError(f'{msg}: got {a!r}, expected {b!r}')


def test(name, fn):
    try:
        fn(); results.append((name, True, '')); print('✓ ' + name)
    except Exception as e:
        results.append((name, False, str(e))); print('✗ ' + name + '\n  ' + str(e).splitlines()[0])
        import traceback; traceback.print_exc(limit=8)


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


class Server:
    def __init__(self, name='main'):
        self.name = name
        self.token = 'e116-token-' + uuid.uuid4().hex
        self.tmp = ROOT / ('.tmp-e116-' + name + '-' + str(os.getpid()))
        self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'
        self.proc = None; self.port = 0; self.base = ''; self.log = None

    def start(self):
        if not self.port: self.port = free_port()
        self.base = f'http://127.0.0.1:{self.port}'
        self.tmp.mkdir(parents=True, exist_ok=True)
        cfg = {'port': self.port, 'host': '127.0.0.1', 'accessMode': 'account', 'dataDir': str(self.data),
               'token': self.token, 'serveStatic': True, 'injectToken': False, 'quotaGB': 0.3,
               'maxFileGB': 0.1, 'zipLimitGB': 0.2, 'downloadCacheGB': 0.5, 'versionMaxCount': 3,
               'trashRetentionDays': 30, 'searchIndexMaxBytes': 512 * 1024, 'activityMaxEntries': 160}
        self.cfg.write_text(json.dumps(cfg, ensure_ascii=False, indent=2))
        env = dict(os.environ); env.update({'PORT': str(self.port), 'HOST': '127.0.0.1',
            'YUNSHU_CONFIG': str(self.cfg), 'YUNSHU_TOKEN': self.token,
            'YUNSHU_ACCESS_MODE': 'account', 'DATA_DIR': str(self.data), 'YUNSHU_SESSION_HOURS': '2'})
        self.log = open(SHOTS / ('server-' + self.name + '.log'), 'ab')
        self.proc = subprocess.Popen(['node', 'server.js'], cwd=str(ROOT), env=env, stdout=self.log, stderr=self.log)
        for _ in range(160):
            try:
                with urllib.request.urlopen(self.base + '/health', timeout=1) as r:
                    if r.status == 200: return
            except Exception: time.sleep(0.1)
        raise RuntimeError('server not healthy: ' + self.name)

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try: self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired: self.proc.kill(); self.proc.wait(timeout=2)
        if self.log:
            try: self.log.close()
            except Exception: pass
        shutil.rmtree(self.tmp, ignore_errors=True)


def http(srv, method, path, body=None, raw=None, headers=None, cookie=None, timeout=30):
    hd = dict(headers or {})
    if cookie:
        hd['Cookie'] = cookie
        hd.setdefault('Origin', srv.base); hd.setdefault('Referer', srv.base + '/'); hd.setdefault('Sec-Fetch-Site', 'same-origin')
    data = raw
    if body is not None:
        hd.setdefault('Content-Type', 'application/json'); data = json.dumps(body).encode('utf-8')
    req = urllib.request.Request(srv.base + path, data=data, headers=hd, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers)


def japi(srv, method, path, body=None, raw=None, headers=None, cookie=None, timeout=30):
    st, data, h = http(srv, method, path, body=body, raw=raw, headers=headers, cookie=cookie, timeout=timeout)
    try: j = json.loads(data.decode('utf-8') or '{}')
    except Exception: j = {'_raw': data[:300].decode('utf-8', 'replace')}
    return st, j, h


def login_cookie(srv, body):
    st, j, h = japi(srv, 'POST', '/auth/login', body)
    eq(st, 200, f'login {st} {j}')
    sc = h.get('Set-Cookie', '').split(';')[0]
    ok(sc, 'login cookie')
    return sc


def new_id():
    return 'f' + uuid.uuid4().hex[:14]


def create_folder(srv, cookie, name, parent='root'):
    iid = new_id()
    st, j, _ = japi(srv, 'POST', '/files', {'id': iid, 'name': name, 'kind': 'folder', 'size': 0, 'parent': parent}, cookie=cookie)
    ok(st in (200, 201), f'create folder {name}: {st} {j}')
    return iid


def create_file(srv, cookie, name, content, parent='root', mime='text/plain'):
    buf = content if isinstance(content, bytes) else content.encode('utf-8')
    iid = new_id()
    st, j, _ = japi(srv, 'POST', '/files', {'id': iid, 'name': name, 'kind': 'code' if mime.startswith('text/') else 'file', 'size': 0, 'parent': parent, 'mime': mime}, cookie=cookie)
    ok(st in (200, 201), f'create file {name}: {st} {j}')
    st, j, _ = japi(srv, 'POST', f'/files/{iid}/uploads', {'size': len(buf), 'parts': 1, 'partSize': 512 * 1024, 'mime': mime, 'fingerprint': hashlib.sha256(buf).hexdigest()}, cookie=cookie)
    ok(st in (200, 201), f'init upload {name}: {st} {j}')
    st, _, _ = http(srv, 'PUT', f'/uploads/{iid}/parts/0', raw=buf, headers={'Content-Type': 'application/octet-stream'}, cookie=cookie)
    eq(st, 204, f'put part {name}')
    st, j, _ = japi(srv, 'POST', f'/uploads/{iid}/complete', {}, cookie=cookie)
    eq(st, 200, f'complete upload {name}: {st} {j}')
    return iid


def make_share(srv, cookie, ids, **kw):
    body = {'ids': ids, 'perm': 'download', 'allowComments': True, 'expiryDays': 7}
    body.update(kw)
    st, j, _ = japi(srv, 'POST', '/shares', body, cookie=cookie)
    ok(st == 201, f'create share {st} {j}')
    return j['slug']


def zip_names(data):
    zf = zipfile.ZipFile(io.BytesIO(data))
    ok(zf.testzip() is None, 'zip crc')
    return zf.namelist()


def create_member(srv, admin_cookie, email, password='member-pass-e116'):
    st, j, _ = japi(srv, 'POST', '/admin/users', {'email': email, 'password': password, 'role': 'editor', 'quotaGB': 0.2}, cookie=admin_cookie)
    ok(st in (200, 201), f'create member {st} {j}')
    uid = j['user']['id']
    cookie = login_cookie(srv, {'email': email, 'password': password})
    return uid, cookie


def main():
    srv = Server('main'); srv.start()
    try:
        c = login_cookie(srv, {'user': 'admin', 'token': srv.token})

        # ── 1. 暂停/改码/移动/回收站/撤销即时失效 ──
        def revoke_pause_code_move():
            F = create_folder(srv, c, 'E116-ShareRoot')
            A = create_file(srv, c, 'inside.txt', b'e116-content-before', parent=F)
            slug = make_share(srv, c, [F], perm='download', name='E116 权限失效')
            st, page, _ = japi(srv, 'GET', f'/s/{slug}')
            eq(st, 200, f'page initial {st} {page}')
            st, data, _ = http(srv, 'GET', f'/s/{slug}/content/{A}')
            eq(st, 200, 'content initial'); eq(data, b'e116-content-before', 'content bytes')
            st, hdata, _ = http(srv, 'HEAD', f'/s/{slug}/content/{A}')
            eq(st, 200, 'HEAD content initial'); eq(hdata, b'', 'HEAD content no body')
            st, z, _ = http(srv, 'GET', f'/s/{slug}/zip')
            eq(st, 200, f'zip initial {st}'); ok('E116-ShareRoot/inside.txt' in zip_names(z), 'zip contains file')
            st, j, _ = japi(srv, 'POST', f'/s/{slug}/comments', {'name': '访客', 'text': 'hi'})
            eq(st, 201, f'comment initial {st} {j}')

            st, j, _ = japi(srv, 'PATCH', f'/shares/{slug}', {'paused': True}, cookie=c)
            eq(st, 200, f'pause {st} {j}')
            for name, method, path, body in [
                ('page', 'GET', f'/s/{slug}', None),
                ('content', 'GET', f'/s/{slug}/content/{A}', None),
                ('zip', 'GET', f'/s/{slug}/zip', None),
                ('comment', 'POST', f'/s/{slug}/comments', {'name': 'x', 'text': 'blocked'}),
            ]:
                st, j, _ = japi(srv, method, path, body)
                eq(st, 410, f'paused {name} 410 got {st} {j}')
            st, j, _ = japi(srv, 'PATCH', f'/shares/{slug}', {'paused': False, 'code': 'c9'}, cookie=c)
            eq(st, 200, f'resume+code {st} {j}')
            for name, path in [('page-old', f'/s/{slug}?code=old'), ('content-old', f'/s/{slug}/content/{A}?code=old'), ('zip-old', f'/s/{slug}/zip?code=old')]:
                st, j, _ = japi(srv, 'GET', path)
                eq(st, 401, f'{name} 401 got {st} {j}')
            st, data, _ = http(srv, 'GET', f'/s/{slug}/content/{A}?code=c9')
            eq(st, 200, 'content new code'); eq(data, b'e116-content-before', 'content bytes after code change')
            st, z, _ = http(srv, 'GET', f'/s/{slug}/zip?code=c9'); eq(st, 200, 'zip new code')

            # 移出共享文件夹 → 内容/ZIP 立即不可用；移回恢复
            st, j, _ = japi(srv, 'PATCH', f'/files/{A}', {'parent': 'root'}, cookie=c)
            eq(st, 200, f'move out {st} {j}')
            st, j, _ = japi(srv, 'GET', f'/s/{slug}/content/{A}?code=c9')
            eq(st, 404, f'moved-out content 404 got {st} {j}')
            st, j, _ = japi(srv, 'GET', f'/s/{slug}/zip?code=c9')
            eq(st, 404, f'moved-out zip 404 got {st} {j}')
            st, j, _ = japi(srv, 'PATCH', f'/files/{A}', {'parent': F}, cookie=c)
            eq(st, 200, f'move back {st} {j}')
            st, _, _ = http(srv, 'GET', f'/s/{slug}/content/{A}?code=c9'); eq(st, 200, 'content after move back')

            # 子文件进回收站 → 内容/ZIP 立即不可用；恢复后恢复
            st, j, _ = japi(srv, 'PATCH', f'/files/{A}', {'trashed': True}, cookie=c)
            eq(st, 200, f'trash child {st} {j}')
            st, j, _ = japi(srv, 'GET', f'/s/{slug}/content/{A}?code=c9')
            eq(st, 404, f'trashed child content 404 got {st} {j}')
            st, j, _ = japi(srv, 'GET', f'/s/{slug}/zip?code=c9')
            eq(st, 404, f'trashed child zip 404 got {st} {j}')
            st, j, _ = japi(srv, 'PATCH', f'/files/{A}', {'trashed': False}, cookie=c)
            eq(st, 200, f'restore child {st} {j}')
            st, _, _ = http(srv, 'GET', f'/s/{slug}/content/{A}?code=c9'); eq(st, 200, 'content after restore')

            # 撤销分享 → 所有旧入口 404
            st, _, _ = http(srv, 'DELETE', f'/shares/{slug}', cookie=c); eq(st, 204, 'revoke share')
            for name, method, path, body in [
                ('page', 'GET', f'/s/{slug}', None),
                ('content', 'GET', f'/s/{slug}/content/{A}?code=c9', None),
                ('head', 'HEAD', f'/s/{slug}/content/{A}?code=c9', None),
                ('zip', 'GET', f'/s/{slug}/zip?code=c9', None),
                ('comment', 'POST', f'/s/{slug}/comments', {'name': 'x', 'text': 'blocked'}),
            ]:
                st, j, _ = japi(srv, method, path, body)
                eq(st, 404, f'revoked {name} 404 got {st} {j}')
        test('revoke_pause_code_move', revoke_pause_code_move)

        # ── 2. 投递分享不暴露已有文件内容；下载改投递后旧内容链接失效 ──
        def drop_content_isolation():
            D = create_folder(srv, c, 'E116-DropInbox')
            secret = create_file(srv, c, 'preexisting-secret.txt', b'drop-should-not-expose', parent=D)
            slug = make_share(srv, c, [D], perm='drop', allowComments=False, name='E116 投递')
            st, page, _ = japi(srv, 'GET', f'/s/{slug}')
            eq(st, 200, f'drop page {st} {page}')
            eq(page.get('items'), [], 'drop page no items')
            eq((page.get('dropTarget') or {}).get('id'), D, 'dropTarget id')
            st, j, _ = japi(srv, 'GET', f'/s/{slug}/content/{secret}')
            eq(st, 403, f'drop must not serve existing file content, got {st} {j}')
            eq(j.get('code'), 'DROP_NO_CONTENT', f'drop content code {j}')
            st, j, _ = japi(srv, 'GET', f'/s/{slug}/content/{D}')
            eq(st, 403, f'drop must not serve target folder content, got {st} {j}')
            st, j, _ = japi(srv, 'HEAD', f'/s/{slug}/content/{secret}')
            eq(st, 403, f'drop HEAD content 403 got {st}')

            # 正常投递上传仍可用
            st, j, _ = japi(srv, 'POST', f'/s/{slug}/upload?name=guest-ok.txt', raw=b'guest-upload-ok', headers={'Content-Type': 'application/octet-stream'})
            eq(st, 201, f'drop upload still works {st} {j}')
            st, items, _ = japi(srv, 'GET', '/files', cookie=c); eq(st, 200, 'owner list files')
            ok(any(x.get('name') == 'guest-ok.txt' and x.get('parent') == D and not x.get('trashed') for x in items), 'guest upload landed in folder')

            # 下载分享改成投递后，旧内容链接必须失效
            C = create_folder(srv, c, 'E116-ConvertRoot')
            f_c = create_file(srv, c, 'convert-me.txt', b'converted-secret', parent=C)
            slug2 = make_share(srv, c, [C], perm='download', name='E116 转换')
            st, _, _ = http(srv, 'GET', f'/s/{slug2}/content/{f_c}'); eq(st, 200, 'download share content before convert')
            st, j, _ = japi(srv, 'POST', '/shares', {'slug': slug2, 'ids': [C], 'perm': 'drop', 'expiryDays': 7, 'name': 'E116 转换'}, cookie=c)
            eq(st, 201, f'convert download->drop {st} {j}')
            st, j, _ = japi(srv, 'GET', f'/s/{slug2}/content/{f_c}')
            eq(st, 403, f'converted drop old content 403 got {st} {j}')
            eq(j.get('code'), 'DROP_NO_CONTENT', 'converted drop code')
        test('drop_content_isolation', drop_content_isolation)

        # ── 3. 成员停用分享即时失效、启用恢复 ──
        state = {}
        def owner_disable_resume():
            uid, mc = create_member(srv, c, 'e116-disable@example.com')
            state['uid'] = uid
            MF = create_folder(srv, mc, 'E116-MemberRoot')
            mf = create_file(srv, mc, 'member.txt', b'member-secret-data', parent=MF)
            MD = create_folder(srv, mc, 'E116-MemberDrop')
            dfile = create_file(srv, mc, 'member-old.txt', b'member-old-drop', parent=MD)
            s_dl = make_share(srv, mc, [MF], perm='download', name='member download')
            s_drop = make_share(srv, mc, [MD], perm='drop', name='member drop')
            st, _, _ = http(srv, 'GET', f'/s/{s_dl}/content/{mf}'); eq(st, 200, 'member share content before disable')
            st, j, _ = japi(srv, 'POST', f'/s/{s_drop}/upload?name=before-disable.txt', raw=b'before', headers={'Content-Type': 'application/octet-stream'})
            eq(st, 201, f'member drop upload before disable {st} {j}')

            st, j, _ = japi(srv, 'PATCH', f'/admin/users/{uid}', {'enabled': False}, cookie=c)
            eq(st, 200, f'disable member {st} {j}')
            for name, method, path in [
                ('dl page', 'GET', f'/s/{s_dl}'),
                ('dl content', 'GET', f'/s/{s_dl}/content/{mf}'),
                ('dl zip', 'GET', f'/s/{s_dl}/zip'),
                ('drop page', 'GET', f'/s/{s_drop}'),
                ('drop content', 'GET', f'/s/{s_drop}/content/{dfile}'),
                ('drop upload', 'POST', f'/s/{s_drop}/upload?name=while-disabled.txt'),
            ]:
                st, j, _ = japi(srv, method, path, raw=(b'x' if method == 'POST' else None), headers=({'Content-Type': 'application/octet-stream'} if method == 'POST' else None))
                eq(st, 404, f'disabled {name} 404 got {st} {j}')

            st, j, _ = japi(srv, 'PATCH', f'/admin/users/{uid}', {'enabled': True}, cookie=c)
            eq(st, 200, f're-enable member {st} {j}')
            st, _, _ = http(srv, 'GET', f'/s/{s_dl}/content/{mf}')
            eq(st, 200, 'member share content after re-enable')
            st, j, _ = japi(srv, 'POST', f'/s/{s_drop}/upload?name=after-enable.txt', raw=b'after', headers={'Content-Type': 'application/octet-stream'})
            eq(st, 201, f'member drop upload after re-enable {st} {j}')
            state.update(s_dl=s_dl, s_drop=s_drop, mf=mf, MD=MD, MF=MF)
        test('owner_disable_resume', owner_disable_resume)

        # ── 4. 成员删除清理分享且投递不可写入 ──
        def owner_delete_cleanup():
            uid = state['uid']; s_dl = state['s_dl']; s_drop = state['s_drop']; mf = state['mf']; MD = state['MD']
            st, _, _ = japi(srv, 'PATCH', f'/admin/users/{uid}', {'enabled': False}, cookie=c); eq(st, 200, 'disable before delete')
            st, j, _ = japi(srv, 'GET', '/admin/shares', cookie=c); eq(st, 200, f'admin shares {st} {j}')
            before = sum(1 for x in j.get('shares', []) if x.get('ownerId') == uid)
            eq(before, 2, f'member has 2 shares before delete, got {before}')
            st, _, _ = http(srv, 'DELETE', f'/admin/users/{uid}', cookie=c); eq(st, 204, 'delete member')
            st, j, _ = japi(srv, 'GET', '/admin/shares', cookie=c); eq(st, 200, 'admin shares after delete')
            eq([x for x in j.get('shares', []) if x.get('ownerId') == uid], [], 'deleted member shares removed from admin list')
            for name, method, path in [
                ('dl page', 'GET', f'/s/{s_dl}'),
                ('dl content', 'GET', f'/s/{s_dl}/content/{mf}'),
                ('drop page', 'GET', f'/s/{s_drop}'),
                ('drop upload', 'POST', f'/s/{s_drop}/upload?name=after-delete.txt'),
            ]:
                st, j, _ = japi(srv, method, path, raw=(b'x' if method == 'POST' else None), headers=({'Content-Type': 'application/octet-stream'} if method == 'POST' else None))
                eq(st, 404, f'deleted owner {name} 404 got {st} {j}')
            db = json.loads((srv.data / 'db.json').read_text(encoding='utf-8'))
            ok(s_dl not in db.get('shares', {}), 'deleted member download share purged from db.shares')
            ok(s_drop not in db.get('shares', {}), 'deleted member drop share purged from db.shares')
            ok(not any(x.get('name') == 'after-delete.txt' for x in (db.get('items') or {}).values()), 'no item written after owner deletion')
        test('owner_delete_cleanup', owner_delete_cleanup)

        # ── 5. 嵌套分享不泄露祖先目录名 ──
        def nested_path_relative():
            top = create_folder(srv, c, 'E116-PrivateTop')
            mid = create_folder(srv, c, 'E116-SecretMid', parent=top)
            rootf = create_folder(srv, c, 'E116-SharedRoot', parent=mid)
            inside = create_file(srv, c, 'inside.txt', b'nested-file', parent=rootf)
            direct = create_file(srv, c, 'direct.txt', b'direct-nested-file', parent=mid)
            slug = make_share(srv, c, [rootf], perm='download', name='NestedFolder')
            st, page, _ = japi(srv, 'GET', f'/s/{slug}')
            eq(st, 200, f'nested folder page {st} {page}')
            blob = json.dumps(page, ensure_ascii=False)
            ok('E116-PrivateTop' not in blob and 'E116-SecretMid' not in blob, f'page leaks ancestor path: {blob[:300]}')
            paths = {it['id']: it.get('path') for it in page.get('items', [])}
            eq(paths.get(rootf), '', f'root folder path relative {paths}')
            eq(paths.get(inside), 'E116-SharedRoot', f'child path relative {paths}')
            st, z, _ = http(srv, 'GET', f'/s/{slug}/zip'); eq(st, 200, 'nested folder zip')
            names = zip_names(z)
            ok('E116-SharedRoot/inside.txt' in names, f'nested zip missing file: {names}')
            ok(all('E116-PrivateTop' not in n and 'E116-SecretMid' not in n for n in names), f'zip leaks ancestors: {names}')

            slug2 = make_share(srv, c, [direct], perm='download', name='NestedFile')
            st, page2, _ = japi(srv, 'GET', f'/s/{slug2}')
            eq(st, 200, f'nested file page {st} {page2}')
            blob2 = json.dumps(page2, ensure_ascii=False)
            ok('E116-PrivateTop' not in blob2 and 'E116-SecretMid' not in blob2, f'file page leaks ancestors: {blob2[:300]}')
            eq((page2.get('items') or [{}])[0].get('path'), '', f'nested direct file path should be empty {page2.get("items")}')
            st, z2, _ = http(srv, 'GET', f'/s/{slug2}/zip'); eq(st, 200, 'nested file zip')
            names2 = zip_names(z2)
            ok('direct.txt' in names2, f'nested file zip name: {names2}')
            ok(all('E116-PrivateTop' not in n and 'E116-SecretMid' not in n for n in names2), f'file zip leaks ancestors: {names2}')
        test('nested_path_relative', nested_path_relative)

    finally:
        srv.stop()

    bad = [r for r in results if not r[1]]
    print(f'\n{len(results) - len(bad)}/{len(results)} passed')
    if bad: sys.exit(1)


if __name__ == '__main__':
    main()
