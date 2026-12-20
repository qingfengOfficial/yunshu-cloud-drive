#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E100 全面检查增强自测（项目自测，不是第三方审计）。

覆盖：
- `?token=` 只允许只读入口（全局 GET/HEAD/OPTIONS 与 WebDAV 只读方法），写操作必须用 Authorization/Basic/Bearer；
- 前端导入改用 Authorization 头、公共版 pub() 不再依赖局部函数；
- 隔离文件（quarantine）拒绝继续上传、在线编辑、秒传 dedup、complete 与 WebDAV PUT；
- 应用专用密码/API 令牌作用域边界（只读、读写、禁止访问 /tokens 管理）。
"""
import base64
import hashlib
import http.client
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOKEN = 'e100-sec-token-' + os.urandom(6).hex()
PASSED = 0
FAILED = 0


def ok(cond, msg):
    global PASSED, FAILED
    if cond:
        PASSED += 1
        print('  ✓ ' + msg)
    else:
        FAILED += 1
        print('  ✗ ' + msg)


def eq(actual, expected, msg):
    ok(actual == expected, f'{msg}（实际 {actual!r}，期望 {expected!r}）')


def free_port():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
    s.close()
    return port


def header(headers, name):
    for k, v in headers:
        if k.lower() == name.lower():
            return v
    return ''


class Client:
    def __init__(self, port, token=TOKEN):
        self.port = port
        self.token = token

    def req(self, method, path, body=None, headers=None, raw=False, auth=True, timeout=10):
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=timeout)
        h = dict(headers or {})
        if auth and 'Authorization' not in h:
            h['Authorization'] = 'Bearer ' + self.token
        data = body
        if body is not None and not raw:
            data = json.dumps(body).encode('utf-8')
            h.setdefault('Content-Type', 'application/json')
        elif body is not None and raw and 'Content-Type' not in h:
            h['Content-Type'] = 'application/octet-stream'
        conn.request(method, path, body=data, headers=h)
        res = conn.getresponse()
        buf = res.read()
        hdrs = res.getheaders()
        status = res.status
        conn.close()
        text = buf.decode('utf-8', 'replace')
        parsed = None
        try:
            parsed = json.loads(text)
        except Exception:
            pass
        return status, hdrs, buf, parsed, text


class Server:
    def __init__(self, extra_cfg=None):
        self.tmp = Path(tempfile.mkdtemp(prefix='e100sec-'))
        self.data = self.tmp / 'data'
        self.data.mkdir(parents=True)
        self.port = free_port()
        self.token = TOKEN
        self.cfg = {
            'port': self.port, 'host': '127.0.0.1', 'token': TOKEN,
            'accessMode': 'account', 'dataDir': str(self.data),
            'injectToken': False, 'serveStatic': False, 'registrationEnabled': False,
        }
        if extra_cfg:
            self.cfg.update(extra_cfg)
        self.cfg_file = self.tmp / 'config.json'
        self.cfg_file.write_text(json.dumps(self.cfg, ensure_ascii=False, indent=2), encoding='utf-8')
        self.log = open(self.tmp / 'server.log', 'w', encoding='utf-8')
        self.proc = None

    def start(self):
        env = dict(os.environ)
        env.update({
            'PORT': str(self.port), 'HOST': '127.0.0.1',
            'YUNSHU_CONFIG': str(self.cfg_file), 'YUNSHU_TOKEN': TOKEN,
            'DATA_DIR': str(self.data), 'YUNSHU_ACCESS_MODE': 'account',
            'NODE_ENV': 'test-startup',
        })
        self.proc = subprocess.Popen(['node', 'server.js'], cwd=str(ROOT), env=env,
                                     stdout=self.log, stderr=subprocess.STDOUT)
        end = time.time() + 15
        while time.time() < end:
            if self.proc.poll() is not None:
                raise RuntimeError('server exited early: ' + self.log_text()[-1500:])
            try:
                c = Client(self.port)
                st, _, _, j, _ = c.req('GET', '/health', auth=False, timeout=2)
                if st == 200 and j and j.get('ok'):
                    return
            except Exception:
                pass
            time.sleep(0.12)
        raise RuntimeError('server did not become healthy: ' + self.log_text()[-1500:])

    def log_text(self):
        try:
            self.log.flush()
            return (self.tmp / 'server.log').read_text(encoding='utf-8', errors='replace')
        except Exception:
            return ''

    def stop(self):
        try:
            if self.proc and self.proc.poll() is None:
                self.proc.terminate()
                try:
                    self.proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
        except Exception:
            pass
        try:
            self.log.close()
        except Exception:
            pass
        shutil.rmtree(self.tmp, ignore_errors=True)


def basic_auth(user, secret):
    return 'Basic ' + base64.b64encode((user + ':' + secret).encode()).decode()


def upload_small(c, fid, name, content, kind='code', mime='text/plain'):
    st, _, _, _, _ = c.req('POST', '/files', body={
        'id': fid, 'name': name, 'kind': kind, 'size': len(content), 'parent': 'root', 'mime': mime,
    })
    eq(st, 201, f'创建文件记录 {name}')
    st, _, _, j, _ = c.req('POST', f'/files/{fid}/uploads', body={
        'size': len(content), 'parts': 1, 'mime': mime, 'fingerprint': hashlib.sha256(content).hexdigest(),
    })
    ok(st == 201 and j and j.get('uploadId') == fid, f'创建上传会话 {name}')
    st, _, _, _, _ = c.req('PUT', f'/uploads/{fid}/parts/0', body=content, raw=True)
    ok(st in (200, 204), f'上传分片 {name}（{st}）')
    st, _, _, _, _ = c.req('POST', f'/uploads/{fid}/complete', body={})
    eq(st, 200, f'合并分片 {name}')


def main():
    srv = Server()
    srv.start()
    c = Client(srv.port, TOKEN)
    try:
        # 准备一个可读取/编辑的文本文件
        upload_small(c, 'e100edit', 'e100-edit.txt', b'hello')

        # 1. 查询串令牌只允许只读方法
        st, _, _, j, _ = c.req('GET', '/files?token=' + TOKEN, auth=False)
        eq(st, 200, 'GET /files?token= 仍可只读访问')
        st, _, _, j, _ = c.req('POST', '/files?token=' + TOKEN, body={
            'id': 'qpost1', 'name': 'qpost1.txt', 'kind': 'code', 'size': 0, 'parent': 'root', 'mime': 'text/plain',
        }, auth=False)
        eq(st, 401, 'POST /files?token= 写操作被拒绝')
        st, _, _, j, _ = c.req('PUT', '/files/e100edit/content?token=' + TOKEN, body=b'changed', raw=True, auth=False)
        eq(st, 401, 'PUT /files/:id/content?token= 写操作被拒绝')
        st, _, _, j, _ = c.req('POST', '/import?token=' + TOKEN, body=b'not-a-zip', raw=True, auth=False,
                               headers={'Content-Type': 'application/zip'})
        eq(st, 401, 'POST /import?token= 写操作被拒绝')
        st, _, _, j, _ = c.req('POST', '/import', body=b'not-a-zip', raw=True, auth=True,
                               headers={'Content-Type': 'application/zip'})
        eq(st, 400, 'POST /import 使用 Authorization 头进入业务校验（400 而非 401）')
        st, _, buf, j, _ = c.req('GET', '/files/e100edit/content?token=' + TOKEN, auth=False)
        ok(st == 200 and buf == b'hello', '查询串令牌禁止写操作后原文件内容未被改动')

        # WebDAV：只读方法允许 query token，写方法必须用请求头认证
        st, hd, _, _, _ = c.req('PROPFIND', '/dav/?token=' + TOKEN, auth=False, headers={'Depth': '0'})
        eq(st, 207, 'WebDAV PROPFIND?token= 只读允许')
        st, _, _, _, _ = c.req('PUT', '/dav/qput.txt?token=' + TOKEN, body=b'bad', raw=True, auth=False)
        eq(st, 401, 'WebDAV PUT?token= 写操作被拒绝')
        st, _, _, _, _ = c.req('PUT', '/dav/qput2.txt', body=b'ok', raw=True, auth=False,
                               headers={'Authorization': basic_auth('admin', TOKEN), 'Content-Type': 'text/plain'})
        eq(st, 201, 'WebDAV PUT 使用 Basic 头成功')
        st, _, buf, _, _ = c.req('GET', '/dav/qput2.txt?token=' + TOKEN, auth=False)
        ok(st == 200 and buf == b'ok', 'WebDAV GET?token= 只读允许且内容正确')

        # 2. 隔离文件写入保护
        upload_small(c, 'e100q', 'e100-q.txt', b'hello')
        (srv.data / 'blobs' / 'e100q').write_bytes(b'abc')
        st, _, _, j, _ = c.req('POST', '/diagnostics/quarantine', body={'ids': ['e100q']})
        ok(st == 200 and bool((j or {}).get('quarantined')), '诊断接口隔离损坏文件')

        st, _, _, j, _ = c.req('POST', '/files/e100q/uploads', body={
            'size': 5, 'parts': 1, 'mime': 'text/plain', 'fingerprint': hashlib.sha256(b'hello').hexdigest(),
        })
        eq(st, 409, '隔离文件拒绝新建上传会话')
        eq((j or {}).get('code'), 'FILE_QUARANTINED', '上传会话隔离错误码 FILE_QUARANTINED')

        st, _, _, j, _ = c.req('PUT', '/files/e100q/content', body=b'new-content', raw=True,
                               headers={'Content-Type': 'text/plain'})
        eq(st, 409, '隔离文件拒绝在线编辑 PUT content')
        eq((j or {}).get('code'), 'FILE_QUARANTINED', 'PUT content 隔离错误码 FILE_QUARANTINED')

        sha = hashlib.sha256(b'hello').hexdigest()
        st, _, _, j, _ = c.req('POST', '/uploads/check', body={'sha256': sha, 'size': 5, 'targetId': 'e100q'})
        eq(st, 409, '隔离文件拒绝秒传 dedup 覆盖')
        eq((j or {}).get('code'), 'FILE_QUARANTINED', 'dedup 隔离错误码 FILE_QUARANTINED')

        st, _, _, j, _ = c.req('POST', '/uploads/e100q/complete', body={})
        eq(st, 409, '隔离文件拒绝 complete 合并')
        eq((j or {}).get('code'), 'FILE_QUARANTINED', 'complete 隔离错误码 FILE_QUARANTINED')

        st, _, _, j, _ = c.req('PUT', '/dav/e100-q.txt', body=b'overwrite', raw=True, auth=False,
                               headers={'Authorization': basic_auth('admin', TOKEN), 'Content-Type': 'text/plain'})
        eq(st, 409, '隔离文件拒绝 WebDAV PUT 覆盖')
        eq((j or {}).get('code'), 'FILE_QUARANTINED', 'WebDAV PUT 隔离错误码 FILE_QUARANTINED')

        st, _, _, j, _ = c.req('GET', '/files/e100q/content')
        eq(st, 409, '多次写入尝试后隔离文件仍拒绝输出')
        eq((j or {}).get('code'), 'FILE_QUARANTINED', '隔离状态仍保持')

        # 3. 应用专用密码 / API 令牌作用域边界（记录现有边界，防回归）
        st, _, _, j, _ = c.req('POST', '/tokens', body={'name': 'e100-read', 'scopes': ['read'], 'expiresDays': 7})
        ok(st == 201 and str((j or {}).get('token', '')).startswith('ys_'), '创建只读 API 令牌')
        rtok = str((j or {}).get('token', ''))
        rc = Client(srv.port, rtok)
        st, _, _, j, _ = rc.req('GET', '/files')
        eq(st, 200, '只读令牌可 GET /files')
        st, _, _, j, _ = rc.req('POST', '/files', body={
            'id': 'rtok1', 'name': 'rtok1.txt', 'kind': 'code', 'size': 0, 'parent': 'root', 'mime': 'text/plain',
        })
        eq(st, 403, '只读令牌不能 POST /files')
        eq((j or {}).get('code'), 'TOKEN_SCOPE_READ_ONLY', '只读令牌写拒绝码 TOKEN_SCOPE_READ_ONLY')
        st, _, _, j, _ = rc.req('GET', '/tokens')
        eq(st, 403, 'API 令牌不能访问 /tokens 管理')
        eq((j or {}).get('code'), 'TOKEN_SCOPE_FORBIDDEN', '令牌管理拒绝码 TOKEN_SCOPE_FORBIDDEN')
        st, _, _, j, _ = rc.req('GET', '/files?token=' + rtok, auth=False)
        eq(st, 200, '只读令牌查询串可用于 GET')
        st, _, _, j, _ = rc.req('POST', '/files?token=' + rtok, body={
            'id': 'rtok2', 'name': 'rtok2.txt', 'kind': 'code', 'size': 0, 'parent': 'root', 'mime': 'text/plain',
        }, auth=False)
        eq(st, 401, '只读令牌查询串不能用于 POST')

        st, _, _, j, _ = c.req('POST', '/tokens', body={'name': 'e100-write', 'scopes': ['read', 'write'], 'expiresDays': 7})
        wtok = str((j or {}).get('token', ''))
        wc = Client(srv.port, wtok)
        st, _, _, j, _ = wc.req('POST', '/files', body={
            'id': 'wtok1', 'name': 'wtok1.txt', 'kind': 'code', 'size': 0, 'parent': 'root', 'mime': 'text/plain',
        })
        eq(st, 201, '读写令牌可 POST /files')
        st, _, _, j, _ = wc.req('GET', '/tokens')
        eq(st, 403, '读写令牌仍不能访问 /tokens 管理')

        # 4. 前端静态约束（无需浏览器的部分；真实浏览器由 E52 验收）
        html = (ROOT / 'index.html').read_text(encoding='utf-8')
        ok("typeof publicMode === 'function' && publicMode()" not in html, '前端 pub() 不再依赖未暴露的局部 publicMode 函数')
        ok("'/import' + (E10.token ? '?token='" not in html, '前端导入不再把令牌拼进 URL')
        i = html.find("E10.base + '/import'")
        ok(i >= 0 and 'Authorization' in html[i:i + 500], '前端导入使用 Authorization 请求头')
    except Exception as e:
        global FAILED
        FAILED += 1
        print('  ✗ 测试异常：' + repr(e))
        try:
            print('--- server log ---\n' + srv.log_text()[-3000:])
        except Exception:
            pass
    finally:
        srv.stop()

    print(f'E100 安全与公共版自测：{PASSED} 通过，{FAILED} 失败')
    return 1 if FAILED else 0


if __name__ == '__main__':
    sys.exit(main())