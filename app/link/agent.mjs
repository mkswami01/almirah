// The agent's own WhatsApp number. It answers the owner, and the family numbers on the vault's list.
// Talks to wa_link.py with one JSON object per line.
import { createInterface } from 'node:readline';
import { join } from 'node:path';

const say = o => process.stdout.write(JSON.stringify(o) + '\n');
for (const k of ['log', 'info', 'warn', 'error', 'debug', 'trace', 'dir']) console[k] = () => {}; // the library can print keys

const { default: makeWASocket, DisconnectReason, isJidBroadcast, isJidGroup, isJidNewsletter, isLidUser, isPnUser, useSqliteAuthState } = await import('baileys');
const { default: pino } = await import('pino');
const { default: QRCode } = await import('qrcode');
const { ids, outsiders, readClaim, readCommand, samePerson } = await import('./commands.mjs');

const { state, saveCreds, close } = await useSqliteAuthState({ dbPath: join(process.argv[2], 'login.db') });
const STOP = [DisconnectReason.loggedOut, DisconnectReason.forbidden, DisconnectReason.multideviceMismatch, DisconnectReason.connectionReplaced];
const sent = new Map(), heard = new Set(), asked = new Map(), noticed = new Map();
let sock, people = { owner: [] }, groups = [], me = [], open = false, waiting = [], tries = 0, codes = 0, leaving = false, claim = '';

const safely = f => async (...a) => { try { await f(...a); } catch (e) { say({ ev: 'problem', what: e?.name ?? 'Error' }); } };
const finish = why => { say({ ev: 'state', state: why }); try { close(); } catch {} setTimeout(() => process.exit(0), 200); };
const to = who => people[who]?.find(isPnUser) ?? people[who]?.[0];
const keep = (box, k, v) => { box instanceof Map ? box.set(k, v) : box.add(k); if (box.size > 200) box.delete(box.keys().next().value); };

async function deliver(c) {
  const jid = c.jid ?? to(c.to ?? 'owner');
  if (!jid || c.cmd === 'send' && isJidGroup(jid) && !groups.includes(jid)) return;
  if (!open) { waiting = [...waiting, c].slice(-30); return; }
  if (c.cmd === 'delete') {
    await sock.sendMessage(jid, { delete: { remoteJid: jid, fromMe: true, id: c.id } });
    return say({ ev: 'deleted', id: c.id });
  }
  // Somebody may have joined since you approved this group. allowed: who may read along; not given for texts that say nothing.
  if (c.allowed && isJidGroup(jid)) {
    let there;
    try { there = (await sock.groupMetadata(jid)).participants; } catch (e) { return say({ ev: 'failed', to: c.to, group: jid }); }
    if (outsiders(there, [...me, ...Object.values(people).flat(), ...c.allowed]).length) { say({ ev: 'joined' }); return tellGroups(); }
  }
  // Files go out as documents: the library then writes only the encrypted copy to disk,
  // and phones don't add them to the photo gallery.
  const what = c.file ? { document: Buffer.from(c.file, 'base64'), mimetype: c.mime, fileName: c.name, caption: c.text } : { text: c.text };
  try {
    const m = await sock.sendMessage(jid, what, { messageId: c.id, ...(asked.has(c.re) ? { quoted: asked.get(c.re) } : {}) });
    keep(sent, c.id, m?.message);
    if (c.wipe) say({ ev: 'sent', id: c.id, jid: m?.key?.remoteJid ?? jid });
  } catch (e) {
    say({ ev: 'problem', what: e?.name ?? 'Error' });
    if (c.wipe) say({ ev: 'failed', to: c.to, group: c.jid ?? '' });
  }
}

// WhatsApp may hide the number behind an id of its own; look up which number it is.
async function named(m) {
  const k = m?.key;
  if (isLidUser(k?.remoteJid) && !k.remoteJidAlt) k.remoteJidAlt = await sock.signalRepository.lidMapping.getPNForLID(k.remoteJid) ?? undefined;
  if (isLidUser(k?.participant) && !k.participantAlt) k.participantAlt = await sock.signalRepository.lidMapping.getPNForLID(k.participant) ?? undefined;
  return m;
}

// The groups the agent is in, for the vault page. others: who in it isn't on the vault's list. ours: how many are.
async function tellGroups() {
  const all = Object.values(await sock.groupFetchAllParticipating()).filter(g => !g.isCommunity), list = Object.values(people).flat();
  say({ ev: 'groups', list: all.map(g => ({ id: g.id, name: g.subject ?? '', size: g.participants.length,
    ours: g.participants.length - outsiders(g.participants, list).length, others: outsiders(g.participants, [...me, ...list]) })) });
}

