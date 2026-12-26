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
import shutil, subprocess, urllib.parse

SHOTS = ROOT / '.tasks' / 'e83-ui-motion'
SHOTS.mkdir(parents=True, exist_ok=True)


def trash_ids(srv, cookie, ids):
    st, j, _ = japi(srv, 'POST', '/files/batch', {'action': 'trash', 'ids': ids}, cookie=cookie)
    eq(st, 200, f'batch trash {ids} {st} {j}')
    return j


def anim_name(page, selector, pseudo=None):
    return page.evaluate("""([sel, ps]) => {
      const el = document.querySelector(sel);
      if (!el) return null;
      return getComputedStyle(el, ps || null).animationName;
    }""", [selector, pseudo])


def main():
    from playwright.sync_api import sync_playwright
    errors, external = [], []
    srv = Server(prefix='e83', extra_cfg={'quotaGB': 0.2}); srv.start()
    browser = None
    try:
        admin = login_cookie(srv, {'user': 'admin', 'token': srv.token})
        ui_c = create_member(srv, admin, 'e83-ui@example.com', 'editor', 'e83-ui-pass-12345')

        # 种子：16 个不同扩展名文件（撑出滚动与网格色块），以及回收站 3 项（含同名冲突对）
        exts = ['.md', '.png', '.mp4', '.mp3', '.pdf', '.xlsx', '.pptx', '.zip']
        for i in range(16):
            ext = exts[i % len(exts)]
            name = f'动效档案-{i + 1:02d}{ext}'
            upload_bytes(srv, name, (f'# E83 {name}\n' * (i % 4 + 1)).encode(), cookie=ui_c)
        r1 = upload_bytes(srv, '动效回收-甲.txt', b'trash alpha\n' * 3, cookie=ui_c); trash_ids(srv, ui_c, [r1]); time.sleep(0.04)
        r2 = upload_bytes(srv, '动效回收-乙.txt', b'trash beta\n' * 5, cookie=ui_c); trash_ids(srv, ui_c, [r2]); time.sleep(0.04)
        conflict_old = upload_bytes(srv, '动效冲突.txt', b'old conflict content\n' * 2, cookie=ui_c); trash_ids(srv, ui_c, [conflict_old]); time.sleep(0.04)
        conflict_new = upload_bytes(srv, '动效冲突.txt', b'new active content\n' * 4, cookie=ui_c)

        # ── E83-A 静态 + 桌面主界面微交互 ─────────────────────────
        def static_and_main_ui():
            nonlocal browser
            idx = (ROOT / 'index.html').read_text(encoding='utf-8')
            ok('id="e83-ui-style"' in idx and 'id="e83-ui-script"' in idx, 'E83 style/script markers in index.html')
            block_start = idx.find('<style id="e83-ui-style">'); block_end = idx.find('<script id="ys-i18n-engine">')
            ok(0 < block_start < block_end, 'E83 block before ys-i18n-engine')
            block = idx[block_start:block_end]
            ok('http://' not in block and 'https://' not in block and '@import' not in block, 'E83 block zero external refs')
            node_code = ("const fs=require('fs');const s=fs.readFileSync('index.html','utf8');"
                         "const re=/<script(?:\\s[^>]*)?>([\\s\\S]*?)<\\/script>/g;let m,i=0,bad=[];"
                         "while((m=re.exec(s))){if(!m[1].trim())continue;try{new Function(m[1]);}catch(e){bad.push([i,String(e).slice(0,120)]);}i++;}"
                         "console.log(JSON.stringify({count:i,bad}))")
            r = subprocess.run(['node', '-e', node_code], cwd=str(ROOT), capture_output=True, text=True, timeout=40)
            eq(r.returncode, 0, f'node inline compile exit {r.returncode} {r.stderr}')
            compiled = json.loads(r.stdout.strip().splitlines()[-1])
            eq(compiled['count'], 53, 'inline script count 53 (E86 added e86-transfer-script; E130 added e130-mcp-script)'); eq(compiled['bad'], [], 'all inline scripts compile')

            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
                ctx = browser.new_context(viewport={'width': 1440, 'height': 900}); attach_errors(ctx, errors, external, 'main', srv.base); add_cookie(ctx, srv.base, ui_c)
                page = ctx.new_page(); page.goto(srv.base + '/', wait_until='domcontentloaded')
                page.wait_for_function("() => window.__E83 && window.__E82 && window.__E81 && window.YUNSHU_ME", timeout=20000)
                page.wait_for_function("() => document.querySelectorAll('#list .row').length >= 16 && document.querySelector('#e82TrashNav')", timeout=15000)
                page.wait_for_timeout(250)

                # 侧栏激活标记/图标入场动画
                nav_anims = page.evaluate("""() => {
                  const el = document.querySelector('.sidebar .nav-item.is-active');
                  return el ? { mark: getComputedStyle(el, '::before').animationName, icon: getComputedStyle(el.querySelector('svg')).animationName } : null;
                }""")
                ok(nav_anims and 'e83MarkIn' in nav_anims['mark'] and 'e83IconPop' in nav_anims['icon'], f'nav active animations {nav_anims}')

                # 视图切换脉冲 + 自动清理
                page.click('.nav-item[data-view="recent"]')
                page.wait_for_function("() => window.__E83.state().lastView === 'recent' && window.__E83.state().viewClass", timeout=4000)
                eq(anim_name(page, '#content > .scroll'), 'e83ViewIn', 'view enter animationName')
                eq(page.evaluate("() => window.__E83.state().activeAnimations >= 1"), True, 'active e83 animation counted')
                page.wait_for_function("() => !window.__E83.state().viewClass", timeout=3000)
                page.click('.nav-item[data-view="files"]')
                page.wait_for_function("() => window.__E83.state().lastView === 'files'", timeout=3000)
                page.wait_for_function("() => document.querySelectorAll('#list .row').length >= 16", timeout=10000)
                page.wait_for_timeout(450)

                # 搜索聚焦光环
                page.evaluate("() => document.getElementById('search').focus()")
                page.wait_for_timeout(300)
                focus_shadow = page.evaluate("() => getComputedStyle(document.querySelector('.search')).boxShadow")
                ok(focus_shadow and focus_shadow != 'none', f'search focus ring {focus_shadow}')
                page.evaluate("() => document.getElementById('search').blur()")
                page.wait_for_timeout(330)
                blur_shadow = page.evaluate("() => getComputedStyle(document.querySelector('.search')).boxShadow")
                eq(blur_shadow, 'none', 'search ring removed on blur')

                # 滚动阴影 + 勾选选择栏 + 悬停行
                base_shadow = page.evaluate("() => getComputedStyle(document.querySelector('.main > .topbar')).boxShadow")
                sc_state = page.evaluate("() => { const s=document.getElementById('scroll'); return {sh:s.scrollHeight, ch:s.clientHeight}; }")
                ok(sc_state['sh'] > sc_state['ch'] + 100, f'list scrollable {sc_state}')
                page.evaluate("() => { const s=document.getElementById('scroll'); s.scrollTop=260; s.dispatchEvent(new Event('scroll')); }")
                page.wait_for_function("() => document.querySelector('.main').classList.contains('e83-scrolled') && window.__E83.state().scrollShadow", timeout=3000)
                page.wait_for_timeout(320)
                top_shadow = page.evaluate("() => getComputedStyle(document.querySelector('.main > .topbar')).boxShadow")
                ok(top_shadow and top_shadow != base_shadow and '10px 20px -20px' in top_shadow, f'topbar scroll shadow {top_shadow} base {base_shadow}')
                pt = page.evaluate("""() => {
                  const rows = [...document.querySelectorAll('#list .row')];
                  for (const r of rows) {
                    const b = r.getBoundingClientRect();
                    if (b.top > 210 && b.bottom < 840 && b.height > 20) {
                      const c = r.querySelector('[data-check]').getBoundingClientRect();
                      return { checkX: c.left + c.width / 2, checkY: c.top + c.height / 2, rowX: b.left + b.width * 0.55, rowY: b.top + b.height * 0.5 };
                    }
                  }
                  return null;
                }""")
                ok(pt, 'visible row for selection/hover found')
                page.mouse.click(pt['checkX'], pt['checkY'])
                page.wait_for_function("() => !document.getElementById('selectionBar').hidden", timeout=3000)
                eq(anim_name(page, '#selectionBar'), 'e83BarDown', 'selection bar animationName')
                page.wait_for_timeout(260)
                page.evaluate("() => document.getElementById('search').focus()")
                page.mouse.move(pt['rowX'], pt['rowY'])
                page.wait_for_timeout(280)
                acts_opacity = page.evaluate("""() => {
                  const rows = [...document.querySelectorAll('#list .row')];
                  for (const r of rows) {
                    const b = r.getBoundingClientRect();
                    if (b.top < pt_rowY && b.bottom > pt_rowY) { const a = r.querySelector('.acts'); return { op: a ? getComputedStyle(a).opacity : null, sel: r.classList.contains('is-selected') }; }
                  }
                  return null;
                }""".replace('pt_rowY', str(round(pt['rowY'], 1))))
                ok(acts_opacity and acts_opacity['op'] == '1', f'row acts visible on hover {acts_opacity}')
                page.wait_for_timeout(120)
                page.screenshot(path=str(SHOTS / 'desktop-main-motion.png'))

                # 取消选择 + 回顶移除阴影
                sel_pt = page.evaluate("""() => { const r=document.querySelector('#list .row.is-selected [data-check]'); if(!r) return null; const b=r.getBoundingClientRect(); return {x:b.left+b.width/2, y:b.top+b.height/2}; }""")
                ok(sel_pt, 'selected row checkbox found')
                page.mouse.click(sel_pt['x'], sel_pt['y'])
                page.wait_for_function("() => document.getElementById('selectionBar').hidden", timeout=3000)
                page.evaluate("() => { const s=document.getElementById('scroll'); s.scrollTop=0; s.dispatchEvent(new Event('scroll')); }")
                page.wait_for_function("() => !document.querySelector('.main').classList.contains('e83-scrolled') && !window.__E83.state().scrollShadow", timeout=3000)
                page.wait_for_timeout(330)
                eq(page.evaluate("() => getComputedStyle(document.querySelector('.main > .topbar')).boxShadow"), base_shadow, 'topbar shadow restored at top')

                # 网格视图指针光晕
                page.click('#viewGrid')
                page.wait_for_function("() => document.querySelectorAll('#list .tile').length >= 16", timeout=10000)
                page.wait_for_timeout(450)
                tile = page.locator('#list .tile').first
                tb = tile.bounding_box(); ok(tb and tb['width'] > 60, f'tile box {tb}')
                page.mouse.move(tb['x'] + tb['width'] * 0.35, tb['y'] + tb['height'] * 0.4)
                page.wait_for_function("() => window.__E83.state().spotlights >= 1", timeout=3000)
                page.wait_for_timeout(320)
                spot = page.evaluate("""() => { const t=document.querySelector('#list .tile'); const cs=getComputedStyle(t,'::after');
                  return { mx:t.style.getPropertyValue('--e83-mx'), my:t.style.getPropertyValue('--e83-my'), op:cs.opacity, bg:cs.backgroundImage }; }""")
                ok(spot['mx'].endswith('%') and spot['my'].endswith('%'), f'tile spotlight coords {spot}')
                eq(spot['op'], '1', 'tile spotlight opacity'); ok('radial-gradient' in spot['bg'], f'tile spotlight bg {spot["bg"]}')
                page.screenshot(path=str(SHOTS / 'desktop-grid-motion.png'))

                # 深色主题 + 网格光晕
                page.click('#themeBtn')
                page.wait_for_function("() => document.documentElement.dataset.theme === 'dark'", timeout=5000)
                page.wait_for_timeout(4500)
                tile = page.locator('#list .tile').first
                tb2 = tile.bounding_box(); page.mouse.move(tb2['x'] + tb2['width'] * 0.55, tb2['y'] + tb2['height'] * 0.55)
                page.wait_for_timeout(350)
                eq(page.evaluate("() => getComputedStyle(document.querySelector('#list .tile'),'::after').opacity"), '1', 'dark tile spotlight visible')
                page.screenshot(path=str(SHOTS / 'desktop-dark-motion.png'))
                page.click('#themeBtn')
                page.wait_for_function("() => document.documentElement.dataset.theme !== 'dark'", timeout=5000)
                page.wait_for_timeout(950)
                ctx.close(); browser.close(); browser = None
        test('E83-A 静态校验 + 桌面主界面：导航/视图脉冲/搜索光环/滚动阴影/选择栏/网格光晕/深色主题', static_and_main_ui)

        # ── E83-B E81/E82 弹窗入场 + E82 回收站动效 ─────────────────
        def modals_and_trash_motion():
            nonlocal browser
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
                ctx = browser.new_context(viewport={'width': 1440, 'height': 900}); attach_errors(ctx, errors, external, 'modals', srv.base); add_cookie(ctx, srv.base, ui_c)
                page = ctx.new_page(); page.goto(srv.base + '/', wait_until='domcontentloaded')
                page.wait_for_function("() => window.__E83 && window.__E81 && window.__E82 && window.YUNSHU_ME", timeout=20000)
                page.wait_for_selector('#e81ApprovalNav', timeout=8000)

                # E81 审批中心弹窗入场
                page.click('#e81ApprovalNav')
                page.wait_for_selector('#e81Approvals:not([hidden])', timeout=8000)
                eq(anim_name(page, '#e81Approvals'), 'e83ScrimIn', 'E81 scrim animationName')
                eq(anim_name(page, '#e81Approvals > .e81-modal'), 'e83ModalIn', 'E81 modal animationName')
                page.wait_for_timeout(380)
                page.keyboard.press('Escape')
                page.wait_for_function("() => document.getElementById('e81Approvals').hidden", timeout=5000)

                # E82 回收站中心弹窗 + 摘要/行错峰入场
                page.click('#e82TrashNav')
                page.wait_for_selector('#e82Trash:not([hidden])', timeout=8000)
                eq(anim_name(page, '#e82Trash'), 'e83ScrimIn', 'E82 scrim animationName')
                eq(anim_name(page, '#e82Trash > .e82-modal'), 'e83ModalIn', 'E82 modal animationName')
                page.wait_for_function("() => { const s=window.__E82.state(); return !s.loading && s.total === 3 && s.items.length === 3; }", timeout=12000)
                page.wait_for_function("() => window.__E83.state().trashRowsAnimated >= 3 && window.__E83.state().trashStatsAnimated >= 6", timeout=4000)
                row_anims = page.evaluate("""() => {
                  const rows=[...document.querySelectorAll('#e82List .e82-row')]; const row=rows.find(r=>r.classList.contains('e83-row-enter'));
                  const stat=document.querySelector('#e82Summary .e82-stat.e83-enter');
                  return {
                    rows: rows.length,
                    entering: rows.filter(r=>r.classList.contains('e83-row-enter')).length,
                    rowAnim: row ? getComputedStyle(row).animationName : '',
                    barAnim: row && row.querySelector('.e82-lifebar i') ? getComputedStyle(row.querySelector('.e82-lifebar i')).animationName : '',
                    statAnim: stat ? getComputedStyle(stat).animationName : ''
                  };
                }""")
                ok(row_anims['rows'] == 3 and row_anims['entering'] == 3, f'E82 rows entering {row_anims}')
                eq(row_anims['rowAnim'], 'e83RowIn', 'E82 row entrance animation')
                eq(row_anims['barAnim'], 'e83BarGrow', 'E82 lifebar grow animation')
                eq(row_anims['statAnim'], 'e83StatIn', 'E82 stat entrance animation')
                page.wait_for_timeout(780)
                eq(page.evaluate("() => ({rows: document.querySelectorAll('#e82List .e82-row.e83-row-enter').length, stats: document.querySelectorAll('#e82Summary .e82-stat.e83-enter').length})"), {'rows': 0, 'stats': 0}, 'E82 entrance classes cleared')
                before_rows = page.evaluate("() => window.__E83.state().trashRowsAnimated")
                page.locator('#e82List .e82-row').first.locator('input[data-e82-select]').click()
                page.wait_for_function("() => window.__E82.state().selected.length === 1", timeout=5000)
                page.wait_for_timeout(180)
                eq(page.evaluate("() => window.__E83.state().trashRowsAnimated"), before_rows, 'E82 checkbox selection does not replay row animation')
                eq(page.locator('#e82List .e82-row.e83-row-enter').count(), 0, 'no entering class on selection repaint')
                page.locator('#e82List .e82-row').first.locator('input[data-e82-select]').click()
                page.wait_for_function("() => window.__E82.state().selected.length === 0", timeout=5000)

                # 行悬停抬升 + 阴影
                crow = page.locator('#e82List .e82-row', has_text='动效冲突.txt').first
                crow.hover(); page.wait_for_timeout(320)
                hov = crow.evaluate("""el => { const cs=getComputedStyle(el); let m42=0; try{ m42=new DOMMatrixReadOnly(cs.transform).m42; }catch(_){}
                  return { tf:cs.transform, m42, shadow:cs.boxShadow }; }""")
                ok(hov['m42'] <= -0.5, f'E82 row hover lift {hov}')
                ok(hov['shadow'] and hov['shadow'] != 'none', f'E82 row hover shadow {hov}')
                page.screenshot(path=str(SHOTS / 'desktop-trash-motion.png'))

                # 冲突面板弹出
                crow.locator('[data-e82-act="restore"]').click()
                page.wait_for_selector('#e82Conflict:not([hidden])', timeout=8000)
                eq(anim_name(page, '#e82Conflict'), 'e83PopIn', 'E82 conflict panel animationName')
                page.wait_for_timeout(300)
                page.screenshot(path=str(SHOTS / 'desktop-trash-conflict-motion.png'))
                page.click('#e82Conflict [data-e82-choice="cancel"]')
                page.wait_for_function("() => document.getElementById('e82Conflict').hidden", timeout=5000)

                # E82 按钮按压缩放
                bb = page.locator('#e82Refresh').bounding_box(); ok(bb, 'refresh button box')
                page.mouse.move(bb['x'] + bb['width'] / 2, bb['y'] + bb['height'] / 2)
                page.mouse.down(); page.wait_for_timeout(170)
                sc = page.evaluate("() => { const el=document.getElementById('e82Refresh'); const cs=getComputedStyle(el); return { scale: cs.scale, active: el.matches(':active') }; }")
                ok(sc['active'], f'E82 refresh active {sc}')
                try:
                    ok(abs(float(sc['scale']) - 0.96) <= 0.015, f'E82 button active scale {sc}')
                except ValueError:
                    raise AssertionError(f'E82 button active scale unparsable {sc}')
                page.mouse.up()
                page.wait_for_function("() => !window.__E82.state().loading", timeout=8000)
                page.wait_for_timeout(250)
                page.keyboard.press('Escape')
                page.wait_for_function("() => document.getElementById('e82Trash').hidden", timeout=5000)
                ctx.close(); browser.close(); browser = None
        test('E83-B 弹窗动效：E81/E82 遮罩与面板入场、E82 摘要/行错峰/进度条/悬停/冲突弹出/按压', modals_and_trash_motion)

        # ── E83-C reduced-motion 与 data-anim=off 降级 ─────────────
        def reduced_and_anim_off():
            nonlocal browser
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
                ctx = browser.new_context(viewport={'width': 1280, 'height': 860}, reduced_motion='reduce')
                attach_errors(ctx, errors, external, 'reduced', srv.base); add_cookie(ctx, srv.base, ui_c)
                page = ctx.new_page(); page.goto(srv.base + '/', wait_until='domcontentloaded')
                page.wait_for_function("() => window.__E83 && window.__E82 && window.YUNSHU_ME", timeout=20000)
                ok(page.evaluate("() => window.__E83.state().motionOff === true"), 'reduced-motion detected')
                page.click('.nav-item[data-view="recent"]')
                page.wait_for_function("() => window.__E83.state().lastView === 'recent'", timeout=3000)
                page.wait_for_timeout(160)
                eq(page.evaluate("() => window.__E83.state().viewClass"), False, 'reduced motion no view pulse class')
                page.evaluate("() => document.getElementById('content').classList.add('e83-view-enter')")
                eq(anim_name(page, '#content.e83-view-enter > .scroll'), 'none', 'reduced motion view animation none')
                page.evaluate("() => document.getElementById('content').classList.remove('e83-view-enter')")

                page.evaluate("() => window.__E82.open()")
                page.wait_for_selector('#e82Trash:not([hidden])', timeout=8000)
                eq(anim_name(page, '#e82Trash'), 'none', 'reduced E82 scrim animation none')
                eq(anim_name(page, '#e82Trash > .e82-modal'), 'none', 'reduced E82 modal animation none')
                page.wait_for_function("() => { const s=window.__E82.state(); return !s.loading && s.total === 3; }", timeout=12000)
                page.wait_for_timeout(150)
                eq(page.evaluate("() => ({ rows: document.querySelectorAll('#e82List .e82-row.e83-row-enter').length, stats: document.querySelectorAll('#e82Summary .e82-stat.e83-enter').length, count: window.__E83.state().trashRowsAnimated })"), {'rows': 0, 'stats': 0, 'count': 0}, 'reduced motion no E82 entrance classes')
                page.locator('#e82List .e82-row').first.hover(); page.wait_for_timeout(120)
                eq(page.locator('#e82List .e82-row').first.evaluate("el => getComputedStyle(el).transform"), 'none', 'reduced motion row hover no lift')
                page.keyboard.press('Escape'); page.wait_for_function("() => document.getElementById('e82Trash').hidden", timeout=5000)

                # data-anim=off
                page.evaluate("() => { document.documentElement.dataset.anim = 'off'; }")
                ok(page.evaluate("() => window.__E83.state().motionOff === true"), 'data-anim=off detected')
                page.evaluate("() => window.__E82.open()")
                page.wait_for_selector('#e82Trash:not([hidden])', timeout=8000)
                eq(anim_name(page, '#e82Trash'), 'none', 'data-anim off E82 scrim animation none')
                eq(anim_name(page, '#e82Trash > .e82-modal'), 'none', 'data-anim off E82 modal animation none')
                page.wait_for_function("() => { const s=window.__E82.state(); return !s.loading && s.total === 3; }", timeout=12000)
                page.wait_for_timeout(150)
                eq(page.evaluate("() => ({ rows: document.querySelectorAll('#e82List .e82-row.e83-row-enter').length, stats: document.querySelectorAll('#e82Summary .e82-stat.e83-enter').length })"), {'rows': 0, 'stats': 0}, 'data-anim off no E82 entrance classes')
                page.evaluate("() => document.getElementById('content').classList.add('e83-view-enter')")
                eq(anim_name(page, '#content.e83-view-enter > .scroll'), 'none', 'data-anim off view animation none')
                page.keyboard.press('Escape'); page.wait_for_function("() => document.getElementById('e82Trash').hidden", timeout=5000)
                ctx.close(); browser.close(); browser = None
        test('E83-C 降级：prefers-reduced-motion 与 data-anim=off 均不播放动画、不写入入场类', reduced_and_anim_off)

        # ── E83-D 手机 390×844 ───────────────────────────────────
        def mobile_ui():
            nonlocal browser
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
                ctx = browser.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
                attach_errors(ctx, errors, external, 'mobile', srv.base); add_cookie(ctx, srv.base, ui_c)
                page = ctx.new_page(); page.goto(srv.base + '/', wait_until='domcontentloaded')
                page.wait_for_function("() => window.__E83 && window.__E82 && window.YUNSHU_ME", timeout=20000)
                page.evaluate("() => window.__E82.open()")
                page.wait_for_selector('#e82Trash:not([hidden])', timeout=8000)
                eq(anim_name(page, '#e82Trash'), 'e83ScrimIn', 'mobile E82 scrim animationName')
                eq(anim_name(page, '#e82Trash > .e82-modal'), 'e83ModalIn', 'mobile E82 modal animationName')
                page.wait_for_function("() => { const s=window.__E82.state(); return !s.loading && s.total === 3 && s.items.length === 3; }", timeout=12000)
                page.wait_for_function("() => window.__E83.state().trashRowsAnimated >= 3", timeout=4000)
                page.wait_for_timeout(760)
                page.click('#e82SelAll')
                page.wait_for_function("() => window.__E82.state().selected.length === 3", timeout=5000)
                ov = page.evaluate("""() => ({
                  sw: document.documentElement.scrollWidth, iw: innerWidth,
                  bodySw: document.querySelector('#e82Body').scrollWidth, bodyCw: document.querySelector('#e82Body').clientWidth,
                  modal: document.querySelector('.e82-modal').getBoundingClientRect().toJSON(),
                  batch: document.querySelector('#e82Batch').getBoundingClientRect().toJSON()
                })""")
                ok(ov['sw'] <= ov['iw'] + 1, f'mobile no horizontal overflow {ov}')
                ok(ov['bodySw'] <= ov['bodyCw'] + 1, f'mobile body no overflow {ov}')
                ok(ov['modal']['width'] <= 391 and ov['batch']['width'] <= 391, f'mobile modal/batch fit {ov}')
                ok(page.locator('#e82Summary .e82-stat').count() == 6, 'mobile six summary cards')
                eq(page.locator('#e82Batch').is_visible(), True, 'mobile batch bar visible')
                page.wait_for_timeout(300)
                page.screenshot(path=str(SHOTS / 'mobile-motion.png'))
                ctx.close(); browser.close(); browser = None
        test('E83-D 手机 390×844：E82 弹窗动效/摘要与行入场/选择栏无横向溢出', mobile_ui)

        ok(not errors, f'page errors: {errors[:4]}')
        ok(not external, f'external requests: {external[:4]}')
    finally:
        if browser:
            try: browser.close()
            except Exception: pass
        srv.stop()
    finish(results)


if __name__ == '__main__':
    main()