#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E67 可靠性与可观测性验收：系统自检 API/UI、请求追踪号、错误记录、损坏文件隔离、权限与移动端。"""
import hashlib, json, os, shutil, socket, subprocess, sys, time, urllib.request, urllib.error, uuid
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
CHROMIUM = '/usr/local/bin/chromium'
SHOTS = ROOT / '.tasks' / 'e67-diagnostics'
results = []
def ok(c, m=''):
    if not c: raise AssertionError(m or 'assertion failed')
def eq(a,b,m=''):
    if a!=b: raise AssertionError(f'{m}: got {a!r}, expected {b!r}')
def test(n, fn):
    try: fn(); results.append((n,True,'')); print('✓ '+n)
    except Exception as e:
        results.append((n,False,str(e))); print('✗ '+n+' :: '+str(e)); import traceback; traceback.print_exc(limit=4)
def free_port():
    s=socket.socket(); s.bind(('127.0.0.1',0)); p=s.getsockname()[1]; s.close(); return p
class Server:
    def __init__(self):
        self.token='e67-token-'+uuid.uuid4().hex; self.tmp=ROOT/('.tmp-e67-'+str(os.getpid())); self.data=self.tmp/'data'; self.cfg=self.tmp/'config.json'; self.proc=None; self.port=0; self.base=''
    def start(self):
        self.port=free_port(); self.base=f'http://127.0.0.1:{self.port}'; self.tmp.mkdir(parents=True, exist_ok=True)
        cfg={'port':self.port,'host':'127.0.0.1','accessMode':'account','dataDir':str(self.data),'token':self.token,'serveStatic':True,'injectToken':False,'quotaGB':0.5,'maxFileGB':0.1,'zipLimitGB':0.2,'downloadCacheGB':0.5,'versionMaxCount':2,'trashRetentionDays':30,'searchIndexMaxBytes':512*1024,'activityMaxEntries':160}
        self.cfg.write_text(json.dumps(cfg,ensure_ascii=False,indent=2))
        env=dict(os.environ); env.update({'PORT':str(self.port),'HOST':'127.0.0.1','YUNSHU_CONFIG':str(self.cfg),'YUNSHU_TOKEN':self.token,'YUNSHU_ACCESS_MODE':'account','DATA_DIR':str(self.data),'YUNSHU_SESSION_HOURS':'2'})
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
def api(srv, method, path, body=None, raw=None, headers=None, token=True, cookie=None):
    hd=dict(headers or {})
    if token: hd['Authorization']='Bearer '+srv.token
    if cookie: hd['Cookie']=cookie
    data=raw.encode() if isinstance(raw,str) else raw
    if body is not None: hd.setdefault('Content-Type','application/json'); data=json.dumps(body).encode()
    req=urllib.request.Request(srv.base+path,data=data,headers=hd,method=method)
    try:
        with urllib.request.urlopen(req,timeout=20) as r:
            buf=r.read(); ct=r.headers.get('Content-Type',''); val=json.loads(buf) if ('json' in ct and buf) else buf
            return r.status,val,dict(r.headers)
    except urllib.error.HTTPError as e:
        buf=e.read()
        try: return e.code,json.loads(buf),dict(e.headers)
        except Exception: return e.code,buf,dict(e.headers)
def login_cookie(srv, body):
    req=urllib.request.Request(srv.base+'/auth/login',data=json.dumps(body).encode(),headers={'Content-Type':'application/json'},method='POST')
    with urllib.request.urlopen(req,timeout=10) as r: sc=r.headers.get('Set-Cookie','')
    ok(sc,'login cookie'); return sc.split(';')[0]
