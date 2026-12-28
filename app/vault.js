"use strict";
const $ = id => document.getElementById(id);
const el = (tag, text, props) => Object.assign(document.createElement(tag), { textContent: text ?? "" }, props);
const split = s => s.split(",").map(x => x.trim()).filter(Boolean);
let S = {}, quiet = 0;

// A short note at the bottom. What went wrong in the open panel is said there instead.
function say(text, bad) {
  clearTimeout(quiet);
  $("panelsay").textContent = "";
  if ($("say").matches(":popover-open")) $("say").hidePopover();
  if (!text) return;
  if (bad && $("panel").open) { $("panelsay").textContent = text; $("panelsay").scrollIntoView({ block: "nearest" }); return; }
  $("say").textContent = text; $("say").className = bad ? "bad" : "";
  $("say").showPopover();
  quiet = setTimeout(() => say(""), bad ? 12000 : 4000);
}
function ask(text, yes, bad) {
  $("asktext").textContent = text; $("askyes").textContent = yes; $("askyes").className = bad ? "main danger" : "main";
  return new Promise(done => {
    $("askyes").onclick = () => { $("ask").returnValue = "yes"; $("ask").close("yes"); };
    $("askno").onclick = () => $("ask").close("no");
    $("ask").onclose = () => done($("ask").returnValue === "yes");
    $("ask").returnValue = ""; $("ask").showModal(); $("askno").focus();
  });
}

// The panel on the right: one document, or a form.
let typed = false, shown = "";  // something was filled in; the document in it, as it was drawn
function openPanel(title, sub, ...what) {
  $("paneltitle").textContent = title; $("panelsub").textContent = sub; $("panelsay").textContent = ""; $("panelbody").replaceChildren(...what);
  typed = false; shown = "";
  if (!$("panel").open) $("panel").showModal();
  $("panel").scrollTop = 0;
}
function closePanel() { typed = false; shown = ""; if ($("panel").open) $("panel").close(); $("panelbody").replaceChildren(); }
const leavePanel = async () => { if (!typed || await ask("Close without saving what you entered?", "Close")) closePanel(); };
$("panel").oninput = () => { typed = true; };
$("panel").oncancel = e => { if (e.target === $("panel")) { e.preventDefault(); leavePanel(); } };
$("panel").onpointerdown = e => { if (e.target === $("panel")) leavePanel(); };
$("close").onclick = leavePanel;

async function call(path, body, headers = {}) {
  const file = body instanceof Blob;
  const r = await fetch("/api/vault" + path, body === undefined ? {} : {
    method: "POST", body: file ? body : JSON.stringify(body),
    headers: { "X-Family-Vault": "1", ...(file ? { "Content-Type": "application/octet-stream" } : { "Content-Type": "application/json" }), ...headers } });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    if (r.status === 401 || r.status === 423) refresh();
    throw new Error(typeof data.detail === "string" ? data.detail : "That didn't work. Check what you entered.");
  }
  return data;
}
const attempt = f => async e => {
  e?.preventDefault();
  const b = e?.submitter ?? (e?.currentTarget?.tagName === "BUTTON" ? e.currentTarget : null);
  if (b) b.disabled = true;
  try { await f(e); } catch (err) { say(err instanceof TypeError ? "Can't reach the vault's computer." : err.message, true); }
  finally { if (b) b.disabled = false; }
};
const same = (a, b) => { if ($(a).value !== $(b).value) throw new Error("The two passphrases aren't the same."); return $(a).value; };
const empty = (...ids) => ids.forEach(i => { $(i).value = ""; });

async function refresh() {
  S = await call("");
  $("setup").hidden = S.signed_in || !S.new;
  $("none").hidden = !S.signed_in || S.exists;
  $("door").hidden = S.here || (S.signed_in ? !S.exists : S.new);
  $("inside").hidden = !S.here;
  $("byphone").hidden = !S.phone || S.signed_in && !S.open;
  $("openword").textContent = S.phone && S.open ? "Or use the passphrase" : S.open ? "Enter your passphrase" : "The vault is locked";
  $("openwhy").textContent = S.open ? "" : "It locks when this computer restarts. Only your passphrase opens it. Until then, nobody can get documents.";
  if ($("door").hidden || $("byphone").hidden) stopKnocking(); else if (!knocking) knock().catch(e => say(e.message, true));
  if (!S.here) {
    for (const i of ["groups", "families", "people", "docs", "log", "attention", "status", "list", "whose"]) $(i).replaceChildren();
    closePanel(); if ($("ask").open) $("ask").close();
    $("find").value = ""; messages = []; aiShown = false; document.body.className = "gate"; document.title = "Almirah";
    return;
  }
  if (!aiShown) showAi();
  showAgent();
  $("grouping").hidden = settingUp() || !S.groups.length && S.agent !== "connected";
  $("look").hidden = S.agent !== "connected";
  $("groups").replaceChildren(...S.groups.map(groupRow));
  $("grouptable").hidden = !S.groups.length; $("nogroups").hidden = !!S.groups.length;
  $("families").replaceChildren(...Object.entries(S.families).map(familyRow));
  $("people").replaceChildren(...S.people.map(personRow));
  $("peopletable").hidden = !S.people.length; $("nopeople").hidden = !!S.people.length;
  $("addperson").textContent = S.people.length ? "Add a person" : "Add yourself";
  const whose = $("whose").value;
  $("whose").replaceChildren(el("option", "Everyone", { value: "" }), ...S.people.map(p => el("option", p.name, { value: p.id, selected: p.id === whose })));
  showDocs();
  $("backed").textContent = backedUp();
  const d = shown && S.docs.find(d => d.id === JSON.parse(shown).id);  // the open document, if it has changed meanwhile
  if (shown && !typed && JSON.stringify(d) !== shown) d ? openDoc(d.id) : closePanel();
}
const date = (at, style = "medium") => new Date(at * 1000).toLocaleDateString([], { dateStyle: style });
const backedUp = () => S.backup ? `Last backup: ${date(S.backup)}.` : "No backup yet.";

