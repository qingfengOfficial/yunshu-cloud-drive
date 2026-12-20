#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E98 安全专项自测（项目自测，不是第三方审计）。

仅使用 Python 标准库 + Node.js，零外部依赖，可在公开 CI 中运行。
覆盖：WebDAV 路径穿越与跨域 Destination、分享/提取码限流、Passkey 来源白名单、
远程下载 SSRF / DNS 重绑定 / 重定向、上传路径穿越。
"""
import base64
import http.client
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOKEN = 'e98-sec-token-' + os.urandom(6).hex()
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


def b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode()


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
        conn.request(method, path, body=data, headers=h)
        res = conn.getresponse()
        buf = res.read()
        conn.close()
        text = buf.decode('utf-8', 'replace')
        parsed = None
        try:
            parsed = json.loads(text)
        except Exception:
            pass
        return res.status, res.getheaders(), buf, parsed, text


class LocalSource:
    """本地测试源站：/secret 用于验证没有发生 SSRF；/redir 302 到云元数据地址。"""
    def __init__(self):
        self.secret_hits = 0
        self.redir_hits = 0
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                path = self.path.split('?')[0]
                if path == '/secret':
                    outer.secret_hits += 1
                    payload = b'SECRET-LOCAL-DATA'
                    self.send_response(200)
                    self.send_header('Content-Type', 'text/plain')
                    self.send_header('Content-Length', str(len(payload)))
                    self.end_headers()
                    self.wfile.write(payload)
                    return
                if path == '/redir':
                    outer.redir_hits += 1
                    self.send_response(302)
                    self.send_header('Location', 'http://169.254.169.254/latest/meta-data/')
                    self.send_header('Content-Length', '0')
                    self.end_headers()
                    return
                if path == '/ok':
                    payload = b'allowed-local-source'
                    self.send_response(200)
                    self.send_header('Content-Type', 'text/plain')
                    self.send_header('Content-Length', str(len(payload)))
                    self.end_headers()
                    self.wfile.write(payload)
                    return
                self.send_response(404)
                self.end_headers()

        self.httpd = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        try:
            self.httpd.shutdown()
            self.httpd.server_close()
        except Exception:
            pass


class Server:
    def __init__(self, extra_cfg=None, preload=None, env_extra=None):
        self.tmp = Path(tempfile.mkdtemp(prefix='e98sec-'))
        self.data = self.tmp / 'data'
        self.data.mkdir(parents=True)
        self.port = free_port()
        self.token = TOKEN
        self.cfg = {
            'port': self.port, 'host': '127.0.0.1', 'token': TOKEN,
            'accessMode': 'account', 'dataDir': str(self.data),
            'injectToken': False, 'serveStatic': False, 'registrationEnabled': False,
            'remoteFetchAllowedHosts': ['127.0.0.1'], 'remoteRetryDelayMs': 30,
            'webauthnRpId': 'drive.example.test',
            'webauthnOrigins': ['https://drive.example.test'],
        }
        if extra_cfg:
            self.cfg.update(extra_cfg)
        self.cfg_file = self.tmp / 'config.json'
        self.cfg_file.write_text(json.dumps(self.cfg, ensure_ascii=False, indent=2), encoding='utf-8')
        self.preload = preload
        self.env_extra = env_extra or {}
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
        if self.preload:
            env['NODE_OPTIONS'] = f'--require {self.preload}'
        env.update(self.env_extra)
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


def make_preload(tmp: Path) -> Path:
    p = tmp / 'rebind-hook.js'
    p.write_text(r"""
