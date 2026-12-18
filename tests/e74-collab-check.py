#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E74 文档协同房间验收：API 在线成员/光标/离开/拒绝，双页面自动同步与未保存远端提醒。"""
import json, os, shutil, socket, subprocess, sys, time, urllib.request, urllib.error, uuid
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; CHROMIUM = '/usr/local/bin/chromium'; SHOTS = ROOT / '.tasks' / 'e74-collab'; results = []

def ok(c, m=''):
    if not c: raise AssertionError(m or 'assertion failed')
def eq(a, b, m=''):
    if a != b: raise AssertionError(f'{m}: got {a!r}, expected {b!r}')
def test(n, fn):
    try: fn(); results.append((n, True, '')); print('✓ ' + n)
    except Exception as e:
        results.append((n, False, str(e))); print('✗ ' + n + ' :: ' + str(e)); import traceback; traceback.print_exc(limit=6)

def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p

class Server:
    def __init__(self):
        self.token = 'e74-token-' + uuid.uuid4().hex; self.tmp = ROOT / ('.tmp-e74-' + str(os.getpid())); self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'; self.proc = None
    def start(self):
        self.port = free_port(); self.base = f'http://127.0.0.1:{self.port}'; self.tmp.mkdir(parents=True, exist_ok=True)
        cfg = {'port':self.port,'host':'127.0.0.1','accessMode':'account','dataDir':str(self.data),'token':self.token,'serveStatic':True,'injectToken':False,'quotaGB':0.6,'maxFileGB':0.1,'versionMaxCount':4,'trashRetentionDays':30,'searchIndexMaxBytes':512*1024,'activityMaxEntries':160}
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