// Signing in with your phone: the page waits until the agent has your message.
let knocking = null, knocks = 0;
function stopKnocking() { clearInterval(knocking); knocking = null; $("phoneqr").removeAttribute("src"); }
async function knock() {
  stopKnocking(); knocking = -1;
  let x; try { x = await call("/phone", {}); } catch (e) { knocking = null; throw e; }
  $("phoneqr").src = x.qr; $("phonelink").href = x.link; $("phoneqr").hidden = $("phonelink").hidden = false; $("again").hidden = true;
  let asking = false;
  knocking = setInterval(async () => {
    if (asking) return;
    asking = true;
    try {
      const { state } = await call("/phone/check", { ticket: x.ticket });
      if (state === "yes") { stopKnocking(); knocks = 0; say(""); await refresh(); }
      else if (state === "gone") {
        if (++knocks < 5) await knock();
        else { clearInterval(knocking); $("phoneqr").hidden = $("phonelink").hidden = true; $("again").hidden = false; }
      }
    } catch {} finally { asking = false; }
  }, 2000);
}

// The parts of the page. While Almirah is being set up there is only one.
let part = location.hash.slice(1), skipped = false;
const PARTS = { overview: "Overview", documents: "Documents", people: "People", whatsapp: "WhatsApp", activity: "Activity", settings: "Settings" }, settingUp = () => !S.whatsapp.me && !skipped;
function show(to) {
  part = PARTS[to] ? to : "overview";
  const now = settingUp() ? "whatsapp" : part;
  document.body.className = settingUp() ? "gate" : "app"; document.title = settingUp() ? "Almirah" : `${PARTS[now]} · Almirah`;
  for (const x of document.querySelectorAll("[data-tab]")) x.hidden = x.dataset.tab !== now;
  for (const x of document.querySelectorAll("[data-to]")) x.dataset.to === now ? x.setAttribute("aria-current", "page") : x.removeAttribute("aria-current");
}
const go = to => { location.hash = to; };
addEventListener("hashchange", () => { if (!S.here) return; closePanel(); say(""); show(location.hash.slice(1)); scrollTo(0, 0); if (part === "activity") attempt(loadActivity)(); });

