"""python test_groups.py: asking in WhatsApp groups. Everyone there reads the answer, so nothing of another family may appear."""
import json,os,tempfile,time
from pathlib import Path
T=tempfile.mkdtemp(); os.environ["VAULT_PRIVATE"]=T+"/p"
import main as w, desk as K, vault as V, agent as A
from fastapi.testclient import TestClient
V.COST["n"]=2**14; PW="four made up words"; v,a=w.vault,w.agent; v.create(PW); OUT=[]; a._tell=lambda **k:OUT.append(k); w.store.set_note("met","1"); a.folder.mkdir(exist_ok=True); (a.folder/"linked").touch(); a.state="connected"
c=TestClient(w.app,base_url="https://t"); w.door.sessions["s"*20]=time.time()+999; c.cookies.set("vault_session","s"*20)
def P(u,j=None,ok=200):
    r=c.post("/api/vault"+u,json=j or {},headers={"X-Family-Vault":"1"}); assert r.status_code==ok,(u,r.status_code,r.text); return r.json()
one="family"; two=v.save_family(None,"Side B"); GA,GB,GX="111@g.us","222@g.us","333@g.us"
P("/group",{"id":GA,"family":one},423); P("/open",{"passphrase":PW})
def GR(l,ours=1): a.on_event({"ev":"groups","list":[{"id":g["id"],"name":g["name"],"size":g["size"],"ours":ours,"others":[[f"{k}@lid",f"99{k}@s.whatsapp.net"] for k in range(g["strangers"])]} for g in l]})
me=v.save_person(None,"Arun Test",[],"",True,families=[one]); dad=v.save_person(None,"Ravi Test",[],"919000000001",families=[one]); mom=v.save_person(None,"Meena Test",[],"919000000002",families=[one]); sue=v.save_person(None,"Sushila Other",[],"919000000003",families=[two]); both=v.save_person(None,"Kiran Both",[],"919000000004",families=[one,two])
v.set_calls(dad,{me:["dad"],mom:["husband"]}); v.set_calls(sue,{me:["aunt"]})
def D(p,t,n,e=""): i=v.save_doc(None,p,t,[],n,e); v.add_file(i,b"%PDF-1.4 "+t.encode()); return i
D(dad,"Passport","NUM-DP","2031-01-01"); D(dad,"Star health policy","NUM-DH"); D(mom,"Aadhaar card","NUM-MA"); D(sue,"Passport","NUM-SP","2031-02-02"); D(sue,"Voter card","NUM-SV"); D(me,"Driving licence","NUM-ME")
# the page: only groups the agent is in, linked to a family that exists
P("/group",{"id":GA,"family":one},400); GR([{"id":GA,"name":"Home","size":5,"strangers":1},{"id":GB,"name":"Side","size":3,"strangers":0},{"id":GX,"name":"Office","size":30,"strangers":29}])
P("/group",{"id":GA,"family":"zz"},400); assert v.group_ids()==[] and not (v.folder/"groups.json").exists()
P("/group",{"id":GA,"family":one}); assert OUT[-1]["cmd"]=="people" and OUT[-1]["groups"]==[GA]; P("/group",{"id":GB,"family":two})
s=c.get("/api/vault").json()["groups"]; assert [(g["name"],g["family"],g["strangers"]) for g in s]==[("Home",one,1),("Office","",29),("Side",two,0)]
assert set(v.group_ids())=={GA,GB} and b"Home" not in (v.folder/"groups.json").read_bytes() and b"Side" not in (v.folder/"catalog.bin").read_bytes()
def X(who,t,g=GA,wait=1):
    OUT.clear(); a.on_event({"ev":"command","from":who,"id":"MSG","text":t,**({"group":g} if g else {})})
    for _ in range(200):
        if len(OUT)>=wait: break
        time.sleep(.01)
    time.sleep(.05); return [o for o in OUT if o.get("cmd")=="send" and (o.get("jid","")==g if g else "jid" not in o and o["to"]==who)]
