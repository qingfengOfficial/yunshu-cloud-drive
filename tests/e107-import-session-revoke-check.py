#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E107 整库导入后成员会话撤销与孤儿会话清理（隔离临时数据/随机端口）。
运行：python3 tests/e107-import-session-revoke-check.py
覆盖：
  1. 导入替换账户后，旧成员会话 401，备份内成员可用备份密码登录；
  2. 导入降级成员角色（editor→viewer）后，旧会话 401，重新登录为 viewer 且写入 403；
  3. 导入后当前管理员会话仍有效，可继续列出文件并导出；
  4. 错误密码、已不存在账户的旧凭据无法登录；导入响应 revokedSessions 计数正确。
"""
import hashlib, io, json, os, shutil, socket, subprocess, sys, time, urllib.error, urllib.request, uuid, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / '.tasks' / 'e107-import-session-revoke'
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
        self.token = 'e107-token-' + uuid.uuid4().hex
        self.tmp = ROOT / ('.tmp-e107-' + name + '-' + str(os.getpid()))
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


def login(srv, body, expect=200):
    st, j, h = japi(srv, 'POST', '/auth/login', body)
    eq(st, expect, f'login {body.get("email") or body.get("user")} {st} {j}')
    sc = h.get('Set-Cookie', '').split(';')[0] if st == 200 else ''
    return sc, j


def login_admin(srv):
    sc, _ = login(srv, {'user': 'admin', 'token': srv.token})
    ok(sc, 'admin cookie')
    return sc


def create_member(srv, email, password, role, quota=0.1):
    st, j, _ = japi(srv, 'POST', '/admin/users', {'email': email, 'password': password, 'role': role, 'quotaGB': quota}, tok=srv.token)
    ok(st in (200, 201), f'create member {email}: {st} {j}')
    return j['user']['id']


def read_db(srv):
    return json.loads((srv.data / 'db.json').read_text(encoding='utf-8'))


def rebuild_db_zip(original, db_mutator, drop_manifest=True):
    src = zipfile.ZipFile(io.BytesIO(original), 'r')
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_STORED) as z:
        for info in src.infolist():
            if drop_manifest and info.filename == 'backup-manifest.json': continue
            data = src.read(info.filename)
            if info.filename == 'db.json':
                db = json.loads(data.decode('utf-8')); db_mutator(db)
                data = json.dumps(db, ensure_ascii=False).encode('utf-8')
            z.writestr(info.filename, data)
    return out.getvalue()


def import_zip(srv, cookie, payload):
    return japi(srv, 'POST', '/import', raw=payload, headers={'Content-Type': 'application/zip'}, cookie=cookie)


def main():
    srvSrc = Server('src'); srvDst = Server('dst'); srvDemote = Server('demote')
    for s in (srvSrc, srvDst, srvDemote): s.start()
    try:
        c_src = login_admin(srvSrc); c_dst = login_admin(srvDst); c_demote_admin = login_admin(srvDemote)
        mem_a_email, mem_a_pass = 'e107-member@example.com', 'e107-member-pass-12345'
        mem_a_id = create_member(srvSrc, mem_a_email, mem_a_pass, 'editor')
        # dst 原有成员（与备份不同账户），先登录拿到旧会话；导入后该账户被整库替换删除
        dst_c_email, dst_c_pass = 'e107-old@example.com', 'e107-old-pass-12345'
        dst_c_id = create_member(srvDst, dst_c_email, dst_c_pass, 'editor')
        c_old_member, _ = login(srvDst, {'email': dst_c_email, 'password': dst_c_pass})
        ok(c_old_member, 'old member cookie')
        # 降级场景：demote 服务上的成员角色将从 editor 恢复为 viewer（同 userId）
        demote_email, demote_pass = 'e107-demote@example.com', 'e107-demote-pass-12345'
        demote_id = create_member(srvDemote, demote_email, demote_pass, 'editor')
        c_demote_old, _ = login(srvDemote, {'email': demote_email, 'password': demote_pass})
        ok(c_demote_old, 'demote old cookie')
        demote_rec = json.loads(json.dumps(read_db(srvDemote)['users'][demote_id]))
        demote_rec['role'] = 'viewer'

        st, exported, _ = http(srvSrc, 'GET', '/export', cookie=c_src)
        eq(st, 200, f'src export {st}: {exported[:120]!r}')
        src_zip = zipfile.ZipFile(io.BytesIO(exported))
        src_db = json.loads(src_zip.read('db.json').decode('utf-8'))
        ok(mem_a_id in src_db.get('users', {}), 'backup includes member A')

        # 1+3. dst 导入：旧成员会话撤销，备份成员可登录，管理员会话保留
        state = {}
        def import_dst():
            st, j, _ = import_zip(srvDst, c_dst, exported)
            eq(st, 200, f'import dst {st} {j}')
            eq(j.get('revokedSessions'), 1, f'one old member session revoked {j}')
            state['import_resp'] = j
            # 旧会话立即 401（账户已不存在）
            st, j2, _ = japi(srvDst, 'GET', '/files', cookie=c_old_member)
            eq(st, 401, f'old orphan session must be rejected {st} {j2}')
            # 备份内成员使用备份密码可重新登录
            c_a, lj = login(srvDst, {'email': mem_a_email, 'password': mem_a_pass})
            state['c_a'] = c_a
            ok(c_a, 'restored member can login')
            st, j3, _ = japi(srvDst, 'GET', '/files', cookie=c_a)
            eq(st, 200, f'restored member files {st} {j3}')
        test('导入替换账户后旧成员会话 401，备份成员可用备份密码登录，revokedSessions 计数正确', import_dst)

        def admin_survives():
            st, j, _ = japi(srvDst, 'GET', '/files', cookie=c_dst)
            eq(st, 200, f'admin session survives import {st} {j}')
            st, exported2, _ = http(srvDst, 'GET', '/export', cookie=c_dst)
            eq(st, 200, f'admin can export after import {st}')
            ok(exported2[:2] == b'PK', 'post-import export zip')
        test('导入后当前管理员会话仍有效，可继续列出文件并导出', admin_survives)

        # 2. 同 userId 角色降级：旧 editor 会话必须失效，新登录为 viewer 且写入 403
        def demote_flow():
            def inject_demoted_user(db):
                db.setdefault('users', {})[demote_id] = demote_rec
            variant = rebuild_db_zip(exported, inject_demoted_user)
            st, j, _ = import_zip(srvDemote, c_demote_admin, variant)
            eq(st, 200, f'import demote {st} {j}')
            eq(j.get('revokedSessions'), 1, f'demoted old session revoked {j}')
            st, j2, _ = japi(srvDemote, 'GET', '/files', cookie=c_demote_old)
            eq(st, 401, f'old editor session must be revoked {st} {j2}')
            c_new, lj = login(srvDemote, {'email': demote_email, 'password': demote_pass})
            user = lj.get('user') if isinstance(lj.get('user'), dict) else {}
            eq((user.get('role') or lj.get('role')), 'viewer', f'relogin role is viewer {lj}')
            st, j3, _ = japi(srvDemote, 'GET', '/files', cookie=c_new)
            eq(st, 200, f'viewer can read files {st} {j3}')
            st, j4, _ = japi(srvDemote, 'POST', '/files', {'id': 'f' + uuid.uuid4().hex[:12], 'name': 'x.txt', 'kind': 'code', 'size': 0, 'parent': 'root', 'mime': 'text/plain'}, cookie=c_new)
            eq(st, 403, f'viewer write forbidden {st} {j4}')
            eq(j4.get('code'), 'ROLE_READ_ONLY', f'viewer code {j4}')
        test('导入把成员角色从 editor 降为 viewer 后旧会话 401，重新登录为 viewer 且写入 403', demote_flow)

        def bad_credentials():
            # 原 dst 成员账户已被替换，旧邮箱密码不能登录
            st, j, _ = japi(srvDst, 'POST', '/auth/login', {'email': dst_c_email, 'password': dst_c_pass})
            eq(st, 401, f'removed account old credentials rejected {st} {j}')
            # 备份成员错误密码不能登录（密码校验仍生效）
            st, j, _ = japi(srvDst, 'POST', '/auth/login', {'email': mem_a_email, 'password': 'wrong-password-12345'})
            eq(st, 401, f'wrong password rejected {st} {j}')
            # 旧成员 cookie 不能列文件/导出
            st, _, _ = http(srvDst, 'GET', '/export', cookie=c_old_member)
            eq(st, 401, f'old orphan session cannot export {st}')
            ok(state.get('import_resp', {}).get('revokedSessions') == 1, 'revokedSessions recorded')
        test('错误密码与已删除账户旧凭据无法登录，旧会话也不能导出', bad_credentials)

    finally:
        for s in (srvSrc, srvDst, srvDemote): s.stop()

    bad = [r for r in results if not r[1]]
    print(f'\n{len(results) - len(bad)}/{len(results)} passed')
    if bad: sys.exit(1)


if __name__ == '__main__':
    main()