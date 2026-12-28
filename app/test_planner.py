"""python test_planner.py: Claude plans, this computer does it. With a stand-in for Claude that says what we tell it to."""
import json,os,stat,subprocess,tempfile,time,re
from pathlib import Path
T=tempfile.mkdtemp(); os.environ.update(VAULT_PRIVATE=T+"/p",SOMETHING_ELSE="other-secret",AGENT_CLAUDE_TOKEN="own-token",AGENT_API_KEY="")
import main as w, agent as A, planner as P, desk as K
assert "AGENT_CLAUDE_TOKEN" not in os.environ and P.TOKEN=="own-token"      # nothing else started here gets it
REAL=P._ask
v,a=w.vault,w.agent; v.create("four made up words"); OUT=[]; a._tell=lambda **k:OUT.append(k)
me=v.save_person(None,"Arun Test",[],"",me=True); mom=v.save_person(None,"Meena Test",["Meenakshi"],"919000000001"); dad=v.save_person(None,"Ravi Test",[],"919000000002"); bro=v.save_person(None,"Kiran Test",[],"")
two=v.save_family(None,"Side B"); one=next(f for f in v.families() if f!=two); sue=v.save_person(None,"Sushila Other",[],"919000000003",families=[two])
v.set_calls(mom,{me:["mom","Chinni"],dad:["wife"]}); v.set_calls(dad,{me:["dad"],mom:["husband"]}); v.set_calls(bro,{me:["brother"],mom:["son"]})
def D(p,t,n,e="",words=(),f=1):
    i=v.save_doc(None,p,t,list(words),n,e)
    if f: v.add_file(i,b"%PDF-1.4 "+t.encode())
    return i
D(mom,"Aadhaar front and back","NUM-MA"); D(mom,"SBI pension book","NUM-MP"); D(dad,"Aadhaar card","NUM-DA"); D(dad,"Passport","NUM-DP","2030-02-01"); D(dad,"Star health policy","NUM-DH","2031-02-01"); D(dad,"HDFC bank passbook","NUM-H"); D(dad,"SBI account","NUM-S")
D(me,"Passport","NUM-MEP"); D(bro,"Car RC book","NUM-RC"); blue=D(bro,"Blue folder","NUM-B"); D(sue,"Secret passport","NUM-SP","2031-01-01")
SENT=[]; SAY={}; LOCAL=[]
def ask(message,form,own):
    SENT.append((message,form,own)); SAY.get("hook",lambda:0)()
    if SAY.get("boom"): raise subprocess.TimeoutExpired("x",1)
    return P._checked({"want":SAY["want"],"documents":SAY["documents"]},form)
P._ask=ask
class M:
    def __init__(s,linger=0): pass
    def __enter__(s): return s
    def __exit__(s,*x): pass
    def ask(s,sy,u,f,n): LOCAL.append(u); return {"person":"","want":"not_documents","docs":[]} if "want" in f["properties"] else 1/0
A.LocalModel=M
w.store.set_note("met","1"); a.folder.mkdir(exist_ok=True); (a.folder/"linked").touch()
def S(who,text,want="other",*docs,**k):
    SAY.clear(); SAY.update(want=want,documents=[dict(person=p,kind=i,words=x) for p,i,x in docs],**k); SENT.clear(); LOCAL.clear(); OUT.clear()
    with a.activity.message(who,text): a.run(who=who,text=text,group="",id="")
    r=[o for o in OUT if o["to"]==who]; return r[-1]["text"] if r else None
steps=lambda:[s["code"] for s in a.activity.entries()[0]["steps"]]
# clear questions still need nobody
assert "Ravi Test: Passport" in S("owner","dad's passport") and not SENT and OUT[-1]["file"]
# one exact document: sent at once. Claude saw no name, title, number or result, and only once
r=S("owner","where's that hospital paper of meena's hubby ravi","send_file",("PERSON_2","health_insurance","")); assert "Star health" in r and OUT[-1]["file"] and len(SENT)==1 and not LOCAL,(r,SENT)
assert SENT[0][0]=="Message: where's that hospital paper of PERSON_1's hubby PERSON_2" and SENT[0][2] is True,SENT[0][0]
assert steps()==["sender","vault","rules","claude","match","send","reply"] and "Sent to Claude: Message: where's that hospital paper of PERSON_1's" in a.activity.entries()[0]["steps"][3]["detail"]
r=S("owner","the cashless thing for dad, i need the policy no quickly man","send_number",("father","health_insurance","")); assert r.endswith("NUM-DH") and "file" not in OUT[-1]
# not exact: asked, never sent
assert "Did you mean" in S("owner","dads thing for the IRS form","send_file",("father","tax","")) or "don't see" in OUT[-1]["text"]
r=S("owner","that blue thing of my brother with papers","send_file",("brother","other","blue")); assert "Did you mean *Kiran Test: Blue folder" in r and not any("file" in o for o in OUT); assert "Blue folder" in S("owner","yes") and OUT[-1]["file"] and not SENT
assert "Did you mean these?" in S("owner","dad id proof whichever","send_file",("father","any_photo_id",""))
r=S("owner","dads bank thingy","send_file",("father","bank","")); assert "HDFC" in r and "SBI" in r; assert "HDFC" in S("owner","dads bank thingy from hdfc","send_file",("father","bank","HDFC")) and OUT[-1]["file"]
assert "Whose" in S("owner","need some aadhaar thingy","send_file",("unsaid","aadhaar",""))
# a wrong plan about whose it is: the rules read another name, so it asks
assert "Did you mean" in S("owner","mom needs the retirement thing","send_file",("father","health_insurance",""))
# nothing like it
r=S("owner","mom's shiny visa thing","send_file",("mother","visa","")); assert r.startswith("I don't see that in the vault for Meena Test") and "pension" in r
# another family: never found, never mentioned, and the name is hidden from Claude all the same
for q in ("sushila's passport thingy","sushila other secret passport blah"):
    r=S(mom,q,"send_file",("PERSON_1","passport","")); assert "Sushila" not in (r or "") and "Secret" not in (r or "") and not SENT
