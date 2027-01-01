// The agent listens to the owner, and to the family for the vault. Everything else is dropped here.
// people: { owner: [ids], <person in the vault>: [ids] }
// In a group it listens only if the group was linked on the vault page, and only to messages that tag it or reply to it.
import { isJidGroup, jidNormalizedUser, normalizeMessageContent } from 'baileys';

export const ids = (...jids) => jids.filter(Boolean).map(jidNormalizedUser).filter(Boolean);
export const samePerson = (a, b) => a.some(x => b.includes(x));

// Those in a group who aren't known, each with all their ids. WhatsApp may give a number, an id of its own, or both.
export const outsiders = (participants, known) => participants.map(p => ids(p.id, p.phoneNumber, p.lid)).filter(p => !samePerson(p, known));

// While the page shows a code for a new owner: who sent it. mine: it came from the agent's own number.
export function readClaim(m, code, now = Date.now() / 1000) {
  const k = m?.key;
  if (!code || !k?.id || !m.message || isJidGroup(k.remoteJid) || !(Number(m.messageTimestamp) > now - 900)) return null;
  const c = normalizeMessageContent(m.message), text = c?.conversation || c?.extendedTextMessage?.text || '';
  return text.toUpperCase().includes(code) ? { ids: ids(k.remoteJid, k.remoteJidAlt), mine: !!k.fromMe } : null;
}

// skip(why) says why something was dropped, never what it said.
// here: { me: the agent's own ids, groups: the linked ones }
export function readCommand(m, people, here = {}, skip = () => {}, now = Date.now() / 1000) {
  const no = why => { skip(why); return null; };
  const k = m?.key;
  if (!k?.id || k.fromMe) return null;
  const group = isJidGroup(k.remoteJid) ? k.remoteJid : '', me = here.me ?? [];
  if (group && !here.groups?.includes(group)) return null;
  if (!m.message) return no('could not be decrypted yet');
  const c = normalizeMessageContent(m.message), about = c?.extendedTextMessage?.contextInfo;
  if (group && !samePerson(ids(...(about?.mentionedJid ?? []), about?.participant), me)) return null;
  const them = group ? ids(k.participant, k.participantAlt) : ids(k.remoteJid, k.remoteJidAlt), who = Object.keys(people).filter(p => samePerson(them, people[p]));
  if (!who.length) return no('not on the list');
  const from = who.includes('owner') ? 'owner' : who[0];
  if (Number(m.messageTimestamp) < now - 12 * 3600) return no('too old');
  if (!c || c.reactionMessage || c.protocolMessage) return no('not a text');
  let text = c.conversation || c.extendedTextMessage?.text || '';
  if (group) for (const i of me) text = text.replaceAll('@' + i.split('@')[0], ' ');  // the tag itself
  // Which message they swiped on, only for the owner's own chat: behind a front door it may be another assistant's, see wa_link.py.
  const quoted = from === 'owner' && !group && about?.stanzaId;
  return { from, id: k.id, text: text.trim().slice(0, 2000), ...(group ? { group } : {}), ...(quoted ? { quoted: String(quoted).slice(0, 100) } : {}) };
}
