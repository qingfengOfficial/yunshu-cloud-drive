#!/usr/bin/env node
'use strict';
/*
 * E47 云枢端到端验收：搜索 4.0 / 上传下载 / 分享留言 / 稳定性与安全。
 * 全程使用项目内 .tmp-e47-<pid> 隔离数据目录与随机本地端口，不触碰生产 data/ 与 data-public/。
 * 运行：node tests/e47-suite.js
 */
const fs = require('fs');
const path = require('path');
const os = require('os');
const net = require('net');
const crypto = require('crypto');
const { spawn, execFileSync } = require('child_process');

const ROOT = path.resolve(__dirname, '..');
const TMP = path.join(ROOT, '.tmp-e47-' + process.pid);
const DATA_DIR = path.join(TMP, 'data');
const CONFIG_FILE = path.join(TMP, 'config.json');
const ADMIN_TOKEN = 'e47-test-token-' + crypto.randomBytes(8).toString('hex');
const ADMIN = { admin: true };

let BASE = '';
let PORT = 0;
let child = null;
let serverLog = '';
const results = [];
const sha256 = buf => crypto.createHash('sha256').update(buf).digest('hex');
const sleep = ms => new Promise(r => setTimeout(r, ms));

function assert(cond, msg){ if (!cond) throw new Error(msg || 'assertion failed'); }
function eq(a, b, msg){ if (a !== b) throw new Error((msg || 'eq') + ': got ' + JSON.stringify(a) + ', expected ' + JSON.stringify(b)); }
async function test(name, fn){
  try{ await fn(); results.push({ name, ok:true }); console.log('✓ ' + name); }
  catch(e){ results.push({ name, ok:false, error:e }); console.error('✗ ' + name + '\n  ' + (e && e.stack ? e.stack.split('\n').slice(0,3).join('\n  ') : e)); }
}
function freePort(){
  return new Promise((resolve, reject) => {
    const s = net.createServer();
    s.once('error', reject);
    s.listen(0, '127.0.0.1', () => { const p = s.address().port; s.close(() => resolve(p)); });
  });
}
function startServer(){
  return new Promise((resolve, reject) => {
    serverLog = '';
    child = spawn(process.execPath, ['server.js'], {
      cwd: ROOT,
      env: {
        ...process.env,
        PORT: String(PORT),
        HOST: '127.0.0.1',
        YUNSHU_CONFIG: CONFIG_FILE,
        YUNSHU_TOKEN: ADMIN_TOKEN,
        YUNSHU_ACCESS_MODE: 'account',
        DATA_DIR,
        YUNSHU_SESSION_HOURS: '1',
        YUNSHU_SEARCH_INDEX_MAX_BYTES: String(128 * 1024),
      },
      stdio: ['ignore', 'pipe', 'pipe'],
    });
    child.stdout.on('data', d => { serverLog += d.toString(); });
    child.stderr.on('data', d => { serverLog += d.toString(); });
    child.once('exit', code => { if (child && !started) reject(new Error('server exited early: ' + code + '\n' + serverLog)); });
    let started = false;
    const startedAt = Date.now();
    (async () => {
      while (Date.now() - startedAt < 15000){
        if (child.exitCode != null) return reject(new Error('server exited early: ' + child.exitCode + '\n' + serverLog));
        try{
          const r = await fetch(BASE + '/health');
          if (r.ok){ started = true; resolve(); return; }
        }catch(e){}
        await sleep(80);
      }
      reject(new Error('server start timeout\n' + serverLog));
    })();
  });
}
function stopServer(){
  return new Promise(resolve => {
    if (!child || child.exitCode != null){ child = null; resolve(); return; }
    const c = child;
    const timer = setTimeout(() => { try{ c.kill('SIGKILL'); }catch(e){} }, 3000);
    c.once('exit', () => { clearTimeout(timer); child = null; resolve(); });
    try{ c.kill('SIGTERM'); }catch(e){ clearTimeout(timer); child = null; resolve(); }
  });
}