P.KEY="family-key"
for docs in ([("PERSON_1","passport","")],[("everyone","passport","secret")],[("everyone","all","")],[("unsaid","other","secret")],[("me","passport","")],[("mother","passport","")]):
    r=S(mom,"sushila's passport thingy of the drawer","send_file",*docs); assert SENT and "ushila" not in SENT[0][0].lower() and not SENT[0][2]; assert r and "Sushila" not in r and "Secret" not in r and "NUM-SP" not in r,(docs,r)
    assert not any("file" in o and b"Secret" in __import__("base64").b64decode(o["file"]) for o in OUT)
assert "Secret" in S("owner","the passport thingy of sushila","send_file",("PERSON_1","passport",""))          # you see everything
# no key for the family: the local model, and nothing goes out
P.KEY=""; S(mom,"husband health cover thingy","send_file",("husband","health_insurance","")); assert not SENT and LOCAL
P.KEY="family-key"; assert "Star health" in S(mom,"husband health cover thingy","send_file",("husband","health_insurance","")) and OUT[0]["to"]=="owner" and "got" in OUT[0]["text"] or OUT[-1].get("file")
# access taken away while Claude was thinking
r=S(mom,"husband health cover thingy","send_file",("husband","health_insurance",""),hook=lambda:v.save_person(dad,"Ravi Test",[],"919000000002",families=[two])); assert "Star" not in r and "Ravi" not in r,r
v.save_person(dad,"Ravi Test",[],"919000000002",families=[one])
v.block(mom,True); assert S(mom,"husband health cover thingy","send_file",("husband","health_insurance","")) is None and not SENT; v.block(mom,False)
# a flood from one phone doesn't become a bill
a.desk.questions.clear()
for i in range(40): S(mom,f"that thingy {chr(97+i%26)*3} of the drawer","send_file",("me","visa",""))
assert not SENT and len(a.desk.questions[mom])==K.QUESTIONS; a.desk.questions.clear()
# names and numbers in a message that isn't about documents are hidden too
r=S("owner","remind me to call Sushila on 90000 00003 friday at 5pm"); assert SENT[0][0]=="Message: remind me to call PERSON_1 on NUMBER_1 friday at 5pm" and len(SENT)==1 and not LOCAL and not OUT[-1].get("file"),(r,SENT)
assert "Star health" in S("owner","నాన్న ఆసుపత్రి పేపర్","send_file",("father","health_insurance","")) and len(SENT)==1 and OUT[-1]["file"]
assert S("owner","how tall is everest")==K.HELP and len(SENT)==1 and not LOCAL
# Claude is away: the local model does it, and Claude isn't tried again for two minutes
S("owner","mom's shiny thing",boom=1); assert len(SENT)==1 and LOCAL and any("One moment" in o["text"] for o in OUT)
S("owner","that rice paper"); assert not SENT and LOCAL; a.planner.paused=0
S("owner","that rice paper"); assert SENT and not LOCAL
P.MODEL="off"; S("owner","that rice paper"); assert not SENT and LOCAL; P.MODEL="claude-sonnet-5-6"
# locked: the names to hide are in the vault, so nothing goes out
v.close(); assert "locked" in S("owner","call Sushila tomorrow") and not SENT; S(mom,"husband health cover thingy"); assert not SENT; v.unlock("four made up words")
# hiding
def H(t):
    h=P.Hidden(v.people()); x=h.hide(t); return x,h
for t in ("Meena's","meenas","MEENA","Meenakshi","Chinni","Mina","meenaa's","Ｍeena","Meena Test","sushila OTHER","Sushla","Raavi","kiran,ravi;meena","(Ravi)","Test"):
    x,h=H(t+" passport for 1234 5678 9012"); assert not re.search(r"m[ie]+na|chinni|sush|ra+vi|kiran|\btest\b|other|1234",x,re.I),(t,x)
