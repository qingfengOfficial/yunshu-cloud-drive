#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E53 访客链路与公共版边界验收（Playwright / Chromium，隔离临时数据与随机端口）。
运行：python3 tests/e53-visitor-check.py
覆盖：/s/<slug> 浏览器跳转与 JSON API 契约、真实访客分享页（桌面/手机/预览/下载/留言）、
      提取码错误→正确与错误码清理、失效/撤销分享、公共模式账本接口与前端隔离、账户账本回归。
"""
import hashlib, json, os, shutil, socket, subprocess, sys, time, urllib.request, urllib.error, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHROMIUM = '/usr/local/bin/chromium'
SHOTS = ROOT / '.tasks' / 'e53-visitor'
results = []


def ok(cond, msg):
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
        import traceback; traceback.print_exc(limit=4)


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


class Server:
    def __init__(self, name, mode='account'):
        self.name = name; self.mode = mode
        self.token = 'e53-token-' + uuid.uuid4().hex
        self.tmp = ROOT / ('.tmp-e53-' + name + '-' + str(os.getpid()))
        self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'
        self.proc = None; self.port = 0; self.base = ''

    def start(self):
        self.port = free_port(); self.base = f'http://127.0.0.1:{self.port}'
        self.tmp.mkdir(parents=True, exist_ok=True)
        cfg = {'port': self.port, 'host': '127.0.0.1', 'accessMode': self.mode, 'dataDir': str(self.data),
               'token': self.token, 'serveStatic': True, 'injectToken': True, 'quotaGB': 1,
               'maxFileGB': 0.1, 'zipLimitGB': 0.2, 'downloadCacheGB': 0.5, 'versionMaxCount': 2,
               'trashRetentionDays': 30, 'searchIndexMaxBytes': 512 * 1024, 'activityMaxEntries': 120}
        if self.mode == 'public':
            cfg['publicName'] = '云枢 · 公共投递'; cfg['publicOwner'] = 'public'
        self.cfg.write_text(json.dumps(cfg, ensure_ascii=False, indent=2))
        env = dict(os.environ); env.update({'PORT': str(self.port), 'HOST': '127.0.0.1',
            'YUNSHU_CONFIG': str(self.cfg), 'YUNSHU_TOKEN': self.token,
            'YUNSHU_ACCESS_MODE': self.mode, 'DATA_DIR': str(self.data), 'YUNSHU_SESSION_HOURS': '1'})
        self.proc = subprocess.Popen(['node', 'server.js'], cwd=str(ROOT), env=env,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(120):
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


def api(srv, method, path, body=None, raw=None, headers=None, token=True):
    hd = dict(headers or {})
    if token: hd['Authorization'] = 'Bearer ' + srv.token
    data = raw
    if body is not None:
        hd.setdefault('Content-Type', 'application/json'); data = json.dumps(body).encode()
    req = urllib.request.Request(srv.base + path, data=data, headers=hd, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            buf = r.read(); ct = r.headers.get('Content-Type', '')
            return r.status, (json.loads(buf) if ('json' in ct and buf) else buf)
    except urllib.error.HTTPError as e:
        buf = e.read()
        try: return e.code, json.loads(buf)
        except Exception: return e.code, buf


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def raw_get(srv, path, accept=None):
    """不跟随 302 的原始 GET，用于校验分享页跳转与 JSON 契约。"""
    hd = {'Accept': accept} if accept else {}
    req = urllib.request.Request(srv.base + path, headers=hd, method='GET')
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(req, timeout=15) as r:
            buf = r.read(); return r.status, dict(r.headers), buf
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def create_folder(srv, name):
    fid = 'd' + uuid.uuid4().hex[:12]
    st, js = api(srv, 'POST', '/files', {'id': fid, 'name': name, 'kind': 'folder', 'size': 0, 'parent': 'root'})
    ok(st in (200, 201), f'create folder {st} {js}')
    return fid


def upload_file(srv, name, text, parent='root'):
    fid = 'f' + uuid.uuid4().hex[:12]
    buf = text.encode('utf-8')
    st, js = api(srv, 'POST', '/files', {'id': fid, 'name': name, 'kind': 'code', 'size': 0, 'parent': parent, 'mime': 'text/plain'})
    ok(st in (200, 201), f'add file {st} {js}')
    fp = hashlib.sha256(buf).hexdigest()
    st, js = api(srv, 'POST', f'/files/{fid}/uploads', {'size': len(buf), 'parts': 1, 'mime': 'text/plain', 'fingerprint': fp})
    ok(st in (200, 201), f'create upload {st} {js}')
    up = js.get('uploadId') or fid
    st, _ = api(srv, 'PUT', f'/uploads/{up}/parts/0', raw=buf, headers={'Content-Type': 'application/octet-stream'})
    eq(st, 204, 'put part')
    st, js = api(srv, 'POST', f'/uploads/{up}/complete', {})
    eq(st, 200, f'complete {js}')
    return fid


def attach_errors(ctx, collector, label, ignore_network=False):
    def on_page(page):
        page.on('console', lambda m: collector.append(f'{label}:console:{m.text}')
                if m.type == 'error' and not (ignore_network and m.text.startswith('Failed to load resource')) else None)
        page.on('pageerror', lambda e: collector.append(f'{label}:pageerror:{e}'))
    ctx.on('page', on_page)


def no_overflow(page):
    return page.evaluate("() => ({doc: document.documentElement.scrollWidth - innerWidth, body: document.body.scrollWidth - innerWidth})")


def main():
    from playwright.sync_api import sync_playwright
    SHOTS.mkdir(parents=True, exist_ok=True)
    acct = Server('acct', 'account'); pub = Server('pub', 'public')
    errors = []
    try:
        acct.start()
        fid = upload_file(acct, '访客报告.md', '# 分享页真实验收\n\n这是分享内容，供真实访客读取。')
        st, sh = api(acct, 'POST', '/shares', {'ids': [fid], 'perm': 'download', 'expiryDays': 7,
                                               'allowComments': True, 'name': 'E53 分享验收'})
        eq(st, 201, 'create share'); slug = sh['slug']
        st, shc = api(acct, 'POST', '/shares', {'ids': [fid], 'perm': 'view', 'expiryDays': 7,
                                                'allowComments': False, 'code': '2468', 'name': 'E53 提取码分享'})
        eq(st, 201, 'create code share'); cslug = shc['slug']
        st, shr = api(acct, 'POST', '/shares', {'ids': [fid], 'perm': 'download', 'expiryDays': 7, 'name': 'E53 撤销分享'})
        eq(st, 201, 'create revoked share'); rslug = shr['slug']
        st, _ = api(acct, 'DELETE', '/shares/' + rslug); eq(st, 204, 'revoke share')

        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])

            def t_api_contract():
                st, hd, buf = raw_get(acct, '/s/' + slug, 'application/json')
                eq(st, 200, '/s json accept status'); ok('application/json' in hd.get('Content-Type', ''), 'json content-type')
                data = json.loads(buf); eq(data.get('slug'), slug, 'json slug'); eq(len(data.get('items') or []), 1, 'json items')
                st, hd, _ = raw_get(acct, '/s/' + slug, 'text/html,application/xhtml+xml')
                eq(st, 302, 'html accept redirect'); ok(hd.get('Location', '').startswith('/?share=' + slug), 'redirect location: ' + str(hd.get('Location')))
                st, hd, _ = raw_get(acct, '/s/' + slug + '/view')
                eq(st, 302, '/view redirect'); ok(hd.get('Location') == '/?share=' + slug, 'view location')
                st, hd, _ = raw_get(acct, '/s/' + cslug + '/view?code=2468')
                eq(st, 302, 'view code redirect'); eq(hd.get('Location'), '/?share=' + cslug + '&code=2468', 'code preserved')
                st, _, _ = raw_get(acct, '/s/nonexistentx')
                eq(st, 404, 'json 404 unchanged'); st, _, _ = raw_get(acct, '/s/nonexistentx', 'text/html')
                eq(st, 302, 'html invalid redirects to friendly page')
                # POST 留言等既有行为不变
                st, js = api(acct, 'POST', f'/s/{slug}/comments', {'name': '接口回归', 'text': 'API 留言仍可用'}, token=False)
                eq(st, 201, 'comment api unchanged')
            test('接口契约：/s/<slug> JSON 保持不变，HTML 请求与 /s/<slug>/view 跳转真人分享页', t_api_contract)

            dctx = browser.new_context(viewport={'width': 1440, 'height': 900}); attach_errors(dctx, errors, 'share-desktop')
            dpage = dctx.new_page()

            def t_share_desktop():
                dpage.goto(acct.base + '/s/' + slug, wait_until='domcontentloaded')
                dpage.wait_for_selector('#e12Share .e12-title', timeout=15000)
                dpage.wait_for_timeout(450)
                ok('?share=' + slug in dpage.url, 'browser should land on ?share=: ' + dpage.url)
                eq(dpage.locator('.e12-title').inner_text(), 'E53 分享验收', 'share title')
                eq(dpage.locator('.e12-row').count(), 1, 'share rows')
                body = dpage.locator('#e12Share').inner_text()
                ok('访客报告.md' in body and '可预览与下载' in body, 'share content text')
                bb = dpage.locator('.e12-badge.is-seal').bounding_box()
                ok(bb and bb['height'] < 40 and bb['width'] > 60, f'share seal badge should be pill not squeezed: {bb}')
                eq(dpage.locator('.e12-badge.seal').count(), 0, 'share badge must not collide with global .seal')
                dl = dpage.locator('.e12-row a.e12-btn.primary')
                eq(dl.count(), 1, 'download link'); ok('/s/' + slug + '/content/' + fid in (dl.get_attribute('href') or ''), 'download href')
                dpage.locator('.e12-row [data-e12pv]').click()
                dpage.wait_for_selector('#e12Lb #e12TextBody pre', timeout=8000)
                ok('分享页真实验收' in dpage.locator('#e12Lb #e12TextBody').inner_text(), 'text preview body')
                dpage.locator('#e12Lb [data-e12close]').click(); dpage.wait_for_timeout(120)
                dpage.fill('#e12CommentName', 'E53访客')
                dpage.fill('#e12CommentText', '真实访客留言验收通过')
                dpage.locator('#e12CommentForm button[type=submit]').click()
                dpage.wait_for_function("() => document.querySelector('#e12CommentList').textContent.includes('真实访客留言验收通过')", timeout=8000)
                eq(dpage.locator('#e12CommentMsg').inner_text(), '留言已发布', 'comment status')
                ok('1 条' in dpage.locator('#e12CommentCount').inner_text() or '2 条' in dpage.locator('#e12CommentCount').inner_text(), 'comment count updated')
                dpage.screenshot(path=str(SHOTS / 'share-desktop.png'), full_page=True)
                # /s/<slug>/view 同样直达页面
                dpage.goto(acct.base + '/s/' + slug + '/view', wait_until='domcontentloaded')
                dpage.wait_for_selector('#e12Share .e12-title', timeout=15000); dpage.wait_for_timeout(250)
                ok('?share=' + slug in dpage.url, '/view should redirect to share page')
            test('桌面访客：/s/<slug> 跳转真人分享页，列表、文本预览、下载链接、留言均可用', t_share_desktop)
            dctx.close()

            mctx = browser.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True)
            attach_errors(mctx, errors, 'share-mobile')
            mpage = mctx.new_page()

            def t_share_mobile():
                mpage.goto(acct.base + '/s/' + slug, wait_until='domcontentloaded')
                mpage.wait_for_selector('#e12Share .e12-title', timeout=15000); mpage.wait_for_timeout(420)
                eq(mpage.locator('.e12-title').inner_text(), 'E53 分享验收', 'mobile share title')
                eq(mpage.locator('.e12-row').count(), 1, 'mobile share rows')
                ov = no_overflow(mpage)
                ok(ov['doc'] <= 1 and ov['body'] <= 1, f"share mobile overflow: {ov}")
                ok(mpage.locator('.e12-row a.e12-btn.primary').is_visible(), 'mobile download link visible')
                mpage.screenshot(path=str(SHOTS / 'share-mobile.png'), full_page=True)
            test('手机 390×844：分享页列表与下载入口可用、无横向溢出', t_share_mobile)
            mctx.close()

            gctx = browser.new_context(viewport={'width': 1280, 'height': 900})
            attach_errors(gctx, errors, 'share-gate', ignore_network=True)
            gpage = gctx.new_page()

            def t_share_code():
                gpage.goto(acct.base + '/s/' + cslug, wait_until='domcontentloaded')
                gpage.wait_for_selector('#e12Share .e12-gate #e12Code', timeout=15000); gpage.wait_for_timeout(250)
                ok('?share=' + cslug in gpage.url, 'code share redirect')
                ok('需要提取码' in gpage.locator('.e12-gate').inner_text(), 'code gate shown')
                gpage.fill('#e12Code', '0000'); gpage.click('#e12CodeGo')
                gpage.wait_for_function("() => document.querySelector('.e12-gate') && document.querySelector('.e12-gate').textContent.includes('提取码不正确，请重新输入')", timeout=8000)
                gpage.wait_for_timeout(200)
                ok(gpage.evaluate("(k) => sessionStorage.getItem(k) === null", 'yunshu.share.code.' + cslug), 'wrong code should be cleared from sessionStorage')
                gpage.screenshot(path=str(SHOTS / 'share-code-error.png'), full_page=True)
                gpage.fill('#e12Code', '2468'); gpage.click('#e12CodeGo')
                gpage.wait_for_selector('.e12-row', timeout=8000); gpage.wait_for_timeout(300)
                eq(gpage.locator('.e12-title').inner_text(), 'E53 提取码分享', 'unlocked title')
                eq(gpage.locator('.e12-comments').count(), 0, 'comments disabled share has no comment block')
                ok('仅可在线查看' in gpage.locator('.e12-sub').inner_text(), 'view perm label')
                # 直接带 code 的 /s/<slug>/view?code=2468 也能一次解锁
                gpage.goto(acct.base + '/s/' + cslug + '/view?code=2468', wait_until='domcontentloaded')
                gpage.wait_for_selector('.e12-row', timeout=8000); gpage.wait_for_timeout(250)
                ok('code=2468' in gpage.url and '?share=' + cslug in gpage.url, 'code preserved through redirect: ' + gpage.url)
            test('提取码分享：错误提示并清理错误码，正确码解锁；无留言分享不显示留言区', t_share_code)

            def t_share_invalid():
                for path, label in [('/s/nonexistentx', '不存在'), ('/s/' + rslug, '已撤销')]:
                    gpage.goto(acct.base + path, wait_until='domcontentloaded')
                    gpage.wait_for_selector('#e12Share .e12-gate', timeout=15000); gpage.wait_for_timeout(350)
                    txt = gpage.locator('.e12-gate').inner_text()
                    ok('分享不存在或已过期' in txt and '请联系分享者获取新的链接' in txt, label + ' invalid page: ' + txt[:120])
                    ok('/?share=' in gpage.url, label + ' should be on share page URL')
            test('失效/已撤销分享：浏览器进入真人失效页而非 JSON', t_share_invalid)
            gctx.close()

            # ── 公共投递版边界 ──
            pub.start()
            cfolder = create_folder(pub, '公共收录')
            pfid = upload_file(pub, '公共样本.txt', '公共版上传不记流水', parent=cfolder)

            def t_public_api():
                st, js = api(pub, 'GET', '/health', token=False); eq(st, 200, 'public health')
                feat = js.get('features') or {}
                for k in ('activityLedger', 'activityFilters', 'activityClear'):
                    eq(feat.get(k), False, 'public health ' + k)
                st, js = api(pub, 'GET', '/activity', token=False)
                eq(st, 404, 'public GET /activity')
                ok('public mode' in str(js.get('error', '')), 'public GET /activity error message')
                st, js = api(pub, 'DELETE', '/activity', token=False)
                eq(st, 404, 'public DELETE /activity')
                dbp = pub.data / 'db.json'
                ok(dbp.exists(), 'public db exists')
                db = json.loads(dbp.read_text())
                buckets = db.get('activity') or {}
                nonempty = {k: len(v) for k, v in buckets.items() if isinstance(v, list) and v}
                ok(not nonempty, 'public mode must not record activity: ' + str(nonempty))
            test('公共投递版后端：health 三项 activity 为 false，/activity GET/DELETE 404，不落账', t_public_api)

            pctx = browser.new_context(viewport={'width': 1440, 'height': 900}); attach_errors(pctx, errors, 'public-ui')
            ppage = pctx.new_page(); preqs = []
            ppage.on('request', lambda r: preqs.append(r.url))

            def t_public_ui():
                ppage.goto(pub.base + '/', wait_until='domcontentloaded')
                ppage.wait_for_selector('.row', timeout=15000); ppage.wait_for_timeout(550)
                eq(ppage.locator('#activityNavBtn').count(), 0, 'public no activity nav')
                eq(ppage.locator('#activityTopBtn').count(), 0, 'public no activity top button')
                eq(ppage.locator('#e49Ledger').count(), 0, 'public no ledger DOM')
                eq(ppage.evaluate("() => typeof window.E49Activity"), 'undefined', 'public no E49Activity API')
                ok(not any('/activity' in u for u in preqs), 'public page must not call /activity: ' + str([u for u in preqs if '/activity' in u]))
                # 打开公共文件详情，确认也不触发 /activity
                ppage.locator('.row').first.locator('.fname').click()
                ppage.wait_for_selector('#content.with-drawer .drawer', timeout=6000); ppage.wait_for_timeout(450)
                ok(not any('/activity' in u for u in preqs), 'opening public detail must not call /activity')
                ppage.screenshot(path=str(SHOTS / 'public-desktop.png'))
            test('公共投递版界面：无账本按钮/面板/前端 API，打开详情也不请求 /activity', t_public_ui)
            pctx.close()

            actx = browser.new_context(viewport={'width': 1440, 'height': 900}); attach_errors(actx, errors, 'account-ui')
            apage = actx.new_page()

            def t_account_ledger():
                apage.goto(acct.base + '/', wait_until='domcontentloaded')
                apage.wait_for_selector('.row', timeout=15000); apage.wait_for_timeout(500)
                eq(apage.locator('#activityNavBtn').count(), 1, 'account activity nav exists')
                apage.locator('#activityNavBtn').click()
                apage.wait_for_selector('#e49Ledger:not([hidden])', timeout=5000); apage.wait_for_timeout(500)
                ok(apage.locator('#e49Ledger').is_visible(), 'account ledger opens')
                ok('分享' in apage.locator('#e49Ledger').inner_text(), 'account ledger has content')
                apage.keyboard.press('Escape'); apage.wait_for_timeout(350)
                eq(apage.locator('#e49Ledger').is_visible(), False, 'account ledger closes with Escape')
            test('账户版回归：流转账入口仍存在并可打开/关闭', t_account_ledger)
            actx.close()
            browser.close()

        for e in errors[:10]: print(' -', e)
        passed_err = 0 if errors else 1
        if errors: print('✗ 全部浏览器上下文 console error / pageerror 为 0')
        else: print('✓ 全部浏览器上下文 console error / pageerror 为 0')
        passed = sum(1 for _, okk, _ in results if okk) + passed_err
        total = len(results) + 1
        print(f'\nE53 访客验收：{passed}/{total} 通过' if not errors else f'\nE53 访客验收：{passed}/{total} 通过（含错误项失败）')
        sys.exit(0 if passed == total else 1)
    finally:
        acct.stop(); pub.stop()


if __name__ == '__main__':
    main()