async function api(method, urlPath, opts = {}){
  const headers = { ...(opts.headers || {}) };
  if (opts.auth === 'admin' || opts.auth === undefined){
    if (opts.auth !== 'none') headers.Authorization = 'Bearer ' + ADMIN_TOKEN;
  }
  let cookie = opts.cookie || '';
  if (cookie){
    headers.Cookie = cookie;
    if (['POST','PUT','PATCH','DELETE'].includes(method) && !opts.omitOrigin) headers.Origin = BASE;
  }
  let payload = opts.body;
  if (opts.json !== undefined){
    const hasCt = Object.keys(headers).some(k => k.toLowerCase() === 'content-type');
    if (!hasCt) headers['Content-Type'] = 'application/json';
    payload = JSON.stringify(opts.json);
  }
  const res = await fetch(BASE + urlPath, { method, headers, body: payload, redirect:'manual' });
  if (opts.raw) return { status: res.status, headers: res.headers, buf: Buffer.from(await res.arrayBuffer()) };
  const text = await res.text();
  let data = null;
  try{ if ((res.headers.get('content-type') || '').includes('json')) data = JSON.parse(text); }catch(e){}
  return { status: res.status, headers: res.headers, data, text };
}

async function createFolder(name, parent='root', client){
  const id = 'd' + crypto.randomBytes(6).toString('hex');
  const r = await client('POST', '/files', { json:{ id, name, kind:'folder', size:0, parent } });
  eq(r.status, 201, 'create folder ' + name);
  return id;
}
async function createRecord(client, name, opts = {}){
  const id = opts.id || ('f' + crypto.randomBytes(8).toString('hex'));
  const r = await client('POST', '/files', { json:{
    id, name, kind: opts.kind || 'code', size:0, parent: opts.parent || 'root',
    mime: opts.mime || 'text/plain', ...(opts.extra || {}),
  }});
  eq(r.status, opts.existing ? 200 : 201, 'create record ' + name + ' ' + r.text);
  return id;
}
async function uploadContent(client, id, buf, opts = {}){
  const mime = opts.mime || 'text/plain';
  const parts = opts.parts || 1;
  const chunk = Math.ceil(buf.length / parts) || 1;
  const fp = opts.fingerprint || sha256(buf);
  const first = await client('POST', `/files/${encodeURIComponent(id)}/uploads`, {
    json:{ size: buf.length, parts, mime, fingerprint: fp },
  });
  assert([200,201].includes(first.status), 'create upload session ' + first.status + ' ' + first.text);
  const uploadId = first.data.uploadId || id;
  for (let i = 0; i < parts; i++){
    const part = buf.subarray(i * chunk, i === parts - 1 ? buf.length : (i + 1) * chunk);
    const r = await client('PUT', `/uploads/${encodeURIComponent(uploadId)}/parts/${i}`, {
      body: part, headers:{ 'Content-Type':'application/octet-stream' },
    });
    eq(r.status, 204, 'put part ' + i + ' ' + r.text);
  }
  const done = await client('POST', `/uploads/${encodeURIComponent(uploadId)}/complete`, { json:{} });
  eq(done.status, 200, 'complete upload ' + done.text);
  return first.data;
}
async function uploadFile(client, name, content, opts = {}){
  const buf = Buffer.isBuffer(content) ? content : Buffer.from(content, 'utf8');
  const id = await createRecord(client, name, opts);
  await uploadContent(client, id, buf, opts);
  return id;
}

