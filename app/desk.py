"""The vault's front desk: answers WhatsApp requests for documents.

Only numbers on the vault's list reach it. Clear questions are answered by plain rules (asking.py).
For the rest, if you chose hybrid, a cloud AI says what is wanted, from the message alone with names hidden
(planner.py), and never hears what was found. Otherwise the model on this computer picks a document (finding.py).
Either way the code here decides who may see what and does the sending. The steps are a LangGraph, see _build().
Nothing in the vault goes to a cloud AI, and nothing asked for is written to the log file."""
import collections
import re
import time
from typing import TypedDict

import asking
import expiry
import finding
import planner as plans
from activity import note
from graph import END, START, Graph
from local_model import ModelError
from vault import Vault, VaultError

WAIT = 600        # seconds a numbered list can be answered
HOURLY = 20       # documents one person can get in an hour
QUESTIONS = 30    # questions one person can put to the model in an hour
HELP = 'I can send family documents. Text "list" to see them, or ask like "dad\'s aadhaar card".'
THANKS = re.compile(r"(ok |okay )?(ok|okay|thanks|thank you|thx|ty|great|perfect|cool)( so much| a lot)?[.! ]*", re.I)
YES = re.compile(r"(yes|yep|yeah|yup|y|ok|okay|sure|yes please|correct|right|haan|avunu|👍)[.! ]*", re.I)
NO = re.compile(r"(no|nope|n|nahi|kaadu|wrong)[.! ]*", re.I)
GREETING = set("good morning afternoon evening night namaste how doing test".split())
BLOCK = re.compile(r"\s*block (.+?)[.! ]*", re.I)


class Asked(TypedDict, total=False):
    """What the graph knows about one message. It lives in memory while the message is answered."""
    who: str
    owner: bool
    text: str
    group: str        # the WhatsApp group it was asked in, or ""
    person: dict
    people: list[dict]
    docs: list[dict]
    names: dict
    found: dict       # the rules' result
    guess: dict | None
    plan: dict | None   # Claude's
    picked: list[dict]
    answers: list[dict] | None
    next: str


