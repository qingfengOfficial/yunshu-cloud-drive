#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E77 相册回忆幻灯片验收：媒体中心入口、全屏自动播放/进度条/控制/键盘/随机/英文/手机/减弱动效与 E71 回归。"""
import json, os, shutil, socket, struct, subprocess, sys, time, urllib.request, urllib.error, uuid, hashlib, zlib
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; CHROMIUM = '/usr/local/bin/chromium'; SHOTS = ROOT / '.tasks' / 'e77-memory'; results = []

def ok(c, m=''):
    if not c: raise AssertionError(m or 'assertion failed')
def eq(a, b, m=''):
    if a != b: raise AssertionError(f'{m}: got {a!r}, expected {b!r}')
def scale_x(m):
    try: return float(str(m).split('(')[1].split(',')[0])
    except Exception: return 0.0
def test(n, fn):
    try: fn(); results.append((n, True, '')); print('✓ ' + n)
    except Exception as e:
        results.append((n, False, str(e))); print('✗ ' + n + ' :: ' + str(e)); import traceback; traceback.print_exc(limit=6)

def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p

class Server:
    def __init__(self):
        self.token = 'e77-token-' + uuid.uuid4().hex; self.tmp = ROOT / ('.tmp-e77-' + str(os.getpid())); self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'; self.proc = None
    def start(self):
        self.port = free_port(); self.base = f'http://127.0.0.1:{self.port}'; self.tmp.mkdir(parents=True, exist_ok=True)
        cfg = {'port':self.port,'host':'127.0.0.1','accessMode':'account','dataDir':str(self.data),'token':self.token,'serveStatic':True,'injectToken':False,'quotaGB':0.6,'maxFileGB':0.1,'zipLimitGB':0.2,'downloadCacheGB':0.5,'versionMaxCount':2,'trashRetentionDays':30,'searchIndexMaxBytes':512*1024,'activityMaxEntries':160}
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

