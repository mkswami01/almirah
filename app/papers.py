"""Reads the vault's documents with the model on this computer: the number and the expiry date.

It runs a second copy of the model that can see pictures (they share the 2.6 GB of weights),
one document at a time, and pauses it while the agent is busy. What it finds waits on the vault
page until the owner confirms it. Pictures go only to 127.0.0.1, or to a model of your own at home
if you chose one on the Settings page, and are never written to disk."""
import base64
import datetime as dt
import io
import json
import re
import signal
import subprocess
import threading
import time
import urllib.error
import urllib.request

import services
from local_model import HOME, LocalModel, ModelError, server, weights

PORT = 8096
SIDE = 1500    # pixels; larger is slower and no better
PAGES = 4      # at most, per document
KINDS = ["passport", "Aadhaar", "PAN", "driving licence", "insurance", "other"]

ASK = """Read this document photo. Copy exactly what is printed; never guess. Leave a field empty if it isn't there.
kind: what document it is.
country: the country it is from. Use clues such as the address, currency, state, phone numbers and languages. Use unknown only if there are none.
name: the person it belongs to.
number: the document's own number (Aadhaar, PAN, passport, licence or policy number).
expiry_printed: the date this document itself stops being valid, exactly as printed. For a period, only its end. Not the issue date, birth date or a previous policy's date. Empty if none is printed.
code_lines: on a passport, the two lines of letters and < at the bottom. Otherwise empty."""


def _s(most: int) -> dict:
    return {"type": "string", "maxLength": most}


FORM = {"type": "object", "additionalProperties": False,
        "required": ["kind", "country", "name", "number", "expiry_printed", "code_lines"],
        "properties": {"kind": {"enum": KINDS}, "country": {"enum": ["India", "USA", "other", "unknown"]}, "name": _s(90),
                       "number": _s(60), "expiry_printed": _s(60), "code_lines": _s(200)}}


class Unreadable(Exception):
    """The message can be shown to the user."""


class Stopped(Exception):
    pass


# Pictures

def pages(data: bytes, mime: str, most: int = PAGES) -> list[bytes]:
    """JPEG pictures of a file's first pages, the right way up and not too large."""
    from PIL import Image, ImageOps
    Image.MAX_IMAGE_PIXELS = 120_000_000
    if mime != "application/pdf":
        raw = [data]
    else:
        raw = []
        for n in range(1, most + 1):
            try:
                r = subprocess.run(["pdftoppm", "-jpeg", "-f", str(n), "-l", str(n), "-scale-to", str(SIDE), "-"],
                                   input=data, capture_output=True, timeout=60)
            except subprocess.TimeoutExpired:  # or it would be tried for ever, and nothing after it would be read
                raise Unreadable("This PDF takes too long to open. Fill in the details yourself.") from None
            if b"password" in r.stderr.lower():
                raise Unreadable("This PDF is protected with a password, so I can't read it. Fill in the details yourself.")
            if not r.stdout:
                break
            raw.append(r.stdout)
    out = []
    try:
        for one in raw:
            with Image.open(io.BytesIO(one)) as i:
                i = ImageOps.exif_transpose(i).convert("RGB")
                i.thumbnail((SIDE, SIDE))
                b = io.BytesIO()
                i.save(b, "JPEG", quality=90)
                out.append(b.getvalue())
    except Exception:
        raise Unreadable("I can't open this file. Fill in the details yourself.") from None
    if not out:
        raise Unreadable("I can't open this file. Fill in the details yourself.")
    return out


# Checking what the model says. It copies; everything below is ordinary code.

MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()


def _date(y: int, m: int, d: int) -> dt.date | None:
    try:
        return dt.date(y + 2000 if y < 100 else y, m, d)
    except ValueError:
        return None


