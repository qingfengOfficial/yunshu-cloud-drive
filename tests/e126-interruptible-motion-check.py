#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E126 可打断手势与性能/无障碍验收：抽屉与快捷面板可重新抓住、1:1 跟手、降级。"""
import json, os, shutil, socket, subprocess, sys, time, urllib.request, urllib.error, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHROMIUM = '/usr/local/bin/chromium'
SHOTS = ROOT / '.tasks' / 'e126-interruptible-gesture-polish'
SHOTS.mkdir(parents=True, exist_ok=True)
results = []

def ok(c, m=''):
    if not c: raise AssertionError(m or 'assertion failed')
def eq(a, b, m=''):
    if a != b: raise AssertionError(f'{m}: got {a!r}, expected {b!r}')
def near(a, b, tol, m=''):
    if abs(a - b) > tol: raise AssertionError(f'{m}: got {a!r}, expected {b!r} ±{tol}')
def test(n, fn):
    try:
        fn(); results.append((n, True, '')); print('✓ ' + n)
    except Exception as e:
        results.append((n, False, str(e))); print('✗ ' + n + ' :: ' + str(e)); import traceback; traceback.print_exc(limit=8)

def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p

class Server:
    def __init__(self):
        self.token = 'e126-token-' + uuid.uuid4().hex
        self.tmp = ROOT / ('.tmp-e126-' + str(os.getpid()))
        self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'; self.proc = None
    def start(self):
        self.port = free_port(); self.base = f'http://127.0.0.1:{self.port}'; self.tmp.mkdir(parents=True, exist_ok=True)
        cfg = {'port': self.port, 'host': '127.0.0.1', 'accessMode': 'account', 'dataDir': str(self.data),
               'token': self.token, 'serveStatic': True, 'injectToken': False, 'quotaGB': 0.1, 'maxFileGB': 0.02,
               'zipLimitGB': 0.2, 'downloadCacheGB': 0.5, 'versionMaxCount': 6, 'trashRetentionDays': 30,
               'searchIndexMaxBytes': 512 * 1024, 'activityMaxEntries': 160}
        self.cfg.write_text(json.dumps(cfg, ensure_ascii=False, indent=2)); env = dict(os.environ)
        env.update({'PORT': str(self.port), 'HOST': '127.0.0.1', 'YUNSHU_CONFIG': str(self.cfg), 'YUNSHU_TOKEN': self.token,
                    'YUNSHU_ACCESS_MODE': 'account', 'DATA_DIR': str(self.data), 'YUNSHU_SESSION_HOURS': '2'})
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

