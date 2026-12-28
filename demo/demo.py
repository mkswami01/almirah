"""A demo: the real page and the real agent, with an invented family and a pretend WhatsApp.

    docker compose -f demo/compose.yaml up --build        then open http://localhost:8500

Nothing is real and nothing is kept: the vault is made in a temporary folder at every start, no AI is used, and WhatsApp
is never contacted. It doesn't read .env, nor touch a real vault on this computer. What link/agent.mjs does with WhatsApp
is done here by _tell(), with the same rules: numbers that aren't on the list are ignored, and before each answer in a
group it looks who is there."""
import base64
import datetime as dt
import io
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
for name in [n for n in os.environ if n.startswith(("AGENT_", "CLAUDE_", "ANTHROPIC_"))]:
    del os.environ[name]
KEPT = tempfile.TemporaryDirectory(prefix="almirah-demo-")
os.environ |= {"AGENT_CLAUDE_MODEL": "off", "VAULT_PRIVATE": KEPT.name + "/private", "LOCAL_MODEL_DIR": KEPT.name + "/no-model"}
sys.path.insert(0, str(HERE.parent / "app"))

import main  # noqa: E402
from fastapi import HTTPException, Request  # noqa: E402
from fastapi.responses import FileResponse, RedirectResponse  # noqa: E402
from fastapi.routing import APIRoute  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

PASSPHRASE = "almirah demo passphrase"
GROUP = "home@g.us"
vault, agent, app = main.vault, main.agent, main.app


# The family
def day(n: int) -> str:
    return (dt.date.today() + dt.timedelta(days=n)).isoformat()


def scan(title: str, name: str, number: str, expiry: str) -> bytes:
    """A picture of a paper that can't be mistaken for a real one."""
    i = Image.new("RGB", (880, 520), "#f3efe2")
    d = ImageDraw.Draw(i)
    d.rectangle((0, 0, 880, 96), fill="#1f2f7a")
    d.text((36, 26), title, "white", ImageFont.load_default(40))
    d.text((462, 225), "SAMPLE", "#d8cca8", ImageFont.load_default(96))
    rows = [("Name", name), ("Number", number), ("Valid until", expiry and f"{dt.date.fromisoformat(expiry):%d %b %Y}")]
    for n, (what, value) in enumerate(r for r in rows if r[1]):
        d.text((36, 136 + n * 92), what, "#5d6178", ImageFont.load_default(24))
        d.text((36, 166 + n * 92), value, "#171c38", ImageFont.load_default(36))
    d.text((36, 470), "Invented for the Almirah demo", "#5d6178", ImageFont.load_default(24))
    out = io.BytesIO()
    i.save(out, "JPEG", quality=85)
    return out.getvalue()


def family() -> dict[str, str]:
    """Fill the vault. Who is who: {"mom": their id in the vault, ...}"""
    vault.create(PASSPHRASE)
    ours, hers = "family", vault.save_family(None, "Priya's side")
    vault.save_family(ours, "Rao family")
    person = lambda name, number="", families=(ours,), me=False: vault.save_person(None, name, [], number, me, families=list(families))
    who = {"me": person("Arun Rao", me=True), "mom": person("Meena Rao", "15550100011"), "dad": person("Ravi Rao", "15550100012"),
           "priya": person("Priya Rao", "15550100013", (ours, hers)), "aunt": person("Sushila Nair", "15550100014", (hers,)), "kabir": person("Kabir Rao")}
    vault.set_calls(who["mom"], {who["me"]: ["mom"], who["priya"]: ["mother in law"], who["dad"]: ["wife"]})
    vault.set_calls(who["dad"], {who["me"]: ["dad"], who["priya"]: ["father in law"], who["mom"]: ["husband"]})
    vault.set_calls(who["priya"], {who["me"]: ["wife"], who["aunt"]: ["niece"]})
    vault.set_calls(who["aunt"], {who["priya"]: ["aunt"]})
    vault.set_calls(who["kabir"], {who["me"]: ["son"], who["priya"]: ["son"]})
    names = {p["id"]: p["name"] for p in vault.people()}
    for p, title, number, expiry in (
            ("mom", "Aadhaar card", "0000 1111 2222", ""), ("mom", "Pension book", "PEN 000 111", ""), ("dad", "Passport", "Z0000001", day(24)),
            ("dad", "Aadhaar card", "0000 3333 4444", ""), ("dad", "Health insurance", "HLT-000-222", day(118)), ("dad", "Car insurance", "", ""),
            ("me", "Passport", "Z0000002", day(1500)), ("me", "Driving licence", "DL-00-0001", day(-12)), ("priya", "PAN card", "AAAAA0000A", ""),
            ("aunt", "Passport", "Z0000003", day(700)), ("aunt", "Voter card", "VOT0001", ""), ("kabir", "Birth certificate", "", "")):
        id = vault.save_doc(None, who[p], title, [], number, expiry)
        car = title == "Car insurance"
        vault.add_file(id, scan(title, names[who[p]], "CAR-778-01" if car else number, day(200) if car else expiry))
        # As the model at home would have left it: read, and one still to be checked by the admin.
        d = next(d for d in vault.docs() if d["id"] == id)
        found = {"kind": "insurance", "name": names[who[p]], "number": "CAR-778-01", "expiry": day(200), "printed": f"{dt.date.fromisoformat(day(200)):%d %b %Y}", "checked": False, "note": ""}
        vault.save_found(id, [f["id"] for f in d["files"]], found if car else {})
        if not car:
            vault.confirm(id, number, expiry)
    return who