// Overview
const DAY = 864e5, daysLeft = d => Math.round((new Date(d.expiry + "T12:00") - new Date(new Date().toLocaleDateString("en-CA") + "T12:00")) / DAY);
const many = (n, one, more = one + "s") => `${n} ${n === 1 ? one : more}`;
const away = n => n < 60 ? many(n, "day") : `${Math.round(n / 30.4)} months`;
const waiting = d => d.files.some(x => !d.read.includes(x.id)), toCheck = d => !waiting(d) && !!d.found, SOON = 90;
/** What to say about a document: [text, how it looks], or nothing. */
function status(d) {
  if (toCheck(d)) return d.found.error ? ["Couldn't read it", "warn"] : ["Check details", "warn"];
  if (waiting(d)) return [S.reading === d.id ? "Reading it" : "Waiting to be read", ""];
  if (!d.expiry) return null;
  const n = daysLeft(d);
  return n < 0 ? ["Expired", "bad"] : n === 0 ? ["Expires today", "bad"] : n <= SOON ? [`${away(n)} left`, "warn"] : null;
}
const pill = x => x ? el("span", x[0], { className: "pill " + x[1] }) : "";
const agentSays = () => ({ connected: S.whatsapp.met ? "Connected" : "Waiting for your first message", reconnecting: "Reconnecting", starting: "Connecting", qr: "Waiting to be connected" })[S.agent] ?? "Not connected";
let whole = false;  // the whole list of what was sent
function showOverview() {
  const by = name(S.people), items = [];
  const item = (title, more, look, text, act) => {
    const li = el("li", "", { className: "do" }), d = el("div");
    d.append(el("b", title), el("small", more)); li.append(d, pill(look), button(text, act)); items.push(li);
  };
  if (!S.people.length) item("Add yourself", "Then you can add documents and the rest of the family.", null, "Add", () => start());
  if (!["connected", "reconnecting", "starting"].includes(S.agent)) item("The WhatsApp agent isn't connected", "Nobody can ask for documents.", null, "Connect", () => go("whatsapp"));
  for (const d of S.docs.filter(toCheck)) item(`${by[d.person]}: ${d.title}`, d.found.error ? "Fill in the details yourself, or have it read again." : "I read the number and date. Are they right?", status(d), "Check", () => openDoc(d.id));
  for (const d of S.docs.filter(d => d.expiry && daysLeft(d) <= SOON).sort((a, b) => a.expiry.localeCompare(b.expiry))) {
    const n = daysLeft(d);
    item(`${by[d.person]}: ${d.title}`, `${n < 0 ? "Expired" : "Expires"} ${longDate(d.expiry)}`, toCheck(d) ? null : status(d), "Open", () => openDoc(d.id));
  }
  if (S.docs.length && (!S.backup || Date.now() / 1000 - S.backup > 90 * 86400)) item(S.backup ? "Your backup is old" : "There is no backup yet", S.backup ? backedUp() : "If this computer breaks, the documents are lost.", null, "Back up", () => go("settings"));
  $("attention").replaceChildren(...items); $("todo").hidden = !items.length;
  $("headline").textContent = items.length ? `${many(items.length, "thing needs", "things need")} your attention` : "Everything is in order";
  $("count").textContent = `${many(S.docs.length, "document")} for ${many(S.people.length, "person", "people")}`;
  const log = whole ? S.log : S.log.slice(0, 6);
  $("log").replaceChildren(...(log.length ? log : [null]).map(x => {
    const li = el("li"), d = el("div");
    if (x) { d.append(el("b", x.what), el("small", `To ${x.who}`)); li.append(d, el("small", new Date(x.at * 1000).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }), { className: "when" })); }
    else li.append(el("span", "Nothing yet. Documents the agent sends are listed here.", { className: "quiet" }));
    return li;
  }));
  $("alllog").hidden = whole || S.log.length <= 6;
  const s = S.settings, n = S.groups.filter(g => g.family).length, reading = S.docs.filter(waiting).length;
  $("status").replaceChildren(...facts({ Vault: "Open", "WhatsApp agent": agentSays(), Number: S.whatsapp.number && `+${S.whatsapp.number}`, Groups: n ? `Answers in ${n}` : "None", "Messages go to": s.mode === "local" ? "The local model only" : s.service === "openai" ? "A cloud AI, then the local model" : "Claude, then the local model",
    Reading: reading && many(reading, "document") + " to go", Backup: S.backup ? date(S.backup) : "None yet" }));
}
function facts(of) {
  return Object.entries(of).filter(([, v]) => v).map(([k, v]) => { const d = el("div"), dd = el("dd"); dd.append(v); d.append(el("dt", k), dd); return d; });
}
$("alllog").onclick = () => { whole = true; showOverview(); };

let claimed = 0, changing = false;  // when the code on the page ends, and if it is for another admin
async function showCode(x, lasts) { $("claimqr").src = x.qr; $("claimlink").href = x.link; claimed = Date.now() + lasts * 1000; }
function showAgent() {
  const a = S.agent, w = S.whatsapp, on = a === "connected" || a === "reconnecting", first = settingUp();
  if (changing && w.met && w.me !== changing) { changing = false; claimed = 0; say("Done. That number is the admin's now."); }
  const problem = { agent: "That message came from the agent's own number. Send it from your own WhatsApp number. If the agent is on your own number, disconnect it and start again.",
    family: "That number belongs to someone in the vault. Remove it from them first.", unknown: "WhatsApp hid that number from me. Send the message once more." }[w.problem];
  const claiming = a === "connected" && (!w.me || changing), hello = a === "connected" && w.me && !w.met && !changing;
  $("agent").textContent = {
    off: "The agent needs a WhatsApp number of its own, not yours. Your family will ask it for documents. The connection is unofficial and WhatsApp doesn't allow it, so that number could be banned.",
    missing: "The WhatsApp connection isn't installed on this computer.",
    starting: "Connecting to WhatsApp.",
    qr: "On the phone with the agent's number, open WhatsApp, then Settings, Linked devices, Link a device, and scan this code.",
    timeout: "The code wasn't scanned in time. Try again.",
    same_number: "That was your own number, so the agent logged out again. Use the agent's number, then try again.",
    logged_out: "WhatsApp logged the agent out. Connect it again to continue.",
    replaced: "Another program took over the agent's connection. Connect it again to continue.",
    reconnecting: "The agent's connection dropped. Trying again.",
  }[a] ?? (claiming ? "Scan this with the camera of the phone you use yourself. WhatsApp opens with a message to the agent. Send it, and that number becomes the admin, who sees everything."
    : hello ? "Connected. The agent stays quiet until you write first. Scan this with your own phone and send the message."
    : `Connected as +${w.number}. You are the admin, with +${w.me}.`);
  if (claiming && problem) $("agent").textContent = problem + " Then scan this code again.";
  $("agent").className = claiming && problem ? "bad" : "";
  $("step").hidden = !first; $("step").textContent = a === "connected" ? "Step 4 of 4" : "Step 3 of 4";
  $("watop").hidden = first;
  $("whatword").textContent = !first ? "The agent's number" : a === "connected" ? "Connect your own phone" : "Connect the agent's number";
  $("later").hidden = !first;
  $("qr").hidden = !w.qr; if (w.qr) $("qr").src = w.qr; else $("qr").removeAttribute("src");
  $("connect").hidden = on || ["qr", "starting", "missing"].includes(a);
  $("linked").hidden = !on || first && w.problem !== "agent"; $("other").hidden = first || a !== "connected";
  $("claim").hidden = !(claiming || hello);
  if ($("claim").hidden) claimed = 0;
  else if (Date.now() > claimed && !changing) {
    claimed = Date.now() + 5000;
    (hello ? call("/hello").then(x => showCode(x, 86400)) : call("/claim", { passphrase: "" }).then(x => showCode(x, x.lasts - 20))).catch(e => say(e.message, true));
  } else if (changing && Date.now() > claimed) { changing = false; claimed = 0; $("claim").hidden = true; }
  $("live").textContent = `Agent: ${agentSays().toLowerCase()}`; $("live").className = a === "connected" && w.met ? "dot on" : "dot";
  showOverview(); show(part);
}

