#!/usr/bin/env node
'use strict';
/*
 * E49 云枢流转账本端到端验收：记录 / 筛选 / 分页 / 账户隔离 / 清空 / 持久化 / 隐私 / 上限。
 * 全程使用项目内 .tmp-e49-<pid> 隔离数据目录与随机本地端口，不触碰生产 data/ 与 data-public/。
 * 运行：node tests/e49-activity-suite.js
 */
const fs = require('fs');
const path = require('path');
const net = require('net');
const crypto = require('crypto');
const { spawn, execFileSync } = require('child_process');

const ROOT = path.resolve(__dirname, '..');
const TMP = path.join(ROOT, '.tmp-e49-' + process.pid);
const DATA_DIR = path.join(TMP, 'data');
const CONFIG_FILE = path.join(TMP, 'config.json');
const ADMIN_TOKEN = 'e49-test-token-' + crypto.randomBytes(8).toString('hex');
const SECRET_FILE_BODY = 'E49_SECRET_FILE_BODY_DO_NOT_LOG';
const SECRET_COMMENT_BODY = 'E49_SECRET_COMMENT_BODY_DO_NOT_LOG';
// E56：4 位纯数字提取码可能偶然出现在随机事件 ID（ac + 16 hex）中，导致泄漏断言偶发误报；改用高辨识度提取码，断言不变。
const SECRET_SHARE_CODE = 'E49-CODE-8642';
const ACTIVITY_MAX = 40;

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
  catch(e){ results.push({ name, ok:false, error:e }); console.error('✗ ' + name + '\n  ' + (e && e.stack ? e.stack.split('\n').slice(0,4).join('\n  ') : e)); }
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
    let started = false;
    child = spawn(process.execPath, ['server.js'], {
      cwd: ROOT,
      env: {
        ...process.env,
        PORT: String(PORT), HOST:'127.0.0.1', YUNSHU_CONFIG: CONFIG_FILE, YUNSHU_TOKEN: ADMIN_TOKEN,
        YUNSHU_ACCESS_MODE:'account', DATA_DIR, YUNSHU_SESSION_HOURS:'1',
      },
      stdio: ['ignore', 'pipe', 'pipe'],
    });
    child.stdout.on('data', d => { serverLog += d.toString(); });
    child.stderr.on('data', d => { serverLog += d.toString(); });
    child.once('exit', code => { if (!started) reject(new Error('server exited early: ' + code + '\n' + serverLog)); });
    const startedAt = Date.now();
    (async () => {
      while (Date.now() - startedAt < 15000){
        if (child.exitCode != null) return reject(new Error('server exited early: ' + child.exitCode + '\n' + serverLog));
        try{ const r = await fetch(BASE + '/health'); if (r.ok){ started = true; resolve(); return; } }catch(e){}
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
  if (opts.auth !== 'none'){
    if ((opts.auth === 'admin' || opts.auth === undefined)) headers.Authorization = 'Bearer ' + ADMIN_TOKEN;
  }
  const cookie = opts.cookie || '';
  if (cookie){
    headers.Cookie = cookie;
    if (['POST','PUT','PATCH','DELETE'].includes(method)) headers.Origin = BASE;
  }
  let payload = opts.body;
  if (opts.json !== undefined){
    if (!Object.keys(headers).some(k => k.toLowerCase() === 'content-type')) headers['Content-Type'] = 'application/json';
    payload = JSON.stringify(opts.json);
  }
  const res = await fetch(BASE + urlPath, { method, headers, body: payload, redirect:'manual' });
  const text = await res.text();
  let data = null;
  try{ if ((res.headers.get('content-type') || '').includes('json')) data = JSON.parse(text); }catch(e){}
  return { status: res.status, headers: res.headers, data, text };
}
async function createFolder(client, name, parent='root'){
  const id = 'd' + crypto.randomBytes(6).toString('hex');
  const r = await client('POST', '/files', { json:{ id, name, kind:'folder', size:0, parent } });
  eq(r.status, 201, 'create folder ' + name + ' ' + r.text);
  return id;
}
async function createRecord(client, name, opts = {}){
  const id = opts.id || ('f' + crypto.randomBytes(8).toString('hex'));
  const r = await client('POST', '/files', { json:{
    id, name, kind: opts.kind || 'code', size:0, parent: opts.parent || 'root', mime: opts.mime || 'text/plain',
  }});
  eq(r.status, opts.existing ? 200 : 201, 'create record ' + name + ' ' + r.text);
  return id;
}
async function uploadContent(client, id, buf, opts = {}){
  const mime = opts.mime || 'text/plain', parts = opts.parts || 1;
  const chunk = Math.ceil(buf.length / parts) || 1;
  const fp = opts.fingerprint || sha256(buf);
  const first = await client('POST', `/files/${encodeURIComponent(id)}/uploads`, { json:{ size:buf.length, parts, mime, fingerprint:fp } });
  assert([200,201].includes(first.status), 'create upload ' + first.status + ' ' + first.text);
  const uploadId = first.data.uploadId || id;
  for (let i = 0; i < parts; i++){
    const part = buf.subarray(i * chunk, i === parts - 1 ? buf.length : (i + 1) * chunk);
    const r = await client('PUT', `/uploads/${encodeURIComponent(uploadId)}/parts/${i}`, { body:part, headers:{ 'Content-Type':'application/octet-stream' } });
    eq(r.status, 204, 'put part ' + i);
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
async function activity(client, query=''){
  const r = await client('GET', '/activity' + (query ? '?' + query : ''));
  eq(r.status, 200, 'GET /activity ' + r.text);
  return r.data;
}
function findEvent(list, type, predicate){
  return list.find(e => e.type === type && (!predicate || predicate(e)));
}

async function main(){
  fs.mkdirSync(TMP, { recursive: true });
  PORT = await freePort();
  BASE = `http://127.0.0.1:${PORT}`;
  fs.writeFileSync(CONFIG_FILE, JSON.stringify({
    port:PORT, host:'127.0.0.1', accessMode:'account', dataDir:DATA_DIR, token:ADMIN_TOKEN,
    serveStatic:false, injectToken:false, quotaGB:1, maxFileGB:0.1, zipLimitGB:0.2, downloadCacheGB:0.5,
    versionMaxCount:2, trashRetentionDays:0, searchIndexMaxBytes:128 * 1024, activityMaxEntries:ACTIVITY_MAX,
  }, null, 2));
  await startServer();
  const admin = (m, p, o = {}) => api(m, p, { ...o, auth:o.auth !== undefined ? o.auth : 'admin' });

  let docsId, noteId, shareSlug, commentId, markerEventId;

  await test('健康检查声明 E49 activity 能力', async () => {
    const r = await api('GET', '/health', { auth:'none' });
    eq(r.status, 200);
    for (const k of ['activityLedger','activityFilters','activityClear']) eq(r.data.features[k], true, 'feature ' + k);
  });
  await test('未认证访问 /activity 返回 401；非法筛选参数返回 400', async () => {
    eq((await api('GET', '/activity', { auth:'none' })).status, 401);
    eq((await api('DELETE', '/activity', { auth:'none' })).status, 401);
    eq((await admin('GET', '/activity?category=nope')).status, 400);
    eq((await admin('GET', '/activity?itemId=..%2Fetc')).status, 400);
  });
  await test('文件流转：新建/上传/重命名/收藏/标签/移动/回收站/还原均入账', async () => {
    docsId = await createFolder(admin, 'E49 文档');
    noteId = await uploadFile(admin, 'E49-notes.txt', SECRET_FILE_BODY, { mime:'text/plain' });
    let a = await activity(admin, 'limit=100');
    eq(a.items[0].type, 'upload', 'latest is upload');
    eq(a.items[0].name, 'E49-notes.txt');
    eq(a.items[0].category, 'file');
    assert(findEvent(a.items, 'folder_create', e => e.itemId === docsId && e.name === 'E49 文档'), 'folder_create missing');
    assert(findEvent(a.items, 'file_create', e => e.itemId === noteId), 'file_create missing');
    eq((await admin('PATCH', `/files/${noteId}`, { json:{ name:'E49-renamed.txt' } })).status, 200);
    eq((await admin('PATCH', `/files/${noteId}`, { json:{ star:true } })).status, 200);
    eq((await admin('PATCH', `/files/${noteId}`, { json:{ tag:'重要' } })).status, 200);
    eq((await admin('PATCH', `/files/${noteId}`, { json:{ parent:docsId } })).status, 200);
    eq((await admin('PATCH', `/files/${noteId}`, { json:{ trashed:true } })).status, 200);
    eq((await admin('PATCH', `/files/${noteId}`, { json:{ trashed:false } })).status, 200);
    a = await activity(admin, 'limit=100&itemId=' + noteId);
    eq(a.items[0].type, 'restore', 'restore latest');
    assert(findEvent(a.items, 'trash', e => e.itemId === noteId), 'trash missing');
    assert(findEvent(a.items, 'move', e => e.detail && e.detail.from === '我的文件' && e.detail.to === 'E49 文档'), 'move detail missing');
    assert(findEvent(a.items, 'rename', e => e.detail && e.detail.from === 'E49-notes.txt' && e.detail.to === 'E49-renamed.txt'), 'rename detail missing');
    assert(findEvent(a.items, 'star', e => e.itemId === noteId), 'star missing');
    assert(findEvent(a.items, 'tag', e => e.detail && e.detail.tag === '重要'), 'tag missing');
    eq(a.total, a.items.length, 'itemId filter total');
    assert(a.items.every(e => e.itemId === noteId), 'itemId filter must only return that item');
  });
  await test('筛选、搜索、分页与统计', async () => {
    const trash = await activity(admin, 'category=trash&limit=100');
    assert(trash.items.length >= 2, 'trash category should include trash + restore');
    assert(trash.items.every(e => e.category === 'trash'), 'trash category leak');
    assert(trash.stats.byCategory.trash >= 2, 'stats byCategory trash');
    const shareNone = await activity(admin, 'category=share');
    eq(shareNone.total, 0, 'no share activity yet');
    const q = await activity(admin, 'q=' + encodeURIComponent('renamed'));
    assert(q.total >= 1, 'q search should match rename details');
    assert(q.items.every(e => JSON.stringify(e).toLowerCase().includes('renamed')), 'q result mismatch');
    const p1 = await activity(admin, 'limit=3&offset=0');
    const p2 = await activity(admin, 'limit=3&offset=3');
    eq(p1.items.length, 3, 'page1 length');
    eq(p2.items.length, 3, 'page2 length');
    eq(p1.hasMore, true);
    eq(p2.offset, 3);
    assert(p1.items[0].id !== p2.items[0].id, 'pages must not repeat');
    const all = await activity(admin, 'limit=100');
    let sorted = true;
    for (let i = 1; i < all.items.length; i++){
      if (Date.parse(all.items[i-1].at) < Date.parse(all.items[i].at)) sorted = false;
    }
    assert(sorted, 'items should be newest first');
    const clamped = await activity(admin, 'limit=999&offset=-5');
    eq(clamped.limit, 100, 'limit clamped');
    eq(clamped.offset, 0, 'offset clamped');
    const s = all.stats;
    eq(s.total, all.total, 'stats total');
    assert(s.today === all.total && s.week === all.total, 'today/week should include all fresh events');
    eq(s.byCategory.file + s.byCategory.trash + s.byCategory.share + s.byCategory.version, s.total, 'byCategory sums to total');
    assert(all.maxEntries === ACTIVITY_MAX, 'maxEntries exposed');
  });
  await test('分享/留言流转：创建、更新、访客留言、删留言、撤销分享；不落提取码与留言正文', async () => {
    const created = await admin('POST', '/shares', { json:{ ids:[noteId], perm:'view', expiryDays:7, name:'E49 分享', allowComments:true, code:SECRET_SHARE_CODE } });
    eq(created.status, 201, created.text);
    shareSlug = created.data.slug;
    let a = await activity(admin, 'category=share&limit=100');
    const sc = findEvent(a.items, 'share_create', e => e.name === 'E49 分享');
    assert(sc, 'share_create missing');
    eq(sc.detail.perm, 'view');
    eq(sc.detail.allowComments, true);
    assert(!('code' in sc.detail), 'share code must not be stored');
    const upd = await admin('POST', '/shares', { json:{ slug:shareSlug, ids:[noteId], perm:'download', expiryDays:14, name:'E49 分享·更新', allowComments:true } });
    eq(upd.status, 201, upd.text);
    a = await activity(admin, 'category=share&limit=100');
    assert(findEvent(a.items, 'share_update', e => e.name === 'E49 分享·更新'), 'share_update missing');
    const pub = await api('GET', `/s/${shareSlug}?code=${SECRET_SHARE_CODE}`, { auth:'none' });
    eq(pub.status, 200, pub.text);
    const posted = await api('POST', `/s/${shareSlug}/comments?code=${SECRET_SHARE_CODE}`, { auth:'none', json:{ name:'访客甲', text:SECRET_COMMENT_BODY } });
    eq(posted.status, 201, posted.text);
    commentId = posted.data.comment.id;
    a = await activity(admin, 'category=share&limit=100');
    const cm = findEvent(a.items, 'comment', e => e.actor === '访客甲');
    assert(cm, 'comment activity missing');
    eq(cm.detail.commentId, commentId);
    eq(cm.detail.chars, SECRET_COMMENT_BODY.length);
    const delc = await admin('DELETE', `/shares/${shareSlug}/comments/${commentId}`);
    eq(delc.status, 200, delc.text);
    const delsh = await admin('DELETE', `/shares/${shareSlug}`);
    eq(delsh.status, 204);
    a = await activity(admin, 'category=share&limit=100');
    assert(findEvent(a.items, 'comment_delete', e => e.detail && e.detail.commentId === commentId), 'comment_delete missing');
    assert(findEvent(a.items, 'share_revoke', e => e.itemId === noteId), 'share_revoke missing');
    const rawDb = fs.readFileSync(path.join(DATA_DIR, 'db.json'), 'utf8');
    assert(!rawDb.includes(SECRET_COMMENT_BODY), 'comment body leaked into db.json');
    assert(!rawDb.includes(SECRET_FILE_BODY), 'file body leaked into db.json');
    assert(!rawDb.includes(ADMIN_TOKEN), 'admin token leaked into db.json');
    const actRaw = JSON.stringify(JSON.parse(rawDb).activity || {});
    assert(!actRaw.includes(SECRET_SHARE_CODE), 'share code leaked into activity');
    assert(!actRaw.includes(SECRET_COMMENT_BODY), 'comment body leaked into activity');
    assert(!actRaw.includes(SECRET_FILE_BODY), 'file body leaked into activity');
  });
  await test('版本流转：覆盖上传生成历史版本，还原入账并归入 version 分类', async () => {
    await uploadContent(admin, noteId, Buffer.from('E49 version two body', 'utf8'), { mime:'text/plain' });
    const vv = await admin('GET', `/files/${noteId}/versions`);
    eq(vv.status, 200, vv.text);
    assert(vv.data.versions.length >= 1, 'expected historical version after overwrite');
    const vid = vv.data.versions[0].id;
    const rr = await admin('POST', `/files/${noteId}/versions/${vid}/restore`, { json:{} });
    eq(rr.status, 200, rr.text);
    const a = await activity(admin, 'category=version&limit=100');
    assert(a.items.length >= 1, 'version activity missing');
    eq(a.items[0].type, 'version_restore');
    eq(a.items[0].detail.versionId, vid);
    assert(a.items.every(e => e.category === 'version'), 'version category');
  });
  await test('永久删除入账且保留条目名称', async () => {
    const tmpId = await uploadFile(admin, 'E49-delete-me.txt', 'temporary delete payload', { mime:'text/plain' });
    eq((await admin('DELETE', `/files/${tmpId}`)).status, 204);
    const a = await activity(admin, 'itemId=' + tmpId + '&limit=100');
    eq(a.items[0].type, 'delete');
    eq(a.items[0].name, 'E49-delete-me.txt');
    eq(a.items[0].category, 'trash');
  });
  await test('多账户隔离：成员只能看到/清空自己的流转账', async () => {
    const email = 'member49@example.com', password = 'MemberPass#49x';
    const created = await admin('POST', '/admin/users', { json:{ email, password, role:'editor', quotaGB:1 } });
    eq(created.status, 201, created.text);
    const login = await api('POST', '/auth/login', { auth:'none', json:{ email, password } });
    eq(login.status, 200, login.text);
    const cookies = login.headers.getSetCookie ? login.headers.getSetCookie() : [login.headers.get('set-cookie') || ''];
    const cookie = String(cookies.find(x => x.startsWith('yunshu_sid=')) || cookies[0] || '').split(';')[0];
    assert(cookie.startsWith('yunshu_sid='), 'session cookie missing');
    const member = (m, p, o = {}) => api(m, p, { ...o, auth:'none', cookie });
    const before = await activity(member);
    eq(before.total, 0, 'new member should have empty activity');
    const mid = await createFolder(member, 'E49 成员文件夹');
    await uploadFile(member, 'E49-member.txt', 'member file', { mime:'text/plain' });
    const ma = await activity(member, 'limit=100');
    assert(ma.total >= 3, 'member own activity');
    assert(ma.items.every(e => e.name !== 'E49 分享·更新' && e.name !== 'E49-renamed.txt'), 'member must not see admin activity');
    eq(ma.items[0].name, 'E49-member.txt');
    const adminView = await activity(admin, 'limit=100');
    assert(!adminView.items.some(e => e.name === 'E49 成员文件夹' || e.name === 'E49-member.txt'), 'admin must not see member activity');
    const crossItem = await activity(member, 'itemId=' + noteId);
    eq(crossItem.total, 0, 'cross-owner itemId must return nothing');
    const clear = await member('DELETE', '/activity');
    eq(clear.status, 200, clear.text);
    assert(clear.data.cleared >= 1, 'member clear count');
    eq((await activity(member)).total, 0, 'member activity cleared');
    assert((await activity(admin)).total > 0, 'member clear must not affect admin');
    const midFolder = await createFolder(member, 'E49 清空后再记');
    assert(midFolder && (await activity(member)).total === 1, 'activity works after clear');
    void mid;
  });
  await test('重启后流转账持久化，清空结果也持久化', async () => {
    markerEventId = (await activity(admin)).items[0].id;
    const beforeTotal = (await activity(admin)).total;
    await stopServer();
    await startServer();
    const after = await activity(admin, 'limit=100');
    eq(after.total, beforeTotal, 'total persisted after restart');
    assert(after.items.some(e => e.id === markerEventId), 'latest event persisted');
  });
  await test('保留上限：只保留最新 maxEntries 条', async () => {
    for (let i = 0; i < ACTIVITY_MAX + 6; i++){
      const r = await admin('PATCH', `/files/${noteId}`, { json:{ star: i % 2 === 0 } });
      eq(r.status, 200);
    }
    const a = await activity(admin, 'limit=100');
    eq(a.total, ACTIVITY_MAX, 'activity total capped');
    eq(a.items.length, ACTIVITY_MAX, 'items capped');
    assert(a.items[0].type === 'star' || a.items[0].type === 'unstar', 'latest event kept');
    assert(!a.items.some(e => e.id === markerEventId), 'old marker should be trimmed');
  });
  await test('数据守护 verify 通过（db.activity 结构不破坏空间不变量）', async () => {
    const out = execFileSync(process.execPath, ['tools/e42-data-guard.js', 'verify', DATA_DIR], { cwd: ROOT, encoding:'utf8' });
    const verified = JSON.parse(out);
    eq(verified.ok, true, 'verify ok: ' + out);
  });
  await test('前端接入点静态检查（E49 面板/入口/转义/API/reduced-motion）', async () => {
    const html = fs.readFileSync(path.join(ROOT, 'index.html'), 'utf8');
    for (const token of ['e49-activity-style', 'e49-ledger', 'data-e49-activity', 'activityNavBtn', 'activityTopBtn', '/activity', 'e49EntryHTML', 'prefers-reduced-motion']) {
      assert(html.includes(token), 'missing frontend token ' + token);
    }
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
  console.log(`\nE49 suite: ${passed}/${results.length} passed` + (failed ? `, ${failed} failed` : ''));
  if (failed) process.exit(1);
})();