"""The agent: a WhatsApp number of its own. The numbers on the vault's list can ask it for documents (desk.py).

Each message goes through a LangGraph, see _build(); desk.py has the part for documents."""
import base64
import json
import queue
import re
import secrets
import threading
import time
from typing import TypedDict

import door
from activity import Activity, failed, note
from desk import HELP, Desk
from graph import END, START, Graph
from local_model import LocalModel
from planner import Planner
from vault import VaultError
from wa_link import Link

APPROVE = re.compile(r"\s*(approve|ignore)\s*(\d*)[.! ]*", re.I)
CLAIM_LASTS = 600  # seconds
ASKS = re.compile(r"Reply (yes|with a number)[^\n]*$")  # answers that wait for another message
KEEP = 3600  # seconds a vault answer stays in the chat before the agent deletes it


class Message(TypedDict, total=False):
    who: str            # "owner", or a person's id in the vault
    text: str
    group: str          # the WhatsApp group it was asked in, or ""
    id: str             # the message, to reply to it there
    answers: list[dict] | None
    next: str


class Agent(Link):
    def __init__(self, folder, store, vault, at=None, settings=None):
        """at: the page's door (door.py)."""
        super().__init__(folder)
        self.door, self.claim, self.claim_problem = at, None, ""
        self.store, self.vault = store, vault
        self.planner = Planner(vault, settings)
        self.desk = Desk(vault, self.tell_owner, lambda: LocalModel(linger=180), lambda who, group: self.say("One moment…", who, group), self.planner)
        self.graph = self._build()
        self.run = self.graph.ready()
        self.activity = Activity(vault, folder.parent)
        self.told_locked, self.wiping = False, {}
        self.groups: list[dict] = []  # the ones the agent is in: id, name, size, strangers
        self.looked = threading.Event()
        self.asking: dict | None = None  # the new group you were asked about
        self.inbox: queue.Queue = queue.Queue()
        self.family: queue.Queue = queue.Queue()  # apart, so nobody waits for your answers
        threading.Thread(target=self._answer, args=(self.inbox,), daemon=True).start()
        threading.Thread(target=self._answer, args=(self.family,), daemon=True).start()

    # Connection
    def send_people(self) -> None:  # called as soon as the connection program is up
        family = {id: [f"{number}@s.whatsapp.net"] for id, number in self.vault.numbers().items()}
        self._tell(cmd="people", people={**family, "owner": self.store.people("owner")}, groups=self.vault.group_ids())

    def look(self) -> None:
        """Ask WhatsApp which groups the agent is in."""
        self.looked.clear()
        self._tell(cmd="groups")
        self.looked.wait(10)

    def forget(self) -> None:
        super().forget()
        self.claim, self.groups, self.asking = None, [], None
        self.store.forget_agent()

    def on_event(self, e: dict) -> None:
        if e["ev"] == "me":
            self.store.set_people("agent", e["ids"])
        elif e["ev"] == "groups":
            self.groups, here = e["list"], {g["id"] for g in e["list"]}
            # Forget the ones it left, so it asks again if it's added again.
            self.store.set_note("groups", json.dumps([i for i in json.loads(self.store.note("groups") or "[]") if i in here]))
            self.looked.set()
        elif e["ev"] == "refused":
            print("WhatsApp refused a message:", e["why"])
        elif e["ev"] == "arrived":
            if self.asking and e["id"] == self.asking["message"]:
                self._asked()
        elif e["ev"] == "claim":
            self._claimed(e)
        elif e["ev"] == "command" and e["from"] == "owner" and e.get("group"):
            self.inbox.put({**e, "came": time.time()})  # signing in and out only works in your own chat
        elif e["ev"] == "command" and e["from"] == "owner":
            self.store.set_note("met", "1")
            if self.door and self._at_door(e["text"]) or self._approved(e["text"]):
                return
            self.inbox.put({**e, "came": time.time()})
        elif e["ev"] == "command":
            self.family.put({**e, "came": time.time()})
        elif e["ev"] == "sent":
            self.store.wipe_later(e["id"], e["jid"])
        elif e["ev"] == "deleted":
            self.store.wiped(e["id"])
        elif e["ev"] == "failed":
            self.say("That didn't send. Please try again in a minute.", e["to"], e.get("group", ""))

    # You
    def number(self) -> str:
        """The agent's own number, without the plus."""
        return next((i.split("@")[0] for i in self.store.people("agent") if i.endswith("@s.whatsapp.net")), "")

    def new_claim(self) -> str:
        """A code. Whoever sends it to the agent next becomes the owner."""
        code = door.new_code()
        self.claim, self.claim_problem = {"code": code, "until": time.time() + CLAIM_LASTS}, ""
        self._tell(cmd="claim", code=code)
        return code

    def _claimed(self, e: dict) -> None:
        if not self.claim or self.claim["until"] < time.time():
            return
        number = next((i.split("@")[0] for i in e["ids"] if i.endswith("@s.whatsapp.net")), "")
        if e["mine"]:
            self.claim_problem = "agent"
        elif not number:
            self.claim_problem = "unknown"
        elif number in self.vault.numbers().values():
            self.claim_problem = "family"
        else:
            self.claim, self.claim_problem = None, ""
            self._tell(cmd="claim", code="")
            self.store.set_people("owner", e["ids"])
            self.store.set_note("met", "1")
            self.send_people()
            self.say("👋 Hello! You're the admin of this Almirah now. Once there are documents in it, ask for them here, like “dad's passport”.")

    def _at_door(self, text: str) -> bool:
        """Signing in to the page with your phone. These messages go no further."""
        if m := door.CODE.search(text):
            who = self.door.came(m[1])
            self.say(f"✅ You're signed in on {who}.\nWasn't you? Reply *sign out* to close every open page." if who else "That code is no longer good. Scan the new one on the page.")
        elif door.SIGN_OUT.fullmatch(text):
            self.door.everyone_out()
            self.say("Done. Every open page is signed out. The family can still ask me for documents.")
        else:
            return False
        return True

    # New groups
    def _new_group(self) -> None:
        """Someone added the agent to a group: ask you, one group at a time. Until you approve, it stays silent there."""
        if not self.ready() or not self.vault.is_open() or self.asking and (not self.asking["arrived"] or time.time() - self.asking["at"] < 3600):
            return
        here, linked, told = {g["id"]: g for g in self.groups}, self.vault.groups(), json.loads(self.store.note("groups") or "[]")
        g = next((g for i, g in here.items() if i not in linked and i not in told), None)
        if not g:
            return
        families = list(self.vault.families().items())
        n = g["strangers"]
        text = (f"👥 I'm in a new group: *{g['name'] or 'no name'}*, {g['size']} people" + (f". *{n} of them {'is' if n == 1 else 'are'} not in your vault*" if n else ", all in your vault")
                 + ".\nIf you approve, I answer there when someone in your vault tags me, and *everyone in the group sees the answers*.\n\n"
                 + (f"Reply *approve* to use {families[0][1]}'s documents" if len(families) == 1 else
                    "Reply with whose documents I may send there:\n" + "\n".join(f"*approve {k}*: {name}" for k, (_, name) in enumerate(families, 1)))
                 + "\nReply *ignore* to stay silent. You can change this on the vault page, under WhatsApp.")
        self.asking = {"id": g["id"], "name": g["name"], "families": families, "text": text, "arrived": False, "at": time.time(), "message": ""}
        self.asking["message"] = self.say(text)

    def _asked(self) -> None:
        """You have seen the question, so it isn't asked again."""
        self.asking["arrived"] = True
        told = json.loads(self.store.note("groups") or "[]")
        self.store.set_note("groups", json.dumps([*{*told, self.asking["id"]}]))

    def _approved(self, text: str) -> bool:
        """Your answer to that, in your own chat."""
        if not (m := APPROVE.fullmatch(text)):
            return False
        g, k = self.asking, int(m[2] or 0)
        if not g:
            self.say("No group is waiting for an answer. You can see them all on the vault page, under WhatsApp.")
        elif m[1].lower() == "ignore":
            self._asked()
            self.asking = None
            self.say(f"Okay, I'll stay silent in *{g['name']}*.")
        elif not self.vault.is_open():
            self.say("🔒 The vault is locked. Open it on the vault page, then reply again.")
        elif k > len(g["families"]) or not k and len(g["families"]) > 1:
            self.say(f"Reply *approve* and a number from 1 to {len(g['families'])}.")
        else:
            id, name = g["families"][max(k, 1) - 1]
            try:
                self.vault.link_group(g["id"], g["name"], id)
            except VaultError as e:
                self.say(str(e))
                return True
            self._asked()
            self.asking = None
            self.send_people()
            self.say(f"Done. In *{g['name']}* I'll answer with {name}'s documents when I'm tagged.")
        return True

    def say(self, text: str, to: str = "owner", group: str = "", **more) -> str:
        """The message's id."""
        id = "3EB0" + secrets.token_hex(9).upper()
        if group:
            more["jid"] = group
        self._tell(cmd="send", id=id, text=text, to=to, **more)
        return id

    def ready(self) -> bool:
        """You write first: a new number that starts conversations looks like spam."""
        return self.linked() and self.store.note("met") == "1"

    def tell_owner(self, text: str) -> None:
        if self.ready():
            self.say(text)

    # The graph
    def _build(self) -> Graph:
        g = Graph(Message)
        g.node("sender", self._sender)
        g.node("open_question", self._open_question)
        g.part("documents", self._documents)
        g.node("reply", self._reply)
        g.then(START, "sender")
        g.then("sender", "open_question", "documents")
        g.then("open_question", "reply", "documents")
        g.then("documents", "reply")
        g.then("reply", END)
        return g

    def _sender(self, s: Message) -> dict:
        """Only you and the numbers on the vault's list get this far, see link/commands.mjs."""
        note(("You" if s["who"] == "owner" else "Family") + (", in a group" if s["group"] else ""), group=bool(s["group"]))
        return {"answers": None, "next": "open_question" if self.desk.pending(s["who"], s["group"]) else "documents"}

    def _open_question(self, s: Message) -> dict:
        """Answers to a list or a "did you mean...?"."""
        answers = self.desk.choice(s["who"], s["text"], s["group"])
        if answers is None:
            note("It didn't answer it")
        return {"answers": answers, "next": "documents" if answers is None else "reply"}

    def _documents(self, s: Message) -> dict:
        return {"answers": self.desk.find(s["who"], s["text"], s["group"])}

    # Answers
    def _reply(self, s: Message) -> dict:
        answers = s["answers"] or []
        for a in answers:
            file = {"file": base64.b64encode(a["file"]).decode(), "name": a["name"], "mime": a["mime"]} if "file" in a else {}
            again = "\nIn this group, swipe this message to reply, or tag me." if s["group"] and ASKS.search(a["text"]) else ""
            self.say(a["text"] + again, s["who"], s["group"], re=s["id"], wipe=a.get("wipe", False), **file)
        if answers:
            # What was sent, never the number itself.
            said = [a["text"].split("\n")[0].strip("*") + (" (file)" if "file" in a else " (as text)") if a.get("wipe") else a["text"] for a in answers]
            first = answers[0]["text"]
            note("\n".join(said), files=sum("file" in a for a in answers), outcome="sent" if answers[0].get("wipe") else
                 "not_understood" if first == HELP else
                 "asked" if first.startswith("Did you mean") else
                 "not_found" if first.startswith(("That isn't in", "I don't see", "I don't know who")) else "answered")
        else:
            note("Nothing", outcome="nothing")
        return {}

    def _answer(self, inbox: queue.Queue) -> None:
        while True:
            e = inbox.get()
            with self.activity.message(e["from"], e["text"], e["came"]):
                try:
                    self.run(who=e["from"], text=e["text"], group=e.get("group", ""), id=e["id"])
                except Exception as err:  # never log what they wrote
                    print("The agent could not answer:", type(err).__name__)
                    failed(type(err))
                    self.say("That didn't work. Please try again in a minute.", e["from"], e.get("group", ""))
            g = self.asking
            if e["from"] == "owner" and not e.get("group") and g and not g["arrived"]:  # WhatsApp is stricter with messages nobody wrote first for
                g["message"] = self.say(g["text"])

    def tidy(self) -> None:
        """Delete old vault answers from the chats, and say once if the vault needs opening after a restart."""
        if self.state != "connected":
            return
        self._new_group()
        now = time.time()
        for w in self.store.to_wipe(KEEP):
            if now - self.wiping.get(w["id"], 0) > 600:  # ask again if it wasn't confirmed
                self.wiping[w["id"]] = now
                self._tell(cmd="delete", id=w["id"], jid=w["jid"])
        if not self.told_locked and self.vault.exists() and self.ready():
            self.told_locked = True
            if not self.vault.is_open():
                page = self.store.note("page")
                self.say("🔒 I restarted, so the vault is locked. To open it, at home go to "
                         + (f"https://{page}/vault" if page else "the vault page") + ".")
