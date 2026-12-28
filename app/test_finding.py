"""python test_finding.py: the vault's desk with a model that can't be trusted."""
import os,tempfile,time,datetime as dt
from pathlib import Path
os.environ["VAULT_PRIVATE"]=tempfile.mkdtemp()+"/p"
import desk as K, finding, asking
from local_model import ModelError
from vault import Vault
v=Vault(Path(tempfile.mkdtemp())/"v"); v.create("a long enough passphrase")
me=v.save_person(None,"Arun Test",[], "",me=True); mom=v.save_person(None,"Meena Test",[],"919000000001"); dad=v.save_person(None,"Ravi Test",[],"919000000002"); two=v.save_family(None,"Side B"); sue=v.save_person(None,"Sue Other",[],"919000000003",families=[two])
v.set_calls(mom,{me:["mom"]}); v.set_calls(dad,{me:["dad"],mom:["husband"]})
PDF=b"%PDF-1.4 x"
def D(p,t,n,e=""):
    i=v.save_doc(None,p,t,[],n,e); v.add_file(i,PDF); v.save_found(i,[f["id"] for x in v.docs() if x["id"]==i for f in x["files"]],None); return i
ma=D(mom,"Aadhaar front","NUM-MA"); mp=D(mom,"SBI pension book","NUM-MP"); da=D(dad,"Aadhaar card","NUM-DA"); dh=D(dad,"Star health policy","NUM-DH","2030-02-01"); ol=D(me,"Colorado DL","NUM-OL"); sp=D(sue,"Secret passport","NUM-SP","2031-01-01")
SAW=[]; SAY={}; NOTE=[]; BUSY=[]
class M:
    def __enter__(s): return s
    def __exit__(s,*x): pass
    def ask(s,system,user,form,n):
        SAW.append(user); SAY.get("hook",lambda:0)()
        if SAY.get("boom"): raise ModelError("x")
        lines=user.split("\nMessage:")[0].splitlines(); want=SAY["titles"]
        return {"person":"","want":SAY["want"],"docs":[int(l.split(".")[0]) for l in lines if l.startswith("  ") and any(l.endswith(t) for t in want)]+SAY.get("extra",[])}
d=K.Desk(v,NOTE.append,M,lambda who,group:BUSY.append(who))
def answer(who,text): r=d.choice(who,text); return d.find(who,text) if r is None else r
def A(who,text,want="send",*titles,**k): SAY.clear(); SAY.update(want=want,titles=titles,**k); SAW.clear(); return answer(who,text)
T=lambda r:r[0]["text"] if r else r
# clear questions never wait for the model
assert A("owner","dad's aadhaar number")[0]["text"].endswith("NUM-DA") and not SAW and A(mom,"list") and not SAW and not BUSY
# loose ones do, and nothing is sent before a yes
r=A("owner","mom's pension thing","send","SBI pension book"); assert T(r)=="Did you mean *Meena Test: SBI pension book*? Reply yes." and "file" not in r[0] and BUSY==["owner"],r
r=answer("owner","yes"); assert r[0]["file"]==PDF and "pension" in T(r); assert len(SAW)==1 and T(answer("owner","yes"))==T(answer("owner","2"))==K.HELP and len(SAW)==1      # once only, and a stray "yes" asks nobody
r=A("owner","dad is admitted, send his insurance","send","Star health policy"); assert "Star health" in T(r) and "Okay" in T(answer("owner","no")) and T(answer("owner","yes"))==K.HELP
r=A(mom,"husband health cover policy number","send","Star health policy"); assert "(number)" in T(r); r=answer(mom,"Yes."); assert T(r).endswith("NUM-DH") and "file" not in r[0] and NOTE[-1].startswith("🔐 Meena")
r=A("owner","both parents aadhaar please","send","Aadhaar front","Aadhaar card"); assert "1. Meena" in T(r) and "2. Ravi" in T(r) and "NUM" not in T(r); assert "Ravi" in T(answer("owner","2"))
A("owner","both parents aadhaar please","send","Aadhaar front","Aadhaar card"); assert len(answer("owner","yes"))==2
# "my" is the person asking, whatever the model says
r=A("owner","my driver's license number","send","Aadhaar card"); assert "Ravi" not in T(r) and "Colorado DL" in T(r),r
r=A("owner","my driver's license number","send","Colorado DL"); assert "Arun Test: Colorado DL* (number)" in T(r)
r=A(mom,"my retirement papers","send","Star health policy"); assert "Ravi" not in T(r),r
# the model never sees numbers, dates, or another family; and can't reach them
for who in ("owner",mom,dad,sue):
    A(who,"the blue passport thing from the drawer?","send","Secret passport"); u=SAW[0]; assert "NUM-" not in u and "2030" not in u and "2031" not in u
    assert ("Secret" in u or "Sue" in u)==(who in("owner",sue)) and ("Meena" in u)==(who!=sue),(who,u)
r=A(mom,"the blue passport thing from the drawer?","send",extra=[99,-1,0]); assert "Secret" not in T(r) and "Sue" not in T(r)
# access taken away while the model was thinking, or before the yes
r=A(mom,"husband health cover","send","Star health policy",hook=lambda:v.save_person(dad,"Ravi Test",[],"919000000002",families=[two])); assert "Star" not in T(r) and "Ravi" not in T(r),r
v.save_person(dad,"Ravi Test",[],"919000000002",families=["family"]); A(mom,"husband health cover","send","Star health policy"); v.save_person(dad,"Ravi Test",[],"919000000002",families=[two])
r=answer(mom,"yes"); assert "file" not in r[0] and "isn't in the vault" in T(r); v.save_person(dad,"Ravi Test",[],"919000000002",families=["family"])
A(mom,"husband health cover","send","Star health policy"); v.block(mom,True); assert answer(mom,"yes")==[]; v.block(mom,False)
# dates and lists
assert "expires Feb 1, 2030" in T(A("owner","when is dad's insurance due","expiry_date","Star health policy")) and "Feb 1, 2030" in T(A("owner","anything I need to renew soon?","expiring_soon"))
assert "Secret" not in T(A(mom,"anything I need to renew soon?","expiring_soon")) and "Secret" not in T(A(mom,"which papers are in there","list_documents"))
# what isn't about documents gets help, never a document
for t in ("milk and eggs","call the plumber tomorrow at 6","we are out of rice"): assert T(A("owner",t,"not_documents"))==K.HELP and SAW,t
# a document that can't be found is said so, with what there is; never "add groceries"
for q in ("tell me meena's aadhaar number please ji","meena voter id","give me ravi's pan","mom's voter id"):
    r=A("owner",q,"send"); assert "Reply with a number" in T(r) if "aadhaar" not in q else "Aadhaar front" in T(r) or "file" in r[0] or "NUM-MA" in T(r),(q,r)
assert "don't see that in the vault for Ravi" in T(A("owner","dad's blood group","not_documents")) and len(SAW)==1
# the family gets help, not a guess; the model failing is no disaster; not too many questions
assert "I can send family" in T(A(mom,"what's for dinner","not_documents")) and T(A(mom,"good morning")).startswith("I can send") and not SAW
assert "I can send" in T(A(mom,"that blue thing",boom=1)) and T(A("owner","any visa papers?",boom=1))==K.HELP
d.questions.clear()
for _ in range(40): A(sue,"the travel thing from the drawer","send","Secret passport")
assert not SAW and len(d.questions[sue])==K.QUESTIONS
v.close(); assert "locked" in T(A(mom,"the blue thing")) and not SAW and "locked" in T(answer("owner","dad's hospital thing"))
print("finding: all passed")
