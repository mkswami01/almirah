"""python test_vault.py: the vault, the matching, the answers and the page, with a made-up family."""
import base64, io, os, tempfile, time, zipfile
from pathlib import Path
T=tempfile.mkdtemp(); os.environ["VAULT_PRIVATE"]=T+"/p";
import asking, vault as V, main as w, agent as A, desk
from fastapi.testclient import TestClient
V.COST["n"]=2**14                      # quick for the test
PW="four made up words"; v=w.vault; a=w.agent; H={"X-Family-Vault":"1"}
c=TestClient(w.app,base_url="https://t"); d=TestClient(w.app,base_url="https://t")
def P(u,j=None,ok=200,cl=None,**k):
    r=(cl or c).post("/api/vault"+u,headers={**H,**k.pop("h",{})},**({"content":k["data"]} if "data" in k else {"json":j or {}})); assert r.status_code==ok,(u,r.status_code,r.text); return r.json()
# the page needs the setup code first, then the passphrase or the owner's phone (test_door.py)
for u in ("/create","/person","/doc","/block","/doc/delete","/file","/restore","/lock","/settings","/settings/test","/claim","/whatsapp"): P(u,{"passphrase":PW,"id":"x","name":"x","person":"x","title":"x","mode":"local","action":"login"},401)
assert c.get("/api/vault").json()=={"signed_in":False,"new":True,"open":False,"phone":False} and c.get("/api/vault/backup").status_code==401
P("/setup",{"code":"AAAA-AAAA"},403); P("/setup",{"code":w.door.setup.lower().replace("-"," ")})
def only_signed_in(x): w.door.sessions["d"*20]=time.time()+3600; x.cookies.set("vault_session","d"*20)
only_signed_in(d)
assert c.post("/api/vault/create",json={"passphrase":PW}).status_code==403                      # other sites
P("/create",{"passphrase":"short"},400); P("/create",{"passphrase":PW}); P("/create",{"passphrase":PW},400)
s=d.get("/api/vault").json(); assert s["open"] and not s["here"] and "people" not in s; assert d.get("/api/vault/backup").status_code==423; P("/person",{"name":"x"},423,d)
w.store.set_people("owner",["15550100001@s.whatsapp.net"]); TOLD=[]; a._tell=lambda **k:TOLD.append(k)
me=P("/person",{"name":"Arjun","me":True})["id"]
P("/person",{"name":"Bad","number":"555"},400); P("/person",{"name":"Bad","number":"+1 555 010 0001"},400)
dad=P("/person",{"name":"Shivaswami Rao","number":"+91 90000 00001","calls":{me:["dad"]}})["id"]
mom=P("/person",{"name":"Lakshmi Rao","number":"+91 90000 00002","calls":{me:["mom"],dad:["my wife"]}})["id"]
bro=P("/person",{"name":"Kiran","number":"+91 90000 00003","calls":{me:["my brother"]}})["id"]
P("/person",{"name":"Dup","number":"919000000003"},400)
P("/person",{"id":dad,"name":"Shivaswami Rao","number":"919000000001","calls":{me:["dad"],bro:["Dad","అప్పా"],mom:["ayya"]}})
assert TOLD[-1]["people"][mom]==["919000000002@s.whatsapp.net"] and TOLD[-1]["people"]["owner"]
PDF=b"%PDF-1.4 SECRETBYTES "+os.urandom(3000); JPG=b"\xff\xd8\xff SECRETBYTES"
def D(who,title,num="",*files,words=()):
    i=P("/doc",{"person":who,"title":title,"number":num,"words":list(words)})["id"]
    for f in files: P("/file",data=f,h={"X-Doc":i})
    return i
