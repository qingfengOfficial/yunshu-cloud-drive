#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 真实存储口径回归：/me 与 /storage/overview 返回宿主磁盘真实容量，界面同时显示配置配额与真实磁盘余量，
# 管理诊断磁盘可用空间可正常格式化，文档与配置样例不再写死 2TB 配额。
import importlib.util, json, os, re, sys, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / '.tasks' / 'e151-real-storage'
CHROMIUM = '/usr/local/bin/chromium'
GB = 1024 ** 3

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

def api(srv, path):
    req = urllib.request.Request(srv.base + path, headers={'Authorization': 'Bearer ' + srv.token})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())

def main():
    SHOTS.mkdir(parents=True, exist_ok=True)

    def t_static():
        sv = (ROOT / 'server.js').read_text(encoding='utf-8')
        idx = (ROOT / 'index.html').read_text(encoding='utf-8')
        mcp = (ROOT / 'mcp.js').read_text(encoding='utf-8')
        ok('function hostDiskStats()' in sv, 'server.js 提供统一真实磁盘统计 hostDiskStats()')
        ok(sv.count('disk: hostDiskStats()') >= 2 and 'const disk = hostDiskStats();' in sv, '/me、/storage/overview 与管理诊断复用真实磁盘统计')
        ok('fs.statfsSync(DATA_DIR)' not in sv, '不再引用未定义的 DATA_DIR（管理诊断磁盘为空根因）')
        ok('2TB 配额' not in idx and 'd.disk.freeMB + \' MB\'' not in idx, '前端移除 2TB 写死注释与错误的 freeMB 字段渲染')
        ok('id="storageDisk"' in idx and 'e62-st-disk' in idx, '侧栏与存储清理助手接入真实宿主磁盘展示')
        ok('宿主磁盘' in mcp and '不假设固定值' in mcp, 'MCP 存储工具说明明确返回真实宿主磁盘且不假设固定容量')
        docs = ['docs/配置指南.md', 'docs/en/CONFIGURATION.md', 'docs/MCP支持.md', 'docs/en/MCP.md',
                'docs/Agent操作配置指南.md', 'docs/en/Agent-Setup.md']
        for d in docs:
            txt = (ROOT / d).read_text(encoding='utf-8')
            ok('2048' not in txt, f'{d} 不再出现 2048 示例配额')
        ok('overview.disk' in (ROOT / 'docs/MCP支持.md').read_text(encoding='utf-8'), 'MCP 指南说明 overview.disk 真实字段')
        ok('yunshu_storage_overview' in (ROOT / 'docs/Agent操作配置指南.md').read_text(encoding='utf-8'), 'Agent 指南要求实时查询存储数据')
    test('静态检查：真实磁盘口径、诊断字段修复、文档不再写死 2TB/2048', t_static)

    srv = LocalServer('e151disk', {'quotaGB': 1, 'maxFileGB': 1, 'versionMaxCount': 5})
    srv.start()
    try:
        st = os.statvfs(str(srv.data))
        host_total = st.f_blocks * st.f_frsize
        host_free = st.f_bavail * st.f_frsize

        def t_api():
            me = api(srv, '/me')
            ok(me['quota'] == 1 * GB, '/me.quota 仍为配置的 1 GB 应用配额')
            d = me.get('disk') or {}
            ok(d.get('totalBytes', 0) > 0, '/me.disk.totalBytes 返回真实文件系统总容量')
            ok(d.get('freeBytes', 0) > 0, '/me.disk.freeBytes 返回真实可用容量')
            ok(d.get('usedBytes', -1) == d['totalBytes'] - d['freeBytes'], '/me.disk.usedBytes = totalBytes - freeBytes')
            ok(abs(d['totalBytes'] - host_total) <= 2 * GB, f'/me.disk.totalBytes 与 statvfs 一致（{d["totalBytes"]}）')
            ok(abs(d['freeBytes'] - host_free) <= 4 * GB, f'/me.disk.freeBytes 与 statvfs 一致（{d["freeBytes"]}）')
            ov = api(srv, '/storage/overview')
            od = ov.get('disk') or {}
            ok(od.get('totalBytes') == d['totalBytes'], '/storage/overview.disk.totalBytes 与 /me 同口径')
            ok(od.get('freeBytes', 0) > 0 and abs(od['freeBytes'] - d['freeBytes']) <= 2 * GB, '/storage/overview.disk.freeBytes 为实时真实余量')
            diag = api(srv, '/diagnostics')
            dd = diag.get('disk') or {}
            ok(dd.get('totalBytes', 0) > 0 and dd.get('freeBytes', 0) > 0, '管理诊断 /diagnostics.disk 不再为 null（修复 DATA_DIR 未定义）')
            ok(abs(dd['freeBytes'] - host_free) <= 4 * GB, '管理诊断磁盘可用空间与 statvfs 一致')
            health = api(srv, '/admin/health')
            hd = health.get('storage', {}).get('disk') or {}
            ok(hd.get('totalBytes', 0) > 0 and abs(hd.get('freeBytes', 0) - host_free) <= 4 * GB, '/admin/health.storage.disk 返回真实宿主磁盘数据')
        test('接口：/me /storage/overview /admin/diagnostics 返回真实磁盘数据', t_api)

        def t_ui():
            from playwright.sync_api import sync_playwright
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])
                ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
                pg = ctx.new_page(); errs = []
                pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
                pg.on('pageerror', lambda e: errs.append(str(e)))
                pg.goto(srv.base + '/', wait_until='domcontentloaded')
                pg.wait_for_selector('#e17Gate .e57-card', timeout=9000)
                pg.fill('#e17Email', 'admin'); pg.fill('#e17Pass', srv.token); pg.click('.e57-go')
                pg.wait_for_function("() => !document.getElementById('e17Gate') && window.YUNSHU_ME && state.loadedOnce", timeout=15000)
                pg.wait_for_function("() => window.YUNSHU_ME && window.YUNSHU_ME.disk && window.YUNSHU_ME.disk.totalBytes > 0", timeout=8000)
                pg.wait_for_timeout(500)
                head = pg.locator('.storage-head').inner_text().replace('\n', ' ')
                ok('/ 1 GB' in head, '侧栏仍按配置配额 1 GB 作为应用配额显示: ' + head)
                disk_txt = pg.locator('#storageDisk').inner_text().strip()
                ok(pg.locator('#storageDisk').is_visible(), '侧栏真实磁盘行可见')
                ok('宿主磁盘' in disk_txt and '可用' in disk_txt and '共' in disk_txt and re.search(r'TB|GB', disk_txt), '侧栏显示真实宿主磁盘可用/总容量: ' + disk_txt)
                ok('undefined' not in disk_txt, '侧栏真实磁盘行不含 undefined')
                pg.locator('.storage').click()
                pg.wait_for_selector('#e62StBody .e62-st-hero', timeout=9000)
                panel = pg.locator('#e62StBody').inner_text().replace('\n', ' | ')
                ok('宿主磁盘' in panel and '可用' in panel, '存储清理助手显示宿主磁盘真实余量: ' + panel[:180])
                ok('共 1.0 GB' in panel, '存储清理助手仍显示应用配置配额 1 GB')
                ok('undefined' not in panel, '存储清理助手不含 undefined')
                pg.screenshot(path=str(SHOTS / 'storage-panel.png'))
                ok(not errs, '页面无控制台报错: ' + '; '.join(errs[:3]))
                ctx.close(); browser.close()
        test('界面：侧栏与存储清理助手同时展示应用配额与真实宿主磁盘余量', t_ui)
    finally:
        srv.stop()

    print(f'\n通过 {passed} 组测试')

if __name__ == '__main__':
    main()