def add_cookie(ctx,base,cookie): n,v=cookie.split('=',1); ctx.add_cookies([{'name':n,'value':v,'url':base}])
def upload_api(srv,name,data):
    fid='f'+uuid.uuid4().hex[:12]; buf=data.encode()
    st,js,_=api(srv,'POST','/files',{'id':fid,'name':name,'kind':'code','size':len(buf),'parent':'root','mime':'text/plain'}); ok(st in (200,201),f'create {st} {js}')
    st,js,_=api(srv,'POST',f'/files/{fid}/uploads',{'size':len(buf),'parts':1,'mime':'text/plain','fingerprint':hashlib.sha256(buf).hexdigest()}); ok(st in (200,201),f'session {st}')
    st,_,_=api(srv,'PUT',f'/uploads/{fid}/parts/0',raw=buf,headers={'Content-Type':'application/octet-stream'}); ok(st==204,'part')
    st,js,_=api(srv,'POST',f'/uploads/{fid}/complete',{}); ok(st==200,f'complete {st} {js}')
    return fid
def attach(ctx, errors, external, label, base):
    def on_page(p):
        p.on('pageerror',lambda e:errors.append(f'{label}:pageerror:{e}'))
        p.on('console',lambda m:errors.append(f'{label}:console:{m.text}') if m.type=='error' and 'Failed to load resource' not in m.text else None)
        p.on('request',lambda r:external.append(f'{label}:{r.url}') if not (r.url.startswith(base) or r.url.startswith('data:') or r.url.startswith('blob:') or r.url.startswith('chrome-extension:') or r.url.startswith('chrome:')) else None)
    ctx.on('page',on_page)

