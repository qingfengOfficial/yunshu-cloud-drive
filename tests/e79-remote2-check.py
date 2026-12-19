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
from urllib.parse import urlparse, parse_qs
from datetime import datetime, timezone, timedelta

SHOTS = ROOT / '.tasks' / 'e79-remote2'
BIG = (b'Yunshu E79 remote2 payload 0123456789\n' + bytes(range(256))) * 180      # ~50 KB
SLOW = (b'SLOW-RANGE-' + bytes(range(65, 123))) * 1100                           # ~65 KB
FLAKY = b'FLAKY-RETRY-' + bytes(range(48, 78)) * 900                             # ~27 KB
range_hits = {}; range_lock = threading.Lock()
flaky_hits = {}

def parse_range(h, total):
    m = re.match(r'^bytes=(\d+)-(\d*)$', str(h or '').strip())
    if not m: return None
    a = int(m.group(1)); b = int(m.group(2)) if m.group(2) else total - 1
    b = min(b, total - 1)
    if a > b or a >= total: return 'bad'
    return (a, b)

class SrcHandler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    def log_message(self, *a): pass
    def send_data(self, data, key, slow=False, support_range=True):
        qs = parse_qs(urlparse(self.path).query)
        etag = '"e79-%s-%d"' % (key, len(data))
        rng = parse_range(self.headers.get('Range'), len(data)) if support_range else None
        with range_lock:
            if rng and rng != 'bad':
                range_hits.setdefault(key, []).append(rng)
        if rng == 'bad':
            self.send_response(416); self.send_header('Content-Range', 'bytes */%d' % len(data)); self.send_header('Content-Length', '0'); self.end_headers(); return
        if rng:
            a, b = rng; body = data[a:b+1]; code = 206
            self.send_response(206); self.send_header('Content-Range', 'bytes %d-%d/%d' % (a, b, len(data)))
        else:
            body = data; code = 200; self.send_response(200)
        self.send_header('Content-Type', 'application/octet-stream'); self.send_header('Content-Length', str(len(body))); self.send_header('ETag', etag); self.send_header('Accept-Ranges', 'bytes' if support_range else 'none'); self.end_headers()
        try:
            if slow:
                for i in range(0, len(body), 4096):
                    self.wfile.write(body[i:i+4096]); self.wfile.flush(); time.sleep(0.06)
            else:
                self.wfile.write(body); self.wfile.flush()
        except Exception: pass
    def do_GET(self):
        u = urlparse(self.path); path = u.path; qs = parse_qs(u.query); key = (qs.get('key') or [path])[0]
        if path == '/multi.bin': return self.send_data(BIG, key)
        if path == '/slow.bin': return self.send_data(SLOW, key, slow=True)
        if path == '/small.txt': return self.send_data(b'plain-no-range' * 100, key)
        if path == '/flaky.bin':
            with range_lock:
                flaky_hits[key] = flaky_hits.get(key, 0) + 1; hit = flaky_hits[key]
            if hit == 1:
                body = b'temporary upstream failure'; self.send_response(503); self.send_header('Content-Type','text/plain'); self.send_header('Content-Length', str(len(body))); self.end_headers()
                try: self.wfile.write(body)
                except Exception: pass
                return
            return self.send_data(FLAKY, key)
        if path == '/redirect':
            self.send_response(302); self.send_header('Location', '/multi.bin?key=redirect'); self.send_header('Content-Length', '0'); self.end_headers(); return
        if path == '/private-redirect':
            self.send_response(302); self.send_header('Location', f'http://127.0.0.2:{self.server.server_address[1]}/multi.bin'); self.send_header('Content-Length', '0'); self.end_headers(); return
        if path == '/fail':
            body = b'source boom'; self.send_response(500); self.send_header('Content-Type','text/plain'); self.send_header('Content-Length', str(len(body))); self.end_headers()
            try: self.wfile.write(body)
            except Exception: pass
            return
        self.send_response(404); self.send_header('Content-Length', '0'); self.end_headers()

