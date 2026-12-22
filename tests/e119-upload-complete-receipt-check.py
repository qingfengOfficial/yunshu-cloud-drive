#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E119 上传完成回执与过期/取消会话静默旧内容（隔离临时数据/随机端口）。
运行：python3 tests/e119-upload-complete-receipt-check.py
覆盖：
  1. 已有内容文件的新上传会话被 DELETE 取消后，complete 返回 410，不再 200 recovered 假装成功。
  2. 上传会话超时被清理后，complete 返回 410 且旧内容与修订号不变。
  3. 成功 complete 后立即重复 complete 幂等返回 200 recovered；已完成会话拒绝继续 PUT 分片。
  4. 完成后再次发起新上传不是可续传会话，可正常覆盖并保留旧版本。
  5. 成功完成后文件元数据又被修改时，旧 complete 重试返回 409 UPLOAD_CONFLICT。
"""
import hashlib, json, os, shutil, socket, subprocess, sys, time, urllib.error, urllib.request, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / '.tasks' / 'e119-upload-complete-receipt'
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
        self.token = 'e119-token-' + uuid.uuid4().hex
        self.tmp = ROOT / ('.tmp-e119-' + name + '-' + str(os.getpid()))
        self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'
        self.proc = None; self.port = 0; self.base = ''; self.log = None

    def start(self):
        if not self.port: self.port = free_port()
        self.base = f'http://127.0.0.1:{self.port}'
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


def owner_item(srv, cookie, iid):
    st, items, _ = japi(srv, 'GET', '/files', cookie=cookie)
    eq(st, 200, 'list files')
    return next((x for x in items if x.get('id') == iid), None)


def file_content(srv, cookie, iid):
    st, data, _ = http(srv, 'GET', f'/files/{iid}/content?download=1', cookie=cookie)
    eq(st, 200, f'get content {iid}: {st}')
    return data


def init_upload(srv, cookie, iid, buf, mime='text/plain', if_match=None):
    hd = {'If-Match': if_match} if if_match else None
    return japi(srv, 'POST', f'/files/{iid}/uploads',
                {'size': len(buf), 'parts': 1, 'partSize': 512 * 1024, 'mime': mime,
                 'fingerprint': hashlib.sha256(buf).hexdigest()}, headers=hd, cookie=cookie)


def put_part(srv, cookie, iid, buf, n=0):
    return http(srv, 'PUT', f'/uploads/{iid}/parts/{n}', raw=buf,
                headers={'Content-Type': 'application/octet-stream'}, cookie=cookie)[0]


def complete_upload(srv, cookie, iid):
    return japi(srv, 'POST', f'/uploads/{iid}/complete', {}, cookie=cookie)


def create_file(srv, cookie, name, content, mime='text/plain'):
    buf = content if isinstance(content, bytes) else content.encode('utf-8')
    iid = new_id()
    st, j, _ = japi(srv, 'POST', '/files', {'id': iid, 'name': name, 'kind': 'code', 'size': 0,
                                            'parent': 'root', 'mime': mime}, cookie=cookie)
    ok(st in (200, 201), f'create file {name}: {st} {j}')
    st, j, _ = init_upload(srv, cookie, iid, buf, mime=mime)
    ok(st in (200, 201), f'init upload {name}: {st} {j}')
    eq(put_part(srv, cookie, iid, buf), 204, f'put part {name}')
    st, j, _ = complete_upload(srv, cookie, iid)
    eq(st, 200, f'complete upload {name}: {st} {j}')
    return iid


def upload_new_content(srv, cookie, iid, buf, if_match=None):
    st, j, _ = init_upload(srv, cookie, iid, buf, if_match=if_match)
    ok(st in (200, 201), f'init new upload {iid}: {st} {j}')
    eq(put_part(srv, cookie, iid, buf), 204, f'put new part {iid}')
    return complete_upload(srv, cookie, iid)


def main():
    srv = Server('main'); srv.start()
    try:
        c = login_cookie(srv, {'user': 'admin', 'token': srv.token})

        def cancel_then_complete():
            iid = create_file(srv, c, 'e119-cancel.txt', b'old-content-cancel')
            before = owner_item(srv, c, iid)
            buf = b'NEW-CONTENT-AFTER-CANCEL'
            st, j, _ = init_upload(srv, c, iid, buf)
            eq(st, 201, f'init pending upload {st} {j}')
            st, _, _ = http(srv, 'DELETE', f'/uploads/{iid}', cookie=c)
            eq(st, 204, 'cancel upload session')
            st, j, _ = complete_upload(srv, c, iid)
            eq(st, 410, f'complete after cancel must be 410, got {st} {j}')
            eq(j.get('code'), 'UPLOAD_SESSION_EXPIRED', f'expired code {j}')
            eq(file_content(srv, c, iid), b'old-content-cancel', 'old content unchanged after cancelled complete')
            after = owner_item(srv, c, iid)
            eq(after.get('_rev'), before.get('_rev'), 'revision unchanged after cancelled complete')
        test('E119-A 1. 取消上传会话后 complete 返回 410 且旧内容/修订号不变', cancel_then_complete)

        def expired_session_complete():
            iid = create_file(srv, c, 'e119-expired.txt', b'old-content-expired')
            before = owner_item(srv, c, iid)
            buf = b'NEW-CONTENT-AFTER-EXPIRY'
            st, j, _ = init_upload(srv, c, iid, buf)
            eq(st, 201, f'init upload before expiry {st} {j}')
            mf = srv.data / 'tmp' / (iid + '.upload.json')
            meta = json.loads(mf.read_text(encoding='utf-8'))
            meta['touched'] = int(time.time() * 1000) - 11 * 60 * 1000
            mf.write_text(json.dumps(meta), encoding='utf-8')
            st, j, _ = complete_upload(srv, c, iid)
            eq(st, 410, f'complete after expiry must be 410, got {st} {j}')
            eq(j.get('code'), 'UPLOAD_SESSION_EXPIRED', f'expired code {j}')
            ok(not mf.exists(), 'expired upload manifest must be cleaned')
            eq(file_content(srv, c, iid), b'old-content-expired', 'old content unchanged after expired complete')
            after = owner_item(srv, c, iid)
            eq(after.get('_rev'), before.get('_rev'), 'revision unchanged after expired complete')
        test('E119-B 2. 上传会话超时清理后 complete 返回 410，旧内容/修订号不变', expired_session_complete)

        def completed_retry_and_parts_guard():
            iid = create_file(srv, c, 'e119-retry.txt', b'v1-content-for-retry')
            new = b'v2-content-committed-ok'
            st, comp, _ = upload_new_content(srv, c, iid, new)
            eq(st, 200, f'first complete {st} {comp}')
            ok(comp.get('size') == len(new), f'complete size {comp}')
            first = owner_item(srv, c, iid)
            st, again, _ = complete_upload(srv, c, iid)
            eq(st, 200, f'idempotent complete retry must be 200 got {st} {again}')
            ok(again.get('recovered') is True, f'retry recovered flag {again}')
            eq(again.get('size'), len(new), 'retry size matches committed')
            eq(again.get('revision'), comp.get('revision'), 'retry revision matches first complete')
            eq(again.get('etag'), comp.get('etag'), 'retry etag matches first complete')
            eq(file_content(srv, c, iid), new, 'content remains committed v2')
            st, j, _ = japi(srv, 'PUT', f'/uploads/{iid}/parts/0', raw=b'evil-overwrite-after-complete',
                            headers={'Content-Type': 'application/octet-stream'}, cookie=c)
            eq(st, 409, f'completed session must reject part PUT with 409 got {st} {j}')
            eq(j.get('code'), 'UPLOAD_COMPLETED', f'completed part code {j}')
            eq(file_content(srv, c, iid), new, 'part PUT after complete must not change content')
            after = owner_item(srv, c, iid)
            eq(after.get('_rev'), first.get('_rev'), 'revision unchanged after rejected part PUT')
        test('E119-C 3. 成功 complete 幂等重试 200，且已完成会话拒绝 PUT 分片 409 UPLOAD_COMPLETED', completed_retry_and_parts_guard)

        def new_upload_after_complete_versions():
            iid = create_file(srv, c, 'e119-next.txt', b'first-version-data')
            v1 = b'second-version-data'
            st, comp, _ = upload_new_content(srv, c, iid, v1)
            eq(st, 200, f'upload second version {st} {comp}')
            before = owner_item(srv, c, iid)
            v2 = b'third-version-data-longer'
            st, j, _ = init_upload(srv, c, iid, v2, if_match=before.get('etag'))
            eq(st, 201, f'new upload after completion must be fresh 201 got {st} {j}')
            eq(j.get('resumed'), False, f'completed session must not be resumable {j}')
            eq(put_part(srv, c, iid, v2), 204, 'put part for third version')
            st, comp2, _ = complete_upload(srv, c, iid)
            eq(st, 200, f'complete third version {st} {comp2}')
            eq(file_content(srv, c, iid), v2, 'third version content stored')
            st, vh, _ = japi(srv, 'GET', f'/files/{iid}/versions', cookie=c)
            eq(st, 200, f'get versions {st}')
            vs = vh.get('versions') or []
            ok(len(vs) >= 2, f'old versions must be retained, got {vs}')
            eq(file_content(srv, c, iid), v2, 'content still third version')
        test('E119-D 4. 完成后新上传为全新会话（resumed=false），正常覆盖并保留历史版本', new_upload_after_complete_versions)

        def metadata_conflict_after_complete():
            iid = create_file(srv, c, 'e119-conflict.txt', b'base-content')
            v2 = b'committed-content-before-rename'
            st, comp, _ = upload_new_content(srv, c, iid, v2)
            eq(st, 200, f'complete before rename {st} {comp}')
            st, j, _ = japi(srv, 'PATCH', f'/files/{iid}', {'name': 'e119-conflict-renamed.txt'}, cookie=c)
            eq(st, 200, f'rename after complete {st} {j}')
            st, j, _ = complete_upload(srv, c, iid)
            eq(st, 409, f'stale complete after metadata change must be 409 got {st} {j}')
            eq(j.get('code'), 'UPLOAD_CONFLICT', f'conflict code {j}')
            ok(j.get('current'), f'conflict current snapshot missing {j}')
            eq(file_content(srv, c, iid), v2, 'content unchanged on stale complete conflict')
        test('E119-E 5. 成功完成后元数据再变化时旧 complete 重试返回 409 UPLOAD_CONFLICT', metadata_conflict_after_complete)

    finally:
        srv.stop()
    passed = sum(1 for _, p, _ in results if p)
    print(f'\nE119 结果: {passed}/{len(results)} 组通过')
    sys.exit(0 if passed == len(results) else 1)


if __name__ == '__main__':
    main()