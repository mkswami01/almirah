"""Starts and supervises link/agent.mjs, the connection to WhatsApp for the agent's number.

It runs as its own program with no access to the tokens in .env, and may only
read its own code and use its own folder.

Optional: FRONT_SOCKET names the socket file of a front door, a separate program on this computer that has the
WhatsApp number instead and runs the same agent.mjs, for an admin with other assistants on that number. It says and
hears the same lines. Two more: "start" links WhatsApp, and "look" asks how a message looks with the names hidden."""
import json
import os
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path

CODE = Path(__file__).resolve().parent / "link"
FRONT = os.environ.get("FRONT_SOCKET", "")


def _node() -> str | None:
    here = Path.home() / "node" / "bin" / "node"
    return str(here) if here.exists() else shutil.which("node")


class Link:
    def __init__(self, folder: Path):
        self.folder = folder.resolve()
        self.state, self.qr = "off", None
        self.process = None
        self.front, self.pipe, self.at_front = FRONT, None, False  # at_front: it is linked there
        self.lock, self.telling = threading.Lock(), threading.Lock()

    def on_event(self, e: dict) -> None:
        pass

    def linked(self) -> bool:
        return self.at_front if self.front else (self.folder / "linked").exists()

    def resume(self) -> None:
        """When Almirah starts."""
        if self.front:
            threading.Thread(target=self._visit, daemon=True).start()
        elif self.linked():
            self.start()

    def _visit(self) -> None:
        """Stay connected to the front door."""
        while True:
            try:
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                    s.connect(self.front)
                    with s.makefile("w", encoding="utf-8") as self.pipe, s.makefile("r", encoding="utf-8") as lines:
                        self.send_people()
                        self._hear(lines)
            except (OSError, ValueError):
                pass
            self.pipe, self.state = None, "reconnecting"
            time.sleep(3)

    def start(self) -> None:
        if self.front:
            return self._tell(cmd="start")
        with self.lock:
            if self.process and self.process.poll() is None:
                return
            node = _node()
            if not node or not (CODE / "node_modules").exists():
                self.state = "missing"
                return
            self.folder.mkdir(mode=0o700, exist_ok=True)
            self.state, self.qr = "starting", None
            self.process = subprocess.Popen(
                [node, "--no-warnings", "--permission", f"--allow-fs-read={CODE}",
                 f"--allow-fs-read={self.folder}", f"--allow-fs-write={self.folder}",
                 str(CODE / "agent.mjs"), str(self.folder)],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                text=True, bufsize=1, env={"PATH": "/usr/bin:/bin", "HOME": str(self.folder), "TMPDIR": str(self.folder)})
            process = self.process
        self.send_people()
        threading.Thread(target=self._listen, args=(process,), daemon=True).start()

    def _tell(self, **command) -> None:
        try:
            with self.telling:  # one line at a time: your answers and the family's are written by different threads
                to = self.pipe or self.process and self.process.poll() is None and self.process.stdin
                if to:
                    to.write(json.dumps(command) + "\n")
                    to.flush()
        except (OSError, ValueError):
            pass

    def send_people(self) -> None:
        pass

    def logout(self) -> None:
        if self.front:
            self._tell(cmd="logout")
            for _ in range(200):
                if self.linked():
                    time.sleep(.1)
            return
        if self.process and self.process.poll() is None:
            self._tell(cmd="logout")
            try:
                self.process.wait(20)
            except subprocess.TimeoutExpired:
                self.process.kill()
        self.forget()

    def forget(self) -> None:
        self.at_front = False
        for name in () if self.front else ("linked", "login.db", "login.db-wal", "login.db-shm", "login.db-journal"):
            (self.folder / name).unlink(missing_ok=True)
        self.state, self.qr = "off", None

    def _hear(self, lines) -> None:
        for line in lines:
            try:
                e = json.loads(line)
                if e["ev"] == "skipped":
                    print("The agent skipped a message:", e.get("why"), e.get("type"))
                elif e["ev"] == "problem":
                    print("WhatsApp link problem:", e.get("what"))
                elif e["ev"] in ("me", "claim", "command", "sent", "deleted", "failed", "groups", "arrived", "refused", "joined", "look"):
                    self.on_event(e)
                elif e["ev"] == "state":
                    if self.front:
                        if self.linked() and not e["linked"]:
                            self.forget()
                        self.at_front = e["linked"]
                    self.state, self.qr = e["state"], e.get("qr")
                    if self.state == "connected" and not self.front:
                        (self.folder / "linked").touch(mode=0o600)
            except Exception as err:  # never log what was in the line
                print("Link message problem:", type(err).__name__)

    def _listen(self, process) -> None:
        self._hear(process.stdout)
        process.wait()
        if process is not self.process:
            return
        if self.state in ("logged_out", "timeout", "same_number"):
            why = self.state
            self.forget()
            self.state = why
        elif self.state not in ("off", "replaced"):  # it crashed: try again, slowly
            self.state = "reconnecting"
            time.sleep(60)
            if self.linked():
                self.start()
            else:
                self.state = "off"
