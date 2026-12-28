#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# E153：存储清理助手在手机上可随手指滑动滚动（动态视口 + 惯性滚动 + 安全区），加载只渲染一次。
import importlib.util, json, os, shutil, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / '.tasks' / 'e153-polish'
CHROMIUM = '/usr/local/bin/chromium'

spec = importlib.util.spec_from_file_location('e57', ROOT / 'tests' / 'e57-account-motion-check.py')
e57 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e57)
LocalServer = e57.LocalServer

passed = 0
def ok(cond, msg):
    if not cond: raise AssertionError(msg)
    print('  ✓', msg)
def test(name, fn):
    global passed
    print('▶', name); fn(); passed += 1


def seed_db(tmp_data):
    tmp_data.mkdir(parents=True, exist_ok=True)
    prod = ROOT / 'data' / 'db.json'
    if prod.exists() and not os.environ.get('E153_FORCE_SYNTH'):
        shutil.copyfile(prod, tmp_data / 'db.json')
        return
    items = {}
    kinds = [('报告', 'pdf', 3_200_000), ('截图', 'png', 1_500_000), ('备份', 'zip', 8_000_000),
             ('演示', 'mp4', 12_000_000), ('笔记', 'md', 24_000)]
    for i in range(42):
        name, ext, size = kinds[i % len(kinds)]
        nid = f'n{900000 + i}'
        items[nid] = {'id': nid, 'name': f'{name}-{i:02d}.{ext}', 'kind': 'file', 'parent': 'root', 'size': size + i * 1024,
                      'modified': f'2026-12-{(i % 28) + 1:02d}T09:{(i % 60):02d}:00.000Z',
                      'owner': '我', 'ownerId': 'admin', '_rev': 1, 'hasContent': False, 'mime': 'application/octet-stream'}
    for i in range(3):
        nid = f'f{900000 + i}'
        items[nid] = {'id': nid, 'name': f'归档目录-{i}', 'kind': 'folder', 'parent': 'root', 'size': 0,
                      'modified': '2026-12-20T09:00:00.000Z', 'owner': '我', 'ownerId': 'admin', '_rev': 1, 'hasContent': False, 'mime': ''}
    (tmp_data / 'db.json').write_text(json.dumps({'items': items}, ensure_ascii=False), encoding='utf-8')


def login(pg, srv):
    pg.wait_for_selector('#e17Gate .e57-card', timeout=9000)
    pg.fill('#e17Email', 'admin'); pg.fill('#e17Pass', srv.token)
    with pg.expect_navigation(wait_until='domcontentloaded', timeout=15000):
        pg.click('.e57-go')
    pg.wait_for_function("() => state.loadedOnce && !document.getElementById('e17Gate')", timeout=15000)
    pg.wait_for_timeout(300)


