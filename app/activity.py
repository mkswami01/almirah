"""What the agent did with each message, step by step.

Two records, both kept for seven days:
- activity.bin, encrypted with the vault's key: the message, each step and the reply, for the
  Activity page. Document numbers are never written, and nothing is written while the vault is locked
  except which steps ran.
- steps.log, readable: only step names, counts, times and the words in SAFE. Never a name, a
  title or anything anyone wrote, so it can be shown to whoever is fixing a problem."""
import contextlib
import datetime as dt
import os
import re
import secrets
import threading
import time
from contextvars import ContextVar
from pathlib import Path

DAYS = 7
MOST = 1000
SAFE = frozenset("""you family send choose list none unknown expiry_date expiring_soon list_documents not_documents
send_file send_number other yes no number name
sent asked answered not_found not_understood locked error nothing
""".split())
LABELS = {"sender": "Checked who sent it", "open_question": "Checked the last question", "vault": "Checked the vault", "rules": "Rules",
          "claude": "Cloud AI, to plan", "match": "Looked in the vault for it", "model": "Local model", "check": "Checked access again",
          "confirm": "Asked to confirm", "which": "Showed a list", "send": "Got it from the vault", "not_found": "Didn't find it",
          "reply": "Replied", "error": "Something went wrong"}
# Anything that could be a document's number: five or more digits, also with gaps, or letters mixed with four digits.
DIGITS, WORD = re.compile(r"\+?\d(?:[ \-.]?\d){4,}"), re.compile(r"[\w/]{6,}")
DATE = re.compile(r"\d{4}-\d\d-\d\d|\d{1,2}[/.-]\d{1,2}[/.-]\d{4}")
_message: ContextVar = ContextVar("message", default=None)
_step: ContextVar = ContextVar("step", default=None)


def mask(text: str) -> str:
    # Whole codes first, so "R5170368" doesn't leave its "R" behind.
    text = WORD.sub(lambda m: "•••" if sum(c.isdigit() for c in m[0]) >= 4 and not DATE.fullmatch(m[0]) else m[0], text[:4000])
    return DIGITS.sub(lambda m: m[0] if DATE.fullmatch(m[0]) else "•••", text)


def note(detail: str = "", **facts) -> None:
    """Say more about the step that is running. detail is private; facts go in the readable log."""
    if s := _step.get():
        if detail:
            s["detail"] = "\n".join(x for x in (s["detail"], mask(detail)[:600]) if x)
        s["facts"] |= {k: _plain(v) for k, v in facts.items()}


@contextlib.contextmanager
def step(code: str):
    """One step of the message being worked on. graph.py puts every node of the graph in one."""
    m, start = _message.get(), time.time()
    if m is None:
        yield
        return
    s = {"code": code, "after": 0.0, "detail": "", "facts": {}}
    m["steps"].append(s)
    was = _step.set(s)
    try:
        yield
    except BaseException as e:
        note(kind=type(e))
        raise
    finally:
        _step.reset(was)
        s["after"] = round(time.time() - m["at"], 1)
        if time.time() - start >= 1:
            s["facts"]["seconds"] = round(time.time() - start, 1)


def _plain(v):
    if isinstance(v, bool) or isinstance(v, int):
        return v
    if isinstance(v, float):
        return round(v, 1)
    if isinstance(v, type):
        return v.__name__
    return v if v in SAFE else "?"


class Activity:
    def __init__(self, vault, folder: Path):
        self.vault, self.log = vault, folder / "steps.log"
        self.lock = threading.Lock()
        self.waiting: list[dict] = []  # from while the vault was locked: steps only
        self.next = 0.0

    def message(self, who: str, text: str, at: float = 0):
        """with activity.message(...): everything noted in between belongs to this message."""
        return _Message(self, {"id": secrets.token_hex(3), "at": at or time.time(), "who": who, "text": mask(text)[:600], "steps": []})

    def finish(self, m: dict) -> None:
        m["took"] = round(time.time() - m["at"], 1)
        m["outcome"] = _outcome(m["steps"])
        try:
            self._write_log(m)
            with self.lock:
                if self.vault.is_open():
                    self._save([m])
                else:
                    self.waiting = [*self.waiting, _bare(m)][-200:]
        except Exception as e:  # keeping notes must never stop an answer
            print("Activity could not be saved:", type(e).__name__)

    def _save(self, new: list[dict]) -> None:
        start = time.time() - DAYS * 86400
        everything = [*(self.vault.get("activity") or []), *self.waiting, *new]
        self.vault.put("activity", [m for m in sorted(everything, key=lambda m: m["at"]) if m["at"] > start][-MOST:])
        self.waiting = []

    def _write_log(self, m: dict) -> None:
        steps = " | ".join(" ".join([s["code"], f"+{s['after']}s", *(f"{k}={v}" for k, v in s["facts"].items())]) for s in m["steps"])
        who = "you" if m["who"] == "owner" else "family"
        fd = os.open(self.log, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "a") as f:
            f.write(f"{dt.datetime.fromtimestamp(m['at']):%Y-%m-%d %H:%M:%S} {m['id']} {who} {m['outcome']} {m['took']}s | {steps}\n")

    def entries(self) -> list[dict]:
        """The newest first, for the page."""
        with self.lock:
            if self.waiting:
                self._save([])
            start = time.time() - DAYS * 86400
            return [m for m in reversed(self.vault.get("activity") or []) if m["at"] > start]

    def clear(self) -> None:
        with self.lock:
            self.waiting = []
            self.vault.put("activity", [])

    def tick(self) -> None:
        """Once an hour, forget what is older than seven days."""
        if time.time() < self.next:
            return
        self.next = time.time() + 3600
        old = time.time() - DAYS * 86400
        with self.lock:
            self.waiting = [m for m in self.waiting if m["at"] > old]
            if self.vault.is_open():
                self._save([])
            else:
                self.vault.drop_if_older("activity", old)  # everything in it is older still
            if self.log.exists():
                first = f"{dt.datetime.fromtimestamp(old):%Y-%m-%d %H:%M:%S}"
                lines = self.log.read_text().splitlines(True)
                if lines and lines[0] < first:
                    new = self.log.with_name("steps.new")
                    fd = os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                    with os.fdopen(fd, "w") as f:
                        f.writelines(x for x in lines if x >= first)
                    os.replace(new, self.log)


def failed(kind: type) -> None:
    with step("error"):
        note(kind=kind)


class _Message:
    def __init__(self, activity: Activity, m: dict):
        self.activity, self.m = activity, m

    def __enter__(self):
        self.was = _message.set(self.m)

    def __exit__(self, kind, *_):
        if kind:
            failed(kind)
        _message.reset(self.was)
        self.activity.finish(self.m)


def _bare(m: dict) -> dict:
    return {**m, "text": "", "steps": [{**s, "detail": ""} for s in m["steps"]]}


def _outcome(steps: list[dict]) -> str:
    codes = {s["code"] for s in steps}
    if "error" in codes:
        return "error"
    if any(s["facts"].get("locked") is True for s in steps):
        return "locked"
    return next((s["facts"]["outcome"] for s in reversed(steps) if "outcome" in s["facts"]), "nothing")
