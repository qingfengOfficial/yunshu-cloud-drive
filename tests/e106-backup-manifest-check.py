#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E106 备份校验清单与版本内容校验（隔离临时数据/随机端口）。
运行：python3 tests/e106-backup-manifest-check.py
覆盖：
  1. 真实导出 zip 含 backup-manifest.json，列出 db.json / blobs / versions 的 SHA-256 与大小且与实际内容一致；
  2. 同大小篡改历史版本 blob 或篡改 db.json 的备份被 400 拒绝（校验清单不一致/大小不符），目标数据不变；
  3. 清单缺失文件、清单外多余归档文件均被 400 拒绝；
  4. 带清单的合法备份导入恢复当前内容与历史版本；无清单的旧备份仍可导入（向后兼容），且不把清单当成普通文件导入。
"""
import hashlib, io, json, os, shutil, socket, subprocess, sys, time, urllib.error, urllib.parse, urllib.request, uuid, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / '.tasks' / 'e106-backup-manifest'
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
        self.token = 'e106-token-' + uuid.uuid4().hex
        self.tmp = ROOT / ('.tmp-e106-' + name + '-' + str(os.getpid()))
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


def http(srv, method, path, body=None, raw=None, headers=None, tok=None, cookie=None, timeout=60):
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


def japi(srv, method, path, body=None, raw=None, headers=None, tok=None, cookie=None, timeout=60):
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


def mk_file(srv, name, kind='code', mime='application/octet-stream', tok=None):
    fid = 'f' + uuid.uuid4().hex[:12]
    st, j, _ = japi(srv, 'POST', '/files', {'id': fid, 'name': name, 'kind': kind, 'size': 0, 'parent': 'root', 'mime': mime}, tok=tok)
    ok(st in (200, 201), f'create file {name}: {st} {j}')
    return fid


def upload_bytes(srv, name, content, tok=None):
    fid = mk_file(srv, name, kind='code', mime='text/plain', tok=tok)
    st, j, _ = japi(srv, 'POST', f'/files/{fid}/uploads', {'size': len(content), 'parts': 1, 'partSize': 512 * 1024, 'mime': 'text/plain', 'fingerprint': hashlib.sha256(content).hexdigest()}, tok=tok)
    ok(st in (200, 201), f'upload session {name}: {st} {j}')
    st, _, _ = http(srv, 'PUT', f'/uploads/{fid}/parts/0', raw=content, headers={'Content-Type': 'application/octet-stream'}, tok=tok)
    eq(st, 204, f'put part {name}')
    st, j, _ = japi(srv, 'POST', f'/uploads/{fid}/complete', {}, tok=tok)
    eq(st, 200, f'complete {name}: {j}')
    return fid


def read_db(srv):
    return json.loads((srv.data / 'db.json').read_text(encoding='utf-8'))


def rebuild_zip(original, db_mutator=None, entry_mutator=None, drop_names=None):
    """entry_mutator(name, data) -> bytes or None(删除该条目)；drop_names 额外删除指定条目。"""
    src = zipfile.ZipFile(io.BytesIO(original), 'r')
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_STORED) as z:
        for info in src.infolist():
            name = info.filename
            if drop_names and name in drop_names: continue
            data = src.read(name)
            if name == 'db.json' and db_mutator:
                db = json.loads(data.decode('utf-8')); db_mutator(db)
                data = json.dumps(db, ensure_ascii=False).encode('utf-8')
            if entry_mutator:
                data = entry_mutator(name, data)
                if data is None: continue
            z.writestr(name, data)
    return out.getvalue()


def import_zip(srv, cookie, payload):
    return japi(srv, 'POST', '/import', raw=payload, headers={'Content-Type': 'application/zip'}, cookie=cookie)


def sentinel_ok(srv, cookie):
    st, j, _ = japi(srv, 'GET', '/files', cookie=cookie)
    eq(st, 200, f'list files {st}')
    files = j if isinstance(j, list) else j.get('files', [])
    names = {x.get('name') for x in files}
    eq(len(files), 1, f'only sentinel should exist {names}')
    ok('E106 目标哨兵.txt' in names, f'sentinel missing {names}')


def main():
    srvSrc = Server('src'); srvBad = Server('bad'); srvGood = Server('good'); srvLegacy = Server('legacy')
    for s in (srvSrc, srvBad, srvGood, srvLegacy): s.start()
    try:
        c_src = login_admin(srvSrc); c_bad = login_admin(srvBad); c_good = login_admin(srvGood); c_legacy = login_admin(srvLegacy)
        content1 = ('E106-v1 ' + 'a' * 2048).encode('utf-8')
        content2 = ('E106-v2 ' + 'b' * 2048).encode('utf-8')
        fid = upload_bytes(srvSrc, 'E106 清单文件.bin', content1, tok=srvSrc.token)
        st, j, _ = japi(srvSrc, 'PUT', f'/files/{fid}/content', raw=content2, headers={'Content-Type': 'application/octet-stream'}, cookie=c_src)
        eq(st, 200, f'update to v2 {st} {j}')
        st, vj, _ = japi(srvSrc, 'GET', f'/files/{fid}/versions', cookie=c_src)
        eq(st, 200, f'list versions {st} {vj}')
        versions = vj.get('versions', [])
        ok(len(versions) >= 1, f'version exists {vj}')
        vid = versions[0]['id']
        src_db = read_db(srvSrc)
        eq(src_db['items'][fid]['size'], len(content2), 'source current size')

        st, exported, _ = http(srvSrc, 'GET', '/export', cookie=c_src)
        eq(st, 200, f'export {st}: {exported[:120]!r}')
        ok(exported[:2] == b'PK', 'export zip')
        (SHOTS / 'e106-source-export.zip').write_bytes(exported)
        z = zipfile.ZipFile(io.BytesIO(exported))
        names = set(z.namelist())

        def manifest_check():
            ok('backup-manifest.json' in names, f'manifest included {sorted(names)[:10]}')
            mf = json.loads(z.read('backup-manifest.json').decode('utf-8'))
            eq(mf.get('version'), 1, 'manifest version'); eq(mf.get('algorithm'), 'sha256', 'manifest algorithm')
            files = mf.get('files', {})
            ok(isinstance(files, dict) and files, 'manifest files map')
            archive_names = names - {'backup-manifest.json'}
            eq(set(files.keys()), archive_names, 'manifest lists every archive entry except itself')
            for n in ('db.json', f'blobs/{fid}', f'versions/{fid}/{vid}'):
                ok(n in files, f'{n} listed in manifest')
            for n in archive_names:
                data = z.read(n)
                meta = files[n]
                eq(meta['size'], len(data), f'manifest size {n}')
                eq(meta['sha256'], hashlib.sha256(data).hexdigest(), f'manifest sha {n}')
            eq(z.read(f'blobs/{fid}'), content2, 'archive current blob matches v2')
            eq(z.read(f'versions/{fid}/{vid}'), content1, 'archive version blob matches v1')
        test('导出 zip 含校验清单：覆盖 db/blobs/versions 且 SHA-256/大小与实际一致', manifest_check)

        sentinel = b'E106 sentinel keep\n'
        for srv, ck in ((srvBad, c_bad), (srvGood, c_good), (srvLegacy, c_legacy)):
            upload_bytes(srv, 'E106 目标哨兵.txt', sentinel, tok=srv.token)

        def tamper_version(name, data):
            if name == f'versions/{fid}/{vid}':
                b = bytearray(data); b[0] ^= 0xff; return bytes(b)
            return data
        tampered_version = rebuild_zip(exported, entry_mutator=tamper_version)

        def tamper_db(name, data):
            if name == 'db.json': return data + b' '
            return data
        tampered_db = rebuild_zip(exported, entry_mutator=tamper_db)

        def manifest_missing_file():
            # 删除 zip 内的 blob，但清单仍列出它
            p = rebuild_zip(exported, drop_names={f'blobs/{fid}'})
            st, j, _ = import_zip(srvBad, c_bad, p)
            eq(st, 400, f'missing listed blob should 400 {st} {j}')
            ok('校验清单' in str(j.get('error', '')), f'error mentions manifest {j}')
            sentinel_ok(srvBad, c_bad)

        def manifest_extra_file():
            # 清单里删去 blobs 条目，但 zip 仍带该文件（等价于夹带未列文件）
            def drop_from_manifest(_, data):
                return data
            def mf_mutator(name, data):
                return data
            src = zipfile.ZipFile(io.BytesIO(exported))
            out = io.BytesIO()
            with zipfile.ZipFile(out, 'w', zipfile.ZIP_STORED) as zo:
                for info in src.infolist():
                    d = src.read(info.filename)
                    if info.filename == 'backup-manifest.json':
                        mf = json.loads(d.decode('utf-8'))
                        mf['files'].pop(f'blobs/{fid}', None)
                        d = json.dumps(mf, ensure_ascii=False).encode('utf-8')
                    zo.writestr(info.filename, d)
            st, j, _ = import_zip(srvBad, c_bad, out.getvalue())
            eq(st, 400, f'unlisted archived file should 400 {st} {j}')
            ok('清单之外' in str(j.get('error', '')), f'error mentions extra file {j}')
            sentinel_ok(srvBad, c_bad)

        def bad_hash_cases():
            for label, payload in (('tampered-version', tampered_version), ('tampered-db', tampered_db)):
                st, j, _ = import_zip(srvBad, c_bad, payload)
                eq(st, 400, f'{label} should 400 {st} {j}')
                msg = str(j.get('error', ''))
                ok('校验清单' in msg and ('不一致' in msg or '大小' in msg), f'{label} error: {j}')
                sentinel_ok(srvBad, c_bad)
                db = read_db(srvBad)
                ok(fid not in db.get('items', {}), f'{label} left no restored items')
            manifest_missing_file()
            manifest_extra_file()
        test('同大小篡改历史版本、篡改 db、缺清单文件、清单外多余文件均 400 且目标不变', bad_hash_cases)

        def good_import():
            st, j, _ = import_zip(srvGood, c_good, exported)
            eq(st, 200, f'valid manifest import {st} {j}')
            st, got, _ = http(srvGood, 'GET', f'/files/{fid}/content', cookie=c_good)
            eq(st, 200, 'restored current content status'); eq(got, content2, 'restored current content equals v2')
            st, gotv, _ = http(srvGood, 'GET', f'/files/{fid}/versions/{vid}/content', cookie=c_good)
            eq(st, 200, 'restored version content status'); eq(gotv, content1, 'restored version content equals v1')
            st, j, _ = japi(srvGood, 'GET', '/files', cookie=c_good)
            files = j if isinstance(j, list) else j.get('files', [])
            names2 = {x.get('name') for x in files}
            ok('E106 清单文件.bin' in names2, f'restored file listed {names2}')
            ok('backup-manifest.json' not in names2, 'manifest is not imported as a user file')
        def legacy_import():
            legacy = rebuild_zip(exported, drop_names={'backup-manifest.json'})
            st, j, _ = import_zip(srvLegacy, c_legacy, legacy)
            eq(st, 200, f'legacy backup without manifest should import {st} {j}')
            st, got, _ = http(srvLegacy, 'GET', f'/files/{fid}/content', cookie=c_legacy)
            eq(st, 200, 'legacy restored content status'); eq(got, content2, 'legacy restored content equals v2')
        test('带清单合法备份恢复当前内容与历史版本', good_import)
        test('无清单旧备份仍可导入（向后兼容）', legacy_import)

    finally:
        for s in (srvSrc, srvBad, srvGood, srvLegacy): s.stop()

    bad = [r for r in results if not r[1]]
    print(f'\n{len(results) - len(bad)}/{len(results)} passed')
    if bad: sys.exit(1)


if __name__ == '__main__':
    main()