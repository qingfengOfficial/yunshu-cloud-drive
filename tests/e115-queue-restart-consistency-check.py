#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E115 上传/下载队列跨重启、ack 生命周期与整库/成员删除恢复一致性（隔离临时数据/随机端口）。
运行：python3 tests/e115-queue-restart-consistency-check.py
覆盖：
  1. 断点上传跨真实进程重启可恢复：resumed/received 正确，补齐分片后内容一致。
  2. 下载任务跨重启：ready 任务与 Range 保持；模拟 preparing 崩溃自动重新准备；不存在 owner 的遗留任务与 payload 加载时清理。
  3. 下载 ack 生命周期：pause 后旧 ack 失效；DELETE 取消后旧 ack 409 且 payload/.tmp 清理；failed 状态旧 ack 不能复活；retry 清空旧 pending。
  4. 存在活动下载流时整库导入：旧流断开、旧 payload/断点上传清除、旧 close 回调不重建 download-jobs.json，导入后新任务可用。
  5. 删除成员账户清理该成员下载任务/快照与断点上传，管理员自身队列不受影响。
"""
import hashlib, io, json, os, shutil, socket, subprocess, sys, time, urllib.error, urllib.parse, urllib.request, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / '.tasks' / 'e115-queue-restart-consistency'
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
        self.token = 'e115-token-' + uuid.uuid4().hex
        self.tmp = ROOT / ('.tmp-e115-' + name + '-' + str(os.getpid()))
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

    def stop_process(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try: self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired: self.proc.kill(); self.proc.wait(timeout=2)
        self.proc = None
        if self.log:
            try: self.log.close()
            except Exception: pass
            self.log = None

    def cleanup(self):
        self.stop_process()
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


def hget(headers, name):
    for k, v in headers.items():
        if k.lower() == name.lower(): return v
    return None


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


def create_file_with_content(srv, cookie, name, content, mime='text/plain'):
    iid = create_item(srv, cookie, name, mime=mime)
    upload_simple(srv, cookie, iid, content, mime=mime)
    return iid


def wait_job_ready(srv, cookie, job_id, timeout=15, allow=('ready', 'completed')):
    end = time.time() + timeout
    last = None
    while time.time() < end:
        st, j, _ = japi(srv, 'GET', f'/downloads/{job_id}', cookie=cookie)
        last = (st, j)
        if st == 200 and j.get('status') in allow: return j
        if st == 200 and j.get('status') == 'failed': raise AssertionError('download prepare failed: ' + str(j))
        time.sleep(0.1)
    raise AssertionError(f'download job not ready in time: {last}')


def wait_status(srv, cookie, job_id, statuses, timeout=10):
    end = time.time() + timeout
    last = None
    while time.time() < end:
        st, j, _ = japi(srv, 'GET', f'/downloads/{job_id}', cookie=cookie)
        last = (st, j)
        if st == 200 and j.get('status') in statuses: return j
        time.sleep(0.08)
    raise AssertionError(f'download job status not in {statuses}: {last}')


def download_payload(srv, jid):
    return srv.data / 'tmp' / f'download-{jid}.payload'


def jobs_file(srv):
    return srv.data / 'download-jobs.json'


def read_jobs(srv):
    return json.loads(jobs_file(srv).read_text(encoding='utf-8'))


def write_jobs(srv, obj):
    jobs_file(srv).write_text(json.dumps(obj, ensure_ascii=False), encoding='utf-8')


def main():
    srv = Server('main'); srv.start()
    try:
        c = login_admin(srv)

        # ── 1. 断点上传跨真实进程重启 ──
        def upload_restart():
            nonlocal c
            content = bytes((i * 37 + 11) % 256 for i in range(150000))
            iid = create_item(srv, c, 'e115-resume.bin', mime='application/octet-stream')
            st, j, _ = init_upload(srv, c, iid, content, part_size=65536, parts=3, mime='application/octet-stream')
            eq(st, 201, f'upload init {st} {j}')
            eq(j.get('uploadId'), iid, 'upload id')
            eq(put_part(srv, c, iid, 0, content[:65536]), 204, 'part0 before restart')
            eq(put_part(srv, c, iid, 2, content[131072:]), 204, 'part2 before restart')
            srv.stop_process(); srv.start()
            c = login_admin(srv)
            st, j, _ = init_upload(srv, c, iid, content, part_size=65536, parts=3, mime='application/octet-stream')
            eq(st, 200, f'upload resume after restart {st} {j}')
            eq(j.get('resumed'), True, 'resumed flag')
            eq(sorted(j.get('received') or []), [0, 2], 'received parts after restart')
            eq(put_part(srv, c, iid, 1, content[65536:131072]), 204, 'part1 after restart')
            st, j, _ = japi(srv, 'POST', f'/uploads/{iid}/complete', {}, cookie=c)
            eq(st, 200, f'complete after restart {st} {j}')
            st, d, _ = http(srv, 'GET', f'/files/{iid}/content', cookie=c)
            eq(st, 200, 'content after restart upload')
            eq(hashlib.sha256(d).hexdigest(), hashlib.sha256(content).hexdigest(), 'content hash after resume')
            return None
        test('upload_restart', upload_restart)

        # ── 2. 下载跨重启与孤儿任务清理 ──
        def download_restart():
            nonlocal c
            content = bytes((i * 19 + 3) % 256 for i in range(100000))
            iid = create_file_with_content(srv, c, 'e115-download.bin', content, mime='application/octet-stream')
            st, j, _ = japi(srv, 'POST', '/downloads', {'ids': [iid]}, cookie=c)
            eq(st, 201, f'create download job {st} {j}')
            jid = j['id']; sha = hashlib.sha256(content).hexdigest()
            j = wait_job_ready(srv, c, jid)
            eq(j.get('sha256'), sha, 'job sha before restart')
            payload = download_payload(srv, jid); ok(payload.exists(), 'payload before restart')
            srv.stop_process()
            jobs = read_jobs(srv)
            ok(jid in jobs, 'job persisted in download-jobs.json')
            jobs[jid]['status'] = 'downloading'; jobs[jid]['updated'] = int(time.time() * 1000)
            orphan_id = 'dl' + uuid.uuid4().hex[:28]
            orphan = json.loads(json.dumps(jobs[jid]))
            orphan.update({'id': orphan_id, 'ownerId': 'u' + uuid.uuid4().hex[:24], 'status': 'ready', 'created': jobs[jid]['created'] - 1})
            jobs[orphan_id] = orphan
            write_jobs(srv, jobs)
            orphan_payload = download_payload(srv, orphan_id)
            shutil.copyfile(payload, orphan_payload); ok(orphan_payload.exists(), 'orphan payload seeded')
            srv.start(); c = login_admin(srv)
            j = wait_job_ready(srv, c, jid)
            eq(j.get('status'), 'ready', f'downloading normalized after restart: {j}')
            eq(j.get('sha256'), sha, 'job sha after restart')
            st, d, _ = http(srv, 'GET', f'/downloads/{jid}/content', cookie=c)
            eq(st, 200, 'content after restart'); eq(hashlib.sha256(d).hexdigest(), sha, 'content hash after restart')
            st, d, _ = http(srv, 'GET', f'/downloads/{jid}/content', headers={'Range': 'bytes=100-599'}, cookie=c)
            eq(st, 206, 'range after restart'); eq(d, content[100:600], 'range body after restart')
            st, _, _ = japi(srv, 'GET', f'/downloads/{orphan_id}', cookie=c)
            eq(st, 404, 'orphan owner job must be gone')
            ok(not orphan_payload.exists(), 'orphan payload removed on load')
            disk = read_jobs(srv); ok(orphan_id not in disk, 'orphan job removed from disk manifest')
            # 模拟快照生成中崩溃：preparing + payload 缺失 → 重启后自动重新生成
            srv.stop_process()
            jobs = read_jobs(srv); jobs[jid]['status'] = 'preparing'; jobs[jid]['ranges'] = []; jobs[jid]['pendingRanges'] = []; write_jobs(srv, jobs)
            try: payload.unlink()
            except FileNotFoundError: pass
            srv.start(); c = login_admin(srv)
            j = wait_job_ready(srv, c, jid)
            ok(payload.exists(), 'payload regenerated after preparing crash')
            eq(j.get('sha256'), sha, 'sha regenerated')
            st, d, _ = http(srv, 'GET', f'/downloads/{jid}/content', cookie=c)
            eq(st, 200, 'regenerated content'); eq(hashlib.sha256(d).hexdigest(), sha, 'regenerated hash')
            return None
        test('download_restart', download_restart)

        # ── 3. ack / pause / DELETE / failed / retry 状态机 ──
        def ack_lifecycle():
            nonlocal c
            content = b'E115-ACK-LIFECYCLE-' * 200
            iid = create_file_with_content(srv, c, 'e115-ack.txt', content)
            st, j, _ = japi(srv, 'POST', '/downloads', {'ids': [iid]}, cookie=c); eq(st, 201, f'create ack job {st} {j}')
            jid = j['id']; wait_job_ready(srv, c, jid)
            st, d, h = http(srv, 'GET', f'/downloads/{jid}/content', headers={'Range': 'bytes=0-31'}, cookie=c)
            eq(st, 206, 'range fetch for ack'); eq(len(d), 32, 'range length')
            tok1 = hget(h, 'X-Download-Ack-Token'); ok(tok1, 'ack token header')
            time.sleep(0.15)
            st, j, _ = japi(srv, 'PATCH', f'/downloads/{jid}', {'action': 'pause'}, cookie=c)
            eq(st, 200, f'pause {st} {j}'); eq(j.get('status'), 'paused', 'paused status')
            st, j, _ = japi(srv, 'PATCH', f'/downloads/{jid}', {'action': 'ack', 'token': tok1}, cookie=c)
            eq(st, 409, f'ack after pause must fail {st} {j}')
            st, j, _ = japi(srv, 'PATCH', f'/downloads/{jid}', {'action': 'resume'}, cookie=c)
            eq(st, 200, f'resume {st} {j}'); eq(j.get('status'), 'ready', 'resume ready')
            st, j, _ = japi(srv, 'PATCH', f'/downloads/{jid}', {'action': 'ack', 'token': tok1}, cookie=c)
            eq(st, 409, f'old ack after resume must still fail {st} {j}')
            st, d, h = http(srv, 'GET', f'/downloads/{jid}/content', headers={'Range': 'bytes=32-63'}, cookie=c)
            eq(st, 206, 'second range fetch'); tok2 = hget(h, 'X-Download-Ack-Token'); ok(tok2, 'second ack token')
            time.sleep(0.15)
            st, _, _ = http(srv, 'DELETE', f'/downloads/{jid}', cookie=c); eq(st, 204, 'delete job')
            st, j, _ = japi(srv, 'PATCH', f'/downloads/{jid}', {'action': 'ack', 'token': tok2}, cookie=c)
            eq(st, 409, f'ack after DELETE must fail {st} {j}')
            st, j, _ = japi(srv, 'GET', f'/downloads/{jid}', cookie=c)
            eq(st, 200, 'cancelled job remains until prune'); eq(j.get('status'), 'cancelled', 'cancelled status')
            ok(not download_payload(srv, jid).exists(), 'cancelled payload removed')
            ok(not (download_payload(srv, jid).parent / (download_payload(srv, jid).name + '.tmp')).exists(), 'cancelled tmp removed')
            st, j, _ = japi(srv, 'POST', '/downloads/prune', {}, cookie=c); eq(st, 200, f'prune {st} {j}')
            st, _, _ = japi(srv, 'GET', f'/downloads/{jid}', cookie=c); eq(st, 404, 'pruned job gone')

            # failed 状态旧 token 不能复活；retry 清空 pending
            st, j, _ = japi(srv, 'POST', '/downloads', {'ids': [iid]}, cookie=c); eq(st, 201, f'create retry job {st} {j}')
            jid2 = j['id']; wait_job_ready(srv, c, jid2)
            st, d, h = http(srv, 'GET', f'/downloads/{jid2}/content', headers={'Range': 'bytes=0-15'}, cookie=c)
            eq(st, 206, 'retry range fetch'); tok3 = hget(h, 'X-Download-Ack-Token'); ok(tok3, 'retry ack token')
            time.sleep(0.15)
            srv.stop_process()
            jobs = read_jobs(srv); jobs[jid2]['status'] = 'failed'; jobs[jid2]['error'] = 'e115 simulated failure'; write_jobs(srv, jobs)
            srv.start(); c = login_admin(srv)
            st, j, _ = japi(srv, 'PATCH', f'/downloads/{jid2}', {'action': 'ack', 'token': tok3}, cookie=c)
            eq(st, 409, f'ack on failed job must fail {st} {j}')
            st, j, _ = japi(srv, 'GET', f'/downloads/{jid2}', cookie=c)
            eq(st, 200, 'failed job still there'); eq(j.get('status'), 'failed', 'failed status not resurrected')
            st, j, _ = japi(srv, 'PATCH', f'/downloads/{jid2}', {'action': 'retry'}, cookie=c)
            eq(st, 202, f'retry {st} {j}')
            wait_job_ready(srv, c, jid2)
            st, j, _ = japi(srv, 'PATCH', f'/downloads/{jid2}', {'action': 'ack', 'token': tok3}, cookie=c)
            eq(st, 409, f'old ack after retry must fail {st} {j}')
            st, j, _ = japi(srv, 'GET', f'/downloads/{jid2}', cookie=c)
            eq(j.get('downloadedBytes'), 0, f'retry downloadedBytes reset: {j}')
            st, d, _ = http(srv, 'GET', f'/downloads/{jid2}/content', cookie=c)
            eq(st, 200, 'retry content'); eq(d, content, 'retry content bytes')
            st, _, _ = http(srv, 'DELETE', f'/downloads/{jid2}', cookie=c); eq(st, 204, 'cleanup retry job')
            japi(srv, 'POST', '/downloads/prune', {}, cookie=c)
            return None
        test('ack_lifecycle', ack_lifecycle)

        # ── 4. 活动下载流下整库导入 ──
        def active_import():
            src = Server('imp-src'); dst = Server('imp-dst'); raw_sock = None
            try:
                src.start(); dst.start()
                cs = login_admin(src); cd = login_admin(dst)
                src_content = b'E115-IMPORTED-CONTENT-' + uuid.uuid4().hex.encode()
                src_id = create_file_with_content(src, cs, 'e115-import-source.txt', src_content)
                st, zipdata, _ = http(src, 'GET', '/export', cookie=cs)
                eq(st, 200, f'source export {st}')

                big = bytes((i * 13 + 7) % 256 for i in range(8 * 1024 * 1024))
                big_id = create_file_with_content(dst, cd, 'e115-big.bin', big, mime='application/octet-stream')
                st, j, _ = japi(dst, 'POST', '/downloads', {'ids': [big_id]}, cookie=cd); eq(st, 201, f'big job {st} {j}')
                big_job = j['id']; wait_job_ready(dst, cd, big_job)
                big_payload = download_payload(dst, big_job); ok(big_payload.exists(), 'big payload exists')

                up_id = create_item(dst, cd, 'e115-partial.bin', mime='application/octet-stream')
                up_content = bytes((i * 7 + 1) % 256 for i in range(100000))
                st, j, _ = init_upload(dst, cd, up_id, up_content, part_size=65536, parts=2, mime='application/octet-stream')
                eq(st, 201, f'partial upload init {st} {j}')
                eq(put_part(dst, cd, up_id, 0, up_content[:65536]), 204, 'partial part0')
                manifest = dst.data / 'tmp' / f'{up_id}.upload.json'; part0 = dst.data / 'tmp' / f'{up_id}.part.0'
                ok(manifest.exists() and part0.exists(), 'upload manifest/part before import')

                # 用原始 socket 只读响应头与极小正文，保持 8MiB 下载流处于活动状态（不读完，触发服务端背压）
                raw_sock = socket.create_connection(('127.0.0.1', dst.port), timeout=15)
                raw_sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
                req = (f'GET /downloads/{big_job}/content HTTP/1.1\r\nHost: 127.0.0.1:{dst.port}\r\n'
                       f'Cookie: {cd}\r\nConnection: keep-alive\r\n\r\n').encode()
                raw_sock.sendall(req)
                head = b''
                while b'\r\n\r\n' not in head:
                    chunk = raw_sock.recv(2048)
                    if not chunk: break
                    head += chunk
                ok(b' 200 ' in head.split(b'\r\n')[0], f'active stream started: {head[:80]!r}')
                time.sleep(0.25)
                st, imp, _ = japi(dst, 'POST', '/import', raw=zipdata, headers={'Content-Type': 'application/zip'}, cookie=cd, timeout=90)
                eq(st, 200, f'import during active stream {st} {imp}')
                cr = imp.get('clearedRuntime') or {}
                ok((cr.get('downloadJobs') or 0) >= 1, f'cleared download jobs: {cr}')
                ok((cr.get('uploads') or 0) >= 1, f'cleared uploads: {cr}')
                time.sleep(1.0)  # 等旧下载连接 close/detach 回调执行
                ok(not jobs_file(dst).exists(), f'download-jobs.json must stay removed after old close callback; exists={jobs_file(dst).exists()}')
                ok(not big_payload.exists(), 'old big payload removed')
                ok(not manifest.exists() and not part0.exists(), 'old upload manifest/part removed')
                st, _, _ = http(dst, 'GET', f'/downloads/{big_job}/content', cookie=cd)
                eq(st, 404, 'old download job must 404 after import')
                # 导入后的新任务/新快照正常，且不会因旧 close 守卫丢失
                st, j, _ = japi(dst, 'POST', '/downloads', {'ids': [src_id]}, cookie=cd); eq(st, 201, f'new import job {st} {j}')
                new_job = j['id']; wait_job_ready(dst, cd, new_job)
                st, d, _ = http(dst, 'GET', f'/downloads/{new_job}/content', cookie=cd)
                eq(st, 200, 'new job content after import'); eq(d, src_content, 'new job bytes after import')
                saved = read_jobs(dst); eq(list(saved.keys()), [new_job], f'new job persisted cleanly: {list(saved.keys())}')
            finally:
                if raw_sock:
                    try: raw_sock.close()
                    except Exception: pass
                src.cleanup(); dst.cleanup()
        test('active_import', active_import)

        # ── 5. 删除成员清理运行时队列（管理员队列不受影响） ──
        def member_delete_cleanup():
            email = 'e115-member@example.com'; password = 'e115-member-pass-12345'
            st, j, _ = japi(srv, 'POST', '/admin/users', {'email': email, 'password': password, 'role': 'editor', 'quotaGB': 0.1}, cookie=c)
            ok(st in (200, 201), f'create member {st} {j}')
            uid = j['user']['id']
            st, _, h = japi(srv, 'POST', '/auth/login', {'email': email, 'password': password})
            eq(st, 200, 'member login'); cm = h.get('Set-Cookie', '').split(';')[0]; ok(cm, 'member cookie')
            mcontent = b'E115-MEMBER-DOWNLOAD-' * 64
            mid = create_file_with_content(srv, cm, 'e115-member.txt', mcontent)
            st, j, _ = japi(srv, 'POST', '/downloads', {'ids': [mid]}, cookie=cm); eq(st, 201, f'member job {st} {j}')
            mjob = j['id']; wait_job_ready(srv, cm, mjob)
            mpayload = download_payload(srv, mjob); ok(mpayload.exists(), 'member payload exists')
            mup = create_item(srv, cm, 'e115-member-partial.bin', mime='application/octet-stream')
            st, j, _ = init_upload(srv, cm, mup, bytes(range(256)) * 400, part_size=65536, parts=2, mime='application/octet-stream')
            ok(st in (200, 201), f'member upload init {st} {j}')
            eq(put_part(srv, cm, mup, 0, (bytes(range(256)) * 400)[:65536]), 204, 'member part0')
            mmanifest = srv.data / 'tmp' / f'{mup}.upload.json'; mpart = srv.data / 'tmp' / f'{mup}.part.0'
            ok(mmanifest.exists() and mpart.exists(), 'member upload temp exists')

            acontent = b'E115-ADMIN-KEEP-' * 64
            aid = create_file_with_content(srv, c, 'e115-admin-keep.txt', acontent)
            st, j, _ = japi(srv, 'POST', '/downloads', {'ids': [aid]}, cookie=c); eq(st, 201, f'admin job {st} {j}')
            ajob = j['id']; wait_job_ready(srv, c, ajob)
            apayload = download_payload(srv, ajob); ok(apayload.exists(), 'admin payload exists')

            st, _, _ = http(srv, 'DELETE', f'/admin/users/{uid}', cookie=c); eq(st, 204, 'delete member')
            time.sleep(0.2)
            disk = read_jobs(srv)
            ok(mjob not in disk, f'member download job removed from manifest: {list(disk.keys())}')
            ok(ajob in disk, 'admin download job preserved')
            ok(not mpayload.exists(), 'member payload removed')
            ok(not mmanifest.exists() and not mpart.exists(), 'member upload manifest/part removed')
            ok(apayload.exists(), 'admin payload preserved')
            st, j, _ = japi(srv, 'GET', f'/downloads/{ajob}', cookie=c); eq(st, 200, 'admin job still listed')
            st, d, _ = http(srv, 'GET', f'/downloads/{ajob}/content', cookie=c); eq(st, 200, 'admin job content still works'); eq(d, acontent, 'admin content bytes')
            st, _, _ = http(srv, 'DELETE', f'/downloads/{ajob}', cookie=c); eq(st, 204, 'cleanup admin job')
            japi(srv, 'POST', '/downloads/prune', {}, cookie=c)
        test('member_delete_cleanup', member_delete_cleanup)
    finally:
        srv.cleanup()

    passed = sum(1 for _, okk, _ in results if okk)
    print(f'\nE115: {passed}/{len(results)} passed')
    if passed != len(results): sys.exit(1)


if __name__ == '__main__':
    main()
