"""Works out which document a message is asking for. Plain rules, no model.

If anything is unclear it answers with a list to choose from. It never guesses.
What the rules don't understand goes to the model in finding.py."""
import re
import unicodedata

KIN = """mom mum mummy mommy mother mama amma maa dad daddy father papa appa nanna baba brother bro sister sis son daughter
wife husband spouse uncle aunt aunty auntie grandpa grandma grandfather grandmother grandson granddaughter nephew niece
cousin law anna akka thatha paati friend""".split()
NUMBER = {"number", "no", "num", "numbers", "digits"}
FILE = {"card", "copy", "pdf", "photo", "picture", "image", "scan", "file", "document", "doc", "cards", "copies"}
PLAIN = NUMBER | FILE
DOCS = {"documents", "docs", "document", "files", "list", "vault", "folder", "papers", "paperwork", "everything"}
FILLER = set("""a an the please pls plz kindly send share give show get me us can could would will you u i we need want have
of for in is what whats s to and also both hi hello hey now urgent urgently quickly asap thanks thank dear up see it
find driver driver's fetch pull tell do does did you're i'm im am looking where there any all if are be just now details info out quick got""".replace("'", "").split())
MY = {"my", "mine", "our"}


def tokens(text: str) -> list[tuple[str, bool]]:
    """Words, and whether each was a possessive ("dad's"). Keeps marks that belong to letters in Indian scripts."""
    text = unicodedata.normalize("NFKC", text).lower().replace("’", "'").replace("‘", "'")
    words, word = [], ""
    for c in text + " ":
        if unicodedata.category(c)[0] in "LNM" or c == "'" or c in "\u200c\u200d":
            word += c
        elif word:
            owned = word.endswith("'s") or word.endswith("s'")
            word = (word[:-2] if word.endswith("'s") else word).replace("'", "")
            if word:
                words.append((word, owned))
            word = ""
    return words


def sound(word: str) -> str:
    """The same for the usual ways of writing an Indian name or word in English: Shivaswami, Sivaswamy."""
    if not re.fullmatch(r"[a-z]+", word):
        return word
    for a, b in (("ee", "i"), ("oo", "u"), ("ph", "f"), ("w", "v"), ("y", "i"), ("z", "s")):
        word = word.replace(a, b)
    word = re.sub(r"(?<=[bcdgjkpst])h", "", word)
    word = re.sub(r"(?<=[aeiou])h(?=[^aeiou]|$)", "", word)
    return re.sub(r"(.)\1+", r"\1", word)


def _close(a: str, b: str) -> bool:
    """One letter wrong, missing or extra, in a word of five letters or more."""
    if a == b:
        return True
    if min(len(a), len(b)) < 5 or abs(len(a) - len(b)) > 1:
        return False
    i = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    return a[i + 1:] == b[i + 1:] or a[i:] == b[i + 1:] or a[i + 1:] == b[i:] or a[i:i + 2] == b[i:i + 2][::-1] and a[i + 2:] == b[i + 2:]


def _phrase(text: str) -> list[str]:
    return [sound(w) for w, _ in tokens(text)]


def _is(said: list[str], name: list[str]) -> bool:
    """Also "dads" for "dad's"."""
    return said == name or said[:-1] == name[:-1] and said[-1:] == [name[-1] + "s"]


def _names_for(p: dict, asker: str) -> list[list[str]]:
    first = p["name"].split()[0]
    return [x for x in map(_phrase, [p["name"], first, *p["names"], *p["calls"].get(asker, [])]) if x]


def _doc_words(d: dict, names: set[str] = frozenset()) -> list[list[str]]:
    """The words that tell this document apart: "Mom's Aadhaar card" is just "aadhaar". names: its person's."""
    out = []
    for text in [d["title"], *d["words"]]:
        words = [re.sub(r"^e(?=aa?dh)|(?<=\w{3})(card|copy|pdf)$", "", w) for w, _ in tokens(text)]
        words = ["aadhaar" if w == "uidai" else w for w in words if len(w) > 1] or words
        words = [w for w in words if sound(w) not in names and sound(w.removesuffix("s")) not in names] or words
        out.append([sound(w) for w in ([w for w in words if w not in PLAIN | FILLER] or words)])
    return [x for x in out if x]


