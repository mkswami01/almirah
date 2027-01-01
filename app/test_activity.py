"""python test_activity.py: the step record, and what must never be in it."""
import base64,os,tempfile,time,re
from pathlib import Path
T=tempfile.mkdtemp(); os.environ.update(VAULT_PRIVATE=T+"/p")
import main as w, activity, agent as A
from activity import mask
from fastapi.testclient import TestClient
for t,x in (("my aadhaar is 1234 5678 9012 ok","my aadhaar is ••• ok"),("PAN ABCDE1234F","PAN •••"),("passport R5170368","passport •••"),("call +91 90000-00001","call •••"),("dl 12-345-6789","dl •••"),("due 2027-01-07 at 9:30 in 2027","due 2027-01-07 at 9:30 in 2027"),("KA01/2020/0012345","•••"),("dad's passport","dad's passport")): assert mask(t)==x,(t,mask(t))
s=time.time(); mask("a"*200000); mask("1a"*100000); mask("1 "*100000); assert time.time()-s<1
v,a=w.vault,w.agent; PW="four made up words"; v.create(PW); OUT=[]; a._tell=lambda **k:OUT.append(k)
me=v.save_person(None,"Arjunzz",[],"",True); mom=v.save_person(None,"Lakshmizz",[],"919000000002"); v.set_calls(mom,{me:["mom"]})
d=v.save_doc(None,mom,"Aadhaarqq card",["aadhaar"],"4444 5555 6666"); v.add_file(d,b"%PDF-1"); v.save_doc(None,mom,"Pensionqq book",[],"PPO777123")
SAY={}
class M:
    def __init__(s,linger=0): pass
    def __enter__(s): return s
    def __exit__(s,*x): pass
    def ask(s,sy,u,f,n):
        if "want" in f["properties"]: return {"person":"","want":SAY.get("want","send"),"docs":SAY.get("docs",[])}
        raise AssertionError("not this model")
A.LocalModel=M; w.store.set_note("met","1"); a.folder.mkdir(exist_ok=True); (a.folder/"linked").touch()
def X(who,t):
    n=len(LOG()); a.on_event({"ev":"command","from":who,"id":"1","text":t})
    for _ in range(400):
        if len(LOG())>n: break
        time.sleep(.01)
    time.sleep(.03); return LOG()[-1]
P=Path(T,"p"); LOG=lambda:(P/"steps.log").read_text().splitlines() if (P/"steps.log").exists() else []
E=lambda:a.activity.entries()
assert " you sent " in X("owner","mom's aadhaar number"); e=E()[0]; assert e["outcome"]=="sent" and [s["code"] for s in e["steps"]]==["sender","vault","rules","send","reply"] and "Lakshmizz: Aadhaarqq card (as text)" in e["steps"][-1]["detail"],e
SAY["docs"]=[2]; l=X("owner","mom's retirement passbook card"); e=E()[0]; assert e["outcome"]=="asked" and [s["code"] for s in e["steps"]]==["sender","vault","rules","model","check","confirm","reply"] and "Pensionqq" in e["steps"][4]["detail"] and "want=send documents=1" in l and "documents=1 ignored=0" in l,(l,e)
assert " sent " in X("owner","yes") and "choice=yes" in LOG()[-1]
SAY["docs"]=[]; assert " answered " in X("owner","thanks")
assert " not_understood " in X("owner","how tall is everestzz")
assert " not_found " in X("owner","mom's blood group") and " family not_understood " in X(mom,"what is for dinnerzz") and " family sent " in X(mom,"my aadhaar card")
X(mom,"is 4444 5555 6666 my aadhaar number"); 
def boom(*x,**k): raise ZeroDivisionError("secretzz")
keep=a.desk.find; a.desk.find=boom; l=X("owner","crashzz"); assert " error " in l and "kind=ZeroDivisionError" in l; a.desk.find=keep; assert E()[0]["outcome"]=="error"
# locked: which steps ran is kept, the words are not
v.close(); assert " locked " in X(mom,"my aadhaar cardzz") and "cardzz" not in str(a.activity.waiting) and not (v.folder/"x").exists(); X("owner","add milkzz")
v.unlock(PW); e=E(); assert e[1]["outcome"]=="locked" and e[1]["text"]=="" and all(not s["detail"] for m in e[:2] for s in m["steps"]) and not a.activity.waiting
# nothing readable on disk, no number anywhere, the readable log has no words of theirs
raw=(v.folder/"activity.bin").read_bytes()
for f in P.rglob("*"):
    if f.is_file():
        b=f.read_bytes(); assert oct(f.stat().st_mode)[-3:]=="600" or f.name in("linked",) or f.suffix==".db",f
        for bad in (b"4444 5555",b"PPO777123",b"Aadhaarqq",b"everestzz",b"dinnerzz",b"Lakshmizz",b"secretzz"): assert bad not in b,(f,bad)
