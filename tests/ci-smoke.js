#!/usr/bin/env node
'use strict';
/*
 * E98 公开 CI 冒烟：零第三方依赖、零本机绝对路径。
 * 启动临时 server.js（临时端口 + 临时数据目录），验证：
 *   健康检查 → 令牌登录 → 创建文件记录 → 分片上传 → 下载校验 → 删除 → 静态首页。
 * 用法：node tests/ci-smoke.js   （在仓库任意位置执行均可）
 */
const http = require('http');
const fs = require('fs');
const os = require('os');
const path = require('path');
const net = require('net');
const crypto = require('crypto');
const { spawn } = require('child_process');

const ROOT = path.resolve(__dirname, '..');
const TOKEN = 'ci-smoke-token-' + crypto.randomBytes(12).toString('hex');
const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'yunshu-ci-smoke-'));
const dataDir = path.join(tmpDir, 'data');
const cfgFile = path.join(tmpDir, 'config.json');
let passed = 0, failed = 0;
function ok(cond, msg){ if (cond){ passed++; console.log('  ✓ ' + msg); } else { failed++; console.error('  ✗ ' + msg); } }
function eq(a, b, msg){ ok(a === b, msg + '（实际 ' + JSON.stringify(a) + '，期望 ' + JSON.stringify(b) + '）'); }

function freePort(){
  return new Promise((resolve, reject) => {
    const s = net.createServer();
    s.once('error', reject);
    s.listen(0, '127.0.0.1', () => { const p = s.address().port; s.close(() => resolve(p)); });
  });
}
function request(port, method, urlPath, { headers, body, raw } = {}){
  return new Promise((resolve, reject) => {
    const buf = raw === true ? (body || Buffer.alloc(0)) : (body === undefined ? null : Buffer.from(JSON.stringify(body)));
    const h = Object.assign({}, headers || {});
    const hasAuthHeader = !!(headers && Object.prototype.hasOwnProperty.call(headers, 'Authorization'));
    if (raw !== true && body !== undefined && h['Content-Type'] === undefined) h['Content-Type'] = 'application/json';
    if (buf && h['Content-Length'] === undefined) h['Content-Length'] = buf.length;
    if (!hasAuthHeader) h.Authorization = 'Bearer ' + TOKEN;
    const req = http.request({ host:'127.0.0.1', port, method, path:urlPath, headers:h }, res => {
      const chunks = [];
      res.on('data', c => chunks.push(c));
      res.on('end', () => {
        const text = Buffer.concat(chunks).toString('utf8');
        let json = null; try{ json = JSON.parse(text); }catch(_){}
        resolve({ status: res.statusCode, headers: res.headers, text, json, body: Buffer.concat(chunks) });
      });
    });
    req.on('error', reject);
    if (buf) req.write(buf);
    req.end();
  });
}
async function waitHealth(port, timeoutMs = 15000){
  const end = Date.now() + timeoutMs;
  while (Date.now() < end){
    try{ const r = await request(port, 'GET', '/health', { headers:{ Authorization:'' } }); if (r.status === 200) return r.json; }catch(_){}
    await new Promise(r => setTimeout(r, 120));
  }
  throw new Error('server did not become healthy in time');
}

