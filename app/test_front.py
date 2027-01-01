"""python test_front.py: behind a front door Almirah has no WhatsApp program of its own, and otherwise does the same; without one, nothing changes."""
import json,os,socket,tempfile,threading,time
from pathlib import Path
T=tempfile.mkdtemp(dir="/tmp"); os.environ["VAULT_PRIVATE"]=T+"/p"; os.environ.pop("FRONT_SOCKET",None)
import main as w, vault as V
V.COST["n"]=2**14; v,a=w.vault,w.agent; v.create("four made up words"); a.desk.model=a.desk.planner=None
me=v.save_person(None,"Arun Test",[],"",True); mom=v.save_person(None,"Meena Test",[],"919000000001"); v.add_file(v.save_doc(None,mom,"Passport",[],"NUM-1"),b"%PDF-1.4"); w.store.set_people("owner",["919000000009@s.whatsapp.net"]); w.store.set_note("met","1")
def until(f,s=8):
    end=time.time()+s
    while not f() and time.time()<end: time.sleep(.02)
    assert f()
# off, as for everyone who doesn't set it: it starts its own program, and only if it was linked
started=[]; start=a.start; a.start=lambda:started.append(1); a.resume(); assert not started and not a.linked(); (Path(T)/"p/agent").mkdir(exist_ok=True); old=Path(T)/"p/agent/linked"; old.touch(); a.resume(); assert started and a.linked(); a.start=start
# the made-up front door
S=socket.socket(socket.AF_UNIX); S.bind(T+"/f.sock"); S.listen(1); a.front=T+"/f.sock"; assert not a.linked(); a.resume(); GOT=[]
def door():
    c,_=S.accept(); r=c.makefile("r")
    def read():
        for l in r: GOT.append(json.loads(l))
    threading.Thread(target=read,daemon=True).start(); return c,(lambda **e:c.sendall((json.dumps(e)+"\n").encode()))
c,say=door(); until(lambda:GOT); assert GOT[0]["cmd"]=="people" and GOT[0]["people"][mom]==["919000000001@s.whatsapp.net"]
say(ev="state",state="off",qr=None,linked=False); a.start(); until(lambda:GOT[-1]["cmd"]=="start"); assert a.process is None
say(ev="state",state="qr",qr="data:x",linked=False); until(lambda:a.state=="qr" and a.qr=="data:x"); say(ev="state",state="connected",qr=None,linked=True); say(ev="me",ids=["919000000077@s.whatsapp.net"]); until(lambda:a.linked() and a.number()=="919000000077" and a.ready())
GOT.clear(); say(ev="command",**{"from":mom,"id":"1","text":"my passport"}); until(lambda:any(g.get("file") and g["to"]==mom for g in GOT))
# how a message looks with the names hidden, and whether an answer is expected
GOT.clear(); say(ev="look",id="L1",text="call Meena test and arun on 9000000001"); until(lambda:GOT); assert GOT[0]=={"cmd":"looked","id":"L1","hidden":"call PERSON_1 and PERSON_2 on NUMBER_3","names":{"PERSON_1":"Meena test","PERSON_2":"arun","NUMBER_3":"9000000001"},"pending":False},GOT
say(ev="command",**{"from":"owner","id":"2","text":"list"}); until(lambda:len(GOT)>1); say(ev="look",id="L2",text="PERSON_9 and meenas pan"); until(lambda:GOT[-1]["cmd"]=="looked"); assert GOT[-1]["pending"] and GOT[-1]["hidden"]=="PERSON 9 and PERSON_1's pan" and GOT[-1]["names"]=={"PERSON_1":"meena"}
v.close(); say(ev="look",id="L3",text="meena 9000000001"); until(lambda:GOT[-1]["id"]=="L3"); assert GOT[-1]["hidden"]=="meena NUMBER_1" and not GOT[-1]["pending"]; v.unlock("four made up words")
# it goes away and comes back. Then it is logged out there; the admin stays, and the old program's own login isn't touched
c.shutdown(2); c.close(); until(lambda:a.state=="reconnecting"); assert a.linked(); GOT.clear(); c,say=door(); until(lambda:GOT); assert GOT[0]["cmd"]=="people"; say(ev="state",state="connected",qr=None,linked=True); until(lambda:a.state=="connected")
threading.Timer(.3,lambda:say(ev="state",state="logged_out",qr=None,linked=False)).start(); a.logout(); until(lambda:a.state=="logged_out"); assert not a.linked() and GOT[-1]["cmd"]=="logout" and a.number()=="" and w.store.people("owner") and old.exists()
print("front: all passed",flush=True); os._exit(0)
