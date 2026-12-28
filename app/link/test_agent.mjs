// node test_agent.mjs: agent.mjs with a made-up WhatsApp. Before each group answer it looks who is there.
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
const dir = mkdtempSync(join(tmpdir(), 'almirah-')), G = '1@g.us', mom = '15550100007@s.whatsapp.net';
writeFileSync(join(dir, 'fake.mjs'), `
import { EventEmitter } from 'node:events'; import { existsSync } from 'node:fs';
export * from ${JSON.stringify(import.meta.resolve('baileys'))};
export const useSqliteAuthState = async () => ({ state: {}, saveCreds() {}, close() {} });
const who = () => { if (existsSync(${JSON.stringify(join(dir, 'broken'))})) throw new Error('x');
  return [{ id: '99@s.whatsapp.net' }, { id: '7@lid', phoneNumber: '${mom}' }, { id: '5@lid' }, ...(existsSync(${JSON.stringify(join(dir, 'joined'))}) ? [{ id: '6@lid' }] : [])]; };
export default () => { const ev = new EventEmitter();
  setTimeout(() => ev.emit('connection.update', { connection: 'open' }), 100);
  return { ev, user: { id: '99@s.whatsapp.net' }, groupFetchAllParticipating: async () => ({ a: { id: '${G}', subject: 'Home', participants: who() } }),
    groupMetadata: async () => ({ participants: who() }), sendMessage: async (jid, what, o) => { process.stdout.write(JSON.stringify({ ev: 'SENT', jid, text: what.text }) + '\\n'); return { key: { remoteJid: jid }, message: {} }; } }; };`);
writeFileSync(join(dir, 'hook.mjs'), `import { registerHooks } from 'node:module';
registerHooks({ resolve: (s, c, next) => s === 'baileys' && c.parentURL?.endsWith('/agent.mjs') ? { url: ${JSON.stringify(pathToFileURL(join(dir, 'fake.mjs')).href)}, shortCircuit: true } : next(s, c) });`);
const p = spawn(process.execPath, ['--no-warnings', '--import', pathToFileURL(join(dir, 'hook.mjs')).href, new URL('agent.mjs', import.meta.url).pathname, dir]);
const got = []; let rest = '';
p.stdout.on('data', d => { const lines = (rest + d).split('\n'); rest = lines.pop(); got.push(...lines.map(l => JSON.parse(l))); });
const tell = o => p.stdin.write(JSON.stringify(o) + '\n'), wait = () => new Promise(r => setTimeout(r, 300));
const send = async (text, more) => { got.length = 0; tell({ cmd: 'send', id: 'a', text, to: 'mom', jid: G, ...more }); await wait(); return got.map(e => e.ev); };
try {
  tell({ cmd: 'people', people: { owner: ['15550100001@s.whatsapp.net'], mom: [mom] }, groups: [G] });
  for (let i = 0; i < 100 && !got.some(e => e.ev === 'groups'); i++) await wait();
  const g = got.find(e => e.ev === 'groups').list[0];
  assert.deepEqual([g.size, g.ours, g.others], [3, 1, [['5@lid']]]);
  assert.deepEqual(await send('x', { allowed: ['5@lid'] }), ['SENT']);
  assert.deepEqual(await send('x', { allowed: [] }), ['joined', 'groups']);
  writeFileSync(join(dir, 'joined'), '');
  assert.deepEqual(await send('x', { allowed: ['5@lid'] }), ['joined', 'groups']);
  assert.deepEqual(await send('The vault is locked'), ['SENT']);
  assert.deepEqual(await send('x', { allowed: [], jid: undefined }), ['SENT']);     // a private chat
  assert.deepEqual(await send('x', { allowed: [], jid: '2@g.us' }), []);            // not linked
  writeFileSync(join(dir, 'broken'), '');
  assert.deepEqual(await send('x', { allowed: ['5@lid', '6@lid'] }), ['failed']);   // can't look: don't send
} finally { p.kill(); }
console.log('agent: all passed');