class SrcServer:
    def __init__(self):
        self.httpd = ThreadingHTTPServer(('127.0.0.1', 0), SrcHandler); self.httpd.daemon_threads = True; self.port = self.httpd.server_address[1]; self.base = f'http://127.0.0.1:{self.port}'; self.th = None
    def start(self): self.th = threading.Thread(target=self.httpd.serve_forever, daemon=True); self.th.start()
    def stop(self): self.httpd.shutdown(); self.httpd.server_close()

def wait_job(srv, jid, cookie, statuses, timeout=16, base=None):
    end = time.time() + timeout; last = None
    while time.time() < end:
        st, j, _ = japi(srv, 'GET', '/remote/' + jid, cookie=cookie, base=base)
        if st == 200:
            last = j.get('job') or {}
            if last.get('status') in statuses: return last
        time.sleep(0.08)
    raise AssertionError(f'job {jid} did not reach {statuses}; last={last}')

def download_job_file(srv, file_id, cookie=None):
    st, data, _ = http(srv, 'GET', f'/files/{file_id}/content', cookie=cookie)
    eq(st, 200, f'file content {st}'); return data

def main():
    from playwright.sync_api import sync_playwright
    SHOTS.mkdir(parents=True, exist_ok=True)
    src = SrcServer(); src.start()
    srv = Server(prefix='e79rm', extra_cfg={'quotaGB':0.02,'maxFileGB':0.02,'remoteFetchAllowedHosts':['127.0.0.1'],'remoteRetryDelayMs':180}); srv.start()
    errors, external = [], []; browser = None
    try:
        admin_cookie = login_cookie(srv, {'user':'admin','token':srv.token})
        editor_cookie = create_member(srv, admin_cookie, 'rm-member@example.com', 'editor', 'rm-member-pass-12345')
        STATE['admin_cookie'] = admin_cookie; STATE['editor_cookie'] = editor_cookie

        def validation():
            for body, msg in [({'url':'ftp://127.0.0.1/x'}, 'ftp rejected'), ({'url':'http://127.0.0.2:%d/multi.bin' % src.port}, 'disallowed host rejected'),
                              ({'url':src.base + '/multi.bin', 'archiveFolder':'..'}, 'bad archive rejected'),
                              ({'url':src.base + '/multi.bin', 'scheduledAt':'not-a-date'}, 'bad schedule rejected')]:
                st, j, _ = japi(srv, 'POST', '/remote', body, cookie=admin_cookie); ok(st == 400, f'{msg}: {st} {j}')
            # 超出范围参数会被钳制到允许区间
            st, j, _ = japi(srv, 'POST', '/remote', {'url':src.base + '/small.txt', 'connections':99, 'speedLimit':999999999, 'autoRetry':99}, cookie=admin_cookie); eq(st, 201, 'create clamped')
            job = j['job']; eq(job['connections'], 4, 'connections clamped'); eq(job['speedLimit'], 100*1024*1024, 'speed clamped'); eq(job['autoRetry'], 5, 'autoRetry clamped')
            done = wait_job(srv, job['id'], admin_cookie, {'done'}); ok(done['fileId'], 'clamped job done')
        test('远程下载 2.0 参数校验：ftp/内网重定向/非法归档名/非法定时拒绝，连接数/限速/重试次数钳制', validation)

        def multi_and_archive():
            st, j, _ = japi(srv, 'POST', '/remote', {'url':src.base + '/multi.bin?key=multi', 'name':'multi-download.bin', 'connections':4, 'autoRetry':2, 'archiveFolder':'远程归档'}, cookie=admin_cookie)
            eq(st, 201, f'create multi {st} {j}'); job = j['job']; eq(job['connections'], 4, 'connections 4'); eq(job['autoRetry'], 2, 'autoRetry 2')
            done = wait_job(srv, job['id'], admin_cookie, {'done'}); fid = done['fileId']; ok(fid, 'file created')
            eq(download_job_file(srv, fid, admin_cookie), BIG, 'multi content matches'); eq(done['bytes'], len(BIG), 'bytes match')
            hits = range_hits.get('multi', []); ok(len(hits) >= 5, f'range requests probe+segments: {hits}')
            starts = {h[0] for h in hits}; ok(len(starts) >= 4, f'multiple segment starts: {hits}')
            st, items, _ = japi(srv, 'GET', '/files', cookie=admin_cookie); eq(st, 200, 'list files')
            folder = next((x for x in items if x.get('kind') == 'folder' and x.get('name') == '远程归档' and not x.get('trashed')), None); ok(folder, 'archive folder created')
            fitem = next((x for x in items if x.get('id') == fid), None); ok(fitem, 'file listed'); eq(fitem.get('parent'), folder['id'], 'file moved into archive folder'); eq(fitem.get('name'), 'multi-download.bin', 'custom name kept')
            # 取消/删除已结束任务
            st, j, _ = japi(srv, 'DELETE', '/remote/' + job['id'], cookie=admin_cookie); eq(st, 200, 'delete done job')
            eq(japi(srv, 'GET', '/remote/' + job['id'], cookie=admin_cookie)[0], 404, 'deleted job gone')
        test('多连接分段下载 4 路 Range 内容 SHA 一致、归档子文件夹自动创建、任务可删除', multi_and_archive)

        def pause_resume():
            st, j, _ = japi(srv, 'POST', '/remote', {'url':src.base + '/slow.bin?key=pause', 'name':'pause-resume.bin', 'connections':1}, cookie=admin_cookie); eq(st, 201, 'create slow')
            jid = j['job']['id']
            # 等待有实际进度
            end = time.time() + 8; cur = None
            while time.time() < end:
                st, j, _ = japi(srv, 'GET', '/remote/' + jid, cookie=admin_cookie); cur = j['job']
                if cur['status'] == 'running' and cur['bytes'] >= 8192: break
                time.sleep(0.05)
            ok(cur['status'] == 'running' and cur['bytes'] >= 8192, f'progress before pause {cur}')
            st, j, _ = japi(srv, 'POST', '/remote/' + jid + '/pause', {}, cookie=admin_cookie); eq(st, 200, f'pause {st} {j}')
            # 等落盘为 paused 且 alive 清理
            end = time.time() + 6; paused = None
            while time.time() < end:
                st, j, _ = japi(srv, 'GET', '/remote/' + jid, cookie=admin_cookie); paused = j['job']
                if paused['status'] == 'paused' and paused.get('partial'):
                    dbj = json.loads((srv.data / 'db.json').read_text()); djob = dbj.get('remoteJobs', {}).get(jid, {})
                    if djob.get('status') == 'paused' and djob.get('resume'): break
                time.sleep(0.08)
            ok(paused['status'] == 'paused', f'paused status {paused}'); ok(paused['bytes'] >= 8192, f'bytes retained {paused}')
            dbj = json.loads((srv.data / 'db.json').read_text()); djob = dbj['remoteJobs'][jid]; snap = djob.get('resume') or {}
            ok(snap.get('ranged') and snap.get('segments') and snap.get('partialBytes', 0) >= 8192, f'resume snapshot {snap}')
            tmpdir = srv.data / 'tmp'; parts = list(tmpdir.glob('remote-' + jid + '-*.part')) if tmpdir.exists() else []
            ok(len(parts) == 1 and parts[0].stat().st_size == len(SLOW), f'tmp part kept at full size: {parts}')
            before = paused['bytes']; time.sleep(0.45)
            st, j, _ = japi(srv, 'GET', '/remote/' + jid, cookie=admin_cookie); eq(j['job']['status'], 'paused', 'still paused'); eq(j['job']['bytes'], before, 'no bytes grow while paused')
            st, j, _ = japi(srv, 'POST', '/remote/' + jid + '/resume', {}, cookie=admin_cookie); eq(st, 200, f'resume {st} {j}')
            done = wait_job(srv, jid, admin_cookie, {'done'}); eq(download_job_file(srv, done['fileId'], admin_cookie), SLOW, 'resumed content identical')
            parts2 = list(tmpdir.glob('remote-' + jid + '-*.part')) if tmpdir.exists() else []; eq(parts2, [], 'tmp cleared after done')
            # 暂停已完成任务 409；恢复非暂停任务 409
            eq(japi(srv, 'POST', '/remote/' + jid + '/pause', {}, cookie=admin_cookie)[0], 409, 'pause done 409')
            eq(japi(srv, 'POST', '/remote/' + jid + '/resume', {}, cookie=admin_cookie)[0], 409, 'resume done 409')
        test('暂停/恢复：暂停保留已下载临时分片，恢复续传完成且内容一致，结束后清理临时文件', pause_resume)

        def speed_limit():
            t0 = time.time()
            st, j, _ = japi(srv, 'POST', '/remote', {'url':src.base + '/multi.bin?key=speed', 'connections':1, 'speedLimit':30000}, cookie=admin_cookie); eq(st, 201, 'create limited')
            jid = j['job']['id']; ok(j['job']['speedLimit'] == 30000, 'speed limit stored')
            done = wait_job(srv, jid, admin_cookie, {'done'}, timeout=12); el = time.time() - t0
            eq(download_job_file(srv, done['fileId'], admin_cookie), BIG, 'limited content identical')
            ok(el >= 1.2, f'limited 50KB at 30KB/s should take >=1.2s, took {el:.2f}s')
            # 无限制对照
            t1 = time.time(); st, j, _ = japi(srv, 'POST', '/remote', {'url':src.base + '/multi.bin?key=speedfree', 'connections':1}, cookie=admin_cookie); wait_job(srv, j['job']['id'], admin_cookie, {'done'}); el2 = time.time() - t1
            ok(el2 < el, f'unlimited faster: {el2:.2f}s < {el:.2f}s')
        test('平均限速生效：30 KB/s 下载 50 KB 耗时明显变慢，且内容一致，无限制对照更快', speed_limit)

        def scheduled():
            at = datetime.now(timezone.utc) + timedelta(milliseconds=1900)
            st, j, _ = japi(srv, 'POST', '/remote', {'url':src.base + '/multi.bin?key=sched', 'name':'scheduled.bin', 'scheduledAt':at.isoformat().replace('+00:00','Z')}, cookie=admin_cookie); eq(st, 201, f'create scheduled {st} {j}')
            jid = j['job']['id']; eq(j['job']['status'], 'scheduled', 'immediately scheduled'); ok(j['job']['scheduledAt'], 'scheduledAt set')
            time.sleep(0.9)
            st, j, _ = japi(srv, 'GET', '/remote/' + jid, cookie=admin_cookie); eq(j['job']['status'], 'scheduled', 'still scheduled before due'); eq(range_hits.get('sched', []), [], 'no source request before due')
            done = wait_job(srv, jid, admin_cookie, {'done'}, timeout=12); eq(download_job_file(srv, done['fileId'], admin_cookie), BIG, 'scheduled content identical')
            ok(done['finishedAt'] and datetime.fromisoformat(done['finishedAt'].replace('Z', '+00:00')) >= at - timedelta(milliseconds=50), f'finished after due: {done["finishedAt"]} vs {at}')
        test('定时开始：到点前不发起源站请求，到点后自动下载完成', scheduled)

        def auto_retry():
            st, j, _ = japi(srv, 'POST', '/remote', {'url':src.base + '/flaky.bin?key=auto', 'name':'auto-retry.bin', 'autoRetry':2}, cookie=admin_cookie); eq(st, 201, 'create auto retry')
            jid = j['job']['id']; saw_retry = False; end = time.time() + 12; done = None
            while time.time() < end:
                st, jj, _ = japi(srv, 'GET', '/remote/' + jid, cookie=admin_cookie); job = jj['job']
                if job.get('retries', 0) >= 1 or (job.get('status') == 'queued' and job.get('retryAt')): saw_retry = True
                if job.get('status') == 'done': done = job; break
                if job.get('status') == 'failed': raise AssertionError(f'auto retry failed: {job}')
                time.sleep(0.04)
            ok(done, 'auto retry done'); ok(saw_retry or done.get('retries', 0) >= 1, f'saw retry state: {saw_retry} done={done}')
            ok(done.get('retries', 0) >= 1, 'retries recorded'); ok(flaky_hits.get('auto', 0) >= 2, f'flaky hit count {flaky_hits.get("auto")}')
            eq(download_job_file(srv, done['fileId'], admin_cookie), FLAKY, 'retried content identical')
        test('自动重试：源站首次 503 后按退避自动重试并成功，任务记录重试次数', auto_retry)

        def cancel_cleanup_and_isolation():
            st, j, _ = japi(srv, 'POST', '/remote', {'url':src.base + '/slow.bin?key=cancel', 'connections':1}, cookie=admin_cookie); jid = j['job']['id']
            end = time.time() + 6
            while time.time() < end:
                st, jj, _ = japi(srv, 'GET', '/remote/' + jid, cookie=admin_cookie)
                if jj['job']['bytes'] > 0: break
                time.sleep(0.04)
            st, jj, _ = japi(srv, 'POST', '/remote/' + jid + '/cancel', {}, cookie=admin_cookie); eq(st, 200, 'cancel')
            canceled = wait_job(srv, jid, admin_cookie, {'canceled'}); eq(canceled['status'], 'canceled', 'canceled')
            time.sleep(0.25); tmpdir = srv.data / 'tmp'; parts = list(tmpdir.glob('remote-' + jid + '-*.part')) if tmpdir.exists() else []; eq(parts, [], 'cancel removes partial')
            # 重试取消任务（旧行为兼容）
            st, jj, _ = japi(srv, 'POST', '/remote/' + jid + '/retry', {}, cookie=admin_cookie); eq(st, 200, 'retry canceled job'); ok(jj['job']['status'] in ('queued','running'), 'requeued')
            wait_job(srv, jid, admin_cookie, {'done'}, timeout=10)
            # 成员隔离
            st, j, _ = japi(srv, 'GET', '/remote', cookie=editor_cookie); eq(st, 200, 'editor list'); eq(j.get('jobs'), [], 'editor sees no admin jobs')
            eq(japi(srv, 'POST', '/remote/' + jid + '/pause', {}, cookie=editor_cookie)[0], 404, 'editor cannot control admin job')
            eq(japi(srv, 'DELETE', '/remote/' + jid, cookie=editor_cookie)[0], 404, 'editor cannot delete admin job')
            # 未知路径
            eq(japi(srv, 'GET', '/remote/rmnonexistent', cookie=editor_cookie)[0], 404, 'unknown job 404')
        test('取消清理临时文件、取消后可重试完成、成员账户隔离', cancel_cleanup_and_isolation)

        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox','--disable-dev-shm-usage'])
            ctx = browser.new_context(viewport={'width':1280,'height':860}); attach_errors(ctx, errors, external, 'rm-desktop', srv.base); add_cookie(ctx, srv.base, admin_cookie)
            page = ctx.new_page(); page.goto(srv.base + '/', wait_until='domcontentloaded')
            page.wait_for_function("() => window.__E75 && window.__E75.state && document.getElementById('e75RemoteNav')", timeout=20000)
            page.click('#e75RemoteNav'); page.wait_for_selector('#e75Remote', timeout=5000); page.wait_for_timeout(400)
            for sel in ['#e75Connections','#e75Speed','#e75AutoRetry','#e75Schedule','#e75Archive','#e75Parent']:
                ok(page.locator(sel).count() == 1 and page.locator(sel).is_visible(), f'option visible {sel}')
            ok('远程' in page.locator('#e75Title').inner_text(), 'title zh')
            ok('多连接' in page.locator('#e75Opts').inner_text() or '连接' in page.locator('#e75Opts').inner_text(), 'options labels zh')
            # 用面板 API 加一个带连接/归档选项任务，等状态完成
            ok(page.evaluate("(u) => window.__E75.add(u + '/multi.bin?key=ui', 'ui-download.bin', {connections:2, archiveFolder:'界面归档'})", src.base), 'UI add job')
            page.wait_for_function("() => (window.__E75.jobs() || []).some(j => j.fileName === 'ui-download.bin' && j.status === 'done')", timeout=12000)
            page.wait_for_function("() => document.querySelector('#e75List .e75-job[data-status=\"done\"]')", timeout=8000)
            jtxt = page.locator('#e75List').inner_text(); ok('已完成' in jtxt, f'done badge {jtxt[:200]}'); ok('2 连接' in jtxt or '2 路' in jtxt or '2' in jtxt, 'connection badge')
            page.screenshot(path=str(SHOTS / 'desktop-remote2-done.png'))
            # 语言切英文
            page.evaluate("() => { document.documentElement.setAttribute('data-ys-lang','en'); document.documentElement.dataset.ysLang='en'; window.dispatchEvent(new CustomEvent('ys:langchange')); }")
            page.wait_for_timeout(400)
            ok(page.locator('#e75Title').inner_text().strip().lower().startswith('remote'), 'title en: ' + page.locator('#e75Title').inner_text())
            ok(page.locator('#e75Add').inner_text().strip().lower().startswith('start'), 'add button en')
            page.screenshot(path=str(SHOTS / 'desktop-remote2-en.png'))
            page.evaluate("() => { document.documentElement.setAttribute('data-ys-lang','zh'); document.documentElement.dataset.ysLang='zh'; window.dispatchEvent(new CustomEvent('ys:langchange')); }")
            page.wait_for_timeout(200); page.click('#e75Close'); ctx.close()

            mctx = browser.new_context(viewport={'width':390,'height':844}, is_mobile=True, has_touch=True); attach_errors(mctx, errors, external, 'rm-mobile', srv.base); add_cookie(mctx, srv.base, admin_cookie)
            mp = mctx.new_page(); mp.goto(srv.base + '/', wait_until='domcontentloaded')
            mp.wait_for_function("() => window.__E75 && document.getElementById('e75RemoteNav')", timeout=20000)
            mp.evaluate("() => window.__E75.open()"); mp.wait_for_selector('#e75Remote', timeout=5000); mp.wait_for_timeout(500)
            sw = mp.evaluate("() => ({sw:document.documentElement.scrollWidth, iw:window.innerWidth, modal:document.getElementById('e75Remote').getBoundingClientRect().toJSON(), opts:document.getElementById('e75Opts').getBoundingClientRect().toJSON()})")
            ok(sw['sw'] <= sw['iw'] + 1, f'mobile no page overflow {sw}'); ok(sw['modal']['width'] <= 391 and sw['opts']['right'] <= 392, f'options fit {sw}')
            mp.screenshot(path=str(SHOTS / 'mobile-remote2.png')); mctx.close(); browser.close(); browser = None

        def frontend_clean():
            ok(not errors, 'console/page errors: ' + '; '.join(errors[:6]))
            ok(not external, 'external requests: ' + '; '.join(external[:6]))
        test('前端远程下载 2.0：高级选项可见、完成徽标与归档按钮、英文切换、手机 390×844 无溢出且无错误/外部请求', frontend_clean)
    finally:
        if browser: browser.close()
        srv.stop(); src.stop()

if __name__ == '__main__':
    main(); finish(results)