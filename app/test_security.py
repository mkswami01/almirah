"""python test_security.py: what the security review found, so it can't come back."""
import os,subprocess,tempfile
T=tempfile.mkdtemp(); os.environ["VAULT_PRIVATE"]=T+"/p"
import main as w, papers, vault as V
from fastapi.testclient import TestClient
V.COST["n"]=2**14; PW="four made up words"; v=w.vault; v.create(PW); H={"X-Family-Vault":"1"}; B=lambda:TestClient(w.app,base_url="https://t")
one,two=B(),B(); go=lambda c,u,j,h=H:c.post("/api/vault"+u,json=j,headers=h).status_code
# a new passphrase signs out every other browser, not this one
assert go(one,"/open",{"passphrase":PW})==go(two,"/open",{"passphrase":PW})==200; x=w.door.knock("x")
assert go(one,"/passphrase",{"passphrase":"wrong wrong wrong","new":"another four made words"})==400 and two.get("/api/vault").json()["signed_in"]
assert go(one,"/passphrase",{"passphrase":PW,"new":"another four made words"})==200 and one.get("/api/vault").json()["here"] and not two.get("/api/vault").json()["signed_in"] and w.door.collect(x["ticket"])=="gone"
# nobody can make it read a huge request, with or without its size
big=b"{"+b" "*300_000; J={"Content-Type":"application/json",**H}
for c in (one,B()):
    for data in (big,(big[i:i+9999] for i in range(0,len(big),9999))): assert c.post("/api/vault/open",content=data,headers=J).status_code==413
assert B().post("/api/vault/file",content=big,headers=H).status_code==401==B().post("/api/vault/restore",content=big,headers=H).status_code
assert one.get("/vault").status_code==200 and "default-src 'none'" in one.post("/api/vault/open",content=big,headers=J).headers["content-security-policy"]
# files: only one of that document can be removed, and up to 15 MB still works
p=v.save_person(None,"Arun Test",[],"",True); a,b=(v.save_doc(None,p,t,[],"") for t in ("One","Two"))
assert one.post("/api/vault/file",content=b"%PDF-1.4"+b"x"*3_000_000,headers={**H,"X-Doc":a}).status_code==200; f=v.docs()[0]["files"][0]["id"]
assert go(one,"/file/delete",{"id":b,"file":f})==400 and v.read_file(a,f) and go(one,"/file/delete",{"id":a,"file":"../catalog.bin"})==400 and go(one,"/file/delete",{"id":a,"file":f})==200 and not (v.files/f).exists()
# a PDF that never finishes opening is given up, so the next ones are read
def slow(*x,**k): raise subprocess.TimeoutExpired("pdftoppm",60)
real,papers.subprocess.run=papers.subprocess.run,slow
try: papers.pages(b"%PDF-1.4","application/pdf"); raise SystemExit("not given up")
except papers.Unreadable as e: assert "too long" in str(e)
finally: papers.subprocess.run=real
print("security: all passed")
