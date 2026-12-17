#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E56 剪贴板修复与界面动效增强验收（Playwright / Chromium，隔离临时数据与随机端口）。
运行：python3 tests/e56-clipboard-ui-check.py
覆盖：内部剪贴板刷新保留与 localStorage、系统剪贴板标记、跨标签同步、
      系统标记跨配置粘贴、系统文件/截图粘贴上传、纯文本粘贴为 .txt、
      空剪贴板/失效条目反馈、剪切清空、复制失败手动兜底、主题 ViewTransition
      圆形揭示与 reduced-motion 降级、滚动进度环、选择计数弹跳、官网入口、
      零 console/pageerror 与本次截图。
"""
import importlib.util, json, os, shutil, socket, struct, subprocess, sys, time, urllib.request, urllib.error, uuid, zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHROMIUM = '/usr/local/bin/chromium'
SHOTS = ROOT / '.tasks' / 'e56-clipboard-ui-site'
results = []

# 复用 E55 的隔离服务、API 与 PNG 生成器，不修改既有测试
_spec = importlib.util.spec_from_file_location('e55_helpers', ROOT / 'tests' / 'e55-polish-check.py')
_e55 = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(_e55)
Server = _e55.Server; api = _e55.api; add_file = _e55.add_file; create_folder = _e55.create_folder
upload_file = _e55.upload_file; tiny_png = _e55.tiny_png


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
        import traceback; traceback.print_exc(limit=5)


def wait_db(page, expr, arg=None, timeout=8000):
    page.wait_for_function(expr, arg=arg, timeout=timeout)


def main():
    from playwright.sync_api import sync_playwright
    SHOTS.mkdir(parents=True, exist_ok=True)
    srv = Server('e56', 'account')
    errors = []
    bad_responses = []
    try:
        srv.start()
        paste_folder = create_folder(srv, '粘贴箱')
        long_folder = create_folder(srv, '长卷')
        r1 = add_file(srv, '年度报告.pdf', 'pdf', 2048, mime='application/pdf')
        r2 = add_file(srv, '年度计划.docx', 'doc', 1024, mime='application/msword')
        r3 = add_file(srv, '季度纪要.md', 'doc', 512, mime='text/markdown')
        for i in range(24):
            add_file(srv, f'卷宗页-{i + 1:02d}.txt', 'doc', 128 + i, parent=long_folder, mime='text/plain')

        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])

            def new_ctx(label, **extra):
                opts = {'viewport': {'width': 1440, 'height': 900},
                        'permissions': ['clipboard-read', 'clipboard-write']}
                opts.update(extra)
                ctx = browser.new_context(**opts)
                def on_page(pg):
                    pg.on('console', lambda m: errors.append(f'{label}:console:{m.text}') if m.type == 'error' else None)
                    pg.on('pageerror', lambda e: errors.append(f'{label}:pageerror:{e}'))
                    pg.on('response', lambda r: bad_responses.append(f'{label}:{r.status}:{r.url}') if r.status >= 400 else None)
                ctx.on('page', on_page)
                return ctx

            ctx = new_ctx('desktop')
            page = ctx.new_page()

            def load(p, wait=700):
                p.goto(srv.base + '/', wait_until='domcontentloaded')
                p.wait_for_selector('.row', timeout=8000)
                p.wait_for_function("() => document.documentElement.dataset.e56 === 'clipboard-ui'", timeout=5000)
                p.wait_for_function("() => DB.length >= 4 && typeof E56Clipboard === 'object'", timeout=8000)
                p.wait_for_timeout(wait)

            load(page)

            def row_by_name(p, name):
                return p.locator('.row').filter(has_text=name).first

            def select_row(p, name):
                p.evaluate("() => { state.selection.clear(); renderSelection(); }")
                row_by_name(p, name).locator('.checkbox').click()
                p.wait_for_timeout(120)

            def body_focus(p):
                p.locator('.brand').click(position={'x': 8, 'y': 8})
                p.wait_for_timeout(80)

            marker_holder = {}

            def t_copy_reload_paste():
                select_row(page, '年度计划.docx')
                page.keyboard.press('Control+c')
                page.wait_for_timeout(420)
                st = page.evaluate("() => E56Clipboard.state")
                ok(len(st['ids']) == 1, '未写入内部剪贴板: ' + str(st))
                eq(st['mode'], 'copy', 'mode')
                eq(st['marker'], 'ok', '系统剪贴板标记未写入')
                ls = page.evaluate("() => JSON.parse(localStorage.getItem('yunshu.clip.v2') || 'null')")
                ok(ls and ls['ids'] == st['ids'], 'localStorage 未持久化: ' + str(ls))
                sysclip = page.evaluate("() => navigator.clipboard.readText()")
                ok(sysclip.startswith('YUNSHU-CLIP-V1|copy|'), '系统剪贴板标记错误: ' + repr(sysclip))
                marker_holder['marker'] = sysclip
                marker_holder['id'] = st['ids'][0]

                page.reload(wait_until='domcontentloaded')
                page.wait_for_selector('.row', timeout=8000)
                page.wait_for_function("() => typeof E56Clipboard === 'object' && DB.length >= 4", timeout=8000)
                page.wait_for_timeout(650)
                st2 = page.evaluate("() => E56Clipboard.state")
                eq(st2['ids'], st['ids'], '刷新后内部剪贴板丢失')
                body_focus(page)
                before = page.locator('.row').count()
                page.keyboard.press('Control+v')
                wait_db(page, "() => DB.some(x => x.name === '年度计划 副本.docx')")
                page.wait_for_timeout(300)
                ok(page.locator('.row').count() >= before, '粘贴后列表数量异常')
                ok('已粘贴 1 项' in page.locator('#toasts').inner_text(), '粘贴后缺少 Toast 回执')
                page.screenshot(path=str(SHOTS / 'app-copy-paste.png'))
            test('剪贴板：复制写入 localStorage 与系统标记，刷新后仍可 Ctrl+V 粘贴', t_copy_reload_paste)

            def t_cross_tab_and_marker():
                marker = marker_holder.get('marker', '')
                ok(marker.startswith('YUNSHU-CLIP-V1|copy|'), '缺少系统标记样本')
                # 1) 同 context 新标签页：storage 事件同步内部剪贴板
                p2 = ctx.new_page()
                load(p2)
                select_row(page, '年度报告.pdf')
                page.keyboard.press('Control+c')
                page.wait_for_timeout(380)
                new_id = page.evaluate("() => E56Clipboard.state.ids[0]")
                marker = page.evaluate("() => navigator.clipboard.readText()")
                ok(marker.startswith('YUNSHU-CLIP-V1|copy|' + new_id), '年度报告复制未写入系统标记: ' + repr(marker))
                p2.wait_for_function("id => E56Clipboard.state.ids.includes(id)", arg=new_id, timeout=3000)
                p2.bring_to_front()
                body_focus(p2)
                p2.keyboard.press('Control+v')
                p2.wait_for_function("() => DB.some(x => x.name === '年度报告 副本.pdf')", timeout=8000)
                p2.wait_for_timeout(250)
                # 2) 全新 context（无 localStorage）：靠系统剪贴板标记粘贴
                ctx3 = new_ctx('marker')
                p3 = ctx3.new_page()
                load(p3)
                eq(p3.evaluate("() => E56Clipboard.state.ids"), [], '新 context 不应有本地剪贴板')
                copies_before = p3.evaluate("() => DB.filter(x => x.name.startsWith('年度报告 副本')).length")
                p3.evaluate("""(marker) => {
                    const dt = new DataTransfer();
                    dt.setData('text/plain', marker);
                    document.body.dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles:true, cancelable:true }));
                }""", marker)
                p3.wait_for_function("(n) => DB.filter(x => x.name.startsWith('年度报告 副本')).length > n", arg=copies_before, timeout=8000)
                eq(p3.evaluate("() => E56Clipboard.state.marker"), 'ok', '标记粘贴后状态')
                ctx3.close()
                p2.close()
            test('剪贴板：跨标签页同步，系统剪贴板标记可在全新配置中粘贴', t_cross_tab_and_marker)

            def t_paste_files():
                page.evaluate("(id) => goFolder(id)", paste_folder)
                page.wait_for_timeout(600)
                ok(page.evaluate("() => state.view === 'files' && state.folder") == paste_folder, '未进入粘贴箱')
                page.evaluate("""(png) => {
                    const dt = new DataTransfer();
                    const bytes = new Uint8Array(png);
                    const f = new File([bytes], 'image.png', { type:'image/png' });
                    dt.items.add(f);
                    document.body.dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles:true, cancelable:true }));
                }""", list(tiny_png()))
                page.wait_for_function("(fid) => DB.some(x => x.parent === fid && /^剪贴板图片-\\d{8}-\\d{6}\\.png$/.test(x.name))", arg=paste_folder, timeout=8000)
                page.wait_for_timeout(550)
                rec = page.evaluate("(fid) => DB.find(x => x.parent === fid && /^剪贴板图片-/.test(x.name))", paste_folder)
                ok(rec and rec['kind'] == 'image' and rec['size'] > 20, '粘贴图片记录异常: ' + str(rec))
                ok('已开始粘贴 1 项' in page.locator('#toasts').inner_text(), '粘贴文件缺少 Toast')
                page.screenshot(path=str(SHOTS / 'app-paste-file.png'))
                # 修复验证：缩略图应在记录入库后再上传成功，服务端 hasThumb=true
                thumb_ok = False
                for _ in range(25):
                    st, items = api(srv, 'GET', '/files')
                    if st == 200 and isinstance(items, list):
                        it = next((x for x in items if x.get('id') == rec['id']), None)
                        if it and it.get('hasThumb') is True:
                            thumb_ok = True; break
                    time.sleep(0.2)
                ok(thumb_ok, '服务端未收到粘贴图片缩略图（hasThumb 仍为 false）')
            test('剪贴板：系统剪贴板图片(通用文件名)粘贴到当前文件夹并自动命名上传', t_paste_files)

            def t_paste_text():
                page.evaluate("() => navigator.clipboard.writeText('云枢剪贴板文本 E56 · 可直接粘贴为档案')")
                page.wait_for_timeout(150)
                body_focus(page)
                page.keyboard.press('Control+v')
                page.wait_for_function("(fid) => DB.some(x => x.parent === fid && /^粘贴文本-\\d{8}-\\d{6}\\.txt$/.test(x.name))", arg=paste_folder, timeout=8000)
                page.wait_for_timeout(450)
                rec = page.evaluate("(fid) => DB.find(x => x.parent === fid && /^粘贴文本-/.test(x.name))", paste_folder)
                ok(rec and rec['kind'] != 'folder' and rec['size'] > 10, '粘贴文本记录异常: ' + str(rec))
                ok('剪贴板文本' in page.locator('#toasts').inner_text(), '粘贴文本缺少 Toast')
                page.screenshot(path=str(SHOTS / 'app-paste-text.png'))
            test('剪贴板：系统剪贴板纯文本粘贴为当前文件夹中的 .txt 档案', t_paste_text)

            def t_empty_and_stale():
                page.evaluate("() => E56Clipboard.clear()")
                page.wait_for_timeout(220)
                eq(page.evaluate("() => E56Clipboard.state.ids"), [], '清空后内部状态')
                eq(page.evaluate("() => localStorage.getItem('yunshu.clip.v2')"), None, '清空后 localStorage 应移除')
                page.evaluate("""() => {
                    const dt = new DataTransfer();
                    document.body.dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles:true, cancelable:true }));
                }""")
                page.wait_for_timeout(200)
                ok('没有可粘贴' in page.locator('#toasts').inner_text(), '空剪贴板缺少反馈')
                page.evaluate("() => { clip.ids = ['missing_e56_id']; clip.mode = 'copy'; E56Clipboard.paste('root'); }")
                page.wait_for_timeout(220)
                ok('已不存在' in page.locator('#toasts').inner_text(), '失效条目缺少反馈')
                eq(page.evaluate("() => E56Clipboard.state.ids"), [], '失效条目应清理')
                # 剪切：移动后清空剪贴板与持久化
                page.evaluate("() => goFolder('root')")
                page.wait_for_timeout(500)
                select_row(page, '季度纪要.md')
                total_before = page.evaluate("() => DB.length")
                page.keyboard.press('Control+x')
                page.wait_for_timeout(350)
                eq(page.evaluate("() => E56Clipboard.state.mode"), 'cut', '剪切模式')
                ok(page.evaluate("() => !!localStorage.getItem('yunshu.clip.v2')"), '剪切应持久化')
                body_focus(page)
                page.keyboard.press('Control+v')
                page.wait_for_timeout(650)
                eq(page.evaluate("() => E56Clipboard.state.ids"), [], '剪切粘贴后剪贴板应清空')
                eq(page.evaluate("() => localStorage.getItem('yunshu.clip.v2')"), None, '剪切粘贴后 localStorage 应移除')
                eq(page.evaluate("() => DB.length"), total_before, '剪贴到同目录不应新增副本')
            test('剪贴板：空/失效条目明确反馈，剪切移动后清空持久化', t_empty_and_stale)

            def t_copy_fallback():
                page.evaluate("""() => {
                    window.__e56OrigWrite = navigator.clipboard.writeText.bind(navigator.clipboard);
                    window.__e56OrigExec = document.execCommand.bind(document);
                    try { navigator.clipboard.writeText = () => Promise.reject(new Error('denied')); } catch(_) {}
                    try {
                        Object.defineProperty(navigator.clipboard, 'writeText', {
                            configurable:true, value: () => Promise.reject(new Error('denied'))
                        });
                    } catch(_) {}
                    document.execCommand = () => false;
                }""")
                res = page.evaluate("() => copyText('云枢手动复制兜底文本 E56')")
                eq(res, False, '全部失败时 copyText 应返回 false')
                page.wait_for_selector('#e56CopyFallback:not([hidden])', timeout=3000)
                page.wait_for_timeout(280)
                info = page.evaluate("""() => {
                    const ta = document.getElementById('e56CfbText');
                    const fb = document.getElementById('e56CopyFallback');
                    const card = fb.querySelector('.e56-cfb-card');
                    return { value: ta.value, sel: [ta.selectionStart, ta.selectionEnd], focused: document.activeElement === ta,
                             modal: card.getAttribute('role'), hidden: fb.hidden };
                }""")
                eq(info['value'], '云枢手动复制兜底文本 E56', '兜底文本值')
                eq(info['sel'], [0, len('云枢手动复制兜底文本 E56')], '兜底文本应全选')
                ok(info['focused'], '兜底文本应聚焦')
                eq(info['modal'], 'dialog', '兜底面板 role')
                page.screenshot(path=str(SHOTS / 'app-copy-fallback.png'))
                page.locator('#e56CopyFallback [data-e56-cfb-select]').click()
                page.wait_for_timeout(120)
                ok(page.evaluate("() => { const ta = document.getElementById('e56CfbText'); return ta.selectionStart === 0 && ta.selectionEnd === ta.value.length; }"), '全选按钮未选中全部文本')
                page.keyboard.press('Escape')
                page.wait_for_timeout(180)
                ok(page.evaluate("() => document.getElementById('e56CopyFallback').hidden"), 'Esc 未关闭兜底面板')
                page.evaluate("""() => {
                    if (window.__e56OrigWrite){
                        try { navigator.clipboard.writeText = window.__e56OrigWrite; } catch(_) {}
                        try { Object.defineProperty(navigator.clipboard, 'writeText', { configurable:true, value: window.__e56OrigWrite }); } catch(_) {}
                    }
                    if (window.__e56OrigExec) document.execCommand = window.__e56OrigExec;
                }""")
                page.evaluate("() => copyText('E56 正常复制')")
                page.wait_for_timeout(220)
                eq(page.evaluate("() => navigator.clipboard.readText()"), 'E56 正常复制', '恢复后 copyText 应正常写入')
            test('复制兜底：Clipboard API 与 execCommand 均失败时弹出手动复制面板并可 Esc 关闭', t_copy_fallback)

            def t_theme_reveal():
                page.evaluate("() => goFolder('root')")
                page.wait_for_timeout(450)
                eq(page.evaluate("() => document.documentElement.dataset.theme"), 'light', '初始应浅色')
                page.evaluate("""() => {
                    window.__e56vt = 0; window.__e56During = null;
                    const orig = document.startViewTransition.bind(document);
                    document.startViewTransition = (cb) => {
                        window.__e56vt++;
                        const list = document.getElementById('list');
                        window.__e56During = {
                            cls: document.documentElement.classList.contains('e56-theme-vt'),
                            vtName: list ? getComputedStyle(list).viewTransitionName : '',
                        };
                        return orig(cb);
                    };
                    document.getElementById('themeBtn').click();
                }""")
                page.wait_for_timeout(200)
                during = page.evaluate("() => window.__e56During")
                ok(during and during['cls'] is True, '主题过渡未添加 e56-theme-vt 类: ' + str(during))
                eq(during['vtName'], 'none', '主题揭示时应临时取消 #list 命名过渡（否则列表不参与圆形揭示）')
                page.screenshot(path=str(SHOTS / 'app-theme-reveal.png'))
                page.wait_for_timeout(950)
                eq(page.evaluate("() => window.__e56vt"), 1, '应调用一次 startViewTransition')
                eq(page.evaluate("() => document.documentElement.dataset.theme"), 'dark', '主题未切到深色')
                eq(page.evaluate("() => document.documentElement.classList.contains('e56-theme-vt')"), False, '过渡结束后应移除类')
                ok('夜读' in page.locator('#toasts').inner_text(), '缺少主题切换 Toast')
            test('动效：主题切换走 ViewTransition 圆形揭示并自动清理过渡类', t_theme_reveal)

            def t_reduced_motion():
                rctx = new_ctx('reduced', reduced_motion='reduce')
                rp = rctx.new_page()
                load(rp)
                theme0 = rp.evaluate("() => document.documentElement.dataset.theme")
                rp.evaluate("""() => {
                    window.__e56vt = 0;
                    const orig = document.startViewTransition ? document.startViewTransition.bind(document) : null;
                    if (orig) document.startViewTransition = (cb) => { window.__e56vt++; return orig(cb); };
                    document.getElementById('themeBtn').click();
                }""")
                rp.wait_for_timeout(350)
                eq(rp.evaluate("() => window.__e56vt"), 0, 'reduced-motion 下不应调用 ViewTransition')
                ok(rp.evaluate("() => document.documentElement.dataset.theme") != theme0, 'reduced-motion 下主题仍应切换')
                eq(rp.evaluate("() => document.documentElement.classList.contains('e56-theme-vt')"), False, 'reduced-motion 不应挂过渡类')
                rctx.close()
            test('动效：prefers-reduced-motion 下主题直接切换且不调用 ViewTransition', t_reduced_motion)

            def t_scroll_ring_and_ui():
                page.evaluate("(id) => goFolder(id)", long_folder)
                page.wait_for_timeout(650)
                ok(page.evaluate("() => state.folder") == long_folder, '未进入长卷文件夹')
                page.evaluate("""() => {
                    const sc = document.getElementById('scroll');
                    sc.scrollTop = Math.round((sc.scrollHeight - sc.clientHeight) * 0.55);
                    sc.dispatchEvent(new Event('scroll'));
                }""")
                page.wait_for_timeout(260)
                mid = page.evaluate("() => parseFloat(document.getElementById('toTop').style.getPropertyValue('--e56-p'))")
                ok(0.35 < mid < 0.8, '中段滚动进度异常: ' + str(mid))
                ok(page.evaluate("() => document.getElementById('toTop').classList.contains('is-on')"), '回到顶部按钮未出现')
                # 回到顶部按钮与传输队列浮钮不得重叠
                ov = page.evaluate("""() => {
                    const a = document.getElementById('toTop').getBoundingClientRect();
                    const b = document.getElementById('e30DownloadToggle');
                    if (!b) return null;
                    const r = b.getBoundingClientRect();
                    const overlap = !(a.right <= r.left + 1 || r.right <= a.left + 1 || a.bottom <= r.top + 1 || r.bottom <= a.top + 1);
                    return { overlap, a:{l:a.left,t:a.top,r:a.right,b:a.bottom}, b:{l:r.left,t:r.top,r:r.right,b:r.bottom} };
                }""")
                ok(ov and not ov['overlap'], '回到顶部按钮与传输队列按钮重叠: ' + str(ov))
                bg = page.evaluate("() => getComputedStyle(document.getElementById('toTop'), '::before').backgroundImage")
                ok('conic-gradient' in bg, '进度环伪元素背景缺失: ' + str(bg))
                page.screenshot(path=str(SHOTS / 'app-scroll-ring.png'))
                page.evaluate("""() => {
                    const sc = document.getElementById('scroll');
                    sc.scrollTop = sc.scrollHeight;
                    sc.dispatchEvent(new Event('scroll'));
                }""")
                page.wait_for_timeout(220)
                bottom = page.evaluate("() => parseFloat(document.getElementById('toTop').style.getPropertyValue('--e56-p'))")
                ok(bottom >= 0.99, '底部滚动进度应接近 1: ' + str(bottom))
                page.evaluate("() => { const sc = document.getElementById('scroll'); sc.scrollTop = 0; sc.dispatchEvent(new Event('scroll')); }")
                page.wait_for_timeout(220)
                page.evaluate("() => { state.selection.clear(); renderSelection(); }")
                page.locator('.row .checkbox').first.click()
                page.wait_for_timeout(80)
                eq(page.locator('#selCount').inner_text(), '1', '选择计数')
                info = page.evaluate("""() => {
                    const el = document.getElementById('selCount');
                    const cs = getComputedStyle(el);
                    return { cls: el.classList.contains('e56-pop'), anim: cs.animationName };
                }""")
                ok(info['cls'], '选择计数未添加弹跳类: ' + str(info))
                ok('e56Pop' in info['anim'], '选择计数弹跳动画未生效: ' + str(info))
                site = page.evaluate("""() => {
                    const a = document.getElementById('e56SiteLink');
                    return a ? { href: a.getAttribute('href'), target: a.getAttribute('target') } : null;
                }""")
                ok(site and site['href'] == '/landing.html' and site['target'] == '_blank', '官网入口缺失: ' + str(site))
            test('界面：回到顶部滚动进度环、选择计数弹跳与官网入口', t_scroll_ring_and_ui)

            ctx.close()
            browser.close()

        ok(not bad_responses, '出现 4xx/5xx 请求: ' + '; '.join(bad_responses[:5]))
        ok(not errors, '控制台/页面错误: ' + '; '.join(errors[:5]))
        print(f'\n汇总：{sum(1 for _, okk, _ in results if okk)}/{len(results)} 通过；截图目录 {SHOTS}')
        if not all(okk for _, okk, _ in results):
            sys.exit(1)
    finally:
        srv.stop()


if __name__ == '__main__':
    main()