"""Which AI does what, as chosen on the Settings page. Kept in private/vault/settings.bin, encrypted with the vault's
key, so it can't be read while the vault is locked. It isn't in backups: a restored vault starts with the local model.

local:  the model at home does everything.
hybrid: a cloud AI works out what messages ask for (planner.py). Documents are still only read at home.

service: "claude", "openai" (any service that works the same way) or "code" (Claude Code, with your own sign-in: planner.py).
A token for it in .env counts as choosing it, until something is saved here."""
import services
from local_model import installed
from services import ServiceError
from vault import VaultError

NOTHING = {"mode": "local", "service": "claude", "url": "", "model": "", "token": "", "family": False, "own_url": "", "own_model": ""}


def _env() -> bool:
    import planner
    return planner.MODEL != "off" and bool(planner.TOKEN)


def _code() -> dict:
    """Claude Code on this computer, and how to sign in to it."""
    import planner
    return {"code": planner.MODEL != "off" and bool(planner.program()), "sign_in": planner.SIGN_IN}


class Settings:
    def __init__(self, vault):
        self.vault = vault

    def get(self) -> dict:
        saved = self.vault.get("settings") if self.vault.is_open() else None
        if saved:
            return {**NOTHING, **saved}
        return {**NOTHING, **({"mode": "hybrid", "service": "code"} if _env() else {})}

    def own(self) -> dict:
        """The model of your own at home, if you use one instead of the included one."""
        s = self.get()
        return {"url": s["own_url"], "model": s["own_model"]} if s["own_url"] else {}

    def shown(self) -> dict:
        """For the page. The token never leaves this computer again."""
        s = self.get()
        return {**{k: v for k, v in s.items() if k != "token"}, "has_token": bool(s["token"]), **_code(), "installed": installed()}

    def checked(self, new: dict) -> dict:
        """What was filled in, as it would be saved."""
        s = {k: " ".join(v.split()) if isinstance(v, str) else v for k, v in {**NOTHING, **new}.items() if k in NOTHING}
        try:
            if s["own_url"]:
                s["own_url"] = services.tidy(s["own_url"])
                services.check(s["own_url"], home=True)
                if not s["own_model"]:
                    raise VaultError("Enter the name of your own model.")
            else:
                s["own_model"] = ""
            if s["mode"] == "local":
                return {**NOTHING, "own_url": s["own_url"], "own_model": s["own_model"]}  # and the token is forgotten
            if s["service"] == "code":
                import planner
                if not _code()["code"]:
                    raise VaultError("Claude Code isn't on this computer.")
                if not planner.signed_in():
                    raise VaultError(f"Claude Code isn't signed in yet. On the computer Almirah runs on, run: {planner.SIGN_IN}")
                return {**NOTHING, "mode": "hybrid", "service": "code", "own_url": s["own_url"], "own_model": s["own_model"]}
            s["url"] = services.tidy(s["url"]) or services.USUAL[s["service"]]
            services.check(s["url"], home=False)
        except ServiceError as e:
            raise VaultError(str(e)) from None
        if not s["model"]:
            raise VaultError("Enter the model's name.")
        if not s["token"]:
            was = self.get()
            if not was["token"]:
                raise VaultError("Enter the token.")
            if (was["service"], was["url"]) != (s["service"], s["url"]):
                raise VaultError("Enter the token again, because the service or the address changed.")
            s["token"] = was["token"]
        if not s["token"].isascii() or " " in s["token"]:
            raise VaultError("That token has characters that don't belong in one. Copy it again.")
        return s

    def save(self, new: dict) -> None:
        self.vault.put("settings", self.checked(new))
