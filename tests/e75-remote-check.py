#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E75 远程链接下载验收：SSRF/参数拒绝、成功下载入库与通知、取消/重试/大小与配额限制、前端模态。"""
import hashlib, json, os, shutil, socket, subprocess, sys, threading, time, urllib.request, urllib.error, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs
ROOT = Path(__file__).resolve().parent.parent; CHROMIUM = '/usr/local/bin/chromium'; SHOTS = ROOT / '.tasks' / 'e75-remote'; results = []

def ok(c, m=''):
    if not c: raise AssertionError(m or 'assertion failed')
def eq(a, b, m=''):
    if a != b: raise AssertionError(f'{m}: got {a!r}, expected {b!r}')
def test(n, fn):
    try: fn(); results.append((n, True, '')); print('✓ ' + n)
    except Exception as e:
        results.append((n, False, str(e))); print('✗ ' + n + ' :: ' + str(e)); import traceback; traceback.print_exc(limit=6)

def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p

PAYLOAD = (b'Yunshu E75 remote download payload\n' + bytes(range(256))) * 170   # ~45 KB
FLAKY = b'flaky-retry-payload-' + bytes(range(65, 90)) * 300                 # ~7.6 KB
QUOTA = 300000
SLOW_CHUNKS = 10; SLOW_CHUNK = 4096
flaky_hits = {}
flaky_lock = threading.Lock()

