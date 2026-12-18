#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E69 离线 PWA 验收：SW 注册与静态外壳缓存、断网可开已缓存页面、离线提示条、未缓存路由离线页、恢复联网、不缓存 API 与用户数据。"""
import json, os, shutil, socket, subprocess, sys, time, urllib.request, uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent; CHROMIUM='/usr/local/bin/chromium'; SHOTS=ROOT/'.tasks'/'e69-offline-pwa'; results=[]
def ok(c,m=''):
    if not c: raise AssertionError(m or 'assertion failed')
def eq(a,b,m=''):
    if a!=b: raise AssertionError(f'{m}: got {a!r}, expected {b!r}')
def test(n,fn):
    try: fn(); results.append((n,True,'')); print('✓ '+n)
    except Exception as e:
        results.append((n,False,str(e))); print('✗ '+n+' :: '+str(e)); import traceback; traceback.print_exc(limit=5)
def free_port():
    s=socket.socket(); s.bind(('127.0.0.1',0)); p=s.getsockname()[1]; s.close(); return p
class Server:
    def __init__(self):
        self.token='e69-token-'+uuid.uuid4().hex; self.tmp=ROOT/('.tmp-e69-'+str(os.getpid())); self.data=self.tmp/'data'; self.cfg=self.tmp/'config.json'; self.proc=None; self.port=0; self.base=''
    def start(self):
        self.port=free_port(); self.base=f'http://127.0.0.1:{self.port}'; self.tmp.mkdir(parents=True,exist_ok=True)
        cfg={'port':self.port,'host':'127.0.0.1','accessMode':'account','dataDir':str(self.data),'token':self.token,'serveStatic':True,'injectToken':False,'quotaGB':0.5,'maxFileGB':0.1,'zipLimitGB':0.2,'downloadCacheGB':0.5,'versionMaxCount':2,'trashRetentionDays':30,'searchIndexMaxBytes':512*1024,'activityMaxEntries':160}
        self.cfg.write_text(json.dumps(cfg,ensure_ascii=False,indent=2)); env=dict(os.environ)
        env.update({'PORT':str(self.port),'HOST':'127.0.0.1','YUNSHU_CONFIG':str(self.cfg),'YUNSHU_TOKEN':self.token,'YUNSHU_ACCESS_MODE':'account','DATA_DIR':str(self.data),'YUNSHU_SESSION_HOURS':'2'})
        self.env=env; self.start_proc()
    def start_proc(self):
        self.proc=subprocess.Popen(['node','server.js'],cwd=str(ROOT),env=self.env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        for _ in range(150):
            try:
                with urllib.request.urlopen(self.base+'/health',timeout=1) as r:
                    if r.status==200: return
            except Exception: time.sleep(0.1)
        raise RuntimeError('server not healthy')
    def stop_proc(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try: self.proc.wait(timeout=4)
            except subprocess.TimeoutExpired: self.proc.kill(); self.proc.wait(timeout=2)
        self.proc=None
    def stop(self):
        self.stop_proc(); shutil.rmtree(self.tmp,ignore_errors=True)
def login_cookie(srv,body):
    req=urllib.request.Request(srv.base+'/auth/login',data=json.dumps(body).encode(),headers={'Content-Type':'application/json'},method='POST')
    with urllib.request.urlopen(req,timeout=10) as r: sc=r.headers.get('Set-Cookie','')
    return sc.split(';')[0]
def add_cookie(ctx,base,cookie): n,v=cookie.split('=',1); ctx.add_cookies([{'name':n,'value':v,'url':base}])
def main():
    from playwright.sync_api import sync_playwright
    SHOTS.mkdir(parents=True,exist_ok=True); srv=Server(); srv.start(); hard_errors=[]; external=[]; offline_soft=[]; browser=None
    try:
        cookie=login_cookie(srv,{'user':'admin','token':srv.token})
        def http_headers(path):
            with urllib.request.urlopen(srv.base+path,timeout=10) as r: return r.status,dict(r.headers),r.read()
        def api_contract():
            st,h,body=http_headers('/sw.js'); eq(st,200,'sw status'); ok('javascript' in h.get('Content-Type',''),f'sw content-type {h.get("Content-Type")}'); eq(h.get('Service-Worker-Allowed'),'/','sw allowed'); ok('no-cache' in h.get('Cache-Control',''),f'sw cache-control {h.get("Cache-Control")}'); ok(b'ys-e69-v1' in body,'sw version marker')
            st2,h2,body2=http_headers('/manifest.json'); eq(st2,200,'manifest status'); ok('manifest+json' in h2.get('Content-Type',''),'manifest type'); man=json.loads(body2)
            eq(man.get('display'),'standalone','manifest display'); eq(man.get('start_url'),'/','manifest start'); eq(man.get('scope'),'/','manifest scope'); ok(man.get('icons') and man['icons'][0]['src']=='/icon.svg','manifest icon'); ok('display_override' in man,'manifest display_override')
            hb=http_headers('/')
            ok(b'e69-offline-script' in hb[2] and b'e69-offline-style' in hb[2],'index has e69 offline assets')
        test('API：/sw.js 头与版本、manifest 精修、首页注入离线模块', api_contract)

        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=CHROMIUM,headless=True,args=['--no-sandbox'])
            ctx=browser.new_context(viewport={'width':1440,'height':900},service_workers='allow'); add_cookie(ctx,srv.base,cookie)
            def on_page(p):
                p.on('pageerror',lambda e:hard_errors.append(f'pageerror:{e}'))
                p.on('console',lambda m:(offline_soft if ('ERR_INTERNET_DISCONNECTED' in m.text or 'Failed to load resource' in m.text or 'net::ERR' in m.text) else hard_errors).append(f'console:{m.text}') if m.type=='error' else None)
                p.on('request',lambda r:external.append(r.url) if not (r.url.startswith(srv.base) or r.url.startswith('data:') or r.url.startswith('blob:') or r.url.startswith('chrome-extension:') or r.url.startswith('chrome:')) else None)
            ctx.on('page',on_page)
            page=ctx.new_page(); page.goto(srv.base+'/',wait_until='domcontentloaded')
            def sw_register():
                page.wait_for_function("() => window.__E69 && window.__E69.version==='E69'",timeout=10000)
                page.evaluate("() => navigator.serviceWorker.ready.then(r => r.active && r.active.state)")
                page.wait_for_function("() => window.__E69.state().swReady && window.__E69.state().controller",timeout=15000)
                st=page.evaluate("() => window.__E69.state()"); ok(st['registered'] and st['swReady'] and st['controller'],f'state {st}')
                page.wait_for_timeout(400)
                c=page.evaluate("""async () => { const keys=await caches.keys(); const out={keys, entries:{}}; for(const k of keys){ const cache=await caches.open(k); out.entries[k]=(await cache.keys()).map(r=>new URL(r.url).pathname).sort(); } return out; }""")
                ok(any(k.startswith('ys-e69-') for k in c['keys']),f'cache keys {c["keys"]}')
                ent=c['entries'][[k for k in c['keys'] if k.startswith('ys-e69-')][0]]
                eq(ent,['/','/icon.svg','/landing','/manifest.json'],f'shell cache entries {ent}')
                ok('/sw.js' not in ent and '/files' not in ent,'sw and api not cached')
                ok(page.evaluate("() => window.__E69.state().offline")==False,'online initially')
            test('SW：注册激活并接管页面，只预缓存静态外壳 4 项（不含 API 与 sw.js）', sw_register)
            # 先准备手机端上下文并完成 SW 预缓存，再真正停掉服务端模拟断网
            mctx=browser.new_context(viewport={'width':390,'height':844},is_mobile=True,has_touch=True,service_workers='allow'); add_cookie(mctx,srv.base,cookie); mctx.on('page',on_page)
            mp=mctx.new_page(); mp.goto(srv.base+'/',wait_until='domcontentloaded')
            mp.wait_for_function("() => window.__E69 && window.__E69.state().swReady && window.__E69.state().controller",timeout=15000)
            mp.wait_for_function("() => window.__E69.state().offline===false",timeout=8000)
            srv.stop_proc(); time.sleep(0.3)

            def offline_app():
                page.reload(wait_until='domcontentloaded')
                page.wait_for_function("() => window.__E69 && window.__E69.version==='E69'",timeout=10000)
                page.wait_for_function("() => window.__E69.state().offline && window.__E69.state().barOn",timeout=8000); page.wait_for_timeout(350)
                st=page.evaluate("() => window.__E69.state()")
                ok(st['offline'] and st['barOn'] and st['hasBar'],f'offline state {st}'); ok('当前离线' in st['text'] or 'offline' in st['text'].lower(),f'banner text {st["text"]}')
                ok(page.title() and '云枢' in page.title(),f'title {page.title()}'); ok(page.evaluate("() => !!window.__E64"),'app modules loaded offline')
                page.wait_for_timeout(250); page.screenshot(path=str(SHOTS/'offline-app.png'))
            test('断网重载：缓存的首页可打开，显示离线状态条，应用模块可用', offline_app)

            def offline_landing():
                page.goto(srv.base+'/landing',wait_until='domcontentloaded')
                page.wait_for_function("() => window.__E68Landing && window.__E68Landing.version==='E68'",timeout=10000)
                ok(page.locator('.site-header').count()==1,'landing cached and rendered offline')
                ok(page.evaluate("() => document.getElementById('e68-landing-style') !== null"),'landing asset present')
                ok(page.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"),'landing offline no overflow')
                page.wait_for_timeout(300); page.screenshot(path=str(SHOTS/'offline-landing.png'))
            test('断网访问官网：命中缓存 /landing 正常渲染', offline_landing)

            def offline_uncached():
                resp=page.goto(srv.base+'/archive/not-cached-e69',wait_until='domcontentloaded')
                st=resp.status if resp else None; eq(st,503,'offline fallback status')
                txt=page.locator('body').inner_text(); ok('当前离线' in txt,'offline page zh'); ok('重新连接' in txt,'retry button')
                ok(page.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"),'offline page no overflow')
                page.screenshot(path=str(SHOTS/'offline-page.png'))
            test('断网访问未缓存页面：返回自带样式离线页（503）与重新连接按钮', offline_uncached)

            def mobile_offline():
                mp.reload(wait_until='domcontentloaded'); mp.wait_for_function("() => window.__E69 && window.__E69.state().offline && window.__E69.state().barOn",timeout=10000); mp.wait_for_timeout(300)
                ok(mp.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"),'mobile no overflow')
                r=mp.locator('#e69OfflineBar').bounding_box(); ok(r and r['x']>=0 and r['x']+r['width']<=391,f'mobile bar within viewport {r}')
                mp.screenshot(path=str(SHOTS/'offline-mobile.png'))
            test('手机 390×844 断网：首页可用，离线条不溢出', mobile_offline)
            mctx.close()

            def back_online():
                srv.start_proc(); page.goto(srv.base+'/',wait_until='domcontentloaded')
                page.wait_for_function("() => window.__E69 && window.__E69.version==='E69' && window.__E69.state().controller",timeout=15000)
                page.wait_for_function("() => window.__E69.state().offline===false && window.__E69.state().barOn===false",timeout=8000); page.wait_for_timeout(250)
                st=page.evaluate("() => window.__E69.state()"); ok(st['offline']==False and st['barOn']==False,f'online state {st}')
                page.screenshot(path=str(SHOTS/'online-restored.png'))
            test('恢复联网：重启服务后首页恢复，状态条收起', back_online)

            # 英文状态条：切到英文后模拟 offline 事件
            def offline_en():
                page.evaluate("() => { document.documentElement.setAttribute('data-ys-lang','en'); window.dispatchEvent(new Event('offline')); }"); page.wait_for_timeout(300)
                st=page.evaluate("() => window.__E69.state()")
                ok(st['barOn'],f'en bar on {st}'); en_vis=page.locator('#e69OfflineBar .e69-en').first.evaluate("el => getComputedStyle(el).display !== 'none'"); zh_vis=page.locator('#e69OfflineBar .e69-zh').first.evaluate("el => getComputedStyle(el).display !== 'none'")
                ok(en_vis and not zh_vis,'english banner visible, chinese hidden')
                page.screenshot(path=str(SHOTS/'offline-en.png'))
                page.evaluate("() => window.dispatchEvent(new Event('online'))")
            test('英文界面：离线状态条切换为英文文案', offline_en)
            ctx.close()
        ok(not hard_errors,'errors: '+' | '.join(hard_errors[:6])); ok(not external,'external: '+' | '.join(external[:6])); print('no unexpected console/page errors, no external requests')
    finally:
        try:
            if browser: browser.close()
        except Exception: pass
        srv.stop()
    passed=sum(1 for _,k,_ in results if k); print(f'\nE69 result: {passed}/{len(results)} passed'); sys.exit(0 if passed==len(results) else 1)
if __name__=='__main__': main()
