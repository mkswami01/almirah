"""Expiry dates the owner confirmed: reminders on WhatsApp, and answers to "what's expiring?"."""
import datetime as dt
import re
import time

import asking
from vault import Locked, Vault, VaultError

EXPIRE = re.compile(r"\b(expir\w*|valid(ity)?( till| until| upto)?|renewals?)\b", re.I)
SKIP = set("""what whats which when does do did is are any anything soon next in the this coming upcoming year month months
week weeks days date dates list show me tell of documents document docs all about to going will be there""".split())


def early(d: dict) -> int:
    """How many days before it expires to renew it."""
    return 180 if any("passport" in x.lower() for x in [d["title"], *d["words"]]) else 30


def day(value: str) -> str:
    d = dt.date.fromisoformat(value)
    return f"{d:%b} {d.day}, {d.year}"


def left(value: str, today: dt.date) -> str:
    n = (dt.date.fromisoformat(value) - today).days
    if n < 0:
        return "expired"
    return "today" if n == 0 else "tomorrow" if n == 1 else f"in {n} days" if n < 60 else f"in {n // 30} months" if n < 700 else f"in {n // 365} years"


def whose(d: dict, people: list[dict]) -> str:
    """As the owner calls them: "Dad's passport"."""
    p = next(x for x in people if x["id"] == d["person"])
    me = next((x["id"] for x in people if x["me"]), "")
    called = "My" if p["me"] else (p["calls"].get(me) or [p["name"].split()[0]])[0]
    called = re.sub(r"^my ", "", called, flags=re.I) if not p["me"] else called
    return called if p["me"] else called[:1].upper() + called[1:] + "'s"


class Expiry:
    def __init__(self, vault: Vault, agent):
        self.vault, self.agent, self.next = vault, agent, 0.0

    def tick(self, now: dt.datetime | None = None) -> None:
        if time.time() < self.next or not self.vault.is_open():
            return
        self.next = time.time() + 30
        now = now or dt.datetime.now()
        try:
            if now.hour >= 8 and self.agent.ready() and self.agent.state == "connected":
                self._tell(now.date())
        except (Locked, VaultError, StopIteration):
            pass  # locked or changed meanwhile; the next round sees it

    def _tell(self, today: dt.date) -> None:
        people, lines = self.vault.people(), []
        for d in sorted(self.vault.docs(), key=lambda d: d["expiry"]):
            if not d["expiry"]:
                continue
            n = (dt.date.fromisoformat(d["expiry"]) - today).days
            due = [x for x in {early(d), 30, 7, 0} if n <= x and x not in d["told"]]
            if due:
                lines.append(f"• {whose(d, people)} {d['title']}: " + (f"expired on {day(d['expiry'])}" if n < 0 else f"{day(d['expiry'])} ({left(d['expiry'], today)})"))
                self.vault.set_told(d["id"], d["expiry"], due)
        if lines:
            self.agent.say("⏳ *Expiring*\n" + "\n".join(lines[:25]))


def answer(text: str, asker: str, people: list[dict], docs: list[dict], today: dt.date | None = None) -> str | None:
    """"what's expiring?", "when does dad's passport expire?". None if it's about something else, or not clear."""
    if not EXPIRE.search(text):
        return None
    if not (rest := subject(text)):
        return overview(people, docs, today)
    found = asking.ask(rest, asker, people, docs)
    if not found["clear"] or not asking.sure(found) or not found["docs"]:
        return None
    return dates_of(people, found["docs"], today)


def _line(d: dict, people: list[dict]) -> str:
    return f"{next(p['name'] for p in people if p['id'] == d['person'])}: {d['title']}"


def _unread(d: dict) -> bool:
    return bool(not d["expiry"] and (d["found"] or d["files"] and not d["read"]))


def dates_of(people: list[dict], docs: list[dict], today: dt.date | None = None) -> str:
    """When these documents expire."""
    today, out = today or dt.date.today(), []
    for d in sorted(docs, key=lambda d: d["expiry"] or "9"):
        if not d["expiry"]:
            out.append(f"{_line(d, people)}: " + ("the date hasn't been checked yet" if _unread(d) else "no expiry date"))
        elif d["expiry"] < today.isoformat():
            out.append(f"{_line(d, people)}: expired {day(d['expiry'])}")
        else:
            out.append(f"{_line(d, people)}: expires {day(d['expiry'])} ({left(d['expiry'], today)})")
    return "\n".join(out[:25])


def overview(people: list[dict], docs: list[dict], today: dt.date | None = None) -> str:
    """Everything with a date, the soonest first."""
    today = today or dt.date.today()
    out = [f"• {_line(d, people)}: {day(d['expiry'])} ({left(d['expiry'], today)})"
           for d in sorted((d for d in docs if d["expiry"]), key=lambda d: d["expiry"])[:25]]
    text = "*Expiry dates*\n" + "\n".join(out) if out else "No expiry dates saved yet."
    if n := sum(map(_unread, docs)):
        text += f"\n\n{n} document{'s' if n > 1 else ''} not checked yet."
    return text


def subject(text: str) -> str:
    """The message without the words about expiring: "when does dad's passport expire" is "dad's passport"."""
    text = EXPIRE.sub(" ", text.replace("’", "'"))
    return " ".join(w for w in text.split() if (bare := re.sub(r"[^\w']", "", w.lower())) and not bare.isdigit()
                    and bare.replace("'", "") not in SKIP)