class SrcHandler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    def log_message(self, *a): pass
    def _send_bytes(self, data, ctype='application/octet-stream', name=None):
        self.send_response(200)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        if name: self.send_header('Content-Disposition', "attachment; filename*=UTF-8''" + name)
        self.end_headers()
        try: self.wfile.write(data)
        except Exception: pass
    def do_GET(self):
        u = urlparse(self.path); path = u.path; qs = parse_qs(u.query)
        if path == '/file.txt':
            return self._send_bytes(PAYLOAD, 'text/plain; charset=utf-8')
        if path == '/redirect':
            self.send_response(302); self.send_header('Location', '/file.txt'); self.send_header('Content-Length', '0'); self.end_headers(); return
        if path == '/private-redirect':
            self.send_response(302); self.send_header('Location', f'http://127.0.0.2:{self.server.server_address[1]}/file.txt'); self.send_header('Content-Length', '0'); self.end_headers(); return
        if path == '/fail':
            data = b'source boom'; self.send_response(500); self.send_header('Content-Type','text/plain'); self.send_header('Content-Length', str(len(data))); self.end_headers()
            try: self.wfile.write(data)
            except Exception: pass
            return
        if path == '/flaky':
            key = (qs.get('id') or ['default'])[0]
            with flaky_lock:
                flaky_hits[key] = flaky_hits.get(key, 0) + 1; hit = flaky_hits[key]
            if hit == 1: return self.send_response_only(503) or None if False else self._flaky_fail()
            return self._send_bytes(FLAKY, 'text/plain; charset=utf-8')
        if path == '/quota.bin':
            return self._send_bytes((b'Q' * 1024) * (QUOTA // 1024), 'application/octet-stream')
        if path == '/large.bin':
            self.send_response(200); self.send_header('Content-Type','application/octet-stream'); self.send_header('Content-Length', str(2 * 1024 * 1024)); self.end_headers()
            try: self.wfile.write(b'L' * 65536); self.wfile.flush()
            except Exception: pass
            return
        if path == '/slow':
            self.send_response(200); self.send_header('Content-Type','application/octet-stream'); self.send_header('Content-Length', str(SLOW_CHUNKS * SLOW_CHUNK)); self.end_headers()
            try:
                for i in range(SLOW_CHUNKS):
                    self.wfile.write(bytes([65 + i]) * SLOW_CHUNK); self.wfile.flush(); time.sleep(0.28)
            except Exception: pass
            return
        self.send_response(404); self.send_header('Content-Length','0'); self.end_headers()
    def _flaky_fail(self):
        data = b'temporary upstream failure'; self.send_response(503); self.send_header('Content-Type','text/plain; charset=utf-8'); self.send_header('Content-Length', str(len(data))); self.end_headers()
        try: self.wfile.write(data)
        except Exception: pass

class SrcServer:
    def __init__(self):
        self.httpd = ThreadingHTTPServer(('127.0.0.1', 0), SrcHandler); self.httpd.daemon_threads = True; self.port = self.httpd.server_address[1]; self.base = f'http://127.0.0.1:{self.port}'; self.th = None
    def start(self): self.th = threading.Thread(target=self.httpd.serve_forever, daemon=True); self.th.start()
    def stop(self): self.httpd.shutdown(); self.httpd.server_close()

class Server:
    def __init__(self):
        self.token = 'e75-token-' + uuid.uuid4().hex; self.tmp = ROOT / ('.tmp-e75-' + str(os.getpid())); self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'; self.proc = None
    def start(self):
        self.port = free_port(); self.base = f'http://127.0.0.1:{self.port}'; self.tmp.mkdir(parents=True, exist_ok=True)
        cfg = {'port':self.port,'host':'127.0.0.1','accessMode':'account','dataDir':str(self.data),'token':self.token,'serveStatic':True,'injectToken':False,'quotaGB':0.0005,'maxFileGB':0.0003,'zipLimitGB':0.2,'downloadCacheGB':0.5,'versionMaxCount':2,'trashRetentionDays':30,'searchIndexMaxBytes':512*1024,'activityMaxEntries':160,'remoteFetchAllowedHosts':['127.0.0.1']}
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

def req(srv, method, path, body=None, raw=None, headers=None, tok=None, cookie=None):
    h = dict(headers or {})
    if tok: h['Authorization'] = 'Bearer ' + tok
    if cookie: h['Cookie'] = cookie; h['Origin'] = srv.base
    data = None
    if raw is not None: data = raw
    elif body is not None: data = json.dumps(body).encode('utf-8'); h['Content-Type'] = 'application/json'
    r = urllib.request.Request(srv.base + path, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(r, timeout=12) as resp:
            b = resp.read(); hs = dict(resp.headers)
            try: j = json.loads(b.decode('utf-8')) if b else {}
            except Exception: j = b
            return resp.status, j, hs
    except urllib.error.HTTPError as e:
        b = e.read(); hs = dict(e.headers)
        try: j = json.loads(b.decode('utf-8')) if b else {}
        except Exception: j = b
        return e.code, j, hs

def login_cookie(srv, body):
    st, j, h = req(srv, 'POST', '/auth/login', body); eq(st, 200, f'login {st} {j}'); return h.get('Set-Cookie', '').split(';')[0]
def add_cookie(ctx, base, cookie):
    n, v = cookie.split('=', 1); ctx.add_cookies([{'name': n, 'value': v, 'url': base}])
def upload_api(srv, name, data, tok):
    fid = 'f' + uuid.uuid4().hex[:12]
    st, j, _ = req(srv, 'POST', '/files', {'id':fid,'name':name,'kind':'other','size':len(data),'parent':'root','mime':'application/octet-stream'}, tok=tok); ok(st in (200, 201), f'create filler {st} {j}')
    st, j, _ = req(srv, 'POST', f'/files/{fid}/uploads', {'size':len(data),'parts':1,'mime':'application/octet-stream'}, tok=tok); ok(st in (200, 201), f'upload setup {st} {j}')
    st, j, _ = req(srv, 'PUT', f'/uploads/{fid}/parts/0', raw=data, headers={'Content-Type':'application/octet-stream'}, tok=tok); eq(st, 204, f'put part {st}')
    st, j, _ = req(srv, 'POST', f'/uploads/{fid}/complete', {}, tok=tok); eq(st, 200, f'complete {st} {j}')
    return fid

def wait_job(srv, job_id, statuses, cookie, timeout=14):
    end = time.time() + timeout; last = None
    while time.time() < end:
        st, j, _ = req(srv, 'GET', f'/remote/{job_id}', cookie=cookie)
        if st == 200:
            last = j.get('job') or {}
            if last.get('status') in statuses: return last
        time.sleep(0.12)
    raise AssertionError(f'job {job_id} did not reach {statuses}; last={last}')

def attach_errors(ctx, errors, external, label, base):
    def on_page(page):
        page.on('pageerror', lambda e: errors.append(f'{label}:pageerror:{e}'))
        page.on('console', lambda m: errors.append(f'{label}:console:{m.text}') if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        page.on('request', lambda r: external.append(f'{label}:{r.url}') if not (r.url.startswith(base) or r.url.startswith('data:') or r.url.startswith('blob:') or r.url.startswith('chrome-extension:') or r.url.startswith('chrome:')) else None)
    ctx.on('page', on_page)

def main():
    from playwright.sync_api import sync_playwright
    SHOTS.mkdir(parents=True, exist_ok=True)
    src = SrcServer(); src.start(); srv = Server(); srv.start(); errors, external = [], []; browser = None
    try:
        admin_cookie = login_cookie(srv, {'user':'admin','token':srv.token})
        state = {}

        def api_reject():
            st, j, _ = req(srv, 'GET', '/remote', cookie=admin_cookie); eq(st, 200, 'list'); eq(j.get('jobs'), [], 'initial empty'); ok(j.get('limits', {}).get('maxBytes', 0) > 0, 'limits maxBytes')
            st, j, _ = req(srv, 'GET', '/remote'); eq(st, 401, 'unauth 401')
            for bad, code in [
                ('ftp://example.com/a.zip', 'REMOTE_BAD_URL'), ('file:///etc/passwd', 'REMOTE_BAD_URL'), ('javascript:alert(1)', 'REMOTE_BAD_URL'),
                ('http://user:pass@127.0.0.1:' + str(src.port) + '/file.txt', 'REMOTE_BAD_URL'), ('not a url', 'REMOTE_BAD_URL'),
                ('http://127.0.0.2:' + str(src.port) + '/file.txt', 'REMOTE_HOST_BLOCKED'), ('http://169.254.169.254/latest/meta-data', 'REMOTE_HOST_BLOCKED'),
                ('http://[::1]:' + str(src.port) + '/file.txt', 'REMOTE_HOST_BLOCKED'), ('http://10.0.0.1/x', 'REMOTE_HOST_BLOCKED'), ('http://192.168.1.1/x', 'REMOTE_HOST_BLOCKED'),
            ]:
                st, j, _ = req(srv, 'POST', '/remote', {'url':bad}, cookie=admin_cookie)
                eq(st, 404 if False else 400, f'bad url {bad} status {st} {j}'); eq(j.get('code'), code, f'bad url {bad} code {j}')
            st, j, _ = req(srv, 'POST', '/remote', {'url':src.base + '/file.txt', 'name':'..'}, cookie=admin_cookie); eq(st, 400, f'bad name 400 got {st} {j}')
            st, j, _ = req(srv, 'POST', '/remote', {'url':src.base + '/file.txt', 'parent':'missing-folder'}, cookie=admin_cookie); eq(st, 400, f'bad parent 400 got {st} {j}')
            st, j, _ = req(srv, 'GET', '/remote', cookie=admin_cookie); eq(j.get('jobs'), [], 'rejections must not create jobs')
        test('API 校验：未登录 401、非 http(s)/带凭据/坏文件名/坏父目录 400、私网环回元数据地址 400 REMOTE_HOST_BLOCKED', api_reject)

        def api_success():
            st, r, _ = req(srv, 'POST', '/remote', {'url':src.base + '/redirect', 'name':'E75-重定向文件.txt'}, cookie=admin_cookie); eq(st, 201, f'create job {st} {r}'); job = r['job']; state['job_ok'] = job['id']
            ok(job.get('status') in ('queued', 'running', 'done'), f'job status {job}')
            done = wait_job(srv, job['id'], ('done',), admin_cookie)
            ok(done.get('fileId') and done.get('fileName') == 'E75-重定向文件.txt', f'done job {done}')
            eq(done.get('bytes'), len(PAYLOAD), 'bytes count'); eq(done.get('progress'), 100, 'done progress'); eq(done.get('error'), '', 'done error empty')
            fid = done['fileId']
            st, raw, hdr = req(srv, 'GET', f'/files/{fid}/content', cookie=admin_cookie); eq(st, 200, f'fetch stored {st}')
            eq(hashlib.sha256(raw).hexdigest(), hashlib.sha256(PAYLOAD).hexdigest(), 'stored SHA-256 matches payload'); eq(len(raw), len(PAYLOAD), 'stored length')
            st, files, _ = req(srv, 'GET', '/files', cookie=admin_cookie); item = next((x for x in files if x['id'] == fid), None); ok(item and item['name'] == 'E75-重定向文件.txt' and item['size'] == len(PAYLOAD), f'file in listing {item}')
            # 通知生成（type=remote）
            notes = []
            for _ in range(30):
                st, nj, _ = req(srv, 'GET', '/notifications', cookie=admin_cookie); notes = nj.get('items', [])
                if any(n.get('type') == 'remote' and n.get('itemId') == fid for n in notes): break
                time.sleep(0.1)
            ok(any(n.get('type') == 'remote' and n.get('itemId') == fid for n in notes), f'remote notification missing: {notes[:3]}')
            # 二次同名任务避让重名
            st, r2, _ = req(srv, 'POST', '/remote', {'url':src.base + '/file.txt', 'name':'E75-重定向文件.txt'}, cookie=admin_cookie); eq(st, 201, 'dup job')
            done2 = wait_job(srv, r2['job']['id'], ('done',), admin_cookie); ok(done2.get('fileName') and done2['fileName'] != 'E75-重定向文件.txt' and done2['fileName'].startswith('E75-重定向文件'), f'duplicate name unique {done2}')
            state['job_ok2'] = r2['job']['id']
            # 删除非活跃任务
            st, rm, _ = req(srv, 'DELETE', f"/remote/{r2['job']['id']}", cookie=admin_cookie); eq(st, 200, f'delete done job {st} {rm}'); ok(rm.get('ok') is True, 'delete ok')
            st, gone, _ = req(srv, 'GET', f"/remote/{r2['job']['id']}", cookie=admin_cookie); eq(st, 404, 'deleted job 404')
            # 重定向到私网必须被逐跳校验拦截
            st, rp, _ = req(srv, 'POST', '/remote', {'url':src.base + '/private-redirect', 'name':'E75-私网重定向.txt'}, cookie=admin_cookie); eq(st, 201, f'private redirect submitted {st} {rp}')
            failp = wait_job(srv, rp['job']['id'], ('failed',), admin_cookie)
            ok('受限' in (failp.get('error') or '') or '拒绝' in (failp.get('error') or ''), f'redirect private blocked: {failp}')
            state['job_private'] = rp['job']['id']
            st, files2, _ = req(srv, 'GET', '/files', cookie=admin_cookie); ok(not any(x['name'] == 'E75-私网重定向.txt' for x in files2), 'blocked redirect must not create file')
        test('API 成功链路：重定向抓取→队列运行→done→字节/SHA-256 一致→入库 /files→通知 remote→重名避让→删除记录→重定向私网拦截', api_success)

        def api_cancel():
            st, r, _ = req(srv, 'POST', '/remote', {'url':src.base + '/slow', 'name':'E75-慢速取消.bin'}, cookie=admin_cookie); eq(st, 201, f'create slow {st} {r}'); jid = r['job']['id']
            # 等运行且有进度
            end = time.time() + 8; seen = None
            while time.time() < end:
                st, j, _ = req(srv, 'GET', f'/remote/{jid}', cookie=admin_cookie); seen = j.get('job') or {}
                if seen.get('status') == 'running' and (seen.get('bytes') or 0) > 0: break
                time.sleep(0.08)
            ok(seen and seen.get('status') == 'running' and seen.get('bytes', 0) > 0, f'slow job running with progress: {seen}')
            ok(seen.get('fileId') is None, 'no file before done')
            st, j, _ = req(srv, 'DELETE', f'/remote/{jid}', cookie=admin_cookie); eq(st, 409, f'delete active job 409 got {st}'); eq(j.get('code'), 'REMOTE_ACTIVE', 'active delete code')
            st, c, _ = req(srv, 'POST', f'/remote/{jid}/cancel', {}, cookie=admin_cookie); eq(st, 200, f'cancel {st} {c}'); ok((c.get('job') or {}).get('status') == 'canceled', f'cancel response status {c}')
            fin = wait_job(srv, jid, ('canceled',), admin_cookie, timeout=8)
            eq(fin.get('status'), 'canceled', 'stayed canceled'); eq(fin.get('fileId'), None, 'no fileId after cancel')
            time.sleep(1.0)
            st, again, _ = req(srv, 'GET', f'/remote/{jid}', cookie=admin_cookie); eq((again.get('job') or {}).get('status'), 'canceled', 'still canceled after wait')
            st, files, _ = req(srv, 'GET', '/files', cookie=admin_cookie); ok(not any(x['name'] == 'E75-慢速取消.bin' for x in files), 'canceled partial must not enter drive')
            st, c2, _ = req(srv, 'POST', f'/remote/{jid}/cancel', {}, cookie=admin_cookie); eq(st, 409, 'cancel finished 409'); eq(c2.get('code'), 'REMOTE_DONE', 'cancel done code')
            st, rm, _ = req(srv, 'DELETE', f'/remote/{jid}', cookie=admin_cookie); eq(st, 200, 'delete canceled job'); state['job_canceled'] = jid
            st, r2, _ = req(srv, 'POST', '/remote', {'url':src.base + '/file.txt', 'name':'E75-已完成后操作.txt'}, cookie=admin_cookie); done = wait_job(srv, r2['job']['id'], ('done',), admin_cookie)
            st, j, _ = req(srv, 'POST', f"/remote/{r2['job']['id']}/retry", {}, cookie=admin_cookie); eq(st, 409, 'retry done 409'); eq(j.get('code'), 'REMOTE_NOT_RETRYABLE', 'retry done code')
            req(srv, 'DELETE', f"/remote/{r2['job']['id']}", cookie=admin_cookie)
        test('API 取消：慢速流 running 有进度、活动任务 DELETE 409 REMOTE_ACTIVE、取消后保持 canceled 且无残留文件、终态 cancel/retry 409', api_cancel)

        def api_retry_and_limits():
            # 失败任务：首次 503 → failed；重试 → done
            st, r, _ = req(srv, 'POST', '/remote', {'url':src.base + '/flaky?id=api', 'name':'E75-重试成功.txt'}, cookie=admin_cookie); eq(st, 201, 'flaky job created'); jid = r['job']['id']
            f = wait_job(srv, jid, ('failed',), admin_cookie); ok('503' in (f.get('error') or '') or 'HTTP' in (f.get('error') or ''), f'failure error {f}')
            st, rr, _ = req(srv, 'POST', f'/remote/{jid}/retry', {}, cookie=admin_cookie); eq(st, 200, f'retry failed {st} {rr}'); ok((rr.get('job') or {}).get('status') in ('queued', 'running'), 'retry queued')
            d = wait_job(srv, jid, ('done',), admin_cookie)
            eq(d.get('fileName'), 'E75-重试成功.txt', 'retried file name'); eq(d.get('bytes'), len(FLAKY), 'retried bytes')
            st, raw, _ = req(srv, 'GET', f"/files/{d['fileId']}/content", cookie=admin_cookie); eq(raw, FLAKY, 'retried payload exact'); state['job_retry'] = jid
            # 单文件大小上限
            st, rl, _ = req(srv, 'POST', '/remote', {'url':src.base + '/large.bin', 'name':'E75-超大.bin'}, cookie=admin_cookie); eq(st, 201, 'large job submitted')
            fl = wait_job(srv, rl['job']['id'], ('failed',), admin_cookie); ok('上限' in (fl.get('error') or '') or '过大' in (fl.get('error') or '') or '超过' in (fl.get('error') or ''), f'large error {fl}'); eq(fl.get('fileId'), None, 'large not saved'); state['job_large'] = rl['job']['id']
            # 配额不足：先上传 300KB 普通文件，占掉配额（总额约 536KB），再抓取 300KB
            upload_api(srv, 'E75-占位文件.bin', b'Z' * 300000, srv.token)
            st, rq, _ = req(srv, 'POST', '/remote', {'url':src.base + '/quota.bin', 'name':'E75-配额不足.bin'}, cookie=admin_cookie); eq(st, 201, f'quota job submitted {st} {rq}')
            fq = wait_job(srv, rq['job']['id'], ('failed',), admin_cookie); ok('空间不足' in (fq.get('error') or ''), f'quota error {fq}'); eq(fq.get('fileId'), None, 'quota fail no file'); state['job_quota'] = rq['job']['id']
            st, files, _ = req(srv, 'GET', '/files', cookie=admin_cookie); ok(not any(x['name'] in ('E75-超大.bin', 'E75-配额不足.bin') for x in files), 'failed jobs not in drive')
        test('API 失败重试与限制：503→failed→retry→done 原文一致；超单文件上限失败；配额不足（空间不足）失败且均不入库', api_retry_and_limits)

        # 释放空间：删除占位文件，保留 done/failed 任务供 UI 展示
        st, files, _ = req(srv, 'GET', '/files', cookie=admin_cookie)
        filler = next((x for x in files if x['name'] == 'E75-占位文件.bin'), None)
        if filler: req(srv, 'DELETE', f"/files/{filler['id']}", cookie=admin_cookie)

        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])
            ctx = browser.new_context(viewport={'width':1440,'height':900}); add_cookie(ctx, srv.base, admin_cookie); attach_errors(ctx, errors, external, 'desktop', srv.base)
            page = ctx.new_page(); page.goto(srv.base + '/', wait_until='domcontentloaded')
            page.wait_for_function("() => window.__E75 && window.YUNSHU_ME && window.YUNSHU_ME.role==='admin'", timeout=15000); page.wait_for_timeout(700)
            state['page'] = page

            def ui_entry_and_validation():
                eq(page.locator('#e75RemoteNav').count(), 1, 'sidebar entry injected once'); ok('远程下载' in page.locator('#e75RemoteNav').inner_text(), 'nav label')
                page.locator('#e75RemoteNav').click(); page.wait_for_selector('#e75Remote:not([hidden])', timeout=5000)
                page.wait_for_function("() => window.__E75.state().open && window.__E75.state().jobs.length >= 2", timeout=6000); page.wait_for_timeout(200)
                eq(page.locator('#e75Title').inner_text(), '远程链接下载', 'modal title'); ok('E75' in page.locator('#e75Eyebrow').inner_text(), 'eyebrow')
                ok('http/https' in page.locator('#e75Limits').inner_text() and '上限' in page.locator('#e75Limits').inner_text(), 'limits note')
                # 空提交
                if page.locator('#e75Msg').is_visible() or page.locator('#e75Err').is_visible():
                    page.locator('#e75Refresh').click(); page.wait_for_timeout(200)
                # 先触发验证错误：受限地址
                page.locator('#e75Url').fill(f'http://127.0.0.2:{src.port}/file.txt'); page.locator('#e75Add').click()
                page.wait_for_function("() => { const e = document.getElementById('e75Err'); return e && !e.hidden && e.textContent.length > 0 && !window.__E75.state().busy; }", timeout=6000); page.wait_for_timeout(150)
                ok('受限' in page.locator('#e75Err').inner_text() or '拒绝' in page.locator('#e75Err').inner_text(), f'blocked error shown: {page.locator("#e75Err").inner_text()}')
                # 非 http 地址
                page.locator('#e75Url').fill('ftp://example.com/a.zip'); page.locator('#e75Add').click(); page.wait_for_timeout(300)
                page.wait_for_function("() => !window.__E75.state().busy && !document.getElementById('e75Err').hidden && document.getElementById('e75Err').textContent.includes('http/https')", timeout=6000)
                ok('已完成' in page.locator('#e75List').inner_text() and '失败' in page.locator('#e75List').inner_text(), f'list {page.locator("#e75List").inner_text()[:160]}')
                page.screenshot(path=str(SHOTS / 'desktop-remote-list.png'))
            test('UI 入口与校验：侧栏“远程下载”注入一次、模态标题/限制说明、受限地址与 ftp 地址错误提示、既有任务列表显示状态', ui_entry_and_validation)

            def ui_add_cancel_retry_open():
                # 慢速任务：出现进度条 → 取消
                n0 = page.locator('.e75-job').count()
                page.locator('#e75Url').fill(src.base + '/slow'); page.locator('#e75Name').fill('E75-界面慢速.bin'); page.locator('#e75Add').click()
                page.wait_for_function("() => window.__E75.state().jobs.some(j => j.name === 'E75-界面慢速.bin') && !window.__E75.state().busy", timeout=6000)
                page.wait_for_selector('.e75-job[data-status="running"]', timeout=6000); page.wait_for_timeout(550)
                job_el = page.locator('.e75-job', has_text='E75-界面慢速.bin').first
                ok(job_el.locator('.e75-progress i').count() == 1, 'running progress bar visible')
                ok('下载中' in job_el.inner_text(), 'running label'); ok(job_el.locator('[data-e75act="cancel"]').count() == 1, 'cancel button visible')
                page.screenshot(path=str(SHOTS / 'desktop-remote-progress.png'))
                job_el.locator('[data-e75act="cancel"]').click()
                page.wait_for_function("() => window.__E75.state().jobs.some(j => j.name === 'E75-界面慢速.bin' && j.status === 'canceled')", timeout=7000); page.wait_for_timeout(200)
                ok('已取消' in page.locator('.e75-job', has_text='E75-界面慢速.bin').first.inner_text(), 'canceled label')
                # 删除该任务
                page.locator('.e75-job', has_text='E75-界面慢速.bin').first.locator('[data-e75act="remove"]').click()
                page.wait_for_function("() => !window.__E75.state().jobs.some(j => j.name === 'E75-界面慢速.bin')", timeout=6000); page.wait_for_timeout(150)
                # UI 失败→重试成功
                page.locator('#e75Url').fill(src.base + '/flaky?id=ui'); page.locator('#e75Name').fill('E75-界面重试.txt'); page.locator('#e75Add').click()
                page.wait_for_function("() => window.__E75.state().jobs.some(j => j.name === 'E75-界面重试.txt' && j.status === 'failed')", timeout=8000); page.wait_for_timeout(150)
                fail_el = page.locator('.e75-job', has_text='E75-界面重试.txt').first
                ok('失败' in fail_el.inner_text() and fail_el.locator('[data-e75act="retry"]').count() == 1, 'failed card with retry')
                fail_el.locator('[data-e75act="retry"]').click()
                page.wait_for_function("() => window.__E75.state().jobs.some(j => j.name === 'E75-界面重试.txt' && j.status === 'done')", timeout=9000); page.wait_for_timeout(200)
                ok('已完成' in page.locator('.e75-job', has_text='E75-界面重试.txt').first.inner_text(), 'retried done')
                # UI 提交成功下载（重定向）并打开完成文件
                page.locator('#e75Url').fill(src.base + '/redirect'); page.locator('#e75Name').fill('E75-界面完成.txt'); page.locator('#e75Add').click()
                page.wait_for_function("() => window.__E75.state().jobs.some(j => j.name === 'E75-界面完成.txt' && j.status === 'done')", timeout=9000); page.wait_for_timeout(250)
                done_el = page.locator('.e75-job', has_text='E75-界面完成.txt').first
                ok('已完成' in done_el.inner_text(), 'done label'); ok('KB' in done_el.inner_text() or 'B' in done_el.inner_text(), 'size meta shown')
                ok(done_el.locator('[data-e75act="open"]').count() == 1, 'open file button')
                page.screenshot(path=str(SHOTS / 'desktop-remote-done.png'))
                done_el.locator('[data-e75act="open"]').click()
                page.wait_for_function("() => document.getElementById('e75Remote').hidden", timeout=5000)
                page.wait_for_function("() => { const el = document.getElementById('drawerName'); return document.getElementById('content').classList.contains('with-drawer') && el && el.textContent === 'E75-界面完成.txt'; }", timeout=8000)
                page.wait_for_timeout(300)
                ok('E75-界面完成.txt' in page.locator('#drawerName').inner_text(), 'drawer opens downloaded file')
                page.screenshot(path=str(SHOTS / 'desktop-remote-opened.png'))
                # 重新打开能看到列表持久化
                page.locator('#e75RemoteNav').click(); page.wait_for_selector('#e75Remote:not([hidden])', timeout=4000)
                page.wait_for_function("() => window.__E75.state().open && window.__E75.state().jobs.some(j => j.name === 'E75-界面完成.txt' && j.status === 'done')", timeout=6000)
                page.wait_for_timeout(150)
            test('UI 任务闭环：慢速进度条→取消→删除；失败→重试→完成；提交重定向任务→完成→打开文件进入详情抽屉，任务列表持久可见', ui_add_cancel_retry_open)

            def ui_english():
                page.locator('#e75Close').click(); page.wait_for_timeout(150)
                page.locator('#langBtn').click(); page.wait_for_timeout(500)
                ok('Remote fetch' in page.locator('#e75RemoteNav').inner_text(), f'nav EN {page.locator("#e75RemoteNav").inner_text()}')
                page.locator('#e75RemoteNav').click(); page.wait_for_selector('#e75Remote:not([hidden])', timeout=4000)
                page.wait_for_function("() => window.__E75.state().jobs.length >= 2", timeout=5000); page.wait_for_timeout(200)
                eq(page.locator('#e75Title').inner_text(), 'Remote link download', 'title EN'); eq(page.locator('#e75Add').inner_text(), 'Start download', 'add EN'); ok('Remote link download' in page.locator('#e75Foot').inner_text(), 'foot EN')
                ok('Completed' in page.locator('#e75List').inner_text() and 'Failed' in page.locator('#e75List').inner_text(), 'status labels EN')
                page.screenshot(path=str(SHOTS / 'desktop-remote-en.png'))
                page.locator('#e75Close').click(); page.wait_for_timeout(150); page.locator('#langBtn').click(); page.wait_for_timeout(400)
                ok('远程下载' in page.locator('#e75RemoteNav').inner_text(), 'nav restored zh')
            test('英文：入口、模态标题、提交按钮、页脚与状态徽标同步英文，切回中文恢复', ui_english)
            ctx.close()

            def ui_mobile():
                mctx = browser.new_context(viewport={'width':390,'height':844}, is_mobile=True, has_touch=True); add_cookie(mctx, srv.base, admin_cookie); attach_errors(mctx, errors, external, 'mobile', srv.base)
                mp = mctx.new_page(); mp.goto(srv.base + '/', wait_until='domcontentloaded'); mp.wait_for_function("() => window.__E75 && window.YUNSHU_ME && window.__E75.open", timeout=15000); mp.wait_for_timeout(600)
                mp.evaluate("() => window.__E75.open()"); mp.wait_for_selector('#e75Remote:not([hidden])', timeout=4000)
                mp.wait_for_function("() => window.__E75.state().jobs.length >= 2", timeout=6000); mp.wait_for_timeout(250)
                ok(mp.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"), 'mobile no page horizontal overflow')
                card = mp.locator('.e75-card').bounding_box(); ok(card and card['width'] <= 391 and card['x'] >= -1 and card['y'] >= -1 and card['height'] <= 845, f'mobile card fits {card}')
                ok(mp.locator('#e75Url').bounding_box()['x'] + mp.locator('#e75Url').bounding_box()['width'] <= 391, 'url input fits')
                ok(mp.locator('#e75Add').bounding_box()['x'] + mp.locator('#e75Add').bounding_box()['width'] <= 391, 'add btn fits')
                mp.screenshot(path=str(SHOTS / 'mobile-remote.png'))
                mp.locator('#e75Close').tap(); mp.wait_for_function("() => document.getElementById('e75Remote').hidden", timeout=3000)
                mctx.close()
            test('手机 390×844：远程下载全屏模态、URL 输入与提交按钮不溢出、任务列表可读、可关闭', ui_mobile)

        ok(not errors, f'page errors: {errors[:5]}'); ok(not external, f'external requests: {external[:5]}')
    finally:
        try:
            if browser: browser.close()
        except Exception: pass
        srv.stop(); src.stop()
    passed = sum(1 for _, okk, _ in results if okk); print(f'\nE75 {passed}/{len(results)} passed')
    sys.exit(0 if passed == len(results) else 1)
if __name__ == '__main__': main()