assert "4444" not in str([{k:x for k,x in m.items() if k not in("id","at","who")} for m in E()]) and "PPO777" not in str(E()) and "secretzz" not in str(E()) and "•••" in str(E())
ok=activity.SAFE|{"True","False","?"}
for l in LOG():
    assert "zz" not in l and "qq" not in l and "aadhaar" not in l.lower() and "mom" not in l,l
    for part in l.split(" | ")[1:]:
        for f in part.split()[2:]: k,x=f.split("="); assert x in ok or re.fullmatch(r"[\d.]+|[A-Z]\w+Error",x),f
m={"at":time.time(),"steps":[]}; k=activity._message.set(m)
with activity.step("rules"): activity.note(result="Lakshmizz")
assert m["steps"][0]["facts"]=={"result":"?"}; activity._message.reset(k)
# every node of every graph is a recorded step with a name on the page; only the documents part isn't, and it records its own
for g in (a.graph,a.desk.graph):
    nodes=set(g.compiled.get_graph().nodes)-{"__start__","__end__"}; assert nodes==set(g.steps)|set(g.parts) and set(g.steps)<=set(activity.LABELS),nodes
    assert g.compiled.checkpointer is None
assert a.graph.parts==["documents"] and not a.desk.graph.parts
# the page: signed in and opened only
c=TestClient(w.app,base_url="https://t"); H={"X-Family-Vault":"1"}
assert c.get("/api/vault/activity").status_code==401 and c.get("/vault/activity").status_code==200
w.door.sessions["s"*20]=__import__("time").time()+999; c.cookies.set("vault_session","s"*20)
assert c.get("/api/vault/activity").status_code==423 and c.post("/api/vault/activity/clear",json={},headers=H).status_code==423
c.post("/api/vault/open",json={"passphrase":PW},headers=H); m=c.get("/api/vault/activity").json()["messages"]; assert {x["who"] for x in m}=={"You","Lakshmizz"} and m[0]["steps"][0]["label"]
assert c.post("/api/vault/activity/clear",json={}).status_code in(400,403)
# seven days, not in the backup, another vault's is ignored
v.put("activity",[{**x,"at":x["at"]-8*86400} for x in E()[:3]]+E()[3:]); n=len(E()); assert n==len(v.get("activity"))-3; a.activity.next=0; a.activity.tick(); assert len(v.get("activity"))==n
old=LOG(); (P/"steps.log").write_text("2020-01-01 00:00:00 x you sent 1s | rules +0s\n"+"\n".join(old)+"\n"); a.activity.next=0; a.activity.tick(); assert LOG()==old
v.backup(P/"b.zip"); import zipfile; assert "activity" not in str(zipfile.ZipFile(P/"b.zip").namelist())
(v.folder/"activity.bin").write_bytes(b"junk"*9); assert E()==[]; v.put("activity",[1]); v.close(); os.utime(v.folder/"activity.bin",(1,1)); a.activity.next=0; a.activity.tick(); assert not (v.folder/"activity.bin").exists()
# a full disk must not stop answers
v.unlock(PW); v.put=boom; assert X("owner","mom's aadhaar number") and any("4444" in o.get("text","") for o in OUT)
print("activity: all passed")
