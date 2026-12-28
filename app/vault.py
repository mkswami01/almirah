"""The family vault: documents and numbers, encrypted on this computer.

Everything is locked with one random key, and that key is locked with your
passphrase. The passphrase is never stored: without it nobody can open the vault,
not even from the disk or a backup. After a restart it stays locked until you
enter it on the page.

private/vault/  vault.json    the key, locked with the passphrase
                catalog.bin   people, document names, numbers and the log, encrypted
                files/        one encrypted file per document
                activity.bin  what the agent did lately, encrypted (activity.py); not in backups
                numbers.json  phone numbers allowed to ask (needed while locked)"""
import datetime as dt
import json
import os
import re
import secrets
import shutil
import threading
import time
import zipfile
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

COST = {"n": 2**17, "r": 8, "p": 1}  # 128 MB and a good part of a second for every guess
MAX_FILE = 15 * 1024 * 1024
MAX_BACKUP = 2 * 1024**3
KINDS = {b"%PDF-": ("application/pdf", "pdf"), b"\xff\xd8\xff": ("image/jpeg", "jpg"),
         b"\x89PNG\r\n\x1a\n": ("image/png", "png")}
FILE_ID = re.compile(r"[0-9a-f]{32}")
LOG = 1000


def NEW_DOC() -> dict:
    """expiry: confirmed by the owner. found: what the model read, until it is confirmed. read: the files it
    has read. told: which warnings were sent.
    kind: one of planner.KINDS if the owner chose it, else empty and worked out from the title."""
    return {"kind": "", "expiry": "", "found": None, "read": [], "told": []}


class VaultError(Exception):
    """The message can be shown to the user."""


class Locked(VaultError):
    def __init__(self):
        super().__init__("The vault is locked.")


def _write(path: Path, data: bytes) -> None:
    """Replace a file in one step, so a power cut can't leave half of it."""
    new = path.with_name(path.name + ".new")
    fd = os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(new, path)
    folder = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(folder)
    finally:
        os.close(folder)


def _seal(key: bytes, data: bytes, label: str) -> bytes:
    nonce = secrets.token_bytes(12)
    return nonce + AESGCM(key).encrypt(nonce, data, label.encode())


def _open(key: bytes, data: bytes, label: str) -> bytes:
    return AESGCM(key).decrypt(data[:12], data[12:], label.encode())


def _wrap(passphrase: str, key: bytes) -> bytes:
    if len(passphrase) < 12:
        raise VaultError("Use at least 12 characters. Four or five random words work well.")
    salt = secrets.token_bytes(16)
    lock = Scrypt(salt=salt, length=32, **COST).derive(passphrase.encode())
    return json.dumps({"version": 1, **COST, "salt": salt.hex(), "key": _seal(lock, key, "key").hex()}).encode()


def _unwrap(passphrase: str, header: bytes) -> bytes:
    try:
        h = json.loads(header)
        if {k: h[k] for k in COST} != COST:
            raise VaultError("This vault was made by a different version.")
        lock = Scrypt(salt=bytes.fromhex(h["salt"]), length=32, **COST).derive(passphrase.encode())
        return _open(lock, bytes.fromhex(h["key"]), "key")
    except InvalidTag:
        raise VaultError("That passphrase isn't right.") from None
    except (ValueError, KeyError, TypeError):
        raise VaultError("The vault file is damaged.") from None


