#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E71 媒体中心验收：时间线、图片/视频筛选、懒加载、可缩放灯箱、搜索、英文、手机与减弱动效。"""
import json, os, shutil, socket, subprocess, sys, time, urllib.request, urllib.error, uuid, hashlib, zlib, struct
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; CHROMIUM = '/usr/local/bin/chromium'; SHOTS = ROOT / '.tasks' / 'e71-media'; results = []
def ok(c, m=''):
    if not c: raise AssertionError(m or 'assertion failed')
def eq(a, b, m=''):
    if a != b: raise AssertionError(f'{m}: got {a!r}, expected {b!r}')
def test(n, fn):
    try: fn(); results.append((n, True, '')); print('✓ ' + n)
    except Exception as e:
        results.append((n, False, str(e))); print('✗ ' + n + ' :: ' + str(e)); import traceback; traceback.print_exc(limit=5)
def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p
class Server:
    def __init__(self):
        self.token = 'e71-token-' + uuid.uuid4().hex; self.tmp = ROOT / ('.tmp-e71-' + str(os.getpid())); self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'; self.proc = None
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
    if body is not None: data = json.dumps(body).encode(); h['Content-Type'] = 'application/json'
    elif raw is not None: data = raw
    req = urllib.request.Request(srv.base + path, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=12) as r: return r.status, json.loads(r.read() or b'{}'), dict(r.headers)
    except urllib.error.HTTPError as e:
        try: j = json.loads(e.read() or b'{}')
        except Exception: j = {}
        return e.code, j, dict(e.headers)
def login_cookie(srv, body):
    st, j, h = api(srv, 'POST', '/auth/login', body); eq(st, 200, f'login {st} {j}'); return h.get('Set-Cookie', '').split(';')[0]
def add_cookie(ctx, base, cookie):
    n, v = cookie.split('=', 1); ctx.add_cookies([{'name': n, 'value': v, 'url': base}])
def upload_api(srv, name, data, kind, mime, tok=None, cookie=None):
    fid = 'f' + uuid.uuid4().hex[:12]; buf = data.encode() if isinstance(data, str) else data
    kw = {'cookie': cookie} if cookie else {'tok': tok}
    st, j, _ = api(srv, 'POST', '/files', {'id':fid,'name':name,'kind':kind,'size':len(buf),'parent':'root','mime':mime}, **kw); ok(st in (200,201), f'create file {st} {j}')
    st, j, _ = api(srv, 'POST', f'/files/{fid}/uploads', {'size':len(buf),'parts':1,'mime':mime,'fingerprint':hashlib.sha256(buf).hexdigest()}, **kw); ok(st in (200,201), f'session {st} {j}')
    st, _, _ = api(srv, 'PUT', f'/uploads/{fid}/parts/0', raw=buf, headers={'Content-Type':'application/octet-stream'}, **kw); ok(st == 204, f'part {st}')
    st, j, _ = api(srv, 'POST', f'/uploads/{fid}/complete', {}, **kw); ok(st == 200, f'complete {st} {j}')
    return fid
def png_bytes(rgb, w=240, h=180):
    raw = b''.join(b'\x00' + bytes(rgb) * w for _ in range(h))
    def chunk(t, d): return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b'')