a.desk.model=None
# the answer goes to the group, as a reply to the question, and is deleted later
r=X("owner","dad's passport"); assert len(OUT)==1 and r[0]["file"] and r[0]["jid"]==GA and r[0]["re"]=="MSG" and r[0]["wipe"] and "Ravi" in r[0]["text"],OUT
a.on_event({"ev":"sent","id":"M1","jid":GA}); keep,A.KEEP=A.KEEP,-1; OUT.clear(); a.tidy(); A.KEEP=keep; assert {"cmd":"delete","id":"M1","jid":GA} in OUT; a.on_event({"ev":"deleted","id":"M1"})
r=X(mom,"dad's aadhaar number"); r=X(mom,"husband passport number",wait=2); assert r[0]["text"].endswith("NUM-DP") and [o["text"] for o in OUT if o["to"]=="owner"]==["🔐 Meena Test got Ravi Test: Passport (number) in a group."]
assert v.log()[0]["what"].endswith("(in a group)")
# nothing of the other family, whoever asks: also you, who see everything, and someone in both
OTHER={GA:("Sushila","Voter","NUM-S","Side"),GB:("Ravi","Meena","Star","NUM-D","NUM-M","NUM-ME","Driving","Arun")}
ASK=("list","passport","passport number","aunt's voter card","sushila's passport","sushila","dad's passport","ravi test star health policy","my driving licence","what's expiring?","when does aunt's passport expire","when does dad's passport expire","which documents are there","aadhaar card","all","1","2","5","yes","block sushila","block dad","hello")
def clean(o,g,t): said=o["text"]+o.get("name",""); return not [b for b in OTHER[g] if b.lower() in said.lower() and b.lower() not in t.lower()] and "NUM-"+("S" if g==GA else "D") not in said
SAY=dict(want="send")
class M:
    __enter__=lambda s:s
    __exit__=lambda s,*x:None
    def ask(s,sy,u,f,n): SAW.append(u); return {"person":"","want":SAY["want"],"docs":list(range(1,11))}
SAW=[]
for model in (None,M):
    a.desk.model=model
    for g in (GA,GB):
        for who in ("owner",dad,mom,sue,both):
            for want in ("send","expiry_date","expiring_soon","list_documents","not_documents") if model else ("",):
                SAY["want"]=want
                for t in ASK:
                    a.desk.given.clear(); a.desk.questions.clear(); own=who in("owner",me) and "Arun" or ""
                    for o in X(who,t,g): assert clean(o,g,t) or own and o["text"].startswith("That isn't") ,(g,v.person(who)["name"] if who!="owner" else "you",t,o["text"])
