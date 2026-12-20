#!/usr/bin/env node
'use strict';
/*
 * E98 结构治理：根目录核心源码与两个版本目录的哈希一致性检查 / 同步。
 * 用法：
 *   node tools/editions.js --check [--root <repoDir>]
 *   node tools/editions.js --sync  [--root <repoDir>]
 * 根目录 server.js / index.html / landing.html / sw.js 是唯一规范源（canonical）；
 * 账户空间版/ 与 公共投递版/ 内的同名文件必须与根目录逐字节一致。
 * 零第三方依赖；目录不存在时跳过对应版本（例如发布包内不含版本目录）。
 */
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

const CORE = ['server.js', 'index.html', 'landing.html', 'sw.js'];
const EDITIONS = ['账户空间版', '公共投递版'];
const argv = process.argv.slice(2);
const mode = argv.includes('--sync') ? 'sync' : (argv.includes('--check') ? 'check' : '');
const rootIdx = argv.indexOf('--root');
const root = path.resolve(rootIdx >= 0 && argv[rootIdx + 1] ? argv[rootIdx + 1] : path.join(__dirname, '..'));

if (!mode){
  console.error('用法：node tools/editions.js --check|--sync [--root <repoDir>]');
  process.exit(2);
}
function sha256(buf){ return crypto.createHash('sha256').update(buf).digest('hex'); }
function fail(msg){ console.error('✗ ' + msg); process.exitCode = 1; }

if (!fs.existsSync(root)){ console.error('仓库目录不存在：' + root); process.exit(2); }
const canonical = {};
for (const name of CORE){
  const abs = path.join(root, name);
  if (!fs.existsSync(abs)){ console.error('缺少根目录核心文件：' + abs); process.exit(2); }
  canonical[name] = fs.readFileSync(abs);
}
console.log('规范源：' + root);
console.log('  ' + CORE.map(n => n + ' ' + sha256(canonical[n]).slice(0, 12)).join('  '));

let present = 0, copied = 0, mismatches = 0;
for (const dir of EDITIONS){
  const base = path.join(root, dir);
  if (!fs.existsSync(base) || !fs.statSync(base).isDirectory()){
    console.log('· 跳过不存在的版本目录：' + dir);
    continue;
  }
  present++;
  for (const name of CORE){
    const target = path.join(base, name);
    const exists = fs.existsSync(target);
    const current = exists ? fs.readFileSync(target) : null;
    const same = !!current && current.equals(canonical[name]);
    if (mode === 'sync'){
      if (!same){ fs.writeFileSync(target, canonical[name]); copied++; console.log('  ↻ 已同步 ' + dir + '/' + name); }
      continue;
    }
    if (!exists){ mismatches++; fail('缺少副本：' + dir + '/' + name); }
    else if (!same){ mismatches++; fail('副本与根目录不一致：' + dir + '/' + name + '（根 ' + sha256(canonical[name]).slice(0, 12) + ' / 副本 ' + sha256(current).slice(0, 12) + '）'); }
    else console.log('  ✓ ' + dir + '/' + name + ' ' + sha256(current).slice(0, 12));
  }
}
if (!present && mode === 'check') console.log('· 未发现版本目录，仅校验了根目录核心文件存在。');
if (mode === 'sync'){
  console.log('同步完成：' + copied + ' 个文件已更新（' + present + ' 个版本目录）。');
} else if (mismatches){
  console.error('一致性检查失败：' + mismatches + ' 项不一致，请运行 node tools/editions.js --sync 后复查。');
} else {
  console.log('一致性检查通过：' + present + ' 个版本目录与根目录逐字节一致。');
}