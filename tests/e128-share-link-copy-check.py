#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E128：分享复制必须是可直接打开的纯链接，并兼容尾随“提取码 …”的旧文本。"""
import importlib.util, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)

def main():
    from playwright.sync_api import sync_playwright
    results = []
    def check(name, fn):
        try:
            fn(); results.append((name, True, '')); print('✓ ' + name)
        except Exception as e:
            results.append((name, False, str(e))); print('✗ ' + name + ' :: ' + e); raise
    srv = e80.Server(prefix='e128share', extra_cfg={'quotaGB':0.05}); srv.start()
    browser = None
    try:
        admin = e80.login_cookie(srv, {'user': 'admin', 'token': srv.token})
        fid = e80.upload_bytes(srv, 'e128-share-a.txt', b'e128 share copy payload\n' * 20, cookie=admin)
        fid2 = e80.upload_bytes(srv, 'e128-share-b.txt', b'e128 second share payload\n' * 20, cookie=admin)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=e80.CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
            ctx = browser.new_context(viewport={'width': 1280, 'height': 800}, permissions=['clipboard-read', 'clipboard-write'])
            e80.add_cookie(ctx, srv.base, admin)
            p = ctx.new_page(); errs = []
            p.on('pageerror', lambda e: errs.append(str(e)))
            p.goto(srv.base + '/', wait_until='domcontentloaded')
            p.wait_for_function("() => window.YUNSHU_ME", timeout=20000)

            state = {}
            def t_e12_copy_pure():
                p.evaluate("(fid) => { state.detail=fid; state.shareIds=[fid]; state.drawerMode='share'; renderDrawer(); }", fid)
                p.wait_for_function("() => { const i=document.getElementById('shareLink'); return i && /\\/\\?share=[a-f0-9]+$/.test(i.value); }", timeout=8000)
                link = p.locator('#shareLink').input_value(); state['e12_link'] = link
                p.locator('#drawerPanel button[data-p="copy"]').first.click()
                p.wait_for_function("(link) => navigator.clipboard.readText().then(v => v === link)", arg=link, timeout=5000)
                clip = p.evaluate("() => navigator.clipboard.readText()")
                e80.eq(clip, link, 'E12 复制必须是纯链接')
                e80.ok('提取码' not in clip and '云枢分享' not in clip, f'不得夹带提取码文案: {clip!r}')
                e80.ok('分享链接已复制到剪贴板' in p.locator('#toasts').inner_text(), '复制成功回执')
            check('E128-1 分享面板复制按钮只复制纯 URL', t_e12_copy_pure)

            def t_open_clean_and_junk():
                link = state['e12_link']
                actx = browser.new_context(viewport={'width': 1280, 'height': 800})
                pg = actx.new_page(); pg.goto(link, wait_until='domcontentloaded')
                pg.wait_for_selector('#e12Share .e12-gate', timeout=15000)
                e80.eq(pg.locator('#e12Share .e12-title').inner_text(), '这份档案需要提取码', '纯链接应进入提取码页')
                pg.fill('#e12Code', 'K7QM'); pg.click('#e12CodeGo')
                pg.wait_for_selector('#e12Share .e12-row', timeout=15000)
                e80.ok('e128-share-a.txt' in pg.locator('#e12Share').inner_text(), '输入提取码后应看到分享文件')
                pg.close()
                # 旧版复制文本带尾随“ 提取码 K7QM”；即使被整体编码进 URL 也应识别出 slug
                bad = link + '%20%E6%8F%90%E5%8F%96%E7%A0%81%20K7QM'
                pg2 = actx.new_page(); pg2.goto(bad, wait_until='domcontentloaded')
                pg2.wait_for_selector('#e12Share .e12-gate', timeout=15000)
                title = pg2.locator('#e12Share .e12-title').inner_text()
                e80.ok(title != '分享不存在或已过期', f'尾随提取码文本不应被判失效: {title}')
                e80.eq(title, '这份档案需要提取码', '应仍能识别 slug')
                pg2.fill('#e12Code', 'K7QM'); pg2.click('#e12CodeGo')
                pg2.wait_for_selector('#e12Share .e12-row', timeout=15000)
                e80.ok('e128-share-a.txt' in pg2.locator('#e12Share').inner_text(), '尾随文本链接仍应打开分享')
                pg2.close(); actx.close()
            check('E128-2 纯链接可打开；尾随“提取码 …”不再误报不存在/过期', t_open_clean_and_junk)

            def t_generating_guard():
                p.evaluate("() => navigator.clipboard.writeText('KEEP-TOKEN')")
                p.evaluate("""(fid) => {
                  if (!window.__ysOrigFetch) window.__ysOrigFetch = window.fetch;
                  const orig = window.__ysOrigFetch;
                  window.fetch = function(u, o){
                    if (String(u).endsWith('/shares') && o && o.method === 'POST') {
                      return new Promise(res => setTimeout(() => res(orig.apply(this, arguments)), 900));
                    }
                    return orig.apply(this, arguments);
                  };
                  state.detail = fid; state.shareIds = [fid]; state.drawerMode = 'share'; renderDrawer();
                }""", fid2)
                e80.eq(p.locator('#shareLink').input_value(), '正在生成分享链接…', '初始占位')
                p.locator('#drawerPanel button[data-p="copy"]').first.click()
                p.wait_for_timeout(220)
                e80.eq(p.evaluate("() => navigator.clipboard.readText()"), 'KEEP-TOKEN', '生成中点击复制不得写入占位文本')
                e80.ok('正在生成分享链接' in p.locator('#toasts').inner_text(), '生成中点击复制应有提示')
                p.wait_for_function("() => { const i=document.getElementById('shareLink'); return i && /\\/\\?share=[a-f0-9]+$/.test(i.value); }", timeout=12000)
                link2 = p.locator('#shareLink').input_value()
                p.evaluate("() => { if (window.__ysOrigFetch) window.fetch = window.__ysOrigFetch; }")
                p.locator('#drawerPanel button[data-p="copy"]').first.click()
                p.wait_for_function("(link) => navigator.clipboard.readText().then(v => v === link)", arg=link2, timeout=5000)
            check('E128-3 链接生成中点击复制不会复制占位文本', t_generating_guard)

            def t_e61_detail_copy():
                p.evaluate("(fid) => { try{ closeDrawer && closeDrawer(); }catch(_){} openDetail(fid); }", fid)
                p.wait_for_selector('#e61ShareList [data-e61-share-act="copy"]', timeout=12000)
                btn = p.locator('#e61ShareList [data-e61-share-act="copy"]').first
                link = btn.get_attribute('data-link'); e80.ok(link and '/?share=' in link, '详情分享项链接')
                btn.click()
                p.wait_for_function("(link) => navigator.clipboard.readText().then(v => v === link)", arg=link, timeout=5000)
                clip = p.evaluate("() => navigator.clipboard.readText()")
                e80.eq(clip, link, '详情分享列表复制必须是纯链接')
                e80.ok('提取码' not in clip and '云枢分享' not in clip, '详情复制不得夹带提取码文案')
            check('E128-4 文件详情分享列表只复制纯链接', t_e61_detail_copy)

            def t_e80_hub_copy():
                p.evaluate("() => { try{ closeDetail && closeDetail(); }catch(_){} }")
                p.wait_for_function("() => window.__E80 && typeof window.__E80.open === 'function'", timeout=15000)
                p.evaluate("() => window.__E80.open({ tab:'shares' })")
                p.wait_for_selector('#e80Hub:not([hidden])', timeout=8000)
                p.wait_for_function("() => document.querySelectorAll('#e80HubList .e80-card').length >= 1", timeout=12000)
                card = p.locator('#e80HubList .e80-card').first
                slug = card.get_attribute('data-e80-slug')
                card.locator('[data-e80-act="copy"]').click()
                expected = srv.base + '/?share=' + slug
                p.wait_for_function("(link) => navigator.clipboard.readText().then(v => v === link)", arg=expected, timeout=5000)
                clip = p.evaluate("() => navigator.clipboard.readText()")
                e80.eq(clip, expected, '分享管理中心复制必须是纯链接')
                e80.ok('提取码' not in clip and '云枢分享' not in clip, '管理中心复制不得夹带提取码文案')
                e80.ok('已复制到剪贴板' in p.locator('#e80HubMsg').inner_text(), '管理中心复制回执')
            check('E128-5 分享管理中心复制只写入纯链接', t_e80_hub_copy)

            e80.ok(not errs, f'页面脚本错误: {errs[:3]}')
    finally:
        try:
            if browser: browser.close()
        except Exception: pass
        srv.stop()
    bad = [r for r in results if not r[1]]
    print(f'\n{len(results) - len(bad)}/{len(results)} passed')
    if bad: sys.exit(1)

if __name__ == '__main__':
    main()
