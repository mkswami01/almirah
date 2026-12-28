"""Talks to AI models over the network: a cloud service for messages, or a model of your own at home.

Two kinds of address are understood: Claude's (/v1/messages) and the one OpenAI made common (/chat/completions),
which many services and programs copy, such as Ollama. Every answer is a filled-in form, or a ServiceError."""
import http.client
import ipaddress
import json
import re
import socket
import urllib.error
import urllib.request
from urllib.parse import urlsplit

USUAL = {"claude": "https://api.anthropic.com", "openai": "https://api.openai.com/v1"}


class ServiceError(Exception):
    """The message can be shown to the user. It never has the token or what was sent in it."""


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None  # another address would get the token, or a document


def tidy(url: str) -> str:
    """The part before /chat/completions or /v1/messages, whichever way it was written."""
    url = url.strip().rstrip("/")
    return re.sub(r"/(chat/completions|v1/messages|messages)$", "", url)


def host(url: str) -> str:
    try:
        return urlsplit(url).hostname or ""
    except ValueError:
        return ""


def check(url: str, home: bool) -> None:
    """home: only an address on this computer or the home network will do. Otherwise it has to be encrypted."""
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        parts, port = None, None
    if not parts or parts.scheme not in ("http", "https") or not parts.hostname or parts.query or parts.fragment or parts.username or re.search(r"\s", url):
        raise ServiceError("Check the address. It should look like " + ("http://192.168.1.20:11434/v1." if home else "https://api.example.com/v1."))
    if not home:
        if parts.scheme != "https":
            raise ServiceError("Use an address that starts with https, so the token and the messages are encrypted.")
        return
    try:
        found = {ipaddress.ip_address(x[4][0].split("%")[0]) for x in socket.getaddrinfo(parts.hostname, port or 80, type=socket.SOCK_STREAM)}
    except (OSError, ValueError):
        raise ServiceError("I can't find that computer on your network.") from None
    if not found or any(_outside(ip) for ip in found):
        raise ServiceError("That address isn't on your home network. Documents are only read at home.")


def _outside(ip) -> bool:
    ip = getattr(ip, "ipv4_mapped", None) or ip
    return ip.is_global or ip.is_multicast or ip.is_unspecified


def post(url: str, body: dict, headers: dict, seconds: float, home: bool = False) -> dict:
    check(url, home)
    more = [urllib.request.ProxyHandler({})] if home else []
    request = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json", "User-Agent": "almirah", **headers})
    try:
        with urllib.request.build_opener(_Stay, *more).open(request, timeout=seconds) as r:
            answer = json.loads(r.read(2_000_000))
    except urllib.error.HTTPError as e:
        raise ServiceError({
            400: "It turned the request down. That model may not be able to fill in forms.", 401: "It didn't accept the token.", 403: "It didn't accept the token.",
            404: "It doesn't know that address or model.", 429: "It says there were too many requests, or the account has no credit."}.get(
                e.code, "It tried to send me to another address." if 300 <= e.code < 400 else f"It answered with error {e.code}.")) from None
    except TimeoutError:
        raise ServiceError("It took too long to answer.") from None
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as e:
        slow = isinstance(getattr(e, "reason", None), TimeoutError)
        raise ServiceError("It took too long to answer." if slow else "I can't reach it. Check the address.") from None
    if not isinstance(answer, dict):
        raise ServiceError("It didn't answer the way I expected.")
    return answer


def _simple(form: dict) -> dict:
    """Lengths aren't allowed everywhere, and some services want a type next to each list of choices. The answer is checked here anyway."""
    if "enum" in form:
        return {"type": "string", "enum": form["enum"]}
    out = {k: v for k, v in form.items() if k not in ("maxLength", "maxItems")}
    if "items" in out:
        out["items"] = _simple(out["items"])
    if "properties" in out:
        out["properties"] = {k: _simple(v) for k, v in out["properties"].items()}
    return out


def ask(service: str, url: str, model: str, token: str, system: str, message, form: dict, seconds: float, home: bool = False) -> dict:
    url = tidy(url or USUAL[service])
    try:
        if service == "claude":
            shape = {"format": {"type": "json_schema", "schema": _simple(form)}}
            if not re.search(r"claude-3|(haiku|sonnet|opus)-4-[015]\b", model):
                shape["effort"] = "low"  # older models don't know it
            r = post(re.sub(r"/v1$", "", url) + "/v1/messages", {"model": model, "max_tokens": 4000, "system": system, "output_config": shape,
                     "messages": [{"role": "user", "content": message}]}, {"x-api-key": token, "anthropic-version": "2026-10-21"}, seconds, home)
            if r["stop_reason"] != "end_turn":
                raise ServiceError("It didn't finish its answer.")
            text = [b["text"] for b in r["content"] if b["type"] == "text"][-1]
        else:
            r = post(url + "/chat/completions", {"model": model, "messages": [{"role": "system", "content": system}, {"role": "user", "content": message}],
                     "response_format": {"type": "json_schema", "json_schema": {"name": "form", "strict": True, "schema": _simple(form)}},
                     **({"temperature": 0, "chat_template_kwargs": {"enable_thinking": False}} if home else {})},
                     {"Authorization": f"Bearer {token}"} if token else {}, seconds, home)
            text = r["choices"][0]["message"]["content"]
        filled = json.loads(re.sub(r"^\s*```(?:json)?|```\s*$", "", text))
    except (KeyError, IndexError, TypeError, ValueError):
        raise ServiceError("It didn't fill in the form. Try another model.") from None
    if not isinstance(filled, dict):
        raise ServiceError("It didn't fill in the form. Try another model.")
    return filled
