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
import urllib.parse, datetime
SHOTS = ROOT / '.tasks' / 'e80-audit'
SHOTS.mkdir(parents=True, exist_ok=True)

def append_log(path, rows):
    with open(path, 'a', encoding='utf-8') as f:
        for r in rows: f.write(json.dumps(r, ensure_ascii=False) + '\n')

def main():
    from playwright.sync_api import sync_playwright
    srv = Server(prefix='e80aud', extra_cfg={'quotaGB':0.05}); srv.start()
    errors, external = [], []; browser = None
    try:
        admin = login_cookie(srv, {'user':'admin','token':srv.token})
        member = create_member(srv, admin, 'audit-member@example.com', 'editor', 'audit-member-pass-12345')
        fid = upload_bytes(srv, 'audit-file.txt', b'audit content ' * 40, cookie=admin)
        st, sh, _ = japi(srv, 'POST', '/shares', {'ids':[fid], 'perm':'download', 'allowComments':True}, cookie=admin); eq(st, 201, 'create share')
        slug = sh['slug']
        st, _ = japi(srv, 'PATCH', '/shares/' + slug, {'maxAccess': 9}, cookie=admin)[:2]; eq(st, 200, 'real patch share for audit')
        time.sleep(0.05)
        logf = srv.data / 'audit.log'
        evil1 = {'at':'2026-01-02T10:00:00.000Z','actor':'=evil','method':'DELETE','path':'=HYPERLINK("http://evil.example","x")','status':500,'owner':'Evil-Owner','ip':'203.0.113.9','requestId':'req-e80-evil-1'}
        evil2 = {'at':'2026-01-03T10:00:00.000Z','actor':'+evil2','method':'PUT','path':'/x,"quoted"','status':404,'owner':'other','ip':'203.0.113.10','requestId':'req-e80-evil-2'}
        rotate = {'at':'2025-12-31T23:00:00.000Z','actor':'rotate-user','method':'ROTATE_TEST','path':'/rotate-e80','status':200,'owner':'admin','ip':'127.0.0.1','requestId':'req-e80-rotate'}
        bulk = []
        for i in range(130):
            ts = (datetime.datetime(2026, 12, 19, 11, 0, 0, tzinfo=datetime.timezone.utc) + datetime.timedelta(seconds=i)).strftime('%Y-%m-%dT%H:%M:%S.000Z')
            bulk.append({'at':ts,'actor':'bulk-user','method':'PATCH','path':'/files/synthetic-%02d' % i,'status':200,'owner':'admin','ip':'198.51.100.%d' % (i % 250 + 1),'requestId':'req-e80-bulk-%02d' % i})
        append_log(logf, [evil1, evil2] + bulk)
        append_log(Path(str(logf) + '.1'), [rotate])
        STATE.update(slug=slug, fid=fid)

        def qapi(qs, cookie=None):
            return japi(srv, 'GET', '/admin/audit/query' + (('?' + qs) if qs else ''), cookie=cookie if cookie is not None else admin)

        def backend_query():
            # health features
            st, h, _ = japi(srv, 'GET', '/health'); eq(st, 200, 'health')
            feat = h.get('features') or {}
            for k in ('shareHub','sharePause','commentReply','commentCenter','auditQuery'): ok(feat.get(k) is True, f'health feature {k}: {feat.get(k)}')
            st, j, _ = qapi('limit=200'); eq(st, 200, f'query all {st} {j}')
            ok(j['total'] >= 65, f'query total {j["total"]}'); eq(len(j['entries']), 200, 'limit 200 returns <=200') if j['total'] >= 200 else ok(len(j['entries']) == j['total'], 'page holds all when total<200')
            ok(j['summary']['total'] == j['total'], 'summary total equals total'); ok(sum(j['summary']['byStatus'].values()) == j['summary']['total'], f'byStatus sum {j["summary"]}')
            ok('SHARE_MANAGE' in j['methods'], f'methods include SHARE_MANAGE {j["methods"]}'); ok('admin' in j['actors'], 'actors include admin')
            ok('DELETE' in j['methods'] and 'PATCH' in j['methods'] and 'ROTATE_TEST' in j['methods'], f'methods include synthetic/rotated {j["methods"]}')
            # 单条件与组合筛选
            st, j1, _ = qapi('method=delete'); eq(j1['total'], 1, 'method case-insensitive + exact'); eq(j1['entries'][0]['requestId'], 'req-e80-evil-1', 'DELETE row')
            eq(j1['summary']['byStatus'], {'2xx':0,'3xx':0,'4xx':0,'5xx':1}, f'DELETE status summary {j1["summary"]}')
            st, j2, _ = qapi('status=5xx'); eq(j2['total'], 1, 'status 5xx'); eq(j2['entries'][0]['status'], 500, '500 row')
            st, j3, _ = qapi('status=4xx'); eq(j3['total'], 1, 'status 4xx'); eq(j3['entries'][0]['status'], 404, '404 row')
            st, j4, _ = qapi('status=success&method=PATCH'); ok(j4['total'] >= 60, f'success PATCH count {j4["total"]}'); ok(all(200 <= e['status'] < 400 for e in j4['entries']), 'success only 2xx/3xx')
            st, j5, _ = qapi('status=error&actor=' + urllib.parse.quote('+evil2')); eq(j5['total'], 1, 'error + actor exact'); eq(j5['entries'][0]['requestId'], 'req-e80-evil-2', 'actor +evil2 row')
            st, j6, _ = qapi('q=hyper'); eq(j6['total'], 1, 'q path lower match'); eq(j6['entries'][0]['requestId'], 'req-e80-evil-1', 'q hyper row')
            st, j7, _ = qapi('q=req-e80-evil'); eq(j7['total'], 2, 'q requestId matches 2')
            st, j8, _ = qapi('owner=evil-owner'); eq(j8['total'], 1, 'owner case-insensitive'); eq(j8['entries'][0]['owner'], 'Evil-Owner', 'owner exact original')
            st, j9, _ = qapi('q=req-e80-rotate'); eq(j9['total'], 1, 'rotated audit.log.1 read'); eq(j9['entries'][0]['method'], 'ROTATE_TEST', 'rotated entry')
            st, ja, _ = qapi('from=2026-01-01&to=2026-01-03'); eq(ja['total'], 2, f'date range inclusive 2 {ja["total"]}')
            st, jb, _ = qapi('from=2026-01-03&to=2026-01-03'); eq(jb['total'], 1, 'single day boundary'); eq(jb['entries'][0]['at'], '2026-01-03T10:00:00.000Z', 'single day row')
            st, jc, _ = qapi('method=DELETE&status=5xx&owner=evil-owner&from=2026-01-01&to=2026-01-02&q=evil'); eq(jc['total'], 1, 'combined filters')
            st, jempty, _ = qapi('q=definitely-no-such-e80'); eq(jempty['total'], 0, 'no match 0'); ok(jempty['entries'] == [], 'no entries'); eq(jempty['summary']['total'], 0, 'summary 0')
            # 非法日期
            for bad in ('from=bad-date', 'to=2026-99-99', 'from=2026-01-03&to=2026-01-01'):
                st, je, _ = qapi(bad); eq(st, 400, f'invalid date {bad}: {st} {je}')
            # 分页：查询审计本身是 GET，会被记入审计日志；固定过滤 method=PATCH（j4 已校验 ≥60 条），避免翻页期间新 GET 记录导致页码漂移。
            page_base = 'status=success&method=PATCH'
            T = j4['total']; ok(T >= 60, f'stable pagination total {T}'); seen = 0; off = 0; prev_ids = None
            while True:
                st, pg, _ = qapi(f'{page_base}&limit=3&offset={off}'); eq(st, 200, f'page {off}')
                eq(pg['total'], T, 'same total each page'); eq(pg['offset'], off, 'offset echo'); eq(pg['limit'], 3, 'limit echo')
                seen += len(pg['entries'])
                ids = [e.get('requestId') or (str(e.get('at')) + '|' + str(e.get('path'))) for e in pg['entries']]
                if prev_ids is not None: ok(not (set(prev_ids) & set(ids)), f'adjacent pages disjoint at {off}')
                prev_ids = ids
                if not pg['hasMore']: break
                off += 3
                ok(off < 2000, 'pagination bounded')
            eq(seen, T, f'walked all pages {seen} == {T}')
            st, p2, _ = qapi('limit=500&offset=-5'); eq(st, 200, 'clamp query'); eq(p2['limit'], 200, 'limit clamped 200'); eq(p2['offset'], 0, 'offset clamped 0')
            st, last, _ = qapi(f'{page_base}&limit=2&offset={max(0, T-2)}'); eq(len(last['entries']), min(2, T), 'tail page len'); ok(last['hasMore'] is False, 'tail hasMore false')
            # 旧接口兼容 + 未知子路由
            st, legacy, h = japi(srv, 'GET', '/admin/audit?limit=3', cookie=admin); eq(st, 200, 'legacy audit'); eq(legacy.get('limit'), 3, 'legacy limit echo'); ok(len(legacy.get('entries', [])) <= 3 and len(legacy.get('entries', [])) > 0, 'legacy entries'); ok('methods' not in legacy, 'legacy shape kept')
            st, nf, _ = japi(srv, 'GET', '/admin/audit/unknown', cookie=admin); eq(st, 404, 'unknown audit subpath 404')
        test('E80-C 审计查询：健康特性、全量/方法/操作者/状态/属主/关键词/日期/组合筛选、非法日期、分页、旧接口兼容与轮转日志', backend_query)

        def backend_permissions():
            for path in ('/admin/audit/query', '/admin/audit/export.csv', '/admin/audit?limit=5'):
                st, j, _ = japi(srv, 'GET', path, cookie=member); eq(st, 403, f'member forbidden {path}: {st} {j}')
                st, j, _ = japi(srv, 'GET', path); eq(st, 401, f'anonymous unauthorized {path}: {st}')
        test('E80-C 权限：成员/匿名访问审计查询与导出被拒绝', backend_permissions)

        def backend_csv():
            st, raw, h = http(srv, 'GET', '/admin/audit/export.csv?q=req-e80-evil', cookie=admin); eq(st, 200, f'csv export {st} {raw[:120]}')
            ct = (h.get('Content-Type') or h.get('content-type') or ''); ok('text/csv' in ct and 'charset=utf-8' in ct.lower(), f'csv content-type {ct}')
            cd = (h.get('Content-Disposition') or h.get('content-disposition') or ''); ok('attachment' in cd and re.search(r'yunshu-audit-\d{8}\.csv', cd), f'csv disposition {cd}')
            ok(raw.startswith(b'\xef\xbb\xbf'), 'csv starts with UTF-8 BOM')
            text = raw.decode('utf-8-sig')
            lines = text.splitlines(); eq(len(lines), 3, f'csv lines header+2: {len(lines)}')
            eq(lines[0], '"时间","操作者","方法","路径","状态","属主","IP","请求ID"', f'csv header {lines[0]}')
            row1, row2 = lines[1], lines[2]
            ok(row1.startswith('"2026-01-03') or row2.startswith('"2026-01-03'), 'csv has newer row first (evil2)')
            ok('"\'=evil"' in text, f'formula guard on actor: {text}')
            ok('"\'=HYPERLINK(""http://evil.example"",""x"")"' in text, f'formula guard + quote escape on path: {text}')
            ok('""quoted""' in text, 'quote escaped in /x,"quoted"')
            ok('"\'+evil2"' in text, 'formula guard on +evil2')
            ok(srv.token not in text, 'csv does not contain server token')
            ok('Cookie' not in text and 'YUNSHU_TOKEN' not in text, 'csv has no cookie/token headers')
            # 导出写审计
            st, ex, _ = qapi('method=AUDIT_EXPORT&limit=20'); eq(st, 200, 'audit export query'); ok(ex['total'] >= 1, f'AUDIT_EXPORT recorded {ex["total"]}'); eq(ex['entries'][0]['path'], '/admin/audit/export.csv', 'AUDIT_EXPORT path'); eq(ex['entries'][0]['actor'], 'admin', 'AUDIT_EXPORT actor')
            # 无效日期导出 400
            st, bad, _ = japi(srv, 'GET', '/admin/audit/export.csv?from=2026-01-03&to=2026-01-01', cookie=admin); eq(st, 400, f'csv invalid date {st} {bad}')
            # 全量导出行数 = 当前 total+1（导出自身）
            st, allq, _ = qapi('limit=1'); expect_rows = allq['total']
            st, raw2, h2 = http(srv, 'GET', '/admin/audit/export.csv', cookie=admin); eq(st, 200, 'csv export all')
            eq(len(raw2.decode('utf-8-sig').splitlines()), min(5000, expect_rows) + 1, 'csv all rows count')
        test('E80-C CSV 导出：BOM/中文表头/引号转义/公式注入防护/筛选一致/导出动作写审计/不泄令牌', backend_csv)

        def ui_flow():
            nonlocal browser
            # 当前 total
            st, before, _ = qapi('limit=1'); T = before['total']; ok(T >= 100, f'ui prep total {T}')
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox','--disable-dev-shm-usage'])
                # 成员：无审计入口且 openAudit 无效
                mctx = browser.new_context(viewport={'width':1280,'height':860}); attach_errors(mctx, errors, external, 'audit-member', srv.base); add_cookie(mctx, srv.base, member)
                mp = mctx.new_page(); mp.goto(srv.base + '/', wait_until='domcontentloaded')
                mp.wait_for_function("() => window.__E80 && window.YUNSHU_ME && window.YUNSHU_ME.role === 'editor' && document.getElementById('e80HubNav')", timeout=25000)
                mp.wait_for_timeout(300)
                eq(mp.locator('#e80AuditNav').count(), 0, 'member has no audit nav entry')
                mp.evaluate("() => window.__E80.openAudit()"); mp.wait_for_timeout(350)
                eq(mp.locator('#e80Audit').count(), 0, 'member openAudit does not create audit modal'); mctx.close()
                # 管理员桌面
                ctx = browser.new_context(viewport={'width':1440,'height':900}); attach_errors(ctx, errors, external, 'audit-desktop', srv.base); add_cookie(ctx, srv.base, admin)
                p = ctx.new_page(); p.goto(srv.base + '/', wait_until='domcontentloaded')
                p.wait_for_function("() => window.__E80 && window.YUNSHU_ME && document.getElementById('e80AuditNav')", timeout=25000)
                ok('审计中心' in p.locator('#e80AuditNav').inner_text(), 'admin audit nav label')
                p.click('#e80AuditNav'); p.wait_for_selector('#e80Audit:not([hidden])', timeout=8000)
                p.wait_for_function("() => document.querySelectorAll('#e80AuditList .e80-au-row').length === 50", timeout=12000); p.wait_for_timeout(300)
                ok(p.locator('#e80AuditSummary .e80-stat').count() == 5, '5 summary cards')
                tot_txt = p.locator('#e80AuditSummary .e80-stat b').first.inner_text().strip(); eq(tot_txt, str(T), f'ui summary total {tot_txt} vs {T}')
                rows0 = p.locator('#e80AuditList .e80-au-row').count(); eq(rows0, 50, 'first page has 50 rows')
                ok(p.locator('#e80AuditMore').is_visible(), 'hasMore load more visible')
                # 加载更多 -> 100 行
                p.click('#e80AuditMore'); p.wait_for_function("() => document.querySelectorAll('#e80AuditList .e80-au-row').length === 100", timeout=10000); p.wait_for_timeout(200)
                p.evaluate("() => { const b=document.querySelector('#e80AuditBody'); if (b) b.scrollTop = 0; }"); p.wait_for_timeout(250)
                p.screenshot(path=str(SHOTS / 'desktop-audit.png'))
                # 关键词筛选（防抖 240ms）
                p.fill('#e80AuditQ', 'req-e80-evil'); p.wait_for_function("() => document.querySelectorAll('#e80AuditList .e80-au-row').length === 2", timeout=10000); p.wait_for_timeout(250)
                eq(p.locator('#e80AuditSummary .e80-stat b').first.inner_text().strip(), '2', 'filtered q summary 2')
                ftxt = p.locator('#e80AuditList').inner_text(); ok('DELETE' in ftxt and 'PUT' in ftxt and '500' in ftxt and '404' in ftxt, f'filtered rows contents: {ftxt[:200]}')
                p.evaluate("() => { const b=document.querySelector('#e80AuditBody'); if (b) b.scrollTop = 0; }"); p.wait_for_timeout(200)
                p.screenshot(path=str(SHOTS / 'desktop-audit-filtered.png'))
                # 重置
                p.click('#e80AuditReset'); p.wait_for_function("(n) => document.querySelector('#e80AuditSummary .e80-stat b') && document.querySelector('#e80AuditSummary .e80-stat b').textContent.trim() === String(n)", arg=T, timeout=10000)
                p.wait_for_function("() => document.querySelectorAll('#e80AuditList .e80-au-row').length === 50", timeout=8000)
                # 方法/状态/操作者筛选
                p.select_option('#e80AuditMethod', 'DELETE'); p.wait_for_function("() => document.querySelectorAll('#e80AuditList .e80-au-row').length === 1 && document.querySelector('#e80AuditList .e80-au-row').dataset.e80Method === 'DELETE'", timeout=10000)
                eq(p.locator('#e80AuditSummary .e80-stat b').first.inner_text().strip(), '1', 'method DELETE total 1')
                p.select_option('#e80AuditMethod', ''); p.wait_for_function("() => document.querySelectorAll('#e80AuditList .e80-au-row').length === 50", timeout=10000)
                p.select_option('#e80AuditStatus', '5xx'); p.wait_for_function("() => document.querySelectorAll('#e80AuditList .e80-au-row').length === 1 && document.querySelector('#e80AuditList .e80-au-row').dataset.e80Status === '500'", timeout=10000)
                p.select_option('#e80AuditStatus', ''); p.select_option('#e80AuditActor', '=evil'); p.wait_for_function("() => document.querySelectorAll('#e80AuditList .e80-au-row').length === 1 && document.querySelector('#e80AuditList .e80-au-row').innerText.includes('=evil')", timeout=10000)
                p.select_option('#e80AuditActor', ''); p.click('#e80AuditReset'); p.wait_for_function("() => document.querySelectorAll('#e80AuditList .e80-au-row').length === 50", timeout=10000)
                # 日期范围与非法日期
                p.fill('#e80AuditFrom', '2026-01-01'); p.dispatch_event('#e80AuditFrom', 'change'); p.wait_for_timeout(200)
                p.fill('#e80AuditTo', '2026-01-03'); p.dispatch_event('#e80AuditTo', 'change'); p.wait_for_function("() => document.querySelectorAll('#e80AuditList .e80-au-row').length === 2", timeout=10000)
                p.fill('#e80AuditFrom', '2026-01-04'); p.dispatch_event('#e80AuditFrom', 'change'); p.wait_for_selector('#e80AuditErr:not([hidden])', timeout=10000)
                et = p.locator('#e80AuditErr').inner_text(); ok('开始时间不能晚于结束时间' in et, f'ui invalid date error: {et}')
                p.click('#e80AuditReset'); p.wait_for_function("(n) => document.querySelector('#e80AuditSummary .e80-stat b') && document.querySelector('#e80AuditSummary .e80-stat b').textContent.trim() === String(n)", arg=T, timeout=10000)
                p.wait_for_selector('#e80AuditErr', state='hidden', timeout=5000)
                p.wait_for_function("() => document.querySelectorAll('#e80AuditList .e80-au-row').length === 50", timeout=8000)
                # CSV 导出（UI 下载）
                with p.expect_download(timeout=15000) as dl:
                    p.click('#e80AuditExport')
                d = dl.value; fn = d.suggested_filename; ok(re.match(r'yunshu-audit-\d{4}-\d{2}-\d{2}\.csv$', fn) is not None, f'ui download filename {fn}')
                desc = SHOTS / 'desktop-audit-export.csv'; d.save_as(str(desc))
                raw = desc.read_bytes(); ok(raw.startswith(b'\xef\xbb\xbf'), 'ui download has BOM'); ok('"时间","操作者","方法"' in raw.decode('utf-8-sig').splitlines()[0], 'ui download header ok')
                p.wait_for_function("() => { const m=document.querySelector('#e80AuditMsg'); return m && !m.hidden && m.textContent.includes('已导出'); }", timeout=8000)
                st, exq, _ = qapi('method=AUDIT_EXPORT&limit=5'); ok(exq['total'] >= 2, f'ui export audited {exq["total"]}')
                # 英文
                p.evaluate("() => { document.documentElement.setAttribute('data-ys-lang','en'); document.documentElement.dataset.ysLang='en'; window.dispatchEvent(new CustomEvent('ys:langchange')); }")
                p.wait_for_timeout(350)
                eq(p.locator('#e80AuditTitle').inner_text(), 'Audit center', 'en audit title'); ok('Export CSV' in p.locator('#e80AuditExport').inner_text(), 'en export label')
                p.evaluate("() => { const b=document.querySelector('#e80AuditBody'); if (b) b.scrollTop = 0; }"); p.wait_for_timeout(200)
                p.screenshot(path=str(SHOTS / 'desktop-audit-en.png'))
                p.evaluate("() => { document.documentElement.setAttribute('data-ys-lang','zh'); document.documentElement.dataset.ysLang='zh'; window.dispatchEvent(new CustomEvent('ys:langchange')); }")
                p.wait_for_timeout(200); ctx.close()
                # 手机 390x844
                amctx = browser.new_context(viewport={'width':390,'height':844}, is_mobile=True, has_touch=True); attach_errors(amctx, errors, external, 'audit-mobile', srv.base); add_cookie(amctx, srv.base, admin)
                amp = amctx.new_page(); amp.goto(srv.base + '/', wait_until='domcontentloaded')
                amp.wait_for_function("() => window.__E80 && window.YUNSHU_ME", timeout=20000)
                amp.evaluate("() => window.__E80.openAudit()"); amp.wait_for_selector('#e80Audit:not([hidden])'); amp.wait_for_function("() => document.querySelectorAll('#e80AuditList .e80-au-row').length === 50", timeout=12000); amp.wait_for_timeout(250)
                sw = amp.evaluate("() => ({sw:document.documentElement.scrollWidth, iw:innerWidth, modal:document.querySelector('#e80Audit .e80-modal').getBoundingClientRect().toJSON(), row:document.querySelector('#e80AuditList .e80-au-row').getBoundingClientRect().toJSON(), body:document.querySelector('#e80AuditBody').scrollWidth, bodyW:document.querySelector('#e80AuditBody').clientWidth})")
                ok(sw['sw'] <= sw['iw'] + 1, f'mobile audit no horizontal overflow {sw}'); ok(sw['modal']['width'] <= 391 and sw['row']['right'] <= 391 and sw['body'] <= sw['bodyW'] + 1, f'mobile audit fits {sw}')
                amp.screenshot(path=str(SHOTS / 'mobile-audit.png')); amctx.close(); browser.close(); browser = None
        test('E80-C 界面：成员无入口、管理员摘要/筛选/重置/非法日期提示/加载更多/CSV 下载/英文/手机 390×844', ui_flow)
        ok(not errors, f'page errors: {errors[:4]}'); ok(not external, f'external requests: {external[:4]}')
    finally:
        if browser:
            try: browser.close()
            except Exception: pass
        srv.stop()
    finish(results)

if __name__ == '__main__':
    main()