da=D(dad,"Aadhaar card","1111 2222 3333",PDF,JPG); D(mom,"Aadhaar card","4444 5555 6666",PDF); D(me,"Aadhaar","7777 8888 9999",PDF); D(bro,"PAN card","ABCDE1234F")
D(dad,"Car insurance","",PDF); D(dad,"Health insurance","POL 9",PDF); D(mom,"Passport","Z123",PDF,words=["travel book"])
P("/file",ok=400,data=b"MZ evil",h={"X-Doc":da}); P("/file",ok=413,data=b"%PDF-"+b"0"*(V.MAX_FILE+1),h={"X-Doc":da})
# nothing readable on disk
names=[]
for f in Path(v.folder).rglob("*"):
    if f.is_file():
        names.append(f.name); raw=f.read_bytes(); assert oct(f.stat().st_mode)[-3:]=="600",f
        for s in (b"SECRET",b"Shiva",b"1111 2222",b"Aadhaar",PW.encode()): assert s not in raw,(f,s)
assert len(names)==3+7
# matching
pe,do=v.people(),v.docs(); L={x["id"]:x for x in do}; N={p["id"]:p["name"].split()[0] for p in pe}
def Q(t,who): r=asking.ask(t,who,pe,do); return r["do"],sorted(f"{N[x['person']]}/{x['title']}" for x in r["docs"])
one=lambda t,who,x: (lambda r: r==("send",[x]) or (_ for _ in ()).throw(AssertionError((t,r))))(Q(t,who))
S,M_="Shivaswami/Aadhaar card","Lakshmi/Aadhaar card"
for t in ("dad's aadhaar card","Dads adhar","send me dad's aadhar card please","Shivaswamy aadhaar","sivaswami adhaar card","SHIVASWAMI RAO's Aadhaar number?","aadhaar of dad","can you send my dad's adhaar card urgently"): one(t,me,S)
one("dad’s aadhaar",bro,S); one("అప్పా aadhaar",bro,S); one("Shivaswami aadhaar",mom,S); one("ayya aadhaar",mom,S)
one("my aadhaar card",dad,S); one("my wife's aadhaar",dad,M_); one("my aadhaar",mom,M_); one("my brother's pan",me,"Kiran/PAN card"); one("mom travel book",me,"Lakshmi/Passport")
one("passport",bro,"Lakshmi/Passport"); one("dad's health insurance",me,"Shivaswami/Health insurance"); one("passprot of mom",me,"Lakshmi/Passport")
one("shivaswami aadhaar needed at the bank",mom,S)
assert Q("mom and dad's aadhaar",me)==("send",[M_,S])
for t,who in (("aadhaar card",bro),("dad's aadhaar",mom),("my wife's aadhaar",me),("Ramesh's aadhaar",me),("ramesh aadhaar",me),("rao's aadhaar",me),("dad's father's aadhaar",me),("dad's insurance",me),("dad's bike insurance",me),("insurance",mom),("my ramesh aadhaar",dad),("dad's passport",me)): r=Q(t,who); assert r[0]=="choose",(t,r)
assert Q("list",mom)[0]=="list" and len(Q("list",mom)[1])==7 and Q("dad's documents",me)==("list",["Shivaswami/Aadhaar card","Shivaswami/Car insurance","Shivaswami/Health insurance"])
for t in ("hello","good morning","how are you","add eggs","2",""): assert Q(t,me)[0]=="unknown",t
# answers on WhatsApp
a.desk.model=None  # the rules alone; test_finding.py has the model
OUT=[]; a.folder.mkdir(exist_ok=True); (a.folder/"linked").touch(); w.store.set_note("met","1");
a._tell=lambda **k:OUT.append(k)
def X(who,t,wait=1):
    OUT.clear(); a.on_event({"ev":"command","from":who,"id":"1","text":t})
    for _ in range(200):
        if len([o for o in OUT if o.get("cmd")=="send"])>=wait: break
        time.sleep(.01)
    time.sleep(.04); return [o for o in OUT if o.get("to")==who]
