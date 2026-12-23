#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E122 隔离文件预览与历史版本内容拦截（隔离临时数据/随机端口）。
运行：python3 tests/e122-quarantine-preview-versions-check.py
覆盖：
  1. 隔离文件的 GET/HEAD /files/:id/versions/:vid/content 返回 409 FILE_QUARANTINED，不输出历史版本字节。
  2. 隔离文件的 GET /files/:id/versions/diff（两个历史版本之间）返回 409 FILE_QUARANTINED，不泄露 diff 文本。
  3. 隔离文件的 GET /files/:id/preview 返回 409 FILE_QUARANTINED，不再返回 200 空文本/媒体 contentUrl。
  4. 健康文件预览、历史版本下载、版本 diff 正常；隔离文件版本列表/恢复保持既有语义（列表元数据 200、恢复 409）。
"""
import hashlib, json, os, shutil, socket, subprocess, sys, time, urllib.error, urllib.request, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / '.tasks' / 'e122-quarantine-preview-versions'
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
        self.token = 'e122-token-' + uuid.uuid4().hex
        self.tmp = ROOT / ('.tmp-e122-' + name + '-' + str(os.getpid()))
        self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'
        self.proc = None; self.port = 0; self.base = ''; self.log = None

    def start(self):
        self.port = free_port(); self.base = f'http://127.0.0.1:{self.port}'
        self.tmp.mkdir(parents=True, exist_ok=True)
        cfg = {'port': self.port, 'host': '127.0.0.1', 'accessMode': 'account', 'dataDir': str(self.data),
               'token': self.token, 'serveStatic': False, 'injectToken': False, 'quotaGB': 0.3,
               'maxFileGB': 0.1, 'zipLimitGB': 0.2, 'downloadCacheGB': 0.5, 'versionMaxCount': 4,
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


def create_item(srv, cookie, name, kind='code', mime='text/plain', parent='root'):
    iid = 'f' + uuid.uuid4().hex[:12]
    body = {'id': iid, 'name': name, 'kind': kind, 'size': 0, 'parent': parent}
    if kind != 'folder': body['mime'] = mime
    st, j, _ = japi(srv, 'POST', '/files', body, cookie=cookie)
    ok(st in (200, 201), f'create {name}: {st} {j}')
    return iid


def upload_simple(srv, cookie, iid, content, mime='text/plain'):
    if isinstance(content, str): content = content.encode('utf-8')
    st, j, _ = japi(srv, 'POST', f'/files/{iid}/uploads',
                    {'size': len(content), 'parts': 1, 'mime': mime, 'fingerprint': hashlib.sha256(content).hexdigest()}, cookie=cookie)
    ok(st in (200, 201), f'init upload {iid}: {st} {j}')
    st, _, _ = http(srv, 'PUT', f'/uploads/{iid}/parts/0', raw=content,
                    headers={'Content-Type': 'application/octet-stream'}, cookie=cookie)
    eq(st, 204, f'put part {iid}')
    st, j, _ = japi(srv, 'POST', f'/uploads/{iid}/complete', {}, cookie=cookie)
    eq(st, 200, f'complete upload {iid}: {st} {j}')
    return j


def put_text(srv, cookie, iid, text):
    st, j, _ = japi(srv, 'PUT', f'/files/{iid}/content', raw=text.encode('utf-8'),
                    headers={'Content-Type': 'text/plain; charset=utf-8'}, cookie=cookie)
    eq(st, 200, f'PUT content {iid}: {st} {j}')
    return j


def make_versions(srv, cookie, name, texts):
    iid = create_item(srv, cookie, name, mime='text/plain')
    upload_simple(srv, cookie, iid, texts[0])
    for t in texts[1:]:
        put_text(srv, cookie, iid, t)
    st, j, _ = japi(srv, 'GET', f'/files/{iid}/versions', cookie=cookie)
    eq(st, 200, f'list versions {st} {j}')
    vs = j.get('versions') or []
    eq(len(vs), len(texts) - 1, f'expected {len(texts)-1} snapshots got {len(vs)}')
    return iid, [v['id'] for v in vs]


def corrupt_and_quarantine(srv, cookie, iid):
    (srv.data / 'blobs' / iid).write_bytes(b'x')
    st, j, _ = japi(srv, 'POST', '/diagnostics/quarantine', {'ids': [iid]}, cookie=cookie)
    eq(st, 200, f'quarantine trigger {st} {j}')
    ok(any(x.get('id') == iid for x in j.get('quarantined', [])), f'quarantined list {j}')


def main():
    srv = Server('main'); srv.start()
    try:
        c = login_admin(srv)
        state = {}

        # 1. 历史版本内容下载（GET/HEAD）
        def version_content_blocked():
            iid, vids = make_versions(srv, c, 'e122-ver.txt', ['secret-version-one', 'secret-version-two', 'current-three'])
            state.update(iid=iid, vids=vids)
            # 隔离前健康历史版本可下载，且两个快照分别保存旧内容
            seen = set()
            for vid in vids:
                st, data, _ = http(srv, 'GET', f'/files/{iid}/versions/{vid}/content', cookie=c)
                eq(st, 200, f'healthy version content before quarantine {st}')
                seen.add(data)
            eq(seen, {b'secret-version-one', b'secret-version-two'}, 'healthy snapshot bytes')
            corrupt_and_quarantine(srv, c, iid)
            for vid, old in ((vids[0], b'secret-version-one'), (vids[1], b'secret-version-two')):
                for m in ('GET', 'HEAD'):
                    st, data, _ = http(srv, m, f'/files/{iid}/versions/{vid}/content', cookie=c)
                    eq(st, 409, f'{m} quarantined version content must be 409 got {st}')
                    if m == 'HEAD':
                        ok(data == b'' and old not in data, f'HEAD must have no body/bytes got {data[:80]!r}')
                    else:
                        j = json.loads(data.decode('utf-8') or '{}')
                        eq(j.get('code'), 'FILE_QUARANTINED', f'GET quarantine code {j}')
                        ok(old not in data and b'secret-version' not in data, 'must not leak version bytes')
        test('E122-A 1. 隔离文件历史版本 GET/HEAD 返回 409 FILE_QUARANTINED 且不输出旧字节', version_content_blocked)

        # 2. 历史版本 diff
        def version_diff_blocked():
            if not state.get('iid'): return
            iid, vids = state['iid'], state['vids']
            st, data, _ = http(srv, 'GET', f'/files/{iid}/versions/diff?from={vids[0]}&to={vids[1]}', cookie=c)
            eq(st, 409, f'quarantined version diff must be 409 got {st}')
            j = json.loads(data.decode('utf-8') or '{}')
            eq(j.get('code'), 'FILE_QUARANTINED', f'diff quarantine code {j}')
            ok(b'secret-version' not in data and b'secret-version' not in data, 'diff must not leak version text')
        test('E122-B 2. 隔离文件两个历史版本 diff 返回 409 FILE_QUARANTINED 且不泄露文本', version_diff_blocked)

        # 3. 预览
        def preview_blocked():
            iid = create_item(srv, c, 'e122-preview.txt', mime='text/plain')
            upload_simple(srv, c, iid, b'preview-secret-body')
            st, j, _ = japi(srv, 'GET', f'/files/{iid}/preview', cookie=c)
            eq(st, 200, f'healthy preview {st} {j}')
            eq(j.get('previewKind'), 'text', f'healthy preview kind {j}')
            corrupt_and_quarantine(srv, c, iid)
            st, j, _ = japi(srv, 'GET', f'/files/{iid}/preview', cookie=c)
            eq(st, 409, f'quarantined preview must be 409 got {st} {j}')
            eq(j.get('code'), 'FILE_QUARANTINED', f'preview quarantine code {j}')
            ok('preview-secret-body' not in json.dumps(j, ensure_ascii=False), 'preview must not include body')
            # 媒体预览在隔离后也必须 409，而不是返回失效 contentUrl
            mid = create_item(srv, c, 'e122-media.png', kind='image', mime='image/png')
            upload_simple(srv, c, mid, b'\x89PNG\r\n\x1a\nfake', mime='image/png')
            corrupt_and_quarantine(srv, c, mid)
            st, j, _ = japi(srv, 'GET', f'/files/{mid}/preview', cookie=c)
            eq(st, 409, f'quarantined media preview must be 409 got {st} {j}')
            eq(j.get('code'), 'FILE_QUARANTINED', f'media preview code {j}')
            ok('contentUrl' not in j, 'media preview must not return contentUrl')
        test('E122-C 3. 隔离文件文本/媒体预览返回 409 FILE_QUARANTINED，不返回空文本或 contentUrl', preview_blocked)

        # 4. 健康文件版本能力与隔离元数据语义保持
        def healthy_and_metadata():
            iid, vids = make_versions(srv, c, 'e122-ok.txt', ['ok-one', 'ok-two', 'ok-three'])
            got = set()
            for vid in vids:
                st, data, _ = http(srv, 'GET', f'/files/{iid}/versions/{vid}/content', cookie=c)
                eq(st, 200, f'healthy version download {st}'); got.add(data)
            eq(got, {b'ok-one', b'ok-two'}, 'healthy version bytes')
            st, j, _ = japi(srv, 'GET', f'/files/{iid}/versions/diff?from={vids[0]}&to=current', cookie=c)
            eq(st, 200, f'healthy diff {st} {j}')
            st, j, _ = japi(srv, 'GET', f'/files/{iid}/preview', cookie=c)
            eq(st, 200, f'healthy preview {st}')
            ok('ok-three' in (j.get('text') or ''), f'healthy preview text {j}')
            # 隔离文件：版本列表元数据仍 200（供备份恢复后查阅），恢复仍 409
            qid, qvids = state['iid'], state['vids']
            st, j, _ = japi(srv, 'GET', f'/files/{qid}/versions', cookie=c)
            eq(st, 200, f'quarantined versions list stays 200 got {st} {j}')
            ok(len(j.get('versions') or []) == 2 and 'versions' in j, f'list metadata {j}')
            ok('secret-version' not in json.dumps(j, ensure_ascii=False), 'list must not leak version content')
            st, j, _ = japi(srv, 'POST', f'/files/{qid}/versions/{qvids[0]}/restore', {}, cookie=c)
            eq(st, 409, f'quarantined restore stays 409 got {st} {j}')
            eq(j.get('code'), 'FILE_QUARANTINED', f'restore quarantine code {j}')
        test('E122-D 4. 健康文件预览/历史版本/diff 正常；隔离版本列表元数据 200、恢复 409', healthy_and_metadata)

    finally:
        srv.stop()
    passed = sum(1 for _, p, _ in results if p)
    print(f'\nE122 结果: {passed}/{len(results)} 组通过')
    sys.exit(0 if passed == len(results) else 1)


if __name__ == '__main__':
    main()