// Something happened in a group that isn't linked. It isn't read: this only looks up the list of groups again.
function unknownGroup(jid) {
  if (open && !(Date.now() - noticed.get(jid) < 30 * 60 * 1000)) { keep(noticed, jid, Date.now()); setTimeout(safely(tellGroups), 3000); }
  return true;
}

function connect() {
  sock = makeWASocket({
    auth: state,
    logger: pino({ level: 'silent' }),
    markOnlineOnConnect: false,
    syncFullHistory: false,
    shouldSyncHistoryMessage: () => false,
    generateHighQualityLinkPreview: false,
    shouldIgnoreJid: jid => !!(isJidBroadcast(jid) || isJidNewsletter(jid) || isJidGroup(jid) && !groups.includes(jid) && unknownGroup(jid)),
    getMessage: async key => sent.get(key.id),     // lets WhatsApp ask again if one got lost
  });
  sock.ev.on('creds.update', safely(saveCreds));
  sock.ev.on('connection.update', safely(async u => {
    if (u.qr) {
      if (++codes > 8) { leaving = true; sock.end(undefined); return finish('timeout'); }
      say({ ev: 'state', state: 'qr', qr: await QRCode.toDataURL(u.qr, { margin: 3, width: 320 }) });
    }
    if (u.connection === 'open') {
      me = ids(sock.user?.id, sock.user?.lid);
      if (samePerson(me, people.owner)) {          // never run on the owner's own number
        leaving = true;
        try { await sock.logout(); } finally { finish('same_number'); }
        return;
      }
      open = true; tries = 0;
      say({ ev: 'me', ids: me }); say({ ev: 'state', state: 'connected' });
      for (const w of waiting.splice(0)) await deliver(w);
      await tellGroups();
    }
    if (u.connection === 'close' && !leaving) {
      open = false;
      const code = u.lastDisconnect?.error?.output?.statusCode;
      if (STOP.includes(code)) { leaving = true; return finish(code === DisconnectReason.connectionReplaced ? 'replaced' : 'logged_out'); }
      if (code === DisconnectReason.restartRequired) return connect();
      say({ ev: 'state', state: 'reconnecting' });
      setTimeout(connect, Math.min(5000 * 2 ** tries++, 15 * 60 * 1000));
    }
  }));
  sock.ev.on('group-participants.update', safely(async () => { if (open) await tellGroups(); }));
  // Did it get there? 0: WhatsApp refused it; 3 or more: it's on their phone.
  sock.ev.on('messages.update', safely(async list => {
    for (const { key, update } of list) {
      if (!key?.fromMe || !sent.has(key.id) || typeof update?.status !== 'number') continue;
      if (update.status === 0) say({ ev: 'refused', id: key.id, why: String(update.messageStubParameters?.[0] ?? '').slice(0, 10) });
      if (update.status >= 3) say({ ev: 'arrived', id: key.id });
    }
  }));
  sock.ev.on('messages.upsert', safely(async ({ messages, type }) => {
    // "append" is a message that arrived while the connection was down: it counts too.
    for (const m of messages) {
      const mine = readClaim(await named(m), claim);
      if (mine) { say({ ev: 'claim', ...mine }); continue; }
      const c = readCommand(m, people, { me, groups }, why => say({ ev: 'skipped', why, type }));
      if (!c || heard.has(c.id)) continue;
      keep(heard, c.id);
      if (c.group) keep(asked, c.id, m);
      say({ ev: 'command', ...c });
      try { await sock.readMessages([m.key]); await sock.sendPresenceUpdate('composing', c.group ?? to(c.from)); } catch {}
    }
  }));
}

const input = createInterface({ input: process.stdin });
input.on('line', safely(async line => {
  const c = JSON.parse(line);
  if (c.cmd === 'people') {
    people = Object.fromEntries(Object.entries({ owner: [], ...c.people }).map(([k, v]) => [k, ids(...v)]));
    groups = c.groups ?? [];
    if (open) await tellGroups();  // who is a stranger may have changed
  }
  if (c.cmd === 'groups' && open) await tellGroups();
  if (c.cmd === 'claim') claim = c.code || '';
  if (c.cmd === 'send' || c.cmd === 'delete') await deliver(c);
  if (c.cmd === 'logout') { leaving = true; try { await sock.logout(); } finally { finish('logged_out'); } }
}));
input.on('close', () => { leaving = true; try { sock?.end(undefined); } catch {} finish('off'); });
process.on('uncaughtException', e => { say({ ev: 'problem', what: e?.name ?? 'Error' }); process.exit(1); });
connect();
