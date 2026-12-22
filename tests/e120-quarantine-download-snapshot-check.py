#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E120 隔离文件下载快照失效与新建下载拦截（隔离临时数据/随机端口）。
运行：python3 tests/e120-quarantine-download-snapshot-check.py
覆盖：
  1. 已有 ready 单文件下载快照的文件被隔离后，旧任务取消、payload 删除、content 返回 409，且不误伤其他健康文件任务。
  2. 包含隔离子文件的文件夹 ZIP 快照同样取消并删除 payload。
  3. 隔离后新建单文件下载任务返回 409 FILE_QUARANTINED，不创建任务。
  4. 隔离后新建包含隔离子文件的文件夹下载任务返回 409 FILE_QUARANTINED，不创建任务。
"""
import hashlib, io, json, os, shutil, socket, subprocess, sys, time, urllib.error, urllib.request, uuid, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / '.tasks' / 'e120-quarantine-download-snapshot'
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
        self.token = 'e120-token-' + uuid.uuid4().hex
        self.tmp = ROOT / ('.tmp-e120-' + name + '-' + str(os.getpid()))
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


def put_part(srv, cookie, iid, idx, data):
    return http(srv, 'PUT', f'/uploads/{iid}/parts/{idx}', raw=data,
                headers={'Content-Type': 'application/octet-stream'}, cookie=cookie)[0]


def upload_simple(srv, cookie, iid, content, mime='text/plain'):
    body = {'size': len(content), 'parts': 1, 'mime': mime, 'fingerprint': hashlib.sha256(content).hexdigest()}
    st, j, _ = japi(srv, 'POST', f'/files/{iid}/uploads', body, cookie=cookie)
    ok(st in (200, 201), f'init upload {iid}: {st} {j}')
    eq(put_part(srv, cookie, iid, 0, content), 204, f'put part {iid}')
    st, j, _ = japi(srv, 'POST', f'/uploads/{iid}/complete', {}, cookie=cookie)
    eq(st, 200, f'complete upload {iid}: {st} {j}')
    return j


def create_file_with_content(srv, cookie, name, content, parent='root', mime='text/plain'):
    iid = create_item(srv, cookie, name, mime=mime, parent=parent)
    upload_simple(srv, cookie, iid, content, mime=mime)
    return iid


def make_job(srv, cookie, ids):
    st, j, _ = japi(srv, 'POST', '/downloads', {'ids': ids}, cookie=cookie)
    eq(st, 201, f'create download job {ids} {st} {j}')
    return j['id']


def wait_job(srv, cookie, job_id, status='ready', timeout=15):
    end = time.time() + timeout
    last = None
    while time.time() < end:
        st, j, _ = japi(srv, 'GET', f'/downloads/{job_id}', cookie=cookie)
        last = j
        if st == 200 and j.get('status') == status: return j
        if st == 200 and j.get('status') == 'failed': raise AssertionError('download prepare failed: ' + str(j))
        time.sleep(0.12)
    raise AssertionError(f'download job not {status} in time: {last}')


def corrupt_and_quarantine(srv, cookie, iid):
    (srv.data / 'blobs' / iid).write_bytes(b'x')  # 破坏大小，使诊断判定 broken 并允许隔离
    st, j, _ = japi(srv, 'POST', '/diagnostics/quarantine', {'ids': [iid]}, cookie=cookie)
    eq(st, 200, f'quarantine trigger {st} {j}')
    ok(any(x.get('id') == iid for x in j.get('quarantined', [])), f'quarantined list {j}')
    ok(any(p.name.startswith(iid + '.corrupt-') for p in (srv.data / 'blobs').iterdir()), 'corrupt blob kept')


def payload_path(srv, job_id):
    return srv.data / 'tmp' / ('download-' + job_id + '.payload')


def jobs(srv, cookie):
    st, j, _ = japi(srv, 'GET', '/downloads', cookie=cookie)
    eq(st, 200, f'list download jobs {st}')
    return j.get('jobs', [])


def main():
    srv = Server('main'); srv.start()
    try:
        c = login_admin(srv)

        # 1. 单文件快照失效 + 不误伤其他健康任务
        state = {}
        def single_snapshot_invalidated():
            C = create_file_with_content(srv, c, 'e120-qfile.txt', b'quarantine-snapshot-secret')
            H = create_file_with_content(srv, c, 'e120-healthy.txt', b'healthy-download-bytes')
            jc = make_job(srv, c, [C]); wait_job(srv, c, jc)
            jh = make_job(srv, c, [H]); wait_job(srv, c, jh)
            st, d, _ = http(srv, 'GET', f'/downloads/{jc}/content', cookie=c)
            eq(st, 200, 'snapshot content before quarantine'); eq(d, b'quarantine-snapshot-secret', 'snapshot bytes before quarantine')
            ok(payload_path(srv, jc).exists(), 'payload exists before quarantine')
            corrupt_and_quarantine(srv, c, C)
            old = next((x for x in jobs(srv, c) if x.get('id') == jc), None)
            ok(old is not None, f'old job still listed {old}')
            eq(old.get('status'), 'cancelled', f'old job must be cancelled after quarantine {old}')
            ok(not payload_path(srv, jc).exists(), 'old payload must be deleted after quarantine')
            st, d, _ = http(srv, 'GET', f'/downloads/{jc}/content', cookie=c)
            eq(st, 409, f'cancelled snapshot content must be 409 got {st}')
            ok(b'quarantine-snapshot-secret' not in d, 'cancelled snapshot must not leak old bytes')
            st, j, _ = japi(srv, 'GET', f'/downloads/{jc}', cookie=c)
            ok(j.get('status') == 'cancelled', f'job detail cancelled {j}')
            # 健康文件的任务与快照不受影响
            hjob = next((x for x in jobs(srv, c) if x.get('id') == jh), None)
            eq(hjob.get('status'), 'ready', f'healthy job stays ready {hjob}')
            st, d, _ = http(srv, 'GET', f'/downloads/{jh}/content', cookie=c)
            eq(st, 200, 'healthy snapshot still 200'); eq(d, b'healthy-download-bytes', 'healthy snapshot bytes')
            state.update(C=C, H=H, jh=jh)
        test('E120-A 1. 单文件快照在隔离后取消并删 payload，健康任务不受影响', single_snapshot_invalidated)

        # 2. 文件夹 ZIP 快照失效
        def folder_zip_snapshot_invalidated():
            F = create_folder(srv, c, 'e120-folder')
            X = create_file_with_content(srv, c, 'e120-inner.txt', b'folder-secret-bytes', parent=F)
            jid = make_job(srv, c, [F]); wait_job(srv, c, jid)
            st, data, _ = http(srv, 'GET', f'/downloads/{jid}/content', cookie=c)
            eq(st, 200, 'folder zip before quarantine')
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                names = z.namelist(); ok(any(n.endswith('e120-inner.txt') for n in names), f'zip entries {names}')
                ok(any(z.read(n) == b'folder-secret-bytes' for n in names if not n.endswith('/')), 'zip has inner bytes')
            ok(payload_path(srv, jid).exists(), 'zip payload exists before quarantine')
            corrupt_and_quarantine(srv, c, X)
            old = next((x for x in jobs(srv, c) if x.get('id') == jid), None)
            ok(old is not None, f'zip job still listed {old}')
            eq(old.get('status'), 'cancelled', f'zip job must be cancelled after child quarantine {old}')
            ok(not payload_path(srv, jid).exists(), 'zip payload must be deleted')
            st, d, _ = http(srv, 'GET', f'/downloads/{jid}/content', cookie=c)
            eq(st, 409, f'cancelled zip content must be 409 got {st}')
            state.update(F=F, X=X)
        test('E120-B 2. 包含隔离子文件的文件夹 ZIP 快照取消并删 payload', folder_zip_snapshot_invalidated)

        # 3. 新建单文件下载任务被 FILE_QUARANTINED 拒绝
        def new_single_job_rejected():
            C = state['C']
            before = len(jobs(srv, c))
            st, j, _ = japi(srv, 'POST', '/downloads', {'ids': [C]}, cookie=c)
            eq(st, 409, f'new job for quarantined file must be 409 got {st} {j}')
            eq(j.get('code'), 'FILE_QUARANTINED', f'quarantine create code {j}')
            eq(len(jobs(srv, c)), before, 'no new download job created for quarantined file')
        test('E120-C 3. 隔离后新建单文件下载任务返回 409 FILE_QUARANTINED 且不建任务', new_single_job_rejected)

        # 4. 新建包含隔离子文件的文件夹下载任务被拒绝
        def new_folder_job_rejected():
            F = state['F']
            before = len(jobs(srv, c))
            st, j, _ = japi(srv, 'POST', '/downloads', {'ids': [F]}, cookie=c)
            eq(st, 409, f'new folder job with quarantined child must be 409 got {st} {j}')
            eq(j.get('code'), 'FILE_QUARANTINED', f'folder quarantine create code {j}')
            eq(len(jobs(srv, c)), before, 'no new download job created for folder with quarantined child')
        test('E120-D 4. 隔离后新建包含隔离子文件的文件夹下载任务返回 409 FILE_QUARANTINED', new_folder_job_rejected)

    finally:
        srv.stop()
    passed = sum(1 for _, p, _ in results if p)
    print(f'\nE120 结果: {passed}/{len(results)} 组通过')
    sys.exit(0 if passed == len(results) else 1)


if __name__ == '__main__':
    main()