def req(srv, method, path, body=None, raw=None, headers=None, tok=None, cookie=None):
    h = dict(headers or {})
    if tok: h['Authorization'] = 'Bearer ' + tok
    if cookie: h['Cookie'] = cookie; h['Origin'] = srv.base
    data = None
    if raw is not None: data = raw
    elif body is not None: data = json.dumps(body).encode('utf-8'); h['Content-Type'] = 'application/json'
    r = urllib.request.Request(srv.base + path, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(r, timeout=12) as resp:
            b = resp.read(); hs = dict(resp.headers)
            try: j = json.loads(b.decode('utf-8')) if b else {}
            except Exception: j = b
            return resp.status, j, hs
    except urllib.error.HTTPError as e:
        b = e.read(); hs = dict(e.headers)
        try: j = json.loads(b.decode('utf-8')) if b else {}
        except Exception: j = b
        return e.code, j, hs

def login_cookie(srv, body):
    st, j, h = req(srv, 'POST', '/auth/login', body); eq(st, 200, f'login {st} {j}'); return h.get('Set-Cookie', '').split(';')[0]
def add_cookie(ctx, base, cookie):
    n, v = cookie.split('=', 1); ctx.add_cookies([{'name': n, 'value': v, 'url': base}])
def upload_api(srv, name, data, kind='pdf', mime='application/pdf', tok=None, cookie=None):
    fid = 'f' + uuid.uuid4().hex[:12]
    st, j, _ = req(srv, 'POST', '/files', {'id':fid,'name':name,'kind':kind,'size':len(data),'parent':'root','mime':mime}, tok=tok, cookie=cookie); ok(st in (200, 201), f'create file {st} {j}')
    st, j, _ = req(srv, 'POST', f'/files/{fid}/uploads', {'size':len(data),'parts':1,'mime':mime}, tok=tok, cookie=cookie); ok(st in (200, 201), f'upload setup {st} {j}')
    st, j, _ = req(srv, 'PUT', f'/uploads/{fid}/parts/0', raw=data, headers={'Content-Type':'application/octet-stream'}, tok=tok, cookie=cookie); eq(st, 204, f'put part {st}')
    st, j, _ = req(srv, 'POST', f'/uploads/{fid}/complete', {}, tok=tok, cookie=cookie); eq(st, 200, f'complete {st} {j}')
    return fid

def attach_errors(ctx, errors, external, label, base):
    def on_page(page):
        page.on('pageerror', lambda e: errors.append(f'{label}:pageerror:{e}'))
        page.on('console', lambda m: errors.append(f'{label}:console:{m.text}') if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        page.on('request', lambda r: external.append(f'{label}:{r.url}') if not (r.url.startswith(base) or r.url.startswith('data:') or r.url.startswith('blob:') or r.url.startswith('chrome-extension:') or r.url.startswith('chrome:')) else None)
    ctx.on('page', on_page)

def open_doc_editor(page, name):
    row = page.locator('.row', has_text=name).first
    row.wait_for(state='visible', timeout=10000); row.click()
    page.wait_for_function("(nm) => { const el = document.getElementById('drawerName'); return document.getElementById('content').classList.contains('with-drawer') && el && el.textContent === nm; }", arg=name, timeout=6000)
    page.wait_for_timeout(200)
    page.locator('#drawerEdit').click()
    page.wait_for_selector('#e64Editor:not([hidden])', timeout=4000)
    page.wait_for_function("() => window.__E74 && window.__E74.state().open && window.__E74.state().connected", timeout=9000)
    page.wait_for_timeout(150)

def main():
    from playwright.sync_api import sync_playwright
    SHOTS.mkdir(parents=True, exist_ok=True)
    srv = Server(); srv.start(); errors, external = [], []; browser = None
    try:
        admin_cookie = login_cookie(srv, {'user':'admin','token':srv.token})
        st, j, _ = req(srv, 'POST', '/admin/users', {'email':'viewer@example.com','password':'viewer-pass-12345','role':'viewer','quotaGB':0.5}, tok=srv.token); eq(st, 201, f'create viewer {st} {j}')
        viewer_cookie = login_cookie(srv, {'email':'viewer@example.com','password':'viewer-pass-12345'})
        doc_name = 'E74-协同笔记.md'
        initial = '# 协同笔记\n\n第一行\n第二行\n'
        st, j, _ = req(srv, 'POST', '/files/doc', {'name':doc_name,'content':initial,'ext':'.md'}, cookie=admin_cookie); eq(st, 201, f'create doc {st} {j}')
        doc_id = j['item']['id']; pdf_id = upload_api(srv, 'E74-说明.pdf', b'%PDF-1.4\nE74\n', tok=srv.token)

        def api_collab_flow():
            # 缺 clientId / 不存在 / 非文本 / 跨账户拒绝
            st, j, _ = req(srv, 'GET', f'/files/{doc_id}/collab', cookie=admin_cookie); eq(st, 400, f'missing clientId {st} {j}'); eq(j.get('code'), 'COLLAB_CLIENT_REQUIRED', 'client code')
            st, j, _ = req(srv, 'GET', f'/files/{doc_id}/collab?clientId=bad', cookie=admin_cookie); eq(st, 400, 'too short clientId')
            st, j, _ = req(srv, 'GET', f'/files/nope1234/collab?clientId=abcdef12', cookie=admin_cookie); eq(st, 404, 'missing doc 404')
            st, j, _ = req(srv, 'GET', f'/files/{pdf_id}/collab?clientId=abcdef12', cookie=admin_cookie); eq(st, 415, f'non-text 415 got {st} {j}')
            st, j, _ = req(srv, 'GET', f'/files/{doc_id}/collab?clientId=abcdef12', cookie=viewer_cookie); eq(st, 404, f'cross-owner 404 got {st}')
            st, j, _ = req(srv, 'POST', f'/files/{doc_id}/collab/leave', {'clientId':'abcdef12'}, cookie=viewer_cookie); ok(st in (403, 404), f'cross-owner/readonly leave rejected got {st} {j}')
            # 两位成员加入、行号更新、离开
            c1, c2 = 'client_alpha_01', 'client_beta_02'
            st, r1, _ = req(srv, 'GET', f'/files/{doc_id}/collab?clientId={c1}&line=2&col=3', cookie=admin_cookie); eq(st, 200, f'join1 {st} {r1}')
            ok(r1.get('activeCount') == 1 and len(r1.get('participants', [])) == 1, f'join1 count {r1}')
            p1 = r1['participants'][0]; ok(p1.get('self') is True and p1.get('name') == 'admin' and p1.get('line') == 2 and p1.get('col') == 3, f'p1 {p1}')
            ok(p1.get('color', '').startswith('#'), 'color'); ok(r1.get('revision') and r1.get('etag'), 'rev/etag')
            st, r2, _ = req(srv, 'GET', f'/files/{doc_id}/collab?clientId={c2}&sinceRev={r1["revision"]}&line=1&col=0', cookie=admin_cookie); eq(st, 200, 'join2')
            eq(r2.get('activeCount'), 2, f'two participants {r2}')
            by = {p['clientId']: p for p in r2['participants']}; ok(by[c1]['line'] == 2 and by[c1]['col'] == 3 and by[c2]['line'] == 1, f'lines {by}')
            ok(by[c2]['self'] is True and by[c1]['self'] is False, 'self flags'); eq(r2.get('changed'), False, 'unchanged since current rev')
            st, r3, _ = req(srv, 'GET', f'/files/{doc_id}/collab?clientId={c1}&sinceRev={r1["revision"]}&line=4&col=0', cookie=admin_cookie); eq(st, 200, 'join1 refresh')
            by = {p['clientId']: p for p in r3['participants']}; ok(by[c1]['line'] == 4 and by[c2]['line'] == 1, f'line updated {by}'); ok(r3['activeCount'] == 2, 'still two')
            # 保存产生新修订 → 另一客户端 changed=true
            it = next(x for x in req(srv, 'GET', '/files', cookie=admin_cookie)[1] if x['id'] == doc_id)
            st, saved, _ = req(srv, 'PUT', f'/files/{doc_id}/content', raw='# 协同笔记\n\n第一行（API 更新）\n第二行\n'.encode(), headers={'Content-Type':'text/plain; charset=utf-8','If-Match':it['etag']}, cookie=admin_cookie); eq(st, 200, f'api save {st} {saved}')
            st, r4, _ = req(srv, 'GET', f'/files/{doc_id}/collab?clientId={c2}&sinceRev={r1["revision"]}&line=1', cookie=admin_cookie); eq(st, 200, 'poll after save')
            eq(r4.get('changed'), True, 'changed true after save'); ok(r4.get('revision') != r1['revision'], 'revision bumped'); eq(r4.get('etag'), saved.get('etag'), 'etag matches saved')
            # 离开后成员消失
            st, lv, _ = req(srv, 'POST', f'/files/{doc_id}/collab/leave', {'clientId':c1}, cookie=admin_cookie); eq(st, 200, 'leave'); ok(lv.get('ok') is True, 'leave ok')
            st, r5, _ = req(srv, 'GET', f'/files/{doc_id}/collab?clientId={c2}&sinceRev={r4["revision"]}&line=2', cookie=admin_cookie); eq(r5.get('activeCount'), 1, f'after leave count {r5}'); eq([p['clientId'] for p in r5['participants']], [c2], 'only c2 remains')
            # 恢复初始内容并清理测试客户端（避免残留在线成员干扰后续 UI 人数断言）
            it = next(x for x in req(srv, 'GET', '/files', cookie=admin_cookie)[1] if x['id'] == doc_id)
            st, rr, _ = req(srv, 'PUT', f'/files/{doc_id}/content', raw=initial.encode(), headers={'Content-Type':'text/plain; charset=utf-8','If-Match':it['etag']}, cookie=admin_cookie); eq(st, 200, 'restore initial')
            st, lv, _ = req(srv, 'POST', f'/files/{doc_id}/collab/leave', {'clientId':c2}, cookie=admin_cookie); eq(st, 200, 'cleanup c2 leave')
            st, r6, _ = req(srv, 'GET', f'/files/{doc_id}/collab?clientId=client_gamma_03', cookie=admin_cookie); eq(r6.get('activeCount'), 1, 'room clean before UI')
            req(srv, 'POST', f'/files/{doc_id}/collab/leave', {'clientId':'client_gamma_03'}, cookie=admin_cookie)
            time.sleep(0.05)
        test('API 协同房间：参数/不存在/非文本/跨账户拒绝，双成员在线与行号、修订 changed、离开移除', api_collab_flow)

        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])
            ctx1 = browser.new_context(viewport={'width':1440,'height':900}); add_cookie(ctx1, srv.base, admin_cookie); attach_errors(ctx1, errors, external, 'p1', srv.base)
            ctx2 = browser.new_context(viewport={'width':1440,'height':900}); add_cookie(ctx2, srv.base, admin_cookie); attach_errors(ctx2, errors, external, 'p2', srv.base)
            p1 = ctx1.new_page(); p2 = ctx2.new_page()
            for pg in (p1, p2):
                pg.goto(srv.base + '/', wait_until='domcontentloaded')
                pg.wait_for_function("() => window.__E64 && window.__E74 && window.YUNSHU_ME && window.YUNSHU_ME.role==='admin'", timeout=15000)
                pg.wait_for_timeout(500)

            def pair_online_and_cursor():
                open_doc_editor(p1, doc_name); open_doc_editor(p2, doc_name)
                p1.wait_for_function("() => window.__E74.state().participants.length === 2", timeout=8000)
                p2.wait_for_function("() => window.__E74.state().participants.length === 2", timeout=8000)
                p1.wait_for_timeout(200)
                ok('2 人在线' in p1.locator('#e74Collab').inner_text(), f'p1 strip {p1.locator("#e74Collab").inner_text()}')
                ok('2 人在线' in p2.locator('#e74Collab').inner_text(), f'p2 strip {p2.locator("#e74Collab").inner_text()}')
                # 两人各自有“（我）”标签，且对方 chip 存在
                for pg in (p1, p2):
                    ok(pg.locator('#e74Collab .e74-chip').count() == 2, 'two chips')
                    ok(pg.locator('#e74Collab .e74-chip.is-self').count() == 1 and '（我）' in pg.locator('#e74Collab .e74-chip.is-self').inner_text(), 'self chip')
                # 光标移到第 3 行，另一端看到 L3
                p1.evaluate("""() => { const ta = document.getElementById('e64Text'); const lines = ta.value.split('\\n'); const pos = lines.slice(0,2).join('\\n').length + 1; const off = lines[0].length + 1 + lines[1].length + 1; ta.focus(); ta.setSelectionRange(off, off); }""")
                p2.wait_for_function("() => { const s = window.__E74.state(); return s.participants.some(p => !p.self && p.line === 3); }", timeout=7000)
                ok(p2.locator('#e74Collab .e74-chip:not(.is-self) em').inner_text() == 'L3', 'other participant line L3 shown')
                p1.screenshot(path=str(SHOTS / 'desktop-collab-pair-p1.png'))
                p2.screenshot(path=str(SHOTS / 'desktop-collab-pair-p2.png'))
            test('UI 双页面：打开同一文档后双方显示 2 人在线、成员 chip 与（我）标记，光标行号同步为 L3', pair_online_and_cursor)

            def auto_sync():
                # p1 无本地未保存改动：追加内容并保存；p2 应自动载入最新正文
                p1.locator('#e64Text').click(); p1.locator('#e64Text').press('Control+End'); p1.locator('#e64Text').press('Enter'); p1.locator('#e64Text').type('来自页面一的实时补充')
                p1.wait_for_function("() => window.__E64.snapshot().dirty === true", timeout=3000)
                p1.locator('#e64Save').click()
                p1.wait_for_function("() => { const e = document.getElementById('e64Editor'); return e && e.hidden; }", timeout=6000)
                p2.wait_for_function("() => { const t = document.getElementById('e64Text'); return t && t.value.includes('来自页面一的实时补充') && window.__E74.state().remote === false; }", timeout=9000)
                p2.wait_for_timeout(250)
                eq(p2.locator('#e74RemoteBar').get_attribute('hidden') is not None, True, 'p2 remote bar hidden after auto sync')
                ok('来自页面一的实时补充' in p2.locator('#e64Text').input_value(), 'p2 text synced')
                eq(p2.evaluate("() => window.__E64.snapshot().dirty"), False, 'p2 clean after auto sync')
                ok(p2.locator('#e74Collab').is_visible(), 'p2 collab strip stays')
                p2.wait_for_function("() => window.__E74.state().participants.length === 1", timeout=7000)
                ok('仅你在编辑' in p2.locator('#e74Collab').inner_text(), f'p2 only one after p1 saved/closed: {p2.locator("#e74Collab").inner_text()}')
                p1.wait_for_timeout(300)
                p1.screenshot(path=str(SHOTS / 'desktop-collab-after-save.png'))
            test('UI 自动同步：一端保存关闭后，另一端无改动自动载入最新正文并保持已同步状态，在线人数回到 1', auto_sync)

            def dirty_remote_banner():
                # 重新打开 p1，两人再次在线
                open_doc_editor(p1, doc_name)
                p1.wait_for_function("() => window.__E74.state().participants.length === 2", timeout=8000)
                p2.wait_for_function("() => window.__E74.state().participants.length === 2", timeout=8000)
                base1 = p1.locator('#e64Text').input_value()
                p1.locator('#e64Text').fill(base1.rstrip() + '\n页面一未保存的本地草稿')
                p1.wait_for_function("() => window.__E64.snapshot().dirty === true", timeout=3000)
                # p2 保存新内容
                base2 = p2.locator('#e64Text').input_value()
                p2.locator('#e64Text').fill(base2.rstrip() + '\n页面二保存的新段落')
                p2.locator('#e64Save').click()
                p2.wait_for_function("() => document.getElementById('e64Editor').hidden", timeout=6000)
                # p1 本地 dirty → 显示远端提醒条，不覆盖本地文字
                p1.wait_for_selector('#e74RemoteBar:not([hidden])', timeout=9000)
                ok('协作者已更新云端内容' in p1.locator('#e74RemoteBar').inner_text(), 'banner text')
                val = p1.locator('#e64Text').input_value()
                ok('页面一未保存的本地草稿' in val and '页面二保存的新段落' not in val, 'local text preserved, remote not forced in')
                eq(p1.evaluate("() => window.__E74.state().remote"), True, 'remote flag true')
                p1.screenshot(path=str(SHOTS / 'desktop-collab-remote-banner.png'))
                # 点“稍后”仅隐藏提示条，不丢本地文字；随后再触发保存（新一轮远端变化）或直接调用 loadLatest
                p1.once('dialog', lambda d: d.accept())
                p1.locator('#e74RemoteBar [data-e74act="load"]').click()
                p1.wait_for_function("() => window.__E74.state().remote === false && document.getElementById('e64Text').value.includes('页面二保存的新段落')", timeout=8000)
                val2 = p1.locator('#e64Text').input_value()
                ok('页面二保存的新段落' in val2 and '页面一未保存的本地草稿' not in val2, 'remote applied after user confirm')
                eq(p1.evaluate("() => window.__E64.snapshot().dirty"), False, 'dirty cleared after applyRemote')
                eq(p1.locator('#e74RemoteBar').get_attribute('hidden') is not None, True, 'banner hidden after load')
                # 继续编辑并保存，证明应用远端后 ETag 正确、无 409 冲突
                p1.locator('#e64Text').fill(val2.rstrip() + '\n页面一载入后继续编辑')
                p1.locator('#e64Save').click()
                p1.wait_for_function("() => document.getElementById('e64Editor').hidden", timeout=7000)
                st, cur, _ = req(srv, 'GET', f'/files/{doc_id}/content', cookie=admin_cookie); eq(st, 200, 'fetch content')
                ok('页面一载入后继续编辑' in cur.decode('utf-8') and '页面二保存的新段落' in cur.decode('utf-8'), 'save after applyRemote merged sequentially without conflict')
                p1.wait_for_timeout(200)
            test('UI 远端提醒：本地有未保存改动时出现提醒条且保留本地文字；确认载入最新后清除 dirty 并可用新 ETag 继续保存', dirty_remote_banner)
            ctx1.close(); ctx2.close()

            def mobile_and_english():
                mctx = browser.new_context(viewport={'width':390,'height':844}, is_mobile=True, has_touch=True); add_cookie(mctx, srv.base, admin_cookie); attach_errors(mctx, errors, external, 'mobile', srv.base)
                mp = mctx.new_page(); mp.goto(srv.base + '/', wait_until='domcontentloaded'); mp.wait_for_function("() => window.__E64 && window.__E74 && window.YUNSHU_ME", timeout=15000); mp.wait_for_timeout(600)
                # 打开编辑器（移动端若抽屉按钮可用则点；否则直接调用 E64.openExisting）
                mp.evaluate("(id) => window.__E64.openExisting(id)", doc_id)
                mp.wait_for_selector('#e64Editor:not([hidden])', timeout=5000)
                mp.wait_for_function("() => window.__E74.state().open && window.__E74.state().connected", timeout=8000)
                mp.wait_for_timeout(250)
                ok(mp.locator('#e74Collab').is_visible(), 'mobile collab strip visible')
                ok(mp.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"), 'mobile no horizontal overflow')
                box = mp.locator('#e74Collab').bounding_box(); ok(box and box['x'] >= -1 and box['x'] + box['width'] <= 391, f'collab strip fits mobile {box}')
                mp.screenshot(path=str(SHOTS / 'mobile-collab.png'))
                # 切换英文（E64 编辑器打开时点顶栏可能被遮，直接切语言按钮若可点则点）
                try:
                    mp.evaluate("() => { const b = document.getElementById('langBtn'); if (b) b.click(); }")
                    mp.wait_for_timeout(500)
                    if mp.locator('#e74Collab').count():
                        txt = mp.locator('#e74Collab').inner_text()
                        ok(any(x in txt for x in ['online', 'Only you', 'Collaboration']), f'english collab strip {txt}')
                finally:
                    try: mp.evaluate("() => { const b = document.getElementById('langBtn'); if (b && document.documentElement.getAttribute('data-ys-lang') === 'en') b.click(); }")
                    except Exception: pass
                mctx.close()
            test('手机 390×844 与英文：协同条在编辑器内可见、不横向溢出，英文标签可用', mobile_and_english)

            # 额外校验：保存后版本历史仍正常增长（E64 回归）
            def e64_regression():
                st, vl, _ = req(srv, 'GET', f'/files/{doc_id}/versions', cookie=admin_cookie); eq(st, 200, 'versions')
                ok(len(vl.get('versions', [])) >= 2, f'version snapshots still recorded: {len(vl.get("versions", []))}')
                eq(p1.is_closed(), True, 'closed pages no error')
            test('回归：协同保存不破坏 E64 版本历史（多次编辑均生成快照）', e64_regression)

        ok(not errors, f'page errors: {errors[:5]}'); ok(not external, f'external requests: {external[:5]}')
    finally:
        try:
            if browser: browser.close()
        except Exception: pass
        srv.stop()
    passed = sum(1 for _, okk, _ in results if okk); print(f'\nE74 {passed}/{len(results)} passed')
    sys.exit(0 if passed == len(results) else 1)
if __name__ == '__main__': main()