r=X(bro,"dad's aadhaar card",3); assert [base64.b64decode(o["file"]) for o in r]==[PDF,JPG] and r[0]["name"]=="Shivaswami Rao - Aadhaar card 1.pdf" and r[0]["wipe"] and r[0]["text"]=="*Shivaswami Rao: Aadhaar card*",r
assert [o["text"] for o in OUT if o["to"]=="owner"]==["🔐 Kiran got Shivaswami Rao: Aadhaar card."]
r=X(bro,"dad's aadhaar number"); assert len(r)==1 and r[0]["text"].endswith("1111 2222 3333") and "file" not in r[0] and r[0]["wipe"]
r=X(mom,"dad's aadhaar"); assert "who “dad” is" in r[0]["text"] and "1. Aadhaar" in r[0]["text"] and not r[0]["wipe"]
r=X(bro,"aadhaar card"); assert r[0]["text"].startswith("Whose?") and "*Lakshmi Rao*\n2. Aadhaar card" in r[0]["text"],r
assert X(bro,"9")[0]["text"]=="Reply with a number from 1 to 3."; r=X(bro,"2"); assert "Lakshmi" in r[0]["text"] and r[0]["file"]
X(bro,"aadhaar number"); r=X(bro,"dad"); assert r[0]["text"].endswith("1111 2222 3333"),r                  # a name answers "Whose?" too
r=X(bro,"list"); assert "7. " in r[0]["text"] and "1111" not in r[0]["text"]; assert "can send family" in X(mom,"what's on my calendar")[0]["text"]
assert "can send family" in X(mom,"add eggs")[0]["text"] and X(mom,"thanks")[0]["text"]=="👍"
assert "That isn't in the vault" in X(mom,"my pan card")[0]["text"]; assert "no file saved" in X(bro,"my pan card")[0]["text"]
r=X("owner","mom's passport"); assert r[0]["file"] and len(OUT)==1                           # no note about yourself
for t in ("add eggs","call the plumber",""): assert desk.HELP in X("owner",t)[0]["text"],t
assert "Passport" in X("owner","mom")[0]["text"]; X("owner","insurance"); assert X("owner","1")[0]["file"]
assert X("nobody","list",0)==[]
# deleting answers from the chat
a.on_event({"ev":"sent","id":"M1","jid":"j"}); a.state="connected"; OUT.clear(); a.tidy(); assert not OUT; A.KEEP=-1; a.tidy(); a.tidy()
assert [o for o in OUT if o["cmd"]=="delete"]==[{"cmd":"delete","id":"M1","jid":"j"}]; a.on_event({"ev":"deleted","id":"M1"}); assert not w.store.to_wipe(-1)
a.on_event({"ev":"failed","to":mom}); assert OUT[-1]["to"]==mom and "didn't send" in OUT[-1]["text"]
# two families: nothing crosses over, not even that someone exists
two=P("/family",{"name":"Side B"})["id"]; P("/family",{"name":"side b"},400); P("/family",{"name":" "},400); P("/family",{"name":"x"},423,d); P("/family/delete",{"id":two},423,d)
P("/person",{"name":"Nofam","number":"+91 90000 00009"},400); P("/person",{"name":"Nofam","families":[]},400); P("/person",{"name":"Nofam","families":["zz"]},400); assert len(v.people())==4
sue=P("/person",{"name":"Meena Iyer","number":"+91 90000 00004","families":[two],"calls":{me:["aunt"]}})["id"]
P("/person",{"id":sue,"name":"Meena Iyer","number":"+91 90000 00004","calls":{me:["aunt"]}}); assert v.person(sue)["families"]==[two]     # an edit keeps it
P("/family/delete",{"id":two},400); a.desk.given.clear()
assert "no documents for you" in X(sue,"list")[0]["text"] and "no documents for you" in X(sue,"dad's aadhaar")[0]["text"]
sd=D(sue,"Aadhaar card","1212 3434 5656",PDF); D(sue,"Voter card","VOTE1",PDF)
A_=("Shivaswami","Lakshmi","Kiran","Arjun","1111","4444","7777"); B_=("Meena","Voter","1212","Side B")
ASK=("list","aadhaar","aadhaar card","aadhaar number","passport","passport number","car insurance","shivaswami","Shivaswami's aadhaar","lakshmi rao documents","kiran pan card","arjun aadhaar","arjun's documents","meena","meena iyer's aadhaar number","voter card","meena's documents","dad's aadhaar","aunt's voter card","all","1","2","7","block meena","hello")
for who,bad in ((sue,A_),(mom,B_),(bro,B_),(dad,B_)):
    a.desk.shown.pop(who,None)
    for t in ASK:
        a.desk.given.clear()
        for o in X(who,t): 
            said=o["text"]+o.get("name","")
            for b in bad: assert b.lower() not in said.lower() or b.lower() in t.lower() and "file" not in o and "don't know who" in said,(t,b,said)
