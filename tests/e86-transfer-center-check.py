#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import base64, hashlib, json, os, re, shutil, socket, struct, subprocess, sys, threading, time, urllib.error, urllib.request, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHROMIUM = '/usr/local/bin/chromium'
results = []
STATE = {}

def ok(c, m=''):
    if not c: raise AssertionError(m or 'assertion failed')
def eq(a, b, m=''):
    if a != b: raise AssertionError(f'{m}: got {a!r}, expected {b!r}')
def test(n, fn):
    try:
        fn(); results.append((n, True, '')); print('✓ ' + n)
    except Exception as e:
        results.append((n, False, str(e))); print('✗ ' + n + ' :: ' + str(e)); import traceback; traceback.print_exc(limit=8)

def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p

class Server:
    def __init__(self, prefix='e79', extra_cfg=None, token=None):
        self.token = token or (prefix + '-token-' + uuid.uuid4().hex)
        self.tmp = ROOT / ('.tmp-' + prefix + '-' + str(os.getpid())); self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'; self.proc = None; self.extra_cfg = dict(extra_cfg or {})
    def start(self):
        self.port = free_port(); self.base = f'http://127.0.0.1:{self.port}'; self.local = f'http://localhost:{self.port}'; self.tmp.mkdir(parents=True, exist_ok=True)
        cfg = {'port':self.port,'host':'127.0.0.1','accessMode':'account','dataDir':str(self.data),'token':self.token,'serveStatic':True,'injectToken':False,
               'quotaGB':0.05,'maxFileGB':0.02,'zipLimitGB':0.2,'downloadCacheGB':0.5,'versionMaxCount':6,'trashRetentionDays':30,
               'searchIndexMaxBytes':512*1024,'activityMaxEntries':160}
        cfg.update(self.extra_cfg)
        self.cfg.write_text(json.dumps(cfg, ensure_ascii=False, indent=2)); env = dict(os.environ)
        env.update({'PORT':str(self.port),'HOST':'127.0.0.1','YUNSHU_CONFIG':str(self.cfg),'YUNSHU_TOKEN':self.token,'YUNSHU_ACCESS_MODE':'account','DATA_DIR':str(self.data),'YUNSHU_SESSION_HOURS':'2'})
        self.proc = subprocess.Popen(['node', 'server.js'], cwd=str(ROOT), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(150):
            try:
                with urllib.request.urlopen(self.base + '/health', timeout=1) as r:
                    if r.status == 200: return
            except Exception: time.sleep(0.1)
        raise RuntimeError('server not healthy')
    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try: self.proc.wait(timeout=4)
            except subprocess.TimeoutExpired: self.proc.kill(); self.proc.wait(timeout=2)
        shutil.rmtree(self.tmp, ignore_errors=True)

def http(srv, method, path, body=None, raw=None, headers=None, tok=None, cookie=None, basic=None, origin='auto', base=None):
    h = dict(headers or {})
    if tok: h['Authorization'] = 'Bearer ' + tok
    if basic:
        h['Authorization'] = 'Basic ' + base64.b64encode((str(basic[0]) + ':' + str(basic[1])).encode('utf-8')).decode('ascii')
    if cookie:
        h['Cookie'] = cookie
        if origin == 'auto': h['Origin'] = (base or srv.base)
        elif origin: h['Origin'] = origin
    data = None
    if body is not None:
        data = json.dumps(body).encode('utf-8'); h.setdefault('Content-Type', 'application/json')
    elif raw is not None:
        data = raw if isinstance(raw, bytes) else raw.encode('utf-8')
    req = urllib.request.Request((base or srv.base) + path, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp: return resp.status, resp.read(), dict(resp.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers)

def japi(srv, method, path, body=None, raw=None, headers=None, tok=None, cookie=None, basic=None, origin='auto', base=None):
    st, data, h = http(srv, method, path, body=body, raw=raw, headers=headers, tok=tok, cookie=cookie, basic=basic, origin=origin, base=base)
    try: j = json.loads(data.decode('utf-8') or '{}')
    except Exception: j = {'_raw': data[:300].decode('utf-8', 'replace')}
    return st, j, h

def login_cookie(srv, body, base=None):
    st, j, h = japi(srv, 'POST', '/auth/login', body, base=base)
    eq(st, 200, f'login {st} {j}')
    return h.get('Set-Cookie', '').split(';')[0]

def create_member(srv, admin_cookie, email, role='editor', pw='member-pass-12345', quota=0.1):
    st, j, _ = japi(srv, 'POST', '/admin/users', {'email':email,'password':pw,'role':role,'quotaGB':quota}, cookie=admin_cookie)
    ok(st in (200, 201), f'create member {email}: {st} {j}')
    return login_cookie(srv, {'email':email,'password':pw})

def add_cookie(ctx, base, cookie):
    n, v = cookie.split('=', 1); ctx.add_cookies([{'name': n, 'value': v, 'url': base}])

def create_file(srv, name, kind='text', parent='root', cookie=None, tok=None, mime='text/plain'):
    fid = 'f' + uuid.uuid4().hex[:14]
    st, j, _ = japi(srv, 'POST', '/files', {'id':fid,'name':name,'kind':kind,'size':0,'parent':parent,'mime':mime}, cookie=cookie, tok=tok)
    ok(st in (200, 201), f'create file {name}: {st} {j}')
    return fid

def upload_bytes(srv, name, content, cookie=None, tok=None, mime='text/plain', parent='root', kind='text'):
    buf = content if isinstance(content, bytes) else content.encode('utf-8'); fid = create_file(srv, name, kind=kind, parent=parent, cookie=cookie, tok=tok, mime=mime)
    st, j, _ = japi(srv, 'POST', f'/files/{fid}/uploads', {'size':len(buf),'parts':1,'partSize':512*1024,'mime':mime,'fingerprint':hashlib.sha256(buf).hexdigest()}, cookie=cookie, tok=tok)
    ok(st in (200, 201), f'init upload {st} {j}')
    st, _, _ = http(srv, 'PUT', f'/uploads/{fid}/parts/0', raw=buf, headers={'Content-Type':'application/octet-stream'}, cookie=cookie, tok=tok); eq(st, 204, f'part {st}')
    st, j, _ = japi(srv, 'POST', f'/uploads/{fid}/complete', {}, cookie=cookie, tok=tok); ok(st == 200, f'complete {st} {j}')
    return fid

def attach_errors(ctx, errors, external, label, base):
    def on_page(page):
        page.on('pageerror', lambda e: errors.append(f'{label}:pageerror:{e}'))
        page.on('console', lambda m: errors.append(f'{label}:console:{m.text}') if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        page.on('request', lambda r: external.append(f'{label}:{r.url}') if not (r.url.startswith(base) or r.url.startswith('data:') or r.url.startswith('blob:') or r.url.startswith('chrome-extension:') or r.url.startswith('chrome:')) else None)
    ctx.on('page', on_page)

def finish(results):
    bad = [r for r in results if not r[1]]
    print(f'\n{len(results) - len(bad)}/{len(results)} passed')
    if bad: sys.exit(1)
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from urllib.parse import urlparse, parse_qs
import urllib.parse as uparse

SHOTS = ROOT / '.tasks' / 'e86-transfer-center'
SHOTS.mkdir(parents=True, exist_ok=True)
SLOW_DATA = b'E86-SLOW-' + bytes(range(32, 127)) * 4800       # ~456 KB；按 4KB/0.09s 流式返回
SMALL_DATA = b'E86 remote small payload\n' * 64


def parse_range86(h, total):
    m = re.match(r'^bytes=(\d+)-(\d*)$', str(h or '').strip())
    if not m: return None
    a = int(m.group(1)); b = int(m.group(2)) if m.group(2) else total - 1
    b = min(b, total - 1)
    if a > b or a >= total: return 'bad'
    return (a, b)


class SlowHandler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    def log_message(self, *a): pass
    def serve(self, data, slow=False):
        rng = parse_range86(self.headers.get('Range'), len(data))
        if rng == 'bad':
            self.send_response(416); self.send_header('Content-Range', 'bytes */%d' % len(data)); self.send_header('Content-Length', '0'); self.end_headers(); return
        if rng:
            a, b = rng; body = data[a:b + 1]
            self.send_response(206); self.send_header('Content-Range', 'bytes %d-%d/%d' % (a, b, len(data)))
        else:
            body = data; self.send_response(200)
        self.send_header('Content-Type', 'application/octet-stream'); self.send_header('Content-Length', str(len(body)))
        self.send_header('Accept-Ranges', 'bytes'); self.send_header('ETag', '"e86-%d"' % len(data)); self.end_headers()
        try:
            if slow:
                for i in range(0, len(body), 4096):
                    self.wfile.write(body[i:i + 4096]); self.wfile.flush(); time.sleep(0.09)
            else:
                self.wfile.write(body); self.wfile.flush()
        except Exception:
            pass
    def do_GET(self):
        path = urlparse(self.path).path
        if path == '/slow.bin': return self.serve(SLOW_DATA, slow=True)
        if path == '/small.txt': return self.serve(SMALL_DATA, slow=False)
        self.send_response(404); self.send_header('Content-Length', '0'); self.end_headers()
    def do_HEAD(self):
        path = urlparse(self.path).path
        data = SLOW_DATA if path == '/slow.bin' else (SMALL_DATA if path == '/small.txt' else b'')
        if not data:
            self.send_response(404); self.send_header('Content-Length', '0'); self.end_headers(); return
        self.send_response(200); self.send_header('Content-Type', 'application/octet-stream'); self.send_header('Content-Length', str(len(data)))
        self.send_header('Accept-Ranges', 'bytes'); self.send_header('ETag', '"e86-%d"' % len(data)); self.end_headers()


class SlowServer:
    def __init__(self):
        self.httpd = ThreadingHTTPServer(('127.0.0.1', 0), SlowHandler); self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]; self.base = f'http://127.0.0.1:{self.port}'; self.th = None
    def start(self):
        self.th = threading.Thread(target=self.httpd.serve_forever, daemon=True); self.th.start()
    def stop(self):
        try: self.httpd.shutdown(); self.httpd.server_close()
        except Exception: pass


def start_public_server():
    tmp = ROOT / ('.tmp-e86pub-' + str(os.getpid())); data = tmp / 'data'; tmp.mkdir(parents=True, exist_ok=True)
    port = free_port(); base = f'http://127.0.0.1:{port}'; tok = 'e86-pub-token'
    cfg = {'port': port, 'host': '127.0.0.1', 'accessMode': 'public', 'dataDir': str(data), 'token': tok, 'serveStatic': True, 'injectToken': True, 'publicName': '云枢 · 公共投递', 'publicOwner': 'public'}
    (tmp / 'config.json').write_text(json.dumps(cfg, ensure_ascii=False))
    env = dict(os.environ); env.update({'PORT': str(port), 'HOST': '127.0.0.1', 'YUNSHU_CONFIG': str(tmp / 'config.json'), 'YUNSHU_ACCESS_MODE': 'public', 'DATA_DIR': str(data)})
    proc = subprocess.Popen(['node', 'server.js'], cwd=str(ROOT), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(150):
        try:
            with urllib.request.urlopen(base + '/health', timeout=1) as r:
                if r.status == 200: return proc, tmp, SimpleNamespace(base=base, token=tok)
        except Exception: time.sleep(0.1)
    proc.kill(); shutil.rmtree(tmp, ignore_errors=True); raise RuntimeError('public server not healthy')


def wait_download_ready86(srv, cookie, job_id):
    for _ in range(120):
        st, j, _ = japi(srv, 'GET', '/downloads/' + job_id, cookie=cookie)
        if st == 200 and j.get('status') == 'ready': return j
        time.sleep(0.08)
    raise AssertionError('download job not ready: ' + job_id)


def wait_remote_status86(srv, cookie, job_id, statuses, timeout=8):
    for _ in range(int(timeout / 0.1)):
        st, j, _ = japi(srv, 'GET', '/remote', cookie=cookie)
        job = next((x for x in (j.get('jobs') or []) if x.get('id') == job_id), None)
        if job and job.get('status') in statuses: return job
        time.sleep(0.1)
    raise AssertionError(f'remote job {job_id} not in {statuses}')


def main():
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    src = SlowServer(); src.start()
    srv = Server(prefix='e86', extra_cfg={'quotaGB': 0.2, 'maxFileGB': 0.05, 'downloadCacheGB': 0.5, 'remoteFetchAllowedHosts': ['127.0.0.1'], 'remoteRetryDelayMs': 180, 'searchIndexMaxBytes': 512 * 1024, 'activityMaxEntries': 200})
    srv.start()
    errors, external = [], []; browser = None
    try:
        admin = login_cookie(srv, {'user': 'admin', 'token': srv.token})
        editor = create_member(srv, admin, 'e86-editor@example.com', 'editor', 'e86-editor-pass-12345')
        viewer = create_member(srv, admin, 'e86-viewer@example.com', 'viewer', 'e86-viewer-pass-12345')
        ui_c = create_member(srv, admin, 'e86-ui@example.com', 'editor', 'e86-ui-pass-12345')

        seed = {}

        def static_and_policy():
            html_text = (ROOT / 'index.html').read_text(encoding='utf-8')
            ok('id="e86-transfer-style"' in html_text and 'id="e86-transfer-script"' in html_text, 'E86 style/script present')
            ok(html_text.index('id="e86-transfer-style"') < html_text.index('<script id="e84-notif-script">'), 'E86 before E84')
            m = re.search(r'<style id="e86-transfer-style">([\s\S]*?)</style>\s*<script id="e86-transfer-script">([\s\S]*?)</script>', html_text)
            ok(m is not None, 'E86 style+script extractable')
            for blob in m.groups():
                ok('http://' not in blob and 'https://' not in blob and 'src=' not in blob and '@import' not in blob, 'E86 block has no external refs')
            ok('window.__E86.downloadLanes' in html_text and "state.live.set(job.id" in html_text, 'E30 hook present')
            js = r'''
const fs=require('fs'); const s=fs.readFileSync(process.argv[1],'utf8');
const re=/<script\b([^>]*)>([\s\S]*?)<\/script>/gi; let m,c=0,bad=[];
while((m=re.exec(s))){ if(/\bsrc\s*=/.test(m[1])) continue; c++; try{ new Function(m[2]); }catch(e){ bad.push([c,e.message]); } }
console.log(JSON.stringify({c,bad}));
'''
            cp = subprocess.run(['node', '-e', js, str(ROOT / 'index.html')], capture_output=True, text=True, check=True)
            info = json.loads(cp.stdout.strip()); eq(info['bad'], [], f'inline compile bad {info}'); eq(info['c'], 58, f'inline scripts 58 (E130 added e130-mcp-script; E139-E143 added five) {info["c"]}')
            subprocess.run(['node', '--check', 'server.js'], cwd=str(ROOT), check=True, capture_output=True, text=True)

            st, h, _ = japi(srv, 'GET', '/health'); eq(st, 200, 'health')
            feat = h.get('features') or {}
            ok(feat.get('transferCenter') is True and feat.get('transferPolicy') is True and feat.get('transferStats') is True, f'health transfer features {feat}')

            st, j, _ = japi(srv, 'GET', '/transfer/policy'); eq(st, 401, 'policy unauth 401')
            st, j, _ = japi(srv, 'GET', '/transfer/stats'); eq(st, 401, 'stats unauth 401')
            st, j, _ = japi(srv, 'GET', '/transfer/policy', cookie=admin); eq(st, 200, f'admin policy {st} {j}')
            p = j.get('policy') or {}; eq((p.get('lanes'), p.get('limitMBps'), p.get('downloadLanes'), p.get('remoteLanes'), p.get('updatedAt')), (2, 0, 2, 2, None), 'default policy')

            for body, code, label in [
                ({'lanes': 0}, 'TRANSFER_BAD_LANES', 'lanes 0'), ({'lanes': 7}, 'TRANSFER_BAD_LANES', 'lanes 7'), ({'lanes': 2.5}, 'TRANSFER_BAD_LANES', 'lanes 2.5'),
                ({'limitMBps': 3}, 'TRANSFER_BAD_LIMIT', 'limit 3'), ({'limitMBps': -1}, 'TRANSFER_BAD_LIMIT', 'limit -1'),
                ({'downloadLanes': 5}, 'TRANSFER_BAD_DOWNLOAD_LANES', 'dl 5'), ({'remoteLanes': 0}, 'TRANSFER_BAD_REMOTE_LANES', 'rl 0'), ({'remoteLanes': 3}, 'TRANSFER_BAD_REMOTE_LANES', 'rl 3')]:
                st, j, _ = japi(srv, 'PUT', '/transfer/policy', body, cookie=admin)
                eq(st, 400, f'{label} status'); eq(j.get('code'), code, f'{label} code')
            st, j, _ = japi(srv, 'PUT', '/transfer/policy', raw='{bad', headers={'Content-Type': 'application/json'}, cookie=admin); eq(st, 400, 'bad json 400')

            st, j, _ = japi(srv, 'PUT', '/transfer/policy', {'lanes': 4, 'limitMBps': 2, 'downloadLanes': 3, 'remoteLanes': 4}, cookie=admin)
            eq(st, 200, f'admin put policy {st} {j}')
            p = j.get('policy') or {}; eq((p.get('lanes'), p.get('limitMBps'), p.get('downloadLanes'), p.get('remoteLanes')), (4, 2, 3, 4), 'admin policy updated'); ok(p.get('updatedAt'), 'updatedAt set')
            st, j, _ = japi(srv, 'GET', '/transfer/policy', cookie=admin); p2 = j.get('policy') or {}
            eq((p2.get('lanes'), p2.get('limitMBps'), p2.get('downloadLanes'), p2.get('remoteLanes')), (4, 2, 3, 4), 'policy persisted in memory')
            st, j, _ = japi(srv, 'GET', '/transfer/policy', cookie=editor); p3 = j.get('policy') or {}
            eq((p3.get('lanes'), p3.get('limitMBps'), p3.get('downloadLanes'), p3.get('remoteLanes')), (2, 0, 2, 2), 'editor isolated default')
            st, j, _ = japi(srv, 'PUT', '/transfer/policy', {'lanes': 3}, cookie=editor); eq(st, 200, f'editor own policy {st}')
            st, j, _ = japi(srv, 'GET', '/transfer/policy', cookie=admin); p4 = j.get('policy') or {}; eq(p4.get('lanes'), 4, 'editor did not affect admin')
            st, j, _ = japi(srv, 'PUT', '/transfer/policy', {'lanes': 3}, cookie=viewer); eq(st, 403, f'viewer put policy {st} {j}'); eq(j.get('code'), 'ROLE_READ_ONLY', 'viewer read-only code')
            # 审计记录
            st, au, _ = japi(srv, 'GET', '/admin/audit/query?q=TRANSFER_POLICY&limit=20', cookie=admin); eq(st, 200, f'audit {st}')
            ok(any((e.get('method') or '') == 'TRANSFER_POLICY' for e in (au.get('entries') or [])), f'audit has TRANSFER_POLICY {au.get("entries", [])[:2]}')
        test('E86-A 静态检查、特性开关、账户级策略 API、校验与权限隔离', static_and_policy)

        def events_stats_and_remote_default():
            seed_events = [
                {'type': 'upload', 'name': 'E86-大文件.bin', 'bytes': 2 * 1048576, 'durationMs': 1000, 'status': 'done'},
                {'type': 'download', 'name': 'E86-报告.zip', 'bytes': 512 * 1024, 'durationMs': 800, 'status': 'failed'},
                {'type': 'remote', 'name': 'E86-远程归档.bin', 'bytes': 4 * 1048576, 'durationMs': 2000, 'status': 'done'},
            ]
            for ev in seed_events:
                st, j, _ = japi(srv, 'POST', '/transfer/events', ev, cookie=admin); eq(st, 201, f'post event {ev["name"]}: {st} {j}'); ok(j.get('event', {}).get('id'), 'event id')
            for ev, code, label in [
                ({'type': 'x', 'name': 'a', 'status': 'done'}, 'TRANSFER_BAD_TYPE', 'bad type'),
                ({'type': 'upload', 'name': 'a', 'status': 'ok'}, 'TRANSFER_BAD_STATUS', 'bad status'),
                ({'type': 'upload', 'name': '   ', 'status': 'done'}, 'TRANSFER_BAD_NAME', 'empty name')]:
                st, j, _ = japi(srv, 'POST', '/transfer/events', ev, cookie=admin); eq(st, 400, f'{label} 400'); eq(j.get('code'), code, f'{label} code')
            st, j, _ = japi(srv, 'POST', '/transfer/events', {'type': 'upload', 'name': 'x', 'status': 'done'}); eq(st, 401, 'events unauth 401')

            # 只读成员可记录下载事件，但事件与统计按账户隔离
            st, j, _ = japi(srv, 'POST', '/transfer/events', {'type': 'download', 'name': 'E86-只读下载.txt', 'bytes': 1048576, 'durationMs': 500, 'status': 'done'}, cookie=viewer)
            eq(st, 201, f'viewer can record event {st} {j}')
            st, j, _ = japi(srv, 'POST', '/transfer/events', {'type': 'upload', 'name': 'E86-编辑事件.txt', 'bytes': 1024, 'durationMs': 100, 'status': 'done'}, cookie=editor)
            eq(st, 201, 'editor event')

            st, stt, _ = japi(srv, 'GET', '/transfer/stats?days=7', cookie=admin); eq(st, 200, f'stats {st}')
            sm = stt.get('summary') or {}
            eq((sm.get('total'), sm.get('done'), sm.get('failed'), sm.get('canceled')), (3, 2, 1, 0), f'admin summary counts {sm}')
            eq(sm.get('bytes'), 6815744, f'admin summary bytes {sm.get("bytes")}')
            eq(sm.get('avgSpeedMBps'), 2, f'admin avg speed {sm.get("avgSpeedMBps")}')
            bt = sm.get('byType') or {}
            eq((bt.get('upload', {}).get('total'), bt.get('upload', {}).get('bytes')), (1, 2 * 1048576), 'byType upload')
            eq((bt.get('remote', {}).get('done'), bt.get('remote', {}).get('bytes')), (1, 4 * 1048576), 'byType remote')
            eq(len(stt.get('series') or []), 7, 'series 7 days')
            eq(sum(p.get('count', 0) for p in (stt.get('series') or [])), 3, 'series count sum')
            rc = stt.get('recent') or []; eq(len(rc), 3, 'recent 3'); eq(rc[0].get('name'), 'E86-远程归档.bin', 'recent newest first')
            st, sv, _ = japi(srv, 'GET', '/transfer/stats?days=7', cookie=viewer); eq((sv.get('summary') or {}).get('total'), 1, 'viewer isolated stats')
            st, se, _ = japi(srv, 'GET', '/transfer/stats?days=7', cookie=editor); eq((se.get('summary') or {}).get('total'), 1, 'editor isolated stats')
            st, s1, _ = japi(srv, 'GET', '/transfer/stats?days=1', cookie=admin); eq(st, 200, 'stats days 1'); eq((s1.get('summary') or {}).get('total'), 3, 'days 1 includes today')
            for d in ('0', '31', 'abc'):
                st, j, _ = japi(srv, 'GET', '/transfer/stats?days=' + d, cookie=admin); eq(st, 400, f'days {d} 400')

            # 远程任务默认连接数来自账户策略（显式 connections 仍按原逻辑裁剪）
            st, j, _ = japi(srv, 'POST', '/remote', {'url': src.base + '/small.txt', 'name': 'E86 默认连接-管理.txt'}, cookie=admin)
            eq(st, 201, f'admin remote default {st} {j}'); jid = j['job']['id']; eq(j['job'].get('connections'), 4, f'admin default remote lanes {j["job"]}')
            wait_remote_status86(srv, admin, jid, ('done',), timeout=8)
            st, j, _ = japi(srv, 'POST', '/remote', {'url': src.base + '/small.txt', 'name': 'E86 默认连接-编辑.txt'}, cookie=editor)
            eq(st, 201, f'editor remote default {st} {j}'); jid2 = j['job']['id']; eq(j['job'].get('connections'), 2, 'editor default remote lanes 2')
            wait_remote_status86(srv, editor, jid2, ('done',), timeout=8)
        test('E86-B 传输事件与近 7 日统计、只读事件豁免、远程默认连接策略', events_stats_and_remote_default)

        def desktop_ui():
            nonlocal browser
            # 历史种子：让桌面截图有足够统计层次
            for ev in [
                {'type': 'upload', 'name': 'E86-设计稿.zip', 'bytes': 6 * 1048576, 'durationMs': 3000, 'status': 'done'},
                {'type': 'download', 'name': 'E86-季度包.zip', 'bytes': 3 * 1048576, 'durationMs': 1800, 'status': 'done'},
                {'type': 'remote', 'name': 'E86-镜像归档.tar', 'bytes': 9 * 1048576, 'durationMs': 4200, 'status': 'done'},
                {'type': 'upload', 'name': 'E86-弱网失败.bin', 'bytes': 512 * 1024, 'durationMs': 900, 'status': 'failed'}]:
                st, j, _ = japi(srv, 'POST', '/transfer/events', ev, cookie=ui_c); eq(st, 201, f'ui seed event {st}')

            seed['file'] = upload_bytes(srv, 'E86 报告.txt', (b'E86 transfer center report payload\n' * 1024), cookie=ui_c)
            st, dl, _ = japi(srv, 'POST', '/downloads', {'ids': [seed['file']]}, cookie=ui_c); eq(st, 201, f'download job create {st} {dl}')
            seed['dl'] = dl['id']; wait_download_ready86(srv, ui_c, seed['dl'])
            st, rj, _ = japi(srv, 'POST', '/remote', {'url': src.base + '/slow.bin?key=ui', 'name': 'E86 慢速归档.bin', 'connections': 1}, cookie=ui_c); eq(st, 201, f'remote slow create {st} {rj}')
            seed['rj'] = rj['job']['id']

            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
            ctx = browser.new_context(viewport={'width': 1440, 'height': 900}); attach_errors(ctx, errors, external, 'desktop', srv.base); add_cookie(ctx, srv.base, ui_c)
            page = ctx.new_page(); page.goto(srv.base + '/', wait_until='domcontentloaded')
            page.wait_for_function("() => window.__E86 && window.__E78 && window.__E75 && window.YUNSHU_ME", timeout=20000)
            page.wait_for_selector('#e86TransferNav', state='visible', timeout=15000)
            ok(page.locator('#e86QueueBtn').count() >= 1, 'queue center button injected')
            page.locator('#e86TransferNav').click()
            page.wait_for_selector('#e86TransferModal:not([hidden])', timeout=5000)
            page.wait_for_function("() => { const s = window.__E86.state(); return s.open && s.counts.download >= 1 && s.counts.remote >= 1; }", timeout=12000)
            ok(page.locator('#e86Title').inner_text() == '传输中心 3.0', 'zh title')
            eq(page.locator('#e86Filters [data-e86-tab]').count(), 4, '4 filter chips')

            # 吞吐采样与曲线
            page.wait_for_function("() => { const s = window.__E86.state(); return s.rate > 0 && s.samples.length >= 2; }", timeout=12000)
            s0 = page.evaluate("window.__E86.state()")
            ok(s0['counts']['active'] >= 2, f'active tasks >=2 {s0["counts"]}')
            pts = page.locator('#e86SparkLine').get_attribute('points'); ok(pts and pts != '0,53 240,53' and ' ' in pts, f'sparkline points {pts}')
            ok('B/s' in page.locator('#e86Rate').inner_text() or 'KB/s' in page.locator('#e86Rate').inner_text(), 'rate text visible')
            ok(page.locator('#e86TaskList .e86-task').count() >= 2, 'task rows rendered')
            # 筛选
            page.locator('#e86Filters [data-e86-tab="download"]').click(); page.wait_for_timeout(120)
            eq(page.evaluate("window.__E86.state().tab"), 'download', 'tab download'); ok(all(a == 'download' for a in page.locator('#e86TaskList .e86-task').evaluate_all("els => els.map(e => e.dataset.type)")), 'download filter rows')
            page.locator('#e86Filters [data-e86-tab="remote"]').click(); page.wait_for_timeout(120)
            ok(all(a == 'remote' for a in page.locator('#e86TaskList .e86-task').evaluate_all("els => els.map(e => e.dataset.type)")), 'remote filter rows')
            page.locator('#e86Filters [data-e86-tab="all"]').click(); page.wait_for_timeout(120)
            # 视觉截图（有活跃任务、曲线、统计与历史）
            page.wait_for_timeout(220); page.screenshot(path=str(SHOTS / 'desktop-transfer-center.png'))

            # 策略保存并生效
            eq([page.locator('#e86Lanes').input_value(), page.locator('#e86Limit').input_value(), page.locator('#e86DLanes').input_value(), page.locator('#e86RLanes').input_value()], ['2', '0', '2', '2'], 'initial policy selects')
            page.locator('#e86Lanes').select_option('3'); page.locator('#e86Limit').select_option('1'); page.locator('#e86DLanes').select_option('4'); page.locator('#e86RLanes').select_option('4')
            page.locator('#e86SavePolicy').click()
            page.wait_for_function("() => { const m = document.getElementById('e86PolicyMsg'); return m && m.textContent.includes('策略已保存到账户'); }", timeout=8000)
            st, jp, _ = japi(srv, 'GET', '/transfer/policy', cookie=ui_c); p = jp.get('policy') or {}
            eq((p.get('lanes'), p.get('limitMBps'), p.get('downloadLanes'), p.get('remoteLanes')), (3, 1, 4, 4), f'server policy saved {p}'); ok(p.get('updatedAt'), 'server updatedAt')
            tr = page.evaluate("window.__E78.transfer()"); eq((tr.get('lanes'), tr.get('limitMBps')), (3, 1), f'E78 synced {tr}')
            loc = page.evaluate("JSON.parse(localStorage.getItem('yunshu.transfer')||'{}')"); eq((loc.get('lanes'), loc.get('limitMBps')), (3, 1), f'local upload cfg {loc}')
            eq(page.evaluate("window.__E86.downloadLanes()"), 4, 'download lanes getter 4')
            eq(page.evaluate("window.__E86.remoteLanes()"), 4, 'remote lanes getter 4')
            page.wait_for_timeout(1500)
            eq([page.locator('#e86Lanes').input_value(), page.locator('#e86Limit').input_value(), page.locator('#e86DLanes').input_value(), page.locator('#e86RLanes').input_value()], ['3', '1', '4', '4'], 'policy selects retained after polling')
            # E75 新建远程任务默认连接数跟随策略
            page.evaluate("() => window.__E75.open()")
            page.wait_for_selector('#e75Connections', state='attached', timeout=6000)
            page.wait_for_function("() => { const s = document.getElementById('e75Connections'); return s && s.value === '4'; }", timeout=5000)
            page.evaluate("() => window.__E75.close()"); page.wait_for_timeout(250)
            page.screenshot(path=str(SHOTS / 'desktop-transfer-policy.png'))

            # 远程任务动作：暂停/继续/取消/移除 + 历史
            row = page.locator('#e86TaskList .e86-task[data-type="remote"]').first
            ok('E86 慢速归档.bin' in row.inner_text(), 'remote row name')
            row.locator('[data-e86-act="pause"]').click()
            page.wait_for_function("(id) => { const t = window.__E86.state().tasks.find(x => x.type === 'remote' && x.id === id); return t && t.status === 'paused'; }", arg=seed['rj'], timeout=8000)
            wait_remote_status86(srv, ui_c, seed['rj'], ('paused',), timeout=6)
            page.locator('#e86TaskList .e86-task[data-type="remote"] [data-e86-act="resume"]').click()
            page.wait_for_function("(id) => { const t = window.__E86.state().tasks.find(x => x.type === 'remote' && x.id === id); return t && ['running','queued','scheduled'].includes(t.status); }", arg=seed['rj'], timeout=8000)
            page.locator('#e86TaskList .e86-task[data-type="remote"] [data-e86-act="cancel"]').click()
            page.wait_for_function("(id) => { const t = window.__E86.state().tasks.find(x => x.type === 'remote' && x.id === id); return t && t.status === 'canceled'; }", arg=seed['rj'], timeout=8000)
            page.wait_for_function("() => window.__E86.state().recent.some(e => e.type === 'remote' && e.name.includes('慢速归档') && e.status === 'canceled')", timeout=8000)
            page.locator('#e86TaskList .e86-task[data-type="remote"] [data-e86-act="remove"]').click()
            page.wait_for_function("() => !window.__E86.state().tasks.some(t => t.type === 'remote')", timeout=8000)

            # 下载任务动作：暂停/继续/取消/清理已结束
            drow = page.locator('#e86TaskList .e86-task[data-type="download"]').first
            ok('E86 报告.txt' in drow.inner_text(), 'download row name')
            drow.locator('[data-e86-act="pause"]').click()
            page.wait_for_function("(id) => { const t = window.__E86.state().tasks.find(x => x.type === 'download' && x.id === id); return t && t.status === 'paused'; }", arg=seed['dl'], timeout=8000)
            st, dj, _ = japi(srv, 'GET', '/downloads/' + seed['dl'], cookie=ui_c); eq(dj.get('status'), 'paused', 'server download paused')
            page.locator('#e86TaskList .e86-task[data-type="download"] [data-e86-act="resume"]').click()
            page.wait_for_function("(id) => { const t = window.__E86.state().tasks.find(x => x.type === 'download' && x.id === id); return t && t.status === 'queued'; }", arg=seed['dl'], timeout=8000)
            page.locator('#e86TaskList .e86-task[data-type="download"] [data-e86-act="cancel"]').click()
            page.wait_for_function("(id) => { const t = window.__E86.state().tasks.find(x => x.type === 'download' && x.id === id); return t && t.status === 'canceled'; }", arg=seed['dl'], timeout=8000)
            page.wait_for_function("() => window.__E86.state().recent.some(e => e.type === 'download' && e.name.includes('E86 报告.txt') && e.status === 'canceled')", timeout=8000)
            page.locator('[data-e86-batch="prune"]').click()
            page.wait_for_function("() => document.getElementById('e86BatchMsg').textContent.includes('已清理结束任务')", timeout=6000)
            st, djs, _ = japi(srv, 'GET', '/downloads', cookie=ui_c); eq(st, 200, 'downloads list'); eq(len(djs.get('jobs') or []), 0, f'prune emptied downloads {djs.get("jobs")}')

            # 上传任务经队列进入统一中心并在完成后进入历史
            page.set_input_files('#filePicker', files=[{'name': 'E86 上传样例.txt', 'mimeType': 'text/plain', 'buffer': b'E86 upload sample payload\n' * 512}])
            page.wait_for_function("() => window.__E86.state().recent.some(e => e.type === 'upload' && e.name.includes('E86 上传样例.txt') && e.status === 'done')", timeout=15000)
            page.wait_for_timeout(500)
            hist_txt = page.locator('#e86History').inner_text()
            ok('E86 上传样例.txt' in hist_txt, f'upload in history {hist_txt}')
            ok('E86 报告.txt' in hist_txt or 'E86 慢速归档.bin' in hist_txt, 'download/remote in history')
            st, us, _ = japi(srv, 'GET', '/transfer/stats?days=7', cookie=ui_c); ok(st == 200 and any(e.get('type') == 'upload' and 'E86 上传样例.txt' in e.get('name', '') for e in (us.get('recent') or [])), f'server stats recorded upload {us.get("recent", [])[:2]}')
            ok(page.locator('#e86Stats .e86-stat').count() == 4, '4 stat cards')
            eq(page.locator('#e86Bars .e86-bar').count(), 7, '7 day bars')

            # Esc 关闭 / 队列按钮或导航重新打开 / 关闭按钮
            page.keyboard.press('Escape'); page.wait_for_function("() => window.__E86.state().open === false && document.getElementById('e86TransferModal').hidden", timeout=4000)
            page.locator('#e86TransferNav').click(); page.wait_for_function("() => window.__E86.state().open === true", timeout=5000)
            page.locator('#e86Close').click(); page.wait_for_function("() => window.__E86.state().open === false", timeout=4000)
            ctx.close()
        test('E86-C 桌面传输中心：聚合任务/吞吐曲线/筛选/策略生效/任务动作/上传历史/截图', desktop_ui)

        def lang_reduced_mobile_public():
            nonlocal browser
            # 英文 + reduced motion
            ectx = browser.new_context(viewport={'width': 1440, 'height': 900}, reduced_motion='reduce'); attach_errors(ectx, errors, external, 'en', srv.base); add_cookie(ectx, srv.base, ui_c)
            ep = ectx.new_page(); ep.goto(srv.base + '/', wait_until='domcontentloaded')
            ep.wait_for_function("() => window.__E86 && window.YunshuI18n && window.YUNSHU_ME", timeout=20000)
            ep.evaluate("() => window.YunshuI18n.setLang('en')"); ep.wait_for_timeout(450)
            ep.locator('#e86TransferNav').click(); ep.wait_for_selector('#e86TransferModal:not([hidden])', timeout=5000)
            ep.wait_for_timeout(300)
            eq(ep.locator('#e86Title').inner_text(), 'Transfer Center 3.0', 'en title')
            txt = ep.locator('#e86TransferModal').inner_text()
            low = txt.lower()
            for word in ('Live throughput', 'Unified tasks', 'Transfer policy', 'Last 7 days', 'Recent transfers', 'Downloads', 'Remote'):
                ok(word.lower() in low, f'en text missing {word}')
            eq(ep.evaluate("getComputedStyle(document.querySelector('.e86-card')).animationName"), 'none', 'reduced motion card animation none')
            ok(':root[data-anim="off"] .e86-card' in (ROOT / 'index.html').read_text(encoding='utf-8'), 'data-anim off rule present')
            ep.wait_for_timeout(250); ep.screenshot(path=str(SHOTS / 'desktop-transfer-en.png'))
            ep.keyboard.press('Escape'); ectx.close()

            # 手机 390×844：新建一个活跃远程任务与下载任务
            st, rj, _ = japi(srv, 'POST', '/remote', {'url': src.base + '/slow.bin?key=mobile', 'name': 'E86 手机慢速.bin', 'connections': 1}, cookie=ui_c); eq(st, 201, f'mobile remote {st}')
            mid = rj['job']['id']
            st, dl, _ = japi(srv, 'POST', '/downloads', {'ids': [seed['file']]}, cookie=ui_c); eq(st, 201, f'mobile download {st}')
            did = dl['id']; wait_download_ready86(srv, ui_c, did)
            mctx = browser.new_context(viewport={'width': 390, 'height': 844}); attach_errors(mctx, errors, external, 'mobile', srv.base); add_cookie(mctx, srv.base, ui_c)
            mp = mctx.new_page(); mp.goto(srv.base + '/', wait_until='domcontentloaded')
            mp.wait_for_function("() => window.__E86 && window.YUNSHU_ME", timeout=20000)
            mp.evaluate("() => window.__E86.open()")
            mp.wait_for_selector('#e86TransferModal:not([hidden])', timeout=5000)
            mp.wait_for_function("() => window.__E86.state().tasks.length >= 2", timeout=12000)
            m = mp.evaluate("() => { const c = document.querySelector('.e86-card').getBoundingClientRect(); const b = document.querySelector('.e86-body'); return {w: c.width, sw: document.documentElement.scrollWidth, iw: window.innerWidth, bsw: b.scrollWidth, bcw: b.clientWidth}; }")
            ok(m['w'] <= 391 and m['sw'] <= 391 and m['bsw'] <= m['bcw'] + 2, f'mobile no horizontal overflow {m}')
            mp.wait_for_timeout(250); mp.screenshot(path=str(SHOTS / 'mobile-transfer-center.png'))
            mp.evaluate("() => { const b = document.querySelector('.e86-body'); b.scrollTop = b.scrollHeight; }"); mp.wait_for_timeout(250)
            mp.screenshot(path=str(SHOTS / 'mobile-transfer-policy.png'))
            ok(mp.locator('#e86PolicyForm').is_visible() and mp.locator('#e86SavePolicy').is_visible(), 'mobile policy form visible')
            mctx.close()
            # 清理手机任务
            japi(srv, 'POST', f'/remote/{mid}/cancel', {}, cookie=ui_c); time.sleep(0.4); japi(srv, 'DELETE', f'/remote/{mid}', cookie=ui_c)
            japi(srv, 'DELETE', '/downloads/' + did, cookie=ui_c); japi(srv, 'POST', '/downloads/prune', {}, cookie=ui_c)

            # 公共版：/transfer/* 不暴露，前端仅本机策略 + 上传任务
            proc, tmp, psrv = start_public_server()
            try:
                st, ph, _ = japi(psrv, 'GET', '/health'); eq(st, 200, 'public health')
                pf = ph.get('features') or {}
                ok(pf.get('transferCenter') is True and pf.get('transferPolicy') is False and pf.get('transferStats') is False, f'public transfer features {pf}')
                for method, path in [('GET', '/transfer/policy'), ('PUT', '/transfer/policy'), ('POST', '/transfer/events'), ('GET', '/transfer/stats')]:
                    st, j, _ = japi(psrv, method, path, {} if method != 'GET' else None, tok=psrv.token); eq(st, 404, f'public {method} {path} -> 404 got {st} {j}')
                pub_reqs = []
                pctx = browser.new_context(viewport={'width': 1440, 'height': 900}); attach_errors(pctx, errors, external, 'public', psrv.base)
                pp = pctx.new_page(); pp.on('request', lambda r: pub_reqs.append(r.url))
                pp.goto(psrv.base + '/', wait_until='domcontentloaded')
                pp.wait_for_function("() => window.__E86", timeout=20000); pp.wait_for_timeout(500)
                eq(pp.locator('#e86TransferNav').count(), 0, 'public nav hidden')
                ok(pp.locator('#e86QueueBtn').count() >= 1, 'public queue entry present')
                pp.evaluate("() => window.__E86.open()"); pp.wait_for_selector('#e86TransferModal:not([hidden])', timeout=5000); pp.wait_for_timeout(300)
                ok('仅本机' in pp.locator('#e86PolicyBadge').inner_text(), f'public policy badge {pp.locator("#e86PolicyBadge").inner_text()}')
                eq(pp.evaluate("window.__E86.state().counts.remote"), 0, 'public no remote tasks')
                eq(pp.evaluate("window.__E86.state().counts.download"), 0, 'public no download tasks')
                pp.locator('#e86Lanes').select_option('4'); pp.locator('#e86Limit').select_option('2'); pp.locator('#e86SavePolicy').click()
                pp.wait_for_function("() => { const m = document.getElementById('e86PolicyMsg'); return m && m.textContent.includes('本机'); }", timeout=5000)
                loc = pp.evaluate("JSON.parse(localStorage.getItem('yunshu.transfer')||'{}')"); eq((loc.get('lanes'), loc.get('limitMBps')), (4, 2), f'public local policy saved {loc}')
                eq(pp.evaluate("window.__E86.downloadLanes()"), 2, 'public no server policy change')
                ok(not any('/transfer/' in u for u in pub_reqs), f'public no /transfer requests {[u for u in pub_reqs if "/transfer/" in u][:3]}')
                pp.wait_for_timeout(200); pp.screenshot(path=str(SHOTS / 'public-transfer.png'))
                pctx.close()
            finally:
                try: proc.terminate(); proc.wait(timeout=4)
                except Exception:
                    try: proc.kill()
                    except Exception: pass
                shutil.rmtree(tmp, ignore_errors=True)

            eq(errors, [], f'console/page errors {errors[:5]}'); eq(external, [], f'external requests {external[:5]}')
        test('E86-D 英文/减弱动效/手机 390×844/公共版本机边界', lang_reduced_mobile_public)

        print(f'\nE86 结果：{sum(1 for r in results if r[1])}/{len(results)} 通过')
        bad = [r for r in results if not r[1]]
        if bad: sys.exit(1)
    finally:
        if browser:
            try: browser.close()
            except Exception: pass
        srv.stop(); src.stop()
        try: pw.stop()
        except Exception: pass


if __name__ == '__main__':
    main()