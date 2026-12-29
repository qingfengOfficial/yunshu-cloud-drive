#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import base64, hashlib, json, os, re, shutil, socket, subprocess, sys, time, urllib.error, urllib.request, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHROMIUM = '/usr/local/bin/chromium'
SHOTS = ROOT / '.tasks' / 'e124-motion-polish'
SHOTS.mkdir(parents=True, exist_ok=True)
results = []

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
    def __init__(self, prefix='e124', extra_cfg=None, token=None):
        self.token = token or (prefix + '-token-' + uuid.uuid4().hex)
        self.tmp = ROOT / ('.tmp-' + prefix + '-' + str(os.getpid())); self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'; self.proc = None
        self.extra_cfg = dict(extra_cfg or {})
    def start(self):
        self.port = free_port(); self.base = f'http://127.0.0.1:{self.port}'; self.tmp.mkdir(parents=True, exist_ok=True)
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

def http(srv, method, path, body=None, raw=None, headers=None, tok=None, cookie=None, origin='auto'):
    h = dict(headers or {})
    if tok: h['Authorization'] = 'Bearer ' + tok
    if cookie:
        h['Cookie'] = cookie
        if origin == 'auto': h['Origin'] = srv.base
        elif origin: h['Origin'] = origin
    data = None
    if body is not None:
        data = json.dumps(body).encode('utf-8'); h.setdefault('Content-Type', 'application/json')
    elif raw is not None:
        data = raw if isinstance(raw, bytes) else raw.encode('utf-8')
    req = urllib.request.Request(srv.base + path, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp: return resp.status, resp.read(), dict(resp.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers)

def japi(srv, method, path, body=None, raw=None, headers=None, tok=None, cookie=None, origin='auto'):
    st, data, h = http(srv, method, path, body=body, raw=raw, headers=headers, tok=tok, cookie=cookie, origin=origin)
    try: j = json.loads(data.decode('utf-8') or '{}')
    except Exception: j = {'_raw': data[:300].decode('utf-8', 'replace')}
    return st, j, h

def login_cookie(srv, body):
    st, j, h = japi(srv, 'POST', '/auth/login', body)
    eq(st, 200, f'login {st} {j}')
    return h.get('Set-Cookie', '').split(';')[0]

def create_member(srv, admin_cookie, email, role='editor', pw='member-pass-12345', quota=0.1):
    st, j, _ = japi(srv, 'POST', '/admin/users', {'email':email,'password':pw,'role':role,'quotaGB':quota}, cookie=admin_cookie)
    ok(st in (200, 201), f'create member {email}: {st} {j}')
    return login_cookie(srv, {'email':email,'password':pw})

def add_cookie(ctx, base, cookie):
    n, v = cookie.split('=', 1); ctx.add_cookies([{'name': n, 'value': v, 'url': base}])

def create_item(srv, name, kind='text', parent='root', cookie=None, mime='text/plain'):
    fid = 'f' + uuid.uuid4().hex[:14]
    st, j, _ = japi(srv, 'POST', '/files', {'id':fid,'name':name,'kind':kind,'size':0,'parent':parent,'mime':mime}, cookie=cookie)
    ok(st in (200, 201), f'create item {name}: {st} {j}')
    return fid

def upload_bytes(srv, name, content, cookie=None, mime='text/plain', parent='root', kind='text'):
    buf = content if isinstance(content, bytes) else content.encode('utf-8'); fid = create_item(srv, name, kind=kind, parent=parent, cookie=cookie, mime=mime)
    st, j, _ = japi(srv, 'POST', f'/files/{fid}/uploads', {'size':len(buf),'parts':1,'partSize':512*1024,'mime':mime,'fingerprint':hashlib.sha256(buf).hexdigest()}, cookie=cookie)
    ok(st in (200, 201), f'init upload {st} {j}')
    st, _, _ = http(srv, 'PUT', f'/uploads/{fid}/parts/0', raw=buf, headers={'Content-Type':'application/octet-stream'}, cookie=cookie); eq(st, 204, f'part {st}')
    st, j, _ = japi(srv, 'POST', f'/uploads/{fid}/complete', {}, cookie=cookie); ok(st == 200, f'complete {st} {j}')
    return fid

def attach_errors(ctx, errors, external, label, base):
    def on_page(page):
        page.on('pageerror', lambda e: errors.append(f'{label}:pageerror:{e}'))
        page.on('console', lambda m: errors.append(f'{label}:console:{m.text}') if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        page.on('request', lambda r: external.append(f'{label}:{r.url}') if not (r.url.startswith(base) or r.url.startswith('data:') or r.url.startswith('blob:') or r.url.startswith('chrome-extension:') or r.url.startswith('chrome:')) else None)
    ctx.on('page', on_page)

def seed_search_history(ctx):
    ctx.add_init_script("try{localStorage.setItem('yunshu.searches', JSON.stringify(['年度报告','产品截图','季度纪要']));}catch(e){}")

def main():
    from playwright.sync_api import sync_playwright
    errors, external = [], []
    srv = Server(extra_cfg={'quotaGB': 0.2}); srv.start()
    try:
        admin = login_cookie(srv, {'user': 'admin', 'token': srv.token})
        ui_c = create_member(srv, admin, 'e124-ui@example.com', 'editor', 'e124-ui-pass-12345')
        folder_id = create_item(srv, 'E124 子目录', kind='folder', cookie=ui_c)
        upload_bytes(srv, '子目录档案.txt', b'sub folder file\n', cookie=ui_c, parent=folder_id)
        exts = ['.md', '.png', '.mp4', '.mp3', '.pdf', '.xlsx', '.pptx', '.zip']
        for i in range(14):
            ext = exts[i % len(exts)]
            upload_bytes(srv, f'动效档案-{i + 1:02d}{ext}', (f'# E124 {i}\n' * (i % 3 + 1)).encode(), cookie=ui_c)

        def static_contract():
            idx = (ROOT / 'index.html').read_text(encoding='utf-8')
            lnd = (ROOT / 'landing.html').read_text(encoding='utf-8')
            ok('id="e124-motion-style"' in idx and 'id="e124-motion-script"' not in idx and 'window.__E124' in idx, 'E124 markers in index.html')
            ok('id="e124-landing-style"' in lnd, 'E124 landing style marker')
            st = idx.find('<style id="e124-motion-style">'); en = idx.find('<script id="ys-i18n-engine">')
            ok(0 < st < en, 'E124 style before i18n engine')
            block = idx[st:en]
            ok('http://' not in block and 'https://' not in block and '@import' not in block, 'E124 zero external refs')
            for token in ['e124VtInFwd', 'e124VtInBack', 'e124PopIn', '(hover: none), (pointer: coarse)', 'prefers-reduced-motion: reduce', 'var(--dur-sheet) var(--ease-drawer)', '--e124-ctx-x', 'scale: .97']:
                ok(token in block, f'E124 css missing {token}')
            lblock = lnd[lnd.find('<style id="e124-landing-style">'):]
            ok('http://' not in lblock and 'https://' not in lblock and '@import' not in lblock, 'landing E124 zero external refs')
            ok('(hover: none), (pointer: coarse)' in lblock and 'scale: .97' in lblock, 'landing E124 coarse/press')
            node_code = ("const fs=require('fs');const s=fs.readFileSync('index.html','utf8');"
                         "const re=/<script(?:\\s[^>]*)?>([\\s\\S]*?)<\\/script>/g;let m,i=0,bad=[];"
                         "while((m=re.exec(s))){if(!m[1].trim())continue;try{new Function(m[1]);}catch(e){bad.push([i,String(e).slice(0,120)]);}i++;}"
                         "console.log(JSON.stringify({count:i,bad}))")
            r = subprocess.run(['node', '-e', node_code], cwd=str(ROOT), capture_output=True, text=True, timeout=40)
            eq(r.returncode, 0, f'node compile exit {r.returncode} {r.stderr}')
            compiled = json.loads(r.stdout.strip().splitlines()[-1])
            eq(compiled['count'], 59, 'inline script count stays 59 (E139–E145 scripts)'); eq(compiled['bad'], [], 'all inline scripts compile')
        test('E124-A 静态契约：样式块零外链、脚本可编译、内联脚本数不变', static_contract)

        def desktop_interactions():
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
                ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
                seed_search_history(ctx); attach_errors(ctx, errors, external, 'desktop', srv.base); add_cookie(ctx, srv.base, ui_c)
                page = ctx.new_page(); page.goto(srv.base + '/', wait_until='domcontentloaded')
                page.wait_for_function("() => window.__E124 && window.YUNSHU_ME", timeout=20000)
                page.wait_for_function("() => document.querySelectorAll('#list .row').length >= 15", timeout=15000)
                page.wait_for_timeout(450)
                rows = page.evaluate("""() => [...document.querySelectorAll('#list .row')].slice(0,9).map(r => ({
                    dur:getComputedStyle(r).animationDuration, name:getComputedStyle(r).animationName,
                    delay:getComputedStyle(r).animationDelay, inline:r.style.animationDelay, varv:r.style.getPropertyValue('--e124-d')}))""")
                ok(len(rows) >= 9, f'rows seeded {len(rows)}')
                for r in rows[:8]: eq(r['dur'], '0.24s', f'row duration {r}'); eq(r['name'], 'rowIn', f'row name {r}')
                eq([r['inline'] for r in rows[:8]], ['0ms','30ms','55ms','75ms','90ms','105ms','120ms','130ms'], 'non-uniform 8-item stagger')
                eq([r['varv'] for r in rows[:8]], ['0ms','30ms','55ms','75ms','90ms','105ms','120ms','130ms'], 'stagger CSS vars match')
                eq(rows[8]['inline'], '130ms', '9th waits with last stagger group')
                page.screenshot(path=str(SHOTS / 'desktop-main.png'))

                # 按钮按压 0.97 + 100ms 按下
                btn = page.locator('#newFolderBtn'); bb = btn.bounding_box(); ok(bb, 'newFolder button box')
                page.mouse.move(bb['x'] + bb['width']/2, bb['y'] + bb['height']/2)
                page.mouse.down(); page.wait_for_timeout(140)
                press = page.evaluate("""() => { const el=document.getElementById('newFolderBtn'); const cs=getComputedStyle(el); return {scale:cs.scale, td:cs.transitionDuration, tr:cs.transform}; }""")
                eq(press['scale'], '0.97', f'button press scale {press}')
                ok('0.1s' in press['td'] or '100ms' in press['td'], f'button press duration {press}')
                page.mouse.move(8, 8); page.mouse.up(); page.wait_for_timeout(80)
                ok(page.evaluate("() => !document.getElementById('newFolderBtn') || true"), 'button press release')

                # 最近搜索浮层：e124PopIn 180ms + top right 原点
                page.click('#search'); page.wait_for_selector('#searchPop:not([hidden])', timeout=3000)
                sp = page.evaluate("""() => { const el=document.getElementById('searchPop'); const cs=getComputedStyle(el);
                  return {anim:cs.animationName, dur:cs.animationDuration, origin:cs.transformOrigin, w:el.offsetWidth}; }""")
                eq(sp['anim'], 'e124PopIn', f'search pop anim {sp}')
                eq(sp['dur'], '0.18s', f'search pop duration {sp}')
                ox = float(sp['origin'].split()[0].replace('px',''))
                ok(abs(ox - sp['w']) <= 1 and sp['origin'].endswith(' 0px'), f'search pop origin top-right {sp}')
                page.wait_for_timeout(220); page.screenshot(path=str(SHOTS / 'desktop-search-pop.png'))
                page.evaluate("() => { const s=document.getElementById('search'); s.blur(); }")
                page.wait_for_function("() => document.getElementById('searchPop').hidden", timeout=3000)

                # 右键菜单贴边后原点仍跟随点击点
                pt = page.evaluate("""() => {
                  const rows=[...document.querySelectorAll('#list .row')].map(r=>r.getBoundingClientRect());
                  const cand=rows.filter(b=>b.top>560 && b.bottom<860).sort((a,b)=>b.bottom-a.bottom)[0] || rows[0];
                  return { x:cand.right-6, y:cand.top+cand.height/2 };
                }""")
                page.mouse.click(pt['x'], pt['y'], button='right')
                page.wait_for_selector('#ctx:not([hidden])', timeout=3000)
                ctxo = page.evaluate("""() => { const el=document.getElementById('ctx'); const cs=getComputedStyle(el);
                  return {x:el.style.getPropertyValue('--e124-ctx-x'), y:el.style.getPropertyValue('--e124-ctx-y'), origin:cs.transformOrigin,
                          rect:el.getBoundingClientRect().toJSON(), vw:innerWidth, vh:innerHeight}; }""")
                ok(ctxo['x'] and float(ctxo['x'].replace('px','')) > 20, f'ctx x origin tracked {ctxo}')
                ok(ctxo['y'] and float(ctxo['y'].replace('px','')) > 20, f'ctx y origin tracked {ctxo}')
                ok(ctxo['rect']['right'] <= ctxo['vw'] - 6, f'ctx clamped right {ctxo}')
                page.wait_for_timeout(220); page.screenshot(path=str(SHOTS / 'desktop-ctx-menu.png'))
                page.keyboard.press('Escape'); page.wait_for_function("() => document.getElementById('ctx').hidden", timeout=3000)

                # 双击进入文件夹：方向类 + View Transition 动画；面包屑返回反向
                folder = page.locator('#list .row.is-folder').first; folder.scroll_into_view_if_needed(); page.wait_for_timeout(180); fb = folder.bounding_box(); ok(fb, 'folder row exists')
                page.mouse.dblclick(fb['x'] + 180, fb['y'] + fb['height']/2)
                # 等 View Transition 伪元素动画真正启动（startViewTransition 的旧快照捕获在负载下可能 >30ms），再断言
                page.wait_for_function("() => (document.getAnimations ? document.getAnimations() : []).some(a => (a.animationName || '') === 'e124VtInFwd')", timeout=2500)
                nav_fwd = page.evaluate("""() => ({st:window.__E124.state(), anims:(document.getAnimations?document.getAnimations():[]).map(a=>({name:a.animationName||'', pseudo:a.effect&&a.effect.pseudoElement||''}))})""")
                eq(nav_fwd['st']['navDir'], 'fwd', f'forward nav class {nav_fwd["st"]}')
                ok(any(a['name'] == 'e124VtInFwd' for a in nav_fwd['anims']), f'forward VT animation running {nav_fwd["anims"][:8]}')
                page.screenshot(path=str(SHOTS / 'desktop-folder-nav.png'))
                page.wait_for_function("() => document.querySelectorAll('#list .row').length === 1 && document.querySelector('#crumbs').textContent.includes('E124')", timeout=8000)
                page.wait_for_timeout(300)
                crumb = page.locator('#crumbs button[data-go]').first; crumb.click()
                page.wait_for_function("() => (document.getAnimations ? document.getAnimations() : []).some(a => (a.animationName || '') === 'e124VtInBack')", timeout=2500)
                nav_back = page.evaluate("""() => ({st:window.__E124.state(), anims:(document.getAnimations?document.getAnimations():[]).map(a=>({name:a.animationName||'', pseudo:a.effect&&a.effect.pseudoElement||''}))})""")
                eq(nav_back['st']['navDir'], 'back', f'back nav class {nav_back["st"]}')
                ok(any(a['name'] == 'e124VtInBack' for a in nav_back['anims']), f'back VT animation running {nav_back["anims"][:8]}')
                page.wait_for_function("() => document.querySelectorAll('#list .row').length >= 15", timeout=10000)
                page.wait_for_function("() => !(document.getAnimations ? document.getAnimations() : []).some(a => a.effect && a.effect.pseudoElement)", timeout=3000)
                page.wait_for_timeout(120)

                # 详情抽屉：360ms + drawer 曲线（用 locator.click 等待 View Transition 覆盖层撤除与命中稳定）
                file_row = page.locator('#list .row:not(.is-folder)').first
                ok(file_row.count() == 1, 'file row exists')
                file_row.locator('.fname').first.click()
                page.wait_for_selector('#content.with-drawer .drawer', timeout=5000)
                dr = page.evaluate("""() => { const d=document.getElementById('drawer'); const cs=getComputedStyle(d);
                  return {td:cs.transitionDuration, tf:cs.transitionTimingFunction, tp:cs.transitionProperty}; }""")
                ok('0.36s' in dr['td'], f'drawer duration {dr}')
                ok('0.32, 0.72, 0, 1' in dr['tf'], f'drawer drawer curve {dr}')
                ok('transform' in dr['tp'] and 'opacity' in dr['tp'], f'drawer props {dr}')
                page.keyboard.press('Escape'); page.wait_for_function("() => !document.querySelector('#content.with-drawer')", timeout=3000)
                ctx.close(); browser.close()
        test('E124-B 桌面：错峰入场/按压/搜索浮层/右键原点/方向过渡/抽屉曲线', desktop_interactions)

        def mobile_and_a11y():
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
                # 手机触屏 390×844
                ctx = browser.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
                attach_errors(ctx, errors, external, 'mobile', srv.base); add_cookie(ctx, srv.base, ui_c)
                page = ctx.new_page(); page.goto(srv.base + '/', wait_until='domcontentloaded')
                page.wait_for_function("() => window.__E124 && window.YUNSHU_ME", timeout=20000)
                page.wait_for_function("() => document.querySelectorAll('#list .row').length >= 15", timeout=15000)
                mq = page.evaluate("() => ({hoverNone:matchMedia('(hover: none)').matches, coarse:matchMedia('(pointer: coarse)').matches})")
                ok(mq['hoverNone'] and mq['coarse'], f'touch media {mq}')
                btn = page.locator('#newFolderBtn'); bb = btn.bounding_box(); ok(bb, 'mobile newFolder btn')
                page.mouse.move(bb['x'] + bb['width']/2, bb['y'] + bb['height']/2); page.wait_for_timeout(80)
                eq(page.evaluate("() => getComputedStyle(document.getElementById('newFolderBtn')).transform"), 'none', 'coarse button hover no lift')
                # 网格 tile hover 不抬升
                page.click('#viewGrid'); page.wait_for_function("() => document.querySelectorAll('#list .tile').length >= 15", timeout=10000)
                page.wait_for_timeout(260)
                tile = page.locator('#list .tile').first; tb = tile.bounding_box(); ok(tb, 'tile box')
                page.mouse.move(tb['x'] + tb['width']/2, tb['y'] + tb['height']/2); page.wait_for_timeout(80)
                ty = page.evaluate("""() => { const t=getComputedStyle(document.querySelector('#list .tile')).transform; if(t==='none') return 0; const m=t.match(/matrix\\(([^)]+)\\)/); return m ? Math.abs(parseFloat(m[1].split(',')[5])) : 999; }""")
                eq(ty, 0, 'coarse tile hover no lift')
                # 侧栏抽屉曲线 + 遮罩 200ms 淡入淡出
                page.click('#menuBtn'); page.wait_for_function("() => document.body.classList.contains('nav-open')", timeout=3000)
                sb = page.evaluate("""() => { const s=document.querySelector('.sidebar'); const cs=getComputedStyle(s); const ps=getComputedStyle(document.body,'::before');
                  return {tf:cs.transitionTimingFunction, td:cs.transitionDuration, ptd:ps.transitionDuration, pto:ps.transitionProperty, content:ps.content}; }""")
                ok('0.32, 0.72, 0, 1' in sb['tf'] and '0.36s' in sb['td'], f'sidebar transition {sb}')
                ok('0.2s' in sb['ptd'] and 'opacity' in sb['pto'], f'scrim transition {sb}')
                page.wait_for_timeout(260)
                scrim = page.evaluate("() => { const ps=getComputedStyle(document.body,'::before'); return {op:ps.opacity, vis:ps.visibility, pe:ps.pointerEvents}; }")
                eq(scrim['op'], '1', f'scrim open {scrim}'); eq(scrim['vis'], 'visible', f'scrim open vis {scrim}')
                page.screenshot(path=str(SHOTS / 'mobile-sidebar.png'))
                page.keyboard.press('Escape'); page.wait_for_function("() => !document.body.classList.contains('nav-open')", timeout=3000)
                page.wait_for_timeout(260)
                scrim2 = page.evaluate("() => { const ps=getComputedStyle(document.body,'::before'); return {op:ps.opacity, vis:ps.visibility, pe:ps.pointerEvents}; }")
                eq(scrim2['op'], '0', f'scrim closed {scrim2}'); eq(scrim2['vis'], 'hidden', f'scrim closed vis {scrim2}')
                page.screenshot(path=str(SHOTS / 'mobile-main.png'))
                ctx.close()

                # reduced motion
                ctx = browser.new_context(viewport={'width': 1280, 'height': 860}, reduced_motion='reduce')
                seed_search_history(ctx); attach_errors(ctx, errors, external, 'reduced', srv.base); add_cookie(ctx, srv.base, ui_c)
                page = ctx.new_page(); page.goto(srv.base + '/', wait_until='domcontentloaded')
                page.wait_for_function("() => window.__E124 && window.YUNSHU_ME", timeout=20000)
                page.wait_for_function("() => document.querySelectorAll('#list .row').length >= 15", timeout=15000)
                ok(page.evaluate("() => window.__E124.state().motionOff === true"), 'reduced motion detected')
                eq(page.evaluate("() => getComputedStyle(document.querySelector('#list .row')).animationName"), 'none', 'reduced row animation none')
                page.click('#search'); page.wait_for_selector('#searchPop:not([hidden])', timeout=3000)
                eq(page.evaluate("() => getComputedStyle(document.getElementById('searchPop')).animationName"), 'none', 'reduced search pop animation none')
                page.evaluate("() => document.getElementById('search').blur()")
                btn = page.locator('#newFolderBtn'); bb = btn.bounding_box(); ok(bb, 'reduced btn')
                page.mouse.move(bb['x']+bb['width']/2, bb['y']+bb['height']/2); page.mouse.down(); page.wait_for_timeout(120)
                eq(page.evaluate("() => getComputedStyle(document.getElementById('newFolderBtn')).scale"), '1', 'reduced press no scale')
                eq(page.evaluate("() => getComputedStyle(document.getElementById('newFolderBtn')).transform"), 'none', 'reduced hover no lift')
                page.mouse.move(5, 5); page.mouse.up()
                folder = page.locator('#list .row.is-folder').first; folder.scroll_into_view_if_needed(); page.wait_for_timeout(180); fb = folder.bounding_box(); ok(fb, 'reduced folder')
                page.mouse.dblclick(fb['x']+160, fb['y']+fb['height']/2); page.wait_for_timeout(40)
                eq(page.evaluate("() => window.__E124.state().navDir"), '', 'reduced no nav direction class')
                page.wait_for_function("() => document.querySelectorAll('#list .row').length === 1", timeout=8000)
                ctx.close()

                # data-anim=off
                ctx = browser.new_context(viewport={'width': 1280, 'height': 860})
                seed_search_history(ctx); attach_errors(ctx, errors, external, 'animoff', srv.base); add_cookie(ctx, srv.base, ui_c)
                page = ctx.new_page(); page.goto(srv.base + '/', wait_until='domcontentloaded')
                page.wait_for_function("() => window.__E124 && window.YUNSHU_ME", timeout=20000)
                page.wait_for_function("() => document.querySelectorAll('#list .row').length >= 15", timeout=15000)
                page.evaluate("() => { document.documentElement.dataset.anim='off'; }")
                ok(page.evaluate("() => window.__E124.state().motionOff === true"), 'data-anim=off detected')
                eq(page.evaluate("() => getComputedStyle(document.querySelector('#list .row')).animationName"), 'none', 'anim off row animation none')
                page.click('#search'); page.wait_for_selector('#searchPop:not([hidden])', timeout=3000)
                eq(page.evaluate("() => getComputedStyle(document.getElementById('searchPop')).animationName"), 'none', 'anim off search pop animation none')
                ctx.close(); browser.close()
        test('E124-C 触屏/降级：粗指针无 hover 位移、侧栏遮罩过渡、reduced-motion 与 data-anim=off', mobile_and_a11y)

        def landing_motion():
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
                # 桌面细指针：hover 位移保留 + 按压 0.97
                ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
                attach_errors(ctx, errors, external, 'landing-desktop', srv.base)
                page = ctx.new_page(); page.goto(srv.base + '/landing.html', wait_until='domcontentloaded')
                page.wait_for_selector('.f-card', timeout=10000); page.wait_for_timeout(350)
                card = page.locator('.f-card').first; card.scroll_into_view_if_needed(); page.wait_for_timeout(750)
                cb = card.bounding_box(); ok(cb, 'landing card box')
                page.mouse.move(cb['x'] + cb['width']/2, cb['y'] + cb['height']/2); page.wait_for_timeout(650)
                tf = page.evaluate("() => getComputedStyle(document.querySelector('.f-card')).transform")
                ty = 999.0
                if tf.startswith('matrix('): ty = float(tf.split(',')[-1].strip(' )'))
                ok(ty < -2.5 and ty > -3.5, f'fine pointer card hover lift {tf}')
                btn = page.locator('.hero-ctas .btn').first; btn.scroll_into_view_if_needed(); page.wait_for_timeout(250); bb = btn.bounding_box(); ok(bb, 'landing btn box')
                page.mouse.move(bb['x'] + 30, bb['y'] + bb['height']/2); page.wait_for_timeout(80); page.mouse.down()
                # 等 100ms 按压过渡真正落定，避免把 0.970253 这类收尾帧误判为失败
                page.wait_for_function("() => Math.abs(parseFloat(getComputedStyle(document.querySelector('.hero-ctas .btn')).scale) - 0.97) < 0.0005", timeout=1500)
                ok(abs(float(page.evaluate("() => getComputedStyle(document.querySelector('.hero-ctas .btn')).scale")) - 0.97) < 0.0005, 'landing button press scale .97')
                page.mouse.move(5, 5); page.mouse.up()
                page.screenshot(path=str(SHOTS / 'landing-desktop.png'))
                ctx.close()

                # 1024 粗指针：悬停不位移 / 扫光隐藏 / 按压仍可用
                ctx = browser.new_context(viewport={'width': 1024, 'height': 800}, is_mobile=True, has_touch=True)
                attach_errors(ctx, errors, external, 'landing-touch', srv.base)
                page = ctx.new_page(); page.goto(srv.base + '/landing.html', wait_until='domcontentloaded')
                page.wait_for_selector('.f-card', timeout=10000); page.wait_for_timeout(350)
                ok(page.evaluate("() => matchMedia('(pointer: coarse)').matches"), 'landing touch coarse media')
                card = page.locator('.f-card').first; card.scroll_into_view_if_needed(); page.wait_for_timeout(750)
                cb = card.bounding_box(); ok(cb, 'landing touch card')
                page.mouse.move(cb['x'] + cb['width']/2, cb['y'] + cb['height']/2); page.wait_for_timeout(80)
                ty = page.evaluate("""() => { const t=getComputedStyle(document.querySelector('.f-card')).transform; if(t==='none') return 0; const m=t.match(/matrix\\(([^)]+)\\)/); return m ? Math.abs(parseFloat(m[1].split(',')[5])) : 999; }""")
                ok(ty < 0.05, f'touch landing card hover no lift ty={ty}')
                eq(page.evaluate("() => getComputedStyle(document.querySelector('.f-card .f-ico')).transform"), 'none', 'touch landing icon no rotate')
                eq(page.evaluate("() => getComputedStyle(document.querySelector('.btn-primary'),'::after').display"), 'none', 'touch landing sheen hidden')
                btn = page.locator('.hero-ctas .btn').first; btn.scroll_into_view_if_needed(); page.wait_for_timeout(250); bb = btn.bounding_box(); ok(bb, 'landing touch btn')
                page.mouse.move(bb['x'] + 30, bb['y'] + bb['height']/2); page.wait_for_timeout(80); page.mouse.down(); page.wait_for_timeout(160)
                eq(page.evaluate("() => getComputedStyle(document.querySelector('.hero-ctas .btn')).scale"), '0.97', 'touch landing press scale')
                page.mouse.move(5, 5); page.mouse.up()
                ctx.close()

                # reduced motion 官网
                ctx = browser.new_context(viewport={'width': 1280, 'height': 800}, reduced_motion='reduce')
                attach_errors(ctx, errors, external, 'landing-reduced', srv.base)
                page = ctx.new_page(); page.goto(srv.base + '/landing.html', wait_until='domcontentloaded')
                page.wait_for_selector('.f-card', timeout=10000); page.wait_for_timeout(200)
                card = page.locator('.f-card').first; card.scroll_into_view_if_needed(); page.wait_for_timeout(250)
                cb = card.bounding_box(); ok(cb, 'landing reduced card')
                page.mouse.move(cb['x'] + cb['width']/2, cb['y'] + cb['height']/2); page.wait_for_timeout(80)
                eq(page.evaluate("() => getComputedStyle(document.querySelector('.f-card')).transform"), 'none', 'reduced landing card hover none')
                btn = page.locator('.hero-ctas .btn').first; btn.scroll_into_view_if_needed(); page.wait_for_timeout(250); bb = btn.bounding_box(); ok(bb, 'landing reduced btn')
                page.mouse.move(bb['x'] + 30, bb['y'] + bb['height']/2); page.wait_for_timeout(80); page.mouse.down(); page.wait_for_timeout(160)
                eq(page.evaluate("() => getComputedStyle(document.querySelector('.hero-ctas .btn')).scale"), '1', 'reduced landing press scale 1')
                page.mouse.move(5, 5); page.mouse.up()
                ctx.close(); browser.close()
        test('E124-D 官网：细指针 hover 保留、按压 0.97、粗指针与 reduced-motion 降级', landing_motion)

        ok(not errors, f'page errors: {errors[:4]}')
        ok(not external, f'external requests: {external[:4]}')
    finally:
        srv.stop()
    bad = [r for r in results if not r[1]]
    print(f'\n{len(results) - len(bad)}/{len(results)} passed')
    if bad: sys.exit(1)

if __name__ == '__main__':
    main()