# The pretend WhatsApp
class Phones:
    """Whose phone it is, and what is on it. The chat with the agent, for everyone; one group."""

    def __init__(self, who: dict[str, str]):
        self.chats = {
            "you": {"name": "Arun", "about": "You, the admin", "from": "owner", "try": ["dad's passport", "what's expiring?", "wife's PAN number", "list", "block Sushila"]},
            "mom": {"name": "Meena", "about": "Your mother", "from": who["mom"], "try": ["husband's health insurance", "my aadhaar number", "Sushila's passport", "list"]},
            "aunt": {"name": "Sushila", "about": "Priya's aunt, the other family", "from": who["aunt"], "try": ["my passport", "niece's PAN card", "Ravi's passport", "list"]},
            "group": {"name": "Home sweet home", "about": "A group. You write as Meena", "from": who["mom"], "try": ["Ravi's passport", "my aadhaar number", "Sushila's passport"]},
            "stranger": {"name": "Unknown number", "about": "Not in the vault", "from": "", "try": ["list", "Ravi's passport"]}}
        self.said: dict[str, list[dict]] = {k: [] for k in self.chats}
        self.lock, self.next, self.quiet = threading.Lock(), 0, True
        self.people: set[str] = set()
        self.linked: list[str] = []
        self.joined: list[str] = []

    def add(self, chat: str, mine: bool, text: str, **more) -> None:
        with self.lock:
            self.next += 1
            self.said[chat] = [*self.said[chat], {"n": self.next, "mine": mine, "text": text, "at": time.time(), **more}][-100:]

    def groups(self) -> None:
        agent.on_event({"ev": "groups", "list": [{"id": GROUP, "name": "Home sweet home", "size": 5 + len(self.joined), "ours": 4, "others": [[x] for x in self.joined]}]})

    def tell(self, **c) -> None:
        """What link/agent.mjs would do."""
        if c["cmd"] == "people":
            self.people, self.linked = set(c["people"]), c["groups"]
            self.groups()
        elif c["cmd"] == "groups":
            self.groups()
        elif c["cmd"] == "send" and not self.quiet:
            to = c.get("to", "owner")
            chat = "group" if c.get("jid") == GROUP else next((k for k, x in self.chats.items() if x["from"] == to and k != "group"), "")
            if chat == "group" and (GROUP not in self.linked or c.get("allowed") is not None and set(self.joined) - set(c["allowed"])):
                return
            if not chat:
                return  # someone whose phone isn't shown here
            file = {"file": c["name"], "mime": c["mime"], "data": c["file"]} if "file" in c else {}
            self.add(chat, False, c["text"], **file)
            threading.Timer(0.2, agent.on_event, ({"ev": "arrived", "id": c["id"]},)).start()

    def say(self, chat: str, text: str) -> str:
        """A message from one of the phones. Why it gets no answer, or ""."""
        x = self.chats[chat]
        self.add(chat, True, ("@Almirah " if chat == "group" else "") + text)
        if x["from"] not in self.people:
            return "No answer. Almirah ignores numbers that aren't in the vault, or that you blocked."
        if chat == "group" and (GROUP not in self.linked or agent._paused(GROUP)):
            return "No answer. Almirah is silent in this group until the admin approves it."
        agent.on_event({"ev": "command", "from": x["from"], "id": "demo", "text": text, **({"group": GROUP} if chat == "group" else {})})
        return ""