// Settings
let aiShown = false;
const USUAL = { claude: ["https://api.anthropic.com", "claude-sonnet-5-6"], openai: ["https://api.openai.com/v1", ""] };
const mode = () => document.querySelector("[name=mode]:checked").value;
function fitAi() {
  const s = S.settings, kind = $("service").value;
  $("hybrid").hidden = mode() !== "hybrid"; $("cloud").hidden = kind === "code"; $("plan").hidden = kind !== "code";
  $("tokenhint").textContent = s.has_token && s.service === kind ? "Saved. Leave this empty to keep it." : "Stored encrypted in the vault, and never shown again.";
}
function showAi() {
  const s = S.settings, kind = s.service;
  document.querySelector(`[name=mode][value=${s.mode}]`).checked = true;
  $("service").querySelector("[value=code]").hidden = !s.code; $("service").value = kind; $("signin").textContent = s.sign_in;
  [$("url").value, $("model").value] = kind === "code" ? USUAL.claude : [s.url || USUAL[kind][0], s.model || USUAL[kind][1]];
  $("family").checked = s.family; $("ownurl").value = s.own_url; $("ownmodel").value = s.own_model;
  $("own").open = !!s.own_url || !s.installed;
  $("included").textContent = s.installed ? "The included model is installed." : "The included model isn't installed on this computer.";
  empty("token", "aipass"); aiShown = true; fitAi();
}
const chosen = () => ({ mode: mode(), service: $("service").value, url: $("url").value, model: $("model").value, token: $("token").value, family: $("family").checked,
  own_url: $("ownurl").value, own_model: $("ownmodel").value });
const result = (text, bad) => { $("result").textContent = text; $("result").className = bad ? "bad" : ""; };
const test = (own, waiting, good, poor) => async e => {
  const b = e.currentTarget; b.disabled = true; result(waiting);
  try { const r = await call("/settings/test" + (own ? "?own=true" : ""), chosen()); r.good ? result(`${good} It took ${r.seconds} seconds.`) : result(poor, true); }
  catch (err) { result(err.message, true); } finally { b.disabled = false; }
};
for (const x of document.querySelectorAll("[name=mode]")) x.onchange = fitAi;
$("service").onchange = () => { const k = $("service").value; if (USUAL[k]) [$("url").value, $("model").value] = USUAL[k]; fitAi(); };
$("testcloud").onclick = test(false, "Sending a made-up message…", "It works.", "It answered, but misunderstood a simple message. Try a better model.");
$("testown").onclick = test(true, "Reading a made-up document. This can take a few minutes…", "It works.", "It answered, but misread a simple document. Try a better model.");
$("ai").onsubmit = async e => {
  e.preventDefault(); result("");
  try { await call("/settings", { ...chosen(), passphrase: $("aipass").value }); aiShown = false; await refresh(); result("Saved."); } catch (err) { result(err.message, true); }
};
const name = list => Object.fromEntries(list.map(p => [p.id, p.name]));

function field(label, value, hint, props = {}) {
  const l = el("label", label), i = el("input", "", { defaultValue: value ?? "", autocomplete: "off", ...props });
  if (hint) l.append(el("span", hint, { className: "hint" }));
  l.append(i);
  return [l, i];
}
function button(text, f, cls = "") { return el("button", text, { type: "button", className: cls, onclick: attempt(f) }); }
function row(...x) { const r = el("div", "", { className: "row" }); r.append(...x); return r; }

const several = () => Object.keys(S.families).length > 1;
const and = list => list.length > 1 ? `${list.slice(0, -1).join(", ")} and ${list.at(-1)}` : list[0] ?? "";
const familyNames = p => and(p.families.map(f => S.families[f]));

/** A row that opens something. The first cell is its name; the one called "side" stays on the right on a phone. */
function goRow(title, small, open, ...cells) {
  const tr = el("tr", "", { className: "go" }), first = el("td");
  first.append(button(title, open)); if (small) first.append(el("small", small));
  tr.append(first, ...cells.map(([what, cls = ""]) => { const td = el("td", "", { className: cls }); td.append(what); return td; }));
  return tr;
}

function familyForm(id) {
  const f = el("form"), [l, n] = field("Name of the family", S.families[id], "For example: My parents. Only you see this name.", { required: true, maxLength: 40 });
  const r = row(el("button", "Save", { className: "main" }), button("Cancel", closePanel));
  if (id && several() && !S.people.some(p => p.families.includes(id))) r.append(button("Remove this family", async () => { await call("/family/delete", { id }); closePanel(); await refresh(); say("Removed."); }, "bad"));
  f.append(l, r);
  f.onsubmit = attempt(async () => { await call("/family", { id: id ?? null, name: n.value }); closePanel(); await refresh(); say("Saved."); });
  return f;
}
const familyRow = ([id, title]) => goRow(title, "", () => openPanel(title, "Family", familyForm(id)),
  [S.people.filter(p => p.families.includes(id)).map(p => p.name + (p.me ? " (you)" : "")).join(", ") || "Nobody yet"]);

