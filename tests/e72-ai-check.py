#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E72 本地智能查阅验收：本地索引概览、全文检索、提取式摘要、原文问答、UI 交互与响应式。"""
import json, os, shutil, socket, subprocess, sys, time, urllib.request, urllib.error, uuid, hashlib
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; CHROMIUM = '/usr/local/bin/chromium'; SHOTS = ROOT / '.tasks' / 'e72-ai'; results = []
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
        self.token = 'e72-token-' + uuid.uuid4().hex; self.tmp = ROOT / ('.tmp-e72-' + str(os.getpid())); self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'; self.proc = None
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
def attach_errors(ctx, errors, external, label, base):
    def on_page(page):
        page.on('pageerror', lambda e: errors.append(f'{label}:pageerror:{e}'))
        page.on('console', lambda m: errors.append(f'{label}:console:{m.text}') if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        page.on('request', lambda r: external.append(f'{label}:{r.url}') if not (r.url.startswith(base) or r.url.startswith('data:') or r.url.startswith('blob:') or r.url.startswith('chrome-extension:') or r.url.startswith('chrome:')) else None)
    ctx.on('page', on_page)

DOC1 = '\n'.join([
    '# 云枢项目说明',
    '云枢网盘支持大文件断点续传，网络中断后可以从已经上传的分片继续传输。',
    '离线缓存让已经打开的文件在没有网络时也能够查看和编辑。',
    '团队空间提供共享库与文件锁，避免多人同时修改同一份文档。',
    '双因素认证使用动态口令保护账户安全，管理员还可以发布系统公告。',
])
DOC2 = '\n'.join([
    '运维手册',
    '管理员每周执行一次数据校验，并保留最近七个版本的备份。',
    '恢复流程要求先停止写入，再从快照复制数据目录并妥善重启服务。',
    '诊断日志统一写入用户目录，不写入临时目录，便于事后排查问题。',
])

def main():
    from playwright.sync_api import sync_playwright
    SHOTS.mkdir(parents=True, exist_ok=True); srv = Server(); srv.start(); errors, external = [], []; browser = None
    try:
        admin_cookie = login_cookie(srv, {'user':'admin','token':srv.token})
        d1 = upload_api(srv, '云枢项目说明.md', DOC1, 'text', 'text/markdown', tok=srv.token)
        d2 = upload_api(srv, '运维手册.txt', DOC2, 'text', 'text/plain', tok=srv.token)
        png = upload_api(srv, '配图.png', b'\x89PNG\r\n\x1a\n' + b'\x00' * 64, 'image', 'image/png', tok=srv.token)

        def api_contract():
            st, o, _ = api(srv, 'GET', '/ai/overview', tok=srv.token); eq(st, 200, f'overview {st}'); ok(o.get('docs') == 3 and o.get('indexed') == 2, f"overview counts {o}"); ok(o.get('bytes', 0) > 100, 'corpus bytes'); eq(o.get('mode'), 'local-tfidf', 'mode'); ok(isinstance(o.get('topTerms'), list) and len(o['topTerms']) > 0, 'top terms'); ok(o['topTerms'][0].get('term') and o['topTerms'][0].get('count', 0) >= 1, 'term shape'); ok('不调用外部模型' in o.get('note', ''), 'note')
            st, r, _ = api(srv, 'POST', '/ai/search', {'query':'断点续传'}, tok=srv.token); eq(st, 200, f'search {st}'); ok(r.get('total', 0) >= 1, 'search hit'); top = r['results'][0]; eq(top['name'], '云枢项目说明.md', 'top hit'); ok(top['score'] > 0 and '断点续传' in top['snippet'], f'hit body {top}'); ok(all(x['id'] != d2 for x in r['results'][:1]), 'd2 not top')
            st, r, _ = api(srv, 'POST', '/ai/search', {'query':'快照 恢复'}, tok=srv.token); eq(st, 200, 'search2'); ok(r['results'] and r['results'][0]['name'] == '运维手册.txt', f"second search {r.get('results')}")
            st, r, _ = api(srv, 'POST', '/ai/search', {'query':'量子拓扑超导体'}, tok=srv.token); eq(st, 200, 'search miss'); eq(r.get('total'), 0, 'no match total'); eq(r.get('results'), [], 'no match list')
            st, r, _ = api(srv, 'POST', '/ai/search', {'query':'   '}, tok=srv.token); eq(st, 400, 'blank query 400')
            st, r, _ = api(srv, 'GET', '/ai/summary?id=' + d1, tok=srv.token); eq(st, 200, f'summary {st} {r}'); ok(r.get('summary') and '断点续传' in r['summary'] or '云枢' in r['summary'], f"summary text {r.get('summary')}"); ok(r.get('sentenceCount', 0) >= 4, 'sentence count'); ok(r.get('chars', 0) == len(DOC1.encode('utf-8')) or r.get('chars', 0) > 80, f"chars {r.get('chars')}"); ok(r.get('readingMinutes', 0) >= 1, 'reading minutes'); ok(isinstance(r.get('keywords'), list) and len(r['keywords']) > 0, 'keywords'); ok(isinstance(r.get('sentences'), list) and 1 <= len(r['sentences']) <= 3, 'extractive sentence cap')
            st, r, _ = api(srv, 'GET', '/ai/summary?id=' + png, tok=srv.token); eq(st, 200, 'summary empty status'); ok(r.get('empty') is True and r.get('summary') == '', f'non-text summary empty {r}')
            st, r, _ = api(srv, 'GET', '/ai/summary?id=missing123', tok=srv.token); eq(st, 404, 'missing doc 404')
            st, r, _ = api(srv, 'POST', '/ai/ask', {'question':'云枢支持什么上传方式'}, tok=srv.token); eq(st, 200, f'ask {st}'); ok(r.get('sentences'), 'ask sentences'); ok('断点续传' in r.get('answer', '') or '断点续传' in ' '.join(r.get('sentences', [])), f"ask answer {r.get('answer')}"); ok(any(s.get('id') == d1 and s.get('name') == '云枢项目说明.md' for s in r.get('sources', [])), 'ask source'); ok('原文' in r.get('note', '') and '不会生成' in r.get('note', ''), f"ask note {r.get('note')}")
            st, r, _ = api(srv, 'POST', '/ai/ask', {'question':'量子拓扑超导体如何制冷'}, tok=srv.token); eq(st, 200, 'ask miss'); ok(not r.get('sentences'), f'no sentences {r}'); eq(r.get('sources'), [], 'no sources')
            st, r, _ = api(srv, 'POST', '/ai/ask', {'question':''}, tok=srv.token); eq(st, 400, 'blank ask 400')
        test('API：本地索引概览、TF-IDF 检索命中与空结果、提取式摘要、原文问答与来源', api_contract)

        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])
            ctx = browser.new_context(viewport={'width':1440,'height':900}); add_cookie(ctx, srv.base, admin_cookie); attach_errors(ctx, errors, external, 'desktop', srv.base)
            page = ctx.new_page(); page.goto(srv.base + '/', wait_until='domcontentloaded')
            page.wait_for_function("() => window.__E72 && window.YUNSHU_ME && window.YUNSHU_ME.role==='admin'", timeout=15000); page.wait_for_timeout(1000)

            def open_modal():
                ok(page.locator('#e72AiNav').count() == 1, 'ai nav entry injected'); ok('智能查阅' in page.locator('#e72AiNav').inner_text(), 'nav label zh')
                page.locator('#e72AiNav').click(); page.wait_for_selector('#e72Ai:not([hidden])', timeout=5000)
                page.wait_for_function("() => window.__E72.state().overview && document.querySelectorAll('#e72Overview .e72-stat').length>=3", timeout=8000); page.wait_for_timeout(250)
                eq(page.locator('#e72Title').inner_text(), '智能查阅', 'modal title')
                stats = page.locator('#e72Overview').inner_text(); ok('3' in stats and '2' in stats, f'overview stats {stats}')
                ok('本地 TF-IDF' in page.locator('#e72Overview .e72-mode').inner_text(), 'local mode badge')
                ok(page.locator('.e72-term').count() >= 1, 'top term chips')
                ok('不调用外部模型' in page.locator('#e72Foot').inner_text(), 'footer note')
                page.screenshot(path=str(SHOTS / 'desktop-ai-overview.png'))
            test('智能查阅入口：侧栏「智能查阅」打开模态，显示文档/已索引/文本量与本地 TF-IDF 徽标', open_modal)

            def search_summary():
                page.locator('#e72Query').fill('断点续传'); page.locator('#e72SearchBtn').click()
                page.wait_for_function("() => window.__E72.state().lastAction==='search' && document.querySelectorAll('.e72-res').length>=1", timeout=8000); page.wait_for_timeout(200)
                ok(page.locator('.e72-res').count() >= 1, 'results rendered'); ok('云枢项目说明.md' in page.locator('.e72-res').first.inner_text(), 'top result name')
                ok(page.locator('.e72-res').first.locator('.e72-snip mark').count() >= 1, 'keyword highlight mark'); ok('断点续传' in page.locator('.e72-res').first.locator('.e72-snip').inner_text(), 'snippet contains term')
                ok('相关度' in page.locator('.e72-res').first.locator('.e72-score').inner_text(), 'score label zh')
                page.screenshot(path=str(SHOTS / 'desktop-ai-search.png'))
                page.locator('.e72-res').first.locator('[data-e72sum]').click()
                page.wait_for_function("() => window.__E72.state().summary && !document.getElementById('e72Summary').hidden", timeout=8000); page.wait_for_timeout(200)
                stxt = page.locator('#e72Summary').inner_text(); ok('摘要' in stxt and '云枢项目说明.md' in stxt, f'summary panel title {stxt[:80]}'); ok('字' in stxt and '分钟读完' in stxt, 'summary meta'); ok(page.locator('.e72-kw span').count() >= 1, 'summary keywords')
                ok(len(page.locator('#e72Summary p').inner_text()) > 20, 'summary paragraph')
                page.screenshot(path=str(SHOTS / 'desktop-ai-summary.png'))
                # 无文本文件的摘要空态
                page.evaluate("() => window.__E72.summary(%s, '配图.png')" % json.dumps(png)); page.wait_for_function("() => window.__E72.state().summary && window.__E72.state().summary.empty===true", timeout=6000); page.wait_for_timeout(150)
                ok('该文件没有可提取的文本内容' in page.locator('#e72Summary').inner_text(), 'empty summary msg')
            test('全文检索与摘要：中文命中、关键词高亮、摘要/字数/关键词与无文本文件空态', search_summary)

            def ask_flow():
                page.locator('#e72Ask').fill('云枢支持什么上传方式'); page.locator('#e72AskBtn').click()
                page.wait_for_function("() => window.__E72.state().lastAction==='ask' && !document.getElementById('e72Answer').hidden && !window.__E72.state().asking", timeout=8000); page.wait_for_timeout(200)
                atxt = page.locator('#e72Answer').inner_text(); ok('断点续传' in atxt, f'answer contains source sentence: {atxt[:120]}'); ok('来源' in atxt and '云枢项目说明.md' in atxt, 'answer source chip'); ok('不调用外部模型' in atxt and '原文' in atxt, 'answer note')
                ok(page.locator('#e72Answer .e72-source').count() >= 1, 'source button')
                ok(page.locator('.e72-src').count() == 0, 'no bogus elements')
                page.screenshot(path=str(SHOTS / 'desktop-ai-ask.png'))
                # 无结果提问：固定中文提示且不显示来源
                page.locator('#e72Ask').fill('量子拓扑超导体如何制冷'); page.locator('#e72AskBtn').click()
                page.wait_for_function("() => window.__E72.state().lastAction==='ask' && window.__E72.state().answer && window.__E72.state().answer.sentences && window.__E72.state().answer.sentences.length===0 && !window.__E72.state().asking", timeout=8000); page.wait_for_timeout(200)
                t2 = page.locator('#e72Answer').inner_text(); ok('未在已索引文档中找到与问题相关的内容' in t2, f'empty answer msg {t2[:80]}'); eq(page.locator('#e72Answer .e72-source').count(), 0, 'no source on empty')
                # 无结果检索
                page.locator('#e72Query').fill('zzzz不存在的关键词'); page.locator('#e72SearchBtn').click()
                page.wait_for_function("() => window.__E72.state().results && window.__E72.state().results.length===0 && !window.__E72.state().searching", timeout=8000); page.wait_for_timeout(200)
                ok('没有找到相关内容' in page.locator('#e72Results').inner_text(), 'empty search msg')
                # 热词按钮触发检索
                term = page.locator('.e72-term').first; term_text = term.get_attribute('data-e72term'); term.click()
                page.wait_for_function("() => window.__E72.state().searchedQuery && document.querySelectorAll('.e72-res').length>=1", timeout=8000); eq(page.locator('#e72Query').input_value(), term_text, 'hot term fills query')
                # 来源按钮打开详情
                page.locator('#e72Ask').fill('云枢支持什么上传方式'); page.locator('#e72AskBtn').click()
                page.wait_for_function("() => window.__E72.state().answer && window.__E72.state().answer.sentences && window.__E72.state().answer.sentences.length>0 && !window.__E72.state().asking", timeout=8000); page.wait_for_timeout(150)
                page.locator('#e72Answer .e72-source').first.click(); page.wait_for_function("() => !window.__E72.state().open && document.getElementById('content').classList.contains('with-drawer')", timeout=6000); page.wait_for_timeout(200)
                ok('云枢项目说明.md' in page.locator('#content').inner_text(), 'source opened file detail')
                page.locator('#content [data-e70close], #detailClose, #drawerClose').first.click() if page.locator('#content [data-e70close], #detailClose, #drawerClose').count() else None
                page.evaluate("() => { try{ closeDetail(false); }catch(e){} }"); page.wait_for_timeout(150)
            test('原文问答：摘录句子、来源按钮跳转详情、无结果与空检索中文提示、热词检索', ask_flow)

            def english():
                if page.locator('#e72Ai:not([hidden])').count(): page.locator('#e72Close').click(); page.wait_for_timeout(150)
                page.locator('#langBtn').click(); page.wait_for_timeout(450)
                page.locator('#e72AiNav').click(); page.wait_for_selector('#e72Ai:not([hidden])'); page.wait_for_timeout(300)
                ok('Smart search' in page.locator('#e72AiNav').inner_text(), 'nav EN label'); eq(page.locator('#e72Title').inner_text(), 'Smart search', 'title EN'); ok('Local TF-IDF' in page.locator('#e72Overview .e72-mode').inner_text(), 'mode EN'); eq(page.locator('#e72SearchBtn').inner_text(), 'Search', 'search btn EN'); eq(page.locator('#e72AskBtn').inner_text(), 'Ask', 'ask btn EN')
                ok('Local search' in page.locator('#e72Eyebrow').inner_text() or 'Extractive' in page.locator('#e72Eyebrow').inner_text(), 'eyebrow EN')
                page.locator('#e72Query').fill('断点续传'); page.locator('#e72SearchBtn').click(); page.wait_for_function("() => window.__E72.state().lastAction==='search' && document.querySelectorAll('.e72-res').length>=1", timeout=8000); page.wait_for_timeout(200)
                ok('relevance' in page.locator('.e72-res').first.inner_text(), 'score EN'); ok('Summary' in page.locator('.e72-res').first.inner_text() and 'Open' in page.locator('.e72-res').first.inner_text(), 'result actions EN')
                page.screenshot(path=str(SHOTS / 'desktop-ai-en.png'))
                page.locator('#e72Close').click(); page.wait_for_timeout(150)
                ok(page.locator('#e72Ai').get_attribute('hidden') is not None, 'close button hides modal')
                page.locator('#langBtn').click(); page.wait_for_timeout(400)
                ok('智能查阅' in page.locator('#e72AiNav').inner_text(), 'nav label restored zh')
            test('英文：入口、模态标题、概览徽标、按钮与结果标签同步英文，关闭按钮生效', english)
            ctx.close()

            def mobile():
                mctx = browser.new_context(viewport={'width':390,'height':844}, is_mobile=True, has_touch=True); add_cookie(mctx, srv.base, admin_cookie); attach_errors(mctx, errors, external, 'mobile', srv.base)
                mp = mctx.new_page(); mp.goto(srv.base + '/', wait_until='domcontentloaded'); mp.wait_for_function("() => window.__E72 && window.YUNSHU_ME", timeout=15000); mp.wait_for_timeout(700)
                mp.locator('#menuBtn').click(); mp.wait_for_timeout(220); mp.locator('#e72AiNav').click(); mp.wait_for_selector('#e72Ai:not([hidden])', timeout=5000)
                mp.wait_for_function("() => window.__E72.state().overview", timeout=8000); mp.wait_for_timeout(300)
                ok(mp.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"), 'mobile no horizontal overflow')
                bb = mp.locator('.e72-card').bounding_box(); ok(bb and bb['width'] <= 391 and bb['x'] >= -1, f'mobile sheet fits {bb}')
                ok(mp.locator('#e72Query').bounding_box()['width'] > 250 and mp.locator('#e72Ask').bounding_box()['width'] > 250, 'inputs full width row')
                mp.locator('#e72Query').fill('断点续传'); mp.locator('#e72SearchBtn').click(); mp.wait_for_function("() => window.__E72.state().lastAction==='search' && document.querySelectorAll('.e72-res').length>=1", timeout=8000); mp.wait_for_timeout(250)
                ok(mp.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"), 'mobile results no overflow')
                mp.screenshot(path=str(SHOTS / 'mobile-ai.png'))
                mctx.close()
            test('手机 390×844：底部抽屉式布局、输入框与结果卡片不溢出', mobile)

            def reduced():
                rctx = browser.new_context(viewport={'width':1280,'height':800}, reduced_motion='reduce'); add_cookie(rctx, srv.base, admin_cookie); attach_errors(rctx, errors, external, 'reduced', srv.base)
                rp = rctx.new_page(); rp.goto(srv.base + '/', wait_until='domcontentloaded'); rp.wait_for_function("() => window.__E72 && window.YUNSHU_ME", timeout=15000); rp.wait_for_timeout(500)
                rp.locator('#e72AiNav').click(); rp.wait_for_selector('#e72Ai:not([hidden])'); rp.wait_for_timeout(120)
                eq(rp.locator('.e72-card').evaluate("el => getComputedStyle(el).animationName"), 'none', 'reduced motion disables card animation')
                rctx.close()
            test('减弱动效：prefers-reduced-motion 下模态卡片禁用入场动画', reduced)
        ok(not errors, f'page errors: {errors[:5]}'); ok(not external, f'external requests: {external[:5]}')
    finally:
        try:
            if browser: browser.close()
        except Exception: pass
        srv.stop()
    passed = sum(1 for _, okk, _ in results if okk); print(f'\nE72 {passed}/{len(results)} passed')
    sys.exit(0 if passed == len(results) else 1)
if __name__ == '__main__': main()