r=X(sue,"aadhaar card"); assert len(r)==1 and "Meena" in r[0]["text"] and r[0]["file"]                         # hers is the only one she has
X(bro,"list"); a.desk.shown[sue]=a.desk.shown[bro]; assert "isn't in the vault any more" in X(sue,"1")[0]["text"]  # not through a list either
a.desk.shown.clear(); a.desk.given.clear(); r=X("owner","list"); assert "Meena" in r[0]["text"] and "Lakshmi" in r[0]["text"]; assert X("owner","aunt's voter card")[0]["file"]
# moving someone counts at once, also for a list already shown; in both families = seen by both
r=X(bro,"list"); K=lambda f:P("/person",{"id":mom,"name":"Lakshmi Rao","number":"919000000002","calls":v.person(mom)["calls"],"families":f})
n=[i for i,x in enumerate(a.desk.shown[bro][0]) if L.get(x,{}).get("person")==mom][0]+1; K([two]); assert "isn't in the vault any more" in X(bro,str(n))[0]["text"]
assert "Lakshmi" not in X(bro,"list")[0]["text"] and "Lakshmi" in X(sue,"list")[0]["text"] and "Shivaswami" not in X(mom,"list")[0]["text"]
K(["family",two]); assert "Lakshmi" in X(bro,"list")[0]["text"] and "Lakshmi" in X(sue,"list")[0]["text"] and "Shivaswami" not in X(sue,"list")[0]["text"]; r=X(mom,"list")[0]["text"]; assert "Meena" in r and "Shivaswami" in r
K(["family"])
P("/person",{"id":me,"name":"Arjun","me":True,"families":[]}); assert "Arjun" not in X(bro,"list")[0]["text"] and "Arjun" in X("owner","list")[0]["text"]
P("/person",{"id":me,"name":"Arjun","me":True,"families":["family"]}); assert "Arjun" in X(bro,"list")[0]["text"]
for x in [x["id"] for x in v.docs() if x["person"]==sue]: P("/doc/delete",{"id":x})
P("/person/delete",{"id":sue}); P("/family/delete",{"id":two}); P("/family/delete",{"id":"family"},400); assert v.families()=={"family":"Family"}
# a vault made before families existed opens the same way
K(["family"]); v._data.pop("families"); [p.update(group=p.pop("families")[0]) for p in v._data["people"]]; [x.update(group="family") for x in v._data["docs"]]; v._save()
P("/lock"); P("/open",{"passphrase":PW}); assert v.families()=={"family":"Family"} and all(p["families"]==["family"] and "group" not in p for p in v.people()) and v.docs()==do and len(X(bro,"list"))==1
a.desk.shown.clear(); OUT.clear()
# "did you mean...?"
class FM:
    __enter__=lambda s:s
    __exit__=lambda s,*x:None
    ask=lambda s,sy,u,f,n:{"person":"","want":"send","docs":[next(int(l.split(".")[0]) for l in u.splitlines() if "Health insurance" in l)]}
