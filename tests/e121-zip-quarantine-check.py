#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E121 文件夹与批量 ZIP 打包下载隔离文件拦截（隔离临时数据/随机端口）。
运行：python3 tests/e121-zip-quarantine-check.py
覆盖：
  1. POST /zip 选中隔离文件、混合选中隔离文件、或选中含隔离子文件的文件夹返回 409 FILE_QUARANTINED 且不创建任务。
  2. POST /zip 后、GET 前文件被隔离时，GET 返回 409 FILE_QUARANTINED，不输出 ZIP，且任务失效。
  3. 含隔离子文件的文件夹 /files/:id/download 返回 409 FILE_QUARANTINED，不输出省略子项的 ZIP。
  4. 健康文件夹与健康批量选择的 /zip 及 /files/:id/download 仍返回完整 ZIP。
"""
import hashlib, io, json, os, shutil, socket, subprocess, sys, time, urllib.error, urllib.request, uuid, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / '.tasks' / 'e121-zip-quarantine'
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
        self.token = 'e121-token-' + uuid.uuid4().hex
        self.tmp = ROOT / ('.tmp-e121-' + name + '-' + str(os.getpid()))
        self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'
        self.proc = None; self.port = 0; self.base = ''; self.log = None

    def start(self):
        self.port = free_port(); self.base = f'http://127.0.0.1:{self.port}'
        self.tmp.mkdir(parents=True, exist_ok=True)
        cfg = {'port': self.port, 'host': '127.0.0.1', 'accessMode': 'account', 'dataDir': str(self.data),
               'token': self.token, 'serveStatic': False, 'injectToken': False, 'quotaGB': 0.3,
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


def upload_simple(srv, cookie, iid, content, mime='text/plain'):
    st, j, _ = japi(srv, 'POST', f'/files/{iid}/uploads',
                    {'size': len(content), 'parts': 1, 'mime': mime, 'fingerprint': hashlib.sha256(content).hexdigest()}, cookie=cookie)
    ok(st in (200, 201), f'init upload {iid}: {st} {j}')
    st, _, _ = http(srv, 'PUT', f'/uploads/{iid}/parts/0', raw=content,
                    headers={'Content-Type': 'application/octet-stream'}, cookie=cookie)
    eq(st, 204, f'put part {iid}')
    st, j, _ = japi(srv, 'POST', f'/uploads/{iid}/complete', {}, cookie=cookie)
    eq(st, 200, f'complete upload {iid}: {st} {j}')
    return j


def create_file_with_content(srv, cookie, name, content, parent='root'):
    iid = create_item(srv, cookie, name, mime='text/plain', parent=parent)
    upload_simple(srv, cookie, iid, content)
    return iid


def corrupt_and_quarantine(srv, cookie, iid):
    (srv.data / 'blobs' / iid).write_bytes(b'x')
    st, j, _ = japi(srv, 'POST', '/diagnostics/quarantine', {'ids': [iid]}, cookie=cookie)
    eq(st, 200, f'quarantine trigger {st} {j}')
    ok(any(x.get('id') == iid for x in j.get('quarantined', [])), f'quarantined list {j}')


def zip_post(srv, cookie, ids, name=None):
    body = {'ids': ids}
    if name: body['name'] = name
    return japi(srv, 'POST', '/zip', body, cookie=cookie)


def zip_bytes(buf, expect_inner=None):
    with zipfile.ZipFile(io.BytesIO(buf)) as z:
        names = z.namelist()
        ok(any(not n.endswith('/') for n in names), f'zip has files {names}')
        if expect_inner:
            for fname, content in expect_inner.items():
                ok(any(n.endswith(fname) for n in names), f'zip missing {fname}: {names}')
                ok(any(z.read(n) == content for n in names if n.endswith(fname)), f'zip bytes mismatch {fname}')
        return names


def main():
    srv = Server('main'); srv.start()
    try:
        c = login_admin(srv)
        state = {}

        # 1. POST /zip 选中隔离文件/混合选择/含隔离子项的文件夹均 409
        def post_zip_rejects_quarantine():
            C = create_file_with_content(srv, c, 'e121-q.txt', b'quarantine-zip-secret')
            H = create_file_with_content(srv, c, 'e121-healthy.txt', b'healthy-zip-bytes')
            F = create_folder(srv, c, 'e121-mixed-folder')
            HC = create_file_with_content(srv, c, 'e121-ok-child.txt', b'ok-child-bytes', parent=F)
            QC = create_file_with_content(srv, c, 'e121-q-child.txt', b'quarantine-child-secret', parent=F)
            corrupt_and_quarantine(srv, c, C)
            corrupt_and_quarantine(srv, c, QC)
            st, j, _ = zip_post(srv, c, [C])
            eq(st, 409, f'POST /zip single quarantined file must be 409 got {st} {j}')
            eq(j.get('code'), 'FILE_QUARANTINED', f'single quarantine code {j}')
            st, j, _ = zip_post(srv, c, [C, H])
            eq(st, 409, f'POST /zip mixed selection must be 409 got {st} {j}')
            eq(j.get('code'), 'FILE_QUARANTINED', f'mixed quarantine code {j}')
            st, j, _ = zip_post(srv, c, [F])
            eq(st, 409, f'POST /zip folder with quarantined child must be 409 got {st} {j}')
            eq(j.get('code'), 'FILE_QUARANTINED', f'folder quarantine code {j}')
            state.update(C=C, H=H, F=F, HC=HC, QC=QC)
        test('E121-A 1. POST /zip 拦截隔离文件、混合选择与含隔离子项的文件夹（409 FILE_QUARANTINED）', post_zip_rejects_quarantine)

        # 2. POST /zip 后、GET 前文件被隔离 → GET 409 且任务失效
        def get_zip_rechecks_live_quarantine():
            F = create_folder(srv, c, 'e121-late-folder')
            X = create_file_with_content(srv, c, 'e121-late-child.txt', b'late-quarantine-secret', parent=F)
            st, j, _ = zip_post(srv, c, [F])
            eq(st, 201, f'POST /zip before quarantine {st} {j}')
            zid = j.get('zipId'); ok(zid, f'zipId missing {j}')
            corrupt_and_quarantine(srv, c, X)
            st, data, h = http(srv, 'GET', f'/zip/{zid}', cookie=c)
            eq(st, 409, f'GET /zip after child quarantine must be 409 got {st} len={len(data)}')
            try: jj = json.loads(data.decode('utf-8'))
            except Exception: jj = {}
            eq(jj.get('code'), 'FILE_QUARANTINED', f'GET zip quarantine code {jj}')
            ok(b'PK\x03\x04' != data[:4] and b'late-quarantine-secret' not in data and b'e121-late-child' not in data, 'GET zip must not emit zip bytes')
            st2, _, _ = japi(srv, 'GET', f'/zip/{zid}', cookie=c)
            eq(st2, 404, f'zip job must be invalidated after quarantine 409 got {st2}')
        test('E121-B 2. ZIP 任务创建后子文件才隔离：GET 返回 409 FILE_QUARANTINED、不输出字节且任务失效', get_zip_rechecks_live_quarantine)

        # 3. 文件夹直链 /files/:id/download 检查隔离
        def folder_direct_download_rejects_quarantine():
            F = state['F']; F2 = create_folder(srv, c, 'e121-late-folder')
            # 用已隔离子项的文件夹 F 与状态更新后的 F2（其子件 X 已在上一组隔离）
            st, data, _ = http(srv, 'GET', f'/files/{F}/download', cookie=c)
            eq(st, 409, f'/files/F/download with quarantined child must be 409 got {st} len={len(data)}')
            try: j = json.loads(data.decode('utf-8'))
            except Exception: j = {}
            eq(j.get('code'), 'FILE_QUARANTINED', f'direct folder quarantine code {j}')
            ok(b'PK\x03\x04' != data[:4], 'direct folder download must not emit ZIP bytes')
            # 新建文件夹，先隔离子件再请求直链，避免依赖前一组状态
            F3 = create_folder(srv, c, 'e121-direct-folder')
            Y = create_file_with_content(srv, c, 'e121-direct-child.txt', b'direct-child-secret', parent=F3)
            corrupt_and_quarantine(srv, c, Y)
            st, data, _ = http(srv, 'GET', f'/files/{F3}/download', cookie=c)
            eq(st, 409, f'/files/new/download with quarantined child must be 409 got {st}')
            j = json.loads(data.decode('utf-8') or '{}')
            eq(j.get('code'), 'FILE_QUARANTINED', f'direct new folder code {j}')
            st, data, _ = http(srv, 'GET', f'/files/{F3}/download', headers={'Range': 'bytes=0-'}, cookie=c)
            eq(st, 409, f'direct folder with Range must also 409 got {st}')
        test('E121-C 3. 含隔离子文件的文件夹 /files/:id/download 返回 409 FILE_QUARANTINED', folder_direct_download_rejects_quarantine)

        # 4. 健康文件夹与健康批量选择仍完整可用
        def healthy_zip_still_works():
            G = create_folder(srv, c, 'e121-good-folder')
            G1 = create_file_with_content(srv, c, 'e121-good-child.txt', b'good-child-bytes', parent=G)
            H = state.get('H') or create_file_with_content(srv, c, 'e121-healthy.txt', b'healthy-zip-bytes')
            st, j, _ = zip_post(srv, c, [G, H])
            eq(st, 201, f'POST /zip healthy mixed {st} {j}')
            zid = j['zipId']
            st, data, h = http(srv, 'GET', f'/zip/{zid}', cookie=c)
            eq(st, 200, f'GET /zip healthy must be 200 got {st}')
            ok('application/zip' in (h.get('Content-Type') or ''), 'zip content type')
            zip_bytes(data, {'e121-good-child.txt': b'good-child-bytes', 'e121-healthy.txt': b'healthy-zip-bytes'})
            st, data, h = http(srv, 'GET', f'/files/{G}/download', cookie=c)
            eq(st, 200, f'/files/G/download healthy must be 200 got {st}')
            zip_bytes(data, {'e121-good-child.txt': b'good-child-bytes'})
            st, data2, _ = http(srv, 'GET', f'/files/{G1}/download', cookie=c)
            eq(st, 200, 'single healthy file download 200'); eq(data2, b'good-child-bytes', 'single healthy file bytes')
        test('E121-D 4. 健康文件夹与健康批量选择 ZIP 条目和字节完整', healthy_zip_still_works)

    finally:
        srv.stop()
    passed = sum(1 for _, p, _ in results if p)
    print(f'\nE121 结果: {passed}/{len(results)} 组通过')
    sys.exit(0 if passed == len(results) else 1)


if __name__ == '__main__':
    main()