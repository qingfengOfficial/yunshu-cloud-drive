#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E114 回收站祖先隔离与下载快照失效（隔离临时数据/随机端口）。
运行：python3 tests/e114-trash-descendant-snapshot-check.py
覆盖：
  1. 父/祖父文件夹进入回收站后，未级联标记的子文件按 id 直链的读取/下载/预览/缩略图/版本/上传/秒传/在线编辑/版本恢复/重命名/移动/新建子项/批量操作全部被拒；恢复父文件夹后访问恢复。
  2. 已有分享与新建分享不再暴露回收站子树里的子文件。
  3. 搜索、AI 摘要、打包、创建下载任务、批量移动均跳过或拒绝回收站子树子项。
  4. 源文件夹/子文件进入回收站或被永久删除后，既有下载快照立即取消、payload 被删、content 不再返回旧内容；恢复父文件夹不复活旧任务。
"""
import hashlib, io, json, os, shutil, socket, subprocess, sys, time, urllib.error, urllib.parse, urllib.request, uuid, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / '.tasks' / 'e114-trash-descendant-snapshot'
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
    def __init__(self, name):
        self.name = name
        self.token = 'e114-token-' + uuid.uuid4().hex
        self.tmp = ROOT / ('.tmp-e114-' + name + '-' + str(os.getpid()))
        self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'
        self.proc = None; self.port = 0; self.base = ''

    def start(self):
        self.port = free_port(); self.base = f'http://127.0.0.1:{self.port}'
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
            try: self.proc.wait(timeout=4)
            except subprocess.TimeoutExpired: self.proc.kill(); self.proc.wait(timeout=2)
        self.proc = None
        shutil.rmtree(self.tmp, ignore_errors=True)


def http(srv, method, path, body=None, raw=None, headers=None, cookie=None, timeout=60):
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


def japi(srv, method, path, body=None, raw=None, headers=None, cookie=None, timeout=60):
    st, data, h = http(srv, method, path, body=body, raw=raw, headers=headers, cookie=cookie, timeout=timeout)
    try: j = json.loads(data.decode('utf-8') or '{}')
    except Exception: j = {'_raw': data[:300].decode('utf-8', 'replace')}
    return st, j, h


def login_admin(srv):
    st, j, h = japi(srv, 'POST', '/auth/login', {'user': 'admin', 'token': srv.token})
    eq(st, 200, f'admin login {st} {j}')
    sc = h.get('Set-Cookie', '').split(';')[0]
    ok(sc, 'admin cookie')
    return sc


def new_id():
    return 'f' + uuid.uuid4().hex[:12]


def create_item(srv, cookie, name, kind='code', mime='text/plain', parent='root'):
    iid = new_id()
    body = {'id': iid, 'name': name, 'kind': kind, 'size': 0, 'parent': parent}
    if kind != 'folder': body['mime'] = mime
    st, j, _ = japi(srv, 'POST', '/files', body, cookie=cookie)
    ok(st in (200, 201), f'create {name}: {st} {j}')
    return iid


def create_folder(srv, cookie, name, parent='root'):
    return create_item(srv, cookie, name, kind='folder', parent=parent)


def put_part(srv, cookie, iid, idx, data):
    return http(srv, 'PUT', f'/uploads/{iid}/parts/{idx}', raw=data,
                headers={'Content-Type': 'application/octet-stream'}, cookie=cookie)[0]


def init_upload(srv, cookie, iid, content, part_size=None, parts=None, mime='text/plain', fingerprint=True):
    body = {'size': len(content), 'parts': parts or 1, 'mime': mime}
    if part_size is not None: body['partSize'] = part_size
    if fingerprint: body['fingerprint'] = hashlib.sha256(content).hexdigest()
    return japi(srv, 'POST', f'/files/{iid}/uploads', body, cookie=cookie)


def upload_simple(srv, cookie, iid, content, mime='text/plain'):
    st, j, _ = init_upload(srv, cookie, iid, content, mime=mime)
    ok(st in (200, 201), f'init upload {iid}: {st} {j}')
    st = put_part(srv, cookie, iid, 0, content)
    eq(st, 204, f'put part {iid}')
    st, j, _ = japi(srv, 'POST', f'/uploads/{iid}/complete', {}, cookie=cookie)
    eq(st, 200, f'complete upload {iid}: {st} {j}')
    return j


def create_file_with_content(srv, cookie, name, content, parent='root', mime='text/plain'):
    iid = create_item(srv, cookie, name, mime=mime, parent=parent)
    upload_simple(srv, cookie, iid, content, mime=mime)
    return iid


def trash(srv, cookie, iid, flag=True):
    st, j, _ = japi(srv, 'PATCH', f'/files/{iid}', {'trashed': flag}, cookie=cookie)
    eq(st, 200, f'trash={flag} {iid}: {st} {j}')
    return j


def wait_job_ready(srv, cookie, job_id, timeout=12):
    end = time.time() + timeout
    while time.time() < end:
        st, j, _ = japi(srv, 'GET', f'/downloads/{job_id}', cookie=cookie)
        if st == 200 and j.get('status') in ('ready', 'completed'): return j
        if st == 200 and j.get('status') == 'failed': raise AssertionError('download prepare failed: ' + str(j))
        time.sleep(0.12)
    raise AssertionError('download job not ready in time')


def find_item(srv, cookie, iid):
    st, j, _ = japi(srv, 'GET', '/files', cookie=cookie)
    eq(st, 200, 'list files')
    arr = j if isinstance(j, list) else j.get('items', [])
    return next((it for it in arr if it.get('id') == iid), None)


def main():
    srv = Server('main'); srv.start()
    try:
        c = login_admin(srv)

        # ── 1. 父/祖父文件夹入回收站后的直接子项访问隔离 + 恢复 ──
        def ancestor_isolation():
            F = create_folder(srv, c, 'e114-root-F')
            G = create_folder(srv, c, 'e114-sub-G', parent=F)
            v1 = b'E114-version-1-secret-' + uuid.uuid4().hex.encode()
            v2 = b'E114-version-2-secret-' + uuid.uuid4().hex.encode()
            C = create_item(srv, c, 'e114-deep.txt', parent=G)
            upload_simple(srv, c, C, v1)
            upload_simple(srv, c, C, v2)  # 覆盖生成 v1 历史版本
            st, j, _ = japi(srv, 'GET', f'/files/{C}/versions', cookie=c)
            eq(st, 200, f'versions before trash {st} {j}')
            ver = next((v for v in j.get('versions', []) if v.get('size') == len(v1)), None)
            ok(ver and ver.get('id'), f'v1 version present {j}')
            vid = ver['id']
            thumb = b'\xff\xd8\xff\xe0E114-THUMB\xff\xd9'
            st, _, _ = http(srv, 'PUT', f'/files/{C}/thumb', raw=thumb, headers={'Content-Type': 'image/jpeg'}, cookie=c)
            eq(st, 204, 'thumb put before trash')
            # 回收站前正常
            st, d, _ = http(srv, 'GET', f'/files/{C}/download', cookie=c); eq(st, 200, 'download before'); eq(d, v2, 'before body')
            st, _, _ = http(srv, 'GET', f'/files/{C}/content', cookie=c); eq(st, 200, 'content before')
            st, _, _ = http(srv, 'GET', f'/files/{C}/preview', cookie=c); eq(st, 200, 'preview before')
            st, _, _ = http(srv, 'GET', f'/files/{C}/thumb', cookie=c); eq(st, 200, 'thumb before')
            st, j, _ = japi(srv, 'GET', f'/files/{C}/versions/diff?from=current&to=current', cookie=c); eq(st, 200, f'diff before {st} {j}')
            st, _, _ = http(srv, 'GET', f'/files/{C}/versions/{vid}/content', cookie=c); eq(st, 200, 'version content before')

            # 只把最外层 F 移入回收站（E82 不级联标记子项）
            trash(srv, c, F, True)
            itC = find_item(srv, c, C); ok(itC is not None, 'child still listed'); ok(not itC.get('trashed'), 'child trashed flag remains false (E82 semantics)')
            itG = find_item(srv, c, G); ok(not itG.get('trashed'), 'nested folder trashed flag remains false')

            for path in [f'/files/{C}/content', f'/files/{C}/download', f'/files/{C}/preview', f'/files/{C}/thumb',
                         f'/files/{C}/versions', f'/files/{C}/versions/{vid}/content']:
                st, d, _ = http(srv, 'GET', path, cookie=c)
                eq(st, 404, f'hidden child GET {path}')
                ok(v2 not in d and v1 not in d, f'hidden child body leaked {path}')
            st, j, _ = japi(srv, 'GET', f'/files/{C}/versions/diff?from=current&to=current', cookie=c)
            eq(st, 404, f'hidden child diff {st} {j}')
            st, j, _ = japi(srv, 'POST', f'/files/{C}/uploads', {'size': 5, 'parts': 1, 'mime': 'text/plain'}, cookie=c)
            eq(st, 409, f'hidden child upload init {st} {j}'); eq(j.get('code'), 'IN_TRASH', 'upload init code')
            st, j, _ = japi(srv, 'POST', '/uploads/check', {'sha256': hashlib.sha256(v2).hexdigest(), 'size': len(v2), 'targetId': C}, cookie=c)
            eq(st, 409, f'hidden child dedup check {st} {j}'); eq(j.get('code'), 'IN_TRASH', 'dedup code')
            st, j, _ = japi(srv, 'PUT', f'/uploads/{C}/parts/0', raw=b'hello', headers={'Content-Type': 'application/octet-stream'}, cookie=c)
            eq(st, 409, f'hidden child put part {st} {j}')
            st, j, _ = japi(srv, 'POST', f'/uploads/{C}/complete', {}, cookie=c)
            eq(st, 409, f'hidden child complete {st} {j}')
            st, j, _ = japi(srv, 'PUT', f'/files/{C}/content', raw=b'overwrite', headers={'Content-Type': 'text/plain'}, cookie=c)
            eq(st, 409, f'hidden child edit {st} {j}'); eq(j.get('code'), 'IN_TRASH', 'edit code')
            st, j, _ = japi(srv, 'POST', f'/files/{C}/versions/{vid}/restore', {}, cookie=c)
            eq(st, 409, f'hidden child version restore {st} {j}')
            st, j, _ = japi(srv, 'PUT', f'/files/{C}/thumb', raw=thumb, headers={'Content-Type': 'image/jpeg'}, cookie=c)
            eq(st, 409, f'hidden child thumb put {st} {j}')
            st, j, _ = japi(srv, 'PATCH', f'/files/{C}', {'name': 'escaped.txt'}, cookie=c)
            eq(st, 409, f'hidden child rename {st} {j}'); eq(j.get('code'), 'IN_TRASH', 'rename code')
            st, j, _ = japi(srv, 'PATCH', f'/files/{C}', {'parent': 'root'}, cookie=c)
            eq(st, 409, f'hidden child move PATCH {st} {j}')
            st, j, _ = japi(srv, 'POST', '/files', {'id': new_id(), 'name': 'new-in-hidden.txt', 'kind': 'code', 'size': 0, 'parent': G, 'mime': 'text/plain'}, cookie=c)
            eq(st, 409, f'create inside hidden nested folder {st} {j}')
            st, j, _ = japi(srv, 'POST', '/files', {'id': C, 'name': 'e114-deep.txt', 'kind': 'code', 'size': len(v2), 'parent': 'root', 'mime': 'text/plain'}, cookie=c)
            eq(st, 409, f'POST sync escaping hidden child {st} {j}'); eq(j.get('code'), 'IN_TRASH', 'post sync code')
            st, j, _ = japi(srv, 'POST', '/files/batch', {'action': 'move', 'ids': [C], 'parent': 'root', 'onConflict': 'rename'}, cookie=c)
            eq(st, 200, f'batch move response {st} {j}')
            eq(j.get('summary', {}).get('failed'), 1, f'batch move must fail {j}')
            eq(j['results'][0].get('status'), 'failed', f'batch move result {j}')
            st, j, _ = japi(srv, 'POST', '/files/batch', {'action': 'rename', 'ids': [C], 'names': {C: 'escape.txt'}}, cookie=c)
            eq(st, 200, f'batch rename response {st} {j}'); eq(j.get('summary', {}).get('failed'), 1, f'batch rename must fail {j}')
            st, j, _ = japi(srv, 'PATCH', f'/files/{C}', {'trashed': True}, cookie=c)
            eq(st, 409, f'PATCH trash flag on hidden child must fail {st} {j}'); eq(j.get('code'), 'IN_TRASH', 'patch trash code')
            itC = find_item(srv, c, C); eq(itC.get('parent'), G, 'child still under G'); ok(not itC.get('trashed'), 'child not marked trashed')
            st, _, _ = http(srv, 'GET', f'/files/{C}/download', cookie=c); eq(st, 404, 'still hidden after batch attempts')

            # 恢复父文件夹后子文件恢复访问（E82 语义未被破坏）
            trash(srv, c, F, False)
            st, d, _ = http(srv, 'GET', f'/files/{C}/download', cookie=c); eq(st, 200, 'download after restore F'); eq(d, v2, 'restored body')
            st, _, _ = http(srv, 'GET', f'/files/{C}/preview', cookie=c); eq(st, 200, 'preview after restore F')
        test('1. 父/祖父文件夹入回收站后子文件直链/上传/秒传/编辑/版本/移动全部拦截，恢复父文件夹后恢复', ancestor_isolation)

        # ── 2. 分享不暴露回收站子树 ──
        def share_isolation():
            F = create_folder(srv, c, 'e114-share-F')
            G = create_folder(srv, c, 'e114-share-G', parent=F)
            content = b'E114-shared-secret-' + os.urandom(8)
            C = create_file_with_content(srv, c, 'e114-share-child.txt', content, parent=G)
            st, j, _ = japi(srv, 'POST', '/shares', {'ids': [C], 'perm': 'download', 'expiryDays': 1}, cookie=c)
            eq(st, 201, f'create child share {st} {j}'); slug = j['slug']
            st, j, _ = japi(srv, 'GET', f'/s/{slug}', headers={'Accept': 'application/json'}, cookie=None)
            eq(st, 200, f'share before trash {st} {j}')
            ok(any(it.get('id') == C for it in j.get('items', [])), f'share lists child before trash {j}')
            st, d, _ = http(srv, 'GET', f'/s/{slug}/content/{C}', cookie=None)
            eq(st, 200, 'share content before trash'); eq(d, content, 'share bytes before')

            trash(srv, c, F, True)
            st, j, _ = japi(srv, 'GET', f'/s/{slug}', headers={'Accept': 'application/json'}, cookie=None)
            eq(st, 200, f'share after trash {st} {j}')
            eq(j.get('items'), [], f'share must not list hidden child {j}')
            st, d, _ = http(srv, 'GET', f'/s/{slug}/content/{C}', cookie=None)
            eq(st, 404, f'share content hidden child {st} {d[:80]}')
            ok(content not in d, 'share content leaked')
            st, d, _ = http(srv, 'GET', f'/s/{slug}/zip', cookie=None)
            eq(st, 404, f'share zip hidden child {st}')
            st, j, _ = japi(srv, 'POST', '/shares', {'ids': [C], 'perm': 'download', 'expiryDays': 1}, cookie=c)
            eq(st, 400, f'create share for hidden child must fail {st} {j}')
            # 文件夹分享：子文件随父文件夹一起被隐藏
            trash(srv, c, F, False)
            st, j, _ = japi(srv, 'POST', '/shares', {'ids': [F], 'perm': 'download', 'expiryDays': 1}, cookie=c)
            eq(st, 201, f'create folder share {st} {j}'); fslug = j['slug']
            trash(srv, c, G, True)
            st, j, _ = japi(srv, 'GET', f'/s/{fslug}', headers={'Accept': 'application/json'}, cookie=None)
            eq(st, 200, 'folder share after nested trash')
            ok(all(it.get('id') != C for it in j.get('items', [])), f'nested trashed folder child must not appear {j.get("items")}')
            st, d, _ = http(srv, 'GET', f'/s/{fslug}/content/{C}', cookie=None)
            eq(st, 404, f'folder share hidden child content {st}')
        test('2. 已有/新建分享与文件夹分享均不暴露回收站子树内容', share_isolation)

        # ── 3. 搜索 / AI / 打包 / 下载任务 / 批量操作跳过或拒绝回收站子树 ──
        def discovery_and_creation_paths():
            F = create_folder(srv, c, 'e114-discovery-F')
            G = create_folder(srv, c, 'e114-discovery-G', parent=F)
            needle = 'e114hiddenneedle' + uuid.uuid4().hex[:8]
            C = create_file_with_content(srv, c, f'{needle}.txt', b'needle body content ' + os.urandom(8), parent=G)
            # 真实 zip 文件用于压缩包预览
            zbuf = io.BytesIO()
            with zipfile.ZipFile(zbuf, 'w', zipfile.ZIP_DEFLATED) as z: z.writestr('inside.txt', 'ZIP-SECRET-' + needle)
            zbytes = zbuf.getvalue(); sha = hashlib.sha256(zbytes).hexdigest()
            Z = create_item(srv, c, f'{needle}-archive.zip', parent=G)
            upload_simple(srv, c, Z, zbytes, mime='application/zip')
            st, j, _ = japi(srv, 'GET', f'/search?q={urllib.parse.quote(needle)}', cookie=c)
            eq(st, 200, f'search before trash {st} {j}')
            ok(j.get('total', 0) >= 2, f'search finds files before trash {j}')
            st, j, _ = japi(srv, 'GET', f'/files/{Z}/zip', cookie=c); eq(st, 200, f'zip list before {st} {j}')
            st, j, _ = japi(srv, 'POST', '/zip', {'ids': [C]}, cookie=c); eq(st, 201, f'zip job create before {st} {j}')
            st, j, _ = japi(srv, 'POST', '/downloads', {'ids': [C]}, cookie=c); eq(st, 201, f'download create before {st} {j}')
            # 清理这个正常下载任务，避免占用后续
            jid_ok = j.get('id')
            if jid_ok: japi(srv, 'DELETE', f'/downloads/{jid_ok}', cookie=c)

            trash(srv, c, F, True)
            st, j, _ = japi(srv, 'GET', f'/search?q={urllib.parse.quote(needle)}', cookie=c)
            eq(st, 200, f'search after trash {st} {j}')
            eq(j.get('total'), 0, f'search must hide trashed subtree {j}')
            eq(j.get('results'), [], 'search results must be empty')
            st, j, _ = japi(srv, 'GET', f'/ai/summary?id={C}', cookie=c)
            eq(st, 404, f'ai summary hidden child {st} {j}')
            st, j, _ = japi(srv, 'GET', f'/files/{Z}/zip', cookie=c); eq(st, 404, f'zip preview hidden child {st} {j}')
            st, j, _ = japi(srv, 'POST', '/zip', {'ids': [C]}, cookie=c); eq(st, 400, f'zip job hidden child {st} {j}')
            st, j, _ = japi(srv, 'POST', '/downloads', {'ids': [C]}, cookie=c); eq(st, 404, f'download job hidden child {st} {j}')
            st, j, _ = japi(srv, 'POST', '/downloads', {'ids': [Z]}, cookie=c); eq(st, 404, f'download job hidden zip child {st} {j}')
            st, j, _ = japi(srv, 'POST', '/files/batch', {'action': 'move', 'ids': [C], 'parent': 'root', 'onConflict': 'rename'}, cookie=c)
            eq(st, 200, 'batch move hidden child response'); eq(j.get('summary', {}).get('failed'), 1, f'batch move hidden child failed {j}')
            itC = find_item(srv, c, C); eq(itC.get('parent'), G, 'hidden child not moved out')
            # 恢复 F 后搜索/zip/下载恢复
            trash(srv, c, F, False)
            st, j, _ = japi(srv, 'GET', f'/search?q={urllib.parse.quote(needle)}', cookie=c)
            ok(j.get('total', 0) >= 2, f'search restored after untrash {j}')
            st, j, _ = japi(srv, 'GET', f'/files/{Z}/zip', cookie=c); eq(st, 200, 'zip preview restored')
        test('3. 搜索/AI 摘要/压缩包预览/打包任务/下载任务创建/批量移动均拦截回收站子树', discovery_and_creation_paths)

        # ── 4. 下载快照在源进回收站/永久删除后立即失效并清理 payload ──
        def download_snapshot_invalidation():
            def payload_path(jid): return srv.data / 'tmp' / f'download-{jid}.payload'
            def make_job(ids):
                st, j, _ = japi(srv, 'POST', '/downloads', {'ids': ids}, cookie=c)
                eq(st, 201, f'create download job {st} {j}'); jid = j['id']
                wait_job_ready(srv, c, jid)
                return jid
            # A. 文件夹快照 -> 父文件夹进回收站
            F = create_folder(srv, c, 'e114-dl-F')
            data = b'E114-DOWNLOAD-SNAPSHOT-' + os.urandom(24)
            C = create_file_with_content(srv, c, 'e114-dl-child.txt', data, parent=F)
            jid = make_job([F])
            st, d, _ = http(srv, 'GET', f'/downloads/{jid}/content', cookie=c); eq(st, 200, 'snapshot before trash')
            with zipfile.ZipFile(io.BytesIO(d)) as zf:
                eq(zf.read('e114-dl-F/e114-dl-child.txt'), data, 'folder snapshot zip bytes before trash')
            ok(payload_path(jid).exists(), f'payload exists before trash {payload_path(jid)}')
            trash(srv, c, F, True)
            st, j, _ = japi(srv, 'GET', f'/downloads/{jid}', cookie=c)
            eq(st, 200, f'job after trash {st} {j}'); eq(j.get('status'), 'cancelled', f'job must cancel after folder trash {j}')
            ok(j.get('error'), 'cancelled job carries error')
            st, d, _ = http(srv, 'GET', f'/downloads/{jid}/content', cookie=c)
            eq(st, 409, f'content after trash must refuse {st}'); ok(data not in d, 'trashed snapshot body leaked')
            ok(not payload_path(jid).exists(), 'payload must be unlinked after trash')
            st, j, _ = japi(srv, 'GET', '/downloads', cookie=c)
            eq(st, 200, 'list downloads'); row = next((x for x in j.get('jobs', []) if x.get('id') == jid), None)
            eq(row.get('status') if row else None, 'cancelled', f'list shows cancelled {row}')
            # 恢复父文件夹不复活旧任务
            trash(srv, c, F, False)
            st, j, _ = japi(srv, 'GET', f'/downloads/{jid}', cookie=c); eq(j.get('status'), 'cancelled', f'old job stays cancelled after restore {j}')
            st, d, _ = http(srv, 'GET', f'/downloads/{jid}/content', cookie=c); eq(st, 409, 'cancelled job content stays 409 after restore')
            st, d, _ = http(srv, 'GET', f'/files/{C}/download', cookie=c); eq(st, 200, 'source file accessible after restore'); eq(d, data, 'source bytes after restore')
            jid2 = make_job([C]); st, d, _ = http(srv, 'GET', f'/downloads/{jid2}/content', cookie=c); eq(st, 200, 'new job works after restore'); eq(d, data, 'new job bytes')
            japi(srv, 'DELETE', f'/downloads/{jid2}', cookie=c)

            # B. 子文件直接进回收站 -> 文件夹快照也失效
            F2 = create_folder(srv, c, 'e114-dl-F2')
            A = create_file_with_content(srv, c, 'e114-dl-a.txt', b'AAA-' + os.urandom(12), parent=F2)
            B = create_file_with_content(srv, c, 'e114-dl-b.txt', b'BBB-' + os.urandom(12), parent=F2)
            jid3 = make_job([F2])
            ok(payload_path(jid3).exists(), 'folder zip payload exists')
            trash(srv, c, A, True)
            st, j, _ = japi(srv, 'GET', f'/downloads/{jid3}', cookie=c)
            eq(j.get('status'), 'cancelled', f'folder zip job cancels when child trashed {j}')
            ok(not payload_path(jid3).exists(), 'folder zip payload unlinked when child trashed')
            st, d, _ = http(srv, 'GET', f'/downloads/{jid3}/content', cookie=c); eq(st, 409, 'folder zip content 409 after child trash')

            # C. 永久删除 -> 快照失效且 payload 删除
            D = create_file_with_content(srv, c, 'e114-dl-delete.txt', b'DELETE-ME-' + os.urandom(16), parent='root')
            jid4 = make_job([D])
            st, d, _ = http(srv, 'GET', f'/downloads/{jid4}/content', cookie=c); eq(st, 200, 'snapshot before delete')
            ok(payload_path(jid4).exists(), 'payload exists before delete')
            st, _, _ = http(srv, 'DELETE', f'/files/{D}', cookie=c); eq(st, 204, 'permanent delete')
            st, j, _ = japi(srv, 'GET', f'/downloads/{jid4}', cookie=c)
            eq(j.get('status'), 'cancelled', f'job cancels after permanent delete {j}')
            ok(not payload_path(jid4).exists(), 'payload unlinked after permanent delete')
            st, d, _ = http(srv, 'GET', f'/downloads/{jid4}/content', cookie=c); eq(st, 409, 'content 409 after permanent delete')

            # D. 永久删除的是父文件夹（文件夹本身未先入回收站）
            F3 = create_folder(srv, c, 'e114-dl-F3')
            E = create_file_with_content(srv, c, 'e114-dl-e.txt', b'PARENT-DEL-' + os.urandom(16), parent=F3)
            jid5 = make_job([E])
            st, _, _ = http(srv, 'DELETE', f'/files/{F3}', cookie=c); eq(st, 204, 'delete parent folder')
            st, j, _ = japi(srv, 'GET', f'/downloads/{jid5}', cookie=c)
            eq(j.get('status'), 'cancelled', f'child job cancels after parent folder delete {j}')
            ok(not payload_path(jid5).exists(), 'child job payload unlinked after parent delete')
            st, d, _ = http(srv, 'GET', f'/downloads/{jid5}/content', cookie=c); eq(st, 409, 'child content 409 after parent delete')
        test('4. 源文件夹/子文件进回收站或永久删除后下载快照立即取消、payload 删除、content 拒绝', download_snapshot_invalidation)

    finally:
        srv.stop()
    passed = sum(1 for _, okk, _ in results if okk)
    print(f"\nE114 回收站祖先隔离与下载快照失效：{passed}/{len(results)} 通过")
    sys.exit(0 if passed == len(results) and results else 1)


if __name__ == '__main__':
    main()