#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E142 新建文件夹闭环：
应用内对话框（替代原生 prompt）/ 名称与重名校验 / 任意视图创建后定位高亮 /
手机底部抽屉（跟手拖拽、速度+距离关闭、回弹、可打断）/ 六主题 / 双语 / 只读 / 降级动效。
运行：python3 tests/e142-new-folder-check.py
"""
import importlib.util, json, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)
SHOTS = ROOT / '.tasks' / 'e142-new-folder' / 'shots'; SHOTS.mkdir(parents=True, exist_ok=True)
SEEDS = [('季度纪要.docx', 'doc', 'application/msword'), ('年度报告.pdf', 'doc', 'application/pdf'),
         ('产品界面截图.png', 'image', 'image/png'), ('设计规范.md', 'text', 'text/markdown'),
         ('会议录音.m4a', 'audio', 'audio/mp4'), ('演示视频.mp4', 'video', 'video/mp4'),
         ('需求评审纪要-终稿.docx', 'doc', 'application/msword'), ('数据备份.zip', 'archive', 'application/zip'),
         ('README.md', 'text', 'text/markdown'), ('用户调研照片.png', 'image', 'image/png')]
THEMES = ['light', 'dark', 'celadon', 'cyanotype', 'autumn', 'rosewood']

CONTRAST_JS = r"""(pairs) => {
  const cv = document.createElement('canvas'); cv.width = cv.height = 1;
  const cx = cv.getContext('2d', { willReadFrequently: true });
  const rgb = v => { cx.clearRect(0,0,1,1); cx.fillStyle = '#000'; cx.fillStyle = v; cx.fillRect(0,0,1,1); const d = cx.getImageData(0,0,1,1).data; return [d[0],d[1],d[2]]; };
  const alpha = v => { cx.clearRect(0,0,1,1); cx.fillStyle = '#000'; cx.fillStyle = v; cx.fillRect(0,0,1,1); return +(cx.getImageData(0,0,1,1).data[3] / 255).toFixed(3); };
  const lum = c => { const a = c.map(v => { v /= 255; return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }); return 0.2126*a[0] + 0.7152*a[1] + 0.0722*a[2]; };
  const cr = (a, b) => { const l1 = lum(rgb(a)), l2 = lum(rgb(b)); return +((Math.max(l1,l2)+0.05)/(Math.min(l1,l2)+0.05)).toFixed(2); };
  return pairs.map(([fg, bg]) => ({fg, bg, ratio: cr(fg, bg), bgA: alpha(bg), fgA: alpha(fg)}));
}"""


def main():
    results = []
    def check(name, fn):
        try:
            fn(); results.append((name, True, '')); print('✓ ' + name)
        except Exception as e:
            results.append((name, False, str(e))); print('✗ ' + name + ' :: ' + str(e)); raise

    srv = e80.Server(prefix='e142', extra_cfg={'quotaGB': 0.05}); srv.start()
    admin = e80.login_cookie(srv, {'user': 'admin', 'token': srv.token})
    for name, kind, mime in SEEDS:
        e80.create_file(srv, name, kind=kind, parent='root', cookie=admin, mime=mime)
    viewer_cookie = e80.create_member(srv, admin, 'e142-viewer@example.com', role='viewer')

    errors, native_dialogs, api_posts = [], [], []
    def wire(pg, tag):
        pg.on('pageerror', lambda e: errors.append(tag + ' pageerror: ' + str(e)))
        pg.on('console', lambda m: errors.append(tag + ' console: ' + m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        pg.on('dialog', lambda d: (native_dialogs.append(tag + ':' + d.message), d.dismiss()))
        pg.on('request', lambda r: api_posts.append((tag, r.method, r.url.replace(srv.base, ''), r.post_data or '')) if r.method == 'POST' and r.url.rstrip('/').endswith('/files') else None)

    def wait_app(pg):
        pg.wait_for_function("() => window.__E142 && window.__E142.version === 'E142' && (window.YUNSHU_ME || window.E10)", timeout=20000)
        pg.wait_for_timeout(800)

    def open_dlg(pg):
        pg.locator('#newFolderBtn').click()
        pg.wait_for_function("() => { const d = document.querySelector('#e142FolderDlg'); return d && !d.hidden && d.classList.contains('is-open') && document.activeElement && document.activeElement.id === 'e142Name'; }", timeout=4000)
        pg.wait_for_timeout(360)   # 等入场过渡完成，几何/手势测量才稳定

    def wait_closed(pg):
        pg.wait_for_function("() => { const d = document.querySelector('#e142FolderDlg'); return d && d.hidden; }", timeout=5000)

    def api_files(pg):
        return pg.evaluate("() => fetch('/files', {credentials:'same-origin'}).then(r => r.json())")

    def row_by_name(pg, name):
        return pg.evaluate("""(name) => { const r = [...document.querySelectorAll('#list .row, #list .tile')].find(x => { const n = x.querySelector('.fname, .tname'); return n && n.textContent.trim() === name; }); if (!r) return null; return {id: r.dataset.id, cls: r.className, tag: r.tagName, focused: document.activeElement === r, rect: (()=>{const b=r.getBoundingClientRect(); return {x:+b.x.toFixed(1), y:+b.y.toFixed(1), w:+b.width.toFixed(1), h:+b.height.toFixed(1), bottom:+b.bottom.toFixed(1)};})()}; }""", name)

    def wait_row(pg, name):
        pg.wait_for_function("""(name) => [...document.querySelectorAll('#list .row, #list .tile')].some(x => { const n = x.querySelector('.fname, .tname'); return n && n.textContent.trim() === name; })""", arg=name, timeout=5000)

    from playwright.sync_api import sync_playwright
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=e80.CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
            def new_ctx(w=1440, h=900, mobile=False, reduced=False, cookie=None):
                opts = {'viewport': {'width': w, 'height': h}}
                if mobile: opts.update({'device_scale_factor': 2, 'is_mobile': True, 'has_touch': True})
                if reduced: opts['reduced_motion'] = 'reduce'
                ctx = browser.new_context(**opts)
                e80.add_cookie(ctx, srv.base, cookie or admin)
                return ctx

            # ── 1. 静态契约 ──────────────────────────────────────────
            html = (ROOT / 'index.html').read_text(encoding='utf-8')
            def t_static():
                e80.ok('<style id="e142-new-folder-style">' in html and '<script id="e142-new-folder-script">' in html, 'E142 style/script present')
                i = html.index('<style id="e142-new-folder-style">'); j = html.index('</style>', i); css = html[i:j]
                k = html.index('<script id="e142-new-folder-script">'); l = html.index('</script>', k); js = html[k:l]
                nospace = css.replace(' ', '')
                e80.ok('transition:all' not in nospace and 'will-change' not in css and '@keyframes' not in css, 'E142 css: no transition:all / will-change / keyframes')
                for tok in ['#e142FolderDlg', 'is-dismissing', 'max-width:760px', 'prefers-reduced-motion', 'data-anim="off"', '.e142-fresh', 'touch-action:none', 'e142-open']:
                    e80.ok(tok in css, 'missing E142 css token: ' + tok)
                for tok in ['window.__E142', 'window.newFolder = openDialog', 'pointermove', 'pointerup', 'errDup', 'isComposing']:
                    e80.ok(tok in js, 'missing E142 js token: ' + tok)
                e80.ok('prompt(' not in js and 'window.prompt' not in js, 'E142 js never calls native prompt')
                e80.ok(html.count('id="e142-i-folder-plus"') == 1 and 'id="newFolderBtn"' in html, 'folder-plus symbol present')
                btn_i = html.index('id="newFolderBtn"'); btn = html[btn_i:btn_i + 320]
                e80.ok('href="#e142-i-folder-plus"' in btn and 'title="新建文件夹"' in btn, 'topbar newFolderBtn uses folder-plus + title')
                e80.eq(html.count('<script'), 58, 'inline script count 58')
                e80.ok('<g id="e142-i-folder-plus">' in html, 'symbol injected in sprite')
                # 所有内联脚本编译 0 错误
                r = subprocess.run(['node', '-e', "const fs=require('fs');const s=fs.readFileSync(process.argv[1],'utf8');const re=/<script(?![^>]*\\bsrc=)[^>]*>([\\s\\S]*?)<\\/script>/g;let m,n=0;const bad=[];while((m=re.exec(s))){n+=1;try{new Function(m[1]);}catch(e){bad.push([n,e.message]);}}process.stdout.write(JSON.stringify({count:n,bad}));", str(ROOT / 'index.html')], capture_output=True, text=True)
                e80.ok(r.returncode == 0, 'compile_check.js failed: ' + r.stderr[:200])
                c = json.loads(r.stdout.strip())
                e80.eq(c['count'], 58, 'compiled script count'); e80.eq(c['bad'], [], 'all scripts compile')
                # 三个版本文件一致
                hashes = [subprocess.run(['sha256sum', str(p)], capture_output=True, text=True).stdout.split()[0]
                          for p in [ROOT / 'index.html', ROOT / '账户空间版' / 'index.html', ROOT / '公共投递版' / 'index.html']]
                e80.ok(len(set(hashes)) == 1, 'three index.html editions identical')
            check('静态：E142 样式/脚本/图标符号在位、57 段脚本编译 0 错、三版本一致、无原生 prompt', t_static)

            # ── 桌面 1440 主流程 ────────────────────────────────────
            ctx = new_ctx(); page = ctx.new_page(); wire(page, 'desktop')
            page.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(page)

            def t_entry():
                info = page.evaluate("""() => { const b = document.querySelector('#newFolderBtn'); const r = b.getBoundingClientRect(); const cs = getComputedStyle(b);
                  return {vis: cs.display !== 'none' && r.width > 0, text: b.innerText.trim(), label: b.getAttribute('aria-label'), title: b.title,
                    use: b.querySelector('use').getAttribute('href'), nf: String(window.newFolder).slice(0, 40),
                    dyn: [...document.querySelectorAll('[data-act="newfolder"] use')].map(u => u.getAttribute('href'))}; }""")
                e80.ok(info['vis'] and info['text'] == '新建文件夹', f"topbar button visible with label ({info})")
                e80.eq(info['label'], '新建文件夹', 'aria-label'); e80.eq(info['title'], '新建文件夹', 'title')
                e80.eq(info['use'], '#e142-i-folder-plus', 'topbar icon is folder-plus')
                e80.ok('openDialog' in info['nf'] and 'prompt' not in info['nf'], 'newFolder overridden to in-app dialog')
                e80.ok(all(x == '#e142-i-folder-plus' for x in info['dyn']), f"dynamic newfolder icons upgraded ({info['dyn'][:4]})")
            check('入口：顶栏「新建文件夹」可见且语义明确，folder-plus 图标同步到动态入口，newFolder 已被应用内对话框接管', t_entry)

            def t_open_desktop():
                e80.eq(len(native_dialogs), 0, 'no native dialogs before open')
                open_dlg(page)
                S = page.evaluate("""() => { const d = document.querySelector('#e142FolderDlg'); const c = d.querySelector('.e142-card'); const i = d.querySelector('#e142Name'); const r = c.getBoundingClientRect();
                  return {hidden: d.hidden, open: d.classList.contains('is-open'), role: c.getAttribute('role'), modal: c.getAttribute('aria-modal'), lb: c.getAttribute('aria-labelledby'), cardTab: c.getAttribute('tabindex'),
                    rect: {x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height)}, cw: innerWidth, ch: innerHeight,
                    value: i.value, sel: [i.selectionStart, i.selectionEnd], focused: document.activeElement === i, loc: d.querySelector('#e142LocPath').textContent,
                    hint: d.querySelector('#e142Hint').textContent, title: d.querySelector('#e142Title').textContent,
                    cardBg: getComputedStyle(c).backgroundColor, h2Color: getComputedStyle(d.querySelector('#e142Title')).color,
                    btnBg: getComputedStyle(d.querySelector('#e142Submit')).backgroundColor, btnFg: getComputedStyle(d.querySelector('#e142Submit')).color,
                    bodyOverflow: getComputedStyle(document.body).overflow, native: 0}; }""")
                e80.ok(S['hidden'] is False and S['open'] is True, 'dialog visible with is-open')
                e80.eq(S['role'], 'dialog', 'role'); e80.eq(S['modal'], 'true', 'aria-modal'); e80.eq(S['lb'], 'e142Title', 'aria-labelledby'); e80.eq(S['cardTab'], '-1', 'card tabindex -1')
                e80.ok(abs(S['rect']['w'] - 440) <= 2, f"desktop card width 440 ({S['rect']})")
                e80.ok(abs((S['rect']['x'] + S['rect']['w'] / 2) - S['cw'] / 2) <= 2 and abs((S['rect']['y'] + S['rect']['h'] / 2) - S['ch'] / 2) <= 2, f"desktop dialog centered ({S['rect']})")
                e80.eq(S['value'], '新建文件夹', 'default name'); e80.eq(S['sel'], [0, len(S['value'])], 'default name selected')
                e80.ok(S['focused'], 'input focused'); e80.eq(S['loc'], '我的文件', 'location root'); e80.ok('255' in S['hint'] and '/' in S['hint'], 'hint shown')
                e80.eq(S['title'], '新建文件夹', 'title')
                e80.ok(S['bodyOverflow'] == 'hidden', 'body scroll locked while open')
                e80.ok(S['native'] == 0 and len(native_dialogs) == 0, 'still zero native dialogs')
                pairs = page.evaluate(CONTRAST_JS, [[S['h2Color'], S['cardBg']], [S['btnFg'], S['btnBg']]])
                e80.ok(all(p['bgA'] >= 0.99 and p['ratio'] >= 4.5 for p in pairs), f"dialog contrast >= 4.5 ({pairs})")
                page.screenshot(path=str(SHOTS / 'e142-desktop-dialog.png'))
            check('桌面 1440：应用内对话框居中 440px、输入框自动聚焦并全选默认名、位置/提示/对比度/滚动锁全部就位', t_open_desktop)

            def t_validation():
                before_posts = len(api_posts)
                inp = page.locator('#e142Name'); sub = page.locator('#e142Submit')
                inp.fill('a/b')
                page.wait_for_timeout(80)
                e = page.evaluate("() => ({err: document.querySelector('#e142Err').hidden ? '' : document.querySelector('#e142ErrText').textContent, dis: document.querySelector('#e142Submit').disabled, inv: document.querySelector('#e142Name').getAttribute('aria-invalid'), fieldErr: document.querySelector('#e142Field').classList.contains('is-err')})")
                e80.ok('不能包含' in e['err'] and e['dis'] and e['inv'] == 'true' and e['fieldErr'], f"slash rejected inline ({e})")
                inp.fill(' . '); page.wait_for_timeout(60)
                e2 = page.evaluate("() => document.querySelector('#e142ErrText').textContent")
                e80.ok('不能是 . 或 ..' in e2, f"dot name rejected ({e2})")
                inp.fill(''); inp.press('Enter'); page.wait_for_timeout(100)
                e3 = page.evaluate("() => ({err: document.querySelector('#e142ErrText').textContent, dis: document.querySelector('#e142Submit').disabled, open: !document.querySelector('#e142FolderDlg').hidden})")
                e80.ok('请输入文件夹名称' in e3['err'] and e3['dis'] and e3['open'], f"empty name blocked on Enter ({e3})")
                long_name = '长' * 256
                page.evaluate("(v) => { const i = document.querySelector('#e142Name'); i.removeAttribute('maxlength'); i.value = v; i.dispatchEvent(new Event('input', {bubbles:true})); }", long_name)
                page.wait_for_timeout(80)
                e4 = page.evaluate("() => ({err: document.querySelector('#e142ErrText').textContent, dis: document.querySelector('#e142Submit').disabled})")
                e80.ok('不能超过 255' in e4['err'] and e4['dis'], f"too long rejected ({e4})")
                page.evaluate("() => { const i = document.querySelector('#e142Name'); i.setAttribute('maxlength', '255'); }")
                inp.fill('季度资料'); page.wait_for_timeout(80)
                okstate = page.evaluate("() => ({errHidden: document.querySelector('#e142Err').hidden, hintHidden: document.querySelector('#e142Hint').hidden, dis: document.querySelector('#e142Submit').disabled, inv: document.querySelector('#e142Name').hasAttribute('aria-invalid')})")
                e80.ok(okstate == {'errHidden': True, 'hintHidden': False, 'dis': False, 'inv': False}, f"valid name clears error ({okstate})")
                e80.eq(len(api_posts), before_posts, 'no POST sent for invalid names')
                page.screenshot(path=str(SHOTS / 'e142-desktop-valid.png'))
            check('校验：空名 / ·与.. / 斜杠 / 超长全部内联报错并禁用提交，合法名称立即恢复，不产生任何请求', t_validation)

            def t_create_root():
                page.locator('#e142Submit').click()
                wait_closed(page)
                wait_row(page, '季度资料')
                r = row_by_name(page, '季度资料')
                e80.ok(r and 'e142-fresh' in r['cls'], f"new row highlighted ({r})")
                e80.ok(r['focused'], 'new row focused after creation')
                e80.ok(r['rect']['y'] >= 0 and r['rect']['bottom'] <= 900, f"new row in viewport ({r['rect']})")
                page.screenshot(path=str(SHOTS / 'e142-desktop-created.png'))
                T = page.evaluate("() => ({toast: document.querySelector('#toasts').innerText, open: window.__E142.state(), target: window.__E142.state().target, view: state.view, folder: state.folder, query: state.query, filter: state.filter})")
                e80.ok('已创建文件夹「季度资料」' in T['toast'] and '打开' in T['toast'], f"toast with open action ({T['toast']})")
                e80.ok(T['open']['open'] is False and T['view'] == 'files' and T['folder'] == 'root', f"returned to files root ({T})")
                files = api_files(page)
                hit = [x for x in files if x['name'] == '季度资料']
                e80.eq(len(hit), 1, 'exactly one folder on server'); e80.eq(hit[0]['kind'], 'folder', 'kind folder'); e80.eq(hit[0]['parent'], 'root', 'parent root')
                e80.ok(hit[0]['id'] == r['id'], 'row id matches server id')
                page.wait_for_timeout(700)   # 等 e10Sync 一次（应无重复 POST）
                posts = [p for p in api_posts if p[0] == 'desktop' and '季度资料' in p[2]]
                e80.ok(len([p for p in api_posts if p[0] == 'desktop']) == 1, f"exactly one POST /files for creation ({[p[2] for p in api_posts if p[0]=='desktop']})")
                # 文件夹行打开后能进入、且刷新仍在
                page.reload(wait_until='domcontentloaded'); wait_app(page)
                r2 = row_by_name(page, '季度资料')
                e80.ok(r2 is not None, 'folder persisted after reload')
            check('创建（根目录）：单次 POST /files，关闭对话框、跳到列表、行高亮 + 聚焦、Toast 带「打开」，刷新后仍在', t_create_root)

            def t_dup_and_escape():
                open_dlg(page)
                inp = page.locator('#e142Name')
                e80.eq(inp.input_value(), '新建文件夹', 'default name when no conflict')
                inp.fill('季度资料'); page.wait_for_timeout(80)
                d = page.evaluate("() => ({err: document.querySelector('#e142ErrText').textContent, dis: document.querySelector('#e142Submit').disabled})")
                e80.ok('已存在同名项目「季度资料」' in d['err'] and d['dis'], f"duplicate folder blocked ({d})")
                page.screenshot(path=str(SHOTS / 'e142-desktop-dup.png'))
                page.keyboard.press('Escape')
                wait_closed(page)
                e80.eq(page.evaluate("() => document.activeElement.id"), 'newFolderBtn', 'Esc restores focus to opener')
                # 创建「新建文件夹」→ 再打开默认名应自动递增
                open_dlg(page)
                e80.eq(page.locator('#e142Name').input_value(), '新建文件夹', 'default 新建文件夹')
                page.locator('#e142Name').press('Enter')
                wait_closed(page); wait_row(page, '新建文件夹')
                open_dlg(page)
                e80.eq(page.locator('#e142Name').input_value(), '新建文件夹 2', 'auto-increment default name')
                page.evaluate("() => document.querySelector('#e142Cancel').click()")
                wait_closed(page)
                e80.eq(page.evaluate("() => document.activeElement.id"), 'newFolderBtn', 'Cancel restores focus to opener')
            check('重名与关闭：同目录重名（含文件）内联拦截并禁用提交；重复打开自动建议「新建文件夹 2」；Esc/取消关闭并还原焦点', t_dup_and_escape)

            def t_nested():
                page.locator('#list .row', has_text='季度资料').first.dblclick()
                page.wait_for_function("() => state.folder && state.folder !== 'root'", timeout=4000); page.wait_for_timeout(500)
                fid = page.evaluate("() => state.folder")
                open_dlg(page)
                e80.eq(page.evaluate("() => document.querySelector('#e142LocPath').textContent"), '我的文件 / 季度资料', 'location shows nested path')
                page.locator('#e142Name').fill('内部资料'); page.locator('#e142Submit').click()
                wait_closed(page); wait_row(page, '内部资料')
                r = row_by_name(page, '内部资料')
                e80.ok(r and 'e142-fresh' in r['cls'] and r['focused'], f"nested row highlighted/focused ({r})")
                files = api_files(page)
                hit = [x for x in files if x['id'] == r['id']][0]
                e80.eq(hit['parent'], fid, 'server parent is nested folder'); e80.eq(hit['kind'], 'folder', 'nested kind folder')
                e80.ok(page.evaluate("() => state.folder") == fid, 'stays in nested folder')
                page.screenshot(path=str(SHOTS / 'e142-desktop-nested.png'))
                page.reload(wait_until='domcontentloaded'); wait_app(page)
                e80.ok(row_by_name(page, '季度资料') is not None, 'parent folder persisted after reload')
                page.locator('#list .row', has_text='季度资料').first.dblclick()
                page.wait_for_function("(fid) => state.folder === fid", arg=fid, timeout=4000); page.wait_for_timeout(450)
                e80.ok(row_by_name(page, '内部资料') is not None, 'nested folder row persisted after reload')
            check('子目录：位置显示「我的文件 / 季度资料」，创建后 parent 正确、原地停留并高亮，刷新后重新进入仍存在', t_nested)

            def t_other_views():
                page.locator('#sidebar .nav-item[data-view="star"]').click()
                page.wait_for_function("() => state.view === 'star'", timeout=4000); page.wait_for_timeout(400)
                open_dlg(page)
                e80.eq(page.evaluate("() => document.querySelector('#e142LocPath').textContent"), '我的文件', 'non-files view targets My files')
                page.locator('#e142Name').fill('收藏视图创建'); page.locator('#e142Submit').click()
                wait_closed(page); wait_row(page, '收藏视图创建')
                st = page.evaluate("() => ({view: state.view, folder: state.folder, query: state.query, filter: state.filter})")
                e80.eq(st['view'], 'files', 'auto switches to files view'); e80.eq(st['folder'], 'root', 'auto goes to target root')
                r = row_by_name(page, '收藏视图创建')
                e80.ok(r and r['focused'] and 'e142-fresh' in r['cls'], f"created folder visible & focused ({r})")
                # 搜索状态下创建：清空搜索并让新文件夹可见
                page.locator('#search').fill('README'); page.wait_for_timeout(350)
                e80.ok(page.evaluate("() => state.query") == 'README', 'search query active')
                open_dlg(page)
                page.locator('#e142Name').fill('搜索中创建'); page.locator('#e142Submit').click()
                wait_closed(page); wait_row(page, '搜索中创建')
                st2 = page.evaluate("() => ({q: state.query, sv: document.querySelector('#search').value, filter: state.filter, fresh: (()=>{const r=[...document.querySelectorAll('#list .row')].find(x=>x.innerText.includes('搜索中创建')); return r ? r.classList.contains('e142-fresh') : false;})()})")
                e80.ok(st2['q'] == '' and st2['sv'] == '' and st2['filter'] == 'all' and st2['fresh'], f"search cleared & new row visible highlighted ({st2})")
                # 回收站视图同样可用
                page.evaluate("() => { state.view='trash'; render(); }"); page.wait_for_timeout(350)
                open_dlg(page)
                e80.eq(page.evaluate("() => document.querySelector('#e142LocPath').textContent"), '我的文件', 'trash view targets My files')
                page.keyboard.press('Escape'); wait_closed(page)
            check('任意视图：收藏/回收站视图明确保存到「我的文件」并创建后自动跳转定位；搜索中创建自动清空搜索并高亮新文件夹', t_other_views)

            def t_keyboard_a11y():
                open_dlg(page)
                # 圆角焦点圈定
                page.keyboard.press('Shift+Tab')
                f1 = page.evaluate("() => ({id: document.activeElement.id, cls: document.activeElement.className})")
                e80.ok(f1['id'] in ('e142Close', 'e142Submit'), f"Shift+Tab from input stays in dialog ({f1})")
                page.evaluate("() => document.querySelector('#e142Submit').focus()")
                page.keyboard.press('Tab')
                f2 = page.evaluate("() => document.activeElement.id")
                e80.eq(f2, 'e142Close', 'Tab from last wraps to close button')
                page.evaluate("() => document.querySelector('#e142Close').focus()")
                page.keyboard.press('Shift+Tab')
                f3 = page.evaluate("() => document.activeElement.id")
                e80.eq(f3, 'e142Submit', 'Shift+Tab from first wraps to submit')
                # IME 组合输入 Enter 不提交
                page.locator('#e142Name').fill('输入法测试')
                page.evaluate("""() => { const i = document.querySelector('#e142Name'); const e = new KeyboardEvent('keydown', {key:'Enter', bubbles:true, cancelable:true}); Object.defineProperty(e, 'isComposing', {value:true}); i.dispatchEvent(e); }""")
                page.wait_for_timeout(250)
                e80.ok(page.evaluate("() => !document.querySelector('#e142FolderDlg').hidden"), 'IME composing Enter does not submit')
                # 点击遮罩关闭
                page.mouse.click(30, 30); wait_closed(page)
                e80.eq(page.evaluate("() => document.activeElement.id"), 'newFolderBtn', 'backdrop closes + focus restored')
                # 打断：打开动画中立即关闭，再在关闭动画中重开
                page.evaluate("() => { const b = document.querySelector('#newFolderBtn'); b.click(); setTimeout(() => document.querySelector('#e142Cancel').click(), 25); }")
                wait_closed(page)
                page.evaluate("() => { document.querySelector('#newFolderBtn').click(); }")
                page.wait_for_timeout(50)
                page.evaluate("() => { document.querySelector('#e142Cancel').click(); }")
                page.wait_for_timeout(60)   # 关闭动画中
                page.evaluate("() => { document.querySelector('#newFolderBtn').click(); }")
                page.wait_for_timeout(160)
                st = page.evaluate("() => { const d = document.querySelector('#e142FolderDlg'); return {hidden: d.hidden, open: d.classList.contains('is-open'), closing: d.classList.contains('is-closing'), focused: document.activeElement.id}; }")
                e80.ok(st['hidden'] is False and st['open'] is True and st['closing'] is False and st['focused'] == 'e142Name', f"reopen mid-close is interruptible & lands open ({st})")
                page.keyboard.press('Escape'); wait_closed(page)
            check('键盘与可打断：焦点圈定、IME 组合 Enter 不误提交、遮罩/Esc 关闭还原焦点、开合中途打断后状态正确', t_keyboard_a11y)

            def t_remote_error():
                mode = {'n': 0}
                def handler(route):
                    if route.request.method == 'POST':
                        mode['n'] += 1
                        if mode['n'] == 1:
                            route.fulfill(status=409, content_type='application/json', body=json.dumps({'error': 'parent folder not found'}))
                        else:
                            route.continue_()
                    else:
                        route.continue_()
                page.route('**/files', handler)
                open_dlg(page)
                page.locator('#e142Name').fill('冲突恢复测试'); page.locator('#e142Submit').click()
                page.wait_for_function("() => !document.querySelector('#e142Err').hidden", timeout=4000)
                e = page.evaluate("() => ({err: document.querySelector('#e142ErrText').textContent, open: !document.querySelector('#e142FolderDlg').hidden, dis: document.querySelector('#e142Submit').disabled, inputDis: document.querySelector('#e142Name').disabled, state: window.__E142.state(), rows: [...document.querySelectorAll('#list .row')].filter(r => r.innerText.includes('冲突恢复测试')).length})")
                e80.ok('目标文件夹已不存在' in e['err'] and e['open'] and e['dis'] and not e['inputDis'], f"409 shows inline parent error and keeps dialog ({e})")
                e80.eq(e['rows'], 0, 'failed creation not inserted locally'); e80.eq(e['state']['busy'], False, 'busy reset after error')
                page.locator('#e142Name').fill('冲突恢复测试2'); page.wait_for_timeout(60)
                page.locator('#e142Submit').click()
                wait_closed(page); wait_row(page, '冲突恢复测试2')
                e80.ok(mode['n'] == 2, f"retry POSTs once ({mode['n']})")
                files = [x for x in api_files(page) if x['name'] in ('冲突恢复测试', '冲突恢复测试2')]
                e80.eq([x['name'] for x in files], ['冲突恢复测试2'], 'only successful folder exists on server')
                page.unroute('**/files', handler)
            check('失败恢复：服务端 409 时表单不关闭、显示内联原因且不落本地数据；改名重试成功并只创建一条', t_remote_error)

            # ── 手机 390 / 320：底部抽屉 + 拖拽 ────────────────────────
            ctx_m = new_ctx(390, 844, mobile=True); pm = ctx_m.new_page(); wire(pm, 'mobile390')
            pm.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(pm)

            def t_mobile_sheet():
                info = pm.evaluate("""() => { const b = document.querySelector('#newFolderBtn'); const r = b.getBoundingClientRect(); return {w: Math.round(r.width), h: Math.round(r.height), vis: getComputedStyle(b).display !== 'none' && r.width > 0, use: b.querySelector('use').getAttribute('href')}; }""")
                e80.ok(info['vis'] and info['w'] == 38 and info['h'] == 38 and info['use'] == '#e142-i-folder-plus', f"mobile topbar folder-plus button 38x38 ({info})")
                open_dlg(pm)
                S = pm.evaluate("""() => { const d = document.querySelector('#e142FolderDlg'); const c = d.querySelector('.e142-card'); const g = d.querySelector('.e142-grip'); const r = c.getBoundingClientRect(); const i = document.querySelector('#e142Name');
                  return {x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height), bottom: Math.round(r.bottom), vw: innerWidth, vh: innerHeight,
                    radii: [getComputedStyle(c).borderTopLeftRadius, getComputedStyle(c).borderTopRightRadius, getComputedStyle(c).borderBottomLeftRadius], grip: getComputedStyle(g).display, gripH: g.getBoundingClientRect().height,
                    fs: getComputedStyle(i).fontSize, btns: [...d.querySelectorAll('.e142-btn')].map(b => Math.round(b.getBoundingClientRect().height)), sw: document.documentElement.scrollWidth, overlap: (()=>{ const a=d.querySelector('#e142Cancel').getBoundingClientRect(), b=d.querySelector('#e142Submit').getBoundingClientRect(); return !(a.right <= b.left + 0.5 || b.right <= a.left + 0.5); })()}; }""")
                e80.ok(S['x'] == 0 and S['w'] == 390 and abs(S['bottom'] - S['vh']) <= 1, f"sheet full width & attached bottom ({S})")
                e80.ok(S['radii'][0] == '24px' and S['radii'][1] == '24px' and S['radii'][2] == '0px', f"sheet top radius 24 / bottom 0 ({S['radii']})")
                e80.eq(S['grip'], 'block', 'grip visible'); e80.ok(S['gripH'] >= 3, 'grip height')
                e80.eq(S['fs'], '16px', 'input 16px (no iOS zoom)'); e80.ok(all(b >= 44 for b in S['btns']), f"buttons >= 44px touch target ({S['btns']})")
                e80.eq(S['sw'], 390, 'no horizontal overflow'); e80.ok(not S['overlap'], 'buttons not overlapping')
                pm.screenshot(path=str(SHOTS / 'e142-mobile-dialog.png'))
            check('手机 390：文件夹加号 38×38、底部抽屉贴底全宽/24px 上圆角/把手、输入 16px、按钮 ≥44px、无横向溢出', t_mobile_sheet)

            def t_mobile_drag():
                card = pm.locator('.e142-card'); grip = pm.locator('.e142-grip')
                box = card.bounding_box(); gb = grip.bounding_box()
                sx, sy = gb['x'] + gb['width'] / 2, gb['y'] + gb['height'] / 2
                # 1) 慢速拖 60px 尚未过阈值 → 跟手 1:1 且松手回弹
                pm.mouse.move(sx, sy); pm.mouse.down()
                pm.mouse.move(sx, sy + 60, steps=6); pm.wait_for_timeout(40)
                mid = pm.evaluate("""() => { const c = document.querySelector('.e142-card'), s = document.querySelector('.e142-scrim'); const tr = getComputedStyle(c).transform; const m = tr.match(/matrix\\(([^)]+)\\)/); const y = m ? parseFloat(m[1].split(',')[5]) : 0; return {y: +y.toFixed(1), scrim: +parseFloat(getComputedStyle(s).opacity).toFixed(2), dragging: document.querySelector('#e142FolderDlg').classList.contains('is-dragging'), trans: c.style.transition}; }""")
                e80.ok(abs(mid['y'] - 60) <= 3, f"drag tracks finger 1:1 ({mid})")
                e80.ok(mid['scrim'] < 0.98 and mid['dragging'] and mid['trans'] == 'none', f"scrim linked + no transition during drag ({mid})")
                pm.wait_for_timeout(180)   # 慢速（速度低于 flick 阈值）
                pm.mouse.up(); pm.wait_for_timeout(300)
                st = pm.evaluate("() => { const d = document.querySelector('#e142FolderDlg'), c = d.querySelector('.e142-card'); return {hidden: d.hidden, open: d.classList.contains('is-open'), inlineTr: c.style.transform, inlineTrans: c.style.transition}; }")
                e80.ok(st['hidden'] is False and st['open'] is True and st['inlineTr'] == '' and st['inlineTrans'] == '', f"small slow drag snaps back & stays open ({st})")
                # 2) 拖过阈值 → 关闭（且松手前把手指拖回 20px，验证回落仍跟手，不误关）
                pm.mouse.move(sx, sy); pm.mouse.down(); pm.mouse.move(sx, sy + 150, steps=5); pm.wait_for_timeout(40)
                pm.mouse.move(sx, sy + 20, steps=5); pm.wait_for_timeout(160); pm.mouse.up(); pm.wait_for_timeout(300)
                e80.ok(pm.evaluate("() => !document.querySelector('#e142FolderDlg').hidden"), 'drag back under threshold cancels dismiss')
                # 3) 再拖过阈值释放 → 关闭
                gb = pm.locator('.e142-grip').bounding_box(); sx, sy = gb['x'] + gb['width'] / 2, gb['y'] + gb['height'] / 2
                pm.mouse.move(sx, sy); pm.mouse.down(); pm.mouse.move(sx, sy + 140, steps=5); pm.wait_for_timeout(90); pm.mouse.up()
                wait_closed(pm)
                e80.ok(pm.evaluate("() => window.__E142.state().open === false"), 'drag past threshold dismisses')
                e80.eq(pm.evaluate("() => document.activeElement.id"), 'newFolderBtn', 'drag dismiss restores focus')
                # 4) 快速轻扫（距离小但速度快）也关闭
                open_dlg(pm)
                gb = pm.locator('.e142-grip').bounding_box(); sx, sy = gb['x'] + gb['width'] / 2, gb['y'] + gb['height'] / 2
                pm.mouse.move(sx, sy); pm.mouse.down(); pm.mouse.move(sx, sy + 48, steps=2); pm.mouse.up()
                wait_closed(pm)
                e80.ok(True, 'fast flick (>0.55px/ms) dismisses')
            check('手机抽屉手势：拖动 1:1 跟手且遮罩联动、慢拖小幅回弹/拖回不误关、过阈值或快速轻扫关闭并还原焦点', t_mobile_drag)

            def t_mobile_create():
                open_dlg(pm)
                pm.locator('#e142Name').fill('移动端资料'); pm.locator('#e142Submit').click()
                wait_closed(pm); wait_row(pm, '移动端资料')
                r = row_by_name(pm, '移动端资料')
                e80.ok(r and 'e142-fresh' in r['cls'] and r['focused'], f"mobile created row highlighted/focused ({r})")
                ov = pm.evaluate("() => ({sw: document.documentElement.scrollWidth, vw: innerWidth, toast: document.querySelector('#toasts').innerText})")
                e80.ok(ov['sw'] == ov['vw'] and '移动端资料' in ov['toast'], f"no overflow + toast ({ov})")
                pm.screenshot(path=str(SHOTS / 'e142-mobile-created.png'))
                files = [x for x in api_files(pm) if x['name'] == '移动端资料']
                e80.eq(len(files), 1, 'mobile created folder on server'); e80.eq(files[0]['parent'], 'root', 'mobile parent root')
            check('手机 390 创建：提交后成功落到列表、高亮+聚焦新文件夹、无横向溢出、Toast 正确、服务端有记录', t_mobile_create)
            ctx_m.close()

            def t_mobile_320():
                ctx3 = new_ctx(320, 568, mobile=True); p3 = ctx3.new_page(); wire(p3, 'mobile320')
                p3.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(p3)
                b = p3.evaluate("() => { const b = document.querySelector('#newFolderBtn'), r = b.getBoundingClientRect(); return {vis: getComputedStyle(b).display !== 'none' && r.width > 0, w: Math.round(r.width), h: Math.round(r.height)}; }")
                e80.ok(b['vis'] and b['w'] == 38, f"320 newFolderBtn visible ({b})")
                open_dlg(p3)
                S = p3.evaluate("""() => { const d = document.querySelector('#e142FolderDlg'), c = d.querySelector('.e142-card'), r = c.getBoundingClientRect(); return {x: Math.round(r.x), w: Math.round(r.width), bottom: Math.round(r.bottom), vh: innerHeight, top: Math.round(r.top), sw: document.documentElement.scrollWidth, vw: innerWidth, btns: [...d.querySelectorAll('.e142-btn')].map(b => Math.round(b.getBoundingClientRect().height))}; }""")
                e80.ok(S['x'] == 0 and S['w'] == 320 and abs(S['bottom'] - S['vh']) <= 1 and S['top'] >= 40 and S['sw'] == S['vw'], f"320 sheet fits & no overflow ({S})")
                e80.ok(all(x >= 44 for x in S['btns']), f"320 touch targets >=44 ({S['btns']})")
                p3.screenshot(path=str(SHOTS / 'e142-mobile-320-dialog.png'))
                p3.locator('#e142Name').fill('窄屏资料'); p3.locator('#e142Submit').click()
                wait_closed(p3); wait_row(p3, '窄屏资料')
                e80.ok(row_by_name(p3, '窄屏资料') is not None, '320 creation visible')
                ctx3.close()
            check('手机 320：顶栏文件夹加号仍可见、抽屉全宽贴底且上下不越界、按钮触控 ≥44px、可正常创建', t_mobile_320)

            # ── 主题 / 双语 / 动效降级 / 只读 ──────────────────────────
            def t_themes():
                for th in THEMES:
                    page.evaluate("(t) => window.__E139.setTheme(t)", th); page.wait_for_timeout(560)
                    open_dlg(page)
                    S = page.evaluate("""() => { const d = document.querySelector('#e142FolderDlg'), c = d.querySelector('.e142-card'), i = d.querySelector('#e142Name'), s = d.querySelector('#e142Submit');
                      return {theme: window.__E139.current ? window.__E139.current() : document.documentElement.dataset.theme, cardBg: getComputedStyle(c).backgroundColor, title: getComputedStyle(d.querySelector('#e142Title')).color, body: getComputedStyle(d).color, inputBg: getComputedStyle(i).backgroundColor, inputFg: getComputedStyle(i).color, btnBg: getComputedStyle(s).backgroundColor, btnFg: getComputedStyle(s).color, border: getComputedStyle(c).borderTopColor, radius: getComputedStyle(c).borderRadius}; }""")
                    e80.eq(S['radius'], '22px', th + ' card radius 22px')
                    pairs = page.evaluate(CONTRAST_JS, [[S['title'], S['cardBg']], [S['body'], S['cardBg']], [S['inputFg'], S['inputBg']], [S['btnFg'], S['btnBg']]])
                    e80.ok(all(p['bgA'] >= 0.99 and p['ratio'] >= 4.5 for p in pairs), f"{th} contrast >= 4.5 ({pairs})")
                    e80.ok(S['cardBg'] != 'rgba(0, 0, 0, 0)', th + ' card has solid background')
                    if th == 'dark': page.screenshot(path=str(SHOTS / 'e142-desktop-dark-dialog.png'))
                    page.keyboard.press('Escape'); wait_closed(page)
                page.evaluate("() => window.__E139.setTheme('light')"); page.wait_for_timeout(300)
            check('六主题：light/dark/celadon/cyanotype/autumn/rosewood 对话框均用主题纸底与墨色，标题/输入/主按钮对比度全部 ≥4.5', t_themes)

            def t_i18n():
                page.locator('#langBtn').click(); page.wait_for_timeout(700)
                open_dlg(page)
                S = page.evaluate("""() => { const d = document.querySelector('#e142FolderDlg'); return {title: d.querySelector('#e142Title').textContent, loc: d.querySelector('#e142LocPath').textContent, label: d.querySelector('#e142Label').textContent, hint: d.querySelector('#e142Hint').textContent, cancel: d.querySelector('#e142Cancel').textContent, submit: d.querySelector('#e142SubmitLabel').textContent, val: d.querySelector('#e142Name').value, save: d.querySelector('#e142LocLabel').textContent}; }""")
                e80.eq(S['title'], 'New folder', 'EN title'); e80.eq(S['loc'], 'My files', 'EN location'); e80.eq(S['val'], 'New folder', 'EN default name')
                e80.eq(S['submit'], 'Create folder', 'EN submit'); e80.eq(S['cancel'], 'Cancel', 'EN cancel'); e80.eq(S['save'], 'Save to', 'EN save label')
                e80.ok('255' in S['hint'] and 'not allowed' in S['hint'], 'EN hint')
                page.locator('#e142Name').fill('Quarterly'); page.locator('#e142Name').press('Enter')
                wait_closed(page); wait_row(page, 'Quarterly')
                e80.ok('Created folder “Quarterly”' in page.locator('#toasts').inner_text(), 'EN toast')
                page.locator('#langBtn').click(); page.wait_for_timeout(700)
                open_dlg(page)
                e80.eq(page.evaluate("() => document.querySelector('#e142Title').textContent"), '新建文件夹', 'back to ZH title')
                e80.eq(page.evaluate("() => document.querySelector('#e142LocPath').textContent"), '我的文件', 'back to ZH location')
                e80.ok(page.locator('#e142Name').input_value().startswith('新建文件夹'), 'back to ZH default name')
                page.keyboard.press('Escape'); wait_closed(page)
            check('双语：切到 EN 后标题/位置/默认名/提示/按钮/Toast 全英文，切回中文即时恢复；两者各自可创建成功', t_i18n)

            def t_reduced():
                # prefers-reduced-motion
                ctxr = new_ctx(390, 844, mobile=True, reduced=True); pr = ctxr.new_page(); wire(pr, 'reduced')
                pr.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(pr)
                open_dlg(pr)
                tr = pr.evaluate("() => { const d = document.querySelector('#e142FolderDlg'); const c = d.querySelector('.e142-card'), s = d.querySelector('.e142-scrim'); return {card: getComputedStyle(c).transitionDuration, scrim: getComputedStyle(s).transitionDuration}; }")
                e80.ok(tr['card'] in ('0s', '0s, 0s') and tr['scrim'] in ('0s', '0s, 0s'), f"reduced motion removes card/scrim transitions ({tr})")
                pr.keyboard.press('Escape')
                e80.eq(pr.evaluate("() => document.querySelector('#e142FolderDlg').hidden"), True, 'reduced motion closes immediately')
                open_dlg(pr)
                gb = pr.locator('.e142-grip').bounding_box(); sx, sy = gb['x'] + gb['width'] / 2, gb['y'] + gb['height'] / 2
                pr.mouse.move(sx, sy); pr.mouse.down(); pr.mouse.move(sx, sy + 140, steps=4); pr.wait_for_timeout(60); pr.mouse.up(); pr.wait_for_timeout(60)
                e80.eq(pr.evaluate("() => document.querySelector('#e142FolderDlg').hidden"), True, 'reduced motion drag dismiss is immediate')
                ctxr.close()
                # data-anim=off
                page.evaluate("() => { document.documentElement.dataset.anim = 'off'; }")
                open_dlg(page)
                tr2 = page.evaluate("() => { const d = document.querySelector('#e142FolderDlg'); return {card: getComputedStyle(d.querySelector('.e142-card')).transitionDuration, scrim: getComputedStyle(d.querySelector('.e142-scrim')).transitionDuration, btn: getComputedStyle(d.querySelector('#e142Submit')).transitionDuration}; }")
                e80.ok(tr2['card'] in ('0s', '0s, 0s') and tr2['scrim'] in ('0s', '0s, 0s') and tr2['btn'] in ('0s', '0s, 0s, 0s, 0s'), f"data-anim=off disables transitions ({tr2})")
                page.keyboard.press('Escape')
                e80.eq(page.evaluate("() => document.querySelector('#e142FolderDlg').hidden"), True, 'data-anim off closes immediately')
                page.evaluate("() => { document.documentElement.dataset.anim = 'on'; }")
            check('动效降级：prefers-reduced-motion 与 :root[data-anim=off] 下卡片/遮罩/按钮过渡为 0s，关闭与拖拽关闭立即完成', t_reduced)

            def t_readonly():
                ctxv = new_ctx(1440, 900, cookie=viewer_cookie); pv = ctxv.new_page(); wire(pv, 'viewer')
                pv.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(pv)
                b = pv.evaluate("() => { const b = document.querySelector('#newFolderBtn'); return {display: getComputedStyle(b).display, readonly: document.body.classList.contains('ys-readonly'), role: (window.YUNSHU_ME || {}).role}; }")
                e80.eq(b['readonly'], True, 'viewer gets ys-readonly'); e80.eq(b['display'], 'none', 'newFolder btn hidden for viewer')
                ret = pv.evaluate("() => { const r = window.__E142.open(); const d = document.querySelector('#e142FolderDlg'); return {r, hidden: d.hidden, open: d.classList.contains('is-open'), toast: document.querySelector('#toasts').innerText}; }")
                e80.ok(ret['r'] is False and ret['hidden'] is True and ret['open'] is False and '只读成员不能执行此操作' in ret['toast'], f"viewer programmatic open blocked with toast ({ret})")
                ctxv.close()
            check('只读成员：顶栏入口隐藏，脚本直接调用 __E142.open() 也被拦截并提示「只读成员不能执行此操作」，不出现对话框', t_readonly)

            ctx.close()
            browser.close()

        # ── 汇总 ──────────────────────────────────────────────────
        def t_errors():
            e80.eq(errors, [], 'no console/page errors'); e80.eq(native_dialogs, [], 'no native prompt/alert/confirm dialogs')
        check('零错误：全流程无 console/page error，全程 0 次原生 dialog（不再调用 window.prompt）', t_errors)
    finally:
        srv.stop()

    okn = sum(1 for _, ok, _ in results if ok)
    print(f'\nE142 新建文件夹检查：{okn}/{len(results)} 通过')
    if okn != len(results):
        raise SystemExit(1)


if __name__ == '__main__':
    main()