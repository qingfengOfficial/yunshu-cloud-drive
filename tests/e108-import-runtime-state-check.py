#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E108 整库导入后清理运行时任务与缓存（隔离临时数据/随机端口）。
运行：python3 tests/e108-import-runtime-state-check.py
覆盖：
  1. 导入前已生成的下载快照任务在导入后 404，旧 payload 与 download-jobs.json 删除；
  2. 断点上传 manifest/分片在导入后被删除，旧 complete 返回 404；
  3. 旧 zip 任务导入后 404，zip-jobs.json 删除；
  4. 导入后只列出恢复的数据、TMP 无旧上传残留，恢复文件可新建下载并读回正确内容。
"""
import hashlib, io, json, os, shutil, socket, subprocess, sys, time, urllib.error, urllib.request, uuid, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / '.tasks' / 'e108-import-runtime-state'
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
        import traceback; traceback.print_exc(limit=6)


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


class Server:
    def __init__(self, name):
        self.name = name
        self.token = 'e108-token-' + uuid.uuid4().hex
        self.tmp = ROOT / ('.tmp-e108-' + name + '-' + str(os.getpid()))
        self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'
        self.proc = None; self.port = 0; self.base = ''

    @property
    def runtime(self):
        return self.data / 'tmp'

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


def create_file(srv, cookie, name, kind='code', mime='text/plain'):
    fid = 'f' + uuid.uuid4().hex[:12]
    st, j, _ = japi(srv, 'POST', '/files', {'id': fid, 'name': name, 'kind': kind, 'size': 0, 'parent': 'root', 'mime': mime}, cookie=cookie)
    ok(st in (200, 201), f'create file {name}: {st} {j}')
    return fid


def start_upload(srv, cookie, fid, content, complete=True):
    st, j, _ = japi(srv, 'POST', f'/files/{fid}/uploads',
                    {'size': len(content), 'parts': 1, 'partSize': 512 * 1024, 'mime': 'text/plain',
                     'fingerprint': hashlib.sha256(content).hexdigest()}, cookie=cookie)
    ok(st in (200, 201), f'upload session: {st} {j}')
    st, _, _ = http(srv, 'PUT', f'/uploads/{fid}/parts/0', raw=content,
                    headers={'Content-Type': 'application/octet-stream'}, cookie=cookie)
    eq(st, 204, 'put part')
    if complete:
        st, j, _ = japi(srv, 'POST', f'/uploads/{fid}/complete', {}, cookie=cookie)
        eq(st, 200, f'complete upload {st} {j}')


def upload_bytes(srv, cookie, name, content):
    fid = create_file(srv, cookie, name)
    start_upload(srv, cookie, fid, content)
    return fid


def wait_download_ready(srv, cookie, job_id, timeout=12):
    end = time.time() + timeout
    while time.time() < end:
        st, j, _ = japi(srv, 'GET', f'/downloads/{job_id}', cookie=cookie)
        if st == 200 and j.get('status') in ('ready', 'completed'):
            return j
        if st == 200 and j.get('status') == 'failed':
            raise AssertionError('download prepare failed: ' + str(j))
        time.sleep(0.15)
    raise AssertionError('download job not ready in time')


def upload_temp_files(srv):
    if not srv.runtime.exists(): return []
    return [n for n in os.listdir(srv.runtime) if n.endswith('.upload.json') or '.part.' in n]


def main():
    srvSrc = Server('src'); srvDst = Server('dst')
    srvSrc.start(); srvDst.start()
    try:
        c_src = login_admin(srvSrc); c_dst = login_admin(srvDst)
        restored_name = 'E108 恢复文件.txt'
        restored_bytes = ('RESTORED-E108-' + uuid.uuid4().hex).encode('utf-8')
        upload_bytes(srvSrc, c_src, restored_name, restored_bytes)
        st, exported, _ = http(srvSrc, 'GET', '/export', cookie=c_src)
        eq(st, 200, f'src export {st}: {exported[:120]!r}')
        ok(exported[:2] == b'PK', 'export zip')

        old_name = 'E108 旧文件.txt'
        old_bytes = ('OLD-E108-SECRET-' + uuid.uuid4().hex).encode('utf-8')
        old_id = upload_bytes(srvDst, c_dst, old_name, old_bytes)
        # 旧下载快照任务
        st, dl, _ = japi(srvDst, 'POST', '/downloads', {'ids': [old_id]}, cookie=c_dst)
        eq(st, 201, f'create download job {st} {dl}')
        dl_id = dl['id']
        wait_download_ready(srvDst, c_dst, dl_id)
        st, body, _ = http(srvDst, 'GET', f'/downloads/{dl_id}/content', cookie=c_dst)
        eq(st, 200, f'old download content before import {st}')
        eq(body, old_bytes, 'old download content bytes')
        # 旧 zip 任务
        st, zj, _ = japi(srvDst, 'POST', '/zip', {'ids': [old_id]}, cookie=c_dst)
        eq(st, 201, f'create zip job {st} {zj}')
        zip_id = zj['zipId']
        # 旧断点上传（不 complete）
        start_upload(srvDst, c_dst, old_id, b'NEW-OLD-UPLOAD-CONTENT', complete=False)
        ok((srvDst.data / 'download-jobs.json').exists(), 'download-jobs.json prior to import')
        ok((srvDst.data / 'zip-jobs.json').exists(), 'zip-jobs.json prior to import')
        ok((srvDst.runtime / f'{old_id}.upload.json').exists(), 'upload manifest prior to import')
        ok((srvDst.runtime / f'{old_id}.part.0').exists(), 'upload part prior to import')
        payload_path = srvDst.runtime / f'download-{dl_id}.payload'
        ok(payload_path.exists(), 'download payload prior to import')

        st, imp, _ = japi(srvDst, 'POST', '/import', raw=exported, headers={'Content-Type': 'application/zip'}, cookie=c_dst)
        eq(st, 200, f'import dst {st} {imp}')
        cr = imp.get('clearedRuntime') or {}
        eq(cr.get('uploads'), 1, f'cleared uploads count {cr}')
        eq(cr.get('downloadJobs'), 1, f'cleared download jobs count {cr}')
        eq(cr.get('zipJobs'), 1, f'cleared zip jobs count {cr}')

        def old_download_gone():
            st, j, _ = japi(srvDst, 'GET', '/downloads', cookie=c_dst)
            eq(st, 200, f'list downloads {st} {j}')
            eq(len(j.get('jobs') or []), 0, f'old download jobs listed {j}')
            st, j2, _ = japi(srvDst, 'GET', f'/downloads/{dl_id}/content', cookie=c_dst)
            eq(st, 404, f'old download snapshot must 404 {st} {j2}')
            ok(not payload_path.exists(), 'old download payload deleted')
            ok(not (srvDst.data / 'download-jobs.json').exists(), 'download-jobs.json removed')
        test('导入后旧下载快照任务 404，payload 与 download-jobs.json 已删除', old_download_gone)

        def old_upload_gone():
            ok(not (srvDst.runtime / f'{old_id}.upload.json').exists(), 'upload manifest deleted')
            ok(not (srvDst.runtime / f'{old_id}.part.0').exists(), 'upload part deleted')
            eq(upload_temp_files(srvDst), [], 'no upload temp leftovers')
            st, j, _ = japi(srvDst, 'POST', f'/uploads/{old_id}/complete', {}, cookie=c_dst)
            eq(st, 404, f'old upload complete must fail {st} {j}')
        test('导入后断点上传 manifest/分片被删除，旧 complete 返回 404', old_upload_gone)

        def old_zip_gone():
            ok(not (srvDst.data / 'zip-jobs.json').exists(), 'zip-jobs.json removed')
            st, data, _ = http(srvDst, 'GET', f'/zip/{zip_id}', cookie=c_dst)
            eq(st, 404, f'old zip job must 404 {st}')
        test('导入后旧 zip 打包任务 404，zip-jobs.json 已删除', old_zip_gone)

        def restored_works():
            st, j, _ = japi(srvDst, 'GET', '/files', cookie=c_dst)
            eq(st, 200, f'list restored files {st} {j}')
            files = j if isinstance(j, list) else j.get('files', [])
            names = [x.get('name') for x in files]
            eq(names, [restored_name], f'only restored file expected {names}')
            new_id = files[0]['id']
            # 新下载任务在恢复后正常生成并返回恢复内容
            st, dl, _ = japi(srvDst, 'POST', '/downloads', {'ids': [new_id]}, cookie=c_dst)
            eq(st, 201, f'create post-import download {st} {dl}')
            wait_download_ready(srvDst, c_dst, dl['id'])
            st, body, _ = http(srvDst, 'GET', f"/downloads/{dl['id']}/content", cookie=c_dst)
            eq(st, 200, f'post-import download content {st}')
            eq(body, restored_bytes, 'restored download bytes')
            eq(upload_temp_files(srvDst), [], 'no upload temp leftovers after post-import download')
        test('导入后仅恢复文件可列出，TMP 无旧上传残留，恢复文件可正常下载并读回正确内容', restored_works)

    finally:
        srvSrc.stop(); srvDst.stop()

    bad = [r for r in results if not r[1]]
    print(f'\n{len(results) - len(bad)}/{len(results)} passed')
    if bad: sys.exit(1)


if __name__ == '__main__':
    main()