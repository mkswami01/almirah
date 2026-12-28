"""The page, at /vault. You get in with your phone or with the passphrase, see door.py. What could give the vault away
needs the passphrase again: another owner, and where messages go (the settings)."""
import ctypes
import re
import secrets
import sys
import time
from pathlib import Path
from urllib.parse import quote, unquote

import segno
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask

import door as entry
import planner
from activity import LABELS
from agent import CLAIM_LASTS
from local_model import ModelError
from papers import try_out
from planner import KINDS, kind_of
from services import ServiceError
from vault import MAX_BACKUP, MAX_FILE, Vault, VaultError

HERE = Path(__file__).parent
if sys.platform == "linux":  # other programs can't read this one's memory, and a crash leaves no copy of it
    ctypes.CDLL(None).prctl(4, 0, 0, 0, 0)  # PR_SET_DUMPABLE


class Secret(BaseModel):
    passphrase: str = Field(max_length=300)
    new: str = Field("", max_length=300)


class Person(BaseModel):
    id: str | None = None
    name: str = Field(max_length=80)
    names: list[str] = Field([], max_length=20)
    number: str = Field("", max_length=40)
    me: bool = False
    calls: dict[str, list[str]] = {}
    families: list[str] | None = Field(None, max_length=20)


class Family(BaseModel):
    id: str | None = None
    name: str = Field(max_length=40)


class Group(BaseModel):
    id: str = Field(max_length=100)
    family: str = Field("", max_length=40)


class Doc(BaseModel):
    id: str | None = None
    person: str
    title: str = Field(max_length=80)
    words: list[str] = Field([], max_length=20)
    kind: str | None = Field(None, max_length=30)
    number: str = Field("", max_length=200)
    expiry: str | None = Field(None, max_length=10)


class Confirmed(BaseModel):
    id: str
    number: str = Field("", max_length=200)
    expiry: str = Field("", max_length=10)


class Which(BaseModel):
    id: str
    file: str = ""
    on: bool = True


class Number(BaseModel):
    action: str = Field(pattern="^(login|logout)$")


class Code(BaseModel):
    code: str = Field(max_length=40)


class Ticket(BaseModel):
    ticket: str = Field(max_length=100)


class Choices(BaseModel):
    """See settings.py."""
    passphrase: str = Field("", max_length=300)
    mode: str = Field(pattern="^(local|hybrid)$")
    service: str = Field("claude", pattern="^(claude|openai|code)$")
    url: str = Field("", max_length=300)
    model: str = Field("", max_length=100)
    token: str = Field("", max_length=1000)
    family: bool = False
    own_url: str = Field("", max_length=300)
    own_model: str = Field("", max_length=100)

    def chosen(self) -> dict:
        return self.model_dump(exclude={"passphrase"})


def _scan(number: str, text: str) -> dict:
    """A message to the agent that only has to be sent: as a link, and to scan with a phone."""
    link = f"https://wa.me/{number}?text={quote(text)}"
    return {"link": link, "qr": segno.make(link, error="m").png_data_uri(scale=6, border=3)}