function groupRow(g) {
  const tr = el("tr"), a = el("td"), b = el("td"), c = el("td"), pick = el("select", "", { ariaLabel: `Whose documents to send in ${g.name}` }), others = g.strangers === 1 ? "1 of them isn't" : `${g.strangers} of them aren't`;
  pick.append(el("option", "Nobody: stay silent", { value: "" }), ...Object.entries(S.families).map(([id, title]) => el("option", title, { value: id, selected: id === g.family })));
  pick.onchange = attempt(async () => {
    if (pick.value && g.strangers && !await ask(`${others} in your vault, and would see every answer in “${g.name}”. Answer there anyway?`, "Answer there")) { pick.value = g.family; return; }
    try { await call("/group", { id: g.id, family: pick.value }); say("Saved."); } finally { await refresh(); }
  });
  a.append(el("b", g.name || "Group without a name")); b.append(g.size ? `${g.size} people` : "The agent isn't in it now"); c.append(pick);
  if (g.strangers) b.append(el("small", `${others} in your vault`));
  if (g.joined) {
    b.append(el("small", `${g.joined === 1 ? "Somebody" : g.joined + " people"} not in your vault joined, so I stopped answering here`));
    c.append(button("Answer again", async () => {
      if (!await ask(`${others} in your vault, and would see every answer in “${g.name}”. Answer there anyway?`, "Answer there")) return;
      await call("/group", { id: g.id, family: g.family }); await refresh(); say("Saved.");
    }));
  }
  tr.append(a, b, c);
  return tr;
}
$("look").onclick = attempt(async () => { await call("/groups", {}); await refresh(); if (!S.groups.length) say("The agent isn't in any group yet. Add its number to one in WhatsApp."); });

function personForm(p) {
  const f = el("form"), first = !S.people.length, me = p ? p.me : first;
  const [nl, n] = field(me ? "Your name" : "Name", p?.name, "", { required: true, maxLength: 80 });
  const [al, a] = field("Other names anyone may use", p?.names.join(", "), "Separate them with commas. Close spellings already work.");
  f.append(nl, al);
  let num = null;
  if (!me) {
    const [l, i] = field("WhatsApp number", p?.number ? "+" + p.number : "", "With country code. Leave it empty if this person shouldn't be able to ask.", { type: "tel" });
    f.append(l); num = i;
  }
  const ticks = {}, chosen = () => Object.keys(ticks).filter(k => ticks[k].checked), box = el("fieldset"), labels = [];
  box.append(el("legend", me ? "Who can see your documents?" : "Family"),
    el("span", me ? "You always see everything." : "They see this family's documents, and this family sees theirs.", { className: "hint" }));
  for (const [id, title] of Object.entries(S.families)) {
    const l = el("label", "", { className: "tick" });
    ticks[id] = el("input", "", { type: "checkbox", checked: p ? p.families.includes(id) : !several() });
    l.append(ticks[id], title); box.append(l);
  }
  if (several()) f.append(box);
  const calls = {}, askers = S.people.filter(x => x.id !== p?.id && (x.me || x.number));
  const heading = el("h3", "What the family calls them");
  if (askers.length) f.append(heading);
  for (const x of askers) {
    const [l, i] = field(x.me ? "You say" : `${x.name} says`, (p?.calls[x.id] ?? []).join(", "), "", { placeholder: "For example: dad, papa" });
    f.append(l); calls[x.id] = i; labels.push([x, l]);
  }
  const fit = () => {  // only people who can see this person need a word for them
    for (const [x, l] of labels) l.hidden = !x.me && !x.families.some(k => ticks[k]?.checked);
    heading.hidden = labels.every(([, l]) => l.hidden);
  };
  box.onchange = fit; fit();
  f.append(row(el("button", "Save", { className: "main" }), button("Cancel", closePanel)));
  f.onsubmit = attempt(async () => {
    const kept = Object.fromEntries(Object.entries(p?.calls ?? {}).filter(([k]) => !calls[k]));
    await call("/person", { id: p?.id ?? null, me, name: n.value, names: split(a.value), number: num?.value ?? "", families: chosen(),
      calls: { ...kept, ...Object.fromEntries(Object.entries(calls).map(([k, i]) => [k, split(i.value)])) } });
    closePanel(); await refresh(); say("Saved.");
  });
  return f;
}
function openPerson(p) {
  const what = [personForm(p)];
  if (p && !p.me) {
    const r = el("div", "", { className: "row end" });
    if (p.number) r.append(button(p.blocked ? "Unblock" : "Block", async () => { await call("/block", { id: p.id, on: !p.blocked }); closePanel(); await refresh(); say(p.blocked ? `${p.name} can ask again.` : `${p.name} can't ask for anything now.`); }));
    r.append(button("Remove from the vault", async () => {
      if (!await ask(`Remove ${p.name} from the vault?`, "Remove", true)) return;
      await call("/person/delete", { id: p.id }); closePanel(); await refresh(); say("Removed.");
    }, "bad"));
    what.push(r);
  }
  openPanel(p ? p.name : S.people.length ? "Add a person" : "Add yourself", p?.me ? "You" : "", ...what);
}
const personRow = p => goRow(p.name + (p.me ? " (you)" : ""), p.names.join(", "), () => openPerson(p),
  [p.me ? S.whatsapp.me && `+${S.whatsapp.me}` : p.number ? `+${p.number}` : ""], [familyNames(p) || (p.me ? "Only you see your documents" : "")],
  [p.blocked ? pill(["Blocked", "bad"]) : p.me ? "Everything" : p.number ? "Own family" : el("span", "Can't ask", { className: "quiet" }), "side"]);

