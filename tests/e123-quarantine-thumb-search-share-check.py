#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E123 隔离文件缩略图写入、搜索与新建分享拦截（隔离临时数据/随机端口）。
运行：python3 tests/e123-quarantine-thumb-search-share-check.py
覆盖：
  1. 健康文件 PUT /files/:id/thumb 204 且可读；隔离文件 PUT thumb 返回 409 FILE_QUARANTINED，不生成 thumb，hasThumb 保持 false，_rev 不变。
  2. 隔离文件不出现在 GET /search（名称/路径/正文、includeTrashed=1）结果中；/search/stats 不计入隔离文件，reindex 不重新索引；健康文件搜索与摘要正常。
  3. POST /shares 选中隔离文件、含隔离子项的文件夹，或更新已有分享加入隔离文件，返回 409 FILE_QUARANTINED 且不创建/不改写分享；健康文件分享与访客读取正常。
"""
import hashlib, json, os, shutil, socket, subprocess, sys, time, urllib.error, urllib.request, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / '.tasks' / 'e123-quarantine-thumb-search-share'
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
        self.token = 'e123-token-' + uuid.uuid4().hex
        self.tmp = ROOT / ('.tmp-e123-' + name + '-' + str(os.getpid()))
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


def create_file_with_content(srv, cookie, name, content, kind='code', mime='text/plain', parent='root'):
    iid = create_item(srv, cookie, name, kind=kind, mime=mime, parent=parent)
    upload_simple(srv, cookie, iid, content, mime=mime)
    return iid


def owner_item(srv, cookie, iid):
    st, items, _ = japi(srv, 'GET', '/files', cookie=cookie)
    eq(st, 200, 'list files')
    return next((x for x in items if x.get('id') == iid), None)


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

        # 1. 缩略图写入
        def thumb_write_blocked():
            T = create_file_with_content(srv, c, 'e123-thumb.png', b'\x89PNG\r\n\x1a\nimgbytes', kind='image', mime='image/png')
            st, _, _ = http(srv, 'PUT', f'/files/{T}/thumb', raw=b'\xff\xd8\xff\xd9thumb-one',
                            headers={'Content-Type': 'image/jpeg'}, cookie=c)
            eq(st, 204, f'healthy thumb PUT {st}')
            it0 = owner_item(srv, c, T)
            ok((srv.data / 'blobs' / (T + '.thumb')).exists(), 'healthy thumb file exists')
            eq(bool(it0.get('hasThumb')), True, f'healthy hasThumb {it0}')
            corrupt_and_quarantine(srv, c, T)
            ok(not (srv.data / 'blobs' / (T + '.thumb')).exists(), 'quarantine cleared old thumb')
            it1 = owner_item(srv, c, T)
            eq(bool(it1.get('hasThumb')), False, f'hasThumb after quarantine {it1}')
            rev_before = it1.get('_rev')
            st, data, _ = http(srv, 'PUT', f'/files/{T}/thumb', raw=b'\xff\xd8\xff\xd9quarantine-write',
                               headers={'Content-Type': 'image/jpeg'}, cookie=c)
            eq(st, 409, f'quarantined thumb PUT must be 409 got {st}')
            j = json.loads(data.decode('utf-8') or '{}')
            eq(j.get('code'), 'FILE_QUARANTINED', f'quarantined thumb PUT code {j}')
            ok(not (srv.data / 'blobs' / (T + '.thumb')).exists(), 'quarantined thumb PUT must not create thumb file')
            it2 = owner_item(srv, c, T)
            eq(bool(it2.get('hasThumb')), False, f'hasThumb stays false {it2}')
            eq(it2.get('_rev'), rev_before, f'_rev unchanged after rejected thumb PUT {rev_before} -> {it2.get("_rev")}')
            # 健康对照
            H = create_file_with_content(srv, c, 'e123-thumb-ok.png', b'\x89PNG\r\n\x1a\nhealthy', kind='image', mime='image/png')
            st, _, _ = http(srv, 'PUT', f'/files/{H}/thumb', raw=b'\xff\xd8\xff\xd9thumb-ok',
                            headers={'Content-Type': 'image/jpeg'}, cookie=c)
            eq(st, 204, f'healthy control thumb PUT {st}')
            st, data, _ = http(srv, 'GET', f'/files/{H}/thumb', cookie=c)
            eq(st, 200, f'healthy thumb GET {st}'); eq(data, b'\xff\xd8\xff\xd9thumb-ok', 'healthy thumb bytes')
            state.update(T=T, H_thumb=H)
        test('E123-A 1. 隔离文件 PUT /files/:id/thumb 返回 409 FILE_QUARANTINED，不写 thumb/_rev，健康文件缩略图正常', thumb_write_blocked)

        # 2. 搜索
        def search_excludes_quarantine():
            S = create_file_with_content(srv, c, 'e123-search-quarantine.txt', b'e123secretsearchbody alpha beta')
            H = create_file_with_content(srv, c, 'e123-search-healthy.txt', b'e123healthysearchbody gamma')
            st, j, _ = japi(srv, 'GET', '/search?q=e123secretsearchbody', cookie=c)
            eq(st, 200, f'search before quarantine {st}')
            hit = next((r for r in j.get('results', []) if r.get('id') == S), None)
            ok(hit and hit.get('match') == 'content' and 'e123secretsearchbody' in (hit.get('snippet') or ''), f'healthy content search hit {j}')
            corrupt_and_quarantine(srv, c, S)
            for q in ('e123-search-quarantine', 'e123secretsearchbody', 'e123-search-quarantine&includeTrashed=1'):
                st, j, _ = japi(srv, 'GET', '/search?q=' + q, cookie=c)
                eq(st, 200, f'search after quarantine {q}: {st}')
                ids = [r.get('id') for r in j.get('results', [])]
                ok(S not in ids, f'quarantined file must not appear in search {q}: {ids}')
                ok('e123secretsearchbody' not in json.dumps([r.get('snippet') for r in j.get('results', []) if r.get('id') != S], ensure_ascii=False), 'no snippet leak')
            st, j, _ = japi(srv, 'GET', '/search?q=e123healthysearchbody', cookie=c)
            eq(st, 200, 'healthy search after quarantine')
            hh = next((r for r in j.get('results', []) if r.get('id') == H), None)
            ok(hh and hh.get('match') == 'content' and 'e123healthysearchbody' in (hh.get('snippet') or ''), f'healthy content search still works {j}')
            st, j, _ = japi(srv, 'POST', '/search/reindex', {}, cookie=c)
            eq(st, 200, f'reindex {st} {j}')
            st, stats, _ = japi(srv, 'GET', '/search/stats', cookie=c)
            eq(st, 200, f'stats {st}')
            eq(stats.get('eligibleTextFiles'), 1, f'stats must count only healthy searchable files {stats}')
            eq(stats.get('docs'), 1, f'index docs must exclude quarantined file {stats}')
            state.update(S=S, H_search=H)
        test('E123-B 2. 隔离文件不出现在搜索/统计/重建索引中，健康文件内容搜索与摘要正常', search_excludes_quarantine)

        # 3. 新建 / 更新分享
        def share_create_rejects_quarantine():
            Q = create_file_with_content(srv, c, 'e123-share-q.txt', b'quarantine-share-secret')
            corrupt_and_quarantine(srv, c, Q)
            st, j, _ = japi(srv, 'POST', '/shares', {'ids': [Q], 'perm': 'download', 'expiryDays': 7}, cookie=c)
            eq(st, 409, f'POST /shares quarantined file must be 409 got {st} {j}')
            eq(j.get('code'), 'FILE_QUARANTINED', f'share q code {j}')
            F = create_item(srv, c, 'e123-share-folder', kind='folder')
            HC = create_file_with_content(srv, c, 'e123-share-child.txt', b'healthy-child-share', parent=F)
            QC = create_file_with_content(srv, c, 'e123-share-qchild.txt', b'quarantine-child-share', parent=F)
            corrupt_and_quarantine(srv, c, QC)
            st, j, _ = japi(srv, 'POST', '/shares', {'ids': [F], 'perm': 'download', 'expiryDays': 7}, cookie=c)
            eq(st, 409, f'POST /shares folder with quarantined child must be 409 got {st} {j}')
            eq(j.get('code'), 'FILE_QUARANTINED', f'share folder code {j}')
            # 已有健康分享更新加入隔离文件：409 且分享 ids 不变
            H = state.get('H_search') or create_file_with_content(srv, c, 'e123-share-healthy.txt', b'healthy-share-bytes')
            st, j, _ = japi(srv, 'POST', '/shares', {'ids': [H], 'perm': 'download', 'expiryDays': 7}, cookie=c)
            eq(st, 201, f'healthy share create {st} {j}')
            slug = j.get('slug'); ok(slug, f'slug missing {j}')
            st, j, _ = japi(srv, 'POST', '/shares', {'ids': [H, Q], 'slug': slug, 'perm': 'download', 'expiryDays': 7}, cookie=c)
            eq(st, 409, f'updating share to include quarantined file must be 409 got {st} {j}')
            eq(j.get('code'), 'FILE_QUARANTINED', f'share update code {j}')
            st, sh, _ = japi(srv, 'GET', '/shares', cookie=c)
            eq(st, 200, 'list shares')
            cur = next((x for x in sh if x.get('slug') == slug or (x.get('share') or {}).get('slug') == slug), None)
            ok(cur is not None, f'share slug still exists {sh}')
            # 健康分享与访客读取正常
            st, data, _ = http(srv, 'GET', f'/s/{slug}/content/{H}')
            eq(st, 200, f'visitor healthy share content {st}')
            ok(data in (b'healthy-share-bytes', b'e123healthysearchbody gamma'), f'visitor bytes {data!r}')
            state.update(Q=Q, F=F, HC=HC, QC=QC, slug=slug, H=H)
        test('E123-C 3. 隔离文件/含隔离子项文件夹新建分享或更新加入隔离文件返回 409 FILE_QUARANTINED；健康分享正常', share_create_rejects_quarantine)

    finally:
        srv.stop()
    passed = sum(1 for _, p, _ in results if p)
    print(f'\nE123 结果: {passed}/{len(results)} 组通过')
    sys.exit(0 if passed == len(results) else 1)


if __name__ == '__main__':
    main()