def main():
    from playwright.sync_api import sync_playwright
    SHOTS.mkdir(parents=True,exist_ok=True)
    srv=Server(); srv.start(); errors=[]; external=[]; browser=None
    try:
        admin_cookie=login_cookie(srv,{'user':'admin','token':srv.token})
        st,V,_=api(srv,'POST','/admin/users',{'email':'viewer@example.com','password':'viewer-pass-1234','role':'viewer','quotaGB':0.5}); ok(st==201,f'viewer {st} {V}')
        viewer_cookie=login_cookie(srv,{'email':'viewer@example.com','password':'viewer-pass-1234'})
        good=upload_api(srv,'E67-good.md','# good\ncontent\n')
        bad=upload_api(srv,'E67-bad.md','# bad\noriginal\n')
        blob=Path(srv.data)/'blobs'/bad
        ok(blob.exists(),'bad blob exists')
        with open(blob,'ab') as f: f.write(b'corrupted-tail')
        diag_state={}
        def api_diag():
            st,d,h=api(srv,'GET','/diagnostics')
            eq(st,200,f'diag status {st} {d}'); ok(h.get('X-Request-Id'),'X-Request-Id header present')
            ok(d.get('ok') is False,f'integrity fail expected: {d.get("checks")}')
            ids=[b['id'] for b in d.get('broken',[])]; ok(bad in ids,f'bad listed {ids}'); ok(good not in ids,'good not broken')
            ok(any(c['id']=='integrity' and c['status']=='fail' for c in d['checks']),'integrity check fail')
            ok(d.get('data',{}).get('contentCount',0)>=2,f'counts {d.get("data")}')
            # 404 进入近期错误
            api(srv,'GET','/no-such-e67')
            st,d2,_=api(srv,'GET','/diagnostics'); ok(any('/no-such-e67'==e.get('path') and e.get('status')==404 for e in d2.get('recentErrors',[])),f'error ring {d2.get("recentErrors")}')
            # 只读成员不可访问
            st,vr,_=api(srv,'GET','/diagnostics',token=False,cookie=viewer_cookie); eq(st,403,f'viewer denied {st} {vr}')
            st,qr,_=api(srv,'POST','/diagnostics/quarantine',{'ids':[bad]})
            eq(st,200,f'quarantine api {st} {qr}'); eq(len(qr.get('quarantined',[])),1,'one quarantined')
            ok(any(b['id']==bad for b in qr['quarantined']),'quarantined id')
            ok(not (Path(srv.data)/'blobs'/bad).exists(),'bad blob moved out')
            moved=list((Path(srv.data)/'blobs').glob(bad+'.corrupt-*')); ok(moved,'corrupt backup file exists')
            st,dl,_=api(srv,'GET',f'/files/{bad}/content'); eq(st,409,f'quarantined download status {st}'); eq(dl.get('code'),'FILE_QUARANTINED','quarantine code')
            st,d3,_=api(srv,'GET','/diagnostics'); ids=[b['id'] for b in d3.get('broken',[])]; ok(bad not in ids,f'no longer broken {ids}')
            ok(any(c['id']=='integrity' and c['status']=='ok' for c in d3['checks']),'integrity now ok')
            ok(d3.get('data',{}).get('corruptCount',0)>=1,'corruptCount recorded')
        test('API 自检：请求追踪号、完整性异常、错误记录、权限、隔离与 409 下载拦截', api_diag)

        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=CHROMIUM,headless=True,args=['--no-sandbox'])
            ctx=browser.new_context(viewport={'width':1440,'height':900}); attach(ctx,errors,external,'admin',srv.base); add_cookie(ctx,srv.base,admin_cookie)
            page=ctx.new_page(); page.goto(srv.base+'/',wait_until='domcontentloaded')
            page.wait_for_function("() => window.__E67 && window.__E67.version==='E67' && window.__E64 && window.__E64.active && window.YUNSHU_ME && window.YUNSHU_ME.role==='admin'",timeout=15000)
            # 再制造一个坏文件用于 UI 隔离
            bad2=upload_api(srv,'E67-bad2.md','# bad2\n')
            with open(Path(srv.data)/'blobs'/bad2,'ab') as f: f.write(b'xx')
            def ui_diag():
                page.wait_for_timeout(300)
                page.locator('.topbar .avatar').click(); page.wait_for_selector('#pfPop:not([hidden])',timeout=2500)
                page.wait_for_selector('#e67DiagBtn',timeout=2500)
                eq(page.locator('#e67PfLabel').text_content(),'系统自检','entry label')
                page.screenshot(path=str(SHOTS/'desktop-account-entry.png'))
                page.locator('#e67DiagBtn').click()
                page.wait_for_selector('#e67Diag:not([hidden])',timeout=2500)
                page.wait_for_function("() => window.__E67.state().diag && !window.__E67.state().busy",timeout=6000)
                page.wait_for_timeout(250)
                info=page.evaluate("""() => { const m=document.getElementById('e67Diag'); return { title:document.getElementById('e67Title').textContent, checks:m.querySelectorAll('.e67-check').length,
                  status:document.getElementById('e67Status').dataset.s, statusText:document.getElementById('e67Status').textContent, broken:m.querySelectorAll('.e67-brow').length,
                  brokenVisible:!document.getElementById('e67BrokenBox').hidden, errors:m.querySelectorAll('.e67-errors li').length, stats:m.querySelectorAll('.e67-stat').length, w:Math.round(m.querySelector('.e67-card').getBoundingClientRect().width) }; }""")
                eq(info['title'],'系统自检','title'); ok(info['checks']>=5,f'checks {info}'); eq(info['status'],'fail','fail status'); ok(info['broken']>=1 and info['brokenVisible'],f'broken row {info}')
                ok(info['errors']>=1,f'recent errors shown {info}'); eq(info['stats'],4,'stats cards'); ok(info['w']<=780,'desktop card width')
                page.screenshot(path=str(SHOTS/'desktop-diag.png'))
                page.locator('#e67Copy').click(); page.wait_for_timeout(350)
                toast=page.locator('.toast').last.text_content() if page.locator('.toast').count() else ''
                ok(toast.strip()!='', 'copy report feedback')
                # 两段确认隔离
                q=page.locator(f'[data-e67q="{bad2}"]'); q.click(); page.wait_for_timeout(100)
                eq(page.locator(f'[data-e67q="{bad2}"]').text_content(),'确认隔离','confirm label')
                page.locator(f'[data-e67q="{bad2}"]').click()
                page.wait_for_function("() => !document.querySelector('[data-e67q]')",timeout=5000)
                page.wait_for_timeout(200)
                st2=page.locator('#e67Status').get_attribute('data-s'); ok(st2 in ('ok','warn'),f'status after quarantine {st2}')
                page.screenshot(path=str(SHOTS/'desktop-after-quarantine.png'))
                # 英文
                page.evaluate("() => window.YunshuI18n && window.YunshuI18n.setLang('en')"); page.wait_for_timeout(300)
                eq(page.locator('#e67Title').text_content(),'System diagnostics','en title')
                ok(page.locator('#e67Status').text_content() in ('All checks passed','Needs attention','Needs attention'),'en status')
                page.screenshot(path=str(SHOTS/'desktop-en.png'))
                page.evaluate("() => window.YunshuI18n && window.YunshuI18n.setLang('zh')"); page.wait_for_timeout(250)
                page.keyboard.press('Escape'); page.wait_for_function("() => document.getElementById('e67Diag').hidden",timeout=2000)
            test('UI 管理端：入口、自检面板、复制报告、二次确认隔离、状态更新与英文', ui_diag)

            # viewer
            vctx=browser.new_context(viewport={'width':1280,'height':800}); attach(vctx,errors,external,'viewer',srv.base); add_cookie(vctx,srv.base,viewer_cookie)
            vp=vctx.new_page(); vp.goto(srv.base+'/',wait_until='domcontentloaded')
            def ui_viewer():
                vp.wait_for_function("() => window.__E67 && window.__E64 && window.__E64.active && window.YUNSHU_ME",timeout=12000)
                vp.locator('.topbar .avatar').click(); vp.wait_for_selector('#pfPop:not([hidden])',timeout=2500); vp.wait_for_timeout(250)
                eq(vp.locator('#e67DiagBtn').count(),0,'viewer must not see diagnostics entry')
                vp.keyboard.press('Escape')
            test('UI 只读成员：个人中心无系统自检入口', ui_viewer)
            vctx.close()

            # mobile
            mctx=browser.new_context(viewport={'width':390,'height':844},is_mobile=True,has_touch=True); attach(mctx,errors,external,'mobile',srv.base); add_cookie(mctx,srv.base,admin_cookie)
            mp=mctx.new_page(); mp.goto(srv.base+'/',wait_until='domcontentloaded')
            def ui_mobile():
                mp.wait_for_function("() => window.__E67 && window.__E64 && window.__E64.active && window.YUNSHU_ME",timeout=12000)
                mp.locator('.topbar .avatar').click(); mp.wait_for_selector('#pfPop:not([hidden])',timeout=2500); mp.wait_for_selector('#e67DiagBtn',timeout=2500)
                mp.locator('#e67DiagBtn').click(); mp.wait_for_selector('#e67Diag:not([hidden])',timeout=2500)
                mp.wait_for_function("() => window.__E67.state().diag && !window.__E67.state().busy",timeout=6000); mp.wait_for_timeout(250)
                mi=mp.evaluate("""() => { const c=document.querySelector('#e67Diag .e67-card'), r=c.getBoundingClientRect(); return { w:Math.round(r.width), h:Math.round(r.height), win:innerWidth, hin:innerHeight, sw:document.documentElement.scrollWidth, cw:document.documentElement.clientWidth, cols:getComputedStyle(document.querySelector('.e67-summary')).gridTemplateColumns.split(' ').length }; }""")
                eq(mi['w'],mi['win'],f"mobile width {mi}"); eq(mi['h'],mi['hin'],f"mobile height {mi}"); ok(mi['sw']<=mi['cw']+1,f"no overflow {mi}")
                eq(mi['cols'],2,'mobile summary 2 columns')
                mp.screenshot(path=str(SHOTS/'mobile-diag.png'))
            test('手机 390×844：自检全屏弹层、两列摘要、无横向溢出', ui_mobile)
            mctx.close(); ctx.close()
        ok(not errors,'errors: '+' | '.join(errors[:5])); ok(not external,'external: '+' | '.join(external[:5]))
        print('no console/page errors, no external requests')
    finally:
        try:
            if browser: browser.close()
        except Exception: pass
        srv.stop()
    passed=sum(1 for _,k,_ in results if k)
    print(f'\nE67 result: {passed}/{len(results)} passed'); sys.exit(0 if passed==len(results) else 1)
if __name__=='__main__': main()