a.desk.model=FM; a.desk.given.clear(); r=X("owner","dad's hospital policy",2); assert r[0]["text"]=="One moment…" and "Did you mean *Shivaswami Rao: Health insurance*" in r[1]["text"],r
assert X("owner","yes")[0]["file"]
r=X(bro,"dad's hospital policy",2); assert r[0]["text"]=="One moment…" and "Did you mean" in r[1]["text"] and X(bro,"yes",2)[0]["file"]
a.desk.model=None; a.desk.shown.clear()
# limits and blocking
a.desk.given.clear(); n=0
while X(mom,"passport")[0].get("file"): n+=1
assert n==20 and any("block Lakshmi" in o["text"] for o in OUT); X(mom,"passport"); assert not [o for o in OUT if o["to"]=="owner"]
r=X("owner","block mom"); assert "Blocked: Lakshmi" in r[0]["text"] and mom not in v.numbers() and X(mom,"list",0)==[]
assert "Blocked" not in X("owner","block friday for travel")[0]["text"]
P("/block",{"id":mom,"on":False}); assert mom in v.numbers()
assert v.log()[0]["who"]=="Lakshmi Rao" and "1111" not in str(v.log())
# locked
P("/lock"); assert not v._data and c.get("/api/vault").json()["here"] is False
r=X(bro,"dad's aadhaar",2); assert "locked right now" in r[0]["text"] and "Someone in the family" in str(OUT); X(bro,"hello"); assert len(OUT)==1
assert "locked" in X("owner","dad's aadhaar card")[0]["text"] and "locked" in X("owner","add eggs")[0]["text"]
a.told_locked=False; OUT.clear(); a.tidy(); a.tidy(); assert len(OUT)==1 and "https://t/vault" in OUT[0]["text"]
P("/open",{"passphrase":"wrong words here"},400); P("/open",{"passphrase":PW}); assert v.docs()==do
# backup, damage, new passphrase, restore
z=c.get("/api/vault/backup").content; assert b"SECRET" not in z and b"Shiva" not in z and not list(Path(T,"p").glob("backup-*"))
fid=L[da]["files"][0]["id"]; assert c.get(f"/api/vault/file/{da}/{fid}").content==PDF and d.get(f"/api/vault/file/{da}/{fid}").status_code==423
f=v.files/fid; raw=f.read_bytes(); f.write_bytes(raw[:-1]+bytes([raw[-1]^1])); assert "damaged" in X(bro,"dad's aadhaar card")[0]["text"]
other=v.files/L[da]["files"][1]["id"]; f.write_bytes(other.read_bytes()); assert c.get(f"/api/vault/file/{da}/{fid}").status_code==400; f.write_bytes(raw)   # files can't be swapped
P("/passphrase",{"passphrase":"wrong words here","new":"another long one"},400); P("/passphrase",{"passphrase":PW,"new":"another long one"}); P("/lock"); P("/open",{"passphrase":PW},400); P("/open",{"passphrase":"another long one"})
P("/person/delete",{"id":dad},400); P("/doc/delete",{"id":da}); assert not f.exists() and len(v.docs())==6
P("/restore",ok=400,data=z,h={"X-Passphrase":PW}); P("/lock")
import shutil; shutil.rmtree(v.folder); assert X(bro,"list",0)==[] and "no vault yet" in X("owner","aadhaar card")[0]["text"]
P("/restore",ok=400,data=z,h={"X-Passphrase":"wrong words here"}); P("/restore",ok=400,data=b"junk",h={"X-Passphrase":PW}); assert not v.exists()
b=io.BytesIO(); y=zipfile.ZipFile(b,"w"); y.writestr("../evil","x"); y.close(); P("/restore",ok=400,data=b.getvalue(),h={"X-Passphrase":PW}); assert not Path(T,"p","evil").exists()
P("/restore",data=z,h={"X-Passphrase":PW.replace(" ","%20")}); assert v.docs()==do and v.read_file(da,fid)==PDF and mom in v.numbers()
P("/lock"); [P("/open",{"passphrase":"wrong words here"},400) for _ in range(5)]; P("/open",{"passphrase":PW},429)
assert "vault" not in open(w.HERE/"local_model.py").read()
# Natural questions.
P2=[dict(id="o",name="Arun Test",names=[],calls={}),dict(id="m",name="Meena Test",names=["mom"],calls={}),dict(id="d",name="Ravi Test",names=["dad"],calls={})]
D2=[dict(id=i,person=p,title=t,words=[],number="1",files=[]) for i,p,t in (("1","m","Aadhaar card"),("2","d","Passport"),("3","m","Passport"),("4","d","Health insurance"),("5","o","Passport"))]
def V(t):
    r=asking.ask(t,"o",P2,D2); return (r["do"],{x["id"] for x in r["docs"]})
