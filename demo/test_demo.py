"""python test_demo.py: the demo follows the real rules, and can't reach WhatsApp, an AI or a real vault."""
import os,sys,time
from pathlib import Path
os.environ["VAULT_PRIVATE"]="/nonexistent/real"; os.environ["AGENT_CLAUDE_TOKEN"]="made-up"; sys.path.insert(0,str(Path(__file__).parent))
import demo as D, planner
from fastapi.testclient import TestClient
c=TestClient(D.app,base_url="http://localhost"); H={"X-Family-Vault":"1"}
assert "almirah-demo-" in str(D.vault.folder) and not planner.TOKEN and not planner.KEY and D.agent.process is None
def ask(chat,t):
    n=len(D.phones.said[chat])+1; why=c.post("/demo/say",json={"chat":chat,"text":t},headers=H).json()["why"]
    if why: return why
    for _ in range(300):
        if len(D.phones.said[chat])>n: break
        time.sleep(.01)
    return D.phones.said[chat][-1]
# every suggestion works, and nobody gets the other family's papers
for k,x in D.phones.chats.items():
    if k!="stranger": assert all(not isinstance(ask(k,t),str) for t in x["try"] if not t.startswith("block"))
assert ask("you","dad's passport")["file"].startswith("Ravi Rao") and ask("mom","husband's health insurance")["mime"]=="image/jpeg" and "0000 1111 2222" in ask("mom","my aadhaar number")["text"]
for chat,t in (("mom","Sushila's passport"),("aunt","Ravi's passport"),("group","Sushila's passport")): r=ask(chat,t); assert "file" not in r and "I don't know who" in r["text"],r
assert "ignores numbers" in ask("stranger","list") and len(D.phones.said["stranger"])==1
# somebody joins the group: silent until the admin approves
assert "file" in ask("group","Ravi's passport"); assert c.post("/demo/join",json={},headers=H).status_code==200 and "silent" in ask("group","Ravi's passport")
assert "joined the group" in D.phones.said["you"][-1]["text"] and "Done" in ask("you","approve")["text"] and "file" in ask("group","Ravi's passport")
ask("you","block Meena"); assert "ignores" in ask("mom","list")
# the page: signed in without a "secure" cookie, and nothing to connect
assert c.post("/demo/say",json={"chat":"you","text":"list"}).status_code==403 and c.post("/demo/join").status_code==403
r=c.get("/demo/admin",follow_redirects=False); assert "secure" not in r.headers["set-cookie"].lower() and "httponly" in r.headers["set-cookie"].lower()
s=c.get("/api/vault").json(); assert s["here"] and len(s["docs"])==12 and [d["title"] for d in s["docs"] if d["found"]]==["Car insurance"]
for u in ("settings","settings/test","whatsapp","claim"): assert c.post("/api/vault/"+u,json={},headers=H).status_code==400
c.post("/api/vault/lock",headers=H); s=c.get("/api/vault").json(); assert not s["open"] and not s["phone"] and "locked" in ask("aunt","list")["text"]
assert c.post("/api/vault/open",json={"passphrase":D.PASSPHRASE},headers=H).status_code==200
for u in ("/","/demo.js","/vault","/vault.js"): assert c.get(u).status_code==200
print("demo: all passed")
