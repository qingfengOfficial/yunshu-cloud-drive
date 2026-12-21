#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E109 反向代理可信来源 CSRF 修复（隔离临时数据/随机端口）。
运行：python3 tests/e109-csrf-trusted-origins-check.py
覆盖：
  1. 未配置 trustedOrigins 时，反向代理场景（Host 内部、Origin 公网）Cookie 写请求 403 origin mismatch；
  2. 配置 trustedOrigins 后，公网 Origin/Referer 的 POST/PATCH 写成功，Host 仍为内部地址；
  3. 非可信 Origin、Origin:null + 跨站 Referer、无来源 + cross-site 仍 403；无来源 + same-origin 保持兼容；
  4. 仅 Referer 可信、多来源与裸主机名（env 逗号分隔）均生效，未列入来源仍被拒绝。
"""
import json, os, shutil, socket, subprocess, sys, time, urllib.error, urllib.request, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / '.tasks' / 'e109-csrf-trusted-origins'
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
    def __init__(self, name, trusted=None, env_trusted=None):
        self.name = name
        self.token = 'e109-token-' + uuid.uuid4().hex
        self.trusted = trusted
        self.env_trusted = env_trusted
        self.tmp = ROOT / ('.tmp-e109-' + name + '-' + str(os.getpid()))
        self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'
        self.proc = None; self.port = 0; self.base = ''

    def start(self):
        self.port = free_port(); self.base = f'http://127.0.0.1:{self.port}'
        self.tmp.mkdir(parents=True, exist_ok=True)
        cfg = {'port': self.port, 'host': '127.0.0.1', 'accessMode': 'account', 'dataDir': str(self.data),
               'token': self.token, 'serveStatic': True, 'injectToken': False, 'quotaGB': 0.3,
               'maxFileGB': 0.1, 'zipLimitGB': 0.2, 'downloadCacheGB': 0.5, 'versionMaxCount': 3,
               'trashRetentionDays': 30, 'searchIndexMaxBytes': 512 * 1024, 'activityMaxEntries': 160}
        if self.trusted is not None: cfg['trustedOrigins'] = self.trusted
        self.cfg.write_text(json.dumps(cfg, ensure_ascii=False, indent=2))
        env = dict(os.environ); env.update({'PORT': str(self.port), 'HOST': '127.0.0.1',
            'YUNSHU_CONFIG': str(self.cfg), 'YUNSHU_TOKEN': self.token,
            'YUNSHU_ACCESS_MODE': 'account', 'DATA_DIR': str(self.data), 'YUNSHU_SESSION_HOURS': '2'})
        env.pop('YUNSHU_TRUSTED_ORIGINS', None)
        if self.env_trusted is not None: env['YUNSHU_TRUSTED_ORIGINS'] = self.env_trusted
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


def http(srv, method, path, body=None, cookie=None, headers=None, timeout=30):
    hd = dict(headers or {})
    if cookie:
        hd['Cookie'] = cookie
        hd.setdefault('Origin', srv.base); hd.setdefault('Referer', srv.base + '/'); hd.setdefault('Sec-Fetch-Site', 'same-origin')
    data = None
    if body is not None:
        hd.setdefault('Content-Type', 'application/json'); data = json.dumps(body).encode('utf-8')
    req = urllib.request.Request(srv.base + path, data=data, headers=hd, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers)


def japi(srv, method, path, body=None, cookie=None, headers=None, timeout=30):
    st, data, h = http(srv, method, path, body=body, cookie=cookie, headers=headers, timeout=timeout)
    try: j = json.loads(data.decode('utf-8') or '{}')
    except Exception: j = {'_raw': data[:300].decode('utf-8', 'replace')}
    return st, j, h


def login_admin(srv):
    st, j, h = japi(srv, 'POST', '/auth/login', {'user': 'admin', 'token': srv.token})
    eq(st, 200, f'admin login {st} {j}')
    sc = h.get('Set-Cookie', '').split(';')[0]
    ok(sc, 'admin cookie')
    return sc


def new_file_body(name):
    return {'id': 'f' + uuid.uuid4().hex[:12], 'name': name, 'kind': 'code', 'size': 0, 'parent': 'root', 'mime': 'text/plain'}


def main():
    srvPlain = Server('plain'); srvTrusted = Server('trusted', trusted=['https://public-a.example.test'])
    srvEnv = Server('env', trusted=[], env_trusted='https://public-c.example.test, drive-b.example.test')
    for s in (srvPlain, srvTrusted, srvEnv): s.start()
    try:
        c_plain = login_admin(srvPlain); c_trusted = login_admin(srvTrusted); c_env = login_admin(srvEnv)
        public_a = 'https://public-a.example.test'
        proxy_hdrs = {'Origin': public_a, 'Referer': public_a + '/', 'Sec-Fetch-Site': 'same-origin'}

        def unconfigured_rejects():
            st, j, _ = japi(srvPlain, 'POST', '/files', new_file_body('proxy-old.txt'), cookie=c_plain, headers=proxy_hdrs)
            eq(st, 403, f'unconfigured proxy origin must fail {st} {j}')
            eq(j.get('error'), 'CSRF: origin mismatch', f'error body {j}')
        test('未配置 trustedOrigins：Host 内部 + 公网 Origin 的 Cookie 写请求 403 origin mismatch', unconfigured_rejects)

        state = {}
        def configured_allows():
            st, j, _ = japi(srvTrusted, 'POST', '/files', new_file_body('proxy-new.txt'), cookie=c_trusted, headers=proxy_hdrs)
            eq(st, 201, f'trusted proxy origin should create {st} {j}')
            fid = (j.get('item') or {}).get('id') or j.get('id')
            ok(fid, f'created id {j}')
            state['fid'] = fid
            st, j2, _ = japi(srvTrusted, 'PATCH', f'/files/{fid}', {'name': 'proxy-renamed.txt'}, cookie=c_trusted, headers=proxy_hdrs)
            eq(st, 200, f'trusted proxy origin should rename {st} {j2}')
            st, j3, _ = japi(srvTrusted, 'GET', '/files', cookie=c_trusted)
            eq(st, 200, f'list files {st} {j3}')
            files = j3 if isinstance(j3, list) else j3.get('files', [])
            ok(any(x.get('name') == 'proxy-renamed.txt' for x in files), f'renamed file listed {files}')
            # 请求实际发送的 Host 仍是内部 127.0.0.1:port（由 urllib 生成），证明放行来自 trustedOrigins
            ok(srvTrusted.base.split('//')[1] != 'public-a.example.test', 'request host differs from public origin')
        test('配置 trustedOrigins 后：公网 Origin/Referer 的 POST/PATCH 写成功且 Host 仍为内部地址', configured_allows)

        def untrusted_rejects():
            evil = 'https://evil.example.test'
            st, j, _ = japi(srvTrusted, 'POST', '/files', new_file_body('evil.txt'), cookie=c_trusted,
                            headers={'Origin': evil, 'Referer': evil + '/', 'Sec-Fetch-Site': 'same-origin'})
            eq(st, 403, f'evil origin rejected {st} {j}')
            eq(j.get('error'), 'CSRF: origin mismatch', f'evil error {j}')
            st, j, _ = japi(srvTrusted, 'POST', '/files', new_file_body('null.txt'), cookie=c_trusted,
                            headers={'Origin': 'null', 'Referer': evil + '/', 'Sec-Fetch-Site': 'cross-site'})
            eq(st, 403, f'null origin + evil referer rejected {st} {j}')
            eq(j.get('error'), 'CSRF: origin mismatch', f'null error {j}')
            st, j, _ = japi(srvTrusted, 'POST', '/files', new_file_body('nosrc.txt'), cookie=c_trusted,
                            headers={'Origin': '', 'Referer': '', 'Sec-Fetch-Site': 'cross-site'})
            eq(st, 403, f'missing context cross-site rejected {st} {j}')
            eq(j.get('error'), 'CSRF: missing same-origin context', f'nosrc error {j}')
            # 无来源 + same-origin（旧客户端/非浏览器兼容路径）仍允许
            st, j, _ = japi(srvTrusted, 'POST', '/files', new_file_body('same-site-legacy.txt'), cookie=c_trusted,
                            headers={'Origin': '', 'Referer': '', 'Sec-Fetch-Site': 'same-origin'})
            eq(st, 201, f'no-origin same-origin compatibility {st} {j}')
        test('非可信 Origin、Origin:null + 跨站 Referer、无来源 + cross-site 仍 403；无来源 + same-origin 兼容', untrusted_rejects)

        def env_and_referer():
            st, j, _ = japi(srvEnv, 'POST', '/files', new_file_body('ref-only.txt'), cookie=c_env,
                            headers={'Referer': 'https://public-c.example.test/files', 'Sec-Fetch-Site': 'same-origin'})
            eq(st, 201, f'referer-only trusted origin {st} {j}')
            fid = (j.get('item') or {}).get('id') or j.get('id')
            ok(fid, f'ref-only created id {j}')
            # 第二个来源以裸主机名配置，按 https 解析；Origin 命中后 PATCH 成功
            st, j2, _ = japi(srvEnv, 'PATCH', f'/files/{fid}', {'name': 'ref-only-2.txt'}, cookie=c_env,
                             headers={'Origin': 'https://drive-b.example.test', 'Sec-Fetch-Site': 'same-origin'})
            eq(st, 200, f'bare host trusted origin second entry {st} {j2}')
            # 仅在本服务未列入的来源仍拒绝（public-a 只配置在另一个服务）
            st, j3, _ = japi(srvEnv, 'POST', '/files', new_file_body('other.txt'), cookie=c_env, headers=proxy_hdrs)
            eq(st, 403, f'unlisted origin rejected {st} {j3}')
            eq(j3.get('error'), 'CSRF: origin mismatch', f'unlisted error {j3}')
        test('仅 Referer 可信、env 多来源与裸主机名生效，未列入来源仍 403', env_and_referer)

    finally:
        for s in (srvPlain, srvTrusted, srvEnv): s.stop()

    bad = [r for r in results if not r[1]]
    print(f'\n{len(results) - len(bad)}/{len(results)} passed')
    if bad: sys.exit(1)


if __name__ == '__main__':
    main()