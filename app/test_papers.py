"""python test_papers.py: reading documents and expiry dates, with a made-up family and a pretend model."""
import datetime as dt, io, os, sys, tempfile
T=tempfile.mkdtemp(); os.environ["VAULT_PRIVATE"]=T+"/p"
import papers as p, expiry as e, vault as V, main as w, local_model as lm
from PIL import Image
from pathlib import Path
from fastapi.testclient import TestClient
V.COST["n"]=2**14; v=w.vault; H={"X-Family-Vault":"1"}; D=dt.date
# dates as printed
for s,c,x in (("22/08/2031","India","2031-08-22"),("10/04/2029","USA","2029-10-04"),("10/04/2029","India","2029-04-10"),("14-Jul-2027","unknown","2027-07-14"),("Oct 4, 2029","USA","2029-10-04"),
  ("4 October 2029","other","2029-10-04"),("From 00:00 hrs 09/04/2026 to midnight of 08/04/2027","India","2027-04-08"),("2030-01-02","other","2030-01-02"),("18-09-2028","India","2028-09-18"),("25/12/2027","USA","2027-12-25"),
  ("12/25/2027","unknown","2027-12-25"),("18.09.28","India","2028-09-18"),("05/05/2030","other","2030-05-05"),("07 JAN 2027","India","2027-01-07"),("22AUG2031","India","2031-08-22"),("Life time","India",""),("","USA",""),("31/02/2027","India",""),("1st March 2028","India","2028-03-01")):
    assert p.expiry(s,c)==(x,False),(s,c,p.expiry(s,c))
assert p.expiry("10/04/2029","unknown")==("2029-04-10",True)
assert p.aadhaar_fits("4829 1736 5024") and not p.aadhaar_fits("4829 1736 5034") and not p.aadhaar_fits("4829 1763 5024") and not p.aadhaar_fits("XXXX XXXX 5024")
R=lambda k,n="",x="",l="",c="India":{"kind":k,"country":c,"name":"A B","number":n,"expiry_printed":x,"code_lines":l}
M="P<INDNAMUNARAO<<GEETHA<<<<\nR5170368<3IND8911056F2701079<<<<<<<<<<<<<<02"
u=p.understand(R("passport","R5170368","07/01/2027",M)); assert u["checked"] and u["expiry"]=="2027-01-07" and not u["note"]
u=p.understand(R("passport","R5170368","07/01/2027",M,"other")); assert u["checked"] and u["expiry"]=="2027-01-07" and not u["note"]      # the code settles day and month
for r in (R("passport","R5170369","07/01/2027",M),R("passport","R5170368","01/07/2027",M),R("passport","R5170368","07/01/2027",M.replace("270107","270108"))): u=p.understand(r); assert not u["checked"] and "compare" in u["note"]
assert "isn't a valid" in p.understand(R("Aadhaar","4829 1736 5034"))["note"] and p.understand(R("PAN","QKZPS48I7M"))["note"] and not p.understand(R("PAN","QKZPS4817M"))["note"]
u=p.understand(R("other","1","10/04/2029",c="unknown")); assert u["expiry"]=="" and "choose the date" in u["note"] and u["printed"]
# pictures
def jpg(size=(4000,3000),**k): b=io.BytesIO(); Image.new("RGB",size,"white").save(b,"JPEG",**k); return b.getvalue()
x=Image.Exif(); x[0x112]=6; i=Image.open(io.BytesIO(p.pages(jpg(exif=x),"image/jpeg")[0])); assert i.size==(1125,1500)          # turned upright, made smaller
for bad,m in ((b"\xff\xd8\xff junk","image/jpeg"),):
    try: p.pages(bad,m); assert 0
    except p.Unreadable: pass