class Desk:
    """choice() and find() return what to send, or nothing for someone who may not ask:
    {"text": ...} or {"text": ..., "file": bytes, "name": ..., "mime": ...}; "wipe" means delete it later, "plain" that it
    says nothing about anyone, so whoever is in a group may read it."""

    def __init__(self, vault: Vault, tell_owner, model=None, busy=lambda who, group: None, planner=None, changed=lambda: None):
        """model: opens the model on this computer. busy(who, group): called when an answer will take a while.
        planner: asks Claude first. changed(): called when somebody was blocked."""
        self.planner, self.changed = planner, changed
        self.vault, self.tell_owner, self.model, self.busy = vault, tell_owner, model, busy
        self.questions: dict[str, collections.deque] = collections.defaultdict(collections.deque)
        self.shown: dict[str | tuple, tuple[list[str], dict, float]] = {}
        self.given: dict[str, collections.deque] = collections.defaultdict(collections.deque)
        self.warned: dict[str, float] = {}
        self.asked_to_open = False
        self.graph = self._build()
        self.run = self.graph.ready()

    @staticmethod
    def _spot(me: str, group: str):
        """Where a list was shown. One from a private chat can't be answered in a group, nor the other way round."""
        return (me, group) if group else me

    def find(self, who: str, text: str, group: str = "") -> list[dict]:
        """What a new message gets. who is a person's id in the vault, or "owner"."""
        try:
            return self.run(who=who, owner=who == "owner", text=text, group=group, answers=None)["answers"]
        except VaultError as e:
            return [{"text": str(e)}]

    # The graph
    def _build(self) -> Graph:
        g = Graph(Asked)
        g.node("vault", self._vault)
        g.node("rules", self._rules)
        g.node("claude", self._ask_claude)
        g.node("match", self._match)
        g.node("model", self._ask_model)
        g.node("check", self._check)
        g.node("confirm", self._confirm)
        g.node("which", self._which)
        g.node("not_found", self._not_found)
        g.node("send", self._send_found)
        g.then(START, "vault")
        g.then("vault", "rules", END)
        g.then("rules", "send", "which", "not_found", "claude", "model", END)
        g.then("claude", "match", "model")
        g.then("match", "confirm", "send", "which", "not_found", END)
        g.then("model", "check")
        g.then("check", "confirm", "send", "which", "not_found", END)
        for name in ("confirm", "which", "not_found", "send"):
            g.then(name, END)
        return g

    def _who(self, who: str) -> dict | None:
        """The person asking, if the vault is open and they may ask."""
        if not self.vault.exists() or not self.vault.is_open():
            return None
        person = next((p for p in self.vault.people() if (p["me"] if who == "owner" else p["id"] == who)), None)
        return None if not person or person["blocked"] else person

    def _vault(self, s: Asked) -> dict:
        """Is it open, may they ask, and what may they see?"""
        owner, text = s["owner"], s["text"]
        if not self.vault.exists():
            return {"answers": [{"text": "There's no vault yet. Set it up on the vault page first."}] if owner else [], "next": END}
        if not self.vault.is_open():
            note("Locked", locked=True)
            return {"answers": self._closed(owner), "next": END}
        self.asked_to_open = False
        person = self._who(s["who"])
        if not person:
            note("They may not ask", blocked=True)
            return {"answers": [{"text": "Add yourself under People on the vault page first."}] if owner else [], "next": END}
        if s["group"] and s["group"] not in self.vault.groups():
            note("This group isn't linked any more")
            return {"answers": [], "next": END}
        if owner and not s["group"] and (block := BLOCK.fullmatch(text)):
            answers = self._block(block[1], person, self.vault.people())
            if answers:
                return {"answers": answers, "next": END}
        return {"person": person, "next": "rules", **self._sees(person, s["group"])}

    def _sees(self, person: dict, group: str) -> dict:
        """Only the people they share a family with, so an answer can't mention anyone else.
        In a group: of those, only the group's family, because everyone there reads it."""
        people, docs = self.vault.people(person["id"]), self.vault.docs(person["id"])
        if group:
            family = self.vault.groups().get(group, {}).get("family")
            theirs = {p["id"] for p in people if family in p["families"]}
            people = [p for p in people if p["id"] in theirs or p["id"] == person["id"]]
            docs = [d for d in docs if d["person"] in theirs]
        return {"people": people, "docs": docs, "names": {p["id"]: p["name"] for p in people}}

    def _rules(self, s: Asked) -> dict:
        text, people, docs, me = s["text"], s["people"], s["docs"], s["person"]["id"]
        dates = expiry.answer(text, me, people, docs)
        if dates:
            note("About expiry dates")
            return {"answers": [{"text": dates}], "next": END}
        found = asking.ask(text, me, people, docs)
        note(self._explain(found, s["names"]), result=found["do"], people=len(found["who"]), documents=0 if found["missing"] else len(found["docs"]),
             missing=found["missing"], every_word=found["clear"])
        if not text:
            return {"answers": [{"text": "I can only read text. " + HELP}], "next": END}
        if THANKS.fullmatch(text):
            return {"answers": [{"text": "👍"}], "next": END}
        clear = asking.sure(found) and not expiry.EXPIRE.search(text)
        # A greeting, or a "yes" or "2" to a question that is no longer open: nothing for a model to work out.
        idle = YES.fullmatch(text) or NO.fullmatch(text) or asking.picks(text, 0) is not None or all(
            w in asking.FILLER or w in GREETING for w, _ in asking.tokens(text))
        if not clear and not idle and docs:
            return {"found": found, "next": "claude" if self.planner and self.planner.ready("owner" if s["owner"] else me) else "model"}
        return {"found": found, "next": self._way(found)}

    @staticmethod
    def _way(found: dict) -> str:
        """Where the rules' result leads."""
        if found["do"] == "send":
            return "send"
        return "which" if found["do"] in ("choose", "list") and found["docs"] else "not_found"

    def _too_many(self, s: Asked) -> bool:
        """The owner may ask as much as they like."""
        now, asked = time.time(), self.questions[s["person"]["id"]]
        while asked and asked[0] < now - 3600:
            asked.popleft()
        if len(asked) >= QUESTIONS and not s["owner"]:
            note("Not asked: too many questions this hour", limit=True)
            return True
        asked.append(now)
        return False

    def _ask_claude(self, s: Asked) -> dict:
        """What Claude makes of the words. It gets no names, titles or documents, and never hears the result."""
        plan = None if self._too_many(s) else self.planner.plan("owner" if s["owner"] else s["person"]["id"], s["text"])
        return {"plan": plan, "next": "match" if plan else "model"}

    def _match(self, s: Asked) -> dict:
        """Find what Claude's plan describes, among what this person may see now."""
        me, plan, want = s["person"]["id"], s["plan"], s["plan"]["want"]
        sees = self._sees(s["person"], s["group"])
        people, docs, names = sees["people"], sees["docs"], sees["names"]
        found = asking.ask(s["text"], me, people, docs)
        if want not in plans.DOCUMENTS:
            note("Not about a document")
            return {**sees, "found": found, "next": self._way(found)}
        if want == "expiring_soon":
            return {"answers": [{"text": expiry.overview(people, docs)}], "next": END}
        parts = plans.match(plan, me, people, docs)
        ids = {d["id"] for p in parts for d in p["docs"]}
        picked = [d for d in docs if d["id"] in ids]
        note("Found: " + self._labels(picked, names) if picked else "Nothing here fits the plan", documents=len(picked), parts=len(parts))
        found = {**found, "docs": picked, "number": want == "send_number", "file": want == "send_file" and found["file"], "named": True}
        if want == "list_documents":
            who = set().union(*(p["who"] for p in parts)) if parts else {p["id"] for p in people}
            some = picked or [d for d in docs if d["person"] in who]
            return {**sees, "next": "which" if some else "not_found", "found": {**found, "do": "list", "why": "", "docs": some} if some else self._nothing(parts, docs, names, found)}
        if not picked:
            missing = self._nothing(parts, docs, names, found)
            return {**sees, "found": missing, "next": "which" if missing["docs"] else "not_found"}
        if want == "expiry_date":
            return {"answers": [{"text": expiry.dates_of(people, picked)}], "next": END}
        # Sent at once only if each part is exactly one document of a person they named, and the rules read no other name.
        read = set(asking.ask(s["text"], me, people, docs)["who"])
        if all(p["sure"] for p in parts) and (not read or {d["person"] for d in picked} <= read):
            return {**sees, "found": found, "next": "send"}
        if len(picked) > 1 and all(p["said"] == "unsaid" for p in parts):
            return {**sees, "found": {**found, "do": "choose", "why": ""}, "next": "which"}
        return {**sees, "found": found, "picked": picked, "next": "confirm"}

    @staticmethod
    def _nothing(parts: list[dict], docs: list[dict], names: dict, found: dict) -> dict:
        """It isn't there: say for whom, and show what there is of theirs."""
        who = set().union(*(p["who"] for p in parts)) if parts else set()
        if any(p["unknown"] for p in parts):
            why, who = "I don't see that, or I don't know who you mean. Text “list” to see what there is.", set()
        elif len(who) == 1:
            why = f"I don't see that in the vault for {names[min(who)]}."
        else:
            why, who = "I don't see that in the vault. Text “list” to see what there is.", set()
        theirs = [d for d in docs if d["person"] in who]
        return {**found, "do": "choose" if theirs else "none", "docs": theirs, "why": why}

    def _ask_model(self, s: Asked) -> dict:
        """What the model on this computer makes of it. It only picks; nothing is sent before they say yes."""
        if not self.model:
            return {"guess": None}
        me = s["person"]["id"]
        if self._too_many(s):
            return {"guess": None}
        self.busy("owner" if s["owner"] else me, s["group"])
        sees = self._sees(s["person"], s["group"])
        try:
            with self.model() as model:
                guess = finding.understand(model, s["text"], me, sees["people"], sees["docs"])
        except ModelError:
            note("It didn't work", failed=True)
            return {"guess": None}
        note(want=guess["want"], documents=len(guess["docs"]))
        return {"guess": guess}

    def _check(self, s: Asked) -> dict:
        """That took a while. Look again at what they may see now, and don't trust the model with whose it is."""
        me, text, guess = s["person"]["id"], s["text"], s["guess"]
        sees = self._sees(s["person"], s["group"])
        people, docs, names = sees["people"], sees["docs"], sees["names"]
        found = asking.ask(text, me, people, docs)
        rest = {**sees, "found": found, "next": self._way(found)}
        if not guess:
            return rest
        picked = [d for d in docs if d["id"] in guess["docs"] and (not found["who"] or d["person"] in found["who"])]
        want, dropped = guess["want"], len(guess["docs"]) - len(picked)
        note(("Allowed: " + self._labels(picked, names) if picked else "The model chose no document they can have") + (
            f". I ignored {dropped} that belonged to someone else or can't be seen" if dropped else ""), documents=len(picked), ignored=dropped)
        if want == "expiring_soon":
            return {"answers": [{"text": expiry.overview(people, docs)}], "next": END}
        if want == "expiry_date" and picked:
            return {"answers": [{"text": expiry.dates_of(people, picked)}], "next": END}
        if want == "list_documents" and len(picked) != 1 and (picked or not guess["docs"]):
            return {**sees, "found": {**found, "do": "list", "why": "", "docs": picked or docs}, "next": "which"}
        if not picked or want == "not_documents" and not (found["who"] or found["number"] or found["file"]):
            return rest
        return {**sees, "found": found, "picked": picked, "next": "confirm"}

    def _confirm(self, s: Asked) -> dict:
        names, found, picked = s["names"], s["found"], s["picked"]
        picked = sorted(picked, key=lambda d: (names[d["person"]].lower(), d["title"].lower()))
        self.shown[self._spot(s["person"]["id"], s["group"])] = ([d["id"] for d in picked], {**found, "yes": True}, time.time())
        if len(picked) == 1:
            d = picked[0]
            what = " (number)" if found["number"] and not found["file"] else ""
            return {"answers": [{"text": f"Did you mean *{names[d['person']]}: {d['title']}*{what}? Reply yes."}]}
        lines = [f"{n}. {names[d['person']]}: {d['title']}" for n, d in enumerate(picked, 1)]
        return {"answers": [{"text": "Did you mean these?\n" + "\n".join(lines) + "\n\nReply yes for all, or a number."}]}

    def _which(self, s: Asked) -> dict:
        found = s["found"]
        same = len({d["person"] for d in found["docs"]}) == len(found["docs"])
        head = found["why"] or ("*Documents*" if found["do"] == "list" else "Whose?" if same else "Which one?")
        return {"answers": [{"text": self._listed(self._spot(s["person"]["id"], s["group"]), head, found, s["names"])}]}

    def _not_found(self, s: Asked) -> dict:
        if s["found"]["do"] == "none":
            return {"answers": [{"text": s["found"]["why"]}]}
        return {"answers": [{"text": HELP if s["docs"] else "There are no documents for you yet."}]}

    def _send_found(self, s: Asked) -> dict:
        return {"answers": self._send(s["person"], s["owner"], s["found"]["docs"], s["names"], s["found"], s["group"])}

    def pending(self, who: str, group: str = "") -> bool:
        """Is there a list or a "did you mean...?" they may be answering?"""
        me = next((p["id"] for p in self.vault.people() if p["me"]), "") if who == "owner" and self.vault.is_open() else who
        ids, _, at = self.shown.get(self._spot(me, group), ([], {}, 0))
        return bool(ids) and time.time() - at < WAIT

    def choice(self, who: str, text: str, group: str = "") -> list[dict] | None:
        """The answer, if they were answering the last list or question."""
        try:
            person = self._who(who) if self.pending(who, group) else None
            if not person or who == "owner" and not group and BLOCK.fullmatch(text):
                return None
            return self._choice(person, who == "owner", text, group)
        except VaultError as e:
            return [{"text": str(e)}]

    def _choice(self, person: dict, owner: bool, text: str, group: str) -> list[dict] | None:
        me, sees, spot = person["id"], self._sees(person, group), self._spot(person["id"], group)
        people, docs, names = sees["people"], sees["docs"], sees["names"]
        ids, wants, _ = self.shown.get(spot, ([], {}, 0))
        here = {d["id"]: d for d in docs}
        if wants.get("yes") and YES.fullmatch(text):
            self.shown.pop(spot, None)
            some, how, said = [here[i] for i in ids if i in here], "yes", "Said yes to: "
        elif wants.get("yes") and NO.fullmatch(text):
            self.shown.pop(spot, None)
            note("Said no", choice="no")
            return [{"text": "Okay. Tell me whose it is and what it's called, or text “list”."}]
        elif (chosen := asking.picks(text, len(ids))) is not None:
            if any(not 0 <= n < len(ids) for n in chosen):
                return [{"text": f"Reply with a number from 1 to {len(ids)}."}]
            some, how, said = [here[ids[n]] for n in chosen if ids[n] in here], "number", "Picked from the list: "
        else:
            # "dad's" after "Whose?"
            named = asking.ask(text, me, people, docs)
            mine = asking.ask(text, me, people, []) if text.strip().lower().strip(".!") in ("mine", "me") else None
            who = [d["person"] for d in named["docs"]] if named.get("only_name") else [me] if mine else []
            some, how, said = [here[i] for i in ids if i in here and here[i]["person"] in who], "name", "Said whose: "
            if len(some) != 1:
                return None
        note(said + self._labels(some, names), choice=how)
        return self._send(person, owner, some, names, wants, group)

    def _closed(self, owner: bool) -> list[dict]:
        if owner:
            return [{"text": "🔒 The vault is locked. Open it on the vault page first.", "plain": True}]
        if not self.asked_to_open:
            self.asked_to_open = True
            self.tell_owner("🔒 Someone in the family asked for a document, but the vault is locked. Open it on the vault page.")
        return [{"text": "The vault is locked right now. I've asked for it to be opened. Please try again later.", "plain": True}]

    def _block(self, name: str, me: dict, people: list[dict]) -> list[dict] | None:
        found = asking.ask(name, me["id"], people, [])
        ids = [p for p in people if not p["me"] and any(
            asking._phrase(name) == x for x in asking._names_for(p, me["id"]))]
        if len(ids) != 1 or not found["clear"]:
            return None
        self.vault.block(ids[0]["id"], True)
        self.changed()
        return [{"text": f"Blocked: {ids[0]['name']} can't get documents any more. You can undo this on the vault page."}]

    @staticmethod
    def _labels(docs: list[dict], names: dict) -> str:
        return ", ".join(f"{names[d['person']]}: {d['title']}" for d in docs[:6]) + (f" and {len(docs) - 6} more" if len(docs) > 6 else "")

    def _explain(self, found: dict, names: dict) -> str:
        """The rules' result in words, for the Activity page."""
        who = ", ".join(names[i] for i in found["who"] if i in names)
        parts = [f"Person: {who}" if who else "No person recognised"]
        if found["named"] and not found["missing"]:
            parts.append(f"Document: {self._labels(found['docs'], names)}")
        else:
            parts.append("All documents" if found["do"] == "list" else "No matching document")
        if not found["clear"]:
            parts.append("Some words weren't understood")
        return ". ".join(parts)

    def _listed(self, spot, head: str, found: dict, names: dict) -> str:
        docs = sorted(found["docs"], key=lambda d: (names[d["person"]].lower(), d["title"].lower()))
        lines, last = [head], None
        for n, d in enumerate(docs, 1):
            if d["person"] != last:
                last = d["person"]
                lines.append(f"\n*{names[last]}*")
            lines.append(f"{n}. {d['title']}")
        self.shown[spot] = ([d["id"] for d in docs], found, time.time())
        return "\n".join(lines) + "\n\nReply with a number."

    def _send(self, person: dict, owner: bool, docs: list[dict], names: dict, wants: dict, group: str) -> list[dict]:
        if not docs:
            return [{"text": "That document isn't in the vault any more."}]
        now, given = time.time(), self.given[person["id"]]
        while given and given[0] < now - 3600:
            given.popleft()
        if len(given) + len(docs) > HOURLY:
            if now - self.warned.get(person["id"], 0) > 3600:
                self.warned[person["id"]] = now
                self.tell_owner(f"⚠️ {person['name']} asked for more than {HOURLY} documents in an hour, so I stopped sending. "
                                f"If that wasn't them, text: block {person['name']}")
            return [{"text": "That's a lot of documents in one hour. Please try again later."}]
        out, got = [], []
        for d in docs:
            label = f"{names[d['person']]}: {d['title']}"
            only_number = wants.get("number") and not wants.get("file") and d["number"]
            files = [] if only_number else d["files"]
            show = d["number"] and (only_number or not wants.get("file") or not files)
            text = f"*{label}*" + (f"\n{d['number']}" if show else "")
            if wants.get("number") and not d["number"]:
                text += "\nThere's no number saved for this one."
            if not files and not only_number and (wants.get("file") or not d["number"]):
                text += "\nThere's no file saved for this one."
            for n, f in enumerate(files, 1):
                page = f" {n}" if len(files) > 1 else ""
                name = re.sub(r"[^\w .()-]", "", f"{names[d['person']]} - {d['title']}{page}", flags=re.ASCII).strip(" -.") or "Document"
                out.append({"text": text if n == 1 else f"*{label}* ({n} of {len(files)})", "wipe": True, "mime": f["mime"],
                            "file": self.vault.read_file(d["id"], f["id"]), "name": f"{name}.{f['end']}"})
            if not files:
                out.append({"text": text, "wipe": True})
            if files or show:
                got.append(label + (" (number)" if only_number else ""))
        given.extend([now] * len(docs))
        for label in got:
            self.vault.note(person["name"], label + (" (in a group)" if group else ""))
        if got and not owner:
            self.tell_owner(f"🔐 {person['name']} got {'; '.join(got)}{' in a group' if group else ''}.")
        return out