def expiry(printed: str, country: str) -> tuple[str, bool]:
    """The last date in the text as YYYY-MM-DD, and whether day and month could be swapped."""
    found = []
    for m in re.finditer(r"(?<!\d)(\d{4})[-/. ](\d{1,2})[-/. ](\d{1,2})(?!\d)"
                         r"|(?<!\d)(\d{1,2})\s?[-/. ]\s?(\d{1,2})\s?[-/. ]\s?(\d{4}|\d{2})(?!\d)"
                         r"|(?<!\d)(\d{1,2})(?:st|nd|rd|th)?[-/ .]*([a-z]{3})[a-z]*[-/ .,]*(\d{4}|\d{2})(?!\d)"
                         r"|([a-z]{3})[a-z]*[ .]*(\d{1,2})(?:st|nd|rd|th)?[ ,]+(\d{4})", printed, re.I):
        g = m.groups()
        if g[0]:
            found.append((_date(int(g[0]), int(g[1]), int(g[2])), False))
        elif g[3]:
            a, b, y = int(g[3]), int(g[4]), int(g[5])
            day_first, month_first = _date(y, b, a), _date(y, a, b)
            if day_first and month_first and a != b and country not in ("India", "USA"):
                found.append((day_first, True))
            else:
                found.append(((month_first or day_first) if country == "USA" else (day_first or month_first), False))
        else:
            d, name, y = (g[6], g[7], g[8]) if g[6] else (g[10], g[9], g[11])
            if name.lower() in MONTHS:
                found.append((_date(int(y), MONTHS.index(name.lower()) + 1, int(d)), False))
    found = [f for f in found if f[0]]
    if not found:
        return "", False
    day, unsure = max(found)
    return day.isoformat(), unsure


def _check_digit(text: str) -> str:
    value = lambda c: 0 if c == "<" else int(c) if c.isdigit() else ord(c) - 55
    return str(sum(value(c) * (7, 3, 1)[i % 3] for i, c in enumerate(text)) % 10)


def passport_code(lines: str) -> tuple[str, str]:
    """Number and expiry from the second code line, each only if its check digit fits."""
    for line in re.split(r"\s+", lines.upper()):
        m = re.match(r"([A-Z0-9<]{9})(\d)([A-Z<]{3})(\d{6})(\d)[MFX<](\d{6})(\d)", line)
        if m:
            number = m[1].rstrip("<") if _check_digit(m[1]) == m[2] else ""
            day = _date(2000 + int(m[6][:2]), int(m[6][2:4]), int(m[6][4:])) if _check_digit(m[6]) == m[7] else None
            return number, day.isoformat() if day else ""
    return "", ""


_D = [[(a + b) % 5 if a < 5 and b < 5 else 5 + (a + b) % 5 if a < 5 else 5 + (a - b) % 5 if b < 5 else (a - b) % 5
       for b in range(10)] for a in range(10)]
_P = [list(range(10)), [1, 5, 7, 6, 2, 8, 3, 0, 9, 4]]
while len(_P) < 8:
    _P.append([_P[-1][_P[1][i]] for i in range(10)])


def aadhaar_fits(number: str) -> bool:
    """The last digit of an Aadhaar number is a check on the others."""
    n = re.sub(r"\D", "", number)
    c = 0
    for i, x in enumerate(reversed(n)):
        c = _D[c][_P[i % 8][int(x)]]
    return len(n) == 12 and c == 0