# the picture add-on is never taken for the model
lm.HOME=p.HOME=Path(T,"m"); lm.HOME.mkdir(); (lm.HOME/"mmproj-F16.gguf").touch(); (lm.HOME/"qwen.gguf").touch(); assert lm.weights().name=="qwen.gguf"
# a vault from before this existed
v.create("four made up words"); me=v.save_person(None,"Arjun",[],"",True); dad=v.save_person(None,"Shivaswami Rao",[],"919000000001"); v.set_calls(dad,{me:["dad"]}); side=v.save_family(None,"B"); sue=v.save_person(None,"Meena Iyer",[],"919000000004",families=[side])
def doc(who,title,files=1,num=""):
    i=v.save_doc(None,who,title,[],num)
    for _ in range(files): v.add_file(i,jpg((30,20)))
    return i
a=doc(dad,"Passport",2); b=doc(dad,"Aadhaar card"); s=doc(sue,"Car insurance"); n=doc(me,"Note",0,"77")
for d in v._data["docs"]:
    for k in V.NEW_DOC(): d.pop(k)
v._save(); v.close(); v.unlock("four made up words"); assert all(d["read"]==[] and d["expiry"]=="" for d in v.docs())
# reading: stops at the front when it has everything, asks for confirmation, never saves by itself
SEEN=[]; ANS={}
class Fake:
    def __init__(s,go): pass
    def __enter__(s): return s
    def __exit__(s,*_): pass
    def look(s,pic):
        SEEN.append(q.now); r=ANS[q.now]; r=r.pop(0) if len(r)>1 else r[0]
        if isinstance(r,Exception): raise r
        return r
p.Eyes=Fake; TOLD=[]; q=p.Papers(v,TOLD.append)
ANS={a:[R("passport","R5170368","07/01/2027",M)],b:[R("Aadhaar","4829 1736 5024")],s:[R("insurance","SG/1","08/04/2027")]}
q.once(); assert SEEN==[a,b,s] and len(TOLD)==1 and "3 documents" in TOLD[0] and not v.to_read() and q.now==""
g=lambda i:next(d for d in v.docs() if d["id"]==i)
assert g(a)["found"]["expiry"]=="2027-01-07" and g(a)["expiry"]=="" and g(a)["number"]=="" and g(b)["found"]["checked"]
q.once(); assert len(SEEN)==3; assert p._complete(p.understand(R("insurance","1","10/04/2029",c="unknown")))
v.read_again(a); ANS[a]=[R("passport"),R("passport","R5170368","07/01/2027",M)]; q.once(); assert SEEN[3:]==[a,a] and g(a)["found"]["number"]=="R5170368" and g(a)["found"]["checked"]      # number on the second file
v.read_again(b); ANS[b]=[p.ModelError("x")]
try: q.once(); assert 0
except p.ModelError: pass
assert v.to_read(); q.once(); assert "couldn't read" in g(b)["found"]["error"] and not v.to_read()
v.read_again(b); ANS[b]=[R("Aadhaar","4829 1736 5024")]; old=Fake.look; Fake.look=lambda s,pic:(v.close(),old(s,pic))[1]                # locked while reading: nothing kept
try: q.once(); assert 0
except p.Stopped: pass
Fake.look=old; assert q.vault.to_read() is None; v.unlock("four made up words"); assert g(b)["found"] is None; q.once()
# the page
c=TestClient(w.app,base_url="https://t"); P=lambda u,j,ok=200:(lambda r:(r.status_code==ok or (_ for _ in ()).throw(AssertionError((u,r.status_code,r.text)))) and r.json())(c.post("/api/vault"+u,json=j,headers=H))
for u in ("/confirm","/read"): P(u,{"id":a},401)
w.door.sessions["s"*20]=__import__("time").time()+999; c.cookies.set("vault_session","s"*20); P("/confirm",{"id":a},423); P("/open",{"passphrase":"four made up words"})
P("/confirm",{"id":a,"expiry":"2027-13-01"},400); P("/confirm",{"id":a,"expiry":"0001-01-01"},400); P("/confirm",{"id":a,"number":"R5170368","expiry":"2027-01-07"}); P("/confirm",{"id":b,"number":"4829 1736 5024"})
assert g(a)["expiry"]=="2027-01-07" and g(a)["found"] is None and g(b)["expiry"]=="" and c.get("/api/vault").json()["reading"]==""
P("/doc",{"id":a,"person":dad,"title":"Passport","number":"R5170368"}); assert g(a)["expiry"]=="2027-01-07"                          # an edit without a date keeps it
v.save_found(n,[],{"error":"x"}); P("/doc",{"id":n,"person":me,"title":"Note","number":"77","expiry":""}); assert g(n)["found"] is None
y=w.expiry; SAY=[]; w.agent.say=lambda t,to="owner",group="",**k:SAY.append((to,t)); w.agent.ready=lambda:True; w.agent.state="connected"
def tick(d,hour=9): y.next=0; SAY.clear(); y.tick(dt.datetime.combine(d,dt.time(hour))); return [t for _,t in SAY]
P("/confirm",{"id":s,"number":"SG/1","expiry":"2027-04-08"}); P("/doc/delete",{"id":s})
# warnings, once each, not at night
v.confirm(a,"R5170368","2027-08-01"); assert tick(D(2027,1,1))==[]; assert tick(D(2027,2,3),3)==[]; r=tick(D(2027,2,3)); assert r==["⏳ *Expiring*\n• Dad's Passport: Aug 1, 2027 (in 5 months)"],r; assert tick(D(2027,2,4))==[]
assert "in 30 days" in tick(D(2027,7,2))[0] and tick(D(2027,7,3))==[] and "in 6 days" in tick(D(2027,7,26))[0] and "(today)" in tick(D(2027,8,1))[0] and tick(D(2027,8,2))==[]
v.confirm(a,"R5170368","2027-08-02"); assert len(tick(D(2027,8,3)))==1 and "expired on" in SAY[0][1]
v.confirm(a,"R5170368","2027-08-01")
# asking on WhatsApp, by your own family only
s=doc(sue,"Car insurance",0,"SG/1"); v.confirm(s,"SG/1","2027-04-08"); desk=w.agent.desk; real=dt.date
class Today(dt.date):
    @classmethod
    def today(cls): return real(2027,1,1)
