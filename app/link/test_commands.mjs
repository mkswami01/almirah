// node test_commands.mjs: made-up messages, no connection to WhatsApp
import assert from 'node:assert/strict';
import { ids, outsiders, readClaim, readCommand, samePerson } from './commands.mjs';
const own = ['15550100001@s.whatsapp.net', '99001@lid'], now = Date.now() / 1000;
const me = { owner: own, mom: ['15550100007@s.whatsapp.net'] };
const m = (jid, message, o = {}) => ({ key: { remoteJid: jid, id: 'a', ...o }, messageTimestamp: o.at ?? now, message });
const T = { conversation: ' add eggs ' };
assert.deepEqual(readCommand(m(own[0], T), me), { from: 'owner', id: 'a', text: 'add eggs' });
assert.equal(readCommand(m('99001:4@lid', T), me).text, 'add eggs');
assert.equal(readCommand(m('777@lid', T, { remoteJidAlt: own[0] }), me).text, 'add eggs');
assert.equal(readCommand(m(own[0], { extendedTextMessage: { text: 'dad' } }), me).text, 'dad');
const Q = { extendedTextMessage: { text: 'remove', contextInfo: { stanzaId: 'X1' } } };
assert.deepEqual(readCommand(m(own[0], Q), me), { from: 'owner', id: 'a', text: 'remove', quoted: 'X1' }); assert.equal(readCommand(m(me.mom[0], Q), me).quoted, undefined);
assert.equal(readCommand(m(own[0], { audioMessage: {} }), me).text, '');
for (const bad of [m('15550100009@s.whatsapp.net', T), m('1203@g.us', T, { participant: own[0] }), m(own[0], T, { fromMe: true }),
  m(own[0], T, { at: now - 90000 }), m(own[0], { reactionMessage: { text: '👍' } }), m(own[0], undefined)]) assert.equal(readCommand(bad, me), null);
assert.equal(readCommand(m(own[0], T), { owner: [] }), null);           // owner not known yet: nobody
assert.ok(samePerson(ids('15550100001:12@s.whatsapp.net'), own)); assert.ok(!samePerson(ids('15550100002@s.whatsapp.net'), own));
assert.equal(readCommand(m('15550100007@s.whatsapp.net', T), me).from, 'mom'); assert.equal(readCommand(m('888@lid', T, { remoteJidAlt: me.mom[0] }), me).from, 'mom');
assert.equal(readCommand(m('888@lid', T), me), null); assert.equal(readCommand(m('1203@g.us', T, { participant: me.mom[0] }), me), null);
// groups: only linked ones, only when it's tagged or replied to, and only people on the list
const G = '1203@g.us', A = { me: ['15550100099@s.whatsapp.net', '4455@lid'], groups: [G] };
const g = (text, ctx, o = {}) => m(o.jid ?? G, { extendedTextMessage: { text, contextInfo: ctx } }, { participant: '888@lid', participantAlt: me.mom[0], ...o });
const tag = { mentionedJid: ['4455@lid'] };
assert.deepEqual(readCommand(g("@4455 dad's passport", tag), me, A), { from: 'mom', id: 'a', text: "dad's passport", group: G });
assert.equal(readCommand(g("dad's passport @15550100099", { mentionedJid: [A.me[0]] }), me, A).text, "dad's passport");
assert.equal(readCommand(g('yes', { participant: '4455:2@lid', stanzaId: 'X' }), me, A).text, 'yes');
assert.equal(readCommand(g('@4455 list', tag, { participant: '99001@lid', participantAlt: undefined }), me, A).from, 'owner');
for (const [x, here] of [[g("dad's passport"), A], [g('@777 hi', { mentionedJid: ['777@lid'] }), A], [g('yes', { participant: '777@lid' }), A], [g('@4455 list', tag, { jid: '1204@g.us' }), A],
  [g('@4455 list', tag), {}], [g('@4455 list', tag), { me: A.me, groups: [] }], [g('@4455 list', tag, { participantAlt: '15550100009@s.whatsapp.net' }), A],
  [g('@4455 list', tag, { fromMe: true }), A], [m(G, T, { participantAlt: me.mom[0] }), A]]) assert.equal(readCommand(x, me, here), null);
assert.equal(readCommand(m('15550100007@s.whatsapp.net', T), me, A).group, undefined);
// who may read along without being on the list, whichever of their ids WhatsApp gives
const P = [{ id: '4455@lid' }, { id: '888@lid', phoneNumber: me.mom[0] }, { id: '15550100055@s.whatsapp.net' }, { id: '777:3@lid', phoneNumber: '15550100066@s.whatsapp.net' }];
assert.deepEqual(outsiders(P, [...A.me, ...me.mom]), [['15550100055@s.whatsapp.net'], ['777@lid', '15550100066@s.whatsapp.net']]);
assert.deepEqual(outsiders(P, [...A.me, ...me.mom, '777@lid', '15550100055@s.whatsapp.net']), []);
// a new owner: only the code, only while there is one, never from a group
const C = { conversation: 'Connect me to Almirah: abcd-2345' }, K = 'ABCD-2345';
assert.deepEqual(readClaim(m('888@lid', C, { remoteJidAlt: '15550100009@s.whatsapp.net' }), K), { ids: ['888@lid', '15550100009@s.whatsapp.net'], mine: false });
assert.equal(readClaim(m('888@lid', C, { fromMe: true }), K).mine, true);
for (const [x, code] of [[m('888@lid', C), ''], [m('888@lid', T), K], [m('888@lid', C), 'WXYZ-2345'], [m('1203@g.us', C, { participant: own[0] }), K], [m('888@lid', C, { at: now - 1000 }), K], [m('888@lid', undefined), K]]) assert.equal(readClaim(x, code), null);
console.log('commands: all passed');