def ask(text: str, asker: str, people: list[dict], docs: list[dict]) -> dict:
    """What the message wants:
    {"do": "send", "docs": [...], "number": bool, "file": bool}
    {"do": "choose", "docs": [...], "why": ...}      show these and wait for a number
    {"do": "list", "docs": [...]}                    all of them
    {"do": "none", "why": ...}                       nothing like that here
    {"do": "unknown"}                                not about documents
    "clear" is True when every word was understood."""
    words = tokens(text)
    keys = [sound(w) for w, _ in words]
    used = [False] * len(words)

    # Who: the longest name that fits, at every place in the message.
    who: list[set[str]] = []
    i = 0
    while i < len(keys):
        best, size = set(), 0
        for p in people:
            for name in _names_for(p, asker):
                if _is(keys[i:i + len(name)], name) and len(name) >= size:
                    best = (best if len(name) == size else set()) | {p["id"]}
                    size = len(name)
        if best:
            who.append(best)
            used[i:i + size] = [True] * size
            i += size
        else:
            i += 1

    # What: the documents with the most words in the message.
    called = {p["id"]: {w for name in _names_for(p, asker) for w in name} for p in people}
    phrases = {d["id"]: _doc_words(d, called.get(d["person"], set())) for d in docs}
    scores, hit = {}, {}
    for d in docs:
        for phrase in phrases[d["id"]]:
            found = [next((j for j, k in enumerate(keys) if not used[j] and _close(k, w)), None) for w in phrase]
            places = {j for j in found if j is not None}
            score = (len(places), len(places) == len(phrase))
            if places and score > scores.get(d["id"], (0, False)):
                scores[d["id"]], hit[d["id"]] = score, places
    # Best for each person, so "Aadhaar front" of one isn't lost to a plain "Aadhaar" of another.
    asked = set().union(*who) if who else set()
    pool = [d for d in docs if d["id"] in scores and d["person"] in asked] or [d for d in docs if d["id"] in scores]
    most = max((scores[d["id"]][0] for d in pool), default=0)
    best: dict = {}
    for d in pool:
        if scores[d["id"]][0] == most:
            best[d["person"]] = max(best.get(d["person"], (0, False)), scores[d["id"]])
    kinds = [d for d in pool if scores[d["id"]] == best.get(d["person"])]
    top = min((scores[d["id"]] for d in kinds), default=None)
    for d in kinds:
        for j in hit[d["id"]]:
            used[j] = True

    # "passport and insurance": the second one, which the best match above leaves out.
    more = [d for d in docs if d not in kinds and any(
        all(any(not used[j] and _close(k, w) for j, k in enumerate(keys)) for w in phrase) for phrase in phrases[d["id"]])] if kinds else []

    plain = [w for w, _ in words]
    left = [j for j, w in enumerate(plain) if not used[j] and w not in PLAIN | FILLER | DOCS | MY]
    stranger = next((plain[j] for j in left if words[j][1] or plain[j] in KIN or plain[j].removesuffix("s") in KIN), "")
    mine = any(w in MY for w in plain)
    clear = not left
    if not stranger and mine and not who:
        # "my wife's passport", "my ramesh passport": the word after "my" is someone we don't know
        after = next((j + 1 for j, w in enumerate(plain) if w in MY), 0)
        if after in left and not kinds:
            stranger = plain[after]
        elif after not in left:
            who = [{asker}]
    # "my retirement papers" can only be the asker's; "my wife's" or "my uncle" is someone else.
    after_my = next((j + 1 for j, w in enumerate(plain) if w in MY), 0)
    relative = after_my < len(words) and (words[after_my][1] and plain[after_my] not in FILLER or plain[after_my].removesuffix("s") in KIN)
    wants = {"number": bool(NUMBER & set(plain)), "file": bool(FILE & set(plain)), "clear": clear, "named": bool(kinds), "missing": False,
             "who": sorted(set().union(*who)) if who else [asker] if mine and not relative else []}
    unsure = any(len(w) > 1 for w in who)
    ids = set().union(*who) if who else set()

    if kinds:
        if stranger:
            return {"do": "choose", "docs": kinds, "why": f"I don't know who “{stranger}” is.", **wants, "missing": True}
        if more and (both := [d for d in kinds + more if not ids or d["person"] in ids]) and len(both) > 1:
            return {"do": "choose", "docs": both, "why": "Which ones? You can pick more than one.", **wants, "clear": clear or bool(ids)}
        if ids:
            theirs = [d for d in kinds if d["person"] in ids]
            if not theirs:
                other = [d for d in docs if d["person"] in ids]
                name = ", ".join(p["name"] for p in people if p["id"] in ids)
                return {"do": "choose" if other else "none", "docs": other, "why": f"That isn't in the vault for {name}.", **wants, "missing": True}
            each = max(sum(d["person"] == p for d in theirs) for p in ids)
            if unsure or each > 1 or (not top[1] and not clear):
                return {"do": "choose", "docs": theirs, "why": "", **wants}
            return {"do": "send", "docs": theirs, "why": "", **wants}
        if len(kinds) == 1 and clear:
            return {"do": "send", "docs": kinds, "why": "", **wants}
        return {"do": "choose", "docs": kinds, "why": "", **wants}
    if ids and not stranger:
        theirs = [d for d in docs if d["person"] in ids]
        if set(plain) & DOCS and clear:
            return {"do": "list", "docs": theirs, "why": "", **wants}
        name = ", ".join(p["name"] for p in people if p["id"] in ids)
        if clear and not PLAIN & set(plain):
            return {"do": "list", "docs": theirs, "why": "", "only_name": True, **wants}
        return {"do": "choose" if theirs else "none", "docs": theirs, "why": f"I don't see that in the vault for {name}.", **wants, "missing": True}
    if set(plain) & DOCS and clear:
        return {"do": "list", "docs": docs, "why": "", **wants}
    return {"do": "unknown", "docs": [], "why": "", **wants}


def sure(found: dict) -> bool:
    """The rules understood it, so the model isn't needed."""
    if found["do"] in ("unknown", "none") or found["missing"]:
        return False
    return found["do"] == "send" or found["clear"]


def picks(text: str, most: int) -> list[int] | None:
    """"2", "1 and 3", "all": which of the listed ones."""
    if re.fullmatch(r"\s*(all|both)[\s.!]*", text, re.I) and most <= 5:
        return list(range(most))
    if not re.fullmatch(r"\s*#?\d{1,3}((\s*(,|and|&)\s*|\s+)\d{1,3}){0,4}[\s.)!]*", text, re.I):
        return None
    return [int(n) - 1 for n in dict.fromkeys(re.findall(r"\d+", text))]