assert H("mom and dad's aadhaar on 2027-01-05 at 5")[0]=="mom and dad's aadhaar on 2027-01-05 at 5" and H("PAN ABCDE1234F, r5170368")[0]=="PAN NUMBER_1, NUMBER_2" and H("Meena Test and Ravi Test")[0]=="PERSON_1 and PERSON_2"
x,h=H("PERSON_1 and Meena"); assert "eena" not in x
s=time.time(); H("a"*200000); H("1a"*50000); H("1 "*50000); assert time.time()-s<5,time.time()-s
S("owner","x"*480+" and then Sushila's thing with papers"); assert all(z not in SENT[0][0].lower() for z in ("sush","ushi"))
# only what the form allows
f=P._form(["PERSON_1"]); g=P._checked(dict(want="send_file",documents=[dict(person="PERSON_9",kind="pan",words=""),dict(person="me",kind="bomb",words=""),dict(person="me",kind="pan",words=None)]),f); assert len(g["documents"])==1
try: P._checked(dict(want="delete_everything"),f); raise SystemExit("allowed")
except ValueError: pass
# the program itself: its own token only, no tools, nothing kept, and the message isn't on the command line
B=Path(T,"bin"); B.mkdir(); (B/"claude").write_text('#!/bin/sh\n/usr/bin/env > "%s/env"; printf "%%s\\n" "$@" > "%s/args"; cat > "%s/in"\necho \'{"is_error":false,"structured_output":{"want":"list_documents","documents":[]}}\'\n'%(T,T,T)); (B/"claude").chmod(0o755); os.environ["PATH"]=f"{B}:{os.environ['PATH']}"
for own in (True,False):
    assert REAL("Message: hello-there",f,own)["want"]=="list_documents"; e=Path(T,"env").read_text(); g=Path(T,"args").read_text()
    assert "other-secret" not in e and ("own-token" in e)==own and ("family-key" in e)==(not own) and "hello-there" not in g and "--no-session-persistence" in g and "\n--tools\n\n" in g and Path(T,"in").read_text()=="Message: hello-there"
(B/"claude").write_text("#!/bin/sh\necho '{\"is_error\":true,\"result\":\"limit\"}'\n")
os.environ["CLAUDE_CONFIG_DIR"]="/own/place"; P.TOKEN=""   # without a token: its own sign-in, and nobody else's key
(B/"claude").write_text('#!/bin/sh\n/usr/bin/env > "%s/env"\necho \'{"loggedIn":true}\'\n'%T); assert P.signed_in(); e=Path(T,"env").read_text(); assert "CLAUDE_CONFIG_DIR=/own/place" in e and "OAUTH" not in e and "family-key" not in e; P.TOKEN="own-token"
(B/"claude").write_text("#!/bin/sh\necho '{\"is_error\":true,\"result\":\"limit\"}'\n")
P._ask=REAL; S("owner","that rice paper"); assert LOCAL and a.planner.paused>time.time(); a.planner.paused=0; P._ask=ask
assert "Star health" in S("owner","the cashless hospital thing for dad ji","send_file",("father","health_insurance","")) and OUT[-1]["file"] and len(SENT)==1
assert S("owner","thanks")=="👍" and S("owner","ok")=="👍" and S("owner","good morning")==K.HELP and not SENT
for _ in range(2): S("owner","dads thing for the IRS form","send_file",("father","tax","")); assert SENT      # asked again, it looks again
# the readable log has none of it
log=(Path(T)/"p/steps.log").read_text(); assert not re.search(r"sushila|meena|PERSON|eggs|passport|everest",log,re.I) and "want=send_file" in log and "why=TimeoutExpired" in log
# kinds: from the title, or as chosen on the vault page
K_=lambda t,k="":P.kind_of({"title":t,"words":[],"kind":k})
for t,k in dict(zip(("Mom's Aadhar front","E-Aadhaar","Star health policy","Car insurance","LIC policy","Life certificate for pension","House sale deed","Flat registration","Car RC book","Passport new","Passport size photos","OCI","H1B visa","Green card","I-94","PAN","Colorado DL","Term insurance","Home insurance","Form 16","SBI pension book","SBI passbook","Voter ID","Will","Blue folder"),("aadhaar","aadhaar","health_insurance","vehicle_insurance","life_insurance","pension","property","property","vehicle_registration","passport","other","oci","us_immigration","us_immigration","us_immigration","pan","driving_licence","life_insurance","other_insurance","tax","pension","bank","voter_id","will","other"))).items(): assert K_(t)==k,(t,K_(t),k)
assert K_("Blue folder","tax")=="tax" and set(k for k,_ in P.TITLES)<=set(P.KINDS)
v.save_doc(blue,bro,"Blue folder",[],"NUM-B",None,"tax"); assert next(d for d in v.docs() if d["id"]==blue)["kind"]=="tax"; v.save_doc(blue,bro,"Blue folder",[],"NUM-B"); assert next(d for d in v.docs() if d["id"]==blue)["kind"]=="tax"
print("planner: all passed")
