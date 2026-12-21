#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E110 上传/下载链路全面排障（隔离临时数据/随机端口）。
运行：python3 tests/e110-upload-download-check.py
覆盖：
  1. Range/HEAD/条件请求与 0 字节文件：bytes=-0、空文件 Range、越界/反向区间返回 416，If-None-Match/If-Range 正确；
  2. 分片上传：partSize 校验、续传 received、缺片/篡改分片/指纹不符拒绝、覆盖上传生成历史版本并清理旧缩略图；
  3. 回收站边界：已删除文件/文件夹/历史版本/压缩包预览下载 404，删除状态下禁止版本恢复、秒传与分片上传/完成；
  4. 秒传与缩略图：同空间秒传命中；秒传/上传覆盖/版本恢复后旧缩略图失效；删除目标秒传返回 IN_TRASH；
  5. 下载快照队列：Range 边界与 serveBlob 一致，ack 累计区间、暂停/恢复/取消语义正确。
"""
import hashlib, io, json, os, shutil, socket, subprocess, sys, time, urllib.error, urllib.request, uuid, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / '.tasks' / 'e110-upload-download'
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
        self.token = 'e110-token-' + uuid.uuid4().hex
        self.tmp = ROOT / ('.tmp-e110-' + name + '-' + str(os.getpid()))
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
    st, j, _ = japi(srv, 'POST', '/files', {'id': iid, 'name': name, 'kind': kind, 'size': 0, 'parent': parent, 'mime': mime}, cookie=cookie)
    ok(st in (200, 201), f'create {name}: {st} {j}')
    return iid


def put_part(srv, cookie, iid, idx, data):
    return http(srv, 'PUT', f'/uploads/{iid}/parts/{idx}', raw=data,
                headers={'Content-Type': 'application/octet-stream'}, cookie=cookie)[0]


def init_upload(srv, cookie, iid, content, part_size=None, parts=None, mime='text/plain', fingerprint=True, headers=None):
    body = {'size': len(content), 'parts': parts or 1, 'mime': mime}
    if part_size is not None: body['partSize'] = part_size
    if fingerprint: body['fingerprint'] = hashlib.sha256(content).hexdigest()
    return japi(srv, 'POST', f'/files/{iid}/uploads', body, cookie=cookie, headers=headers)


def upload_simple(srv, cookie, iid, content, mime='text/plain', part_size=None):
    st, j, _ = init_upload(srv, cookie, iid, content, part_size=part_size, mime=mime)
    ok(st in (200, 201), f'init upload {iid}: {st} {j}')
    st = put_part(srv, cookie, iid, 0, content)
    eq(st, 204, f'put part {iid}')
    st, j, _ = japi(srv, 'POST', f'/uploads/{iid}/complete', {}, cookie=cookie)
    eq(st, 200, f'complete upload {iid}: {st} {j}')
    return j


def create_with_content(srv, cookie, name, content, mime='text/plain', kind='code'):
    iid = create_item(srv, cookie, name, kind=kind, mime=mime)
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


def wait_hash_dedup(srv, cookie, sha, size, timeout=5):
    """提交后 indexHash 异步建索引：用一次性目标轮询到能命中为止（不依赖测试里 sleep 猜测）。"""
    end = time.time() + timeout
    probe = create_item(srv, cookie, 'e110-dedup-probe.txt')
    while time.time() < end:
        st, j, _ = japi(srv, 'POST', '/uploads/check', {'sha256': sha, 'size': size, 'targetId': probe}, cookie=cookie)
        if st == 200 and j.get('deduped'): return
        time.sleep(0.1)
    raise AssertionError('hash index not ready in time')


def main():
    srv = Server('main'); srv.start()
    try:
        c = login_admin(srv)

        # ── 1. Range / HEAD / 条件请求 / 0 字节文件 ──
        def ranges_and_empty():
            data = b'0123456789abcdef'  # 16 bytes
            fid = create_with_content(srv, c, 'range.txt', data)
            st, d, h = http(srv, 'GET', f'/files/{fid}/download', cookie=c)
            eq(st, 200, 'plain download'); eq(d, data, 'plain body'); eq(h.get('Content-Length'), '16', 'len 16')
            ok('attachment' in (h.get('Content-Disposition') or ''), 'attachment header')
            for rng, code, a, b, body in [
                ('bytes=0-3', 206, 0, 3, data[0:4]), ('bytes=10-', 206, 10, 15, data[10:]),
                ('bytes=-4', 206, 12, 15, data[12:]), ('bytes=0-999', 206, 0, 15, data),
                ('bytes=0-0', 206, 0, 0, data[:1]),
            ]:
                st, d, h = http(srv, 'GET', f'/files/{fid}/download', headers={'Range': rng}, cookie=c)
                eq(st, code, f'range {rng} status'); eq(d, body, f'range {rng} body')
                eq(h.get('Content-Range'), f'bytes {a}-{b}/16', f'range {rng} content-range')
            for rng in ['bytes=-0', 'bytes=16-', 'bytes=9-3', 'bytes=999-1000']:
                st, d, h = http(srv, 'GET', f'/files/{fid}/download', headers={'Range': rng}, cookie=c)
                eq(st, 416, f'range {rng} must 416'); eq(h.get('Content-Range'), 'bytes */16', f'416 header {rng}')
                st, d, h = http(srv, 'HEAD', f'/files/{fid}/download', headers={'Range': rng}, cookie=c)
                eq(st, 416, f'HEAD range {rng} must 416')
            # 非支持/畸形 Range 忽略并返回完整 200（RFC 允许）
            for rng in ['bytes=0-1,3-4', 'bytes=-', 'bytes=abc', 'items=0-1']:
                st, d, h = http(srv, 'GET', f'/files/{fid}/download', headers={'Range': rng}, cookie=c)
                eq(st, 200, f'ignored range {rng} status'); eq(d, data, f'ignored range {rng} body')
            # HEAD 与条件请求
            st, d, h = http(srv, 'HEAD', f'/files/{fid}/download', cookie=c)
            eq(st, 200, 'HEAD 200'); eq(d, b'', 'HEAD empty body'); eq(h.get('Content-Length'), '16', 'HEAD len')
            etag = h.get('ETag'); ok(etag, 'etag present')
            st, d, h = http(srv, 'HEAD', f'/files/{fid}/download', headers={'Range': 'bytes=2-5'}, cookie=c)
            eq(st, 206, 'HEAD range 206'); eq(h.get('Content-Range'), 'bytes 2-5/16', 'HEAD range header')
            st, d, h = http(srv, 'GET', f'/files/{fid}/download', headers={'If-None-Match': etag}, cookie=c)
            eq(st, 304, 'If-None-Match 304'); eq(d, b'', '304 empty')
            st, d, h = http(srv, 'GET', f'/files/{fid}/download', headers={'Range': 'bytes=0-3', 'If-Range': '"stale-etag"'}, cookie=c)
            eq(st, 200, 'If-Range mismatch full'); eq(d, data, 'If-Range mismatch full body')
            st, d, h = http(srv, 'GET', f'/files/{fid}/download', headers={'Range': 'bytes=0-3', 'If-Range': etag}, cookie=c)
            eq(st, 206, 'If-Range match 206'); eq(d, data[:4], 'If-Range match range body')
            # 0 字节文件：可上传、可下载、任何 Range 都 416
            zid = create_item(srv, c, 'zero.txt')
            st, j, _ = init_upload(srv, c, zid, b'', part_size=512 * 1024)
            eq(st, 201, f'zero init {st} {j}')
            eq(put_part(srv, c, zid, 0, b''), 204, 'zero put part')
            st, j, _ = japi(srv, 'POST', f'/uploads/{zid}/complete', {}, cookie=c)
            eq(st, 200, f'zero complete {st} {j}'); eq(j.get('size'), 0, 'zero size')
            st, d, h = http(srv, 'GET', f'/files/{zid}/download', cookie=c)
            eq(st, 200, 'zero download'); eq(d, b'', 'zero body'); eq(h.get('Content-Length'), '0', 'zero len')
            for rng in ['bytes=0-0', 'bytes=-1', 'bytes=-0', 'bytes=0-']:
                st, d, h = http(srv, 'GET', f'/files/{zid}/download', headers={'Range': rng}, cookie=c)
                eq(st, 416, f'zero range {rng} 416'); eq(h.get('Content-Range'), 'bytes */0', f'zero range header {rng}')
        test('1. Range/HEAD/条件请求与 0 字节文件：bytes=-0 与空文件 Range 返回 416，不再误报 404/200', ranges_and_empty)

        # ── 2. 分片上传、续传、篡改拦截、覆盖版本与缩略图清理 ──
        def chunked_upload_and_overwrite():
            PS = 512 * 1024
            data = os.urandom(PS + 12345)
            parts = 2
            fid = create_item(srv, c, 'chunked.bin', mime='application/octet-stream')
            st, j, _ = init_upload(srv, c, fid, data, part_size=PS, parts=parts, mime='application/octet-stream')
            eq(st, 201, f'chunk init {st} {j}')
            # 分片大小不符
            st, j, _ = japi(srv, 'PUT', f'/uploads/{fid}/parts/0', raw=data[:PS - 1],
                            headers={'Content-Type': 'application/octet-stream'}, cookie=c)
            eq(st, 400, f'wrong part size 400 {st} {j}')
            # 只传第 0 片后重开会话 → received [0]，分片保留
            eq(put_part(srv, c, fid, 0, data[:PS]), 204, 'put part 0')
            st, j, _ = init_upload(srv, c, fid, data, part_size=PS, parts=parts, mime='application/octet-stream')
            eq(st, 200, f'resume init 200 {st} {j}'); eq(j.get('received'), [0], f'resume received {j}')
            # 缺片 complete 400
            st, j, _ = japi(srv, 'POST', f'/uploads/{fid}/complete', {}, cookie=c)
            eq(st, 400, f'missing part 400 {st} {j}')
            # 落盘分片被篡改（与 manifest 哈希不符）→ 400，且不产生目标内容
            eq(put_part(srv, c, fid, 1, data[PS:]), 204, 'put part 1')
            part1 = srv.data / 'tmp' / f'{fid}.part.1'
            ok(part1.exists(), 'part1 exists on disk')
            good_part1 = part1.read_bytes(); bad = bytearray(good_part1); bad[0] ^= 0xFF; part1.write_bytes(bytes(bad))
            st, j, _ = japi(srv, 'POST', f'/uploads/{fid}/complete', {}, cookie=c)
            eq(st, 400, f'tampered part 400 {st} {j}')
            ok('integrity check failed' in str(j.get('error', '')), f'tampered error {j}')
            # 重新传正确分片后完成，读回内容一致
            eq(put_part(srv, c, fid, 1, data[PS:]), 204, 're-put part 1')
            st, j, _ = japi(srv, 'POST', f'/uploads/{fid}/complete', {}, cookie=c)
            eq(st, 200, f'chunk complete {st} {j}')
            st, d, h = http(srv, 'GET', f'/files/{fid}/download', cookie=c)
            eq(st, 200, 'chunk download'); eq(d, data, 'chunk bytes exact')
            # 覆盖上传：旧内容进入历史版本，旧缩略图失效
            thumb = b'\xff\xd8\xff\xe0E110-OLD-THUMB\xff\xd9'
            st, _, _ = http(srv, 'PUT', f'/files/{fid}/thumb', raw=thumb, headers={'Content-Type': 'image/jpeg'}, cookie=c)
            eq(st, 204, 'put old thumb'); st, _, _ = http(srv, 'GET', f'/files/{fid}/thumb', cookie=c); eq(st, 200, 'old thumb readable')
            data2 = b'new-content-overwrite-' + os.urandom(64)
            upload_simple(srv, c, fid, data2, mime='application/octet-stream', part_size=PS)
            st, d, h = http(srv, 'GET', f'/files/{fid}/download', cookie=c)
            eq(st, 200, 'overwrite download'); eq(d, data2, 'overwrite content')
            st, _, _ = http(srv, 'GET', f'/files/{fid}/thumb', cookie=c); eq(st, 404, 'stale thumb must be cleared after upload overwrite')
            st, j, _ = japi(srv, 'GET', f'/files/{fid}/versions', cookie=c)
            eq(st, 200, 'versions list'); ok(any(v.get('size') == len(data) for v in j.get('versions', [])), f'old version {j}')
            # 版本恢复也清理当前缩略图
            st, _, _ = http(srv, 'PUT', f'/files/{fid}/thumb', raw=thumb, headers={'Content-Type': 'image/jpeg'}, cookie=c); eq(st, 204, 'put thumb2')
            vid = next(v['id'] for v in j['versions'] if v.get('size') == len(data))
            st, j2, _ = japi(srv, 'POST', f'/files/{fid}/versions/{vid}/restore', {}, cookie=c)
            eq(st, 200, f'version restore {st} {j2}')
            st, _, _ = http(srv, 'GET', f'/files/{fid}/thumb', cookie=c); eq(st, 404, 'stale thumb must be cleared after version restore')
            st, d, h = http(srv, 'GET', f'/files/{fid}/download', cookie=c); eq(d, data, 'restored bytes match original')
        test('2. 分片上传/续传/篡改校验/覆盖版本与缩略图清理', chunked_upload_and_overwrite)

        # ── 3. 回收站边界：文件、文件夹、历史版本、压缩包预览、上传/秒传 ──
        def trash_boundaries():
            # 文件 + 历史版本
            v1 = b'version-one-data'; v2 = b'version-two-data-longer'
            fid = create_with_content(srv, c, 'trash-ver.txt', v1)
            upload_simple(srv, c, fid, v2)
            st, j, _ = japi(srv, 'GET', f'/files/{fid}/versions', cookie=c); eq(st, 200, 'versions')
            vid = j['versions'][0]['id']
            st, d, _ = http(srv, 'GET', f'/files/{fid}/versions/{vid}/content', cookie=c); eq(st, 200, 'version download before trash'); eq(d, v1, 'version bytes')
            trash(srv, c, fid)
            st, d, _ = http(srv, 'GET', f'/files/{fid}/download', cookie=c); eq(st, 404, 'trashed file download 404')
            st, d, _ = http(srv, 'HEAD', f'/files/{fid}/download', cookie=c); eq(st, 404, 'trashed file HEAD 404')
            st, d, _ = http(srv, 'GET', f'/files/{fid}/content', cookie=c); eq(st, 404, 'trashed content 404')
            st, d, _ = http(srv, 'GET', f'/files/{fid}/versions/{vid}/content', cookie=c); eq(st, 404, 'trashed version content 404')
            st, j, _ = japi(srv, 'POST', f'/files/{fid}/versions/{vid}/restore', {}, cookie=c)
            eq(st, 409, f'trashed version restore 409 {st} {j}'); eq(j.get('code'), 'IN_TRASH', 'restore IN_TRASH')
            st, j, _ = init_upload(srv, c, fid, b'resurrect')
            eq(st, 409, f'trashed upload init 409 {st} {j}'); eq(j.get('code'), 'IN_TRASH', 'upload init IN_TRASH')
            st, j, _ = japi(srv, 'POST', f'/uploads/check', {'sha256': hashlib.sha256(v1).hexdigest(), 'size': len(v1), 'targetId': fid}, cookie=c)
            eq(st, 409, f'trashed dedup 409 {st} {j}'); eq(j.get('code'), 'IN_TRASH', 'dedup IN_TRASH')
            st, j, _ = japi(srv, 'POST', f'/uploads/{fid}/complete', {}, cookie=c)
            eq(st, 409, f'trashed complete 409 {st} {j}'); eq(j.get('code'), 'IN_TRASH', 'complete IN_TRASH')
            # 上传进行中移入回收站：分片与合成都被拒
            fmid = create_item(srv, c, 'mid-upload.txt')
            st, j, _ = init_upload(srv, c, fmid, b'mid-flight'); ok(st in (200, 201), 'mid init')
            eq(put_part(srv, c, fmid, 0, b'mid-flight'), 204, 'mid put')
            trash(srv, c, fmid)
            eq(put_part(srv, c, fmid, 0, b'mid-flight'), 409, 'mid put after trash 409')
            st, j, _ = japi(srv, 'POST', f'/uploads/{fmid}/complete', {}, cookie=c)
            eq(st, 409, f'mid complete after trash 409 {st} {j}'); eq(j.get('code'), 'IN_TRASH', 'mid IN_TRASH')
            # 文件夹：删除后 ZIP 下载/HEAD 404，还原后可下载且含子文件
            folder = create_item(srv, c, 'trash-folder', kind='folder', mime='')
            child = create_with_content(srv, c, 'inside.txt', b'inside-content')
            st, j, _ = japi(srv, 'PATCH', f'/files/{child}', {'parent': folder}, cookie=c); eq(st, 200, 'move child')
            st, d, h = http(srv, 'GET', f'/files/{folder}/download', cookie=c); eq(st, 200, 'folder zip before trash')
            z = zipfile.ZipFile(io.BytesIO(d)); ok(any(n.endswith('inside.txt') for n in z.namelist()), f'zip entries {z.namelist()}')
            trash(srv, c, folder)
            st, d, _ = http(srv, 'GET', f'/files/{folder}/download', cookie=c); eq(st, 404, 'trashed folder zip 404')
            st, d, _ = http(srv, 'HEAD', f'/files/{folder}/download', cookie=c); eq(st, 404, 'trashed folder HEAD 404')
            trash(srv, c, folder, False)
            st, d, _ = http(srv, 'GET', f'/files/{folder}/download', cookie=c); eq(st, 200, 'restored folder zip 200')
            z = zipfile.ZipFile(io.BytesIO(d)); ok(any(n.endswith('inside.txt') for n in z.namelist()), 'restored zip entries')
            # 压缩包在线预览/条目下载：删除后 404
            zbuf = io.BytesIO()
            with zipfile.ZipFile(zbuf, 'w', zipfile.ZIP_DEFLATED) as zf: zf.writestr('hello.txt', b'zip-entry-content')
            zid = create_with_content(srv, c, 'archive.zip', zbuf.getvalue(), mime='application/zip', kind='archive')
            st, j, _ = japi(srv, 'GET', f'/files/{zid}/zip', cookie=c); eq(st, 200, 'zip list active')
            ok(any(e.get('name') == 'hello.txt' for e in j.get('entries', [])), f'zip entries active {j}')
            idx = next(e['i'] for e in j['entries'] if e['name'] == 'hello.txt')
            st, d, _ = http(srv, 'GET', f'/files/{zid}/zip/{idx}', cookie=c); eq(st, 200, 'zip entry active'); eq(d, b'zip-entry-content', 'zip entry bytes')
            trash(srv, c, zid)
            st, j, _ = japi(srv, 'GET', f'/files/{zid}/zip', cookie=c); eq(st, 404, 'trashed zip list 404')
            st, d, _ = http(srv, 'GET', f'/files/{zid}/zip/{idx}', cookie=c); eq(st, 404, 'trashed zip entry 404')
        test('3. 回收站边界：已删文件/文件夹/历史版本/压缩包预览不可下载，删除态禁止上传/秒传/版本恢复', trash_boundaries)

        # ── 4. 秒传命中与缩略图失效 ──
        def dedup_and_thumb():
            A = b'e110-dedup-source-A-' + os.urandom(32)
            sha = hashlib.sha256(A).hexdigest()
            src = create_with_content(srv, c, 'dedup-src.txt', A)
            wait_hash_dedup(srv, c, sha, len(A))
            tgt = create_with_content(srv, c, 'dedup-tgt.txt', b'old-target-content')
            thumb = b'\xff\xd8\xff\xe0DEDUP-OLD\xff\xd9'
            st, _, _ = http(srv, 'PUT', f'/files/{tgt}/thumb', raw=thumb, headers={'Content-Type': 'image/jpeg'}, cookie=c); eq(st, 204, 'target thumb put')
            st, j, _ = japi(srv, 'POST', '/uploads/check', {'sha256': sha, 'size': len(A), 'targetId': tgt}, cookie=c)
            eq(st, 200, f'dedup status {st} {j}'); ok(j.get('deduped') is True, f'dedup hit {j}')
            st, d, _ = http(srv, 'GET', f'/files/{tgt}/download', cookie=c); eq(st, 200, 'dedup download'); eq(d, A, 'dedup bytes')
            st, _, _ = http(srv, 'GET', f'/files/{tgt}/thumb', cookie=c); eq(st, 404, 'dedup must clear stale thumb')
            st, j, _ = japi(srv, 'POST', '/uploads/check', {'sha256': sha, 'size': len(A) + 1, 'targetId': tgt}, cookie=c)
            eq(st, 200, f'size mismatch response {st} {j}'); ok(j.get('deduped') is False and j.get('sizeMismatch') is True, f'size mismatch {j}')
            # 非同一账户不能命中管理员空间的哈希（隔离目录）
            # 这里用不存在 sha 验证不误命中
            st, j, _ = japi(srv, 'POST', '/uploads/check', {'sha256': '0' * 64, 'size': 1, 'targetId': tgt}, cookie=c)
            eq(st, 200, 'unknown sha 200'); ok(j.get('deduped') is False, 'unknown sha no dedup')
            # 还原被秒传覆盖前的旧内容仍是历史版本
            st, j, _ = japi(srv, 'GET', f'/files/{tgt}/versions', cookie=c)
            ok(any(v.get('size') == len(b'old-target-content') for v in j.get('versions', [])), f'dedup version snapshot {j}')
        test('4. 秒传命中、尺寸不符回退、缩略图清理与旧内容版本快照', dedup_and_thumb)

        # ── 5. 下载快照队列：Range 语义、ack、暂停/恢复/取消 ──
        def download_queue():
            data = b'0123456789abcdefghijklmnopqrstuvwxyz'  # 36 bytes
            fid = create_with_content(srv, c, 'queue.txt', data)
            st, j, _ = japi(srv, 'POST', '/downloads', {'ids': [fid]}, cookie=c)
            eq(st, 201, f'job create {st} {j}'); jid = j['id']
            wait_job_ready(srv, c, jid)
            st, d, h = http(srv, 'GET', f'/downloads/{jid}/content', cookie=c)
            eq(st, 200, 'snapshot full'); eq(d, data, 'snapshot full body'); eq(h.get('Content-Length'), '36', 'snapshot len')
            for rng, code, body in [('bytes=0-3', 206, data[:4]), ('bytes=-5', 206, data[-5:]), ('bytes=10-', 206, data[10:])]:
                st, d, h = http(srv, 'GET', f'/downloads/{jid}/content', headers={'Range': rng}, cookie=c)
                eq(st, code, f'snapshot range {rng}'); eq(d, body, f'snapshot range body {rng}')
                ok(h.get('X-Download-Ack-Token'), 'ack token')
            for rng in ['bytes=-0', 'bytes=999-', 'bytes=9-2', 'bytes=0-1,3-4']:
                st, d, h = http(srv, 'GET', f'/downloads/{jid}/content', headers={'Range': rng}, cookie=c)
                eq(st, 416, f'snapshot range {rng} 416'); eq(h.get('Content-Range'), 'bytes */36', f'snapshot 416 header {rng}')
            # Range 下载 + ack 合并区间
            st, d, h = http(srv, 'GET', f'/downloads/{jid}/content', headers={'Range': 'bytes=0-9'}, cookie=c)
            eq(st, 206, 'ack range 206'); token = h.get('X-Download-Ack-Token'); ok(token, 'token')
            st, j, _ = japi(srv, 'PATCH', f'/downloads/{jid}', {'action': 'ack', 'token': 'bogus'}, cookie=c)
            eq(st, 409, 'bad ack 409'); eq(j.get('code'), 'DOWNLOAD_ACK_INVALID', 'ack invalid code')
            st, j, _ = japi(srv, 'PATCH', f'/downloads/{jid}', {'action': 'ack', 'token': token}, cookie=c)
            eq(st, 200, f'ack ok {st} {j}'); eq(j.get('downloadedBytes'), 10, f'acked bytes {j}'); eq(j.get('status'), 'ready', 'still ready')
            st, j, _ = japi(srv, 'PATCH', f'/downloads/{jid}', {'action': 'ack', 'token': token}, cookie=c)
            eq(st, 409, 'reused ack 409')
            st, j, _ = japi(srv, 'PATCH', f'/downloads/{jid}', {'action': 'pause'}, cookie=c)
            eq(st, 200, f'pause {st} {j}'); eq(j.get('status'), 'paused', 'paused')
            st, d, _ = http(srv, 'GET', f'/downloads/{jid}/content', cookie=c); eq(st, 409, 'paused content 409')
            st, j, _ = japi(srv, 'PATCH', f'/downloads/{jid}', {'action': 'resume'}, cookie=c)
            eq(st, 200, f'resume {st} {j}'); eq(j.get('status'), 'ready', 'resumed ready')
            # 完整下载所有区间并 ack → completed
            for rng in ['bytes=10-19', 'bytes=20-35']:
                st, d, h = http(srv, 'GET', f'/downloads/{jid}/content', headers={'Range': rng}, cookie=c)
                eq(st, 206, f'ack more {rng}')
                st, j, _ = japi(srv, 'PATCH', f'/downloads/{jid}', {'action': 'ack', 'token': h['X-Download-Ack-Token']}, cookie=c)
                eq(st, 200, f'ack more ok {rng}')
            eq(j.get('status'), 'completed', f'completed after full ack {j}'); eq(j.get('downloadedBytes'), 36, 'full covered bytes')
            st, j, _ = japi(srv, 'PATCH', f'/downloads/{jid}', {'action': 'pause'}, cookie=c); eq(st, 409, 'pause completed 409')
            st, _, _ = http(srv, 'DELETE', f'/downloads/{jid}', cookie=c); eq(st, 204, 'cancel job 204')
            st, j, _ = japi(srv, 'GET', f'/downloads/{jid}/content', cookie=c); eq(st, 409, 'cancelled content 409')
            # 0 字节文件快照：可完整下载并 ack 完成
            zid = create_with_content(srv, c, 'queue-zero.txt', b'')
            st, j, _ = japi(srv, 'POST', '/downloads', {'ids': [zid]}, cookie=c); eq(st, 201, 'zero job create'); zjid = j['id']
            wait_job_ready(srv, c, zjid)
            st, d, h = http(srv, 'GET', f'/downloads/{zjid}/content', cookie=c); eq(st, 200, 'zero snapshot 200'); eq(d, b'', 'zero snapshot empty'); ok(h.get('X-Download-Ack-Token'), 'zero ack token')
            st, j, _ = japi(srv, 'PATCH', f'/downloads/{zjid}', {'action': 'ack', 'token': h['X-Download-Ack-Token']}, cookie=c)
            eq(st, 200, 'zero ack'); eq(j.get('status'), 'completed', f'zero completed {j}')
        test('5. 下载快照队列：Range 416 一致、ack 区间累计、暂停/恢复/取消与 0 字节任务', download_queue)

    finally:
        srv.stop()
    passed = sum(1 for _, okk, _ in results if okk)
    print(f"\nE110 上传/下载链路：{passed}/{len(results)} 通过")
    sys.exit(0 if passed == len(results) and results else 1)


if __name__ == '__main__':
    main()