async function main(){
  fs.mkdirSync(TMP, { recursive: true });
  PORT = await freePort();
  BASE = `http://127.0.0.1:${PORT}`;
  fs.writeFileSync(CONFIG_FILE, JSON.stringify({
    port: PORT, host:'127.0.0.1', accessMode:'account', dataDir: DATA_DIR,
    token: ADMIN_TOKEN, serveStatic:false, injectToken:false,
    quotaGB: 1, maxFileGB: 0.1, zipLimitGB: 0.2, downloadCacheGB: 0.5,
    versionMaxCount: 2, trashRetentionDays: 0, searchIndexMaxBytes: 128 * 1024,
  }, null, 2));
  await startServer();
  const admin = (m, p, o = {}) => api(m, p, { ...o, auth: o.auth !== undefined ? o.auth : 'admin' });

  /* ── 1. 健康、认证与基础隔离 ── */
  let health;
  await test('健康检查 exposes E47 capabilities', async () => {
    health = await api('GET', '/health', { auth:'none' });
    eq(health.status, 200);
    for (const k of ['searchIndex','searchHighlight','shareComments','transferControls','downloadQueuePrune','searchRebuild']) eq(health.data.features[k], true, 'feature ' + k);
  });
  await test('未认证访问搜索/索引接口返回 401', async () => {
    eq((await api('GET', '/search?q=needle', { auth:'none' })).status, 401);
    eq((await api('GET', '/search/stats', { auth:'none' })).status, 401);
    eq((await api('POST', '/search/reindex', { auth:'none', json:{} })).status, 401);
  });
  await test('路径穿越被拒绝', async () => {
    const r = await api('GET', '/files/..%2f..%2fetc%2fpasswd/content', { auth:'admin' });
    assert([400, 404].includes(r.status), 'got ' + r.status);
  });

  let folderDocs, alphaId, planId, trashId, shareId;
  let memberCookie = '';

  /* ── 2. 搜索 4.0 ── */
  await test('搜索 4.0：首次建索引、正文命中、高亮区间与回收站过滤', async () => {
    folderDocs = await createFolder('docs', 'root', admin);
    alphaId = await uploadFile(admin, 'alpha.txt', '云枢 E47 全文索引 alpha needle 高亮摘要\n第二行 needle again', { mime:'text/plain' });
    planId = await uploadFile(admin, 'plan.md', 'Project roadmap needle in nested file', { parent:folderDocs, mime:'text/markdown' });
    trashId = await uploadFile(admin, 'trash.txt', 'hidden needle trash', { mime:'text/plain' });
    const tr = await admin('PATCH', `/files/${trashId}`, { json:{ trashed:true } });
    eq(tr.status, 200);
    const r = await admin('GET', '/search?q=needle');
    eq(r.status, 200);
    eq(r.data.total, 2, 'trashed file must be excluded');
    const ids = r.data.results.map(x => x.id).sort();
    eq(ids.join(','), [alphaId, planId].sort().join(','));
    const alpha = r.data.results.find(x => x.id === alphaId);
    eq(alpha.match, 'content');
    assert(alpha.snippet.includes('needle'), 'snippet should contain needle');
    assert(Array.isArray(alpha.snippetRanges) && alpha.snippetRanges.length >= 1, 'snippetRanges missing');
    for (const [a, b] of alpha.snippetRanges){
      eq(alpha.snippet.slice(a, b).toLowerCase(), 'needle', 'range slice');
      assert(a >= 0 && b <= alpha.snippet.length && b > a, 'range bounds');
    }
    const plan = r.data.results.find(x => x.id === planId);
    eq(plan.match, 'content');
    assert(plan.path.includes('docs') && plan.path.includes('plan.md'), 'path should include nested folder');
    assert(r.data.index && r.data.index.scanned >= 2, 'first search should scan text files');
    assert(r.data.index.docs >= 2, 'index should hold docs');
    const trashed = await admin('GET', '/search?q=needle&includeTrashed=1');
    eq(trashed.data.total, 3, 'includeTrashed=1 should include trashed');
    assert(trashed.data.results.some(x => x.id === trashId && x.trashed === true), 'trashed result flag');
  });
  await test('搜索 4.0：二次检索复用索引，重命名改名不改内容', async () => {
    const r = await admin('GET', '/search?q=needle');
    eq(r.status, 200);
    eq(r.data.index.scanned, 0, 'second search must not rescan');
    assert(r.data.index.reused >= 2, 'reused count');
    const rn = await admin('PATCH', `/files/${alphaId}`, { json:{ name:'renamed-alpha.txt' } });
    eq(rn.status, 200);
    const n = await admin('GET', '/search?q=renamed');
    eq(n.status, 200);
    const hit = n.data.results.find(x => x.id === alphaId);
    assert(hit && hit.match === 'name', 'rename searchable immediately');
    const c = await admin('GET', '/search?q=needle');
    assert(c.data.results.some(x => x.id === alphaId), 'content still indexed after rename');
    eq(c.data.index.scanned, 0, 'rename should not rescan content');
  });
  await test('搜索 4.0：内容更新增量失效，删除清理索引', async () => {
    const updated = Buffer.from('freshword updated needle 新内容', 'utf8');
    const up = await uploadContent(admin, alphaId, updated, { mime:'text/plain' });
    assert(up, 'overwrite upload');
    const fresh = await admin('GET', '/search?q=freshword');
    assert(fresh.data.results.some(x => x.id === alphaId), 'new content searchable');
    const old = await admin('GET', '/search?q=' + encodeURIComponent('云枢 E47 全文索引'));
    assert(!old.data.results.some(x => x.id === alphaId), 'old content term must disappear');
    assert(fresh.data.index.scanned >= 1, 'overwrite must rescan');
    const del = await admin('DELETE', `/files/${planId}`);
    eq(del.status, 204);
    const after = await admin('GET', '/search?q=needle');
    assert(!after.data.results.some(x => x.id === planId), 'deleted file must disappear');
    assert(after.data.index.pruned >= 1, 'deleted file pruned from index');
    const re = await admin('POST', '/search/reindex', { json:{} });
    eq(re.status, 200);
    assert(re.data.ok === true && re.data.scanned >= 1, 'reindex scans');
    const stats = await admin('GET', '/search/stats');
    eq(stats.status, 200);
    assert(stats.data.limitBytes === 128 * 1024 && stats.data.docs >= 1, 'stats');
  });
  await test('搜索 4.0：损坏索引自动重建，不返回 500', async () => {
    const idxFile = path.join(DATA_DIR, 'search-index', crypto.createHash('sha256').update('search-index\nadmin').digest('hex').slice(0, 24) + '.json');
    assert(fs.existsSync(idxFile), 'index file should exist');
    fs.writeFileSync(idxFile, '{broken-json', 'utf8');
    const r = await admin('GET', '/search?q=needle');
    eq(r.status, 200);
    assert(r.data.results.some(x => x.id === alphaId), 'search works after corrupt index');
    eq(r.data.index.recovered, true, 'recovered flag');
    const repaired = JSON.parse(fs.readFileSync(idxFile, 'utf8'));
    assert(repaired.version === 1 && repaired.docs && repaired.docs[alphaId], 'index file repaired');
  });

  /* ── 3. 多账户权限隔离 ── */
  let userId;
  await test('创建成员账户并登录（独立空间）', async () => {
    const email = 'member47@example.com', password = 'MemberPass#47x';
    const created = await admin('POST', '/admin/users', { json:{ email, password, role:'editor', quotaGB:1 } });
    eq(created.status, 201, created.text);
    userId = created.data.user.id;
    const login = await api('POST', '/auth/login', { auth:'none', json:{ email, password } });
    eq(login.status, 200, login.text);
    const cookies = login.headers.getSetCookie ? login.headers.getSetCookie() : [login.headers.get('set-cookie') || ''];
    memberCookie = String(cookies.find(x => x.startsWith('yunshu_sid=')) || cookies[0] || '').split(';')[0];
    assert(memberCookie.startsWith('yunshu_sid='), 'session cookie missing');
  });
  const member = (m, p, o = {}) => api(m, p, { ...o, auth:'none', cookie: memberCookie });
  await test('成员搜索与文件访问不能越权看到管理员内容', async () => {
    const s1 = await member('GET', '/search?q=needle');
    eq(s1.status, 200);
    eq(s1.data.total, 0, 'member must not see admin content');
    const mid = await uploadFile(member, 'member.txt', 'memberonlytoken xyz', { mime:'text/plain' });
    const s2 = await member('GET', '/search?q=memberonlytoken');
    eq(s2.data.total, 1);
    eq(s2.data.results[0].id, mid);
    const adminSearch = await admin('GET', '/search?q=memberonlytoken');
    eq(adminSearch.data.total, 0, 'admin search must not see member content');
    const content = await member('GET', `/files/${alphaId}/content`, { raw:true });
    eq(content.status, 404, 'member cannot read admin blob');
    const adminHealth = await member('GET', '/admin/health');
    eq(adminHealth.status, 403, 'member cannot access admin health');
    const adminCreate = await member('POST', '/admin/users', { json:{ email:'x@example.com', password:'1234567890x', role:'viewer', quotaGB:1 } });
    eq(adminCreate.status, 403);
  });
  await test('安全：Cookie 写请求缺 Origin/同源上下文被 CSRF 拦截', async () => {
    const r = await member('POST', '/files', { omitOrigin:true, json:{ id:'x' + crypto.randomBytes(6).toString('hex'), name:'csrf.txt', kind:'code', size:0, parent:'root' } });
    eq(r.status, 403, r.text);
    assert(/CSRF/i.test(r.text), 'CSRF error expected');
  });

  /* ── 4. 分享与协作 ── */
  let shareSlug, shareCommentId;
  await test('分享留言：公开读取、留言、计数、输入校验与 XSS 原文由前端转义', async () => {
    shareId = await uploadFile(admin, 'sharefile.txt', 'share document content', { mime:'text/plain' });
    const created = await admin('POST', '/shares', { json:{ ids:[shareId], perm:'view', expiryDays:7, name:'E47 分享' } });
    eq(created.status, 201, created.text);
    shareSlug = created.data.slug;
    eq(created.data.allowComments, true, 'default comments enabled');
    const pub1 = await api('GET', `/s/${shareSlug}`, { auth:'none' });
    eq(pub1.status, 200);
    eq(pub1.data.commentsEnabled, true);
    eq(pub1.data.commentCount, 0);
    eq(pub1.data.accessCount, 1);
    const posted = await api('POST', `/s/${shareSlug}/comments`, { auth:'none', json:{ name:'访客A', text:'写得好 <b>bold</b>' } });
    eq(posted.status, 201, posted.text);
    shareCommentId = posted.data.comment.id;
    assert(shareCommentId.startsWith('sc'), 'comment id');
    eq(posted.data.comment.name, '访客A');
    eq(posted.data.commentCount, 1);
    const pub2 = await api('GET', `/s/${shareSlug}`, { auth:'none' });
    eq(pub2.data.accessCount, 2);
    eq(pub2.data.commentCount, 1);
    eq(pub2.data.comments.length, 1);
    eq(pub2.data.comments[0].text, '写得好 <b>bold</b>', 'raw text stored for safe client escaping');
    eq((await api('POST', `/s/${shareSlug}/comments`, { auth:'none', json:{ text:'   ' } })).status, 400);
    eq((await api('POST', `/s/${shareSlug}/comments`, { auth:'none', json:{ text:'x'.repeat(501) } })).status, 400);
    eq((await api('POST', `/s/${shareSlug}/comments`, { auth:'none', body:'x', headers:{ 'Content-Type':'text/plain' } })).status, 415);
    eq((await api('POST', `/s/${shareSlug}/comments`, { auth:'none', body:'{bad', headers:{ 'Content-Type':'application/json' } })).status, 400);
  });
  await test('分享留言：提取码校验、投递分享禁留言、关闭/重开留言开关', async () => {
    const coded = await admin('POST', '/shares', { json:{ ids:[shareId], perm:'view', code:'2468', expiryDays:7 } });
    eq(coded.status, 201);
    const cslug = coded.data.slug;
    eq((await api('POST', `/s/${cslug}/comments`, { auth:'none', json:{ text:'无码' } })).status, 401);
    const ok = await api('POST', `/s/${cslug}/comments?code=2468`, { auth:'none', json:{ text:'带提取码留言' } });
    eq(ok.status, 201, ok.text);
    eq(ok.data.comment.name, '访客');
    eq(ok.data.commentCount, 1);
    const drop = await admin('POST', '/shares', { json:{ ids:[folderDocs], perm:'drop', expiryDays:7 } });
    eq(drop.status, 201);
    eq(drop.data.allowComments, false, 'drop share never comments');
    const pubDrop = await api('GET', `/s/${drop.data.slug}`, { auth:'none' });
    eq(pubDrop.data.commentsEnabled, false);
    eq((await api('POST', `/s/${drop.data.slug}/comments`, { auth:'none', json:{ text:'投递留言' } })).status, 403);
    const off = await admin('POST', '/shares', { json:{ slug:shareSlug, ids:[shareId], perm:'view', expiryDays:7, allowComments:false } });
    eq(off.status, 201);
    eq(off.data.slug, shareSlug);
    eq(off.data.allowComments, false);
    const pubOff = await api('GET', `/s/${shareSlug}`, { auth:'none' });
    eq(pubOff.data.commentsEnabled, false);
    eq(pubOff.data.comments.length, 0);
    eq((await api('POST', `/s/${shareSlug}/comments`, { auth:'none', json:{ text:'关闭后留言' } })).status, 403);
    const on = await admin('POST', '/shares', { json:{ slug:shareSlug, ids:[shareId], perm:'view', expiryDays:7, allowComments:true } });
    eq(on.data.allowComments, true);
    const pubOn = await api('GET', `/s/${shareSlug}`, { auth:'none' });
    eq(pubOn.data.commentsEnabled, true);
    eq(pubOn.data.commentCount, 1);
    eq(pubOn.data.comments[0].id, shareCommentId);
  });
  await test('分享留言：成员不能删除他人留言；所有者可删且审计不落正文', async () => {
    const forbidden = await member('DELETE', `/shares/${shareSlug}/comments/${shareCommentId}`);
    eq(forbidden.status, 404, 'cross-owner delete must fail');
    const still = await api('GET', `/s/${shareSlug}`, { auth:'none' });
    assert(still.data.comments.some(c => c.id === shareCommentId), 'comment must still exist');
    const list = await member('GET', '/shares');
    assert(!list.data.some(s => s.slug === shareSlug), 'member shares list must not contain admin share');
    const cannotShare = await member('POST', '/shares', { json:{ ids:[shareId], perm:'view' } });
    eq(cannotShare.status, 400, 'cannot share admin item');
    const del = await admin('DELETE', `/shares/${shareSlug}/comments/${shareCommentId}`);
    eq(del.status, 200, del.text);
    eq(del.data.commentCount, 0);
    const after = await api('GET', `/s/${shareSlug}`, { auth:'none' });
    eq(after.data.comments.length, 0);
    const audit = fs.readFileSync(path.join(DATA_DIR, 'audit.log'), 'utf8');
    assert(audit.includes('"method":"SHARE_COMMENT"'), 'audit SHARE_COMMENT present');
    assert(audit.includes('"method":"SHARE_COMMENT_DELETE"'), 'audit SHARE_COMMENT_DELETE present');
    assert(!audit.includes('写得好') && !audit.includes('<b>bold</b>'), 'audit must not contain comment body');
  });
  await test('分享访问上限仍生效（回归）', async () => {
    const one = await admin('POST', '/shares', { json:{ ids:[shareId], perm:'view', maxAccess:1, expiryDays:7 } });
    eq(one.status, 201);
    eq((await api('GET', `/s/${one.data.slug}`, { auth:'none' })).status, 200);
    eq((await api('GET', `/s/${one.data.slug}`, { auth:'none' })).status, 410);
  });

  /* ── 5. 上传下载增强与回归 ── */
  const resumeBuf = Buffer.alloc(8192);
  for (let i = 0; i < resumeBuf.length; i++) resumeBuf[i] = i % 251;
  let resumeId;
  await test('上传增强：分片续传、完整性校验与 Range 下载', async () => {
    resumeId = await createRecord(admin, 'resume.bin', { kind:'file', mime:'application/octet-stream' });
    const fp = sha256(resumeBuf);
    const first = await admin('POST', `/files/${resumeId}/uploads`, { json:{ size:resumeBuf.length, parts:2, mime:'application/octet-stream', fingerprint:fp } });
    eq(first.status, 201, first.text);
    const uploadId = first.data.uploadId;
    const p0 = await admin('PUT', `/uploads/${uploadId}/parts/0`, { body:resumeBuf.subarray(0, 4096), headers:{ 'Content-Type':'application/octet-stream' } });
    eq(p0.status, 204);
    const resume = await admin('POST', `/files/${resumeId}/uploads`, { json:{ size:resumeBuf.length, parts:2, mime:'application/octet-stream', fingerprint:fp } });
    eq(resume.status, 200);
    eq(resume.data.resumed, true);
    eq(JSON.stringify(resume.data.received), '[0]');
    const p1 = await admin('PUT', `/uploads/${uploadId}/parts/1`, { body:resumeBuf.subarray(4096), headers:{ 'Content-Type':'application/octet-stream' } });
    eq(p1.status, 204);
    const done = await admin('POST', `/uploads/${uploadId}/complete`, { json:{} });
    eq(done.status, 200, done.text);
    eq(done.data.size, resumeBuf.length);
    const full = await admin('GET', `/files/${resumeId}/content`, { raw:true });
    eq(full.status, 200);
    assert(full.buf.equals(resumeBuf), 'uploaded content mismatch');
    const part = await admin('GET', `/files/${resumeId}/content`, { raw:true, headers:{ Range:'bytes=100-199' } });
    eq(part.status, 206);
    eq(part.headers.get('content-range'), `bytes 100-199/${resumeBuf.length}`);
    assert(part.buf.equals(resumeBuf.subarray(100, 200)), 'range content mismatch');
  });
  await test('上传增强：秒传命中相同内容并维护哈希索引', async () => {
    const dedupId = await createRecord(admin, 'dedup.bin', { kind:'file', mime:'application/octet-stream' });
    let deduped = false;
    for (let i = 0; i < 40 && !deduped; i++){
      const r = await admin('POST', '/uploads/check', { json:{ sha256:sha256(resumeBuf), size:resumeBuf.length, targetId:dedupId } });
      if (r.status === 200 && r.data.deduped === true) deduped = true;
      else await sleep(50);
    }
    assert(deduped, 'dedup should hit after hash index built');
    const full = await admin('GET', `/files/${dedupId}/content`, { raw:true });
    assert(full.buf.equals(resumeBuf), 'dedup content mismatch');
    const miss = await admin('POST', '/uploads/check', { json:{ sha256:sha256(Buffer.from('no-such')), size:7, targetId:dedupId } });
    eq(miss.status, 200);
    eq(miss.data.deduped, false);
  });
  await test('下载队列增强：仅清理已结束任务，活动任务保留', async () => {
    const dlId = await uploadFile(admin, 'dl.txt', 'download queue payload', { mime:'text/plain' });
    const created = await admin('POST', '/downloads', { json:{ ids:[dlId], name:'dl.txt' } });
    eq(created.status, 201, created.text);
    const jobId = created.data.id;
    let job = null;
    for (let i = 0; i < 60; i++){
      const r = await admin('GET', `/downloads/${jobId}`);
      if (r.status === 200 && ['ready','failed'].includes(r.data.status)){ job = r.data; break; }
      await sleep(50);
    }
    assert(job && job.status === 'ready', 'download job should become ready: ' + JSON.stringify(job));
    const active = await admin('POST', '/downloads', { json:{ ids:[dlId], name:'active.txt' } });
    eq(active.status, 201);
    const activeId = active.data.id;
    let activeJob = null;
    for (let i = 0; i < 60; i++){
      const r = await admin('GET', `/downloads/${activeId}`);
      if (r.status === 200 && ['ready','failed'].includes(r.data.status)){ activeJob = r.data; break; }
      await sleep(50);
    }
    assert(activeJob && activeJob.status === 'ready', 'second job ready');
    eq((await admin('DELETE', `/downloads/${jobId}`)).status, 204);
    const pruned = await admin('POST', '/downloads/prune', { json:{} });
    eq(pruned.status, 200, pruned.text);
    assert(pruned.data.removed >= 1, 'cancelled job should be pruned');
    eq((await admin('GET', `/downloads/${jobId}`)).status, 404, 'pruned job gone');
    const kept = await admin('GET', `/downloads/${activeId}`);
    eq(kept.status, 200, 'active job must remain');
    assert(['ready','downloading','queued'].includes(kept.data.status), 'active job status ' + kept.data.status);
    await admin('DELETE', `/downloads/${activeId}`);
    const p2 = await admin('POST', '/downloads/prune', { json:{} });
    assert(p2.data.removed >= 1, 'cleanup cancelled active job');
  });

  /* ── 6. 稳定性：重启复用索引 / 健康检查 / 数据守护 ── */
  await test('重启后搜索索引持久化复用且不重扫', async () => {
    // 先把重启前新增的文件增量入索引，再验证重启后复用持久化索引。
    const warm = await admin('GET', '/search?q=needle');
    eq(warm.status, 200);
    await stopServer();
    await startServer();
    const r = await admin('GET', '/search?q=needle');
    eq(r.status, 200);
    assert(r.data.results.some(x => x.id === alphaId), 'result after restart');
    eq(r.data.index.scanned, 0, 'persistent index reused after restart');
  });
  await test('数据完整性与备份恢复工具验证', async () => {
    const h = await admin('GET', '/admin/health');
    eq(h.status, 200);
    eq(h.data.ok, true, 'admin health ok');
    eq(h.data.integrity.missingBlobs, 0, 'missing blobs');
    eq(h.data.integrity.sizeMismatch, 0, 'size mismatch');
    eq(h.data.integrity.missingVersions, 0, 'missing versions');
    const verifyOut = execFileSync(process.execPath, ['tools/e42-data-guard.js', 'verify', DATA_DIR], { cwd: ROOT, encoding:'utf8' });
    const verified = JSON.parse(verifyOut);
    eq(verified.ok, true, 'data guard verify');
    const backupRoot = path.join(TMP, 'backups');
    const backupOut = execFileSync(process.execPath, ['tools/e42-data-guard.js', 'backup', DATA_DIR, backupRoot], { cwd: ROOT, encoding:'utf8' });
    const backup = JSON.parse(backupOut);
    eq(backup.ok, true, 'data guard backup');
    assert(fs.existsSync(path.join(backup.backup, 'db.json')), 'backup db');
    const restoreDir = path.join(TMP, 'restored-data');
    execFileSync(process.execPath, ['tools/e42-data-guard.js', 'restore', backup.backup, restoreDir, '--yes'], { cwd: ROOT, encoding:'utf8' });
    const restoredDb = JSON.parse(fs.readFileSync(path.join(restoreDir, 'db.json'), 'utf8'));
    assert(restoredDb.items && restoredDb.items[alphaId], 'restored item');
    assert(restoredDb.shares && restoredDb.shares[shareSlug], 'restored share');
    assert(fs.existsSync(path.join(restoreDir, 'blobs', alphaId)), 'restored blob');
  });
  await test('前端接入点静态检查（高亮转义/留言区/全局队列控制）', async () => {
    const html = fs.readFileSync(path.join(ROOT, 'index.html'), 'utf8');
    for (const token of ['e47SnippetHTML', '<mark>', 'e12CommentForm', 'escS(c.text', 'allowcomments', 'queuePauseAll', 'data-e30-prune', '/downloads/prune']) assert(html.includes(token), 'missing frontend token ' + token);
  });
}

(async () => {
  let failed = 0;
  try{
    await main();
  }catch(e){
    console.error('suite fatal: ' + (e && e.stack ? e.stack : e));
    failed++;
    if (serverLog) console.error('--- server log tail ---\n' + serverLog.split('\n').slice(-30).join('\n'));
  }finally{
    await stopServer();
    try{ fs.rmSync(TMP, { recursive:true, force:true }); }catch(e){}
  }
  const passed = results.filter(r => r.ok).length;
  failed += results.filter(r => !r.ok).length;
  console.log(`\nE47 suite: ${passed}/${results.length} passed` + (failed ? `, ${failed} failed` : ''));
  if (failed) process.exit(1);
})();