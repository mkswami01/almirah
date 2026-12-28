// The pretend phones of the demo. Everything shown is text the server sent, never HTML.
const $ = id => document.getElementById(id), el = (tag, text = "", more = {}) => Object.assign(document.createElement(tag), { textContent: text }, more);
let S = null, here = "you", drawn = "";
const seen = {}, why = {};  // the last message seen of each phone; why the last one got no answer

async function call(path, body) {
  const r = await fetch(path, body ? { method: "POST", headers: { "X-Family-Vault": "1", "Content-Type": "application/json" }, body: JSON.stringify(body) } : {});
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof data.detail === "string" ? data.detail : "That didn't work.");
  return data;
}

function bubble(m) {
  const b = el("div", "", { className: m.mine ? "m mine" : "m" });
  if (m.data && m.mime.startsWith("image/")) b.append(el("img", "", { src: `data:${m.mime};base64,${m.data}`, alt: m.file, width: 880, height: 520 }));
  else if (m.file) b.append(el("div", "📄 " + m.file));
  m.text.split(/(\*[^*\n]+\*)/).forEach(x => x && b.append(/^\*.+\*$/.test(x) ? el("b", x.slice(1, -1)) : x));
  b.append(el("time", new Date(m.at * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })));
  return b;
}

function draw() {
  const now = S.chats[here], last = x => x.said.at(-1)?.n ?? 0;
  seen[here] = last(now);
  const key = JSON.stringify([here, why[here], S.joined, Object.values(S.chats).map(last), seen]);
  if (key === drawn) return;
  drawn = key;
  const focus = document.activeElement?.dataset?.chat;
  $("phones").replaceChildren(...Object.entries(S.chats).map(([id, x]) => {
    const b = el("button", "", { type: "button", onclick: () => { here = id; draw(); $("text").focus(); } }), n = x.said.filter(m => !m.mine && m.n > (seen[id] ?? 0)).length;
    b.dataset.chat = id;
    b.append(el("b", x.name), n ? el("i", n, { ariaLabel: `${n} new` }) : "", el("small", x.about));
    if (id === here) b.setAttribute("aria-current", "true");
    return b;
  }));
  if (focus) $("phones").querySelector(`[data-chat="${focus}"]`)?.focus();
  $("said").replaceChildren(...now.said.map(bubble));
  if (!now.said.length) $("said").append(el("p", `This is ${now.name}'s chat with Almirah.`.replace("Unknown number's", "an unknown number's") + " Choose a message below, or write your own."));
  if (why[here]) $("said").append(el("div", why[here], { className: "m why" }));
  $("try").replaceChildren(...now.try.map(t => el("button", t, { className: "b", type: "button", onclick: () => send(t) })));
  if (here === "group" && !S.joined) $("try").append(el("button", "Let a neighbour join the group", { className: "b", type: "button", onclick: async () => {
    await call("/demo/join", {}); why.group = "A neighbour joined, who isn't in the vault. Almirah went silent here and asked the admin: look at Arun's phone."; await refresh(); } }));
  $("text").placeholder = here === "group" ? "Message, tagging @Almirah" : "Message to Almirah";
  $("said").scrollTop = $("said").scrollHeight;
}

async function refresh() { try { S = await call("/demo/phones"); $("pass").textContent = S.passphrase; draw(); } catch { $("note").textContent = "The demo has stopped. Start it again and reload."; $("note").hidden = false; } }
async function send(text) {
  const to = here;
  try { why[to] = (await call("/demo/say", { chat: to, text })).why; } catch (e) { why[to] = e.message; }
  await refresh(); setTimeout(refresh, 250);
}
$("form").onsubmit = e => { e.preventDefault(); const t = $("text").value.trim(); if (t) { $("text").value = ""; send(t); } };
setInterval(() => document.hidden || refresh(), 1500);
refresh();
