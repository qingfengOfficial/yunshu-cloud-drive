#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E105 整库导入哈希完整性校验（隔离临时数据/随机端口）。
运行：python3 tests/e105-import-integrity-check.py
覆盖：
  1. 同大小篡改 blob 内容（哈希索引未变）的备份被 400 拒绝，目标数据不变；
  2. 伪造 hashIndex 指向错误哈希的备份被 400 拒绝，目标数据不变；
  3. 合法真实导出 zip 导入成功，hashIndex 保留且同内容秒传仍命中；
  4. 伪造跨空间 hashIndex 前缀被丢弃，导入后不产生跨空间秒传。
"""
import hashlib, io, json, os, shutil, socket, subprocess, sys, time, urllib.error, urllib.parse, urllib.request, uuid, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / '.tasks' / 'e105-import-integrity'
SHOTS.mkdir(parents=True, exist_ok=True)
results = []


def ok(cond, msg=''):
    if not cond:
        raise AssertionError(msg or 'assertion failed')


def eq(a, b, msg=''):
    if a != b:
        raise AssertionError(f'{msg}: got {a!r}, expected {b!r}')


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
        self.token = 'e105-token-' + uuid.uuid4().hex
        self.tmp = ROOT / ('.tmp-e105-' + name + '-' + str(os.getpid()))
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
        self.proc = subprocess.Popen(['node', 'server.js'], cwd=str(ROOT), env=env,
                                     stdout=self.log, stderr=self.log)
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


def http(srv, method, path, body=None, raw=None, headers=None, tok=None, cookie=None, timeout=40):
    hd = dict(headers or {})
    if tok: hd['Authorization'] = 'Bearer ' + tok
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


def japi(srv, method, path, body=None, raw=None, headers=None, tok=None, cookie=None, timeout=40):
    st, data, h = http(srv, method, path, body=body, raw=raw, headers=headers, tok=tok, cookie=cookie, timeout=timeout)
    try: j = json.loads(data.decode('utf-8') or '{}')
    except Exception: j = {'_raw': data[:300].decode('utf-8', 'replace')}
    return st, j, h


def login_admin(srv):
    st, j, h = japi(srv, 'POST', '/auth/login', {'user': 'admin', 'token': srv.token})
    eq(st, 200, f'admin login {st} {j}')
    sc = h.get('Set-Cookie', '').split(';')[0]
    ok(sc, 'login cookie')
    return sc


def mk_file(srv, name, kind='code', mime='text/plain', tok=None, cookie=None):
    fid = 'f' + uuid.uuid4().hex[:12]
    st, j, _ = japi(srv, 'POST', '/files', {'id': fid, 'name': name, 'kind': kind, 'size': 0, 'parent': 'root', 'mime': mime}, tok=tok, cookie=cookie)
    ok(st in (200, 201), f'create file {name}: {st} {j}')
    return fid


def upload_bytes(srv, name, content, kind='code', mime='text/plain', tok=None):
    buf = content if isinstance(content, bytes) else content.encode('utf-8')
    fid = mk_file(srv, name, kind=kind, mime=mime, tok=tok)
    st, j, _ = japi(srv, 'POST', f'/files/{fid}/uploads', {'size': len(buf), 'parts': 1, 'partSize': 512 * 1024, 'mime': mime, 'fingerprint': hashlib.sha256(buf).hexdigest()}, tok=tok)
    ok(st in (200, 201), f'upload session {name}: {st} {j}')
    st, _, _ = http(srv, 'PUT', f'/uploads/{fid}/parts/0', raw=buf, headers={'Content-Type': 'application/octet-stream'}, tok=tok)
    eq(st, 204, f'put part {name}')
    st, j, _ = japi(srv, 'POST', f'/uploads/{fid}/complete', {}, tok=tok)
    eq(st, 200, f'complete {name}: {j}')
    return fid


def read_db(srv):
    return json.loads((srv.data / 'db.json').read_text(encoding='utf-8'))


def rebuild_zip(original, db_mutator=None, blob_mutator=None):
    src = zipfile.ZipFile(io.BytesIO(original), 'r')
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_STORED) as z:
        for info in src.infolist():
            if info.filename == 'backup-manifest.json': continue  # E106：变体模拟无清单旧备份，专测 hashIndex 校验
            data = src.read(info.filename)
            if info.filename == 'db.json':
                db = json.loads(data.decode('utf-8'))
                if db_mutator: db_mutator(db)
                data = json.dumps(db, ensure_ascii=False).encode('utf-8')
            if blob_mutator: data = blob_mutator(info.filename, data)
            z.writestr(info.filename, data)
    return out.getvalue()


def import_zip(srv, cookie, payload):
    return japi(srv, 'POST', '/import', raw=payload, headers={'Content-Type': 'application/zip'}, cookie=cookie)


def sentinel_of(srv, cookie):
    st, j, _ = japi(srv, 'GET', '/files', cookie=cookie)
    eq(st, 200, f'list files {st}')
    files = j if isinstance(j, list) else j.get('files', [])
    names = {x.get('name') for x in files}
    ok('E105 目标哨兵.txt' in names, f'sentinel missing {names}')
    eq(len(files), 1, f'only sentinel should exist {names}')


def main():
    srvSrc = Server('src'); srvBad = Server('bad'); srvGood = Server('good'); srvGhost = Server('ghost')
    for s in (srvSrc, srvBad, srvGood, srvGhost): s.start()
    try:
        cookie_src = login_admin(srvSrc)
        cookie_bad = login_admin(srvBad); cookie_good = login_admin(srvGood); cookie_ghost = login_admin(srvGhost)
        st, uj, _ = japi(srvSrc, 'POST', '/admin/users', {'email': 'e105-member@example.com', 'password': 'e105-member-pass-12345', 'role': 'editor', 'quotaGB': 0.1}, tok=srvSrc.token)
        ok(st in (200, 201), f'create member {st} {uj}')
        member_id = uj['user']['id']
        content = 'E105 完整内容：导入时必须校验 SHA-256。'.encode('utf-8') + b' ' + os.urandom(2048)
        sha = hashlib.sha256(content).hexdigest()
        fid = upload_bytes(srvSrc, 'E105 校验文件.bin', content, kind='file', mime='application/octet-stream', tok=srvSrc.token)

        # 等服务端异步哈希索引落盘
        hit = None
        for _ in range(60):
            db = read_db(srvSrc)
            if db.get('hashIndex', {}).get('admin:' + sha) == fid:
                hit = True; break
            time.sleep(0.1)
        ok(hit, 'source hashIndex should contain admin:<sha>')

        st, exported, hdr = http(srvSrc, 'GET', '/export', cookie=cookie_src, timeout=60)
        eq(st, 200, f'export status {st}: {exported[:120]!r}')
        ok(exported[:2] == b'PK', 'export is zip')
        (SHOTS / 'e105-source-export.zip').write_bytes(exported)

        sentinel = b'E105 sentinel original content\n'
        for srv, cookie in ((srvBad, cookie_bad), (srvGood, cookie_good), (srvGhost, cookie_ghost)):
            upload_bytes(srv, 'E105 目标哨兵.txt', sentinel, tok=srv.token)

        # 1. 同大小篡改 blob 内容：原 hashIndex 不变，但实际内容不同
        def flip_same_size(name, data):
            if name == f'blobs/{fid}':
                b = bytearray(data); b[0] ^= 0xff; return bytes(b)
            return data
        tampered_blob = rebuild_zip(exported, blob_mutator=flip_same_size)
        eq(len(zipfile.ZipFile(io.BytesIO(tampered_blob)).read(f'blobs/{fid}')), len(content), 'tamper keeps same size')

        # 2. 伪造 hashIndex 指向另一份同大小内容真实哈希
        other_sha = hashlib.sha256(b'X' * len(content)).hexdigest()
        def forge_index(db):
            idx = db.get('hashIndex', {})
            for k in list(idx):
                if idx[k] == fid: del idx[k]
            idx['admin:' + other_sha] = fid
            db['hashIndex'] = idx
        forged_index = rebuild_zip(exported, db_mutator=forge_index)

        # 3. 完整合法导出
        valid = exported

        # 4. 跨空间伪造前缀：把 admin 文件的 admin:<sha> 改成 <member_id>:<sha>
        def forge_owner_prefix(db):
            idx = db.get('hashIndex', {})
            db['hashIndex'] = {((member_id + ':' + k.split(':', 1)[1]) if idx[k] == fid and ':' in k else k): v for k, v in idx.items()}
        forged_owner = rebuild_zip(exported, db_mutator=forge_owner_prefix)

        def bad_tamper():
            st, j, _ = import_zip(srvBad, cookie_bad, tampered_blob)
            eq(st, 400, f'same-size tamper should be rejected: {st} {j}')
            ok('哈希' in str(j.get('error', '')) and '不一致' in str(j.get('error', '')), f'error explains hash mismatch: {j}')
            sentinel_of(srvBad, cookie_bad)
            st, got, _ = http(srvBad, 'GET', '/files', cookie=cookie_bad); eq(st, 200, 'sentinel list readable')
            db = read_db(srvBad)
            ok('admin:' + sha not in db.get('hashIndex', {}), 'rejected backup must not leave hash index')
            ok(fid not in db.get('items', {}), 'rejected backup must not leave items')
        test('同大小篡改 blob 的备份被 400 拒绝，目标文件/哈希索引不变', bad_tamper)

        def bad_index():
            st, j, _ = import_zip(srvBad, cookie_bad, forged_index)
            eq(st, 400, f'forged hashIndex should be rejected: {st} {j}')
            ok('哈希' in str(j.get('error', '')) and '不一致' in str(j.get('error', '')), f'error explains hash mismatch: {j}')
            sentinel_of(srvBad, cookie_bad)
            ok(other_sha not in read_db(srvBad).get('hashIndex', {}).get('admin:' + other_sha, ''), 'no forged hash entry')
        test('伪造 hashIndex 的备份被 400 拒绝，目标数据不变', bad_index)

        def good_import():
            st, j, _ = import_zip(srvGood, cookie_good, valid)
            eq(st, 200, f'valid import {st} {j}')
            ok(j.get('imported', 0) >= 1 and j.get('blobs', 0) >= 1, f'import summary {j}')
            st, got, _ = http(srvGood, 'GET', f'/files/{fid}/content', cookie=cookie_good)
            eq(st, 200, f'restored content status {st}')
            eq(got, content, 'restored content equals source')
            db = read_db(srvGood)
            eq(db.get('hashIndex', {}).get('admin:' + sha), fid, 'hash index preserved after valid import')
            target = mk_file(srvGood, 'E105 秒传目标.bin', kind='file', mime='application/octet-stream', tok=srvGood.token)
            dedup = None
            for _ in range(30):
                st, j, _ = japi(srvGood, 'POST', '/uploads/check', {'sha256': sha, 'size': len(content), 'targetId': target}, tok=srvGood.token)
                if st == 200 and j.get('deduped'): dedup = j; break
                time.sleep(0.1)
            ok(dedup, 'instant upload should hit after valid restore')
            eq(dedup.get('from'), fid, 'dedup source is restored file')
            st, got, _ = http(srvGood, 'GET', f'/files/{target}/content', tok=srvGood.token)
            eq(st, 200, 'dedup content status'); eq(got, content, 'dedup content equals restored')
        test('合法真实导出备份导入成功，hashIndex 保留且同内容秒传命中', good_import)

        def ghost_prefix():
            st, j, _ = import_zip(srvGhost, cookie_ghost, forged_owner)
            eq(st, 200, f'foreign-prefix hash entry should be discarded not fatal: {st} {j}')
            db = read_db(srvGhost)
            ok((member_id + ':' + sha) not in db.get('hashIndex', {}), 'no member hash entry from forged owner prefix')
            ok(not any(k.startswith(member_id + ':') and v == fid for k, v in db.get('hashIndex', {}).items()), 'restored admin item must not be indexed under member')
            st, got, _ = http(srvGhost, 'GET', f'/files/{fid}/content', cookie=cookie_ghost)
            eq(st, 200, 'restored file still readable'); eq(got, content, 'restored file content intact')
            st, mh, _ = japi(srvGhost, 'POST', '/auth/login', {'email': 'e105-member@example.com', 'password': 'e105-member-pass-12345'})
            eq(st, 200, f'member login after restore {st} {mh}')
            # 重新从响应头取 member cookie
            st2, data2, h2 = http(srvGhost, 'POST', '/auth/login', body={'email': 'e105-member@example.com', 'password': 'e105-member-pass-12345'})
            eq(st2, 200, 'member login header')
            mcookie = h2.get('Set-Cookie', '').split(';')[0]
            ok(mcookie, 'member cookie')
            target = mk_file(srvGhost, 'E105 成员目标.bin', kind='file', mime='application/octet-stream', cookie=mcookie)
            st, j, _ = japi(srvGhost, 'POST', '/uploads/check', {'sha256': sha, 'size': len(content), 'targetId': target}, cookie=mcookie)
            eq(st, 200, f'upload check {st} {j}')
            ok(not j.get('deduped'), f'no cross-owner dedup from forged prefix: {j}')
        test('伪造跨空间哈希前缀被丢弃，不产生跨空间秒传', ghost_prefix)

    finally:
        for s in (srvSrc, srvBad, srvGood, srvGhost): s.stop()

    bad = [r for r in results if not r[1]]
    print(f'\n{len(results) - len(bad)}/{len(results)} passed')
    if bad: sys.exit(1)


if __name__ == '__main__':
    main()