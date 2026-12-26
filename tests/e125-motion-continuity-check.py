#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import hashlib, json, os, re, shutil, socket, subprocess, sys, time, urllib.error, urllib.request, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHROMIUM = '/usr/local/bin/chromium'
SHOTS = ROOT / '.tasks' / 'e125-motion-continuity'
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
    def __init__(self, prefix='e125', extra_cfg=None, token=None):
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
        page.on('request', lambda r: external.append(f'{label}:{r.url}') if not (r.url.startswith(base) or r.url.startswith('data:') or r.url.startswith('blob:') or r.url.startswith('chrome-extension:') or r.url.startswith('chrome-untrusted:')) else None)
    ctx.on('page', on_page)

def main():
    from playwright.sync_api import sync_playwright
    errors, external = [], []
    srv = Server(extra_cfg={'quotaGB': 0.2}); srv.start()
    try:
        admin = login_cookie(srv, {'user': 'admin', 'token': srv.token})
        ui_c = create_member(srv, admin, 'e125-ui@example.com', 'editor', 'e125-ui-pass-12345')
        folder_id = create_item(srv, 'E125 子目录', kind='folder', cookie=ui_c)
        upload_bytes(srv, '子目录档案.txt', b'sub folder file\n', cookie=ui_c, parent=folder_id)
        exts = ['.md', '.png', '.mp4', '.mp3', '.pdf', '.xlsx', '.pptx', '.zip']
        for i in range(14):
            ext = exts[i % len(exts)]
            upload_bytes(srv, f'连续性档案-{i + 1:02d}{ext}', (f'# E125 {i}\n' * (i % 3 + 1)).encode(), cookie=ui_c)

        def static_contract():
            idx = (ROOT / 'index.html').read_text(encoding='utf-8')
            lnd = (ROOT / 'landing.html').read_text(encoding='utf-8')
            ok('id="e125-motion-style"' in idx and 'window.__E125' in idx, 'E125 markers in index.html')
            ok('id="e125-landing-style"' in lnd and 'window.__E125' not in lnd, 'E125 landing style marker')
            st = idx.find('<style id="e125-motion-style">'); en = idx.find('<script id="ys-i18n-engine">')
            ok(0 < st < en, 'E125 style before i18n engine')
            block = idx[st:en]
            ok('http://' not in block and 'https://' not in block and '@import' not in block, 'E125 zero external refs')
            for token in ['@starting-style', 'transition: opacity 200ms var(--ease), transform 220ms var(--ease)',
                          'e125VtInDown', 'e125VtInUp', 'e125VtOut', '130ms', '220ms',
                          'scaleY(.35)', '(hover: none), (pointer: coarse)', 'scale(.985)', 'animation-fill-mode: backwards',
                          'prefers-reduced-motion: reduce', 'data-anim="off"']:
                ok(token in block, f'E125 css missing {token}')
            ok('.toast{' in block and 'animation: none !important' in block, 'toast override present')
            lblock = lnd[lnd.find('<style id="e125-landing-style">'):]
            ok('http://' not in lblock and 'https://' not in lblock and '@import' not in lblock, 'landing E125 zero external refs')
            for token in ['@keyframes e57ItemIn', '@keyframes e57FaqIn', 'animation-duration: 240ms',
                          'animation-delay: 78ms', 'e57FaqIn 240ms 40ms', 'grid-template-rows 300ms',
                          '(prefers-reduced-motion: reduce)', 'data-anim="off"']:
                ok(token in lblock, f'landing E125 css missing {token}')
            node_code = ("const fs=require('fs');const s=fs.readFileSync('index.html','utf8');"
                         "const re=/<script(?:\\s[^>]*)?>([\\s\\S]*?)<\\/script>/g;let m,i=0,bad=[];"
                         "while((m=re.exec(s))){if(!m[1].trim())continue;try{new Function(m[1]);}catch(e){bad.push([i,String(e).slice(0,120)]);}i++;}"
                         "console.log(JSON.stringify({count:i,bad}))")
            r = subprocess.run(['node', '-e', node_code], cwd=str(ROOT), capture_output=True, text=True, timeout=40)
            eq(r.returncode, 0, f'node compile exit {r.returncode} {r.stderr}')
            compiled = json.loads(r.stdout.strip().splitlines()[-1])
            eq(compiled['count'], 58, 'inline script count stays 58 (E139–E143 scripts)')
            eq(compiled['bad'], [], 'all inline scripts compile')
        test('E125-A 静态契约：样式块零外链、脚本可编译、内联脚本数不变', static_contract)

        def desktop_continuity():
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
                ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
                attach_errors(ctx, errors, external, 'desktop', srv.base); add_cookie(ctx, srv.base, ui_c)
                page = ctx.new_page(); page.goto(srv.base + '/', wait_until='domcontentloaded')
                page.wait_for_function("() => window.__E125 && window.YUNSHU_ME", timeout=20000)
                page.wait_for_function("() => document.querySelectorAll('#list .row').length >= 15", timeout=15000)
                page.wait_for_timeout(450)

                # Toast：同步创建后立即检查 transition 与 @starting-style 入场
                t0 = page.evaluate("""() => {
                  document.querySelectorAll('.toast').forEach(e => e.remove());
                  toast('E125 过渡测试', '撤销', () => {}, 5000);
                  const el = document.querySelector('.toast'); el.getBoundingClientRect();
                  const cs = getComputedStyle(el);
                  const anims = (document.getAnimations ? document.getAnimations() : []).filter(a => a.effect && a.effect.target === el).map(a => ({prop:a.transitionProperty || '', name:a.animationName || '', state:a.playState}));
                  return {anim:cs.animationName, tp:cs.transitionProperty, td:cs.transitionDuration, op:parseFloat(cs.opacity), running:anims};
                }""")
                eq(t0['anim'], 'none', f'toast animation none {t0}')
                ok('opacity' in t0['tp'] and 'transform' in t0['tp'], f'toast transition props {t0}')
                ok('0.2s' in t0['td'] and '0.22s' in t0['td'], f'toast transition durations {t0}')
                ok(len(t0['running']) >= 1 and any('opacity' in x['prop'] or 'transform' in x['prop'] for x in t0['running']), f'toast transitions running at creation {t0}')
                # 等 220ms transform 过渡真正结束，避免在负载下把尾帧 matrix(…, 5e-06) 误判为未归零
                page.wait_for_function("() => { const el=document.querySelector('.toast'); if(!el) return false; const cs=getComputedStyle(el); return cs.opacity === '1' && cs.transform === 'none'; }", timeout=2000)
                t1 = page.evaluate("""() => { const el=document.querySelector('.toast'); const cs=getComputedStyle(el); return {op:cs.opacity, tf:cs.transform, dur:cs.transitionDuration}; }""")
                eq(t1['op'], '1', f'toast settled opacity {t1}'); eq(t1['tf'], 'none', f'toast settled transform {t1}')
                page.screenshot(path=str(SHOTS / 'desktop-toast.png'))

                # 入场未完成时点击动作：过渡重定向到更短退出，同侧离场
                t2 = page.evaluate("""() => {
                  document.querySelectorAll('.toast').forEach(e => e.remove());
                  toast('E125 中断测试', '撤销', () => {}, 5000);
                  const el = document.querySelector('.toast');
                  return {anim:getComputedStyle(el).animationName};
                }""")
                eq(t2['anim'], 'none', 'interrupt toast animation none')
                page.wait_for_timeout(50)
                page.evaluate("() => { const b=document.querySelector('.toast button'); if (b) b.click(); }")
                page.wait_for_timeout(40)
                t3 = page.evaluate("""() => { const el=document.querySelector('.toast'); if(!el) return {gone:true}; const cs=getComputedStyle(el); return {gone:false, cls:el.className, anim:cs.animationName, td:cs.transitionDuration, op:parseFloat(cs.opacity), tf:cs.transform}; }""")
                ok(not t3['gone'], f'toast still in exit window {t3}')
                ok('is-out' in t3['cls'], f'toast exit class {t3}')
                eq(t3['anim'], 'none', f'toast exit animation none {t3}')
                ok('0.16s' in t3['td'], f'toast exit duration shorter {t3}')
                ok(float(t3['op']) < 0.999, f'toast exit opacity in flight {t3}')
                page.wait_for_function("() => !document.querySelector('.toast')", timeout=1500)
                page.wait_for_timeout(80)

                # 三条快速连发：均由 transition 驱动，不重启 keyframes
                burst = page.evaluate("""() => {
                  document.querySelectorAll('.toast').forEach(e => e.remove());
                  for (let i=0;i<3;i++) toast('E125 连发 ' + i, '', null, 5000);
                  return [...document.querySelectorAll('.toast')].map(el => ({anim:getComputedStyle(el).animationName, tp:getComputedStyle(el).transitionProperty, td:getComputedStyle(el).transitionDuration}));
                }""")
                eq(len(burst), 3, 'toast burst count')
                ok(all(x['anim'] == 'none' and 'opacity' in x['tp'] for x in burst), f'toast burst transitions {burst}')
                page.evaluate("() => document.querySelectorAll('.toast').forEach(e => e.remove())")

                # 侧栏激活标记连续过渡
                marker = page.evaluate("""() => {
                  const act = document.querySelector('.nav-item.is-active');
                  const ina = document.querySelector('.nav-item[data-view="recent"]');
                  const a = getComputedStyle(act, '::before'), b = getComputedStyle(ina, '::before');
                  return {active:{op:a.opacity, tf:a.transform, tp:a.transitionProperty, td:a.transitionDuration, w:a.width, h:a.height},
                          inactive:{op:b.opacity, tf:b.transform, tp:b.transitionProperty, td:b.transitionDuration}};
                }""")
                eq(marker['active']['op'], '1', f'active nav marker visible {marker}')
                eq(marker['inactive']['op'], '0', f'inactive nav marker hidden {marker}')
                ok('0.18s' in marker['active']['td'] and '0.16s' in marker['active']['td'], f'marker durations {marker}')
                ok('transform' in marker['active']['tp'] and 'opacity' in marker['active']['tp'], f'marker transition props {marker}')
                ok(marker['inactive']['tf'].startswith('matrix(1, 0, 0, 0.35'), f'inactive marker scaled down {marker}')

                # 顶层视图切换：侧栏向下 = e125-view-down；清除残留 e124 方向类
                page.evaluate("() => document.documentElement.classList.add('e124-nav-fwd')")
                page.locator('.nav-item[data-view="recent"]').click()
                page.wait_for_function("() => (document.getAnimations ? document.getAnimations() : []).some(a => (a.animationName || '') === 'e125VtInDown')", timeout=2500)
                down = page.evaluate("""() => ({st:window.__E125.state(), anims:(document.getAnimations?document.getAnimations():[]).filter(a=>a.effect&&/ledger-list/.test(a.effect.pseudoElement||'')).map(a=>({name:a.animationName||'', pseudo:a.effect.pseudoElement||''}))})""")
                eq(down['st']['viewDir'], 'down', f'view down class {down["st"]}')
                ok(not down['st']['hasE124Nav'], f'stale e124 nav cleared {down["st"]}')
                names = [a['name'] for a in down['anims']]
                ok('e125VtInDown' in names and 'e125VtOutDown' in names, f'view down VT animations {names}')
                page.wait_for_function("() => !(document.getAnimations ? document.getAnimations() : []).some(a => a.effect && a.effect.pseudoElement)", timeout=3000)
                page.wait_for_timeout(80); page.screenshot(path=str(SHOTS / 'desktop-view-recent.png'))
                page.wait_for_function("() => window.__E125.state().viewDir === ''", timeout=2500)

                # 向上返回 files = e125-view-up
                page.locator('.nav-item[data-view="files"]').click()
                page.wait_for_function("() => (document.getAnimations ? document.getAnimations() : []).some(a => (a.animationName || '') === 'e125VtInUp')", timeout=2500)
                up = page.evaluate("""() => ({st:window.__E125.state(), names:(document.getAnimations?document.getAnimations():[]).filter(a=>a.effect&&/ledger-list/.test(a.effect.pseudoElement||'')).map(a=>a.animationName||'')})""")
                eq(up['st']['viewDir'], 'up', f'view up class {up["st"]}')
                ok('e125VtInUp' in up['names'] and 'e125VtOutUp' in up['names'], f'view up VT animations {up["names"]}')
                page.wait_for_function("() => !(document.getAnimations ? document.getAnimations() : []).some(a => a.effect && a.effect.pseudoElement)", timeout=3000)
                page.wait_for_timeout(90)

                # 同视图重选（无方向类）走通用 220ms 过渡
                page.locator('.nav-item[data-view="files"]').click()
                page.wait_for_function("() => (document.getAnimations ? document.getAnimations() : []).some(a => (a.animationName || '') === 'e125VtIn')", timeout=2500)
                generic = page.evaluate("""() => ({st:window.__E125.state(), names:(document.getAnimations?document.getAnimations():[]).filter(a=>a.effect&&/ledger-list/.test(a.effect.pseudoElement||'')).map(a=>a.animationName||'')})""")
                eq(generic['st']['viewDir'], '', f'generic no direction class {generic["st"]}')
                ok('e125VtIn' in generic['names'] and 'e125VtOut' in generic['names'], f'generic VT animations {generic["names"]}')
                page.wait_for_function("() => !(document.getAnimations ? document.getAnimations() : []).some(a => a.effect && a.effect.pseudoElement)", timeout=3000)

                # rowIn 改 backwards 后：网格卡片动画结束仍保留 hover 抬升，不再被 forwards 终态锁死
                page.click('#viewGrid'); page.wait_for_function("() => document.querySelectorAll('#list .tile').length >= 15", timeout=10000)
                page.wait_for_timeout(650)
                tb = page.locator('#list .tile').nth(1).bounding_box(); ok(tb, 'desktop tile box')
                page.mouse.move(tb['x'] + tb['width']/2, tb['y'] + tb['height']/2); page.wait_for_timeout(350)
                hv = page.evaluate("""() => { const t=getComputedStyle(document.querySelectorAll('#list .tile')[1]).transform; if(t==='none') return 0; const m=t.match(/matrix\\(([^)]+)\\)/); return m ? parseFloat(m[1].split(',')[5]) : 999; }""")
                ok(-3.5 < hv < -2.5, f'tile hover lift restored after rowIn {hv}')
                page.screenshot(path=str(SHOTS / 'desktop-grid-hover.png'))
                ctx.close(); browser.close()
        test('E125-B 桌面：Toast 过渡/中断、侧栏标记连续性、视图方向切换、通用 220ms 与卡片 hover 恢复', desktop_continuity)

        def touch_and_a11y():
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
                # 手机粗指针：行按压背景、网格按压 0.985 且不残留 hover 抬升
                ctx = browser.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
                attach_errors(ctx, errors, external, 'mobile', srv.base); add_cookie(ctx, srv.base, ui_c)
                page = ctx.new_page(); page.goto(srv.base + '/', wait_until='domcontentloaded')
                page.wait_for_function("() => window.__E125 && window.YUNSHU_ME", timeout=20000)
                page.wait_for_function("() => document.querySelectorAll('#list .row').length >= 15", timeout=15000)
                page.wait_for_timeout(300)
                rowinfo = page.locator('#list .row').nth(1).evaluate("""el => { const cs=getComputedStyle(el); return {bg:cs.backgroundColor, td:cs.transitionDuration}; }""")
                ok('0.14s' in rowinfo['td'], f'row bg transition duration {rowinfo}')
                rb = page.locator('#list .row').nth(1).bounding_box(); ok(rb, 'row box')
                page.mouse.move(rb['x'] + rb['width']/2, rb['y'] + rb['height']/2); page.mouse.down(); page.wait_for_timeout(80)
                rowpress = page.locator('#list .row').nth(1).evaluate("el => getComputedStyle(el).backgroundColor")
                ok(rowpress != rowinfo['bg'], f'coarse row active bg changes {rowinfo} -> {rowpress}')
                page.mouse.move(rb['x'] + rb['width']/2, 2); page.mouse.up(); page.wait_for_timeout(120)
                # E140 起手机选中态会收起顶部工具轨（含视图切换）；真实触屏不会由按压触发 HTML5 拖拽选中，这里先清掉拖拽附带的选中再测视图切换
                page.evaluate("() => { const b=document.querySelector('#selectionBar [data-act=\"clear\"]'); if (b) b.click(); }")
                page.wait_for_timeout(140)
                page.evaluate("() => { const s=document.getElementById('e62SwipeSheet'); if(s) s.hidden=true; }")
                page.click('#viewGrid'); page.wait_for_function("() => document.querySelectorAll('#list .tile').length >= 15", timeout=10000)
                page.wait_for_timeout(300)
                tile = page.locator('#list .tile').first; tb = tile.bounding_box(); ok(tb, 'tile box')
                page.mouse.move(tb['x'] + tb['width']/2, tb['y'] + tb['height']/2); page.wait_for_timeout(80)
                ty0 = page.evaluate("""() => { const t=getComputedStyle(document.querySelector('#list .tile')).transform; if(t==='none') return 0; const m=t.match(/matrix\\(([^)]+)\\)/); return m ? Math.abs(parseFloat(m[1].split(',')[5])) : 999; }""")
                ok(ty0 < 0.05, f'coarse tile hover no lift {ty0}')
                page.mouse.down(); page.wait_for_timeout(150)
                tp = page.evaluate("""() => { const el=document.querySelector('#list .tile'); const t=getComputedStyle(el).transform; const m=t.match(/matrix\\(([^)]+)\\)/); return {tf:t, a:m?parseFloat(m[1].split(',')[0]):null, td:getComputedStyle(el).transitionDuration}; }""")
                ok(tp['a'] is not None and abs(tp['a'] - 0.985) < 0.006, f'coarse tile active scale .985 {tp}')
                page.screenshot(path=str(SHOTS / 'mobile-grid-press.png'))
                page.mouse.move(4, 400); page.mouse.up(); page.wait_for_timeout(320)
                page.evaluate("() => { const b=document.querySelector('#selectionBar [data-act=\"clear\"]'); if (b) b.click(); }")
                page.wait_for_timeout(140)
                ty1 = page.evaluate("""() => { const t=getComputedStyle(document.querySelector('#list .tile')).transform; if(t==='none') return 0; const m=t.match(/matrix\\(([^)]+)\\)/); return m ? Math.abs(parseFloat(m[1].split(',')[5])) : 999; }""")
                ok(ty1 < 0.05, f'coarse tile release no sticky transform {ty1}')
                page.screenshot(path=str(SHOTS / 'mobile-grid.png'))
                ctx.close()

                # reduced motion：Toast opacity-only、标记无过渡、视图方向关闭、VT 无动画
                ctx = browser.new_context(viewport={'width': 1280, 'height': 860}, reduced_motion='reduce')
                attach_errors(ctx, errors, external, 'reduced', srv.base); add_cookie(ctx, srv.base, ui_c)
                page = ctx.new_page(); page.goto(srv.base + '/', wait_until='domcontentloaded')
                page.wait_for_function("() => window.__E125 && window.YUNSHU_ME", timeout=20000)
                page.wait_for_function("() => document.querySelectorAll('#list .row').length >= 15", timeout=15000)
                ok(page.evaluate("() => window.__E125.state().motionOff === true"), 'reduced motion detected')
                r = page.evaluate("""() => {
                  document.querySelectorAll('.toast').forEach(e=>e.remove());
                  toast('E125 reduced', '撤销', () => {}, 4000);
                  const el=document.querySelector('.toast'); el.getBoundingClientRect(); const cs=getComputedStyle(el);
                  const mk=getComputedStyle(document.querySelector('.nav-item.is-active'), '::before');
                  return {anim:cs.animationName, td:cs.transitionDuration, tp:cs.transitionProperty, tf:cs.transform, mkTrans:mk.transitionDuration};
                }""")
                eq(r['anim'], 'none', f'reduced toast anim none {r}')
                ok('0.16s' in r['td'] and 'opacity' in r['tp'], f'reduced toast opacity-only {r}')
                eq(r['tf'], 'none', f'reduced toast no transform {r}')
                eq(r['mkTrans'], '0s', f'reduced marker transition none {r}')
                page.evaluate("() => document.querySelectorAll('.toast').forEach(e=>e.remove())")
                page.locator('.nav-item[data-view="recent"]').click()
                page.wait_for_timeout(40)
                rr = page.evaluate("""() => ({st:window.__E125.state(), names:(document.getAnimations?document.getAnimations():[]).filter(a=>a.effect&&/ledger-list/.test(a.effect.pseudoElement||'')).map(a=>a.animationName||'')})""")
                eq(rr['st']['viewDir'], '', f'reduced direction class suppressed {rr["st"]}')
                ok(not rr['names'], f'reduced VT animations none {rr["names"]}')
                page.wait_for_timeout(200)
                ok('#/recent' in page.url, f'reduced view still switched {page.url}')
                ctx.close()

                # data-anim=off：同样无位移、无方向 VT
                ctx = browser.new_context(viewport={'width': 1280, 'height': 860})
                attach_errors(ctx, errors, external, 'animoff', srv.base); add_cookie(ctx, srv.base, ui_c)
                page = ctx.new_page(); page.goto(srv.base + '/', wait_until='domcontentloaded')
                page.wait_for_function("() => window.__E125 && window.YUNSHU_ME", timeout=20000)
                page.wait_for_function("() => document.querySelectorAll('#list .row').length >= 15", timeout=15000)
                page.evaluate("() => { document.documentElement.dataset.anim='off'; }")
                ok(page.evaluate("() => window.__E125.state().motionOff === true"), 'data-anim=off detected')
                a = page.evaluate("""() => {
                  document.querySelectorAll('.toast').forEach(e=>e.remove());
                  toast('E125 animoff', '', null, 4000);
                  const el=document.querySelector('.toast'); el.getBoundingClientRect(); const cs=getComputedStyle(el);
                  return {anim:cs.animationName, td:cs.transitionDuration, tf:cs.transform, op:cs.opacity};
                }""")
                eq(a['anim'], 'none', f'animoff toast anim none {a}'); eq(a['td'], '0s', f'animoff toast no transition {a}'); eq(a['tf'], 'none', f'animoff toast no transform {a}'); eq(a['op'], '1', f'animoff toast visible {a}')
                page.evaluate("() => document.querySelectorAll('.toast').forEach(e=>e.remove())")
                page.locator('.nav-item[data-view="recent"]').click(); page.wait_for_timeout(40)
                aa = page.evaluate("""() => ({st:window.__E125.state(), names:(document.getAnimations?document.getAnimations():[]).filter(a=>a.effect&&/ledger-list/.test(a.effect.pseudoElement||'')).map(a=>a.animationName||'')})""")
                eq(aa['st']['viewDir'], '', f'animoff direction suppressed {aa["st"]}')
                ok(not aa['names'], f'animoff VT none {aa["names"]}')
                ctx.close(); browser.close()
        test('E125-C 触屏/降级：行与卡片按压、reduced-motion 与 data-anim=off 无位移动效', touch_and_a11y)

        def landing_rhythm():
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
                # 桌面：工作流切换收紧 + FAQ 协调
                ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
                attach_errors(ctx, errors, external, 'landing-desktop', srv.base)
                page = ctx.new_page(); page.goto(srv.base + '/landing.html', wait_until='domcontentloaded')
                page.wait_for_selector('.f-card', timeout=10000); page.wait_for_timeout(300)
                page.locator('#flowTab2').scroll_into_view_if_needed(); page.wait_for_timeout(300)
                page.locator('#flowTab2').click(); page.wait_for_timeout(110)
                f = page.evaluate("""() => {
                  const p=document.querySelector('#flowPanel2'), cs=getComputedStyle(p);
                  const kids=[...p.children].map(el => ({name:getComputedStyle(el).animationName, dur:getComputedStyle(el).animationDuration, delay:getComputedStyle(el).animationDelay}));
                  const bar=p.querySelector('.fp-bar i');
                  return {on:p.classList.contains('is-on'), tp:cs.transitionProperty, td:cs.transitionDuration, tf:cs.transform, kids,
                          bar:bar?{dur:getComputedStyle(bar).animationDuration, delay:getComputedStyle(bar).animationDelay}:null};
                }""")
                ok(f['on'], f'flow panel 2 on {f}')
                ok('opacity' in f['tp'] and 'transform' not in f['tp'] and f['tf'] == 'none', f'flow panel opacity-only parent {f}')
                ok('0.14s' in f['td'], f'flow panel 140ms {f}')
                ok(len(f['kids']) >= 3 and all(k['name'] == 'e57ItemIn' for k in f['kids']), f'flow kids keep e57ItemIn {f["kids"]}')
                delays = [float(k['delay'].replace('s','')) for k in f['kids']]
                ok(all(delays[i] < delays[i+1] for i in range(len(delays)-1)), f'flow delays increasing {delays}')
                ok(delays[-1] <= 0.08 and all(k['dur'] == '0.24s' for k in f['kids']), f'flow budget tightened {f["kids"]}')
                if f['bar']: ok(f['bar']['dur'] == '0.62s' and f['bar']['delay'] == '0.06s', f'flow bar tightened {f["bar"]}')
                page.wait_for_timeout(380); page.screenshot(path=str(SHOTS / 'landing-flow.png'))

                page.locator('.faq-q').first.scroll_into_view_if_needed(); page.wait_for_timeout(300)
                q0 = page.evaluate("() => { const q=document.querySelector('.faq-q'); return {tp:getComputedStyle(q).transitionProperty, plus:getComputedStyle(q.querySelector('.plus')).transitionDuration}; }")
                ok('color' in q0['tp'], f'faq question color transition {q0}')
                page.locator('.faq-q').first.click(); page.wait_for_timeout(160)
                q = page.evaluate("""() => {
                  const it=document.querySelector('.faq-item'), p=it.querySelector('.faq-a p'), a=it.querySelector('.faq-a'), cs=getComputedStyle(p);
                  return {open:it.classList.contains('is-open'), name:cs.animationName, dur:cs.animationDuration, delay:cs.animationDelay,
                          h:a.getBoundingClientRect().height, td:getComputedStyle(a).transitionDuration};
                }""")
                ok(q['open'], f'faq open {q}')
                eq(q['name'], 'e57FaqIn', f'faq keeps e57FaqIn {q}')
                eq(q['dur'], '0.24s', f'faq duration {q}'); eq(q['delay'], '0.04s', f'faq delay {q}')
                ok('0.3s' in q['td'], f'faq height 300ms {q}')
                page.wait_for_timeout(520)
                q2 = page.evaluate("() => { const it=document.querySelector('.faq-item'); return {h:it.querySelector('.faq-a').getBoundingClientRect().height, op:getComputedStyle(it.querySelector('.faq-a p')).opacity}; }")
                ok(q2['h'] > 20 and q2['op'] == '1', f'faq settled {q2}')
                page.screenshot(path=str(SHOTS / 'landing-faq.png'))
                ctx.close()

                # 触屏：FAQ 加号按压 .92，无粘滞
                ctx = browser.new_context(viewport={'width': 1024, 'height': 800}, is_mobile=True, has_touch=True)
                attach_errors(ctx, errors, external, 'landing-touch', srv.base)
                page = ctx.new_page(); page.goto(srv.base + '/landing.html', wait_until='domcontentloaded')
                page.wait_for_selector('.faq-q', timeout=10000); page.wait_for_timeout(250)
                qb = page.locator('.faq-q').first; qb.scroll_into_view_if_needed(); page.wait_for_timeout(250); bb = qb.bounding_box(); ok(bb, 'faq btn box')
                page.mouse.move(bb['x'] + bb['width']/2, bb['y'] + bb['height']/2); page.mouse.down(); page.wait_for_timeout(140)
                sc = page.evaluate("() => getComputedStyle(document.querySelector('.faq-q .plus')).scale")
                eq(sc, '0.92', f'coarse faq plus press scale {sc}')
                page.mouse.move(4, 300); page.mouse.up(); page.wait_for_timeout(200)
                ok(page.evaluate("() => { const s=getComputedStyle(document.querySelector('.faq-q .plus')).scale; return s === 'none' || s === '1'; }"), 'faq plus releases to neutral')
                ctx.close()

                # reduced motion 官网
                ctx = browser.new_context(viewport={'width': 1280, 'height': 800}, reduced_motion='reduce')
                attach_errors(ctx, errors, external, 'landing-reduced', srv.base)
                page = ctx.new_page(); page.goto(srv.base + '/landing.html', wait_until='domcontentloaded')
                page.wait_for_selector('.flow-tab', timeout=10000); page.wait_for_timeout(200)
                page.locator('#flowTab2').scroll_into_view_if_needed(); page.wait_for_timeout(200); page.locator('#flowTab2').click(); page.wait_for_timeout(80)
                r = page.evaluate("""() => { const p=document.querySelector('#flowPanel2'); const cs=getComputedStyle(p); return {kids:[...p.children].map(e=>getComputedStyle(e).animationName), bar:p.querySelector('.fp-bar i')?getComputedStyle(p.querySelector('.fp-bar i')).animationName:null, tf:cs.transform}; }""")
                ok(all(x == 'none' for x in r['kids']), f'reduced flow kids no animation {r}')
                ok(r['bar'] in (None, 'none'), f'reduced flow bar no animation {r}')
                eq(r['tf'], 'none', f'reduced flow no transform {r}')
                page.locator('.faq-q').first.scroll_into_view_if_needed(); page.wait_for_timeout(200); page.locator('.faq-q').first.click(); page.wait_for_timeout(120)
                fr = page.evaluate("""() => { const it=document.querySelector('.faq-item'); const p=it.querySelector('.faq-a p'); return {name:getComputedStyle(p).animationName, op:getComputedStyle(p).opacity, h:it.querySelector('.faq-a').getBoundingClientRect().height}; }""")
                ok(fr['h'] > 20 and fr['op'] == '1', f'reduced faq still opens {fr}'); eq(fr['name'], 'none', f'reduced faq no anim {fr}')
                ctx.close()

                # data-anim=off 官网
                ctx = browser.new_context(viewport={'width': 1280, 'height': 800})
                attach_errors(ctx, errors, external, 'landing-animoff', srv.base)
                page = ctx.new_page(); page.goto(srv.base + '/landing.html', wait_until='domcontentloaded')
                page.wait_for_selector('.flow-tab', timeout=10000); page.wait_for_timeout(200)
                page.evaluate("() => { document.documentElement.dataset.anim='off'; }")
                page.locator('#flowTab2').scroll_into_view_if_needed(); page.wait_for_timeout(200); page.locator('#flowTab2').click(); page.wait_for_timeout(80)
                ao = page.evaluate("""() => { const p=document.querySelector('#flowPanel2'); return {kids:[...p.children].map(e=>getComputedStyle(e).animationName), tf:getComputedStyle(p).transform}; }""")
                ok(all(x == 'none' for x in ao['kids']), f'animoff flow kids no animation {ao}')
                eq(ao['tf'], 'none', f'animoff flow no transform {ao}')
                page.locator('.faq-q').first.scroll_into_view_if_needed(); page.wait_for_timeout(200); page.locator('.faq-q').first.click(); page.wait_for_timeout(100)
                ok(page.evaluate("() => { const it=document.querySelector('.faq-item'); return it.classList.contains('is-open') && it.querySelector('.faq-a').getBoundingClientRect().height > 20 && getComputedStyle(it.querySelector('.faq-a p')).animationName === 'none'; }"), 'animoff faq opens without animation')
                ctx.close(); browser.close()
        test('E125-D 官网：工作流切换 240ms/79ms 收紧、FAQ 300ms+240ms 协调与降级', landing_rhythm)

        ok(not errors, f'page errors: {errors[:4]}')
        ok(not external, f'external requests: {external[:4]}')
    finally:
        srv.stop()
    bad = [r for r in results if not r[1]]
    print(f'\n{len(results) - len(bad)}/{len(results)} passed')
    if bad: sys.exit(1)

if __name__ == '__main__':
    main()