class Vault:
    def __init__(self, folder: Path):
        self.folder, self.files = folder, folder / "files"
        self.header, self.catalog, self.allowed = folder / "vault.json", folder / "catalog.bin", folder / "numbers.json"
        self.places = folder / "groups.json"
        self.lock = threading.RLock()
        self._key: bytes | None = None
        self._data: dict = {}

    # Opening and locking
    def exists(self) -> bool:
        return self.header.exists()

    def is_open(self) -> bool:
        return self._key is not None

    def create(self, passphrase: str) -> None:
        with self.lock:
            if self.exists():
                raise VaultError("There is already a vault.")
            key = secrets.token_bytes(32)
            header = _wrap(passphrase, key)
            self.files.mkdir(parents=True, mode=0o700, exist_ok=True)
            self.folder.chmod(0o700)
            self._key = key
            self._data = {"families": {"family": "Family"}, "people": [], "docs": [], "log": [], "backup": 0}
            self._save()
            _write(self.header, header)

    def unlock(self, passphrase: str) -> None:
        with self.lock:
            if not self.exists():
                raise VaultError("There is no vault yet.")
            key = _unwrap(passphrase, self.header.read_bytes())
            if self._key:
                return  # already open; the passphrase was still checked
            try:
                self._data = json.loads(_open(key, self.catalog.read_bytes(), "catalog"))
            except (InvalidTag, OSError, ValueError):
                raise VaultError("The vault's list is damaged. Restore a backup.") from None
            self._key = key
            if "families" not in self._data:  # made before there could be more than one
                self._data["families"] = {"family": "Family"}
                for p in self._data["people"]:
                    p["families"] = [p.pop("group")]
                for d in self._data["docs"]:
                    d.pop("group", None)
            for d in self._data["docs"]:  # added later: what was read, and the expiry date
                for k, v in NEW_DOC().items():
                    d.setdefault(k, v)
            self._sweep()

    def close(self) -> None:
        with self.lock:
            self._key, self._data = None, {}

    def change_passphrase(self, old: str, new: str) -> None:
        with self.lock:
            _write(self.header, _wrap(new, _unwrap(old, self.header.read_bytes())))

    def _need(self) -> bytes:
        if not self._key:
            raise Locked()
        return self._key

    def _save(self) -> None:
        _write(self.catalog, _seal(self._need(), json.dumps(self._data).encode(), "catalog"))

    # Other encrypted lists, such as "activity"
    def put(self, name: str, value) -> None:
        with self.lock:
            _write(self.folder / f"{name}.bin", _seal(self._need(), json.dumps(value).encode(), name))

    def get(self, name: str):
        """None if there is none, or it belongs to another vault."""
        with self.lock:
            key = self._need()
            try:
                return json.loads(_open(key, (self.folder / f"{name}.bin").read_bytes(), name))
            except (InvalidTag, OSError, ValueError):
                return None

    def drop_if_older(self, name: str, than: float) -> None:
        with self.lock:
            f = self.folder / f"{name}.bin"
            if f.exists() and f.stat().st_mtime < than:
                f.unlink()

    def _sweep(self) -> None:
        """Delete files no document points to, such as after a power cut."""
        known = {f["id"] for d in self._data["docs"] for f in d["files"]}
        for f in self.files.iterdir():
            if f.name not in known:
                f.unlink()

    # Families. People see the documents of everyone they share a family with, and nothing of
    # anyone else, not even that they are here. The owner sees everything.
    def families(self) -> dict[str, str]:
        with self.lock:
            self._need()
            return dict(self._data["families"])

    def save_family(self, id: str | None, name: str) -> str:
        name = " ".join(name.split())
        if not name:
            raise VaultError("Enter a name for the family.")
        with self.lock:
            families = self.families()
            if id is not None and id not in families:
                _missing("family")
            if any(k != id and v.lower() == name.lower() for k, v in families.items()):
                raise VaultError("There is already a family with that name.")
            id = id or secrets.token_hex(8)
            self._data["families"][id] = name
            self._save()
            return id

    def drop_family(self, id: str) -> None:
        with self.lock:
            if id not in self.families():
                _missing("family")
            if any(id in p["families"] for p in self._data["people"]):
                raise VaultError("Move everyone out of this family first.")
            if len(self._data["families"]) == 1:
                raise VaultError("Keep at least one family.")
            del self._data["families"][id]
            self._data["groups"] = {k: g for k, g in self.groups().items() if g["family"] != id}
            self._save()
            self._save_groups()

    # WhatsApp groups. Everyone in one sees the answers, so each is linked to one family, and only that
    # family's documents can be sent there, whoever asks.
    def groups(self) -> dict[str, dict]:
        """{the group's WhatsApp id: {"name", "family", "others"}}. others: who may read along though they aren't in the vault."""
        with self.lock:
            self._need()
            return json.loads(json.dumps(self._data.get("groups", {})))

    def link_group(self, id: str, name: str, family: str, others: list[str] = ()) -> None:
        """family: "" stops answering there. others: the WhatsApp ids of those in it who aren't in the vault, as you approved them."""
        with self.lock:
            groups = self.groups()
            groups.pop(id, None)
            if family:
                if family not in self._data["families"]:
                    _missing("family")
                groups[id] = {"name": name, "family": family, "others": sorted(others)}
            self._data["groups"] = groups
            self._save()
            self._save_groups()

    def _save_groups(self) -> None:
        if self.groups() or self.places.exists():
            _write(self.places, json.dumps(list(self.groups())).encode())

    def group_ids(self) -> list[str]:
        """The linked groups. Readable while locked, like the numbers."""
        try:
            return json.loads(self.places.read_bytes())
        except FileNotFoundError:
            return []

    # People. "me" is the owner. calls = what each person who texts calls this one.
    def people(self, viewer: str | None = None) -> list[dict]:
        """Everyone, or those one person may know about."""
        with self.lock:
            self._need()
            people = json.loads(json.dumps(self._data["people"]))
            if viewer is None:
                return people
            who = self._find("people", viewer)
            return [p for p in people if who["me"] or p["id"] == viewer or set(p["families"]) & set(who["families"])]

    def person(self, id: str) -> dict:
        return next((p for p in self.people() if p["id"] == id), None) or _missing("person")

    def save_person(self, id: str | None, name: str, names: list[str], number: str, me: bool = False,
                    families: list[str] | None = None) -> str:
        """names: other names for this person that anyone may use. families: None leaves them as they are."""
        number = re.sub(r"[\s().+-]", "", number)
        if number and not re.fullmatch(r"[1-9]\d{7,14}", number):
            raise VaultError("Write the number with its country code, like +91 98765 43210.")
        name = " ".join(name.split())
        if not name:
            raise VaultError("Enter a name.")
        with self.lock:
            self._need()
            people = self._data["people"]
            if any(p["id"] != id and (me and p["me"]) for p in people):
                raise VaultError("You are already in the vault.")
            if number and any(p["id"] != id and p["number"] == number for p in people):
                raise VaultError("Someone else already has that number.")
            known = self._data["families"]
            p = {"id": secrets.token_hex(8), "me": me, "calls": {}, "blocked": False} if id is None else self._find("people", id)
            if families is None:
                families = p.get("families") or (list(known) if len(known) == 1 else [])
            if any(f not in known for f in families):
                _missing("family")
            if not families and not p["me"]:
                raise VaultError("Choose a family for this person.")
            if id is None:
                people.append(p)
            p.update(name=name, names=_names(names), number="" if p["me"] else number, families=list(dict.fromkeys(families)))
            self._save()
            self._save_numbers()
            return p["id"]

    def set_calls(self, id: str, calls: dict[str, list[str]]) -> None:
        with self.lock:
            p = self._find("people", id)
            known = {x["id"] for x in self._data["people"]}
            p["calls"] = {k: _names(v) for k, v in calls.items() if k in known and k != id and _names(v)}
            self._save()

    def block(self, id: str, on: bool) -> None:
        with self.lock:
            self._find("people", id)["blocked"] = on
            self._save()
            self._save_numbers()

    def drop_person(self, id: str) -> None:
        with self.lock:
            self._find("people", id)
            if any(d["person"] == id for d in self._data["docs"]):
                raise VaultError("Delete this person's documents first.")
            self._data["people"] = [p for p in self._data["people"] if p["id"] != id]
            for p in self._data["people"]:
                p["calls"].pop(id, None)
            self._save()
            self._save_numbers()

    def _save_numbers(self) -> None:
        _write(self.allowed, json.dumps({p["id"]: p["number"] for p in self._data["people"]
                                         if p["number"] and not p["blocked"]}).encode())

    def numbers(self) -> dict[str, str]:
        """Who may ask, by person. Readable while locked, so a request can be told so."""
        try:
            return json.loads(self.allowed.read_bytes())
        except FileNotFoundError:
            return {}

    # Documents
    def docs(self, viewer: str | None = None) -> list[dict]:
        """All documents, or those one person may see."""
        with self.lock:
            self._need()
            docs = json.loads(json.dumps(self._data["docs"]))
            if viewer is None:
                return docs
            who = self._find("people", viewer)
            if who["blocked"]:
                return []
            seen = {p["id"] for p in self.people(viewer)}
            return [d for d in docs if d["person"] in seen]

    def save_doc(self, id: str | None, person: str, title: str, words: list[str], number: str,
                 expiry: str | None = None, kind: str | None = None) -> str:
        """expiry, kind: None leaves it as it is."""
        title = " ".join(title.split())
        if not title:
            raise VaultError("Enter what the document is, like Aadhaar card.")
        with self.lock:
            self._find("people", person)
            if id is None:
                d = {"id": secrets.token_hex(8), "files": [], **NEW_DOC()}
                self._data["docs"].append(d)
            else:
                d = self._find("docs", id)
            d.update(person=person, title=title, words=_names(words), number=number.strip())
            if kind is not None:
                d["kind"] = kind
            if expiry is not None:
                self._set_expiry(d, expiry)
                if (d["found"] or {}).get("error"):
                    d["found"] = None  # filled in by hand
            self._save()
            return d["id"]

    def drop_doc(self, id: str) -> None:
        with self.lock:
            d = self._find("docs", id)
            self._data["docs"].remove(d)
            self._save()
            for f in d["files"]:
                (self.files / f["id"]).unlink(missing_ok=True)

    def add_file(self, doc: str, data: bytes) -> None:
        if len(data) > MAX_FILE:
            raise VaultError("That file is too big. The most is 15 MB.")
        kind = next((v for k, v in KINDS.items() if data.startswith(k)), None)
        if not kind:
            raise VaultError("Use a PDF, JPG or PNG file.")
        with self.lock:
            d = self._find("docs", doc)
            if len(d["files"]) >= 10:
                raise VaultError("A document can have 10 files at most.")
            id = secrets.token_hex(16)
            _write(self.files / id, _seal(self._need(), data, "file " + id))
            d["files"].append({"id": id, "mime": kind[0], "end": kind[1], "size": len(data)})
            self._save()

    def drop_file(self, doc: str, file: str) -> None:
        with self.lock:
            d = self._find("docs", doc)
            if not FILE_ID.fullmatch(file) or not any(f["id"] == file for f in d["files"]):
                _missing("file")
            d["files"] = [f for f in d["files"] if f["id"] != file]
            self._save()
            (self.files / file).unlink(missing_ok=True)

    def read_file(self, doc: str, file: str) -> bytes:
        with self.lock:
            f = next((f for f in self._find("docs", doc)["files"] if f["id"] == file), None) or _missing("file")
            try:
                return _open(self._need(), (self.files / f["id"]).read_bytes(), "file " + f["id"])
            except (InvalidTag, OSError):
                raise VaultError("That file is damaged. Restore a backup.") from None

    # What the model read (papers.py) and expiry dates (expiry.py)
    def to_read(self) -> dict | None:
        """The next document with files the model hasn't seen."""
        with self.lock:
            if not self._key:
                return None
            return next((json.loads(json.dumps(d)) for d in self._data["docs"]
                         if d["files"] and not {f["id"] for f in d["files"]} <= set(d["read"])), None)

    def save_found(self, id: str, files: list[str], found: dict) -> None:
        with self.lock:
            self._need()
            d = next((d for d in self._data["docs"] if d["id"] == id), None)
            if d:  # it may have been deleted meanwhile
                d.update(read=files, found=found)
                self._save()

    def read_again(self, id: str) -> None:
        with self.lock:
            self._find("docs", id).update(read=[], found=None)
            self._save()

    def confirm(self, id: str, number: str, expiry: str) -> None:
        with self.lock:
            d = self._find("docs", id)
            self._set_expiry(d, expiry)
            d.update(number=number.strip(), found=None)
            self._save()

    @staticmethod
    def _set_expiry(d: dict, expiry: str) -> None:
        try:
            if expiry and not 1990 <= dt.date.fromisoformat(expiry).year <= 2100:
                raise ValueError
        except ValueError:
            raise VaultError("Check the expiry date.") from None
        if expiry != d["expiry"]:
            d.update(expiry=expiry, told=[])

    def set_told(self, id: str, expiry: str, days: list[int]) -> None:
        with self.lock:
            d = self._find("docs", id)
            if d["expiry"] == expiry:
                d["told"] = sorted({*d["told"], *days})
                self._save()

    def _find(self, table: str, id: str) -> dict:
        self._need()
        return next((x for x in self._data[table] if x["id"] == id), None) or _missing("person" if table == "people" else "document")

    # Who got what
    def note(self, who: str, what: str) -> None:
        with self.lock:
            self._need()
            self._data["log"] = (self._data["log"] + [{"at": int(time.time()), "who": who, "what": what}])[-LOG:]
            self._save()

    def log(self) -> list[dict]:
        with self.lock:
            self._need()
            return self._data["log"][::-1]

    # Backups are the encrypted files as they are, so they need the same passphrase.
    def backup(self, target: Path) -> None:
        with self.lock:
            self._data["backup"] = int(time.time())
            self._save()
            fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "wb") as f, zipfile.ZipFile(f, "w", zipfile.ZIP_STORED) as z:
                z.write(self.header, "vault.json")
                z.write(self.catalog, "catalog.bin")
                for d in self._data["docs"]:
                    for x in d["files"]:
                        z.write(self.files / x["id"], "files/" + x["id"])

    def backed_up(self) -> int:
        with self.lock:
            self._need()
            return self._data["backup"]

    def restore(self, source: Path, passphrase: str) -> None:
        """Only into an empty place: a backup never replaces a vault that is in use."""
        with self.lock:
            if self.exists():
                raise VaultError("There is already a vault.")
            new = self.folder.with_name(self.folder.name + ".new")
            shutil.rmtree(new, ignore_errors=True)
            (new / "files").mkdir(parents=True, mode=0o700)
            try:
                with zipfile.ZipFile(source) as z:
                    infos = z.infolist()
                    if sum(i.file_size for i in infos) > MAX_BACKUP:
                        raise VaultError("That backup is too big.")
                    for i in infos:
                        if i.filename not in ("vault.json", "catalog.bin") and not re.fullmatch(r"files/[0-9a-f]{32}", i.filename):
                            raise VaultError("That isn't a vault backup.")
                        _write(new / i.filename, z.read(i))
                other = Vault(new)
                other.unlock(passphrase)
                for d in other.docs():
                    for f in d["files"]:
                        other.read_file(d["id"], f["id"])
                other._save_numbers()
                other._save_groups()
            except (zipfile.BadZipFile, OSError):
                shutil.rmtree(new, ignore_errors=True)
                raise VaultError("That isn't a vault backup.") from None
            except VaultError:
                shutil.rmtree(new, ignore_errors=True)
                raise
            shutil.rmtree(self.folder, ignore_errors=True)
            os.replace(new, self.folder)
            self._key, self._data = other._key, other._data


def _names(names: list[str]) -> list[str]:
    return list(dict.fromkeys(n for n in (" ".join(x.split()) for x in names) if n))


def _missing(what: str):
    raise VaultError(f"That {what} isn't in the vault any more.")