def make(vault: Vault, store, agent, papers, door, settings, from_page) -> APIRouter:
    wrong, trying = door.wrong, door.lock

    def session(request: Request) -> str:
        if not door.signed_in(request):
            raise HTTPException(401, "Sign in first.")
        return door.key(request)

    def opened(request: Request) -> None:
        key = session(request)
        if not door.here(request):
            raise HTTPException(423, "Sign in again.")
        door.visit(key)

    def guess(f, *args):
        """Try a passphrase, at most five wrong ones in five minutes."""
        with trying:
            if len(wrong) == 5 and time.time() - wrong[0] < 300:
                raise HTTPException(429, "Too many wrong passphrases. Wait five minutes.")
            try:
                f(*args)
            except VaultError as e:
                if "passphrase isn't right" in str(e):
                    wrong.append(time.time())
                raise HTTPException(400, str(e)) from None
            wrong.clear()

    def do(f, *args, **more):
        try:
            return f(*args, **more)
        except VaultError as e:
            raise HTTPException(400, str(e)) from None

    async def body(request: Request, most: int):
        size = 0
        async for part in request.stream():
            size += len(part)
            if size > most:
                raise HTTPException(413, "That file is too big." + (" The most is 15 MB." if most == MAX_FILE else ""))
            yield part

    page = APIRouter()
    HERE_TOO = [Depends(from_page), Depends(opened)]

    @page.get("/vault")
    def html():
        return FileResponse(HERE / "vault.html")

    @page.get("/vault.js")
    def script():
        return FileResponse(HERE / "vault.js")

    @page.get("/vault/activity")
    def activity_part():
        """Where it was before it became a part of the page."""
        return RedirectResponse("/vault#activity")

    @page.get("/api/vault/activity", dependencies=[Depends(opened)])
    def activity():
        names = {p["id"]: p["name"] for p in vault.people()}
        return {"messages": [{**m, "who": "You" if m["who"] == "owner" else names.get(m["who"], "Someone you removed"), "yours": m["who"] == "owner",
                              "steps": [{**x, "label": LABELS.get(x["code"], x["code"])} for x in m["steps"]]} for m in agent.activity.entries()]}

    @page.post("/api/vault/activity/clear", dependencies=HERE_TOO)
    def clear_activity():
        agent.activity.clear()
        return {"ok": True}

    @page.get("/api/vault")
    def state(request: Request):
        if not door.signed_in(request):
            return {"signed_in": False, "new": not vault.exists(), "open": vault.is_open(), "phone": by_phone()}
        store.set_note("page", re.sub(r"[^\w.:\[\]-]", "", request.headers.get("host", ""))[:100])
        s = {"signed_in": True, "exists": vault.exists(), "open": vault.is_open(), "here": door.here(request),
             "agent": agent.state, "phone": by_phone()}
        owner = store.people("owner")
        if s["here"]:
            s |= {"groups": groups(), "families": vault.families(), "people": vault.people(), "docs": [{**d, "is": kind_of(d)} for d in vault.docs()], "kinds": KINDS, "log": vault.log()[:50], "reading": papers.now, "backup": vault.backed_up(),
                  "whatsapp": {"qr": agent.qr if agent.state == "qr" else None, "met": store.note("met") == "1", "number": agent.number(), "problem": agent.claim_problem,
                               "me": next((i.split("@")[0] for i in owner if i.endswith("@s.whatsapp.net")), "")}, "settings": settings.shown()}
        return s

    def groups() -> list[dict]:
        """The groups the agent is in, and linked ones it has left."""
        linked, here = vault.groups(), {g["id"]: g for g in agent.groups}
        gone = [{"id": k, "name": g["name"], "size": 0, "strangers": 0} for k, g in linked.items() if k not in here]
        return sorted(({**{k: g[k] for k in ("id", "name", "size", "strangers")}, "family": linked.get(g["id"], {}).get("family", ""),
                        "joined": len(agent.newcomers(g))} for g in [*here.values(), *gone]), key=lambda g: g["name"].lower())

    # Getting in
    def by_phone() -> bool:
        return agent.state == "connected" and agent.ready() and bool(agent.number() and store.people("owner"))

    @page.post("/api/vault/setup", dependencies=[Depends(from_page)])
    def set_up(body: Code, request: Request, response: Response):
        if problem := door.set_up(body.code):
            raise HTTPException(403, problem)
        door.enter(request, response)
        return {"ok": True}

    @page.post("/api/vault/phone", dependencies=[Depends(from_page)])
    def phone(request: Request):
        if not by_phone():
            raise HTTPException(400, "The agent isn't connected right now. Use your passphrase.")
        x = door.knock(entry.device(request))
        return {"ticket": x["ticket"], "lasts": entry.CODE_LASTS, **_scan(agent.number(), entry.SIGN_IN + x["code"])}

    @page.post("/api/vault/phone/check", dependencies=[Depends(from_page)])
    def phone_check(body: Ticket, request: Request, response: Response):
        state = door.collect(body.ticket)
        if state == "yes":
            door.visit(door.enter(request, response))
        return {"state": state}

    @page.post("/api/vault/create", dependencies=[Depends(from_page)])
    def create(body: Secret, request: Request):
        key = session(request)
        do(vault.create, body.passphrase)
        door.visit(key)
        return {"ok": True}

    @page.post("/api/vault/open", dependencies=[Depends(from_page)])
    def unlock(body: Secret, request: Request, response: Response):
        guess(vault.unlock, body.passphrase)
        door.visit(door.enter(request, response))
        return {"ok": True}

    @page.post("/api/vault/lock", dependencies=[Depends(from_page), Depends(session)])
    def lock():
        vault.close()
        door.visits.clear()
        return {"ok": True}

    @page.post("/api/vault/leave", dependencies=[Depends(from_page)])
    def leave(request: Request, response: Response):
        door.leave(request)
        response.delete_cookie(entry.COOKIE)
        return {"ok": True}

    @page.post("/api/vault/passphrase", dependencies=HERE_TOO)
    def change(body: Secret, request: Request):
        guess(vault.change_passphrase, body.passphrase, body.new)
        door.everyone_out(but=door.key(request))  # whoever knew the old one
        return {"ok": True}

    @page.post("/api/vault/person", dependencies=HERE_TOO)
    def person(body: Person):
        digits = re.sub(r"\D", "", body.number)
        taken = {i.split("@")[0] for who in ("owner", "agent") for i in store.people(who)}
        if digits and not body.me and digits in taken:
            raise HTTPException(400, "That is your own number or the agent's.")
        id = do(vault.save_person, body.id, body.name, body.names, body.number, body.me, body.families)
        do(vault.set_calls, id, body.calls)
        agent.send_people()
        return {"id": id}

    @page.post("/api/vault/whatsapp", dependencies=HERE_TOO)
    def whatsapp(body: Number):
        if body.action == "logout":
            agent.logout()
        else:
            agent.start()
            agent.send_people()
        return {"ok": True}

    @page.post("/api/vault/claim", dependencies=HERE_TOO)
    def claim(body: Secret):
        """Your own number: whoever sends the code from their WhatsApp becomes the owner, who may see everything."""
        if agent.state != "connected" or not agent.number():
            raise HTTPException(400, "Connect the agent's number first.")
        if store.people("owner"):
            guess(vault.unlock, body.passphrase)
        return {"lasts": CLAIM_LASTS, **_scan(agent.number(), f"Connect me to Almirah: {agent.new_claim()}")}

    @page.get("/api/vault/hello", dependencies=[Depends(opened)])
    def hello():
        """After connecting again: the agent waits until you write first."""
        return _scan(agent.number(), "Hello") if agent.number() else {}

    # Settings
    @page.post("/api/vault/settings", dependencies=HERE_TOO)
    def save_settings(body: Choices):
        guess(vault.unlock, body.passphrase)
        do(settings.save, body.chosen())
        agent.planner.renew()
        return {"ok": True}

    @page.post("/api/vault/settings/test", dependencies=HERE_TOO)
    def test_settings(body: Choices, own: bool = False):
        """Only made-up text and a made-up picture are sent."""
        if not own and (body.mode != "hybrid"):
            raise HTTPException(400, "There is no service to test.")
        s = do(settings.checked, {**body.chosen(), **({"mode": "local"} if own else {})})
        if own and not s["own_url"]:
            raise HTTPException(400, "Enter the address of your own model.")
        start = time.time()
        try:
            good = try_out({"url": s["own_url"], "model": s["own_model"]}) if own else planner.try_out(s)
        except (ServiceError, ModelError) as e:
            raise HTTPException(400, str(e)) from None
        return {"good": good, "seconds": round(time.time() - start, 1)}

    @page.post("/api/vault/family", dependencies=HERE_TOO)
    def family(body: Family):
        return {"id": do(vault.save_family, body.id, body.name)}

    @page.post("/api/vault/family/delete", dependencies=HERE_TOO)
    def drop_family(body: Which):
        do(vault.drop_family, body.id)
        return {"ok": True}

    @page.post("/api/vault/groups", dependencies=HERE_TOO)
    def look():
        if agent.state != "connected":
            raise HTTPException(400, "The agent isn't connected right now.")
        agent.look()
        return {"ok": True}

    @page.post("/api/vault/group", dependencies=HERE_TOO)
    def group(body: Group):
        g = next((g for g in groups() if g["id"] == body.id), None)
        if not g:
            raise HTTPException(400, "The agent isn't in that group any more.")
        do(vault.link_group, body.id, g["name"], body.family, agent.others(body.id))
        agent.settled(body.id)
        agent.send_people()
        return {"ok": True}

    @page.post("/api/vault/block", dependencies=HERE_TOO)
    def block(body: Which):
        do(vault.block, body.id, body.on)
        agent.send_people()
        return {"ok": True}

    @page.post("/api/vault/person/delete", dependencies=HERE_TOO)
    def drop_person(body: Which):
        do(vault.drop_person, body.id)
        agent.send_people()
        return {"ok": True}

    @page.post("/api/vault/doc", dependencies=HERE_TOO)
    def doc(body: Doc):
        if body.kind and body.kind not in KINDS:
            raise HTTPException(400, "Choose a kind from the list.")
        return {"id": do(vault.save_doc, body.id, body.person, body.title, body.words, body.number, body.expiry, body.kind)}

    @page.post("/api/vault/confirm", dependencies=HERE_TOO)
    def confirm(body: Confirmed):
        do(vault.confirm, body.id, body.number, body.expiry)
        return {"ok": True}

    @page.post("/api/vault/read", dependencies=HERE_TOO)
    def read(body: Which):
        do(vault.read_again, body.id)
        return {"ok": True}

    @page.post("/api/vault/doc/delete", dependencies=HERE_TOO)
    def drop_doc(body: Which):
        do(vault.drop_doc, body.id)
        return {"ok": True}

    @page.post("/api/vault/file", dependencies=HERE_TOO)
    async def add_file(request: Request):
        data = b"".join([p async for p in body(request, MAX_FILE)])
        await run_in_threadpool(do, vault.add_file, request.headers.get("x-doc", ""), data)
        return {"ok": True}

    @page.post("/api/vault/file/delete", dependencies=HERE_TOO)
    def drop_file(body: Which):
        do(vault.drop_file, body.id, body.file)
        return {"ok": True}

    @page.get("/api/vault/file/{doc}/{file}", dependencies=[Depends(opened)])
    def get_file(doc: str, file: str):
        data = do(vault.read_file, doc, file)
        f = next(f for d in vault.docs() if d["id"] == doc for f in d["files"] if f["id"] == file)
        return Response(data, media_type=f["mime"], headers={"Content-Disposition": f'attachment; filename="document.{f["end"]}"'})

    @page.get("/api/vault/backup", dependencies=[Depends(opened)])
    def backup():
        file = vault.folder.with_name(f"backup-{secrets.token_hex(4)}.zip")
        do(vault.backup, file)
        return FileResponse(file, media_type="application/zip", filename=f"almirah-{time.strftime('%Y-%m-%d')}.zip",
                            background=BackgroundTask(file.unlink, missing_ok=True))

    @page.post("/api/vault/restore", dependencies=[Depends(from_page)])
    async def restore(request: Request):
        key = session(request)
        if vault.exists():
            raise HTTPException(400, "There is already a vault.")
        file = vault.folder.with_name(f"restore-{secrets.token_hex(4)}.zip")
        try:
            with open(file, "wb") as f:
                async for part in body(request, MAX_BACKUP):
                    f.write(part)
            await run_in_threadpool(guess, vault.restore, file, unquote(request.headers.get("x-passphrase", "")))
        finally:
            file.unlink(missing_ok=True)
        door.visit(key)
        agent.send_people()
        return {"ok": True}

    return page