def main():
    SHOTS.mkdir(parents=True, exist_ok=True)

    def t_static():
        idx = (ROOT / 'index.html').read_text(encoding='utf-8')
        ok('overflow-y:auto;overflow-x:hidden' in idx and 'touch-action:pan-y' in idx and '-webkit-overflow-scrolling:touch' in idx,
           '存储助手内容区声明纵向滚动、惯性滚动与纵向手势')
        ok('readHash(); render();\n    state.loading = false' not in idx and '加载完成只渲染一次' in idx,
           'e10Load 加载完成后只渲染一次，去掉重复全量渲染')
        ok('let nFiles = 0, nStar = 0, nShare = 0, nTrash = 0;' in idx,
           'renderNav 一次遍历统计四类计数，不再重复过滤 DB')
        ok(idx.count('.e62-storage-scrim{height:100dvh') >= 1 and 'max-height:100dvh' in idx,
           '存储助手使用动态视口高度并限制面板最大高度')
        ok('content-visibility:auto' in idx and 'contain-intrinsic-size:auto var(--row-h, 58px)' in idx,
           '长列表行启用 content-visibility 行级虚拟化，视口外行不参与首屏布局')
        ok('.sidebar .storage{\n    position: static;' in idx and '手机抽屉：用量卡随导航一起滚动' in idx,
           '手机抽屉用量卡改为随导航滚动，不再 sticky 固定在底部遮挡导航')
    test('静态契约：存储滚动 + 加载只渲染一次 + 侧栏单次遍历', t_static)

    srv = LocalServer('e153storage', {'quotaGB': 10, 'maxFileGB': 1})
    seed_db(srv.tmp / 'data')
    srv.start()
    try:
        def t_mobile():
            from playwright.sync_api import sync_playwright
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])
                ctx = browser.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, device_scale_factor=2)
                pg = ctx.new_page(); errs = []
                pg.on('pageerror', lambda e: errs.append(str(e)))
                pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
                pg.goto(srv.base + '/', wait_until='domcontentloaded')
                login(pg, srv)
                pg.locator('#menuBtn').tap(); pg.wait_for_timeout(500)
                side = pg.evaluate("""() => {
                  const sb = document.getElementById('sidebar'), st = sb.querySelector('.storage');
                  const sr = sb.getBoundingClientRect(), r = st.getBoundingClientRect();
                  return { pos: getComputedStyle(st).position, top: Math.round(r.top), sbBottom: Math.round(sr.bottom),
                           scrollTop: sb.scrollTop, max: sb.scrollHeight - sb.clientHeight };
                }""")
                ok(side['pos'] == 'static', f"手机侧栏用量卡随内容滚动（position={side['pos']}）")
                ok(side['top'] >= side['sbBottom'] - 1, f"抽屉打开时用量卡不再固定在底部遮挡导航（卡顶 {side['top']} ≥ 抽屉底 {side['sbBottom']}）")
                cdp0 = ctx.new_cdp_session(pg)
                cdp0.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': 150, 'y': 620}]})
                for y in range(600, 220, -30):
                    cdp0.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': [{'x': 150, 'y': y}]})
                cdp0.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
                pg.wait_for_timeout(500)
                side2 = pg.evaluate("""() => {
                  const sb = document.getElementById('sidebar'), st = sb.querySelector('.storage');
                  return { scrollTop: sb.scrollTop, max: sb.scrollHeight - sb.clientHeight, top: Math.round(st.getBoundingClientRect().top) };
                }""")
                ok(side2['scrollTop'] > 100 and side2['top'] < side['top'], f"触摸上滑侧栏后用量卡随内容上移（scrollTop {side2['scrollTop']:.0f}/{side2['max']}，卡顶 {side['top']} → {side2['top']}）")
                pg.screenshot(path=str(SHOTS / 'mobile-sidebar-scrolled.png'))
                pg.locator('.storage').first.click()
                pg.wait_for_selector('#e62Storage:not([hidden]) .e62-st-body', timeout=8000)
                pg.wait_for_function("() => !document.querySelector('.e62-st-loading')", timeout=8000)
                pg.wait_for_timeout(500)
                info = pg.evaluate("""() => {
                  const p = document.querySelector('.e62-storage-panel'), b = document.querySelector('.e62-st-body');
                  const cs = getComputedStyle(b), pr = p.getBoundingClientRect(), br = b.getBoundingClientRect();
                  return { vh: innerHeight, panelBottom: Math.round(pr.bottom), panelH: Math.round(pr.height),
                           bodyH: Math.round(br.height), bottom: Math.round(br.bottom), client: b.clientHeight,
                           scroll: b.scrollHeight, overflowY: cs.overflowY, touchAction: cs.touchAction,
                           inertia: cs.webkitOverflowScrolling || cs.getPropertyValue('-webkit-overflow-scrolling') };
                }""")
                ok(info['overflowY'] == 'auto' and info['touchAction'] == 'pan-y', f"内容区可纵向滚动（overflow-y={info['overflowY']}, touch-action={info['touchAction']}）")
                ok(info['panelH'] <= info['vh'] and info['bottom'] <= info['vh'], f"面板不超出动态视口（面板 {info['panelH']}px / 视口 {info['vh']}px，内容底 {info['bottom']}px）")
                ok(info['scroll'] > info['client'], f"内容超过一屏可滚动（{info['scroll']} > {info['client']}）")
                # 真实触摸上滑：内容区 scrollTop 必须随手指移动
                cdp = ctx.new_cdp_session(pg)
                cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': 195, 'y': 700}]})
                for y in range(700, 240, -30):
                    cdp.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': [{'x': 195, 'y': y}]})
                cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
                pg.wait_for_timeout(700)
                st = pg.evaluate("() => document.querySelector('.e62-st-body').scrollTop")
                ok(st > 20, f"触摸上滑后内容区已滚动（scrollTop={st:.0f}）")
                pg.screenshot(path=str(SHOTS / 'mobile-storage-scrolled.png'))
                # 再向下滑回顶部，确认双向可滚
                cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': 195, 'y': 250}]})
                for y in range(250, 720, 30):
                    cdp.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': [{'x': 195, 'y': y}]})
                cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
                pg.wait_for_timeout(600)
                st2 = pg.evaluate("() => document.querySelector('.e62-st-body').scrollTop")
                ok(st2 < st, f"触摸下滑后内容区可回滚（scrollTop {st:.0f} → {st2:.0f}）")
                ok(not errs, '手机端存储助手无控制台报错: ' + '; '.join(errs[:3]))
                ctx.close(); browser.close()
        test('手机 390×844：存储清理助手随手指滚动', t_mobile)

        def t_desktop():
            from playwright.sync_api import sync_playwright
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])
                ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
                pg = ctx.new_page()
                pg.goto(srv.base + '/', wait_until='domcontentloaded')
                login(pg, srv)
                pg.locator('.storage').first.click()
                pg.wait_for_selector('#e62Storage:not([hidden]) .e62-st-body', timeout=8000)
                pg.wait_for_function("() => !document.querySelector('.e62-st-loading')", timeout=8000)
                pg.wait_for_timeout(500)
                info = pg.evaluate("""() => {
                  const b = document.querySelector('.e62-st-body'); const r = b.getBoundingClientRect();
                  return { client: b.clientHeight, scroll: b.scrollHeight, top: b.scrollTop, right: Math.round(r.right), vw: innerWidth };
                }""")
                ok(info['right'] <= info['vw'], '桌面端存储助手右侧抽屉不超出视口')
                bb = pg.locator('.e62-st-body').bounding_box()
                pg.mouse.move(bb['x'] + bb['width'] / 2, bb['y'] + bb['height'] / 2)
                pg.mouse.wheel(0, 480); pg.wait_for_timeout(500)
                st = pg.evaluate("() => document.querySelector('.e62-st-body').scrollTop")
                if info['scroll'] > info['client']:
                    ok(st > 0, f"桌面端滚轮可滚动存储内容（scrollTop={st:.0f}）")
                else:
                    ok(st == 0, f"桌面端一屏可完整显示存储内容（{info['client']}px）")
                ctx.close(); browser.close()
        test('桌面 1440×900：存储助手内容区可滚动或不溢出', t_desktop)
    finally:
        srv.stop()

    print(f'通过 {passed} 组测试')


if __name__ == '__main__':
    main()