for t,want in {"find mom's aadhaar":("send",{"1"}),"do you have dad's passport":("send",{"2"}),"where is dad's passport?":("send",{"2"}),
    "I'm at the bank and they want dad's passport":("send",{"2"}),"tell me mom's aadhaar number":("send",{"1"}),"my passport":("send",{"5"}),
    "show me dad's folder":("list",{"2","4"}),"send me all of dad's documents":("list",{"2","4"}),"send me all passports":("choose",{"2","3","5"}),
    "dad's passport and health insurance":("choose",{"2","4"}),"list":("list",{"1","2","3","4","5"})}.items():
    assert V(t)==want,(t,V(t))
# Titles with extra words: still found, and never someone else's.
for title in ["Mom Aadhaar","Mom's Aadhaar card","Meena Test Aadhar Card","Aadhaar front and back","Aadhaar card (new)","AadharCard","E-Aadhaar","eAadhaar","UIDAI card","Meena_aadhar"]:
    D3=[dict(id=i,person=p,title=t,words=[],number="1",files=[]) for i,p,t in (("d1","d","Aadhaar card"),("m1","m",title),("m2","m","Passport"))]
    r=asking.ask("tell me mom's aadhaar number","o",P2,D3); assert (r["do"],[x["id"] for x in r["docs"]])==("send",["m1"]),(title,r)
    r=asking.ask("dad's aadhaar","o",P2,D3); assert (r["do"],[x["id"] for x in r["docs"]])==("send",["d1"]),(title,r)
    r=asking.ask("mom's and dad's aadhaar","o",P2,D3); assert {x["id"] for x in r["docs"]}=={"m1","d1"},(title,r)
    r=asking.ask("aadhaar","o",P2,D3); assert r["do"]=="choose" and {x["id"] for x in r["docs"]}=={"m1","d1"},(title,r)
D3=[dict(id=i,person=p,title=t,words=[],number="1",files=[]) for i,p,t in (("d1","d","Health insurance"),("m1","m","Car insurance"),("d2","d","Aadhaar card"))]
r=asking.ask("mom's health insurance","o",P2,D3); assert r["do"]=="choose" and [x["id"] for x in r["docs"]]==["m1"],r
r=asking.ask("mom's aadhaar","o",P2,D3); assert r["do"]=="choose" and "isn't in the vault" in r["why"] and [x["id"] for x in r["docs"]]==["m1"],r
# your own number, and the agent's: only with the passphrase
P("/whatsapp",{"action":"login"},423); P("/claim",{"passphrase":PW},423); assert w.store.people("owner")==["15550100001@s.whatsapp.net"]
w.door.wrong.clear(); P("/restore",ok=400,data=b"junk",h={"X-Passphrase":PW}); P("/open",{"passphrase":PW}); started=[]; a.start=lambda:started.append(1); a._tell=lambda **k:None
P("/whatsapp",{"action":"login"}); assert started and w.store.people("owner")==["15550100001@s.whatsapp.net"]
P("/claim",{"passphrase":PW},400); a.state="connected"; w.store.set_people("agent",["15550100099@s.whatsapp.net"])
P("/claim",{"passphrase":"wrong words here"},400); assert a.claim is None; x=P("/claim",{"passphrase":PW}); assert x["link"].startswith("https://wa.me/15550100099?text=Connect%20me") and x["qr"].startswith("data:image/png")
print("vault: all passed")