function docForm(d) {
  const back = () => d ? openDoc(d.id) : closePanel();
  const f = el("form"), l = el("label", "Whose is it?"), who = el("select");
  for (const p of S.people) who.append(el("option", p.name, { value: p.id, selected: p.id === d?.person }));
  l.append(who);
  const [tl, t] = field("What is it?", d?.title, "For example: Aadhaar card, Passport, Car insurance", { required: true, maxLength: 80 });
  const [nl, n] = field("Number", d?.number, "Optional. Sent as text when someone asks for the number.", { maxLength: 200 });
  const kl = el("label", "Kind"), kind = el("select");
  kind.append(el("option", d && !d.kind ? `Work it out from the name (${S.kinds[d.is]})` : "Work it out from the name", { value: "" }));
  for (const [id, title] of Object.entries(S.kinds)) kind.append(el("option", title, { value: id, selected: id === d?.kind }));
  kl.append(el("span", "How the agent finds it when someone uses other words.", { className: "hint" }), kind);
  const [wl, w] = field("Other words for it", d?.words.join(", "), "Optional, separated with commas.");
  const [el_, ends] = field("Expires on", d?.expiry, "Optional. I look for this in the files too, and ask you to check it.", { type: "date" });
  const [fl, file] = field(d ? "Add more files" : "Files", "", "PDF, JPG or PNG, 15 MB each. Add front and back as two files.", { type: "file", multiple: true, accept: "application/pdf,image/jpeg,image/png" });
  f.append(l, tl, kl, nl, el_, wl, fl, row(el("button", "Save", { className: "main" }), button("Cancel", back)));
  let id = d?.id ?? null;
  f.onsubmit = attempt(async () => {
    const files = [...file.files];
    if (!id && !files.length && !n.value.trim()) throw new Error("Add a file or a number.");
    if (files.some(x => x.size > 15 * 1024 * 1024)) throw new Error("A file can be 15 MB at most.");
    id = (await call("/doc", { id, person: who.value, title: t.value, words: split(w.value), kind: kind.value, number: n.value, expiry: ends.value })).id;
    try {
      for (const [i, x] of files.entries()) { say(`Encrypting file ${i + 1} of ${files.length}…`); await call("/file", x, { "X-Doc": id }); }
      closePanel(); await refresh(); say("Saved.");
    } catch (e) { await refresh(); openDoc(id); say(`Saved, but a file wasn't added: ${e.message}`, true); }
  });
  return f;
}
const longDate = x => new Date(x + "T12:00").toLocaleDateString([], { dateStyle: "long" });
function foundForm(d) {
  const x = d.found, f = el("form", "", { className: "check" }), again = button("Read it again", async () => { await call("/read", { id: d.id }); typed = false; await refresh(); say("I'll read it again."); });
  if (x.error) { f.append(el("h3", "I couldn't read it"), el("p", x.error), again); return f; }
  f.append(el("h3", "Is this right?"));
  if (x.name) f.append(el("p", `Name on it: ${x.name}`));
  if (x.checked) f.append(el("p", "The built-in check digits match."));
  if (x.note) f.append(el("p", x.note, { className: "bad" }));
  const differs = d.number && x.number && d.number.replace(/\W/g, "") !== x.number.replace(/\W/g, "");
  const [nl, n] = field("Number", d.number || x.number, differs ? `You saved this one. I read ${x.number}.` : "", { maxLength: 200 });
  const [dl, date] = field("Expires on", x.expiry || d.expiry, x.printed ? `Printed as: ${x.printed}` : "I found no expiry date. Leave it empty if it doesn't expire.", { type: "date" });
  const spelled = el("p", "", { className: "small" }), spell = () => { spelled.textContent = date.value ? `That is ${longDate(date.value)}.` : ""; };
  date.oninput = spell; spell();
  f.append(nl, dl, spelled, row(el("button", "Yes, save", { className: "main" }), again));
  f.onsubmit = attempt(async () => {
    if (x.printed && !date.value && !await ask(`A date is printed on it: ${x.printed}. Save without an expiry date?`, "Save without it")) return;
    await call("/confirm", { id: d.id, number: n.value, expiry: date.value });
    typed = false; await refresh(); say(date.value ? "Saved. The agent will remind you before it expires." : "Saved.");
  });
  return f;
}
function openDoc(id) {
  const d = S.docs.find(d => d.id === id), what = [];
  if (toCheck(d)) what.push(foundForm(d));
  const number = el("span", "•".repeat(Math.min(d.number.length, 12)));
  const both = el("div"), see = button("Show", () => { const on = see.textContent === "Show"; number.textContent = on ? d.number : "•".repeat(Math.min(d.number.length, 12)); see.textContent = on ? "Hide" : "Show"; });
  both.append(number, row(see, button("Copy", async () => { try { await navigator.clipboard.writeText(d.number); } catch { throw new Error("The browser didn't allow copying."); } say("Copied."); })));
  const s = status(d), ends = el("span"); if (d.expiry) ends.append(longDate(d.expiry) + " ", !toCheck(d) && !waiting(d) ? pill(s) : "");
  const dl = el("dl", "", { className: "facts" });
  dl.append(...facts({ Number: d.number && both, Kind: S.kinds[d.is], Expires: d.expiry ? ends : "No date", "Other words": d.words.join(", "), Reading: waiting(d) && (S.reading === d.id ? "Reading it now. This takes a few minutes." : "Waiting to be read.") }));
  what.push(dl, el("h3", "Files"), ...(d.files.length ? d.files.map((x, i) => {
    const r = el("div", "", { className: "file" });
    r.append(el("span", `File ${i + 1} (${x.end.toUpperCase()}, ${Math.max(1, Math.round(x.size / 1024))} KB)`), el("a", "Download", { className: "button", href: `/api/vault/file/${d.id}/${x.id}` }),
      button("Delete", async () => { if (await ask("Delete this file from the vault? This can't be undone.", "Delete file", true)) { await call("/file/delete", { id: d.id, file: x.id }); await refresh(); say("Deleted."); } }, "bad"));
    return r;
  }) : [el("p", "No files. The agent can only send the number.", { className: "quiet" })]));
  const r = el("div", "", { className: "row end" });
  r.append(button("Edit or add files", () => openPanel("Edit document", d.title, docForm(d))), button("Delete document", async () => {
    if (!await ask(`Delete “${d.title}” and its files from the vault? This can't be undone.`, "Delete", true)) return;
    await call("/doc/delete", { id: d.id }); closePanel(); await refresh(); say("Deleted.");
  }, "bad"));
  what.push(r);
  openPanel(d.title, name(S.people)[d.person], ...what);
  shown = JSON.stringify(d);
}

