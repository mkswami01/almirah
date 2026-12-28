"""Almirah, the family vault: its web page, the agent on WhatsApp, and what runs in the background.

Start it with ../run.sh."""
import contextlib
import os
import threading
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse

import vault_page
from agent import Agent
from door import Door
from expiry import Expiry
from local_model import LocalModel
from papers import Papers
from settings import Settings
from store import Store
from vault import Vault

HERE = Path(__file__).parent
PRIVATE = Path(os.environ.get("VAULT_PRIVATE") or HERE.parent / "private")
PRIVATE.mkdir(mode=0o700, exist_ok=True)
MOST = 200_000  # bytes in a request that isn't a file. Files have their own limits, and are only read from someone signed in.
FILES = ("/api/vault/file", "/api/vault/restore")


@contextlib.asynccontextmanager
async def running(_):
    if not vault.exists():
        print(f"\n  Your setup code is {door.setup}\n  Enter it on the page. Only someone who sees this can set Almirah up.\n")
    if agent.linked():
        agent.start()
    threading.Thread(target=_watch, daemon=True).start()
    papers.start()
    yield


app = FastAPI(lifespan=running, docs_url=None, redoc_url=None, openapi_url=None)
store = Store(PRIVATE / "agent.db")
vault = Vault(PRIVATE / "vault")
door, settings = Door(vault), Settings(vault)
LocalModel.own = settings.own
agent = Agent(PRIVATE / "agent", store, vault, door, settings)
papers = Papers(vault, agent.tell_owner)
expiry = Expiry(vault, agent)


def _watch() -> None:
    jobs = (("The agent's chores", agent.tidy), ("Tidying the activity", agent.activity.tick), ("Expiry dates", expiry.tick))
    while True:
        for name, job in jobs:
            try:
                job()
            except Exception as e:  # never what it was about
                print(f"{name} failed:", type(e).__name__)
        time.sleep(5)


def from_page(request: Request) -> None:
    """Other websites can't add this header, so they can't send requests here."""
    if request.headers.get("x-family-vault") != "1":
        raise HTTPException(403, "Use the page.")


@app.middleware("http")
async def protect(request: Request, call_next):
    size = request.headers.get("content-length", "")
    if request.url.path not in FILES and ("transfer-encoding" in request.headers or size and (not size.isdecimal() or int(size) > MOST)):
        response = JSONResponse({"detail": "That is too much at once."}, 413)
    else:
        response = await call_next(request)
    response.headers.update({
        "Cache-Control": "no-store", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; script-src 'self'; "
                                   "connect-src 'self'; img-src data:; form-action 'none'; base-uri 'none'; "
                                   "frame-ancestors 'none'"})
    return response


@app.get("/")
def front():
    return RedirectResponse("/vault")


page = vault_page.make(vault, store, agent, papers, door, settings, from_page)
app.include_router(page)