e.dt=type("X",(),{"date":Today,"timedelta":dt.timedelta,"datetime":dt.datetime})
A=lambda who,t:(lambda r:r and r[0]["text"])(desk.find(who,t))
for t in ("what's expiring?","What’s expiring","expiring soon","which documents expire in the next 6 months?","expiry dates","is anything expiring this year?"):
    r=A("owner",t); assert r=="*Expiry dates*\n• Meena Iyer: Car insurance: Apr 8, 2027 (in 3 months)\n• Shivaswami Rao: Passport: Aug 1, 2027 (in 7 months)",(t,r)
    assert "Meena" not in A(dad,t) and "Passport" in A(dad,t) and "Shiva" not in A(sue,t) and "insurance" in A(sue,t)
assert A("owner","when does dad's passport expire?")=="Shivaswami Rao: Passport: expires Aug 1, 2027 (in 7 months)"==A("owner","dad's passport expiry date")==A(dad,"my passport expiry")
assert A("owner","when does dad's aadhaar card expire")=="Shivaswami Rao: Aadhaar card: no expiry date"
assert "Shiva" not in A(sue,"when does the passport expire") and "Aug" not in A(sue,"Shivaswami's passport expiry")
for t in ("the milk expires tomorrow","my gym membership expires friday","buy valid stamps","coupon expiry 5 may"): assert "expires " not in A("owner",t) and "file" not in desk.find("owner",t)[0],(t,A("owner",t))
assert A("owner","dad's passport number")=="*Shivaswami Rao: Passport*\nR5170368"
v.close(); assert "locked" in A("owner","what's expiring?") and "locked" in A("owner","when does dad's passport expire"); assert w.expiry.tick() is None
print("papers: all passed")