let order = "person", down = false;
function showDocs() {
  const by = name(S.people), words = $("find").value.toLowerCase().split(/\s+/).filter(Boolean), want = $("state").value;
  const key = { title: d => d.title, person: d => by[d.person], expiry: d => d.expiry || "9999" }[order];
  const some = S.docs.filter(d => {
    const all = [d.title, by[d.person], S.kinds[d.is], d.number, ...d.words].join(" ").toLowerCase();
    return words.every(w => all.includes(w)) && (!$("whose").value || d.person === $("whose").value) && (!want || (want === "check" ? toCheck(d) : d.expiry && daysLeft(d) <= SOON));
  }).sort((a, b) => key(a).localeCompare(key(b)) * (down ? -1 : 1) || a.title.localeCompare(b.title));
  $("docs").replaceChildren(...some.map(d => goRow(d.title, d.title.toLowerCase().includes(S.kinds[d.is].toLowerCase()) ? "" : S.kinds[d.is], () => openDoc(d.id), [by[d.person]],
    [d.expiry ? new Date(d.expiry + "T12:00").toLocaleDateString([], { dateStyle: "medium" }) : "", "when"], [d.files.length ? String(d.files.length) : "None", "wide"], [pill(status(d)), "side"])));
  for (const th of document.querySelectorAll("[data-by]")) th.dataset.by === order ? th.setAttribute("aria-sort", down ? "descending" : "ascending") : th.removeAttribute("aria-sort");
  $("adddoc").hidden = !S.people.length; $("doctools").hidden = !S.docs.length; $("doctable").hidden = !some.length; $("nodocs").hidden = !!some.length;
  $("nodocs").textContent = !S.people.length ? "Add yourself under People first. Then you can add documents here." : S.docs.length ? "No document matches." : "No documents yet. Add the first one.";
}
for (const x of ["find", "whose", "state"]) $(x).oninput = showDocs;
for (const th of document.querySelectorAll("[data-by]")) th.firstChild.onclick = () => { down = order === th.dataset.by && !down; order = th.dataset.by; showDocs(); };