def before(who: dict[str, str]) -> None:
    """Some messages of the last days, so the page has something to show."""
    for ago, w, text in ((51, "owner", "list"), (30, who["mom"], "husband's health insurance"), (27, who["mom"], "what's for dinner"), (7, who["dad"], "my aadhaar number"), (3, "owner", "what's expiring?")):
        with agent.activity.message(w, text, time.time() - ago * 3600):
            n = len(vault.log())
            agent.run(who=w, text=text, group="", id="")
            for entry in vault.log()[:len(vault.log()) - n]:
                entry["at"] = int(time.time() - ago * 3600)


who = family()
phones = Phones(who)
agent._tell, agent.start, agent.linked, agent.state = phones.tell, lambda: None, lambda: True, "connected"
agent.desk.model = None        # the rules only, as if the model at home had nothing to add
main.papers.start = lambda: None
main.store.set_people("owner", ["15550100001@s.whatsapp.net"])
main.store.set_people("agent", ["15550100099@s.whatsapp.net"])
main.store.set_note("met", "1")
vault.link_group(GROUP, "Home sweet home", "family")
agent.send_people()
before(who)
agent.desk.given.clear()
agent.told_locked, phones.quiet = True, False


# The page: the real one, and /demo next to it
class Said(BaseModel):
    chat: str = Field(max_length=20)
    text: str = Field(min_length=1, max_length=500)


def chat_page():
    return FileResponse(HERE / "chat.html")


def chat_script():
    return FileResponse(HERE / "chat.js", media_type="text/javascript")


def phones_now():
    return {"passphrase": PASSPHRASE, "chats": {k: {**{x: v[x] for x in ("name", "about", "try")}, "said": phones.said[k]} for k, v in phones.chats.items()}, "joined": bool(phones.joined)}


def say(body: Said, request: Request):
    main.from_page(request)
    if body.chat not in phones.chats or not body.text.strip():
        raise HTTPException(400, "Write a message.")
    return {"why": phones.say(body.chat, body.text.strip())}


def join(request: Request):
    """Somebody who isn't in the vault joins the group."""
    main.from_page(request)
    phones.joined = phones.joined or ["neighbour@lid"]
    phones.groups()
    agent._new_group()
    return {"ok": True}


def admin(request: Request):
    """The admin's page, already signed in."""
    if not vault.is_open():
        return RedirectResponse("/vault")
    r = RedirectResponse("/vault")
    main.door.visit(main.door.enter(request, r))
    return r


def state(request: Request):
    s = page_state(request)
    return s if s.get("here") else {**s, "phone": False}  # there is no phone to sign in with


def not_here():
    raise HTTPException(400, "This is the demo, so there is no WhatsApp or AI to connect. Everything else works.")


page_state = next(r.endpoint for r in main.page.routes if r.path == "/api/vault")
app.router.routes[:0] = [
    APIRoute("/", chat_page), APIRoute("/demo.js", chat_script), APIRoute("/demo/phones", phones_now), APIRoute("/demo/say", say, methods=["POST"]),
    APIRoute("/demo/join", join, methods=["POST"]), APIRoute("/demo/admin", admin), APIRoute("/api/vault", state),
    *(APIRoute("/api/vault/" + x, not_here, methods=["POST"]) for x in ("settings", "settings/test", "whatsapp", "claim"))]


@app.middleware("http")
async def plain(request: Request, call_next):
    """The demo has no certificate, and Safari keeps no "secure" cookie then. Only this computer can open it."""
    r = await call_next(request)
    if "set-cookie" in r.headers:
        r.headers["set-cookie"] = r.headers["set-cookie"].replace("; Secure", "")
    return r


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("DEMO_PORT", "8500"))
    print(f"\n  The Almirah demo: http://localhost:{port}\n  The passphrase of its vault: {PASSPHRASE}\n  Everyone in it is invented. Press Ctrl+C to stop.\n", flush=True)
    uvicorn.run(app, host="0.0.0.0" if os.environ.get("IN_DOCKER") else "127.0.0.1", port=port, log_level="warning")
