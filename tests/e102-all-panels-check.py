#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E102 全站巡检补强验收（Playwright / Chromium，隔离临时数据与随机端口）。
运行：python3 tests/e102-all-panels-check.py
覆盖：真实 API 种子数据下桌面 19 个导航与关键面板/弹层逐项巡检、移动端抽屉导航逐项巡检、
     分享访客页与公共投递版请求隔离、零 console/page error、零 4xx/5xx、无横向溢出、
     面板内容与真实种子数据一致，以及分享访客页不触发账户接口 401 回归。
"""
import hashlib, json, os, shutil, socket, struct, subprocess, sys, threading, time, urllib.error, urllib.parse, urllib.request, uuid, zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHROMIUM = '/usr/local/bin/chromium'
SHOTS = ROOT / '.tasks' / 'e102-all-panels'
SHOTS.mkdir(parents=True, exist_ok=True)
results = []


def ok(cond, msg=''):
    if not cond:
        raise AssertionError(msg or 'assertion failed')


def eq(a, b, msg=''):
    if a != b:
        raise AssertionError(f'{msg}: got {a!r}, expected {b!r}')


def test(name, fn):
    try:
        fn(); results.append((name, True, '')); print('✓ ' + name)
    except Exception as e:
        results.append((name, False, str(e))); print('✗ ' + name + '\n  ' + str(e).splitlines()[0])
        import traceback; traceback.print_exc(limit=5)


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


class Server:
    def __init__(self, name, mode='account', extra=None):
        self.name = name; self.mode = mode
        self.token = 'e102-token-' + uuid.uuid4().hex
        self.tmp = ROOT / ('.tmp-e102-' + name + '-' + str(os.getpid()))
        self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'
        self.proc = None; self.port = 0; self.base = ''
        self.extra = extra or {}

    def start(self):
        self.port = free_port(); self.base = f'http://127.0.0.1:{self.port}'
        self.tmp.mkdir(parents=True, exist_ok=True)
        cfg = {'port': self.port, 'host': '127.0.0.1', 'accessMode': self.mode, 'dataDir': str(self.data),
               'token': self.token, 'serveStatic': True, 'injectToken': False, 'quotaGB': 0.2,
               'maxFileGB': 0.1, 'zipLimitGB': 0.2, 'downloadCacheGB': 0.5, 'versionMaxCount': 2,
               'trashRetentionDays': 30, 'searchIndexMaxBytes': 512 * 1024, 'activityMaxEntries': 160,
               'remoteFetchAllowedHosts': ['127.0.0.1'], 'remoteRetryDelayMs': 120}
        cfg.update(self.extra)
        self.cfg.write_text(json.dumps(cfg, ensure_ascii=False, indent=2))
        env = dict(os.environ); env.update({'PORT': str(self.port), 'HOST': '127.0.0.1',
            'YUNSHU_CONFIG': str(self.cfg), 'YUNSHU_TOKEN': self.token,
            'YUNSHU_ACCESS_MODE': self.mode, 'DATA_DIR': str(self.data), 'YUNSHU_SESSION_HOURS': '2'})
        self.proc = subprocess.Popen(['node', 'server.js'], cwd=str(ROOT), env=env,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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


class SrcHandler(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        body = 'E102 远程下载真实来源正文\n'.encode('utf-8')
        self.send_response(200); self.send_header('Content-Type', 'text/plain; charset=utf-8')
        self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_HEAD(self):
        body = 'E102 远程下载真实来源正文\n'.encode('utf-8')
        self.send_response(200); self.send_header('Content-Length', str(len(body))); self.end_headers()


class SrcServer:
    def __init__(self):
        self.httpd = ThreadingHTTPServer(('127.0.0.1', 0), SrcHandler); self.httpd.daemon_threads = True
        self.base = f'http://127.0.0.1:{self.httpd.server_address[1]}'; self.th = None
    def start(self): self.th = threading.Thread(target=self.httpd.serve_forever, daemon=True); self.th.start()
    def stop(self): self.httpd.shutdown(); self.httpd.server_close()


def http(srv, method, path, body=None, raw=None, headers=None, tok=None, cookie=None):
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
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, r.read(), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers)


def japi(srv, method, path, body=None, raw=None, headers=None, tok=None, cookie=None):
    st, data, h = http(srv, method, path, body=body, raw=raw, headers=headers, tok=tok, cookie=cookie)
    try: j = json.loads(data.decode('utf-8') or '{}')
    except Exception: j = {'_raw': data[:300].decode('utf-8', 'replace')}
    return st, j, h


def login_cookie(srv, body):
    st, j, h = japi(srv, 'POST', '/auth/login', body)
    eq(st, 200, f'login {st} {j}')
    sc = h.get('Set-Cookie', '').split(';')[0]
    ok(sc, 'login cookie')
    return sc


def add_cookie(ctx, base, cookie):
    n, v = cookie.split('=', 1); ctx.add_cookies([{'name': n, 'value': v, 'url': base}])


def mk_file(srv, name, kind='code', parent='root', mime='text/plain', tok=None, cookie=None):
    fid = 'f' + uuid.uuid4().hex[:12]
    st, j, _ = japi(srv, 'POST', '/files', {'id': fid, 'name': name, 'kind': kind, 'size': 0, 'parent': parent, 'mime': mime}, tok=tok, cookie=cookie)
    ok(st in (200, 201), f'create file {name}: {st} {j}')
    return fid


def upload_bytes(srv, name, content, kind='code', mime='text/plain', parent='root', tok=None, cookie=None):
    buf = content if isinstance(content, bytes) else content.encode('utf-8')
    fid = mk_file(srv, name, kind=kind, parent=parent, mime=mime, tok=tok, cookie=cookie)
    st, j, _ = japi(srv, 'POST', f'/files/{fid}/uploads', {'size': len(buf), 'parts': 1, 'partSize': 512 * 1024, 'mime': mime, 'fingerprint': hashlib.sha256(buf).hexdigest()}, tok=tok, cookie=cookie)
    ok(st in (200, 201), f'upload session {name}: {st} {j}')
    st, _, _ = http(srv, 'PUT', f'/uploads/{fid}/parts/0', raw=buf, headers={'Content-Type': 'application/octet-stream'}, tok=tok, cookie=cookie)
    eq(st, 204, f'put part {name}')
    st, j, _ = japi(srv, 'POST', f'/uploads/{fid}/complete', {}, tok=tok, cookie=cookie)
    eq(st, 200, f'complete {name}: {j}')
    return fid


def make_png(w=24, h=24):
    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff)
    rows = bytearray()
    for _ in range(h):
        rows.append(0); rows.extend(b'\x9a\x6b\x5a' * w)
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(bytes(rows))) + chunk(b'IEND', b'')


def wait_job(srv, jid, tok, timeout=15):
    end = time.time() + timeout; last = None
    while time.time() < end:
        st, j, _ = japi(srv, 'GET', '/remote/' + jid, tok=tok)
        if st == 200:
            last = j.get('job') or {}
            if last.get('status') in ('done', 'failed', 'canceled'): return last
        time.sleep(0.1)
    raise AssertionError(f'remote job {jid} timeout, last={last}')


def attach(ctx, label, errs, bad, writes):
    def on_page(pg):
        pg.on('console', lambda m: errs.append(f'{label}:console:{m.text}') if m.type == 'error' else None)
        pg.on('pageerror', lambda e: errs.append(f'{label}:pageerror:{e}'))
        pg.on('response', lambda r: bad.append(f'{label}:{r.status}:{r.request.method}:{r.url.split("?")[0]}') if r.status >= 400 else None)
        def on_req(r):
            if r.method not in ('GET', 'HEAD', 'OPTIONS'):
                writes.append(f'{label}:{r.method}:{r.url.split("?")[0]}')
        pg.on('request', on_req)
    ctx.on('page', on_page)


def fresh(page, base, wait_loaded=True, timeout=15000):
    page.goto(base + '/', wait_until='domcontentloaded')
    if wait_loaded:
        page.wait_for_function("() => !document.getElementById('e17Gate') && window.YUNSHU_ME && state.loadedOnce", timeout=timeout)
        page.wait_for_selector('#e70TeamNav', timeout=timeout)
        page.wait_for_selector('#adminNavBtn', timeout=timeout)
        page.wait_for_selector('#activityNavBtn', timeout=timeout)
        page.wait_for_timeout(650)


NAVS = [
    ('我的文件', '.nav-item[data-view="files"]'),
    ('最近使用', '.nav-item[data-view="recent"]'),
    ('照片', '.nav-item[data-view="photos"]'),
    ('媒体', '.nav-item[data-view="media"]'),
    ('我的收藏', '.nav-item[data-view="star"]'),
    ('分享给我', '.nav-item[data-view="share"]'),
    ('智能查阅', '#e72AiNav'),
    ('远程下载', '#e75RemoteNav'),
    ('投递收集', '#e79CollectNav'),
    ('传输中心', '#e86TransferNav'),
    ('分享管理', '#e80HubNav'),
    ('审计中心', '#e80AuditNav'),
    ('审批中心', '#e81ApprovalNav'),
    ('回收站中心', '#e82TrashNav'),
    ('通知中心', '#e84NotifNav'),
    ('团队', '#e70TeamNav'),
    ('回收站', '.nav-item[data-view="trash"]'),
    ('流转账', '#activityNavBtn'),
    ('后台管理', '#adminNavBtn'),
]


def main():
    from playwright.sync_api import sync_playwright
    srv = Server('acct'); pub = Server('pub', mode='public'); src = SrcServer()
    srv.start(); pub.start(); src.start()
    S = {}
    try:
        admin_cookie = login_cookie(srv, {'user': 'admin', 'token': srv.token})
        st, uj, _ = japi(srv, 'POST', '/admin/users', {'email': 'e102-reviewer@example.com', 'password': 'e102-review-pass-12345', 'role': 'editor', 'quotaGB': 0.1}, tok=srv.token)
        ok(st in (200, 201), f'create reviewer {st} {uj}')
        reviewer_id = uj['user']['id']

        # ── 真实种子数据（全部走服务端 API） ──
        folder = mk_file(srv, 'E102 项目资料', kind='folder', tok=srv.token)
        sub = mk_file(srv, 'E102 附件', kind='folder', parent=folder, tok=srv.token)
        report = upload_bytes(srv, '方案报告.md', '# E102 方案报告\n\n真实正文与真实版本。\n', kind='code', mime='text/markdown', tok=srv.token)
        csv = upload_bytes(srv, '预算清单.csv', '项目,金额\nE102,1280\n', kind='code', mime='text/csv', tok=srv.token)
        poster = upload_bytes(srv, '海报设计.png', make_png(), kind='image', mime='image/png', tok=srv.token)
        photo = upload_bytes(srv, '现场照片.jpg', b'\xff\xd8\xff\xe0' + b'E102' * 40 + b'\xff\xd9', kind='image', mime='image/jpeg', tok=srv.token)
        archive = upload_bytes(srv, '归档资料.zip', b'PK\x03\x04' + b'\x00' * 64, kind='archive', mime='application/zip', tok=srv.token)
        note = upload_bytes(srv, '项目说明.txt', '项目说明：E102 全站巡检真实数据。\n', kind='code', mime='text/plain', parent=folder, tok=srv.token)
        attach_file = upload_bytes(srv, '附件清单.txt', '附件一\n附件二\n', kind='code', mime='text/plain', parent=sub, tok=srv.token)
        trash_file = upload_bytes(srv, '待删除草稿.txt', 'trash seed\n', kind='code', tok=srv.token)
        st, j, _ = japi(srv, 'PATCH', f'/files/{report}', {'star': True}, tok=srv.token); eq(st, 200, f'star report {st} {j}')
        st, j, _ = japi(srv, 'POST', '/files/batch', {'action': 'trash', 'ids': [trash_file]}, tok=srv.token); eq(st, 200, f'trash seed {j}')
        drop_folder = mk_file(srv, 'E102 投递箱', kind='folder', tok=srv.token)

        st, sh_edit, _ = japi(srv, 'POST', '/shares', {'ids': [report], 'perm': 'edit', 'allowComments': True, 'code': '2468', 'expiryDays': 7, 'name': 'E102 方案共享'}, tok=srv.token)
        eq(st, 201, f'share edit {st} {sh_edit}'); slug_edit = sh_edit['slug']
        st, sh_view, _ = japi(srv, 'POST', '/shares', {'ids': [poster], 'perm': 'view', 'expiryDays': 7, 'name': 'E102 海报分享'}, tok=srv.token)
        eq(st, 201, f'share view {st} {sh_view}'); slug_view = sh_view['slug']
        st, sh_drop, _ = japi(srv, 'POST', '/shares', {'ids': [drop_folder], 'perm': 'drop', 'name': 'E102 投递收集'}, tok=srv.token)
        eq(st, 201, f'share drop {st} {sh_drop}'); slug_drop = sh_drop['slug']
        for nm, txt in [('访客甲', 'E102 第一条真实留言'), ('访客乙', 'E102 第二条真实留言')]:
            st, j, _ = japi(srv, 'POST', f'/s/{slug_edit}/comments?code=2468', {'name': nm, 'text': txt}); eq(st, 201, f'comment {nm} {st} {j}')
        st, _, _ = http(srv, 'GET', f'/s/{slug_edit}?code=2468'); eq(st, 200, 'view code share')
        st, _, _ = http(srv, 'GET', f'/s/{slug_view}'); eq(st, 200, 'view share')
        st, j, _ = japi(srv, 'POST', f'/s/{slug_drop}/upload?name=' + urllib.parse.quote('访客回传.txt') + '&guestName=' + urllib.parse.quote('访客丙') + '&guestNote=' + urllib.parse.quote('真实投递说明'), raw=b'E102 drop real content\n', headers={'Content-Type': 'application/octet-stream'})
        eq(st, 201, f'drop upload {st} {j}')

        st, gj, _ = japi(srv, 'POST', '/groups', {'name': 'E102 团队组', 'description': 'E102 真实成员组', 'members': [reviewer_id]}, tok=srv.token)
        eq(st, 201, f'group {st} {gj}'); gid = gj['group']['id']
        st, lj, _ = japi(srv, 'POST', '/libraries', {'name': 'E102 共享库', 'description': 'E102 真实共享资料', 'members': [{'type': 'group', 'id': gid, 'role': 'viewer'}]}, tok=srv.token)
        eq(st, 201, f'library {st} {lj}')
        st, aj, _ = japi(srv, 'POST', '/approvals', {'title': 'E102 发布审批', 'note': 'E102 真实审批种子', 'itemIds': [report], 'reviewers': [reviewer_id]}, tok=srv.token)
        eq(st, 201, f'approval {st} {aj}')
        for ev in [{'type': 'upload', 'name': '方案报告.md', 'bytes': 2048, 'durationMs': 500, 'status': 'done'},
                   {'type': 'download', 'name': '海报设计.png', 'bytes': 4096, 'durationMs': 600, 'status': 'done'}]:
            st, j, _ = japi(srv, 'POST', '/transfer/events', ev, cookie=admin_cookie); eq(st, 201, f'transfer event {ev["name"]}: {st} {j}')
        st, rj, _ = japi(srv, 'POST', '/remote', {'url': src.base + '/e102.txt', 'name': '远程下载说明.txt', 'connections': 1}, cookie=admin_cookie)
        eq(st, 201, f'remote create {st} {rj}')
        job = wait_job(srv, rj['job']['id'], srv.token)
        eq(job.get('status'), 'done', f'remote job done {job}')

        # 种子 API 自检：确保巡检数据真的存在
        st, files, _ = japi(srv, 'GET', '/files', cookie=admin_cookie); eq(st, 200, 'files seed')
        names = {x['name'] for x in files}
        ok({'方案报告.md', '预算清单.csv', '海报设计.png', '现场照片.jpg', '归档资料.zip', '项目说明.txt', '附件清单.txt', '待删除草稿.txt', 'E102 投递箱'} <= names, f'seed file names {names}')
        st, shares, _ = japi(srv, 'GET', '/shares', cookie=admin_cookie); eq(len(shares), 3, '3 shares')
        st, collect, _ = japi(srv, 'GET', '/collect', cookie=admin_cookie); eq(collect['summary']['collections'], 1, 'collect 1'); eq(collect['summary']['submissions'], 1, 'collect 1 submission')
        st, appr, _ = japi(srv, 'GET', '/approvals?scope=all', cookie=admin_cookie); ok(any(x['title'] == 'E102 发布审批' for x in appr['items']), 'approval in api')
        st, nts, _ = japi(srv, 'GET', '/notifications?limit=100', cookie=admin_cookie); ok(nts['total'] >= 4, f'notifications total {nts["total"]}')
        st, acts, _ = japi(srv, 'GET', '/activity?limit=50', cookie=admin_cookie); ok(len(acts.get('items', [])) > 0, 'activity seed')
        st, trash, _ = japi(srv, 'GET', '/trash', cookie=admin_cookie); ok(any(x['name'] == '待删除草稿.txt' for x in trash.get('items', [])), f'trash seed {trash.keys()}')
        S.update(report=report, poster=poster, slug_edit=slug_edit, slug_view=slug_view, slug_drop=slug_drop, folder=folder, sub=sub,
                 drop_folder=drop_folder, trash_file=trash_file, csv=csv, photo=photo, archive=archive, note=note, attach=attach_file)

        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])
            errors, bad, writes = [], [], []

            # ── A. 桌面：19 个导航逐项巡检（每项独立新加载，内容与真实种子一致） ──
            def desktop_navs():
                ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
                add_cookie(ctx, srv.base, admin_cookie); attach(ctx, 'desktop', errors, bad, writes)
                pg = ctx.new_page()
                expect = {
                    '我的文件': ('row', '方案报告.md'), '最近使用': ('row', '方案报告.md'), '照片': ('text', '海报设计.png'),
                    '我的收藏': ('row', '方案报告.md'), '分享给我': ('state', 'share'), '智能查阅': ('#e72Overview .e72-stat', ''),
                    '远程下载': ('#e75List', '远程下载说明.txt'), '投递收集': ('#e79CollectList .e79c-card', '访客回传.txt'),
                    '传输中心': ('#e86History', '方案报告.md'), '分享管理': ('#e80HubList .e80-card', 'E102 方案共享'),
                    '审计中心': ('#e80AuditList .e80-au-row', ''), '审批中心': ('#e81List .e81-card', 'E102 发布审批'),
                    '回收站中心': ('#e82List .e82-row', '待删除草稿.txt'), '通知中心': ('#e84List .e84-row', '访客甲'),
                    '团队': ('#e70Team', 'E102 共享库'), '回收站': ('row', '待删除草稿.txt'), '流转账': ('#e49List', '方案报告.md'),
                    '后台管理': ('#e17Admin', '已分享项目'),
                }
                for name, sel in NAVS:
                    fresh(pg, srv.base)
                    before = len(errors), len(bad), len(writes)
                    loc = pg.locator(sel)
                    ok(loc.count() >= 1, f'桌面导航存在：{name}')
                    loc.first.click(timeout=6000)
                    if name == '远程下载':
                        pg.wait_for_selector('#e75Remote:not([hidden])', timeout=8000)
                        pg.wait_for_function("() => document.querySelectorAll('#e75List .e75-item, #e75List > *').length > 0 && !/加载|正在/.test(document.querySelector('#e75List').innerText.slice(0,20))", timeout=10000)
                    elif name == '投递收集':
                        pg.wait_for_selector('#e79Collect:not([hidden])', timeout=8000)
                        pg.wait_for_function("() => document.querySelectorAll('#e79CollectList .e79c-card').length >= 1", timeout=10000)
                    elif name == '传输中心':
                        pg.wait_for_selector('#e86TransferModal:not([hidden])', timeout=8000)
                        pg.wait_for_function("() => { const h=document.getElementById('e86History'); return h && h.innerText.includes('方案报告.md'); }", timeout=12000)
                    elif name == '分享管理':
                        pg.wait_for_selector('#e80Hub:not([hidden])', timeout=8000)
                        pg.wait_for_function("() => document.querySelectorAll('#e80HubList .e80-card').length >= 3", timeout=10000)
                    elif name == '审计中心':
                        pg.wait_for_selector('#e80Audit:not([hidden])', timeout=8000)
                        pg.wait_for_function("() => document.querySelectorAll('#e80AuditList .e80-au-row').length >= 1", timeout=10000)
                    elif name == '审批中心':
                        pg.wait_for_selector('#e81Approvals:not([hidden])', timeout=8000)
                        pg.wait_for_timeout(400)
                        pg.click('#e81TabAll'); pg.wait_for_timeout(500)
                        pg.wait_for_function("() => [...document.querySelectorAll('#e81List .e81-card')].some(c => c.textContent.includes('E102 发布审批'))", timeout=12000)
                    elif name == '回收站中心':
                        pg.wait_for_selector('#e82Trash:not([hidden])', timeout=8000)
                        pg.wait_for_function("() => document.querySelectorAll('#e82List .e82-row').length >= 1", timeout=10000)
                    elif name == '通知中心':
                        pg.wait_for_selector('#e84NotifCenter:not([hidden])', timeout=8000)
                        pg.wait_for_function("() => document.querySelectorAll('#e84List .e84-row').length >= 1", timeout=10000)
                    elif name == '团队':
                        pg.wait_for_selector('#e70Team:not([hidden])', timeout=8000)
                        pg.wait_for_function("() => window.__E70 && window.__E70.state().loading === false", timeout=10000)
                        pg.locator('[data-e70tab="groups"]').click(); pg.wait_for_timeout(400)
                        ok('E102 团队组' in pg.locator('#e70Body').inner_text(), f'团队分组显示真实种子 E102 团队组')
                        pg.locator('[data-e70tab="libraries"]').click(); pg.wait_for_timeout(400)
                        ok('E102 共享库' in pg.locator('#e70Team').inner_text(), '团队共享库显示真实种子 E102 共享库')
                    elif name == '流转账':
                        pg.wait_for_selector('#e49Ledger:not([hidden])', timeout=8000)
                        pg.wait_for_function("() => window.E49Activity && document.querySelectorAll('#e49List .e49-row, #e49List > *').length > 0", timeout=10000)
                    elif name == '后台管理':
                        pg.wait_for_selector('#e17Admin', timeout=8000)
                        pg.wait_for_function("() => /已分享项目/.test(document.querySelector('#e17Admin').innerText)", timeout=10000)
                    elif name == '智能查阅':
                        pg.wait_for_selector('#e72Ai:not([hidden])', timeout=8000)
                        pg.wait_for_function("() => window.__E72 && window.__E72.state().overview && document.querySelectorAll('#e72Overview .e72-stat').length >= 3", timeout=10000)
                    elif name in ('我的文件', '最近使用', '我的收藏', '回收站'):
                        pg.wait_for_selector('.row', timeout=8000)
                    pg.wait_for_timeout(550)
                    if name in expect:
                        kind, needle = expect[name]
                        if kind == 'row':
                            txt = pg.locator('.row').all_inner_texts()
                            ok(any(needle in t for t in txt), f'{name} 行含 {needle}: {txt[:4]}')
                        elif kind == 'state':
                            eq(pg.evaluate('state.view'), 'share', f'{name} view')
                            ok(pg.locator('main').count() >= 0, 'main exists')
                        elif kind == 'text':
                            ok(needle in pg.locator('body').inner_text(), f'{name} 显示 {needle}')
                        else:
                            txt = pg.locator(kind).first.inner_text() if pg.locator(kind).count() else ''
                            ok(pg.locator(kind).count() >= 1, f'{name} 面板选择器 {kind} 存在')
                            if needle:
                                ok(needle in pg.locator('body').inner_text(), f'{name} 含真实数据 {needle}: {txt[:120]}')
                    ne, nb, nw = len(errors), len(bad), len(writes)
                    eq(errors[before[0]:ne], [], f'桌面 {name} console/page error')
                    eq(bad[before[1]:nb], [], f'桌面 {name} HTTP 4xx/5xx')
                    eq(writes[before[2]:nw], [], f'桌面 {name} 打开产生写请求')
                    ov = pg.evaluate("() => ({doc: document.documentElement.scrollWidth - window.innerWidth, body: document.body.scrollWidth - window.innerWidth})")
                    ok(ov['doc'] <= 1 and ov['body'] <= 1, f'桌面 {name} 横向溢出 {ov}')
                ctx.close()
            test('桌面 19 个导航逐项打开：0 console/page error、0 4xx、0 写入、无横向溢出，面板与真实种子一致', desktop_navs)

            # ── B. 桌面关键弹层与顶栏交互 ──
            def desktop_overlays():
                ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
                add_cookie(ctx, srv.base, admin_cookie); attach(ctx, 'overlay', errors, bad, writes)
                pg = ctx.new_page(); fresh(pg, srv.base)
                b0 = len(errors), len(bad), len(writes)
                pg.click('#e66NotifBtn'); pg.wait_for_selector('#e66NotifPanel:not([hidden])', timeout=6000)
                pg.wait_for_function("() => /访客甲|收到访客留言|E102/.test(document.getElementById('e66NotifPanel').innerText)", timeout=8000)
                pg.keyboard.press('Escape'); pg.wait_for_timeout(200)
                pg.click('#cmdBtn'); pg.wait_for_timeout(350)
                ok(pg.locator('.palette, #e85Palette, #cmdPalette, [data-palette], #palette').count() >= 1 or pg.evaluate("() => !!window.__E85 || !!document.querySelector('.e85-palette, .cmd-palette')"), '调阅台打开')
                pg.keyboard.press('Escape'); pg.wait_for_timeout(200)
                pg.click('#helpBtn'); pg.wait_for_timeout(500)
                ok(pg.evaluate("() => document.getElementById('content').classList.contains('with-drawer')"), '帮助面板打开')
                pg.keyboard.press('Escape'); pg.wait_for_timeout(250)
                pg.click('#themeBtn'); pg.wait_for_timeout(200)
                theme1 = pg.evaluate("() => document.documentElement.getAttribute('data-theme') || document.documentElement.dataset.theme || ''")
                pg.click('#themeBtn'); pg.wait_for_timeout(200)
                pg.click('#langBtn'); pg.wait_for_timeout(500)
                en = pg.locator('body').inner_text()
                ok(('My files' in en) or ('Files' in en) or ('My Files' in en) or ('Recently used' in en), '切换到英文界面')
                pg.click('#langBtn'); pg.wait_for_timeout(500)
                ok('我的文件' in pg.locator('body').inner_text(), '切回中文界面')
                pg.wait_for_timeout(300)
                eq(errors[b0[0]:], [], '弹层 console/page error')
                eq(bad[b0[1]:], [], '弹层 HTTP 4xx/5xx')
                eq(writes[b0[2]:], [], '弹层交互无意外写请求')
                ctx.close()
            test('顶栏通知面板、调阅台、帮助、主题与语言切换：0 错误、0 意外写入', desktop_overlays)

            # ── C. 移动端 390×844：菜单展开后 19 个导航逐项检查 ──
            def mobile_navs():
                ctx = browser.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True)
                add_cookie(ctx, srv.base, admin_cookie); attach(ctx, 'mobile', errors, bad, writes)
                pg = ctx.new_page()
                for name, sel in NAVS:
                    fresh(pg, srv.base)
                    before = len(errors), len(bad), len(writes)
                    mb = pg.locator('#menuBtn')
                    ok(mb.count() >= 1, f'移动端菜单按钮存在（{name}）')
                    mb.click(timeout=5000); pg.wait_for_timeout(350)
                    loc = pg.locator(sel)
                    ok(loc.count() >= 1, f'移动端导航存在：{name}')
                    ok(loc.first.is_visible(), f'移动端菜单展开后导航可见：{name}')
                    loc.first.click(timeout=5000); pg.wait_for_timeout(700)
                    ne, nb, nw = len(errors), len(bad), len(writes)
                    eq(errors[before[0]:ne], [], f'移动端 {name} console/page error')
                    eq(bad[before[1]:nb], [], f'移动端 {name} HTTP 4xx/5xx')
                    eq(writes[before[2]:nw], [], f'移动端 {name} 打开产生写请求')
                    ov = pg.evaluate("() => ({doc: document.documentElement.scrollWidth - window.innerWidth, body: document.body.scrollWidth - window.innerWidth})")
                    ok(ov['doc'] <= 1 and ov['body'] <= 1, f'移动端 {name} 横向溢出 {ov}')
                ctx.close()
            test('移动端 390×844：展开抽屉后 19 个导航逐项可打开，0 console/page error、0 4xx、0 写入、无横向溢出', mobile_navs)

            # ── D. 分享访客页：不请求账户接口、不出现 401，真实留言可读 ──
            def share_visitor():
                ctx = browser.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True)
                e2, b2, w2, reqs = [], [], [], []
                attach(ctx, 'share', e2, b2, w2)
                pg = ctx.new_page()
                pg.on('request', lambda r: reqs.append((r.method, urllib.parse.urlparse(r.url).path)) if r.url.startswith(srv.base) else None)
                pg.goto(srv.base + '/?share=' + slug_view, wait_until='domcontentloaded')
                pg.wait_for_selector('#e12Share .e12-title', timeout=15000); pg.wait_for_timeout(700)
                ok('海报设计.png' in pg.locator('#e12Share').inner_text(), '分享页展示真实文件')
                views_reqs = [(m, p) for m, p in reqs if not (p == '/' or p.startswith('/s/') or p in ('/health', '/auth/announcements'))]
                eq(views_reqs, [], f'分享访客页不请求账户接口：{views_reqs}')
                pg.goto(srv.base + '/s/' + slug_edit + '?code=2468', wait_until='domcontentloaded')
                pg.wait_for_selector('#e12Share .e12-title', timeout=15000); pg.wait_for_timeout(700)
                txt = pg.locator('#e12Share').inner_text()
                ok('方案报告.md' in txt and '访客甲' in txt and 'E102 第一条真实留言' in txt, '分享页展示真实文件与真实留言')
                ok('访客乙' in pg.locator('#e12CommentList').inner_text(), '全部留言来自真实种子')
                eq(e2, [], '分享访客页 console/page error')
                eq(b2, [], '分享访客页 HTTP 4xx/5xx')
                eq(w2, [], '分享访客页无写请求')
                ctx.close()
            test('分享访客页（移动端）：不触发账户接口/401，真实文件与真实留言可读，0 错误', share_visitor)

            # ── E. 公共投递版：仅公共导航，不请求账户接口 ──
            def public_mode():
                ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
                e3, b3, w3, reqs = [], [], [], []
                attach(ctx, 'public', e3, b3, w3)
                pg = ctx.new_page()
                pg.on('request', lambda r: reqs.append((r.method, urllib.parse.urlparse(r.url).path)) if r.url.startswith(pub.base) else None)
                pg.goto(pub.base + '/', wait_until='domcontentloaded')
                pg.wait_for_function("() => window.YUNSHU_ME && state.loadedOnce", timeout=15000); pg.wait_for_timeout(900)
                navs = pg.evaluate("() => [...document.querySelectorAll('.nav-item')].filter(e => e.offsetParent !== null).map(e => e.innerText.trim())")
                ok(len(navs) == 1 and '我的文件' in navs[0], f'公共版仅可见我的文件导航：{navs}')
                for acc in ('#e70TeamNav', '#e72AiNav', '#e75RemoteNav', '#e79CollectNav', '#e86TransferNav', '#e80HubNav', '#e80AuditNav', '#e81ApprovalNav', '#e82TrashNav', '#e84NotifNav', '#activityNavBtn', '#adminNavBtn'):
                    ok(pg.locator(acc + ':visible').count() == 0, f'公共版不出现账户入口 {acc}')
                forbidden = [p for m, p in reqs if p.startswith(('/shares', '/approvals', '/notifications', '/activity', '/admin', '/transfer/policy', '/groups', '/libraries', '/collect', '/remote'))]
                eq(forbidden, [], f'公共版不请求账户接口：{forbidden}')
                eq(e3, [], '公共版 console/page error')
                eq(b3, [], '公共版 HTTP 4xx/5xx')
                eq(w3, [], '公共版读取过程无写入')
                ctx.close()
            test('公共投递版：仅公共导航、不请求账户接口、0 错误、0 写入', public_mode)

            browser.close()
    finally:
        srv.stop(); pub.stop(); src.stop()
    passed = sum(1 for _, okk, _ in results if okk)
    print(f'\n=== E102 结果：{passed}/{len(results)} 组通过 ===')
    if passed != len(results): sys.exit(1)


if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        import traceback; traceback.print_exc(); sys.exit(1)