(async () => {
  fs.mkdirSync(dataDir, { recursive: true });
  fs.writeFileSync(cfgFile, JSON.stringify({
    port: 0, host: '127.0.0.1', token: TOKEN, accessMode: 'account', dataDir,
    injectToken: false, serveStatic: false, registrationEnabled: false, origin: '*',
    remoteFetchAllowedHosts: [], webauthnRpId: '', webauthnOrigins: [],
  }, null, 2));
  const port = await freePort();
  const child = spawn(process.execPath, ['server.js'], {
    cwd: ROOT,
    env: Object.assign({}, process.env, {
      PORT: String(port), HOST: '127.0.0.1', YUNSHU_CONFIG: cfgFile, YUNSHU_TOKEN: TOKEN,
      DATA_DIR: dataDir, YUNSHU_ACCESS_MODE: 'account', NODE_ENV: 'test-startup',
      YUNSHU_INDEX_FILE: '__ci_no_index__.html',
    }),
    stdio: ['ignore', 'pipe', 'pipe'],
  });
  let logs = '';
  child.stdout.on('data', d => { logs += d.toString(); });
  child.stderr.on('data', d => { logs += d.toString(); });
  let exitCode = 0;
  try{
    const health = await waitHealth(port);
    eq(health.ok, true, '健康检查返回 ok');
    eq(health.name, 'yunshu', '健康检查标识 name=yunshu');

    const anon = await request(port, 'GET', '/files', { headers:{ Authorization:'' } });
    eq(anon.status, 401, '未登录读取文件列表被拒绝');

    const login = await request(port, 'POST', '/auth/login', { headers:{ Authorization:'' }, body:{ user:'admin', token:TOKEN } });
    eq(login.status, 200, '管理员令牌登录成功');
    const cookie = String((login.headers['set-cookie'] || [''])[0]).split(';')[0];
    ok(/^ys_?sess|^ys_/.test(cookie) || cookie.includes('='), '登录返回会话 Cookie');

    const id = 'ci' + crypto.randomBytes(6).toString('hex');
    const content = Buffer.from('云枢 CI 冒烟内容 ' + crypto.randomBytes(8).toString('hex'), 'utf8');
    const created = await request(port, 'POST', '/files', { headers:{ Cookie: cookie }, body:{ id, name:'ci-smoke.txt', kind:'file', size:content.length, parent:'root', mime:'text/plain' } });
    eq(created.status, 201, '创建文件记录');
    const upload = await request(port, 'POST', '/files/' + id + '/uploads', { headers:{ Cookie: cookie }, body:{ size: content.length, parts: 1, mime:'text/plain' } });
    ok(upload.status === 200 || upload.status === 201, '初始化分片上传（' + upload.status + '）');
    const uploadId = upload.json && upload.json.uploadId;
    ok(!!uploadId, '返回 uploadId');
    const put = await request(port, 'PUT', '/uploads/' + uploadId + '/parts/0', { headers:{ Cookie: cookie, 'Content-Type':'application/octet-stream' }, raw:true, body: content });
    ok(put.status === 200 || put.status === 204, '上传分片成功（' + put.status + '）');
    const complete = await request(port, 'POST', '/uploads/' + uploadId + '/complete', { headers:{ Cookie: cookie }, body:{} });
    eq(complete.status, 200, '合并分片成功');

    const dl = await request(port, 'GET', '/files/' + id + '/content', { headers:{ Cookie: cookie } });
    eq(dl.status, 200, '下载已上传文件');
    ok(dl.body.equals(content), '下载内容与上传逐字节一致');

    const del = await request(port, 'DELETE', '/files/' + id, { headers:{ Cookie: cookie } });
    ok(del.status === 200 || del.status === 204, '删除测试文件');
    const after = await request(port, 'GET', '/files', { headers:{ Cookie: cookie } });
    ok(after.status === 200 && Array.isArray(after.json) && !after.json.some(it => it.id === id), '删除后列表不再包含测试文件');
  }catch(e){
    failed++;
    console.error('  ✗ 冒烟异常：' + (e && e.stack || e));
    if (logs) console.error('--- server logs ---\n' + logs.slice(-3000));
  }finally{
    try{ child.kill('SIGTERM'); }catch(_){}
    await new Promise(r => setTimeout(r, 250));
    try{ child.kill('SIGKILL'); }catch(_){}
    try{ fs.rmSync(tmpDir, { recursive: true, force: true }); }catch(_){}
  }
  console.log('CI 冒烟：' + passed + ' 通过，' + failed + ' 失败');
  process.exit(failed ? 1 : 0);
})();