def understand(r: dict) -> dict:
    """What to show on the page: number, expiry, and in "note" what to look at."""
    number, printed = r["number"].strip(), r["expiry_printed"].strip()
    day, unsure = expiry(printed, r["country"])
    notes, checked = [], False
    if unsure:
        notes.append(f"The date is printed as {printed}. I can't tell which part is the month, so choose the date yourself.")
        day = ""
    if r["kind"] == "passport":
        code_number, code_day = passport_code(r["code_lines"])
        if code_day and (unsure or not day):
            day, notes = code_day, []
        same = lambda a, b: re.sub(r"\W", "", a).upper() == re.sub(r"\W", "", b).upper()
        checked = bool(code_number and code_day) and same(code_number, number) and code_day == day
        if not checked:
            notes.append("The code at the bottom of the passport doesn't confirm this, so compare it with the document.")
    elif r["kind"] == "Aadhaar" and number:
        checked = aadhaar_fits(number)
        if not checked:
            notes.append("This isn't a valid Aadhaar number, so at least one digit is wrong or hidden.")
    elif r["kind"] == "PAN" and number and not re.fullmatch(r"[A-Z]{5}\d{4}[A-Z]", number.replace(" ", "")):
        notes.append("This isn't how a PAN number looks, so compare it with the document.")
    return {"kind": r["kind"], "name": r["name"].strip(), "number": number, "expiry": day, "printed": printed,
            "checked": checked, "note": " ".join(notes)}


def together(pages_: list[dict]) -> dict:
    """One answer from the front, the back and any more pages."""
    out = dict(pages_[0])
    for p in pages_[1:]:
        if not out["number"] and p["number"]:
            out |= {k: p[k] for k in ("number", "checked", "kind")}
        if not out["expiry"] and not out["printed"] and (p["expiry"] or p["printed"]):
            out |= {k: p[k] for k in ("expiry", "printed")}
            out["note"] = f"{out['note']} {p['note']}".strip()
        out["name"] = out["name"] or p["name"]
    return out


def _complete(p: dict) -> bool:
    return bool(p["number"] and (p["expiry"] or p["printed"] or p["kind"] in ("Aadhaar", "PAN")))


# The model

class Eyes:
    """The model with pictures. go_on() is asked twice a second; False stops at once."""

    def __init__(self, go_on, own: dict | None = None):
        self.go_on, self.process = go_on, None
        self.own = LocalModel.own() if own is None else own  # a model of your own at home

    def __enter__(self):
        if self.own:
            return self
        program, eyes = server(), next(HOME.glob("pictures/mmproj*.gguf"), None)
        if not program or not weights() or not eyes:
            raise ModelError("The local model can't read pictures yet.")
        self.process = subprocess.Popen(
            # Started from a thread that never ends, which --pdeathsig depends on.
            ["setpriv", "--pdeathsig", "KILL", "prlimit", "--core=0", "nice", "-n", "19", str(program), "-m", str(weights()),
             "--mmproj", str(eyes), "--host", "127.0.0.1", "--port", str(PORT), "-t", "2", "-c", "6144", "-np", "1",
             "--cache-ram", "0", "--no-slots", "--jinja", "--offline"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(240):
                if self.process.poll() is not None:
                    raise ModelError("The local model could not start.")
                try:
                    urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=2).close()
                    return self
                except (urllib.error.URLError, OSError):
                    time.sleep(0.5)
            raise ModelError("The local model took too long to start.")
        except BaseException:
            self.__exit__()
            raise

    def __exit__(self, *_):
        if self.process:
            self.process.kill()  # it has nothing to save, and this also works while paused
            self.process.wait()

    def look(self, picture: bytes) -> dict:
        shown = {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(picture).decode()}}
        body = json.dumps({
            "messages": [{"role": "user", "content": [shown, {"type": "text", "text": ASK}]}],
            "temperature": 0, "max_tokens": 400, "chat_template_kwargs": {"enable_thinking": False},
            "response_format": {"type": "json_schema", "json_schema": {"name": "found", "schema": FORM}}}).encode()
        out: dict = {}

        def work():
            try:
                if self.own:
                    out["answer"] = services.ask("openai", self.own["url"], self.own["model"], "", ASK, [shown], FORM, 1800, home=True)
                    return
                request = urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/chat/completions", body, {"Content-Type": "application/json"})
                with urllib.request.urlopen(request) as r:
                    out["answer"] = json.loads(json.load(r)["choices"][0]["message"]["content"])
            except Exception as e:
                out["error"] = e
        t = threading.Thread(target=work, daemon=True)
        t.start()
        paused, ran = False, 0.0
        while t.is_alive():
            if not self.go_on():
                raise Stopped
            busy = LocalModel.users > 0 and not self.own  # your own computer sorts that out itself
            if busy != paused:
                self.process.send_signal(signal.SIGSTOP if busy else signal.SIGCONT)
                paused = busy
            t.join(0.5)
            ran += 0 if paused else 0.5
            if ran > 1800:
                raise ModelError("Reading took too long.")
        if "answer" not in out:
            raise ModelError(str(out["error"]) if isinstance(out["error"], services.ServiceError) else "The local model could not read this.")
        if not all(isinstance(out["answer"].get(k), str) for k in FORM["required"]):
            raise ModelError("It didn't fill in the form. Try another model.")
        return out["answer"]