def api(srv, method, path, body=None, raw=None, headers=None, tok=None, cookie=None):
    h = dict(headers or {})
    if tok: h['Authorization'] = 'Bearer ' + tok
    if cookie: h['Cookie'] = cookie; h['Origin'] = srv.base
    data = None
    if body is not None: data = json.dumps(body).encode('utf-8'); h['Content-Type'] = 'application/json'
    elif raw is not None: data = raw
    r = urllib.request.Request(srv.base + path, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(r, timeout=12) as resp: return resp.status, json.loads(resp.read() or b'{}'), dict(resp.headers)
    except urllib.error.HTTPError as e:
        try: j = json.loads(e.read() or b'{}')
        except Exception: j = {}
        return e.code, j, dict(e.headers)

def login_cookie(srv, body):
    st, j, h = api(srv, 'POST', '/auth/login', body); eq(st, 200, f'login {st} {j}'); return h.get('Set-Cookie', '').split(';')[0]
def add_cookie(ctx, base, cookie):
    n, v = cookie.split('=', 1); ctx.add_cookies([{'name': n, 'value': v, 'url': base}])
def upload_api(srv, name, data, kind, mime, tok):
    fid = 'f' + uuid.uuid4().hex[:12]; buf = data.encode() if isinstance(data, str) else data
    st, j, _ = api(srv, 'POST', '/files', {'id':fid,'name':name,'kind':kind,'size':len(buf),'parent':'root','mime':mime}, tok=tok); ok(st in (200,201), f'create file {st} {j}')
    st, j, _ = api(srv, 'POST', f'/files/{fid}/uploads', {'size':len(buf),'parts':1,'mime':mime,'fingerprint':hashlib.sha256(buf).hexdigest()}, tok=tok); ok(st in (200,201), f'session {st} {j}')
    st, _, _ = api(srv, 'PUT', f'/uploads/{fid}/parts/0', raw=buf, headers={'Content-Type':'application/octet-stream'}, tok=tok); ok(st == 204, f'part {st}')
    st, j, _ = api(srv, 'POST', f'/uploads/{fid}/complete', {}, tok=tok); eq(st, 200, f'complete {st} {j}')
    return fid

def png_bytes(rgb, w=320, h=240, pattern=False):
    rows = []
    for y in range(h):
        row = bytearray(b'\x00')
        for x in range(w):
            if pattern:
                row += bytes(((rgb[0] + x * 40 // w) % 256, (rgb[1] + y * 30 // h) % 256, (rgb[2] + (x + y) * 20 // (w + h)) % 256))
            else: row += bytes(rgb)
        rows.append(bytes(row))
    raw = b''.join(rows)
    def chunk(t, d): return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b'')

def attach_errors(ctx, errors, external, label, base):
    def on_page(page):
        page.on('pageerror', lambda e: errors.append(f'{label}:pageerror:{e}'))
        page.on('console', lambda m: errors.append(f'{label}:console:{m.text}') if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        page.on('request', lambda r: external.append(f'{label}:{r.url}') if not (r.url.startswith(base) or r.url.startswith('data:') or r.url.startswith('blob:') or r.url.startswith('chrome-extension:') or r.url.startswith('chrome:')) else None)
    ctx.on('page', on_page)

def enter_media(page):
    page.wait_for_function("() => window.__E77 && window.__E71 && window.YUNSHU_ME && window.YUNSHU_ME.role==='admin'", timeout=15000); page.wait_for_timeout(700)
    page.locator('.nav-item[data-view=\"media\"]').click()
    page.wait_for_function("() => window.__E71.state().view==='media' && document.querySelector('#list.e71-media')", timeout=8000); page.wait_for_timeout(500)

def enter_media_mobile(mp):
    mp.wait_for_function("() => window.__E77 && window.__E71 && window.YUNSHU_ME", timeout=15000); mp.wait_for_timeout(600)
    mp.locator('#menuBtn').click(); mp.wait_for_timeout(250); mp.locator('.nav-item[data-view=\"media\"]').click()
    mp.wait_for_function("() => window.__E71.state().view==='media'", timeout=8000); mp.wait_for_timeout(500)

def wait_open_image(page, expect_index=None):
    page.wait_for_selector('#e77Story', timeout=5000)
    try:
        page.wait_for_function("""(ix) => { const st = window.__E77.state(); if (!st.open) return false; if (ix !== null && st.index !== ix) return false;
            const a = document.querySelectorAll('.e77-layer.is-on'); if (a.length !== 1) return false; const img = a[0]; return img.complete && img.naturalWidth > 0; }""", arg=expect_index, timeout=8000)
    except Exception as e:
        print('WAIT_OPEN_IMAGE_DIAG', expect_index, page.evaluate("""() => ({ state: window.__E77.state(), layers: [...document.querySelectorAll('.e77-layer')].map(x => ({id:x.id, on:x.classList.contains('is-on'), active:x.classList.contains('is-active'), complete:x.complete, nw:x.naturalWidth, src:(x.getAttribute('src')||'').slice(-40)})) })"""))
        raise
    page.wait_for_timeout(330)

def main():
    from playwright.sync_api import sync_playwright
    SHOTS.mkdir(parents=True, exist_ok=True)
    srv = Server(); srv.start(); errors, external = [], []; browser = None
    try:
        admin_cookie = login_cookie(srv, {'user':'admin','token':srv.token})
        imgs = [('01-红色主视觉.png', (196,72,52), True), ('02-绿色田野.png', (58,112,84), True), ('03-蓝色海岸.png', (42,86,140), True), ('04-金色日落.png', (196,150,52), False)]
        for nm, rgb, pat in imgs: upload_api(srv, nm, png_bytes(rgb, pattern=pat), 'image', 'image/png', tok=srv.token)
        upload_api(srv, '现场记录.mp4', b'\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom' + b'\x00' * 64, 'video', 'video/mp4', tok=srv.token)

        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])
            ctx = browser.new_context(viewport={'width':1440,'height':900}); add_cookie(ctx, srv.base, admin_cookie); attach_errors(ctx, errors, external, 'desktop', srv.base)
            page = ctx.new_page(); page.goto(srv.base + '/', wait_until='domcontentloaded')
            enter_media(page); state = {'page': page}

            def entry_and_open():
                ok(page.locator('#e77Play').count() == 1, 'memory play button injected once')
                ok('回忆播放' in page.locator('#e77Play').inner_text(), f'button label {page.locator("#e77Play").inner_text()}')
                ok(page.locator('.e71-bar #e77Play').count() == 1, 'button lives inside media bar')
                page.locator('.e71-chip[data-e71filter=\"image\"]').click()
                page.wait_for_function("() => window.__E71.state().filter === 'image'", timeout=5000); page.wait_for_timeout(350)
                expected = page.evaluate("() => window.__E71.items().map(x => ({id:x.id, name:x.name}))")
                eq(len(expected), 4, '4 filtered images'); state['expected'] = expected
                page.screenshot(path=str(SHOTS / 'desktop-media-entry.png'))
                page.locator('#e77Play').click(); wait_open_image(page, 0)
                eq(page.locator('#e77Story').count(), 1, 'story overlay open'); eq(page.locator('#e77Story').get_attribute('role'), 'dialog', 'dialog role')
                st = page.evaluate("() => window.__E77.state()"); eq(st['count'], 4, 'slideshow count 4'); eq(st['index'], 0, 'starts at first'); eq(st['name'], expected[0]['name'], 'first name'); eq(st['paused'], False, 'playing initially')
                eq(page.evaluate("() => window.__E77.list().map(x => x.name)"), [x['name'] for x in expected], 'slideshow order matches filtered items')
                eq(page.locator('#e77Count').inner_text(), '1 / 4', 'counter 1/4'); eq(page.locator('#e77Name').inner_text(), expected[0]['name'], 'caption name'); ok('年' in page.locator('#e77Date').inner_text(), f'caption date {page.locator("#e77Date").inner_text()}')
                eq(page.locator('#e77Dots .e77-dot').count(), 4, '4 dots'); eq(page.locator('#e77Dots .e77-dot.is-on').count(), 1, 'one active dot')
                eq(page.evaluate("() => document.body.style.overflow"), 'hidden', 'body scroll locked while open')
                ok(page.locator('.e77-layer.is-on.is-active').count() == 1, 'one active image layer')
                anim = page.evaluate("() => { const el = document.querySelector('.e77-layer.is-active'); return getComputedStyle(el).animationName; }")
                eq(anim, 'e77Ken', 'ken burns animation applied')
                bar = page.evaluate("""() => { const i = document.getElementById('e77Bar'); const c = getComputedStyle(i); return { name:c.animationName, dur:c.animationDuration, state:c.animationPlayState, transform:c.transform }; }""")
                eq(bar['name'], 'e77Bar', 'progress bar animation name'); eq(bar['dur'], '4s', 'default interval 4s duration'); eq(bar['state'], 'running', 'progress running')
                page.screenshot(path=str(SHOTS / 'desktop-slideshow.png'))
                # 进度条确实推进：间隔一小段时间取两次 transform
                m1 = page.evaluate("() => getComputedStyle(document.getElementById('e77Bar')).transform")
                page.wait_for_timeout(450)
                m2 = page.evaluate("() => getComputedStyle(document.getElementById('e77Bar')).transform")
                ok(scale_x(m2) > scale_x(m1) and scale_x(m2) > 0.03, f'progress bar advances: {m1} -> {m2}')
            test('入口与打开：媒体中心按钮注入一次，图片筛选后打开全屏层，顺序/计数/标题/圆点/滚动锁定/Ken Burns/进度条真实推进', entry_and_open)

            def autoplay_and_controls():
                expected = state['expected']; names = [x['name'] for x in expected]
                # 切换间隔：3/5/8 秒都写入状态，选 3 秒并等待真实自动切换
                for v, ms, dur in [('5000', 5000, '5s'), ('8000', 8000, '8s'), ('3000', 3000, '3s')]:
                    page.locator('#e77Interval').select_option(v); page.wait_for_timeout(80)
                    eq(page.evaluate("() => window.__E77.state().intervalMs"), ms, f'interval select {v}')
                eq(page.evaluate("() => getComputedStyle(document.getElementById('e77Bar')).animationDuration"), '3s', 'progress duration follows select')
                t0 = time.time()
                page.wait_for_function("() => window.__E77.state().index === 1", timeout=5200)
                elapsed = time.time() - t0
                ok(2.4 <= elapsed <= 5.0, f'auto advance timing expected ~3s got {elapsed:.2f}s')
                wait_open_image(page, 1)
                eq(page.locator('#e77Count').inner_text(), '2 / 4', 'counter advanced to 2/4'); eq(page.locator('#e77Name').inner_text(), names[1], 'second image name')
                bar = page.evaluate("() => { const c = getComputedStyle(document.getElementById('e77Bar')); return { name:c.animationName, dur:c.animationDuration, state:c.animationPlayState, transform:c.transform }; }")
                eq(bar['name'], 'e77Bar', 'progress reset animation'); eq(bar['dur'], '3s', 'progress duration after advance'); ok(scale_x(bar['transform']) < 0.6, f'progress reset near start: {bar["transform"]}')
                eq(page.locator('#e77Dots .e77-dot.is-on').get_attribute('data-e77dot'), '1', 'dot follows index')
                # 加快节奏验证暂停/继续
                page.evaluate("() => window.__E77.setInterval(700)")
                eq(page.evaluate("() => window.__E77.state().intervalMs"), 700, 'fast interval for control tests')
                page.locator('#e77PlayBtn').click(); page.wait_for_function("() => window.__E77.state().paused === true", timeout=2000)
                eq(page.locator('#e77PlayBtn').inner_text(), '播放', 'pause button shows Play'); eq(page.locator('#e77Story').get_attribute('data-paused'), '1', 'paused dataset'); eq(page.evaluate("() => getComputedStyle(document.getElementById('e77Bar')).animationPlayState"), 'paused', 'progress paused')
                idx = page.evaluate("() => window.__E77.state().index"); page.wait_for_timeout(1200)
                eq(page.evaluate("() => window.__E77.state().index"), idx, 'no auto advance while paused')
                page.locator('#e77PlayBtn').click(); page.wait_for_function("() => window.__E77.state().paused === false", timeout=2000)
                eq(page.locator('#e77PlayBtn').inner_text(), '暂停', 'resume button shows Pause'); eq(page.evaluate("() => getComputedStyle(document.getElementById('e77Bar')).animationPlayState"), 'running', 'progress resumed')
                page.wait_for_function("(ix) => window.__E77.state().index !== ix", arg=idx, timeout=2200)
                page.evaluate("() => window.__E77.setInterval(8000)")  # 后续控制测试不用自动跳
                # 下一张 / 上一张 / 圆点
                cur = page.evaluate("() => window.__E77.state().index")
                page.locator('#e77Next').click(); wait_open_image(page, (cur + 1) % 4)
                eq(page.locator('#e77Name').inner_text(), names[(cur + 1) % 4], 'next button advances')
                page.locator('#e77Prev').click(); wait_open_image(page, cur)
                eq(page.locator('#e77Name').inner_text(), names[cur], 'prev button returns')
                page.locator('#e77Dots [data-e77dot=\"0\"]').click(); wait_open_image(page, 0)
                eq(page.locator('#e77Count').inner_text(), '1 / 4', 'dot jumps to first')
                ok(page.locator('.e77-layer.is-on').count() == 1, 'still single active layer after switches')
            test('自动播放与控件：间隔 5/8/3 秒选择写入且 3 秒真实自动切到第 2 张并重置进度条；暂停不前进/继续恢复；下一张、上一张、圆点跳转生效', autoplay_and_controls)

            def keyboard_and_regression():
                # 键盘：→ 下一张、← 上一张、空格暂停/继续、Esc 关闭恢复滚动
                page.keyboard.press('ArrowRight'); wait_open_image(page, 1); eq(page.evaluate("() => window.__E77.state().index"), 1, 'ArrowRight next')
                page.keyboard.press('ArrowLeft'); wait_open_image(page, 0); eq(page.evaluate("() => window.__E77.state().index"), 0, 'ArrowLeft prev')
                page.keyboard.press('Space'); page.wait_for_function("() => window.__E77.state().paused === true", timeout=2000); eq(page.locator('#e77PlayBtn').inner_text(), '播放', 'Space pauses')
                page.keyboard.press('Space'); page.wait_for_function("() => window.__E77.state().paused === false", timeout=2000); eq(page.locator('#e77PlayBtn').inner_text(), '暂停', 'Space resumes')
                ok(page.locator('#e71Lb').count() == 0, 'E71 lightbox not triggered by slideshow keys')
                page.keyboard.press('Escape'); page.wait_for_function("() => !document.getElementById('e77Story') && window.__E77.state().open === false", timeout=3000); page.wait_for_timeout(150)
                eq(page.locator('#e77Story').count(), 0, 'Esc closes slideshow'); eq(page.evaluate("() => document.body.style.overflow"), '', 'body scroll restored')
                ok(page.locator('#e77Play').is_visible(), 'media bar entry still visible after close')
                # E71 回归：灯箱仍能打开并 Esc 关闭
                page.locator('.e71-tile').first.click(); page.wait_for_selector('#e71Lb', timeout=5000); page.wait_for_timeout(200)
                ok(page.locator('#e71Lb img.e71-lb-img').count() == 1, 'E71 lightbox still opens'); page.keyboard.press('Escape'); page.wait_for_function("() => !document.getElementById('e71Lb')", timeout=3000)
                page.wait_for_timeout(150); ok(page.locator('#e77Play').count() == 1, 'no duplicate play button after close')
            test('键盘与 E71 回归：←/→ 切换、空格暂停恢复、Esc 关闭并恢复页面滚动；底层媒体灯箱仍可打开关闭且按钮不重复', keyboard_and_regression)

            def shuffle_and_close():
                page.locator('#e77Play').click(); wait_open_image(page, 0)
                page.locator('#e77ShuffleBtn').click(); page.wait_for_function("() => window.__E77.state().shuffle === true", timeout=2000)
                ok('is-on' in (page.locator('#e77ShuffleBtn').get_attribute('class') or ''), 'shuffle active style'); eq(page.locator('#e77ShuffleBtn').get_attribute('aria-pressed'), 'true', 'shuffle pressed'); eq(page.locator('#e77ShuffleBtn').get_attribute('aria-label'), '随机播放：开', 'shuffle aria on')
                page.evaluate("() => window.__E77.setInterval(8000)")
                seen = [page.evaluate("() => window.__E77.state().index")]
                for _ in range(4):
                    prev = seen[-1]; page.locator('#e77Next').click()
                    page.wait_for_function("(p) => window.__E77.state().index !== p", arg=prev, timeout=2000); page.wait_for_timeout(280)
                    nxt = page.evaluate("() => window.__E77.state().index"); ok(nxt != prev, 'shuffle next must differ from current'); seen.append(nxt)
                ok(len(set(seen)) >= 2, f'shuffle moves around {seen}')
                page.locator('#e77ShuffleBtn').click(); page.wait_for_function("() => window.__E77.state().shuffle === false", timeout=2000)
                eq(page.locator('#e77ShuffleBtn').get_attribute('aria-label'), '随机播放：关', 'shuffle aria off')
                cur = page.evaluate("() => window.__E77.state().index"); page.locator('#e77Next').click()
                page.wait_for_function("(exp) => window.__E77.state().index === exp", arg=(cur + 1) % 4, timeout=2500); eq(page.evaluate("() => window.__E77.state().index"), (cur + 1) % 4, 'sequential next after shuffle off')
                page.locator('#e77Close').click(); page.wait_for_function("() => !document.getElementById('e77Story') && window.__E77.state().open === false", timeout=3000); page.wait_for_timeout(120)
                eq(page.evaluate("() => document.body.style.overflow"), '', 'scroll restored after close button')
            test('随机与关闭：随机按钮样式/aria/状态切换，随机下一张绝不等于当前；关闭后恢复顺序切换并可关闭恢复滚动', shuffle_and_close)

            def english():
                page.locator('#langBtn').click(); page.wait_for_timeout(550)
                ok('Play memories' in page.locator('#e77Play').inner_text(), f'entry button EN {page.locator("#e77Play").inner_text()}')
                page.locator('#e77Play').click(); wait_open_image(page, 0)
                eq(page.locator('#e77Kicker').text_content(), 'Memory slideshow', 'kicker EN'); eq(page.locator('#e77Count').inner_text(), '1 / 4', 'counter EN'); eq(page.locator('#e77PlayBtn').inner_text(), 'Pause', 'play btn EN'); eq(page.locator('#e77Prev').get_attribute('aria-label'), 'Previous', 'prev aria EN'); eq(page.locator('#e77Next').get_attribute('aria-label'), 'Next', 'next aria EN'); eq(page.locator('#e77ShuffleBtn').inner_text(), 'Shuffle', 'shuffle EN'); eq([x.inner_text() for x in page.locator('#e77Interval option').all()], ['3s', '4s', '5s', '8s'], 'interval options EN')
                ok('2026' in page.locator('#e77Date').inner_text() or 'Dec' in page.locator('#e77Date').inner_text() or '2026' in page.locator('#e77Date').inner_text(), f'date EN {page.locator("#e77Date").inner_text()}')
                page.screenshot(path=str(SHOTS / 'desktop-slideshow-en.png'))
                page.keyboard.press('Escape'); page.wait_for_function("() => !document.getElementById('e77Story')", timeout=3000); page.wait_for_timeout(150)
                page.locator('#langBtn').click(); page.wait_for_timeout(500)
                ok('回忆播放' in page.locator('#e77Play').inner_text(), 'entry zh restored')
            test('英文：入口、标题、计数、暂停/上下张 aria、随机与间隔选项全部同步英文，关闭后恢复中文', english)

            def anim_off_attr():
                # data-anim="off"：禁用 Ken Burns 与进度条动画
                page.evaluate("() => document.documentElement.setAttribute('data-anim', 'off')")
                page.locator('#e77Play').click(); wait_open_image(page, 0); page.wait_for_timeout(250)
                anim = page.evaluate("() => { const l = document.querySelector('.e77-layer.is-active'); const b = document.getElementById('e77Bar'); return { layer:getComputedStyle(l).animationName, story:getComputedStyle(document.getElementById('e77Story')).animationName, barAnim:getComputedStyle(b).animationName, barStyleAnim:b.style.animation, barTransform:getComputedStyle(b).transform }; }")
                eq(anim['layer'], 'none', 'data-anim off disables ken burns'); eq(anim['story'], 'none', 'data-anim off disables story fade'); eq(anim['barAnim'], 'none', 'data-anim off disables progress animation'); ok(anim['barTransform'] in ('matrix(1, 0, 0, 1, 0, 0)', 'none'), f'progress static full when anim off: {anim["barTransform"]}')
                page.keyboard.press('Escape'); page.wait_for_function("() => !document.getElementById('e77Story')", timeout=3000); page.wait_for_timeout(150)
                page.evaluate("() => document.documentElement.removeAttribute('data-anim')")
                # 恢复后动效回来
                page.locator('#e77Play').click(); wait_open_image(page, 0); page.wait_for_timeout(200)
                eq(page.evaluate("() => getComputedStyle(document.querySelector('.e77-layer.is-active')).animationName"), 'e77Ken', 'animation returns after removing data-anim off')
                page.keyboard.press('Escape'); page.wait_for_function("() => !document.getElementById('e77Story')", timeout=3000)
            test('data-anim="off"：关闭回忆层入场、Ken Burns 与进度条动画并静态显示进度；移除后动效恢复', anim_off_attr)
            ctx.close()

            def reduced_motion():
                rctx = browser.new_context(viewport={'width':1280,'height':800}, reduced_motion='reduce'); add_cookie(rctx, srv.base, admin_cookie); attach_errors(rctx, errors, external, 'reduced', srv.base)
                rp = rctx.new_page(); rp.goto(srv.base + '/', wait_until='domcontentloaded'); enter_media(rp)
                rp.locator('.e71-chip[data-e71filter=\"image\"]').click(); rp.wait_for_timeout(300)
                rp.locator('#e77Play').click(); wait_open_image(rp, 0); rp.wait_for_timeout(300)
                info = rp.evaluate("() => { const l = document.querySelector('.e77-layer.is-active'); const b = document.getElementById('e77Bar'); const c = getComputedStyle(l); return { layerAnim:c.animationName, layerTransform:c.transform, storyAnim:getComputedStyle(document.getElementById('e77Story')).animationName, barAnim:getComputedStyle(b).animationName, barTransform:getComputedStyle(b).transform, barStyleAnim:b.style.animation }; }")
                eq(info['layerAnim'], 'none', 'reduced motion disables Ken Burns'); ok(info['layerTransform'] in ('none', 'matrix(1, 0, 0, 1, 0, 0)'), f'reduced layer untransformed {info["layerTransform"]}'); eq(info['storyAnim'], 'none', 'reduced motion disables overlay fade'); eq(info['barAnim'], 'none', 'reduced motion disables progress animation'); ok(info['barTransform'] in ('matrix(1, 0, 0, 1, 0, 0)', 'none'), f'reduced progress static full {info["barTransform"]}')
                # 交互仍可用
                rp.keyboard.press('ArrowRight'); wait_open_image(rp, 1); eq(rp.evaluate("() => window.__E77.state().index"), 1, 'keyboard next works under reduced motion')
                rp.screenshot(path=str(SHOTS / 'desktop-slideshow-reduced.png'))
                rp.keyboard.press('Escape'); rp.wait_for_function("() => !document.getElementById('e77Story')", timeout=3000)
                rctx.close()
            test('prefers-reduced-motion：入场/Ken Burns/进度条动画关闭且图片无缩放，键盘切换仍可用', reduced_motion)

            def mobile():
                mctx = browser.new_context(viewport={'width':390,'height':844}, is_mobile=True, has_touch=True); add_cookie(mctx, srv.base, admin_cookie); attach_errors(mctx, errors, external, 'mobile', srv.base)
                mp = mctx.new_page(); mp.goto(srv.base + '/', wait_until='domcontentloaded'); enter_media_mobile(mp)
                mp.locator('.e71-chip[data-e71filter=\"image\"]').click(); mp.wait_for_timeout(300)
                ok(mp.locator('#e77Play').count() == 1, 'mobile entry present')
                box = mp.locator('#e77Play').bounding_box(); ok(box and box['x'] >= -1 and box['x'] + box['width'] <= 391, f'mobile play btn fits {box}')
                ok(mp.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"), 'mobile media view no overflow before open')
                mp.locator('#e77Play').tap(); wait_open_image(mp, 0); mp.wait_for_timeout(250)
                ok(mp.evaluate("() => { const s = document.getElementById('e77Story'); return s.getBoundingClientRect().width <= innerWidth + 1 && document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1; }"), 'mobile slideshow fits viewport')
                for sel in ['#e77Prev', '#e77PlayBtn', '#e77Next', '#e77Interval', '#e77ShuffleBtn', '#e77Close']:
                    bb = mp.locator(sel).bounding_box(); ok(bb and bb['x'] >= -1 and bb['x'] + bb['width'] <= 391 and bb['y'] >= 0 and bb['y'] + bb['height'] <= 845, f'mobile control {sel} inside viewport: {bb}')
                bb = mp.locator('#e77Name').bounding_box(); ok(bb and bb['x'] >= -1 and bb['x'] + bb['width'] <= 391, f'mobile caption fits {bb}')
                ok(mp.locator('.e77-layer.is-on').count() == 1, 'mobile image layer visible')
                mp.screenshot(path=str(SHOTS / 'mobile-slideshow.png'))
                # 触屏方向键/滑动：JS 派发 pointerdown/pointerup 验证滑动切换
                i0 = mp.evaluate("() => window.__E77.state().index")
                mp.evaluate("""() => { const s = document.getElementById('e77Stage'); s.dispatchEvent(new PointerEvent('pointerdown', {bubbles:true, clientX:300, clientY:400, pointerId:7, pointerType:'touch'})); s.dispatchEvent(new PointerEvent('pointerup', {bubbles:true, clientX:90, clientY:405, pointerId:7, pointerType:'touch'})); }""")
                mp.wait_for_function("(p) => window.__E77.state().index !== p", arg=i0, timeout=2500); mp.wait_for_timeout(350)
                eq(mp.evaluate("() => window.__E77.state().index"), (i0 + 1) % 4, 'swipe left goes next')
                mp.evaluate("""() => { const s = document.getElementById('e77Stage'); s.dispatchEvent(new PointerEvent('pointerdown', {bubbles:true, clientX:80, clientY:400, pointerId:8, pointerType:'touch'})); s.dispatchEvent(new PointerEvent('pointerup', {bubbles:true, clientX:310, clientY:398, pointerId:8, pointerType:'touch'})); }""")
                mp.wait_for_function("(p) => window.__E77.state().index === p", arg=i0, timeout=2500); mp.wait_for_timeout(200)
                eq(mp.evaluate("() => window.__E77.state().index"), i0, 'swipe right goes prev')
                # 点击控制条暂停/继续
                mp.locator('#e77PlayBtn').tap(); mp.wait_for_function("() => window.__E77.state().paused === true", timeout=2000); eq(mp.locator('#e77PlayBtn').inner_text(), '播放', 'mobile tap pauses')
                mp.screenshot(path=str(SHOTS / 'mobile-slideshow-controls.png'))
                mp.locator('#e77PlayBtn').tap(); mp.wait_for_function("() => window.__E77.state().paused === false", timeout=2000)
                mp.locator('#e77Close').tap(); mp.wait_for_function("() => !document.getElementById('e77Story') && window.__E77.state().open === false", timeout=3000); mp.wait_for_timeout(150)
                eq(mp.evaluate("() => document.body.style.overflow"), '', 'mobile scroll restored')
                ok(mp.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"), 'mobile media view no overflow after close')
                ok(mp.locator('.e71-tile').count() == 4, 'mobile media tiles intact after close')
                mctx.close()
            test('手机 390×844：入口/全屏层/控件/标题均在视口内不溢出，左滑下一张、右滑上一张，点按暂停/继续与关闭恢复滚动', mobile)

        ok(not errors, f'page errors: {errors[:5]}'); ok(not external, f'external requests: {external[:5]}')
    finally:
        try:
            if browser: browser.close()
        except Exception: pass
        srv.stop()
    passed = sum(1 for _, okk, _ in results if okk); print(f'\nE77 {passed}/{len(results)} passed')
    sys.exit(0 if passed == len(results) else 1)
if __name__ == '__main__': main()
