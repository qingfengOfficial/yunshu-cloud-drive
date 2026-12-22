#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E117 分享在线编辑隔离/限速与评论投递边界（隔离临时数据/随机端口）。
运行：python3 tests/e117-share-edit-boundary-check.py
覆盖：
  1. 隔离(quarantine)文件经分享在线编辑 PUT 返回 409 FILE_QUARANTINED，不写回内容/不生成版本。
  2. 分享在线编辑成功与文件隔离后均清理旧缩略图（文件删除、hasThumb=false、GET thumb 404）。
  3. 分享在线编辑按 IP 限速：60 秒内前 30 次成功，第 31 次 429 EDIT_RATE_LIMITED 且不改内容。
  4. 分享编辑版本快照/If-Match 冲突/父目录回收站/暂停恢复既有语义不回退。
  5. 评论回复与投递提交台账删除权限边界保持正确。
"""
import hashlib, io, json, os, shutil, socket, subprocess, sys, time, urllib.error, urllib.parse, urllib.request, uuid, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / '.tasks' / 'e117-share-edit-quarantine'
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
        self.token = 'e117-token-' + uuid.uuid4().hex
        self.tmp = ROOT / ('.tmp-e117-' + name + '-' + str(os.getpid()))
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


def create_member(srv, admin_cookie, email, password='member-pass-e117'):
    st, j, _ = japi(srv, 'POST', '/admin/users', {'email': email, 'password': password, 'role': 'editor', 'quotaGB': 0.2}, cookie=admin_cookie)
    ok(st in (200, 201), f'create member {st} {j}')
    uid = j['user']['id']
    return uid, login_cookie(srv, {'email': email, 'password': password})


def put_share_edit(srv, slug, iid, text, code, headers=None):
    hd = {'Content-Type': 'text/plain'}; hd.update(headers or {})
    return japi(srv, 'PUT', f'/s/{slug}/content/{iid}?code={code}', raw=text.encode('utf-8'), headers=hd)


def owner_item(srv, cookie, iid):
    st, items, _ = japi(srv, 'GET', '/files', cookie=cookie)
    eq(st, 200, 'list files')
    return next((x for x in items if x.get('id') == iid), None)


def share_edit_content(srv, slug, iid, code):
    st, data, _ = http(srv, 'GET', f'/s/{slug}/content/{iid}?code={code}')
    eq(st, 200, f'get share content {st}')
    return data


def main():
    srv = Server('main'); srv.start()
    try:
        c = login_cookie(srv, {'user': 'admin', 'token': srv.token})

        # ── 1. 隔离文件拒绝分享在线编辑，不写回/不生成版本 ──
        def share_edit_quarantine_guard():
            Q = create_file(srv, c, 'e117-q.txt', b'quarantined-original')
            slug = make_share(srv, c, [Q], perm='edit', name='E117 隔离编辑', code='q7', expiryDays=7)
            blob = srv.data / 'blobs' / Q
            blob.write_bytes(b'x')  # 破坏大小触发隔离
            st, j, _ = japi(srv, 'POST', '/diagnostics/quarantine', {'ids': [Q]}, cookie=c)
            eq(st, 200, f'quarantine trigger {st} {j}')
            ok(any(x.get('id') == Q for x in j.get('quarantined', [])), f'quarantined list {j}')
            st, j, _ = put_share_edit(srv, slug, Q, 'share-write-after-quarantine', 'q7')
            eq(st, 409, f'share edit quarantined must be 409 got {st} {j}')
            eq(j.get('code'), 'FILE_QUARANTINED', f'share edit quarantine code {j}')
            ok(not blob.exists(), 'quarantined blob must not be recreated by share edit')
            ok(any(p.name.startswith(Q + '.corrupt-') for p in (srv.data / 'blobs').iterdir()), 'corrupt blob kept')
            it = owner_item(srv, c, Q)
            ok(it and it.get('quarantine'), f'quarantine flag must remain {it}')
            eq(it.get('hasContent'), False, 'hasContent stays false')
            st, vj, _ = japi(srv, 'GET', f'/files/{Q}/versions', cookie=c)
            eq(st, 200, 'versions list')
            eq(vj.get('versions'), [], f'share edit must not create version {vj}')
            st, j, _ = japi(srv, 'GET', f'/files/{Q}/content', cookie=c)
            eq(st, 409, 'owner content still quarantined 409')
        test('E117-A 1. 隔离文件拒绝分享在线编辑（409 FILE_QUARANTINED，无写回/无版本）', share_edit_quarantine_guard)

        # ── 2. 内容替换与隔离清理缩略图 ──
        def content_change_clears_thumbnail():
            T = create_file(srv, c, 'e117-thumb.txt', b'thumb-old-body')
            thumb = srv.data / 'blobs' / (T + '.thumb')
            st, _, _ = http(srv, 'PUT', f'/files/{T}/thumb', raw=b'\xff\xd8\xff\xe0OLDTHUMB', headers={'Content-Type': 'image/jpeg'}, cookie=c)
            eq(st, 204, 'set owner thumb')
            st, tb, _ = http(srv, 'GET', f'/files/{T}/thumb', cookie=c)
            eq(st, 200, 'thumb before share edit'); eq(tb, b'\xff\xd8\xff\xe0OLDTHUMB', 'thumb bytes before')
            slug = make_share(srv, c, [T], perm='edit', name='E117 缩略图', code='t8', expiryDays=7)
            st, j, _ = put_share_edit(srv, slug, T, 'thumb-new-body', 't8')
            eq(st, 200, f'share edit success {st} {j}')
            ok(not thumb.exists(), 'share edit must delete stale thumb file')
            st, j, _ = http(srv, 'GET', f'/files/{T}/thumb', cookie=c)
            eq(st, 404, f'old thumb must be 404 after share edit got {st}')
            it = owner_item(srv, c, T)
            eq(it.get('hasThumb'), False, f'hasThumb must be false after share edit {it}')
            eq(share_edit_content(srv, slug, T, 't8'), b'thumb-new-body', 'share edit content saved')
            st, vj, _ = japi(srv, 'GET', f'/files/{T}/versions', cookie=c)
            eq(len(vj.get('versions') or []), 1, f'version snapshot preserved {vj}')
            vid = vj['versions'][0]['id']
            st, oldbytes, _ = http(srv, 'GET', f'/files/{T}/versions/{vid}/content', cookie=c)
            eq(st, 200, 'version content download'); eq(oldbytes, b'thumb-old-body', 'version keeps old bytes')

            # 隔离损坏文件时同样清理缩略图，且孤立旧图不得再返回
            Z = create_file(srv, c, 'e117-qthumb.txt', b'quarantine-thumb-body')
            st, _, _ = http(srv, 'PUT', f'/files/{Z}/thumb', raw=b'\xff\xd8\xff\xe0QTHUMB', headers={'Content-Type': 'image/jpeg'}, cookie=c)
            eq(st, 204, 'set second thumb')
            (srv.data / 'blobs' / Z).write_bytes(b'y')
            st, j, _ = japi(srv, 'POST', '/diagnostics/quarantine', {'ids': [Z]}, cookie=c)
            eq(st, 200, f'quarantine second {st} {j}')
            ok(not (srv.data / 'blobs' / (Z + '.thumb')).exists(), 'quarantine must delete thumb file')
            st, _, _ = http(srv, 'GET', f'/files/{Z}/thumb', cookie=c)
            eq(st, 404, f'quarantined thumb GET must be 404 got {st}')
            it2 = owner_item(srv, c, Z)
            eq(it2.get('hasThumb'), False, f'quarantined hasThumb false {it2}')
        test('E117-B 2. 分享编辑/隔离均清理旧缩略图（文件删除、hasThumb=false、GET thumb 404）', content_change_clears_thumbnail)

        # ── 3. 分享在线编辑按 IP 限速（独立服务，避免污染其他组） ──
        def share_edit_rate_limit():
            rs = Server('rate'); rs.start()
            try:
                rc = login_cookie(rs, {'user': 'admin', 'token': rs.token})
                R = create_file(rs, rc, 'e117-rate.txt', b'rate-base')
                slug = make_share(rs, rc, [R], perm='edit', name='E117 限速', code='r1', expiryDays=7)
                for i in range(30):
                    st, j, _ = put_share_edit(rs, slug, R, f'rate-edit-{i}', 'r1')
                    eq(st, 200, f'edit {i} must pass got {st} {j}')
                st, j, _ = put_share_edit(rs, slug, R, 'rate-too-many', 'r1')
                eq(st, 429, f'31st edit must be 429 got {st} {j}')
                eq(j.get('code'), 'EDIT_RATE_LIMITED', f'rate limit code {j}')
                eq(share_edit_content(rs, slug, R, 'r1'), b'rate-edit-29', 'blocked 31st edit must not change content')
            finally:
                rs.stop()
        test('E117-C 3. 分享在线编辑 30 次/分钟限速（第 31 次 429 EDIT_RATE_LIMITED 且内容不变）', share_edit_rate_limit)

        # ── 4. 分享编辑生命周期既有语义 ──
        def share_edit_lifecycle_contract():
            F = create_folder(srv, c, 'E117-Lifecycle')
            L = create_file(srv, c, 'e117-life.txt', b'life-v0', parent=F)
            slug = make_share(srv, c, [F], perm='edit', name='E117 生命周期', code='l2', expiryDays=7)
            st, j, _ = put_share_edit(srv, slug, L, 'conflict-write', 'l2', {'If-Match': '"definitely-stale"'})
            eq(st, 409, f'stale If-Match must 409 got {st} {j}'); eq(j.get('code'), 'EDIT_CONFLICT', 'conflict code')
            eq(share_edit_content(srv, slug, L, 'l2'), b'life-v0', 'conflict leaves content')
            st, j, h1 = put_share_edit(srv, slug, L, 'life-v1', 'l2')
            eq(st, 200, f'first edit {st} {j}')
            etag1 = {str(k).lower(): v for k, v in h1.items()}.get('etag')
            ok(etag1, f'edit response etag {h1}')
            st, j, _ = put_share_edit(srv, slug, L, 'life-v1b', 'l2', {'If-Match': etag1})
            eq(st, 200, f'matching If-Match edit {st} {j}')
            eq(share_edit_content(srv, slug, L, 'l2'), b'life-v1b', 'matching edit saved')

            # 父目录入回收站 → 分享编辑 404，恢复后可用
            st, j, _ = japi(srv, 'PATCH', f'/files/{F}', {'trashed': True}, cookie=c)
            eq(st, 200, f'trash parent {st} {j}')
            st, j, _ = put_share_edit(srv, slug, L, 'should-not-write', 'l2')
            eq(st, 404, f'trashed ancestor edit must 404 got {st} {j}')
            st, j, _ = japi(srv, 'PATCH', f'/files/{F}', {'trashed': False}, cookie=c)
            eq(st, 200, f'restore parent {st} {j}')
            eq(share_edit_content(srv, slug, L, 'l2'), b'life-v1b', 'blocked edit in trash did not write')
            st, j, _ = put_share_edit(srv, slug, L, 'life-v2', 'l2')
            eq(st, 200, f'edit after restore {st} {j}')

            # 暂停 → 410，恢复 → 可编辑
            st, j, _ = japi(srv, 'PATCH', f'/shares/{slug}', {'paused': True}, cookie=c)
            eq(st, 200, f'pause {st} {j}')
            st, j, _ = put_share_edit(srv, slug, L, 'paused-write', 'l2')
            eq(st, 410, f'paused share edit 410 got {st} {j}')
            st, j, _ = japi(srv, 'PATCH', f'/shares/{slug}', {'paused': False}, cookie=c)
            eq(st, 200, f'resume {st} {j}')
            st, j, _ = put_share_edit(srv, slug, L, 'life-v3', 'l2')
            eq(st, 200, f'edit after resume {st} {j}')
            eq(share_edit_content(srv, slug, L, 'l2'), b'life-v3', 'final content')
        test('E117-D 4. 分享编辑 If-Match 冲突/父目录回收站/暂停恢复语义保持', share_edit_lifecycle_contract)

        # ── 5. 评论回复与投递提交台账权限边界 ──
        def comments_reply_and_drop_ledger_contract():
            C = create_file(srv, c, 'e117-comment.txt', b'comment-target')
            cs = make_share(srv, c, [C], perm='download', allowComments=True, name='E117 评论', expiryDays=7)
            st, cj, _ = japi(srv, 'POST', f'/s/{cs}/comments', {'name': '访客', 'text': '请问有发票吗？'})
            eq(st, 201, f'guest comment {st} {cj}')
            cmid = cj.get('id') or (cj.get('comment') or {}).get('id')
            ok(cmid, f'comment id {cj}')
            st, j, _ = japi(srv, 'PATCH', f'/shares/{cs}/comments/{cmid}', {'reply': '  可以开电子发票。  '}, cookie=c)
            eq(st, 200, f'owner reply {st} {j}')
            eq((j.get('comment') or {}).get('reply'), '可以开电子发票。', 'reply trimmed')
            st, pv, _ = japi(srv, 'GET', f'/s/{cs}')
            pubc = next((x for x in pv.get('comments', []) if x.get('id') == cmid), None)
            ok(pubc and pubc.get('reply') == '可以开电子发票。', f'public reply visible {pubc}')
            _, mc = create_member(srv, c, 'e117-member@example.com')
            st, j, _ = japi(srv, 'PATCH', f'/shares/{cs}/comments/{cmid}', {'reply': 'member越权'}, cookie=mc)
            eq(st, 404, f'cross-owner reply must 404 got {st} {j}')

            D = create_folder(srv, c, 'E117-DropInbox')
            ds = make_share(srv, c, [D], perm='drop', allowComments=False, name='E117 投递', dropMaxFiles=1, expiryDays=7)
            q = urllib.parse.urlencode({'name': 'one.txt', 'guestName': '访客甲'})
            st, up1, _ = japi(srv, 'POST', f'/s/{ds}/upload?{q}', raw=b'drop-one', headers={'Content-Type': 'application/octet-stream'})
            eq(st, 201, f'drop upload 1 {st} {up1}')
            sid = (up1.get('submission') or {}).get('id'); item1 = (up1.get('submission') or {}).get('itemId')
            ok(sid and item1, f'submission id/itemId {up1}')
            st, j, _ = japi(srv, 'POST', f'/s/{ds}/upload?{q}', raw=b'drop-two', headers={'Content-Type': 'application/octet-stream'})
            eq(st, 409, f'maxFiles full reject got {st} {j}'); eq(j.get('code'), 'DROP_FULL', 'drop full code')
            st, j, _ = japi(srv, 'DELETE', f'/collect/{ds}/submissions/{sid}', cookie=mc)
            eq(st, 404, f'member cannot remove admin submission got {st} {j}')
            st, j, _ = japi(srv, 'DELETE', f'/collect/{ds}/submissions/{sid}', cookie=c)
            eq(st, 200, f'owner removes submission {st} {j}')
            eq((j.get('collect') or {}).get('activeCount'), 0, f'activeCount freed {j}')
            st, pv, _ = japi(srv, 'GET', f'/s/{ds}')
            eq(pv.get('dropRemaining'), 1, 'drop slot freed on public page')
            it1 = owner_item(srv, c, item1)
            ok(it1 and it1.get('trashed'), f'removed submission file goes to trash {it1}')
            st, up2, _ = japi(srv, 'POST', f'/s/{ds}/upload?{q}', raw=b'drop-two', headers={'Content-Type': 'application/octet-stream'})
            eq(st, 201, f'drop upload after removal {st} {up2}')
            st, j, _ = japi(srv, 'DELETE', f'/collect/{ds}/submissions/{sid}', cookie=c)
            eq(st, 200, 'repeated removal idempotent')
        test('E117-E 5. 评论回复与投递提交台账删除权限/份数释放边界', comments_reply_and_drop_ledger_contract)
    finally:
        srv.stop()

    passed = sum(1 for _, okk, _ in results if okk)
    total = len(results)
    print(f'\nE117 结果: {passed}/{total} 组通过')
    if passed != total:
        print('失败组：' + '；'.join(n for n, okk, _ in results if not okk))
        sys.exit(1)


if __name__ == '__main__':
    main()