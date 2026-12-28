"""python test_door.py: getting in with the setup code, the owner's phone or the passphrase, and becoming the owner."""
import os,tempfile,time
T=tempfile.mkdtemp(); os.environ["VAULT_PRIVATE"]=T+"/p"
import vault as V, main as w, door as D
from fastapi.testclient import TestClient
V.COST["n"]=2**14; PW="four made up words"; v,a,dr=w.vault,w.agent,w.door; H={"X-Family-Vault":"1"}; OUT=[]; a._tell=lambda **k:OUT.append(k)
new=lambda:TestClient(w.app,base_url="https://t")
def P(c,u,j=None,ok=200):
    r=c.post("/api/vault"+u,json=j or {},headers=H); assert r.status_code==ok,(u,r.status_code,r.text); return r.json()
G=lambda c:c.get("/api/vault").json()
said=lambda:[o["text"] for o in OUT if o.get("cmd")=="send"]
c=new()
# before there is a vault: only with the setup code, and not by guessing
P(c,"/create",{"passphrase":PW},401); P(c,"/phone",ok=400)
for _ in range(5): P(c,"/setup",{"code":"AAAA-AAAA"},403)
assert "five minutes" in P(c,"/setup",{"code":dr.setup},403)["detail"]; dr.wrong.clear()
assert c.post("/api/vault/setup",json={"code":dr.setup}).status_code==403          # other sites
P(c,"/setup",{"code":dr.setup}); P(c,"/create",{"passphrase":PW}); assert G(c)["here"]; P(new(),"/setup",{"code":dr.setup},403)
# the first owner: whoever sends the code
a.folder.mkdir(exist_ok=True); (a.folder/"linked").touch(); a.state="connected"; P(c,"/claim",{"passphrase":""},400); a.on_event({"ev":"me","ids":["15550100099@s.whatsapp.net","99@lid"]})
a.on_event({"ev":"claim","ids":["15550100009@s.whatsapp.net"],"mine":False}); assert not w.store.people("owner")          # nobody asked
x=P(c,"/claim",{"passphrase":""}); code=OUT[-1]["code"]; assert code.replace("-","-") in x["link"] and a.claim["code"]==code
kid=v.save_person(None,"Meena Test",[],"919000000001")
for ids,mine,why in ((["99@lid"],True,"agent"),(["55@lid"],False,"unknown"),(["919000000001@s.whatsapp.net"],False,"family")):
    a.on_event({"ev":"claim","ids":ids,"mine":mine}); assert G(c)["whatsapp"]["problem"]==why and not w.store.people("owner")
a.on_event({"ev":"claim","ids":["77@lid","15550100001@s.whatsapp.net"],"mine":False}); s=G(c); assert s["whatsapp"]["me"]=="15550100001" and s["whatsapp"]["met"] and s["phone"] and "admin" in said()[-1] and a.claim is None
a.on_event({"ev":"claim","ids":["15550100666@s.whatsapp.net"],"mine":False}); assert G(c)["whatsapp"]["me"]=="15550100001"      # once
# another owner needs the passphrase, and the code runs out
P(c,"/claim",{"passphrase":""},400); assert a.claim is None; P(c,"/claim",{"passphrase":PW}); a.claim["until"]=0; a.on_event({"ev":"claim","ids":["15550100666@s.whatsapp.net"],"mine":False}); assert G(c)["whatsapp"]["me"]=="15550100001"
# signing in with the phone
owner=lambda t:a.on_event({"ev":"command","from":"owner","id":"x","text":t})
n,thief=new(),new(); n.headers["user-agent"]="Mozilla/5.0 (Macintosh; Intel Mac OS X) Chrome/140 Safari/537"; x=P(n,"/phone"); code=next(iter(dr.waiting)); assert code in x["link"] and code not in str({k:y for k,y in x.items() if k not in("link","qr")})
assert P(n,"/phone/check",{"ticket":x["ticket"]})["state"]=="wait" and P(thief,"/phone/check",{"ticket":code})["state"]=="gone"
a.on_event({"ev":"command","from":kid,"id":"y","text":D.SIGN_IN+code}); time.sleep(.3); assert P(n,"/phone/check",{"ticket":x["ticket"]})["state"]=="wait"      # only the owner's number counts
OUT.clear(); owner(D.SIGN_IN+code.lower()); assert "Chrome on a Mac" in said()[-1] and a.inbox.empty() and not [m for m in a.activity.entries() if "Almirah" in str(m) and m["who"]=="owner"]
assert not G(thief)["signed_in"] and not G(n)["signed_in"]
assert P(n,"/phone/check",{"ticket":x["ticket"]})["state"]=="yes" and G(n)["here"] and P(n,"/phone/check",{"ticket":x["ticket"]})["state"]=="gone"       # once
owner(D.SIGN_IN+code); assert "no longer good" in said()[-1]
x=P(thief,"/phone"); code=list(dr.waiting)[-1]; dr.waiting[code]["until"]=0; owner(D.SIGN_IN+code); assert "no longer good" in said()[-1] and P(thief,"/phone/check",{"ticket":x["ticket"]})["state"]=="gone"
for _ in range(50): P(thief,"/phone")
assert len(dr.waiting)<=20
# with only the phone: not another owner, and not other settings
P(n,"/claim",{"passphrase":"nope nope nope"},400); P(n,"/settings",{"mode":"local"},400)
# "sign out" closes every page, for the owner only
a.on_event({"ev":"command","from":kid,"id":"z","text":"sign out"}); time.sleep(.3); assert G(n)["here"]; owner("Sign out"); assert not G(n)["signed_in"] and not G(c)["signed_in"] and v.is_open()
# the passphrase: signs in and opens, with a new session each time
old="planted-by-someone"; n=new(); n.cookies.set("vault_session",old); P(n,"/open",{"passphrase":"wrong words here"},400); P(n,"/open",{"passphrase":PW}); assert G(n)["here"] and old not in dr.sessions
# locked: the phone still signs in, but the vault stays shut
P(n,"/lock"); m=new(); x=P(m,"/phone"); owner(D.SIGN_IN+list(dr.waiting)[-1]); P(m,"/phone/check",{"ticket":x["ticket"]}); s=G(m); assert s["signed_in"] and not s["here"] and "people" not in s and m.get("/api/vault/backup").status_code==423
P(m,"/open",{"passphrase":PW}); assert G(m)["here"]
# after fifteen quiet minutes
for k in dr.visits: dr.visits[k]-=901
assert not G(m)["here"]; P(m,"/open",{"passphrase":PW}); P(m,"/leave"); assert not G(m)["signed_in"]
for _ in range(5): P(m,"/open",{"passphrase":"wrong words here"},400)
P(m,"/open",{"passphrase":PW},429)
a.state="reconnecting"; assert not G(m)["phone"]; P(m,"/phone",ok=400)
print("door: all passed")
