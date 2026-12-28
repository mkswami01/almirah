"""Understands a vault question the plain rules (asking.py) can't, with the model on this computer.

The model only fills in a form. It gets the names and document titles that this person may
see, never a number, a date or a file, and it can't send anything: desk.py checks its
choice, asks "did you mean...?" and does the rest."""
import asking

SYSTEM = """A family keeps documents in a private vault. Decide what one WhatsApp message asks for.

want:
- send: they want one or more documents or their numbers, or name one without saying more.
- expiry_date: they ask when a document expires, is valid until, or is due.
- expiring_soon: they ask in general what is expiring or needs renewing.
- list_documents: they ask what documents there are, or for everything of someone.
- not_documents: anything else, such as shopping, to-dos, reminders, appointments, calls, payments, chat or thanks, even if it mentions a document.

docs: the numbers of the documents they mean, from the list. Match the right person first, then the kind of document, whatever its title. "My" and "me" always mean the person writing, never anyone else. Messages may mix English with Hindi, Telugu or Tamil. If the list has no such document for that person, leave docs empty. Never give another person's document instead."""
WANTS = ["send", "expiry_date", "expiring_soon", "list_documents", "not_documents"]
MOST = 200  # letters of a message the model gets
WORDS = {asking.sound(w) for w in """aadhaar aadhar adhar pan passport visa oci licence license licenses dl rc registration insurance policy
pension certificate certificates deed ration voter epic id ids card cards document documents docs papers paperwork proof mediclaim
will agreement prescription report reports expire expires expired expiring expiry renew renewal valid validity vault""".split()}


def _form(most: int) -> dict:
    return {"type": "object", "required": ["person", "want", "docs"], "additionalProperties": False, "properties": {
        "person": {"type": "string", "maxLength": 40}, "want": {"enum": WANTS},
        "docs": {"type": "array", "maxItems": 10, "items": {"type": "integer", "minimum": 1, "maximum": most}}}}


def understand(model, text: str, asker: str, people: list[dict], docs: list[dict]) -> dict:
    """{"want": ..., "docs": [ids]}. people and docs must already be only what the asker may see."""
    order, lines = [], []
    for p in people:
        also = list(dict.fromkeys([*p["calls"].get(asker, []), *p["names"]]))
        lines.append(p["name"] + (f" ({', '.join(also)})" if also else "") + (" - the person writing (me, my)" if p["id"] == asker else "") + ":")
        for d in docs:
            if d["person"] == p["id"]:
                order.append(d["id"])
                lines.append(f"  {len(order)}. {d['title']}" + (f" ({', '.join(d['words'])})" if d["words"] else ""))
    if not order:
        return {"want": "not_documents", "docs": []}
    r = model.ask(SYSTEM, "Documents:\n" + "\n".join(lines) + f"\n\nMessage: {' '.join(text.split())[:MOST]}", _form(len(order)), 120)
    return {"want": r["want"], "docs": list(dict.fromkeys(order[n - 1] for n in r["docs"] if 0 < n <= len(order)))}
