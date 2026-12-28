"""Runs Qwen on this computer with llama.cpp, only while it is needed.

It listens on 127.0.0.1, so nothing outside this computer can reach it. The model
can only fill in the form it is given: it has no tools.

If you chose a model of your own at home on the Settings page, that one is asked instead and nothing is started here."""
import json
import os
import subprocess
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import services

HOME = Path(os.environ.get("LOCAL_MODEL_DIR", Path.home() / "local-model"))
PORT = int(os.environ.get("LOCAL_MODEL_PORT", "8098"))
URL = f"http://127.0.0.1:{PORT}"


class ModelError(RuntimeError):
    pass


def weights() -> Path | None:
    """The model itself, not the "mmproj" file that lets it see pictures (see papers.py)."""
    return next((f for f in sorted(HOME.glob("*.gguf")) if not f.name.startswith("mmproj")), None)


def server() -> Path | None:
    """llama.cpp's program. Docker says where it is."""
    if os.environ.get("LLAMA_SERVER"):
        return Path(os.environ["LLAMA_SERVER"])
    return next(HOME.glob("**/llama-server"), None)


def installed() -> bool:
    return bool(weights() and server())


class LocalModel:
    """One copy is shared by all questions. "linger" keeps it
    loaded for that many seconds, so a second question is answered sooner."""
    lock = threading.RLock()
    users, process, timer = 0, None, None
    own = staticmethod(dict)  # your own model's address and name, see settings.py
    starter = ThreadPoolExecutor(1)  # its thread never ends, which --pdeathsig depends on

    def __init__(self, linger: float = 0):
        self.linger, self.other = linger, LocalModel.own()

    def __enter__(self):
        c = LocalModel
        with c.lock:
            if c.timer:
                c.timer.cancel()
                c.timer = None
            if not self.other and (c.process is None or c.process.poll() is not None):
                c.process = c.starter.submit(self._start).result()
            c.users += 1
        return self

    def __exit__(self, *_):
        c = LocalModel
        with c.lock:
            c.users -= 1
            if not c.users and not self.linger:
                c._stop_if_unused()
            elif not c.users:
                c.timer = threading.Timer(self.linger, c._stop_if_unused)
                c.timer.daemon = True
                c.timer.start()

    @classmethod
    def _stop_if_unused(cls):
        with cls.lock:
            if not cls.users and cls.process:
                cls._end(cls.process)
                cls.process = None

    @staticmethod
    def _end(process) -> None:
        process.terminate()
        try:
            process.wait(10)
        except subprocess.TimeoutExpired:
            process.kill()

    @staticmethod
    def _start():
        program = server()
        if not program or not weights():
            raise ModelError("The local model is not installed on this computer.")
        process = subprocess.Popen(
            # setpriv: the model stops too if this program is stopped mid-read
            ["setpriv", "--pdeathsig", "TERM", "nice", "-n", "15", str(program), "-m", str(weights()), "--host", "127.0.0.1",
             "--port", str(PORT), "-t", "2", "-c", "6144", "-np", "1", "--cache-ram", "0", "--no-slots",
             "--jinja", "--offline"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(240):
            if process.poll() is not None:
                raise ModelError("The local model could not start.")
            try:
                urllib.request.urlopen(URL + "/health", timeout=2).close()
                return process
            except (urllib.error.URLError, OSError):
                time.sleep(0.5)
        LocalModel._end(process)
        raise ModelError("The local model took too long to start.")

    def ask(self, system: str, user: str, form: dict, max_tokens: int) -> dict:
        if self.other:
            try:
                return services.ask("openai", self.other["url"], self.other["model"], "", system, user, form, 600, home=True)
            except services.ServiceError as e:
                raise ModelError("Your own model didn't answer.") from e
        body = json.dumps({
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": 0, "max_tokens": max_tokens,
            "chat_template_kwargs": {"enable_thinking": False},
            "response_format": {"type": "json_schema",
                                "json_schema": {"name": "found", "schema": form}}}).encode()
        request = urllib.request.Request(URL + "/v1/chat/completions", body,
                                         {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=600) as r:
                return json.loads(json.load(r)["choices"][0]["message"]["content"])
        except (urllib.error.URLError, OSError, ValueError, KeyError) as e:
            raise ModelError("The local model could not read part of this.") from e
