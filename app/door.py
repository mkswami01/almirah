"""Who may use the page. There are two ways in:

- your phone: the page shows a code, and you send it to the agent from your own WhatsApp number.
- the passphrase, which also opens the vault. It always works, also when WhatsApp doesn't.

Before there is a vault, whoever has the setup code may make one. It is only printed where the program was started, so
somebody else on the network can't be first."""
import collections
import hmac
import re
import secrets
import threading
import time

COOKIE = "vault_session"
HOURS, IDLE, CODE_LASTS = 12, 900, 180
LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
SIGN_IN = "Sign in to Almirah: "
CODE = re.compile(r"sign in to almirah:? *([a-z0-9]{4}-[a-z0-9]{4})", re.I)
SIGN_OUT = re.compile(r"(sign|log) ?out[.! ]*", re.I)


def new_code() -> str:
    x = "".join(secrets.choice(LETTERS) for _ in range(8))
    return f"{x[:4]}-{x[4:]}"


def device(request) -> str:
    """Such as "Safari on an iPhone (192.168.1.20)"."""
    agent = request.headers.get("user-agent", "")
    browser = next((n for k, n in (("Edg", "Edge"), ("Firefox", "Firefox"), ("Chrome", "Chrome"), ("CriOS", "Chrome"), ("Safari", "Safari")) if k in agent), "A browser")
    on = next((n for k, n in (("iPhone", "an iPhone"), ("iPad", "an iPad"), ("Android", "an Android phone"), ("Mac OS", "a Mac"), ("Windows", "a Windows PC"), ("Linux", "a Linux computer")) if k in agent), "")
    return browser + (f" on {on}" if on else "") + (f" ({request.client.host})" if request.client else "")


class Door:
    def __init__(self, vault):
        self.vault, self.lock = vault, threading.RLock()
        self.sessions: dict[str, float] = {}
        self.visits: dict[str, float] = {}  # sessions that may see the vault, and when they last did something
        self.waiting: collections.OrderedDict = collections.OrderedDict()  # code: a browser that waits for your phone
        self.wrong: collections.deque = collections.deque(maxlen=5)
        self.setup = new_code()

    def key(self, request) -> str:
        return request.cookies.get(COOKIE, "")

    def signed_in(self, request) -> bool:
        return self.sessions.get(self.key(request), 0) > time.time()

    def here(self, request) -> bool:
        return self.signed_in(request) and self.vault.is_open() and time.time() - self.visits.get(self.key(request), 0) < IDLE

    def visit(self, key: str) -> None:
        self.visits[key] = time.time()

    def enter(self, request, response) -> str:
        """Sign this browser in. Always a new session, never one the browser came with."""
        now = time.time()
        with self.lock:
            for old in [k for k, until in self.sessions.items() if until < now or k == self.key(request)]:
                del self.sessions[old]
                self.visits.pop(old, None)
            token = secrets.token_urlsafe(32)
            self.sessions[token] = now + HOURS * 3600
        response.set_cookie(COOKIE, token, max_age=HOURS * 3600, httponly=True, secure=True, samesite="strict")
        return token

    def leave(self, request) -> None:
        with self.lock:
            self.sessions.pop(self.key(request), None)
            self.visits.pop(self.key(request), None)

    def everyone_out(self, but: str = "") -> None:
        """but: the browser that may stay."""
        with self.lock:
            for k in [k for k in self.sessions if k != but]:
                del self.sessions[k]
                self.visits.pop(k, None)
            self.waiting.clear()

    def set_up(self, code: str) -> str:
        """"", or what is wrong."""
        with self.lock:
            if self.vault.exists():
                return "There is already a vault."
            if len(self.wrong) == 5 and time.time() - self.wrong[0] < 300:
                return "Too many wrong codes. Wait five minutes."
            plain = re.sub(r"[^A-Z0-9]", "", code.upper())
            if not hmac.compare_digest(plain, self.setup.replace("-", "")):
                self.wrong.append(time.time())
                return "That code isn't right. It is where you started Almirah."
            self.wrong.clear()
            return ""

    # Your phone
    def knock(self, who: str) -> dict:
        """A code for the phone, and a ticket only this browser has. The code alone lets nobody in."""
        with self.lock:
            now = time.time()
            for old in [c for c, w in self.waiting.items() if w["until"] < now]:
                del self.waiting[old]
            while len(self.waiting) >= 20:
                self.waiting.popitem(last=False)
            code, ticket = new_code(), secrets.token_urlsafe(32)
            self.waiting[code] = {"ticket": ticket, "until": now + CODE_LASTS, "who": who, "yes": False}
            return {"code": code, "ticket": ticket}

    def came(self, code: str) -> str:
        """The owner sent this code. Which browser is let in, or "" if the code is no longer good."""
        with self.lock:
            w = self.waiting.get(code.upper())
            if not w or w["yes"] or w["until"] < time.time():
                return ""
            w["yes"] = True
            return w["who"]

    def collect(self, ticket: str) -> str:
        """"yes" once, "wait", or "gone"."""
        with self.lock:
            for code, w in self.waiting.items():
                if hmac.compare_digest(w["ticket"].encode(), ticket.encode()):
                    if w["until"] < time.time():
                        return "gone"
                    if not w["yes"]:
                        return "wait"
                    del self.waiting[code]
                    return "yes"
            return "gone"