// Activity
const ENDS = { sent: "Sent", asked: "Asked back", answered: "Answered", not_found: "Not found", not_understood: "Not understood", locked: "Vault locked", error: "Error", nothing: "No reply" };
const LOOK = ["not_found", "not_understood", "error", "nothing"];
const clock = at => new Date(at * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
const day = at => new Date(at * 1000).toLocaleDateString([], { weekday: "long", month: "long", day: "numeric" });
const lasted = s => s < 1 ? "" : s < 90 ? `${Math.round(s)} s` : `${Math.round(s / 60)} min`;
let messages = [];

function step(s) {
  const li = el("li", "", { className: s.code === "reply" ? "said" : "" }), box = el("div");
  const took = s.facts.seconds >= 1 ? ` (${lasted(s.facts.seconds)})` : "";
  box.append(el("strong", s.label + took));
  if (s.detail) box.append(el("p", s.detail.replace(/\*([^*\n]+)\*/g, "$1")));
  if (s.code === "error") box.append(el("p", s.facts.kind));
  li.append(el("time", s.after < 1 ? "At once" : `+${lasted(s.after)}`), box);
  return li;
}
function message(m) {
  const d = el("details"), s = el("summary"), q = el("div");
  q.append(el("b", m.text || (m.steps.length ? "Not kept, the vault was locked" : "No text")), el("small", m.who + (m.took >= 1 ? `, took ${lasted(m.took)}` : "")));
  s.append(el("time", clock(m.at)), q, el("span", ENDS[m.outcome] ?? m.outcome, { className: "pill" + (LOOK.includes(m.outcome) ? " bad" : "") }));
  const steps = el("ol");
  steps.append(...m.steps.map(step));
  d.append(s, steps);
  return d;
}
function showActivity() {
  const want = $("which").value, out = [];
  let last = "";
  const some = messages.filter(m => !want || (want === "look" ? LOOK.includes(m.outcome) : m.yours === (want === "you")));
  for (const m of some) {
    if (day(m.at) !== last) out.push(el("h2", last = day(m.at)));
    out.push(message(m));
  }
  $("list").replaceChildren(...(out.length ? out : [el("p", messages.length ? "No message like that." : "Nothing yet. Text the agent, then refresh.", { className: "none" })]));
}
async function loadActivity() { messages = (await call("/activity")).messages; showActivity(); }
$("which").onchange = showActivity;
$("reload").onclick = attempt(loadActivity);
$("clear").onclick = attempt(async () => { if (await ask("Delete all activity? This can't be undone.", "Delete all", true)) { await call("/activity/clear", {}); await loadActivity(); say("Deleted."); } });

$("setup").onsubmit = attempt(async () => { await call("/setup", { code: $("code").value }); empty("code"); say(""); await refresh(); });
$("again").onclick = attempt(async () => { knocks = 0; await knock(); });
$("connect").onclick = attempt(async () => { await call("/whatsapp", { action: "login" }); say(""); await refresh(); });
$("disconnect").onclick = attempt(async () => { if (await ask("Disconnect the agent? Nobody can ask for documents until you connect it again.", "Disconnect", true)) { changing = false; await call("/whatsapp", { action: "logout" }); say("The agent is disconnected."); await refresh(); } });
$("other").onclick = () => { $("changeadmin").hidden = !$("changeadmin").hidden; };
$("changeadmin").onsubmit = attempt(async () => { const x = await call("/claim", { passphrase: $("adminpass").value }); empty("adminpass"); $("changeadmin").hidden = true; changing = S.whatsapp.me; showCode(x, x.lasts - 20); showAgent(); });
$("later").onclick = attempt(async () => { skipped = true; await refresh(); start(); });
$("create").onsubmit = attempt(async () => { await call("/create", { passphrase: same("new1", "new2") }); empty("new1", "new2"); say(""); await refresh(); });
// After setting up: the first thing to do is to add yourself.
function start() { if (!S.people.length) { go("people"); setTimeout(() => openPerson(null)); } }
$("restore").onsubmit = attempt(async () => { say("Checking the backup…"); await call("/restore", $("oldfile").files[0], { "X-Passphrase": encodeURIComponent($("oldpass").value) }); empty("oldpass", "oldfile"); say("Restored."); await refresh(); });
$("open").onsubmit = attempt(async () => { const p = $("pass").value; empty("pass"); await call("/open", { passphrase: p }); say(""); await refresh(); });
for (const b of document.querySelectorAll("[data-do=lock]")) b.onclick = attempt(async () => {
  if (await ask("Lock the vault? Nobody can get documents until you enter your passphrase.", "Lock")) { await call("/lock", {}); await refresh(); say("Locked."); }
});
$("leave").onclick = attempt(async () => { await call("/leave", {}); say("Signed out. The family can still ask on WhatsApp."); await refresh(); });
$("change").onclick = () => { $("changing").hidden = !$("changing").hidden; };
$("changing").onsubmit = attempt(async () => { await call("/passphrase", { passphrase: $("now").value, new: same("next1", "next2") }); empty("now", "next1", "next2"); $("changing").hidden = true; say("Changed. Older backups still open only with the old passphrase, so make a new one."); });
$("backup").onclick = () => { location.href = "/api/vault/backup"; setTimeout(attempt(refresh), 3000); };
$("addperson").onclick = () => openPerson(null);
$("addfamily").onclick = () => openPanel("Add a family", "", familyForm(null));
$("adddoc").onclick = () => openPanel("Add a document", "", docForm(null));
attempt(async () => { await refresh(); if (S.here && part === "activity") await loadActivity(); })();
// Show new results by themselves, but not under an open list or question.
setInterval(() => {
  if (S.here && !$("ask").open && !document.activeElement?.matches("select") && S.docs.some(waiting)) refresh().catch(() => {});
}, 20000);
// While the agent's number is being connected, only that part.
setInterval(async () => {
  if (!S.here || !(["qr", "starting", "reconnecting"].includes(S.agent) || S.agent === "connected" && (!S.whatsapp.met || changing))) return;
  try {
    const s = await call(""), first = settingUp();
    if (!s.here) return refresh();
    S.agent = s.agent; S.whatsapp = s.whatsapp; showAgent();
    if (first && !settingUp()) { say("You're connected."); start(); }
  } catch {}
}, 3000);