def api(srv, method, path, body=None, cookie=None, raw=False):
    h = {'Content-Type': 'application/json'} if body is not None else {}
    if cookie: h['Cookie'] = cookie; h['Origin'] = srv.base
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(srv.base + path, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            b = r.read(); return r.status, (b if raw else json.loads(b.decode() or '{}')), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, (e.read() if raw else {}), dict(e.headers)

def login_cookie(srv):
    st, j, h = api(srv, 'POST', '/auth/login', {'user': 'admin', 'token': srv.token})
    eq(st, 200, f'login {st} {j}')
    return h.get('Set-Cookie', '').split(';')[0]

def upload_text(srv, name, text, cookie):
    fid = 'f' + uuid.uuid4().hex[:14]
    st, j, _ = api(srv, 'POST', '/files', {'id': fid, 'name': name, 'kind': 'text', 'size': 0, 'parent': 'root', 'mime': 'text/plain'}, cookie=cookie)
    ok(st in (200, 201), f'create {st} {j}')
    buf = text.encode(); import hashlib
    st, j, _ = api(srv, 'POST', f'/files/{fid}/uploads', {'size': len(buf), 'parts': 1, 'partSize': 512*1024, 'mime': 'text/plain', 'fingerprint': hashlib.sha256(buf).hexdigest()}, cookie=cookie)
    ok(st in (200, 201), f'init {st} {j}')
    # raw part PUT needs octet-stream body
    req = urllib.request.Request(srv.base + f'/uploads/{fid}/parts/0', data=buf, headers={'Cookie': cookie, 'Origin': srv.base, 'Content-Type': 'application/octet-stream'}, method='PUT')
    with urllib.request.urlopen(req, timeout=20) as r: eq(r.status, 204, f'part {r.status}')
    st, j, _ = api(srv, 'POST', f'/uploads/{fid}/complete', {}, cookie=cookie); ok(st == 200, f'complete {st} {j}')
    return fid

def add_cookie(ctx, base, cookie):
    n, v = cookie.split('=', 1); ctx.add_cookies([{'name': n, 'value': v, 'url': base}])

def attach_errors(ctx, errors, external, label, base):
    def on_page(page):
        page.on('pageerror', lambda e: errors.append(f'{label}:pageerror:{e}'))
        page.on('console', lambda m: errors.append(f'{label}:console:{m.text}') if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        page.on('request', lambda r: external.append(f'{label}:{r.url}') if not (r.url.startswith(base) or r.url.startswith('data:') or r.url.startswith('blob:') or r.url.startswith('chrome-extension:') or r.url.startswith('chrome-untrusted:')) else None)
    ctx.on('page', on_page)

def main():
    from playwright.sync_api import sync_playwright
    errors, external = [], []
    srv = Server(); srv.start()
    try:
        cookie = login_cookie(srv)
        for i in range(5):
            upload_text(srv, f'E126 档案-{i + 1:02d}.txt', f'E126 内容 {i}\n', cookie)

        def static_contract():
            idx = (ROOT / 'index.html').read_text(encoding='utf-8'); lnd = (ROOT / 'landing.html').read_text(encoding='utf-8')
            ok('id="e126-motion-style"' in idx and 'id="e126-landing-style"' in lnd, 'E126 style markers')
            ok('window.__E126' in idx and 'window.__E126' not in lnd, 'E126 script marker')
            st = idx.find('<style id="e126-motion-style">'); en = idx.find('<script id="ys-i18n-engine">')
            ok(0 < st < en, 'index E126 style before i18n engine')
            block = idx[st:en]; ok(len(block) > 500, 'E126 style non-empty')
            ok('http://' not in block and 'https://' not in block and '@import' not in block, 'E126 style zero external refs')
            for token in ['#e62SwipeSheet', 'animation: none !important', 'touch-action: none', '@starting-style',
                          '.is-e126-dragging', 'transition: none !important', 'pointer-events: none', 'pointer-events: auto',
                          'prefers-reduced-motion: reduce', 'prefers-reduced-transparency: reduce', 'prefers-contrast: more', 'data-anim="off"']:
                ok(token in block, f'E126 css missing {token}')
            ok('transition: all' not in block, 'E126 css must not use transition: all')
            js_start = idx.find('E126 · 可打断手势脚本')
            ok(js_start > 0, 'E126 script comment missing')
            js_block = idx[js_start:idx.find('</script>', js_start)]
            for token in ['__E126', 'resumeSwipe', 'readTransform', 'DOMMatrixReadOnly', 'setPointerCapture', 'velocity > .55', 'threshold', 'is-e126-dragging']:
                ok(token in js_block, f'E126 js missing {token}')
            lblock = lnd[lnd.find('<style id="e126-landing-style">'):lnd.find('</style>', lnd.find('<style id="e126-landing-style">'))]
            ok('http://' not in lblock and 'https://' not in lblock and '@import' not in lblock, 'landing E126 zero external refs')
            ok('prefers-reduced-transparency: reduce' in lblock and 'prefers-contrast: more' in lblock, 'landing a11y rules missing')
            node_code = ("const fs=require('fs');const s=fs.readFileSync('index.html','utf8');"
                         "const re=/<script(?:\\s[^>]*)?>([\\s\\S]*?)<\\/script>/g;let m,i=0,bad=[];"
                         "while((m=re.exec(s))){if(!m[1].trim())continue;try{new Function(m[1]);}catch(e){bad.push([i,String(e).slice(0,120)]);}i++;}"
                         "console.log(JSON.stringify({count:i,bad}))")
            r = subprocess.run(['node', '-e', node_code], cwd=str(ROOT), capture_output=True, text=True, timeout=40)
            eq(r.returncode, 0, f'node compile exit {r.returncode} {r.stderr}')
            c = json.loads(r.stdout.strip().splitlines()[-1]); eq(c['count'], 53, 'inline script count stays 53 (E130 added e130-mcp-script)'); eq(c['bad'], [], 'all inline scripts compile')
        test('E126-A 静态契约：零外链、禁止 transition:all、内联脚本仍 52 且可编译、无障碍规则齐全', static_contract)

        def drawer_interrupt():
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
                ctx = browser.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True)
                attach_errors(ctx, errors, external, 'drawer', srv.base); add_cookie(ctx, srv.base, cookie)
                page = ctx.new_page(); page.goto(srv.base + '/', wait_until='domcontentloaded')
                page.wait_for_function("() => window.__E126 && window.YUNSHU_ME", timeout=20000)
                page.wait_for_function("() => document.querySelectorAll('#list .row').length >= 5", timeout=15000)
                page.wait_for_timeout(300)
                page.locator('#list .row').first.locator('.fname').click()
                page.wait_for_selector('#content.with-drawer .drawer', timeout=5000)
                page.wait_for_timeout(430)
                geom = lambda: page.evaluate("""() => { const d=document.getElementById('drawer'); const r=d.getBoundingClientRect(); const cs=getComputedStyle(d); const m=new DOMMatrixReadOnly(cs.transform==='none'?'matrix(1,0,0,1,0,0)':cs.transform); return {left:r.left, top:r.top, h:r.height, x:m.m41, y:m.m42, inline:d.style.transform, cls:d.className}; }""")
                g0 = geom(); ok(abs(g0['left']) < 2, f'drawer centered at left=0 initially {g0}')
                near(g0['x'], -195, 3, f'initial baseX = -195 on 390 viewport {g0}')
                h = g0['h']; threshold = min(170, max(88, h * .2))

                # 1) 跟手拖动 70px：水平基准不能丢；1:1 跟随
                box = page.locator('#drawer .e48-drawer-grip').bounding_box(); x0 = box['x'] + box['width']/2; y0 = box['y'] + box['height']/2
                page.mouse.move(x0, y0); page.mouse.down(); page.wait_for_timeout(30)
                for i in range(1, 11):
                    page.mouse.move(x0, y0 + 70 * i / 10); page.wait_for_timeout(10)
                page.wait_for_timeout(30)
                mid = geom(); ok(abs(mid['left']) < 2, f'drag keeps drawer centered (no x jump) {mid}')
                near(mid['y'], 70, 6, f'drag tracks 1:1 {mid}')
                ok('is-e48-dragging' in mid['cls'], f'drag class active {mid}')
                page.screenshot(path=str(SHOTS / 'drawer-regrab.png'))
                page.wait_for_timeout(150); page.mouse.up()  # 慢放：不关闭，回弹
                page.wait_for_function("() => { const d=document.getElementById('drawer'); return d.style.transform === '' && !d.classList.contains('is-e48-dragging'); }", timeout=2500)
                g1 = geom(); ok(abs(g1['left']) < 2 and abs(g1['top'] - g0['top']) < 3, f'snapback restores exact centered position {g1}')
                eq(page.locator('#content.with-drawer').count(), 1, 'small drag keeps drawer open')

                # 2) 关闭动画中途重新抓住：不能跳 0，旧 settle 定时器必须取消；向上拖回保持打开
                # 全程在页面内用 PointerEvent 调度，避免 Python/Playwright 往返延迟吃掉 140–220ms 窗口
                ir = page.evaluate("""async (thr) => {
                  const sleep = ms => new Promise(r => setTimeout(r, ms));
                  const drawer = document.getElementById('drawer');
                  const grip = drawer.querySelector('.e48-drawer-grip');
                  const fire = (t, type, x, y, id) => t.dispatchEvent(new PointerEvent(type, {bubbles:true, cancelable:true, pointerId:id, pointerType:'touch', isPrimary:true, button:0, buttons:type==='pointerup'?0:1, clientX:x, clientY:y}));
                  const center = el => { const r=el.getBoundingClientRect(); return {x:r.x+r.width/2, y:r.y+r.height/2}; };
                  const read = () => { const d=document.getElementById('drawer'); const cs=getComputedStyle(d); const m=new DOMMatrixReadOnly(cs.transform==='none'?'matrix(1,0,0,1,0,0)':cs.transform); const r=d.getBoundingClientRect(); return {x:m.m41, y:m.m42, left:r.left, top:r.top, cls:d.className, inline:d.style.transform, open:document.getElementById('content').classList.contains('with-drawer')}; };
                  let c = center(grip);
                  fire(grip, 'pointerdown', c.x, c.y, 81);
                  const dist = thr + 110;
                  for (let i=1;i<=8;i++){ await sleep(8); fire(document, 'pointermove', c.x, c.y + dist*i/8, 81); }
                  fire(document, 'pointerup', c.x, c.y + dist, 81);
                  await sleep(25);
                  const closing = read();
                  const c2 = center(grip);
                  fire(grip, 'pointerdown', c2.x, c2.y, 82);
                  await sleep(20);
                  const grabbed = read();
                  await sleep(420);
                  const held = read();
                  for (let i=1;i<=4;i++){ fire(document, 'pointermove', c2.x, c2.y - 700*i/4, 82); await sleep(8); }
                  await sleep(140);
                  fire(document, 'pointerup', c2.x, c2.y - 700, 82);
                  await sleep(460);
                  const final = read();
                  return {closing, grabbed, held, final};
                }""", threshold)
                closing, grabbed, held, final = ir['closing'], ir['grabbed'], ir['held'], ir['final']
                ok(closing['open'] and closing['y'] > threshold * .5, f'close transition started {closing}')
                ok(abs(closing['left']) < 2, f'close transition preserves horizontal center {closing}')
                ok('is-e48-dragging' in grabbed['cls'], f're-grab during closing starts new drag {grabbed}')
                ok(grabbed['y'] > 20, f're-grab continues from presentation value instead of 0 (closing y={closing["y"]}, grabbed y={grabbed["y"]})')
                ok(grabbed['y'] <= closing['y'] + 5, f're-grab never jumps downward (closing {closing["y"]}, grabbed {grabbed["y"]})')
                ok(abs(grabbed['left']) < 2, f're-grab keeps centered {grabbed}')
                ok(held['open'] and 'is-e48-dragging' in held['cls'], f'old close timer cancelled after re-grab; still open after 420ms {held}')
                ok(held['y'] > 20, f'held drag stays at presentation position {held}')
                ok(final['open'], f'pull-back keeps drawer open {final}')
                ok(abs(final['left']) < 2 and abs(final['top'] - g0['top']) < 3, f'pull-back restores exact centered position g0={g0} final={final}')
                eq(final['inline'], '', 'pull-back cleaned drawer inline transform')

                # 3) 真正关闭仍可用且 css/inline 清理后不残留
                box = page.locator('#drawer .e48-drawer-grip').bounding_box(); x0 = box['x'] + box['width']/2; y0 = box['y'] + box['height']/2
                page.mouse.move(x0, y0); page.mouse.down(); page.wait_for_timeout(30)
                for i in range(1, 7):
                    page.mouse.move(x0, y0 + 500 * i / 6); page.wait_for_timeout(8)
                page.wait_for_timeout(20); page.mouse.up()
                page.wait_for_function("() => !document.querySelector('#content.with-drawer')", timeout=2500)
                st = page.evaluate("() => { const d=document.getElementById('drawer'); return {tf:d.style.transform, tr:d.style.transition, cl:d.className}; }")
                eq(st['tf'], '', 'drawer inline transform cleaned'); eq(st['tr'], '', 'drawer inline transition cleaned'); ok('is-e48-dragging' not in st['cl'], 'drag class cleaned')
                ctx.close(); browser.close()
        test('E126-B 移动抽屉：拖动/关闭保持水平居中、1:1 跟手、关闭中重抓不跳 0 且旧定时器取消', drawer_interrupt)

        def sheet_gesture():
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
                ctx = browser.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True)
                attach_errors(ctx, errors, external, 'sheet', srv.base); add_cookie(ctx, srv.base, cookie)
                page = ctx.new_page(); page.goto(srv.base + '/', wait_until='domcontentloaded')
                page.wait_for_function("() => window.__E126 && window.__E62 && window.YUNSHU_ME", timeout=20000)
                page.wait_for_function("() => document.querySelectorAll('#list .row').length >= 5", timeout=15000)
                page.wait_for_timeout(350)
                fid = page.evaluate("() => document.querySelector('#list .row').dataset.id")
                def open_sheet():
                    page.evaluate("(id) => window.__E62.openSwipe(id)", fid)
                    page.wait_for_selector('#e62SwipeSheet:not([hidden])', timeout=3000)
                    page.wait_for_timeout(300)
                def sheet_state():
                    return page.evaluate("""() => {
                      const sc=document.getElementById('e62SwipeSheet'); const sh=sc.querySelector('.e62-sheet');
                      const cs=getComputedStyle(sh); const m=new DOMMatrixReadOnly(cs.transform==='none'?'matrix(1,0,0,1,0,0)':cs.transform);
                      const r=sh.getBoundingClientRect(); const sr=sc.getBoundingClientRect();
                      return {hidden:sc.hidden, closing:sc.classList.contains('is-closing'), dragging:sc.classList.contains('is-e126-dragging'),
                              anim:cs.animationName, tp:cs.transitionProperty, td:cs.transitionDuration, touch:cs.touchAction,
                              x:m.m41, y:m.m42, h:r.height, top:r.top, scrimOp:parseFloat(getComputedStyle(sc).opacity),
                              scrimPE:getComputedStyle(sc).pointerEvents, sheetPE:cs.pointerEvents, state:window.__E126.state().sheet};
                    }""")
                open_sheet()
                st = sheet_state(); ok(not st['hidden'], f'sheet open {st}')
                eq(st['anim'], 'none', f'sheet keyframe replaced by transition {st}')
                ok('transform' in st['tp'] and 'opacity' in st['tp'], f'sheet transition props {st}')
                eq(st['touch'], 'none', f'sheet touch-action none {st}')
                near(st['y'], 0, 1, f'sheet rest y=0 {st}'); near(st['scrimOp'], 1, .02, f'scrim rest opaque {st}')
                h = st['h']; threshold = max(64, min(140, h * .28))

                # 1) 慢速下拉 40px：1:1 跟手 + scrim 联动；松手回弹不关
                box = page.locator('#e62SwipeSheet .e62-sheet-grip').bounding_box(); x0 = box['x'] + box['width']/2; y0 = box['y'] + box['height']/2
                page.mouse.move(x0, y0); page.mouse.down(); page.wait_for_timeout(30)
                for i in range(1, 9):
                    page.mouse.move(x0, y0 + 40 * i / 8); page.wait_for_timeout(12)
                page.wait_for_timeout(30)
                mid = sheet_state(); near(mid['y'], 40, 5, f'sheet drag tracks 1:1 {mid}')
                ok(mid['dragging'] and 'is-e126-dragging' in page.locator('#e62SwipeSheet').get_attribute('class'), f'drag class active {mid}')
                near(mid['scrimOp'], max(0, 1 - 40 / h), .05, f'scrim opacity follows drag progress h={h} {mid}')
                page.screenshot(path=str(SHOTS / 'sheet-drag.png'))
                page.wait_for_timeout(140); page.mouse.up()
                page.wait_for_timeout(60); snap = sheet_state(); ok(not snap['hidden'] and not snap['closing'], f'below threshold snaps back open {snap}')
                page.wait_for_timeout(380); rest = sheet_state(); near(rest['y'], 0, 1, f'snapback returns y=0 {rest}'); near(rest['scrimOp'], 1, .02, f'snapback scrim restores {rest}')
                eq(page.locator('#e62SwipeSheet').get_attribute('style') or '', '', 'snapback clears inline styles')

                # 2) 按钮按压：100ms 按下 scale .97，松开恢复
                btn = page.locator('[data-e62-sheet-act="star"]'); bb = btn.bounding_box(); ok(bb, 'star button box')
                page.mouse.move(bb['x'] + bb['width']/2, bb['y'] + bb['height']/2); page.mouse.down(); page.wait_for_timeout(130)
                bt = btn.evaluate("el => { const cs=getComputedStyle(el); const m=new DOMMatrixReadOnly(cs.transform==='none'?'matrix(1,0,0,1,0,0)':cs.transform); return {a:m.a, td:cs.transitionDuration}; }")
                near(bt['a'], .97, .006, f'sheet button active scale .97 {bt}'); ok('0.1s' in bt['td'], f'press transition 100ms {bt}')
                sbox = page.locator('#e62SwipeSheet .e62-sheet').bounding_box()
                page.mouse.move(sbox['x'] + sbox['width']/2, sbox['y'] + 22); page.wait_for_timeout(120); page.mouse.up(); page.wait_for_timeout(160)
                page.wait_for_timeout(50)

                # 3) 关闭中可重抓：程序化关闭截图 + 快速轻甩后 25ms 重新抓住（页面内调度）
                page.evaluate("() => { window.__E62.closeSwipe(); return new Promise(r => setTimeout(r, 55)); }")
                page.screenshot(path=str(SHOTS / 'sheet-closing.png'))
                page.wait_for_function("() => document.getElementById('e62SwipeSheet').hidden === true", timeout=1500)
                open_sheet()
                sr = page.evaluate("""async () => {
                  const sleep = ms => new Promise(r => setTimeout(r, ms));
                  const sc = document.getElementById('e62SwipeSheet');
                  const sh = sc.querySelector('.e62-sheet');
                  const grip = sc.querySelector('.e62-sheet-grip');
                  const fire = (t, type, x, y, id) => t.dispatchEvent(new PointerEvent(type, {bubbles:true, cancelable:true, pointerId:id, pointerType:'touch', isPrimary:true, button:0, buttons:type==='pointerup'?0:1, clientX:x, clientY:y}));
                  const center = el => { const r=el.getBoundingClientRect(); return {x:r.x+r.width/2, y:r.y+r.height/2}; };
                  const read = () => { const s=document.getElementById('e62SwipeSheet'); const e=s.querySelector('.e62-sheet'); const cs=getComputedStyle(e); const m=new DOMMatrixReadOnly(cs.transform==='none'?'matrix(1,0,0,1,0,0)':cs.transform); return {hidden:s.hidden, closing:s.classList.contains('is-closing'), dragging:s.classList.contains('is-e126-dragging')||window.__E126.state().sheet.dragging, x:m.m41, y:m.m42, scrimPE:getComputedStyle(s).pointerEvents, sheetPE:cs.pointerEvents, scrimOp:parseFloat(getComputedStyle(s).opacity), anim:cs.animationName, state:window.__E126.state().sheet}; };
                  let c = center(grip);
                  fire(grip, 'pointerdown', c.x, c.y, 91);
                  for (let i=1;i<=4;i++){ await sleep(6); fire(document, 'pointermove', c.x, c.y + 54*i/4, 91); }
                  fire(document, 'pointerup', c.x, c.y + 54, 91);
                  await sleep(25);
                  const closing = read();
                  const c2 = center(grip);
                  fire(grip, 'pointerdown', c2.x, c2.y, 92);
                  await sleep(20);
                  const regrab = read();
                  for (let i=1;i<=5;i++){ await sleep(8); fire(document, 'pointermove', c2.x, c2.y - 400*i/5, 92); }
                  await sleep(140);
                  fire(document, 'pointerup', c2.x, c2.y - 400, 92);
                  await sleep(400);
                  const kept = read();
                  return {closing, regrab, kept};
                }""")
                cl, re, kept = sr['closing'], sr['regrab'], sr['kept']
                ok(not cl['hidden'], f'sheet stays mounted during exit {cl}')
                ok(cl['closing'], f'flick enters closing {cl}')
                eq(cl['anim'], 'none', f'closing sheet still transition-driven {cl}')
                eq(cl['scrimPE'], 'none', f'closing scrim lets background taps through {cl}')
                eq(cl['sheetPE'], 'auto', f'closing sheet remains grabbable {cl}')
                ok(not re['closing'] and re['dragging'], f're-grab during closing resumes drag {re}')
                ok(re['y'] > 20, f're-grab continues from presentation value (was {cl["y"]}, now {re["y"]})')
                ok(re['y'] <= cl['y'] + 5 or cl['y'] > 100, f're-grab never jumps to 0 (closing {cl["y"]}, regrab {re["y"]})')
                ok(not kept['hidden'] and not kept['closing'], f'pulled-up sheet stays open {kept}')
                near(kept['y'], 0, 1, f'pulled-up sheet y=0 {kept}')
                eq(kept['scrimPE'], 'auto', f'reopened sheet scrim interactive {kept}')

                # 4) 正常快速下拉关闭：220ms 后 hidden 且 inline/class 清理
                box = page.locator('#e62SwipeSheet .e62-sheet-grip').bounding_box(); x0 = box['x'] + box['width']/2; y0 = box['y'] + box['height']/2
                page.mouse.move(x0, y0); page.mouse.down(); page.wait_for_timeout(20)
                for i in range(1, 8):
                    page.mouse.move(x0, y0 + (threshold + 70) * i / 7); page.wait_for_timeout(8)
                page.mouse.up(); page.wait_for_timeout(40)
                ok(not page.locator('#e62SwipeSheet').is_hidden(), 'sheet visible right after release')
                page.wait_for_function("() => document.getElementById('e62SwipeSheet').hidden === true", timeout=1500)
                page.wait_for_timeout(40)
                fin = page.evaluate("() => { const sc=document.getElementById('e62SwipeSheet'), sh=sc.querySelector('.e62-sheet'); return {cls:sc.className, style:sc.getAttribute('style')||'', shStyle:sh.getAttribute('style')||'', hidden:sc.hidden}; }")
                eq(fin['hidden'], True, 'sheet hidden after exit'); ok('is-closing' not in fin['cls'], f'closing class cleaned {fin}'); eq(fin['style'], '', 'scrim inline cleaned'); eq(fin['shStyle'], '', 'sheet inline cleaned')
                ctx.close(); browser.close()
        test('E126-C 快捷面板：transition 驱动、1:1 拖动与 scrim 联动、速度关闭、关闭中可重抓、按钮按压缩放', sheet_gesture)

        def a11y_degrade():
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
                # reduced motion：快捷面板只留透明度短过渡、无位移、手势关闭
                ctx = browser.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True, reduced_motion='reduce')
                attach_errors(ctx, errors, external, 'reduced', srv.base); add_cookie(ctx, srv.base, cookie)
                page = ctx.new_page(); page.goto(srv.base + '/', wait_until='domcontentloaded')
                page.wait_for_function("() => window.__E126 && window.__E62 && window.YUNSHU_ME", timeout=20000)
                page.wait_for_function("() => document.querySelectorAll('#list .row').length >= 5", timeout=15000)
                fid = page.evaluate("() => document.querySelector('#list .row').dataset.id")
                r = page.evaluate("""(id) => { window.__E62.openSwipe(id); const sc=document.getElementById('e62SwipeSheet'), sh=sc.querySelector('.e62-sheet'); const cs=getComputedStyle(sh); return {motionOff:window.__E126.motionOff(), anim:cs.animationName, td:cs.transitionDuration, tf:cs.transform}; }""", fid)
                ok(r['motionOff'], f'reduced-motion detected {r}'); eq(r['anim'], 'none', f'reduced sheet anim none {r}')
                ok('0.16s' in r['td'] and '0.18s' not in r['td'], f'reduced sheet opacity-only 160ms {r}')
                eq(r['tf'], 'none', f'reduced sheet no transform {r}')
                page.wait_for_timeout(60)
                # 拖动被禁用：motionOff -> 不进入 dragging
                box = page.locator('#e62SwipeSheet .e62-sheet-grip').bounding_box(); ok(box, 'reduced grip box')
                page.mouse.move(box['x'] + box['width']/2, box['y'] + box['height']/2); page.mouse.down(); page.wait_for_timeout(25)
                for i in range(1, 5): page.mouse.move(box['x'] + box['width']/2, box['y'] + box['height']/2 + 30 * i / 4); page.wait_for_timeout(10)
                dg = page.evaluate("() => ({st:window.__E126.state().sheet, cls:document.getElementById('e62SwipeSheet').className, tf:getComputedStyle(document.querySelector('#e62SwipeSheet .e62-sheet')).transform})")
                ok(not dg['st']['dragging'], f'reduced drag disabled {dg}'); eq(dg['tf'], 'none', f'reduced no drag transform {dg}')
                page.mouse.up(); page.wait_for_timeout(50)
                page.evaluate("() => window.__E62.closeSwipe()")
                page.wait_for_timeout(25)
                ok(page.evaluate("() => document.getElementById('e62SwipeSheet').hidden === true"), 'reduced close is immediate (opacity fade skipped/motion off)')
                ctx.close()

                # data-anim=off：无 transition、无 transform、关闭即时
                ctx = browser.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True)
                attach_errors(ctx, errors, external, 'animoff', srv.base); add_cookie(ctx, srv.base, cookie)
                page = ctx.new_page(); page.goto(srv.base + '/', wait_until='domcontentloaded')
                page.wait_for_function("() => window.__E126 && window.__E62 && window.YUNSHU_ME", timeout=20000)
                page.wait_for_function("() => document.querySelectorAll('#list .row').length >= 5", timeout=15000)
                page.evaluate("() => { document.documentElement.dataset.anim='off'; }")
                fid = page.evaluate("() => document.querySelector('#list .row').dataset.id")
                a = page.evaluate("""(id) => { window.__E62.openSwipe(id); const sc=document.getElementById('e62SwipeSheet'), sh=sc.querySelector('.e62-sheet'); const cs=getComputedStyle(sh); return {motionOff:window.__E126.motionOff(), td:cs.transitionDuration, tf:cs.transform, hidden:sc.hidden}; }""", fid)
                ok(a['motionOff'], f'animoff detected {a}'); eq(a['td'], '0s', f'animoff sheet no transition {a}'); eq(a['tf'], 'none', f'animoff sheet no transform {a}'); ok(not a['hidden'], 'animoff sheet opened')
                page.evaluate("() => window.__E62.closeSwipe()")
                ok(page.evaluate("() => document.getElementById('e62SwipeSheet').hidden === true"), 'animoff close immediate')
                ctx.close()

                # 官网：reduced transparency / contrast / reduced motion 样式实际生效
                ctx = browser.new_context(viewport={'width': 1280, 'height': 860}, reduced_motion='reduce')
                attach_errors(ctx, errors, external, 'landing', srv.base)
                page = ctx.new_page(); page.goto(srv.base + '/landing.html', wait_until='domcontentloaded')
                page.wait_for_selector('.site-header', timeout=10000); page.wait_for_timeout(200)
                lr = page.evaluate("""() => { const h=document.querySelector('.site-header'); const cs=getComputedStyle(h); return {td:cs.transitionDuration, hasE126:!!document.getElementById('e126-landing-style')}; }""")
                ok(lr['hasE126'], 'landing E126 style present'); eq(lr['td'], '0s', f'reduced motion header transition none {lr}')
                base_c = page.evaluate("() => { const h=document.querySelector('.site-header'); const fc=document.querySelector('.f-card:not(.ink)'); const ink=document.querySelector('.f-card.ink'); return {hb:getComputedStyle(h).borderBottomColor, fb:fc?getComputedStyle(fc).borderColor:'', ib:ink?getComputedStyle(ink).borderColor:'', bf:getComputedStyle(h).backdropFilter || getComputedStyle(h).webkitBackdropFilter || 'none'}; }")
                # Chromium 支持 emulate_media contrast='more'；减少透明用 CDP 模拟确认媒体查询实际生效
                page.emulate_media(contrast='more'); page.wait_for_timeout(80)
                cr = page.evaluate("() => { const h=document.querySelector('.site-header'); const fc=document.querySelector('.f-card:not(.ink)'); const ink=document.querySelector('.f-card.ink'); return {hb:getComputedStyle(h).borderBottomColor, fb:fc?getComputedStyle(fc).borderColor:'', ib:ink?getComputedStyle(ink).borderColor:''}; }")
                ok(cr['hb'] != base_c['hb'], f'contrast more strengthens header border {base_c["hb"]} -> {cr["hb"]}')
                ok(cr['fb'] != base_c['fb'], f'contrast more strengthens f-card border {base_c["fb"]} -> {cr["fb"]}')
                ok(cr['ib'] != base_c['ib'] and '245' in cr['ib'], f'contrast more keeps light border on dark ink card {base_c["ib"]} -> {cr["ib"]}')
                cdp = ctx.new_cdp_session(page)
                cdp.send('Emulation.setEmulatedMedia', {'features': [{'name': 'prefers-reduced-transparency', 'value': 'reduce'}]})
                page.wait_for_timeout(80)
                rt = page.evaluate("() => { const h=document.querySelector('.site-header'); const cs=getComputedStyle(h); return {bf:cs.backdropFilter || cs.webkitBackdropFilter || 'none', bg:cs.backgroundColor}; }")
                eq(rt['bf'], 'none', f'reduced transparency disables header backdrop {rt} {base_c}')
                ok(rt['bg'] != 'rgba(0, 0, 0, 0)' and 'rgba(245' not in rt['bg'], f'reduced transparency uses solid paper bg {rt}')
                page.screenshot(path=str(SHOTS / 'landing-contrast.png'))
                ctx.close(); browser.close()
        test('E126-D 降级与无障碍：reduced-motion/data-anim=off 无位移且即时关闭，官网减少透明/增强对比/reduced-motion 生效', a11y_degrade)

        def clean():
            eq(errors, [], 'console/page errors: ' + str(errors[:6])); eq(external, [], 'external requests: ' + str(external[:6]))
        test('E126-E 全程零 console error / pageerror / 外部请求', clean)
    finally:
        srv.stop()

    passed = sum(1 for _, okk, _ in results if okk)
    print(f'\nE126 可打断手势验收：{passed}/{len(results)} 通过')
    sys.exit(0 if passed == len(results) else 1)

if __name__ == '__main__':
    main()