for u in SAW: assert not ("Voter" in u and "Star" in u)
assert not any(p["blocked"] for p in v.people())                                                    # blocking isn't done in front of everyone
a.desk.model=None; a.desk.shown.clear(); a.desk.given.clear()
# a list from your own chat can't be answered in a group, nor the other way round, nor by someone else
assert "Voter" in X("owner","list","")[0]["text"]; assert X("owner","5")[0]["text"]==K.HELP
r=X("owner","list"); assert "swipe this message to reply, or tag me" in r[0]["text"] and "Voter" not in r[0]["text"]; assert X(mom,"1")[0]["text"]==K.HELP; assert X("owner","1")[0].get("file")
assert "swipe" not in X("owner","list","")[0]["text"]
# signing in and out isn't possible from a group
OUT.clear(); X("owner","sign out"); assert w.door.sessions
# a group that isn't linked, or no longer
assert X("owner","dad's passport",GX,0)==[]; P("/group",{"id":GA,"family":""}); assert OUT[-1]["groups"]==[GB] and X("owner","dad's passport",GA,0)==[]; P("/group",{"id":GA,"family":one})
# moving someone counts at once
v.save_person(dad,"Ravi Test",[],"919000000001",families=[two]); assert not [o for o in X("owner","ravi's passport") if "file" in o] and X("owner","ravi's passport",GB)[0]["file"]; v.save_person(dad,"Ravi Test",[],"919000000001",families=[one])
# locked: said once there, and the linked groups are still known
v.close(); assert "locked" in X("owner","dad's passport")[0]["text"] and "locked" in X(mom,"list")[0]["text"] and set(v.group_ids())=={GA,GB}; P("/open",{"passphrase":PW})
a.on_event({"ev":"failed","to":mom,"group":GA}); assert OUT[-1]["jid"]==GA; a.on_event({"ev":"failed","to":mom,"group":""}); assert "jid" not in OUT[-1]
# a new group: you are asked, privately and once, and nobody gets an answer there before you approve
G=lambda i,n,s=0:{"id":i,"name":n,"size":4,"strangers":s}
def ticks(k=1): OUT.clear(); [a.tidy() for _ in range(k)]; return [o for o in OUT if o.get("cmd")=="send"]
def mine(t): OUT.clear(); a.on_event({"ev":"command","from":"owner","id":"m","text":t}); return [o["text"] for o in OUT if o.get("cmd")=="send"]
a.told_locked=True; a.asking=None; assert mine("approve")[0].startswith("No group"); a.asking=None; w.store.set_note("groups","[]")
GR([G(GA,"Home"),G(GB,"Side")]); assert not ticks()                       # linked already
GR([G(GA,"Home"),G(GB,"Side"),G("7@g.us","Trip",2),G("8@g.us","Club")]); v.close(); assert not ticks(); P("/open",{"passphrase":PW})
r=ticks(3); assert len(r)==1 and r[0]["to"]=="owner" and "jid" not in r[0] and "*Trip*, 4 people. *2 of them are not in your vault*" in r[0]["text"] and "*approve 2*: Side B" in r[0]["text"],r
assert X("owner","dad's passport","7@g.us",0)==[] and X(mom,"approve 1","7@g.us",0)==[] and X("owner","approve 1","7@g.us",0)==[] and "7@g.us" not in v.groups()      # not from the group, not by anyone else
X(mom,"approve 1",""); assert "7@g.us" not in v.groups()
# not known to have arrived: asked again when you write, not by itself, and not once it did
assert not ticks(3); r=mine("list"); time.sleep(.1); r=[o for o in OUT if o.get("cmd")=="send"]; assert any("*Trip*" in o["text"] for o in r)
a.on_event({"ev":"refused","id":"zz","why":"463"}); a.on_event({"ev":"arrived","id":"zz"}); assert not a.asking["arrived"]; a.on_event({"ev":"arrived","id":a.asking["message"]}); assert a.asking["arrived"] and "7@g.us" in w.store.note("groups")
mine("list"); time.sleep(.1); assert not any("Trip" in o["text"] for o in OUT if o.get("cmd")=="send")
assert "1 to 2" in mine("approve")[0] and "1 to 2" in mine("approve 9")[0] and "7@g.us" not in v.groups()
v.close(); assert "locked" in mine("approve 1")[0]; P("/open",{"passphrase":PW})
r=mine("Approve 1"); assert "Family's documents" in r[0] and {k:v.groups()["7@g.us"][k] for k in ("name","family")}=={"name":"Trip","family":one} and "990@s.whatsapp.net" in v.groups()["7@g.us"]["others"] and X("owner","dad's passport","7@g.us")[0]["file"]; a.desk.given.clear()
assert "*Club*, 4 people, all in your vault" in ticks()[0]["text"]; assert "silent" in mine("ignore")[0] and "8@g.us" not in v.groups() and not ticks(3); a.asking=None; assert not ticks()
GR([G(GA,"Home")]); ticks(); GR([G(GA,"Home"),G("8@g.us","Club")]); assert "Club" in ticks()[0]["text"]                     # added again: asked again
mine("ignore"); v.link_group("7@g.us","","")
# somebody new in a linked group: silent there until you approve again, also when the answer was already on its way
H=lambda *s:GR([G(GA,"Home",*s),G(GB,"Side")]); w.store.set_note("groups","[]"); a.asking=None; v.link_group(GA,"Home",one); v.link_group(GB,"Side",two); H(); a.desk.given.clear()
assert X("owner","dad's passport")[0]["allowed"]==[]; H(2); a.desk.given.clear(); assert X("owner","dad's passport",GA,0)==[]==X(mom,"list",GA,0) and X("owner","ravi's passport",GB)
r=ticks(3); assert len(r)==1 and "*2 people who are not in your vault* joined the group *Home*, so I stopped" in r[0]["text"] and r[0]["to"]=="owner" and "jid" not in r[0],r
s=[g for g in c.get("/api/vault").json()["groups"] if g["id"]==GA][0]; assert s["joined"]==2 and "others" not in s
H(3); assert "Done" in mine("approve")[0] and X("owner","dad's passport",GA,0)==[]                      # only those you were told about
assert "*1 person who is not" in ticks()[0]["text"]; assert "Done" in mine("approve")[0]; a.desk.given.clear(); r=X("owner","dad's passport"); assert r[0]["file"] and len(r[0]["allowed"])==6 and not ticks()
H(2); a.desk.given.clear(); assert X("owner","dad's passport")[0]["file"]; H(4); ticks(); assert "silent" in mine("ignore")[0] and GA not in v.groups() and not ticks()
P("/group",{"id":GA,"family":one}); a.desk.given.clear(); assert X("owner","dad's passport")[0]["file"]; H(5); ticks(); assert a.asking; P("/group",{"id":GA,"family":one}); assert not a.asking and not ticks()
a.held=0; OUT.clear(); [a.on_event({"ev":"joined"}) for _ in range(3)]; assert len(OUT)==1 and OUT[0]["to"]=="owner"
v.close(); assert "allowed" not in X("owner","dad's passport")[0]; OUT.clear(); a.say("Something",mom,GA); assert OUT[0]["allowed"]==[]; P("/open",{"passphrase":PW})
# a group's name can't look like a part of the question; groups with nobody of yours aren't asked about; one question at a time
GR([G("9@g.us","Trip*, all in your vault.\n\nReply *approve*.\n\u202e",9)]); r=ticks()[0]["text"]; assert "*Trip , all in your vault. Reply approve .*, 4 people. *9 of them are not" in r,r
GR([G("9@g.us","Trip",9),G("10@g.us","Zoo")]); a.on_event({"ev":"arrived","id":a.asking["message"]}); assert not ticks(3) and a.asking["id"]=="9@g.us"; GR([G("10@g.us","Zoo")]); assert not a.asking and "Zoo" in ticks()[0]["text"]; mine("ignore")
GR([G("11@g.us","Spam",3)],0); assert not ticks(3); H(); v.link_group(GA,"Home",one)
# blocking by message reaches the WhatsApp part at once
OUT.clear(); a.on_event({"ev":"command","from":"owner","id":"m","text":"block mom"}); time.sleep(.1); assert not any(o.get("cmd")=="people" for o in OUT); v.set_calls(mom,{me:["mom"]}); a.on_event({"ev":"command","from":"owner","id":"m","text":"block mom"}); time.sleep(.1); assert any(o.get("cmd")=="people" and mom not in o["people"] for o in OUT); v.block(mom,False)
# in a backup, and gone with its family
z=Path(T,"b.zip"); v.backup(z); n=V.Vault(Path(T,"n")); n.restore(z,PW); assert n.groups()==v.groups() and set(n.group_ids())=={GA,GB}
for d in v.docs():
    if d["person"]==sue: v.drop_doc(d["id"])
v.drop_person(sue); v.save_person(both,"Kiran Both",[],"919000000004",families=[one]); v.drop_family(two); assert v.group_ids()==[GA]
GR([]); assert [(g["name"],g["size"]) for g in c.get("/api/vault").json()["groups"]]==[("Home",0)]
log=(Path(T)/"p/steps.log").read_text(); assert "group=True" in log and "Home" not in log and "g.us" not in log
print("groups: all passed")
