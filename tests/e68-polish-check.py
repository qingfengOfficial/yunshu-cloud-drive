#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E68 卷宗动效与官网精修验收：抽屉入场、卷宗条动画、视图切换手感、官网章节线索/视差/卡片精修、手机与动效降级。"""
import hashlib, json, os, shutil, socket, subprocess, sys, time, urllib.request, urllib.error, uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent; CHROMIUM='/usr/local/bin/chromium'; SHOTS=ROOT/'.tasks'/'e68-motion-polish'; results=[]
def ok(c,m=''):
    if not c: raise AssertionError(m or 'assertion failed')
def eq(a,b,m=''):
    if a!=b: raise AssertionError(f'{m}: got {a!r}, expected {b!r}')
def test(n,fn):
    try: fn(); results.append((n,True,'')); print('✓ '+n)
    except Exception as e:
        results.append((n,False,str(e))); print('✗ '+n+' :: '+str(e)); import traceback; traceback.print_exc(limit=4)
def free_port():
    s=socket.socket(); s.bind(('127.0.0.1',0)); p=s.getsockname()[1]; s.close(); return p
class Server:
    def __init__(self):
        self.token='e68-token-'+uuid.uuid4().hex; self.tmp=ROOT/('.tmp-e68-'+str(os.getpid())); self.data=self.tmp/'data'; self.cfg=self.tmp/'config.json'; self.proc=None; self.port=0; self.base=''
    def start(self):
        self.port=free_port(); self.base=f'http://127.0.0.1:{self.port}'; self.tmp.mkdir(parents=True,exist_ok=True)
        cfg={'port':self.port,'host':'127.0.0.1','accessMode':'account','dataDir':str(self.data),'token':self.token,'serveStatic':True,'injectToken':False,'quotaGB':0.5,'maxFileGB':0.1,'zipLimitGB':0.2,'downloadCacheGB':0.5,'versionMaxCount':2,'trashRetentionDays':30,'searchIndexMaxBytes':512*1024,'activityMaxEntries':160}
        self.cfg.write_text(json.dumps(cfg,ensure_ascii=False,indent=2)); env=dict(os.environ)
        env.update({'PORT':str(self.port),'HOST':'127.0.0.1','YUNSHU_CONFIG':str(self.cfg),'YUNSHU_TOKEN':self.token,'YUNSHU_ACCESS_MODE':'account','DATA_DIR':str(self.data),'YUNSHU_SESSION_HOURS':'2'})
        self.proc=subprocess.Popen(['node','server.js'],cwd=str(ROOT),env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        for _ in range(150):
            try:
                with urllib.request.urlopen(self.base+'/health',timeout=1) as r:
                    if r.status==200: return
            except Exception: time.sleep(0.1)
        raise RuntimeError('server not healthy')
    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try: self.proc.wait(timeout=4)
            except subprocess.TimeoutExpired: self.proc.kill(); self.proc.wait(timeout=2)
        shutil.rmtree(self.tmp,ignore_errors=True)
def api(srv,method,path,body=None,raw=None,headers=None):
    hd=dict(headers or {}); hd['Authorization']='Bearer '+srv.token; data=raw.encode() if isinstance(raw,str) else raw
    if body is not None: hd.setdefault('Content-Type','application/json'); data=json.dumps(body).encode()
    req=urllib.request.Request(srv.base+path,data=data,headers=hd,method=method)
    with urllib.request.urlopen(req,timeout=20) as r:
        buf=r.read(); ct=r.headers.get('Content-Type',''); return r.status,(json.loads(buf) if 'json' in ct and buf else buf)
def login_cookie(srv,body):
    req=urllib.request.Request(srv.base+'/auth/login',data=json.dumps(body).encode(),headers={'Content-Type':'application/json'},method='POST')
    with urllib.request.urlopen(req,timeout=10) as r: sc=r.headers.get('Set-Cookie','')
    return sc.split(';')[0]
def add_cookie(ctx,base,cookie): n,v=cookie.split('=',1); ctx.add_cookies([{'name':n,'value':v,'url':base}])
def upload_api(srv,name,data):
    fid='f'+uuid.uuid4().hex[:12]; buf=data.encode()
    api(srv,'POST','/files',{'id':fid,'name':name,'kind':'code','size':len(buf),'parent':'root','mime':'text/plain'})
    api(srv,'POST',f'/files/{fid}/uploads',{'size':len(buf),'parts':1,'mime':'text/plain','fingerprint':hashlib.sha256(buf).hexdigest()})
    api(srv,'PUT',f'/uploads/{fid}/parts/0',raw=buf,headers={'Content-Type':'application/octet-stream'})
    api(srv,'POST',f'/uploads/{fid}/complete',{})
    return fid
def attach(ctx,errors,external,label,base):
    def on_page(p):
        p.on('pageerror',lambda e:errors.append(f'{label}:pageerror:{e}'))
        p.on('console',lambda m:errors.append(f'{label}:console:{m.text}') if m.type=='error' and 'Failed to load resource' not in m.text else None)
        p.on('request',lambda r:external.append(f'{label}:{r.url}') if not (r.url.startswith(base) or r.url.startswith('data:') or r.url.startswith('blob:') or r.url.startswith('chrome-extension:') or r.url.startswith('chrome:')) else None)
    ctx.on('page',on_page)

def main():
    from playwright.sync_api import sync_playwright
    SHOTS.mkdir(parents=True,exist_ok=True); srv=Server(); srv.start(); errors=[]; external=[]; browser=None
    try:
        cookie=login_cookie(srv,{'user':'admin','token':srv.token})
        for i,n in enumerate(['E68-卷宗一.md','E68-卷宗二.txt','E68-卷宗三.json']): upload_api(srv,n,f'E68 content {i}\n')
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=CHROMIUM,headless=True,args=['--no-sandbox'])
            ctx=browser.new_context(viewport={'width':1440,'height':900}); attach(ctx,errors,external,'app',srv.base); add_cookie(ctx,srv.base,cookie)
            page=ctx.new_page(); page.goto(srv.base+'/',wait_until='domcontentloaded')
            page.wait_for_function("() => window.__E68 && window.__E68.version==='E68' && window.__E64 && window.__E64.active && document.querySelectorAll('.row').length>=3",timeout=15000)
            page.wait_for_timeout(700)
            def ui_app():
                info=page.evaluate("""() => { const bars=document.querySelectorAll('.e52-strip-bars.e68-anim'); const firstBars=bars[0]; const barI=firstBars ? firstBars.querySelector('i') : null;
                  const vt=document.querySelector('.viewtoggle button'); const sr=document.querySelector('.search');
                  return { bars:bars.length, barAnim: barI ? getComputedStyle(barI).animationName : '', vtTrans:getComputedStyle(vt).transitionDuration, searchTrans:getComputedStyle(sr).transitionDuration,
                    drawerCss:!!document.getElementById('e68-motion-style') }; }""")
                ok(info['drawerCss'],'e68 style present'); ok(info['bars']>=1,f'e52 strip bars decorated: {info}')
                ok(info['vtTrans'] not in ('0s',''),f'viewtoggle transition {info}'); ok(info['searchTrans'] not in ('0s',''),f'search transition {info}')
                # 打开文件抽屉 → 入场动画
                page.locator('.row',has_text='E68-卷宗一.md').first.click()
                page.wait_for_function("() => document.getElementById('content').classList.contains('with-drawer')",timeout=4000)
                page.wait_for_timeout(60)
                st=page.evaluate("() => ({ anim:window.__E68.state().drawerAnim, name:getComputedStyle(document.getElementById('drawer')).animationName, dur:getComputedStyle(document.getElementById('drawer')).animationDuration })")
                ok(st['anim'],f'drawer enter class {st}'); ok('e68DrawerIn' in st['name'],f'drawer animation name {st}')
                page.screenshot(path=str(SHOTS/'desktop-drawer.png'))
                page.wait_for_timeout(480)
                eq(page.evaluate("() => window.__E68.state().drawerAnim"),False,'drawer anim class cleared')
                # 关闭抽屉，确认无残留且主界面正常
                page.keyboard.press('Escape'); page.wait_for_function("() => !document.getElementById('content').classList.contains('with-drawer')",timeout=5000); page.wait_for_timeout(200)
                ok(page.locator('.row').count()>=3,'rows still listed after closing drawer')
            test('UI 卷宗动效：卷宗条错峰动画、抽屉入场与清理、视图与搜索过渡', ui_app)

            # landing desktop
            lp=ctx.new_page(); lp.goto(srv.base+'/landing',wait_until='domcontentloaded')
            lp.wait_for_function("() => window.__E68Landing && window.__E68Landing.version==='E68'",timeout=10000); lp.wait_for_timeout(500)
            def ui_landing():
                info=lp.evaluate("""() => { const links=[...document.querySelectorAll('.nav-links a')].map(a=>({href:a.getAttribute('href'), cur:a.classList.contains('is-current')}));
                  const fc=document.querySelector('.f-card'); const cs=getComputedStyle(fc); return { links, cardTrans:cs.transitionDuration, style:!!document.getElementById('e68-landing-style'), parallax:window.__E68Landing.parallax() }; }""")
                ok(info['style'],'landing e68 style present'); eq(len(info['links']),5,'nav links'); ok(info['cardTrans'] not in ('0s',''),f'card transition {info}')
                lp.locator('#features').scroll_into_view_if_needed(); lp.wait_for_timeout(700)
                cur=lp.evaluate("() => window.__E68Landing.current()")
                eq(cur,'#features',f'scrollspy current {cur}')
                lp.evaluate("() => window.scrollTo(0, 420)"); lp.wait_for_timeout(250)
                p1=float(lp.evaluate("() => window.__E68Landing.parallax()") or 0); ok(p1>0,f'parallax progress {p1}')
                tr=lp.evaluate("() => getComputedStyle(document.querySelector('.hero-stage .stage-scene')).translate")
                ok(tr and tr!='none' and tr!='0px',f'stage translate {tr}')
                lp.locator('#features').scroll_into_view_if_needed(); lp.wait_for_timeout(500)
                lp.screenshot(path=str(SHOTS/'landing-desktop.png'))
                lp.evaluate("() => document.documentElement.dataset.anim='off'"); lp.wait_for_timeout(100)
                tr2=lp.evaluate("() => getComputedStyle(document.querySelector('.hero-stage .stage-scene')).translate")
                eq(tr2,'none','data-anim off disables parallax')
                lp.evaluate("() => document.documentElement.dataset.anim=''")
            test('官网桌面：章节线索高亮、首屏滚动视差、卡片过渡、data-anim 降级', ui_landing)
            lp.close()

            # mobile app + landing
            mctx=browser.new_context(viewport={'width':390,'height':844},is_mobile=True,has_touch=True); attach(mctx,errors,external,'mobile',srv.base); add_cookie(mctx,srv.base,cookie)
            mp=mctx.new_page(); mp.goto(srv.base+'/',wait_until='domcontentloaded')
            def ui_mobile():
                mp.wait_for_function("() => window.__E68 && window.__E64 && window.__E64.active && document.querySelectorAll('.row').length>=3",timeout=15000)
                mp.wait_for_timeout(500)
                bi=mp.evaluate("""() => { const h=document.querySelector('.e52-strip-bars.e68-anim'); if(!h) return {ok:false,h:false}; const i=h.querySelector('i'); const strip=document.getElementById('e52Strip'); return {ok:true, hidden:strip?strip.hidden:null, n:h.children.length, anim:i?getComputedStyle(i).animationName:''}; }"""); ok(bi.get('ok') and bi.get('n',0)>=1,f'mobile strip bars {bi}'); ok('e68BarIn' in bi.get('anim',''),f'mobile bar animation {bi}')
                mp.locator('.row',has_text='E68-卷宗二.txt').first.click()
                mp.wait_for_function("() => document.getElementById('content').classList.contains('with-drawer')",timeout=4000); mp.wait_for_timeout(60)
                st=mp.evaluate("() => ({ name:getComputedStyle(document.getElementById('drawer')).animationName, sw:document.documentElement.scrollWidth, cw:document.documentElement.clientWidth, sheet:document.getElementById('drawer').getBoundingClientRect().bottom<=innerHeight+2 })")
                ok('e68DrawerMobileIn' in st['name'],f'mobile drawer animation {st}'); ok(st['sw']<=st['cw']+1,f'app 390 no overflow {st}'); ok(st['sheet'],f'mobile drawer sheet visible {st}')
                mp.screenshot(path=str(SHOTS/'mobile-app-drawer.png'))
                mp.goto(srv.base+'/landing',wait_until='domcontentloaded'); mp.wait_for_function("() => window.__E68Landing",timeout=10000); mp.wait_for_timeout(500)
                li=mp.evaluate("() => ({ sw:document.documentElement.scrollWidth, cw:document.documentElement.clientWidth, toggle:!!document.getElementById('menuToggle') && getComputedStyle(document.getElementById('menuToggle')).display });")
                ok(li['sw']<=li['cw']+1,f'landing 390 no overflow {li}')
                mp.screenshot(path=str(SHOTS/'landing-mobile.png'))
            test('手机 390×844：卷宗抽屉底部动画、官网无横向溢出', ui_mobile)
            mctx.close()

            # reduced motion
            rctx=browser.new_context(viewport={'width':1280,'height':800},reduced_motion='reduce'); attach(rctx,errors,external,'reduced',srv.base); add_cookie(rctx,srv.base,cookie)
            rp=rctx.new_page(); rp.goto(srv.base+'/',wait_until='domcontentloaded')
            def ui_reduced():
                rp.wait_for_function("() => window.__E68 && window.__E64 && window.__E64.active && document.querySelectorAll('.row').length>=3",timeout=15000); rp.wait_for_timeout(500)
                rp.locator('.row',has_text='E68-卷宗三.json').first.click()
                rp.wait_for_function("() => document.getElementById('content').classList.contains('with-drawer')",timeout=4000); rp.wait_for_timeout(80)
                st=rp.evaluate("() => ({ drawerAnim:window.__E68.state().drawerAnim, bars:[...document.querySelectorAll('.e52-strip-bars i')].map(i=>getComputedStyle(i).animationName), name:getComputedStyle(document.getElementById('drawer')).animationName })")
                eq(st['drawerAnim'],False,f'reduced no drawer class {st}'); eq(st['name'],'none',f'reduced drawer animation none {st}'); ok(all(x=='none' for x in st['bars']),f'reduced bars none {st}')
            test('动效降级：reduced-motion 下抽屉与卷宗条不播放动画', ui_reduced)
            rctx.close(); ctx.close()
        ok(not errors,'errors: '+' | '.join(errors[:5])); ok(not external,'external: '+' | '.join(external[:5])); print('no console/page errors, no external requests')
    finally:
        try:
            if browser: browser.close()
        except Exception: pass
        srv.stop()
    passed=sum(1 for _,k,_ in results if k); print(f'\nE68 result: {passed}/{len(results)} passed'); sys.exit(0 if passed==len(results) else 1)
if __name__=='__main__': main()