def attach_errors(ctx, errors, external, label, base):
    def on_page(page):
        page.on('pageerror', lambda e: errors.append(f'{label}:pageerror:{e}'))
        page.on('console', lambda m: errors.append(f'{label}:console:{m.text}') if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        page.on('request', lambda r: external.append(f'{label}:{r.url}') if not (r.url.startswith(base) or r.url.startswith('data:') or r.url.startswith('blob:') or r.url.startswith('chrome-extension:') or r.url.startswith('chrome:')) else None)
    ctx.on('page', on_page)

def main():
    from playwright.sync_api import sync_playwright
    SHOTS.mkdir(parents=True, exist_ok=True); srv = Server(); srv.start(); errors, external = [], []; browser = None
    try:
        admin_cookie = login_cookie(srv, {'user':'admin','token':srv.token})
        red = upload_api(srv, '红色主视觉.png', png_bytes((196,72,52)), 'image', 'image/png', tok=srv.token)
        green = upload_api(srv, '绿色田野.png', png_bytes((58,112,84)), 'image', 'image/png', tok=srv.token)
        vid = upload_api(srv, '现场记录.mp4', b'\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom' + b'\x00' * 64, 'video', 'video/mp4', tok=srv.token)
        # 无内容图片：应显示占位卡
        miss = 'f' + uuid.uuid4().hex[:12]
        st, j, _ = api(srv, 'POST', '/files', {'id':miss,'name':'缺失的照片.jpg','kind':'image','size':0,'parent':'root','mime':'image/jpeg'}, tok=srv.token); ok(st in (200,201), f'create missing {st} {j}')

        def api_contract():
            html = urllib.request.urlopen(srv.base + '/').read(); ok(b'e71-media-style' in html, 'index has e71 assets')
            st, j, _ = api(srv, 'GET', '/health'); ok(st == 200 and j.get('ok') is True, 'server alive')
        test('API：首页注入 E71 媒体模块，媒体内容可访问', api_contract)

        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])
            ctx = browser.new_context(viewport={'width':1440,'height':900}); add_cookie(ctx, srv.base, admin_cookie); attach_errors(ctx, errors, external, 'desktop', srv.base)
            page = ctx.new_page(); page.goto(srv.base + '/', wait_until='domcontentloaded')
            page.wait_for_function("() => window.__E71 && window.YUNSHU_ME && window.YUNSHU_ME.role==='admin'", timeout=15000); page.wait_for_timeout(1200)

            def enter_media():
                ok(page.locator('.nav-item[data-view="media"]').count() == 1, 'media nav injected')
                page.locator('.nav-item[data-view="media"]').click()
                page.wait_for_function("() => window.__E71.state().view==='media' && document.querySelector('#list.e71-media')", timeout=8000); page.wait_for_timeout(600)
                eq(page.locator('.e71-tile').count(), 4, 'media tiles total')
                eq(page.locator('.e71-chip[data-e71filter="all"]').inner_text().strip(), '全部 4', 'all chip count')
                eq(page.locator('.e71-chip[data-e71filter="image"]').inner_text().strip(), '图片 3', 'image chip count')
                eq(page.locator('.e71-chip[data-e71filter="video"]').inner_text().strip(), '视频 1', 'video chip count')
                ok(page.locator('.e71-month').count() >= 1, 'month timeline heading')
                ok('项' in page.locator('.e71-month').first.inner_text(), 'month count caption')
                ok(page.locator('.e71-tile[aria-label="缺失的照片.jpg"] .e71-fallback').count() == 1, 'missing tile fallback')
                ok(page.locator('.e71-tile[aria-label="红色主视觉.png"] img').count() == 1, 'image tile uses img')
                page.wait_for_function("() => { const i=document.querySelector('.e71-tile[aria-label=\"红色主视觉.png\"] img'); return i && i.complete && i.naturalWidth>0; }", timeout=8000)
                ok(page.locator('.e71-tile img[loading=\"lazy\"]').count() >= 2, 'lazy loading attr')
                ok(page.locator('.e71-tile.is-video').count() == 1, 'video tile marked')
                page.screenshot(path=str(SHOTS / 'desktop-media.png'))
            test('媒体中心：导航入口、月份时间线、总数/图片/视频计数、懒加载与缺失占位', enter_media)

            def filtering():
                page.locator('.e71-chip[data-e71filter="video"]').click(); page.wait_for_timeout(300)
                eq(page.locator('.e71-tile').count(), 1, 'video filter count'); eq(page.evaluate("() => window.__E71.state().filter"), 'video', 'filter state video')
                ok(page.locator('.e71-tile.is-video').count() == 1, 'video tile only')
                page.locator('.e71-chip[data-e71filter="image"]').click(); page.wait_for_timeout(300)
                eq(page.locator('.e71-tile').count(), 3, 'image filter count'); eq(page.locator('.e71-tile.is-video').count(), 0, 'no video in image filter')
                page.locator('.e71-chip[data-e71filter="all"]').click(); page.wait_for_timeout(300)
                eq(page.locator('.e71-tile').count(), 4, 'back to all')
                # 顶栏搜索联动
                page.locator('#search').fill('绿色'); page.wait_for_function("() => document.querySelectorAll('.e71-tile').length===1", timeout=5000); page.wait_for_timeout(250)
                ok(page.locator('.e71-tile[aria-label="绿色田野.png"]').count() == 1, 'search filters media by name')
                page.locator('#search').fill(''); page.wait_for_function("() => document.querySelectorAll('.e71-tile').length===4", timeout=5000); page.wait_for_timeout(250)
            test('筛选与搜索：视频/图片/全部切换，顶栏搜索实时过滤媒体', filtering)

            def lightbox():
                page.locator('.e71-tile[aria-label="红色主视觉.png"]').click(); page.wait_for_selector('#e71Lb img.e71-lb-img', timeout=5000); page.wait_for_timeout(250)
                eq(page.locator('#e71Lb').count(), 1, 'lightbox open')
                ok('红色主视觉.png' in page.locator('.e71-lb-name').inner_text(), 'lightbox name')
                eq(page.locator('#e71ZoomLabel').inner_text(), '100%', 'zoom initial')
                page.locator('#e71Lb [data-e71z="in"]').click(); page.wait_for_timeout(120)
                eq(page.locator('#e71ZoomLabel').inner_text(), '150%', 'zoom in 150'); eq(page.locator('#e71Lb').get_attribute('data-zoom'), '150', 'zoom dataset 150')
                page.locator('#e71Lb [data-e71z="in"]').click(); page.locator('#e71Lb [data-e71z="in"]').click(); page.locator('#e71Lb [data-e71z="in"]').click(); page.locator('#e71Lb [data-e71z="in"]').click(); page.locator('#e71Lb [data-e71z="in"]').click(); page.wait_for_timeout(120)
                eq(page.locator('#e71ZoomLabel').inner_text(), '400%', 'zoom capped below 500')
                page.screenshot(path=str(SHOTS / 'desktop-lightbox-zoom.png'))
                page.locator('#e71Lb [data-e71z="reset"]').click(); page.wait_for_timeout(100); eq(page.locator('#e71ZoomLabel').inner_text(), '100%', 'zoom reset')
                page.locator('#e71Lb [data-e71z="in"]').click(); page.wait_for_timeout(80)
                page.keyboard.press('0'); page.wait_for_timeout(100); eq(page.locator('#e71ZoomLabel').inner_text(), '100%', 'keyboard 0 reset')
                dl = page.locator('#e71Lb a.e71-lbbtn'); ok(dl.count() == 1 and dl.get_attribute('download') == '红色主视觉.png' and '/content' in dl.get_attribute('href'), f'download link {dl.get_attribute("href") if dl.count() else None}')
                idx0 = page.locator('.e71-lb-idx').inner_text(); page.keyboard.press('ArrowRight'); page.wait_for_timeout(250); idx1 = page.locator('.e71-lb-idx').inner_text(); ok(idx0 != idx1, 'arrow right changes item')
                page.keyboard.press('ArrowLeft'); page.wait_for_timeout(250); eq(page.locator('.e71-lb-idx').inner_text(), idx0, 'arrow left returns')
                page.keyboard.press('Escape'); page.wait_for_timeout(180); eq(page.locator('#e71Lb').count(), 0, 'Esc closes lightbox')
                # 打开详情：灯箱关闭并打开抽屉
                page.locator('.e71-tile[aria-label="红色主视觉.png"]').click(); page.wait_for_selector('#e71Lb [data-e71lb="detail"]'); page.locator('#e71Lb [data-e71lb="detail"]').click()
                page.wait_for_function("() => !document.getElementById('e71Lb') && document.getElementById('content').classList.contains('with-drawer')", timeout=5000)
            test('灯箱：缩放 100→150→400%、复位、键盘 0/←/→/Esc、下载链接与打开详情', lightbox)

            def english():
                page.locator('#langBtn').click(); page.wait_for_timeout(500)
                eq(page.locator('.nav-item[data-view="media"] .e71-navlabel').inner_text().strip(), 'Media', 'nav EN')
                txt = page.locator('.e71-bar').inner_text(); ok('All 4' in txt and 'Photos 3' in txt and 'Videos 1' in txt, f'english filter bar: {txt}')
                ok('items' in page.locator('.e71-month').first.inner_text().lower(), 'english month caption')
                page.screenshot(path=str(SHOTS / 'desktop-media-en.png'))
                page.locator('.e71-tile[aria-label="红色主视觉.png"]').click(); page.wait_for_selector('#e71Lb'); page.wait_for_timeout(200)
                ok('Previous' in page.locator('#e71Lb').inner_text() and 'Download' in page.locator('#e71Lb').inner_text(), 'lightbox EN labels')
                page.keyboard.press('Escape'); page.wait_for_timeout(150)
                page.locator('#langBtn').click(); page.wait_for_timeout(400)
            test('英文：导航、筛选条、月份计数与灯箱按钮同步英文', english)
            ctx.close()

            def mobile():
                mctx = browser.new_context(viewport={'width':390,'height':844}, is_mobile=True, has_touch=True); add_cookie(mctx, srv.base, admin_cookie); attach_errors(mctx, errors, external, 'mobile', srv.base)
                mp = mctx.new_page(); mp.goto(srv.base + '/', wait_until='domcontentloaded'); mp.wait_for_function("() => window.__E71 && window.YUNSHU_ME", timeout=15000); mp.wait_for_timeout(600)
                mp.locator('#menuBtn').click(); mp.wait_for_timeout(250); mp.locator('.nav-item[data-view="media"]').click()
                mp.wait_for_function("() => window.__E71.state().view==='media'", timeout=8000); mp.wait_for_timeout(500)
                eq(mp.locator('.e71-tile').count(), 4, 'mobile tiles')
                ok(mp.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"), 'mobile no horizontal overflow')
                for i in range(mp.locator('.e71-tile').count()):
                    bb = mp.locator('.e71-tile').nth(i).bounding_box(); ok(bb and bb['x'] >= -1 and bb['x'] + bb['width'] <= 391, f'tile fits {bb}')
                bb = mp.locator('.e71-bar').bounding_box(); ok(bb and bb['x'] >= -1 and bb['x'] + bb['width'] <= 391, f'bar fits {bb}')
                mp.screenshot(path=str(SHOTS / 'mobile-media.png'))
                mp.locator('.e71-tile[aria-label="红色主视觉.png"]').click(); mp.wait_for_selector('#e71Lb img.e71-lb-img', timeout=5000); mp.wait_for_timeout(250)
                ok(mp.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"), 'mobile lightbox no overflow')
                bb = mp.locator('#e71Lb .e71-lb-top').bounding_box(); ok(bb and bb['x'] >= -1 and bb['x'] + bb['width'] <= 391, f'lightbox top bar fits {bb}')
                mp.locator('#e71Lb [data-e71z="in"]').click(); mp.wait_for_timeout(150); eq(mp.locator('#e71ZoomLabel').inner_text(), '150%', 'mobile zoom in')
                mp.screenshot(path=str(SHOTS / 'mobile-lightbox.png'))
                mp.locator('#e71Lb [data-e71lb="close"]').click(); mp.wait_for_timeout(180); eq(mp.locator('#e71Lb').count(), 0, 'mobile close lightbox')
                mctx.close()
            test('手机 390×844：双列媒体网格、筛选条与灯箱缩放控件不溢出', mobile)

            def reduced():
                rctx = browser.new_context(viewport={'width':1280,'height':800}, reduced_motion='reduce'); add_cookie(rctx, srv.base, admin_cookie); attach_errors(rctx, errors, external, 'reduced', srv.base)
                rp = rctx.new_page(); rp.goto(srv.base + '/#/media', wait_until='domcontentloaded'); rp.wait_for_function("() => window.__E71 && window.__E71.state().view==='media' && document.querySelectorAll('.e71-tile').length===4", timeout=15000); rp.wait_for_timeout(300)
                anim = rp.locator('.e71-tile img').first.evaluate("el => getComputedStyle(el).transitionDuration")
                ok(all(float(x.strip().rstrip('s')) <= 0.001 for x in anim.split(',')), f'reduced tile transition {anim}')
                rp.locator('.e71-tile[aria-label="红色主视觉.png"]').click(); rp.wait_for_selector('#e71Lb'); anim2 = rp.locator('#e71Lb').evaluate("el => getComputedStyle(el).animationName"); eq(anim2, 'none', 'reduced lightbox animation none')
                rctx.close()
            test('深链 #/media 直达与减弱动效：动画/过渡禁用', reduced)
        ok(not errors, f'page errors: {errors[:5]}'); ok(not external, f'external requests: {external[:5]}')
    finally:
        try:
            if browser: browser.close()
        except Exception: pass
        srv.stop()
    passed = sum(1 for _, okk, _ in results if okk); print(f'\nE71 {passed}/{len(results)} passed')
    sys.exit(0 if passed == len(results) else 1)
if __name__ == '__main__': main()