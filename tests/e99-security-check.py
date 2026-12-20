#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E99 安全增强自测（项目自测，不是第三方审计）。

仅使用 Python 标准库 + Node.js，零外部依赖，可在公开 CI 中运行。
覆盖：
- API 响应默认 Cache-Control: no-store；
- TOTP 登录验证码防重放（同一步长重放被拒，下一时间步仍可登录）；
- 敏感操作密码校验限速（邮箱换绑、禁用 TOTP、保险箱改主密码）；
- 文件元数据同步不可篡改隔离状态 / 配额大小 / 服务端只读字段；
- WebDAV 新建文件 ID 使用密码学随机数。
"""
import base64
import hashlib
import hmac
import http.client
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOKEN = 'e99-sec-token-' + os.urandom(6).hex()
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

    def req(self, method, path, body=None, headers=None, raw=False, auth=True, timeout=10, cookie=None):
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=timeout)
        h = dict(headers or {})
        if auth and 'Authorization' not in h and not cookie:
            h['Authorization'] = 'Bearer ' + self.token
        if cookie:
            h['Cookie'] = cookie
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
        self.tmp = Path(tempfile.mkdtemp(prefix='e99sec-'))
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


def b32decode(secret):
    alpha = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567'
    bits = ''
    for ch in secret.strip().upper().rstrip('='):
        v = alpha.find(ch)
        if v >= 0:
            bits += format(v, '05b')
    return bytes(int(bits[i:i + 8], 2) for i in range(0, len(bits) - 7, 8))


def totp_at(secret, step):
    key = b32decode(secret)
    msg = struct.pack('>Q', step)
    h = hmac.new(key, msg, hashlib.sha1).digest()
    off = h[-1] & 0x0f
    code = ((h[off] & 0x7f) << 24 | h[off + 1] << 16 | h[off + 2] << 8 | h[off + 3]) % 1000000
    return f'{code:06d}'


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
    c = Client(srv.port, srv.token)
    try:
        # 1. API 响应默认禁缓存
        st, hd, _, j, _ = c.req('GET', '/health', auth=False)
        eq(st, 200, '健康检查可访问')
        ok('no-store' in header(hd, 'Cache-Control').lower(), f'健康检查响应默认 no-store（{header(hd, "Cache-Control")!r}）')
        st, hd, _, j, _ = c.req('GET', '/auth/session', auth=False)
        eq(st, 200, '会话状态可匿名读取')
        ok('no-store' in header(hd, 'Cache-Control').lower(), f'/auth/session 响应 no-store（{header(hd, "Cache-Control")!r}）')
        st, hd, _, j, _ = c.req('GET', '/files')
        eq(st, 200, '管理员读取文件列表')
        ok('no-store' in header(hd, 'Cache-Control').lower(), f'已认证 API 响应 no-store（{header(hd, "Cache-Control")!r}）')

        # 2. TOTP 防重放
        st, _, _, j, _ = c.req('POST', '/security/totp/setup', body={})
        secret = (j or {}).get('secret', '') if isinstance(j, dict) else ''
        ok(st == 200 and len(secret) == 32, f'TOTP 初始化返回密钥（{st}）')
        step = int(time.time() // 30)
        code0 = totp_at(secret, step)
        st, _, _, j, _ = c.req('POST', '/security/totp/enable', body={'code': code0})
        ok(st == 200 and len((j or {}).get('recoveryCodes', [])) == 8, f'TOTP 启用成功并返回恢复码（{st}）')
        st, hd, _, j, _ = c.req('POST', '/auth/login', body={'token': TOKEN, 'totp': code0}, auth=False)
        eq(st, 200, '启用后用当前验证码首次登录成功（启用本身不消耗登录步长）')
        st, hd, _, j, _ = c.req('POST', '/auth/login', body={'token': TOKEN, 'totp': code0}, auth=False)
        eq(st, 401, '同一 TOTP 验证码立即重放被拒绝')
        eq((j or {}).get('code'), 'TOTP_REPLAY', '重放返回 TOTP_REPLAY')
        code1 = totp_at(secret, step + 1)
        st, hd, _, j, _ = c.req('POST', '/auth/login', body={'token': TOKEN, 'totp': code1}, auth=False)
        eq(st, 200, '下一时间步验证码仍可正常登录')
        try:
            dbfile = json.loads((srv.data / 'db.json').read_text(encoding='utf-8'))
            rec = (dbfile.get('totp') or {}).get('admin') or {}
            ok(int(rec.get('lastUsedStep') or 0) >= step + 1, f'TOTP 已使用时间步已持久化（{rec.get("lastUsedStep")!r}）')
        except Exception as e:
            ok(False, f'读取 TOTP 持久化状态失败：{e!r}')

        # 3. 敏感操作密码校验限速：禁用 TOTP（8 次失败后第 9 次 429）
        statuses = []
        for i in range(9):
            st, _, _, j, _ = c.req('POST', '/security/totp/disable', body={
                'password': 'wrong-password-' + str(i), 'code': code1,
            })
            statuses.append(st)
        eq(statuses[:8], [403] * 8, '禁用 TOTP 错误密码前 8 次返回 403')
        eq(statuses[8], 429, '禁用 TOTP 密码连续错误触发 429 限速')

        # 4. 敏感操作密码校验限速：成员邮箱换绑 send-code
        st, _, _, j, _ = c.req('POST', '/admin/users', body={
            'email': 'eve@example.com', 'password': 'eve-password-12345', 'role': 'editor', 'quotaGB': 0.5,
        })
        eq(st, 201, '创建成员账号 eve')
        st, hd, _, j, _ = c.req('POST', '/auth/login', body={'email': 'eve@example.com', 'password': 'eve-password-12345'}, auth=False)
        eq(st, 200, '成员 eve 登录成功')
        cookie = header(hd, 'Set-Cookie').split(';')[0]
        origin = f'http://127.0.0.1:{srv.port}'
        statuses = []
        for i in range(9):
            st, _, _, j, _ = c.req('POST', '/auth/email/change/send-code', body={
                'currentPassword': 'wrong-current-' + str(i), 'stage': 'old',
            }, headers={'Origin': origin}, auth=False, cookie=cookie)
            statuses.append(st)
        eq(statuses[:8], [401] * 8, '邮箱换绑错误密码前 8 次返回 401')
        eq(statuses[8], 429, '邮箱换绑密码连续错误触发 429 限速')

        # 5. 保险箱改主密码复用尝试限流（6 次失败后第 7 次 429）
        st, _, _, j, _ = c.req('POST', '/vault/setup', body={'passphrase': 'E99-Vault-Pass-1'})
        eq(st, 200, '保险箱初始化成功')
        statuses = []
        for i in range(7):
            st, _, _, j, _ = c.req('POST', '/vault/passphrase', body={
                'oldPassphrase': 'wrong-old-' + str(i), 'newPassphrase': 'E99-Vault-Pass-2',
            })
            statuses.append(st)
        eq(statuses[:6], [401] * 6, '保险箱改主密码错误旧密码前 6 次返回 401')
        eq(statuses[6], 429, '保险箱改主密码连续错误触发 429 限速')
        st, _, _, j, _ = c.req('POST', '/vault/passphrase', body={
            'oldPassphrase': 'E99-Vault-Pass-1', 'newPassphrase': 'E99-Vault-Pass-2',
        })
        eq(st, 429, '达到阈值后即使旧主密码正确也先被限流')

        # 6. 文件元数据防篡改：size 冻结、隔离状态不可清除、只读字段不可注入
        upload_small(c, 'e99up1', 'e99-upload.txt', b'hello')
        st, _, _, j, _ = c.req('PATCH', '/files/e99up1', body={'name': 'e99-renamed.txt', 'size': 0})
        eq(st, 200, '带 size=0 的元数据同步仍返回 200')
        item = (j or {}).get('item') if isinstance(j, dict) and 'item' in j else j
        eq((item or {}).get('size'), 5, '已有内容文件的 size 不被客户端缩小')
        st, _, buf, _, _ = c.req('GET', '/files/e99up1/content')
        ok(st == 200 and buf == b'hello', '文件内容仍为原始 5 字节')

        # 构造一个大小不一致的损坏文件并用管理员诊断接口隔离
        upload_small(c, 'e99bad', 'e99-bad.txt', b'hello')
        (srv.data / 'blobs' / 'e99bad').write_bytes(b'abc')
        st, _, _, j, _ = c.req('POST', '/diagnostics/quarantine', body={'ids': ['e99bad']})
        ok(st == 200 and bool((j or {}).get('quarantined')), f'诊断接口成功隔离损坏文件（{st} {j}）')
        st, _, _, j, _ = c.req('PATCH', '/files/e99bad', body={
            'quarantine': None, 'hasContent': True, 'size': 99, 'name': 'e99-bad-renamed.txt',
        })
        eq(st, 200, '隔离文件可同步改名但忽略只读字段')
        item = (j or {}).get('item') if isinstance(j, dict) and 'item' in j else j
        ok(bool((item or {}).get('quarantine')), 'PATCH 不能清除 quarantine 隔离标记')
        eq((item or {}).get('size'), 5, 'PATCH 不能修改隔离文件 size')
        st, _, _, j, _ = c.req('GET', '/files/e99bad/content')
        eq(st, 409, '隔离文件仍拒绝输出内容')
        eq((j or {}).get('code'), 'FILE_QUARANTINED', '隔离错误码保持 FILE_QUARANTINED')

        st, _, _, j, _ = c.req('POST', '/files', body={
            'id': 'e99bad', 'name': 'e99-bad-v2.txt', 'kind': 'code', 'size': 0, 'parent': 'root',
            'quarantine': None, 'hasContent': True, 'versions': [{'id': 'evil12345', 'size': 999}],
        })
        eq(st, 200, '旧式 POST /files 更新仍返回 200')
        ok(bool((j or {}).get('quarantine')), 'POST /files 不能清除 quarantine 隔离标记')
        eq((j or {}).get('size'), 5, 'POST /files 不能把已有内容文件 size 改为 0')
        st, _, _, j, _ = c.req('GET', '/files/e99bad/content')
        eq(st, 409, 'POST 篡改尝试后隔离文件仍拒绝输出')
        try:
            dbfile = json.loads((srv.data / 'db.json').read_text(encoding='utf-8'))
            rec = (dbfile.get('items') or {}).get('e99bad') or {}
            ok(not rec.get('versions'), 'POST /files 不能注入 versions 服务端字段')
        except Exception as e:
            ok(False, f'读取 DB 校验 versions 失败：{e!r}')

        # 7. WebDAV 新建文件 ID 使用密码学随机数（长度明显大于旧的 14 位可预测格式）
        st, hd, _, _, _ = c.req('PUT', '/dav/e99-dav.txt', body=b'dav-e99', raw=True, auth=False, headers={
            'Authorization': 'Basic ' + base64.b64encode(('admin:' + TOKEN).encode()).decode(),
            'Content-Type': 'text/plain',
        })
        ok(st in (200, 201, 204), f'WebDAV 管理员 PUT 成功（{st}）')
        st, _, _, j, _ = c.req('GET', '/files')
        dav_item = next((it for it in (j or []) if isinstance(it, dict) and it.get('name') == 'e99-dav.txt'), None)
        ok(bool(dav_item), 'WebDAV 上传文件出现在文件列表')
        did = str((dav_item or {}).get('id') or '')
        ok(did.startswith('w') and len(did) >= 18, f'WebDAV 新建 ID 长度 ≥18（旧格式 14 位），实际 {did!r}')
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

    print(f'E99 安全增强自测：{PASSED} 通过，{FAILED} 失败')
    return 1 if FAILED else 0


if __name__ == '__main__':
    sys.exit(main())