'use strict';
const dns = require('dns');
const origLookup = dns.lookup;
const origPromisesLookup = dns.promises.lookup.bind(dns.promises);
dns.promises.lookup = function(hostname, options){
  if (String(hostname).toLowerCase() === 'rebind.test') {
    return Promise.resolve([{ address: '93.184.216.34', family: 4 }]);
  }
  return origPromisesLookup(hostname, options);
};
dns.lookup = function(hostname, options, callback){
  if (typeof options === 'function') { callback = options; options = {}; }
  if (String(hostname).toLowerCase() === 'rebind.test') {
    if (options && options.all) return process.nextTick(callback, null, [{ address: '127.0.0.1', family: 4 }]);
    return process.nextTick(callback, null, '127.0.0.1', 4);
  }
  return origLookup.call(dns, hostname, options, callback);
};
""", encoding='utf-8')
    return p


def poll_job(c: Client, job_id, timeout=10):
    end = time.time() + timeout
    last = None
    while time.time() < end:
        st, _, _, j, _ = c.req('GET', '/remote/' + job_id)
        if st == 200 and j and j.get('job'):
            last = j['job']
            if last.get('status') in ('done', 'failed', 'canceled'):
                return last
        time.sleep(0.15)
    return last


def main():
    src = LocalSource()
    preload_tmp = Path(tempfile.mkdtemp(prefix='e98hook-'))
    preload = make_preload(preload_tmp)
    srv = Server(
        extra_cfg={'webauthnRpId': 'drive.example.test', 'webauthnOrigins': ['https://drive.example.test']},
        preload=str(preload),
    )
    try:
        srv.start()
        c = Client(srv.port)

        # 1. 健康检查
        st, _, _, j, _ = c.req('GET', '/health', auth=False)
        ok(st == 200 and j and j.get('ok') is True, '健康检查公开可读且 ok=true')

        # 2. WebDAV：未认证、路径穿越、跨域 Destination、正常读写移动
        basic = {'Authorization': 'Basic ' + base64.b64encode(('admin:' + TOKEN).encode()).decode()}
        st, _, _, _, _ = c.req('PROPFIND', '/dav/', headers={'Depth': '0'}, auth=False)
        eq(st, 401, 'WebDAV 未认证请求被拒绝')

        st, _, _, _, _ = c.req('MKCOL', '/dav/%2e%2e%5c', headers={'Content-Length': '0'}, auth=False, raw=True)
        # 上面的请求不带 Basic；改带 Basic 重试真正的路径穿越断言
        st, _, _, j, _ = c.req('MKCOL', '/dav/%2e%2e%5c', headers=basic, raw=True, body=b'', auth=False)
        eq(st, 400, 'WebDAV 编码的反斜杠/父目录段被拒绝')
        st, _, _, j, _ = c.req('PUT', '/dav/a%2Fb', headers=basic, raw=True, body=b'x', auth=False)
        eq(st, 400, 'WebDAV 编码斜杠的文件名被拒绝')

        st, _, _, _, _ = c.req('PUT', '/dav/hello.txt', headers=dict(basic, **{'Content-Type': 'text/plain'}), raw=True, body=b'dav-secret', auth=False)
        eq(st, 201, 'WebDAV 正常 PUT 新文件返回 201')
        st, _, buf, _, _ = c.req('GET', '/dav/hello.txt', headers=basic, auth=False)
        eq(st, 200, 'WebDAV 正常 GET 文件返回 200')
        eq(buf, b'dav-secret', 'WebDAV GET 内容与 PUT 一致')
        st, _, buf, _, _ = c.req('PROPFIND', '/dav/', headers=dict(basic, **{'Depth': '1'}), auth=False)
        ok(st == 207 and b'hello.txt' in buf, 'WebDAV PROPFIND 返回 207 且包含刚写入文件')

        st, _, _, _, _ = c.req('MOVE', '/dav/hello.txt', headers=dict(basic, **{'Destination': 'http://evil.example/dav/x.txt'}), auth=False)
        eq(st, 400, 'WebDAV Destination 跨站被拒绝')
        st, _, _, _, _ = c.req('MOVE', '/dav/hello.txt', headers=dict(basic, **{'Destination': '/other/x.txt'}), auth=False)
        eq(st, 400, 'WebDAV Destination 越出 /dav 被拒绝')
        st, _, _, _, _ = c.req('MOVE', '/dav/hello.txt', headers=dict(basic, **{'Destination': f'/dav/moved.txt'}), auth=False)
        ok(st in (200, 201, 204), f'WebDAV 合法同域 MOVE 成功（{st}）')
        st, _, buf, _, _ = c.req('GET', '/dav/moved.txt', headers=basic, auth=False)
        ok(st == 200 and buf == b'dav-secret', 'WebDAV 移动后目标内容正确')
        c.req('DELETE', '/dav/moved.txt', headers=basic, auth=False)

        # 3. Passkey：配置来源白名单后，伪造 X-Forwarded-Host 不得绕过
        spoof_headers = {'Host': 'evil.drive.example.test', 'X-Forwarded-Host': 'evil.drive.example.test', 'X-Forwarded-Proto': 'https'}
        st, _, _, opt, _ = c.req('POST', '/auth/passkey/login/options', body={}, headers=spoof_headers, auth=False)
        eq(st, 200, 'Passkey 登录 options 可获取')
        eq(opt.get('rpId') if opt else None, 'drive.example.test', 'Passkey rpId 固定为配置值')
        challenge = opt.get('challenge') if opt else ''
        ok(bool(challenge), 'Passkey options 返回 challenge')

        def pk_payload(origin, ch):
            cd = json.dumps({'type': 'webauthn.get', 'challenge': ch, 'origin': origin, 'crossOrigin': False}).encode()
            return {
                'id': b64u(b'fake-credential-id'), 'type': 'public-key',
                'response': {
                    'clientDataJSON': b64u(cd),
                    'authenticatorData': b64u(b'\x00' * 37),
                    'signature': b64u(b'x' * 64),
                },
            }

        st, _, _, j, _ = c.req('POST', '/auth/passkey/login/verify', body=pk_payload('https://evil.drive.example.test', challenge), headers=spoof_headers, auth=False)
        ok(st == 400 and j and j.get('code') == 'PASSKEY_BAD_ORIGIN', f'伪造 X-Forwarded-Host 推导的来源被拒绝（{st} {j and j.get("code")}）')
        st, _, _, j, _ = c.req('POST', '/auth/passkey/login/verify', body=pk_payload('https://drive.example.test', challenge), auth=False)
        ok(st == 401 and j and j.get('code') == 'PASSKEY_UNKNOWN', f'白名单内来源可通过来源校验并进入凭据校验（{st} {j and j.get("code")}）')

        # 4. 远程下载：私网地址、DNS 重绑定、重定向到云元数据
        for url, code, label in [
            (f'http://127.0.0.2:{src.port}/secret', 'REMOTE_HOST_BLOCKED', '远程下载拒绝私网 IP'),
            ('http://169.254.169.254/latest/meta-data/', 'REMOTE_HOST_BLOCKED', '远程下载拒绝云元数据地址'),
            ('file:///etc/passwd', 'REMOTE_BAD_URL', '远程下载拒绝 file:// 协议'),
        ]:
            st, _, _, j, _ = c.req('POST', '/remote', body={'url': url})
            ok(st == 400 and j and j.get('code') == code, f'{label}（{st} {j and j.get("code")}）')

        st, _, _, j, _ = c.req('POST', '/remote', body={'url': f'http://rebind.test:{src.port}/secret', 'name': 'rebind.txt'})
        ok(st == 201 and j and j.get('job', {}).get('id'), f'重绑定域名首次解析为公网时允许入队（{st}）')
        job = poll_job(c, j['job']['id']) if st == 201 and j else None
        ok(job and job.get('status') == 'failed' and '受限网络地址' in str(job.get('error')), f'DNS 重绑定在连接阶段被拦截（{job and job.get("status")} {job and job.get("error")}）')
        eq(src.secret_hits, 0, 'DNS 重绑定未触达本地敏感源站')

        st, _, _, j, _ = c.req('POST', '/remote', body={'url': f'http://127.0.0.1:{src.port}/redir', 'name': 'redir.txt'})
        ok(st == 201 and j and j.get('job', {}).get('id'), f'允许主机上的重定向链接先入队（{st}）')
        job = poll_job(c, j['job']['id']) if st == 201 and j else None
        ok(job and job.get('status') == 'failed' and '受限网络地址' in str(job.get('error')), f'重定向到受限地址被拦截（{job and job.get("status")} {job and job.get("error")}）')
        ok(src.redir_hits >= 1, '重定向测试源站已被访问一次以触发重定向校验')

        st, _, _, j, _ = c.req('POST', '/remote', body={'url': f'http://127.0.0.1:{src.port}/ok', 'name': 'ok.txt'})
        ok(st == 201 and j and j.get('job', {}).get('id'), f'白名单主机的正常远程下载可入队（{st}）')
        job = poll_job(c, j['job']['id'], timeout=12) if st == 201 and j else None
        ok(job and job.get('status') == 'done' and job.get('fileId'), f'白名单主机远程下载成功完成（{job and job.get("status")} {job and job.get("error")}）')

        # 5. 上传/文件路径穿越
        bad_cases = [
            ({'id': '../evil', 'name': 'evil.txt', 'kind': 'file', 'size': 1, 'parent': 'root'}, '文件 id 含父目录被拒绝'),
            ({'id': 'e98b1', 'name': '../evil.txt', 'kind': 'file', 'size': 1, 'parent': 'root'}, '文件名含 ../ 被拒绝'),
            ({'id': 'e98b2', 'name': 'a/b.txt', 'kind': 'file', 'size': 1, 'parent': 'root'}, '文件名含斜杠被拒绝'),
            ({'id': 'e98b3', 'name': 'a\\b.txt', 'kind': 'file', 'size': 1, 'parent': 'root'}, '文件名含反斜杠被拒绝'),
        ]
        for body, label in bad_cases:
            st, _, _, _, _ = c.req('POST', '/files', body=body)
            eq(st, 400, label)
        st, _, _, _, _ = c.req('POST', '/files', body={'id': 'e98up1', 'name': 'up.txt', 'kind': 'file', 'size': 5, 'parent': 'root', 'mime': 'text/plain'})
        eq(st, 201, '合法文件记录可创建')
        st, _, _, j, _ = c.req('POST', '/files/e98up1/uploads', body={'size': 5, 'parts': 1, 'mime': 'text/plain'})
        ok(st == 201 and j and j.get('uploadId') == 'e98up1', '合法分片上传会话可创建')
        st, _, _, _, _ = c.req('PUT', '/uploads/..%2F..%2Fevil/parts/0', body=b'x', headers={'Content-Type': 'application/octet-stream'}, raw=True)
        eq(st, 400, '上传 id 含编码路径分隔符被拒绝')
        st, _, _, _, _ = c.req('PUT', '/uploads/e98up1/parts/0', body=b'hello', headers={'Content-Type': 'application/octet-stream'}, raw=True)
        ok(st in (200, 204), f'合法分片上传成功（{st}）')
        st, _, _, _, _ = c.req('POST', '/uploads/e98up1/complete', body={})
        eq(st, 200, '分片合并成功')
        st, _, buf, _, _ = c.req('GET', '/files/e98up1/content')
        ok(st == 200 and buf == b'hello', '上传后下载内容一致')
        blobs = sorted(p.name for p in (srv.data / 'blobs').iterdir())
        ok('e98up1' in blobs and all('/' not in n and '..' not in n for n in blobs), '写盘 blob 文件名均为安全的有效 id')
        ok(not (srv.tmp / 'evil.txt').exists() and not (srv.data / 'evil.txt').exists(), '数据目录外/内均未产生穿越文件')

        # 6. 分享与提取码：错误码拒绝 + 限流先于验码（放在最后，避免同 IP 限流影响其它用例）
        st, _, _, _, _ = c.req('POST', '/files', body={'id': 'e98sh1', 'name': 'share.txt', 'kind': 'file', 'size': 5, 'parent': 'root', 'mime': 'text/plain'})
        eq(st, 201, '创建待分享文件')
        st, _, _, j, _ = c.req('POST', '/shares', body={'ids': ['e98sh1'], 'perm': 'download', 'code': 'pass1234', 'expiryDays': 1})
        slug = (j or {}).get('slug') if isinstance(j, dict) else None
        ok(st == 201 and bool(slug), f'创建带提取码分享（{st} slug={slug}）')
        st, _, _, j, _ = c.req('GET', '/s/' + str(slug), headers={'Accept': 'application/json'}, auth=False)
        eq(st, 401, '无提取码访问分享被拒绝')
        statuses = []
        for i in range(10):
            st, _, _, j, _ = c.req('GET', '/s/' + str(slug) + '?code=wrong' + str(i), headers={'Accept': 'application/json'}, auth=False)
            statuses.append(st)
            if st == 429:
                break
        eq(statuses[0], 401, '错误提取码首先返回 401')
        ok(429 in statuses, f'连续错误提取码触发 429 限流（序列 {statuses}）')
        st, _, _, j, _ = c.req('GET', '/s/' + str(slug) + '?code=pass1234', headers={'Accept': 'application/json'}, auth=False)
        eq(st, 429, '达到失败阈值后即使提取码正确也先被限流（先限速后验码）')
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
        src.close()
        shutil.rmtree(preload_tmp, ignore_errors=True)

    print(f'E98 安全专项自测：{PASSED} 通过，{FAILED} 失败')
    return 1 if FAILED else 0


if __name__ == '__main__':
    sys.exit(main())