def try_out(own: dict) -> bool:
    """Can your own model read a document? It gets a made-up one."""
    from PIL import Image, ImageDraw, ImageFont
    picture, out, end = Image.new("RGB", (900, 420), "white"), io.BytesIO(), time.time() + 180
    ImageDraw.Draw(picture).multiline_text((50, 50), "REPUBLIC OF INDIA\nPASSPORT\nName: ARUN TEST\nPassport No. Z4817263\nDate of expiry: 14/03/2031",
                                           "black", ImageFont.load_default(40), spacing=18)
    picture.save(out, "JPEG", quality=92)
    with Eyes(lambda: time.time() < end, own) as eyes:
        try:
            read = eyes.look(out.getvalue())
        except Stopped:
            raise ModelError("It took longer than three minutes to read a small picture.") from None
    return re.sub(r"\W", "", read["number"]) == "Z4817263" and "2031" in read["expiry_printed"]


class Papers:
    """Reads new documents in the background while the vault is open."""

    def __init__(self, vault, tell_owner):
        self.vault, self.tell_owner = vault, tell_owner
        self.now, self.failed, self.read = "", {}, 0

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self) -> None:
        while True:
            try:
                self.once()
            except Stopped:
                pass
            except Exception as e:  # never log what a document says
                print("Reading documents failed:", type(e).__name__)
                time.sleep(300)
            self.now = ""
            time.sleep(10)

    def once(self) -> None:
        """Read everything that is waiting."""
        if not self.vault.to_read():
            return
        with Eyes(self.vault.is_open) as eyes:
            while d := self.vault.to_read():
                self.now = d["id"]
                files = [f["id"] for f in d["files"]]
                try:
                    found = self._read(eyes, d)
                except Unreadable as e:
                    found = {"error": str(e)}
                except ModelError:
                    self.failed[d["id"]] = self.failed.get(d["id"], 0) + 1
                    if self.failed[d["id"]] < 2:
                        raise  # start the model afresh and try once more
                    del self.failed[d["id"]]
                    found = {"error": "I couldn't read this one. Fill in the details yourself, or let me try again."}
                if not self.vault.is_open():
                    raise Stopped
                self.vault.save_found(d["id"], files, found)
                self.read += 1
        self.now = ""
        if self.read:
            n, self.read = self.read, 0
            self.tell_owner(f"📄 I've read {n} document{'s' if n > 1 else ''}. Please check what I found on the vault page.")

    def _read(self, eyes: Eyes, d: dict) -> dict:
        seen, wrong = [], None
        for f in d["files"]:
            if len(seen) >= PAGES or seen and _complete(together(seen)):
                break
            try:
                for picture in pages(self.vault.read_file(d["id"], f["id"]), f["mime"], PAGES - len(seen)):
                    seen.append(understand(eyes.look(picture)))
                    if _complete(together(seen)):
                        break
            except Unreadable as e:
                wrong = e
        if not seen:
            raise wrong
        return together(seen)
