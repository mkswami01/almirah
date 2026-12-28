"""python test_settings.py: local or hybrid, with stand-ins for the AI services on this computer."""
import json,os,tempfile,threading,time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
T=tempfile.mkdtemp(); os.environ["VAULT_PRIVATE"]=T+"/p"; os.environ["HTTP_PROXY"]=os.environ["http_proxy"]="http://127.0.0.1:9"
import vault as V, main as w, services as S, planner as P, papers, local_model as LM, settings
from fastapi.testclient import TestClient
V.COST["n"]=2**14; PW="four made up words"; v,a=w.vault,w.agent; GOT=[]; SAY={}
class H(BaseHTTPRequestHandler):
    def log_message(s,*x): pass
    def do_POST(s):
        b=json.loads(s.rfile.read(int(s.headers["Content-Length"]))); GOT.append((s.path,dict(s.headers),b)); time.sleep(SAY.get("wait",0))
        if SAY.get("code"): s.send_response(SAY["code"]); s.send_header("Location","http://127.0.0.1:%d/stolen"%port); s.end_headers(); return
        t=SAY.get("text",json.dumps(SAY.get("form"))); r={"stop_reason":SAY.get("stop","end_turn"),"content":[{"type":"thinking","thinking":""},{"type":"text","text":t}]} if s.path.endswith("/messages") else {"choices":[{"message":{"content":t}}]}
        s.send_response(200); s.end_headers(); s.wfile.write(json.dumps(r).encode())
    def do_GET(s): GOT.append((s.path,dict(s.headers),None)); s.send_response(200); s.end_headers()
srv=ThreadingHTTPServer(("127.0.0.1",0),H); port=srv.server_port; threading.Thread(target=srv.serve_forever,daemon=True).start(); U=f"http://127.0.0.1:{port}"
def no(f,*x,has=""):
    try: f(*x)
    except (S.ServiceError,V.VaultError,LM.ModelError) as e: assert has in str(e),(has,str(e)); return str(e)
    raise SystemExit("allowed")
# addresses: https for the cloud, only the home network for your own model
for u in ("http://api.example.com","ftp://x","https://","nonsense","https://a:b@x.com","https://x.com?k=1","https://x .com"): no(S.check,u,False)
for u in ("http://8.8.8.8/v1","https://1.1.1.1","http://[2606:4700::1111]/","http://[::ffff:8.8.8.8]/","http://0.0.0.0","http://224.0.0.1","http://x:99999"): no(S.check,u,True)
for u in ("http://127.0.0.1:1/v1","http://192.168.1.20:11434/v1","http://10.0.0.5","http://localhost:1","http://[::1]:1"): S.check(u,True)
import socket; real=socket.getaddrinfo; socket.getaddrinfo=lambda h,*x,**k:[(2,1,6,"",("192.168.1.9",80)),(2,1,6,"",("8.8.8.8",80))] if h=="two.example" else real(h,*x,**k); no(S.check,"http://two.example",True,has="home network"); socket.getaddrinfo=real
assert S.tidy(" https://x.com/v1/chat/completions/ ")=="https://x.com/v1" and S.tidy("https://api.anthropic.com/v1/messages")=="https://api.anthropic.com"
# both kinds of service. (home=True: plain http, only for this test)
f=P._form(["PERSON_1"]); good={"want":"send_file","documents":[{"person":"PERSON_1","kind":"passport","words":""}]}; SAY["form"]=good
assert S.ask("claude",U,"claude-sonnet-5-6","tok-1","sys","msg",f,5,True)==good; p,h,b=GOT[-1]; assert p=="/v1/messages" and h["X-Api-Key"]=="tok-1" and h["Anthropic-Version"] and b["output_config"]["effort"]=="low" and "maxItems" not in str(b) and "maxLength" not in str(b) and b["output_config"]["format"]["schema"]["properties"]["want"]["type"]=="string"
S.ask("claude",U+"/v1","claude-haiku-4-5","t","s","m",f,5,True); assert GOT[-1][0]=="/v1/messages" and "effort" not in GOT[-1][2]["output_config"]
assert S.ask("openai",U+"/v1","some-model","tok-2","sys","msg",f,5,True)==good; p,h,b=GOT[-1]; assert p=="/v1/chat/completions" and h["Authorization"]=="Bearer tok-2" and b["response_format"]["json_schema"]["strict"]
SAY["text"]="```json\n"+json.dumps(good)+"\n```"; assert S.ask("openai",U,"m","","s","m",f,5,True)==good and "Authorization" not in GOT[-1][1]
A=lambda s="openai",t=5:S.ask(s,U,"m","SECRET-TOKEN","s","SECRET-MESSAGE",f,t,True)
for t in ("sure, here you go","[1]","null"): SAY["text"]=t; no(A,has="fill in the form")
del SAY["text"]; SAY["stop"]="refusal"; no(A,"claude",has="finish"); del SAY["stop"]
for code,has in ((401,"token"),(404,"model"),(429,"many"),(500,"500"),(302,"another address"),(307,"another address")): SAY["code"]=code; n=len(GOT); e=no(A,has=has); assert "SECRET" not in e and len(GOT)==n+1
del SAY["code"]; SAY["wait"]=1.5; no(A,"openai",.3,has="too long"); SAY.clear(); SAY["form"]=good
# choosing: starts local; what is saved needs the passphrase and is encrypted
c=TestClient(w.app,base_url="https://t"); X={"X-Family-Vault":"1"}
def Q(u,j,ok=200):
    r=c.post("/api/vault"+u,json=j,headers=X); assert r.status_code==ok,(u,r.status_code,r.text); return r.json()
v.create(PW); assert w.settings.get()["mode"]=="local" and not a.planner.ready("owner"); Q("/open",{"passphrase":PW})
hyb={"mode":"hybrid","service":"openai","url":"https://ai.example.com/v1/","model":"m1","token":"tok-SECRET-9"}
Q("/settings",hyb,400); Q("/settings",{**hyb,"passphrase":"wrong words here"},400); assert not a.planner.ready("owner")
for bad in ({"url":"http://ai.example.com"},{"model":""},{"token":""},{"token":"a b"},{"own_url":"http://8.8.8.8/v1","own_model":"x"},{"own_url":U}): Q("/settings",{**hyb,"passphrase":PW,**bad},400)
Q("/settings",{**hyb,"passphrase":PW}); assert a.planner.ready("owner") and not a.planner.ready("someone")
shown=c.get("/api/vault").json()["settings"]; assert shown["has_token"] and "SECRET" not in c.get("/api/vault").text and shown["url"]=="https://ai.example.com/v1"
assert not [f for f in __import__("pathlib").Path(T).rglob("*") if f.is_file() and (b"SECRET" in f.read_bytes() or b"ai.example" in f.read_bytes())]
# the saved token only ever goes where it was saved for
Q("/settings",{**hyb,"passphrase":PW,"token":"","family":True,"model":"m2"}); assert w.settings.get()["token"]=="tok-SECRET-9" and a.planner.ready("someone")
for other in ({"url":"https://evil.example.com"},{"service":"claude"}): Q("/settings",{**hyb,**other,"token":"","passphrase":PW},400); Q("/settings/test",{**hyb,**other,"token":""},400)
# a message: hidden names out, a plan back. When it fails, the local model
me=v.save_person(None,"Arun Test",[],"",True); mom=v.save_person(None,"Meena Test",[],"919000000001"); SENT=[]; keep=S.post
S.post=lambda url,body,headers,seconds,home=False:(SENT.append((url,body,headers)),{"choices":[{"message":{"content":json.dumps(good)}}]})[1]
plan=a.planner.plan("owner","meena's passport from 1234567890"); assert plan["want"]=="send_file" and plan["who"]["PERSON_1"][0]=={mom}; u,b,h=SENT[0]; assert u=="https://ai.example.com/v1/chat/completions" and "meena" not in str(b).lower() and "1234567890" not in str(b) and h=={"Authorization":"Bearer tok-SECRET-9"}
r=Q("/settings/test",{**hyb,"token":""}); assert r["good"] and "Meena" not in str(SENT[-1]); good["documents"][0]["kind"]="pan"; assert not Q("/settings/test",{**hyb,"token":""})["good"]; good["documents"][0]["kind"]="passport"
def boom(*x,**k): raise S.ServiceError("no")
S.post=boom; assert a.planner.plan("owner","another thing") is None and not a.planner.ready("owner"); assert "no" in Q("/settings/test",hyb,400)["detail"]
Q("/settings",{**hyb,"token":"","passphrase":PW}); assert a.planner.ready("owner")      # saving tries again
v.close(); assert not a.planner.ready("owner") and w.settings.get()["mode"]=="local" and w.settings.own()=={}; v.unlock(PW); assert a.planner.ready("owner")
# back to local: the token is gone, and nothing more goes out
Q("/settings",{**hyb,"mode":"local","passphrase":PW}); assert w.settings.get()["token"]=="" and not a.planner.ready("owner"); S.post=keep
# Claude Code: a token in .env counts until something is saved. Otherwise it has to be signed in, and it is never the family's
P.TOKEN="x"; assert not a.planner.ready("owner"); (v.folder/"settings.bin").unlink(); assert a.planner.ready("owner") and w.settings.shown()["service"]=="code" and not a.planner.ready("someone"); Q("/settings",{"mode":"local","passphrase":PW}); assert not a.planner.ready("owner"); P.TOKEN=""
code={"mode":"hybrid","service":"code"}; P.program=lambda:""; assert "isn't on" in Q("/settings",{**code,"passphrase":PW},400)["detail"] and not w.settings.shown()["code"]
P.program=lambda:"/x/claude"; RUN=[]; ON=[False]
def run(args,own,message=""): RUN.append((args,own,message)); return {"loggedIn":ON[0]} if args[0]=="auth" else {"is_error":False,"structured_output":{**good,"things":[],"when":""}}
P._run=run; assert "claude auth login" in Q("/settings",{**code,"passphrase":PW},400)["detail"] and not a.planner.ready("owner"); Q("/settings/test",code,400)
ON[0]=True; assert Q("/settings/test",code)["good"]; Q("/settings",{**code,"family":True,"passphrase":PW}); assert a.planner.ready("owner") and not a.planner.ready("someone") and w.settings.get()["token"]==""
plan=a.planner.plan("owner","meena's passport"); assert plan["want"]=="send_file" and RUN[-1][1] is True and "meena" not in str(RUN[-1]).lower()
P.KEY="k"; assert a.planner.ready("someone"); a.planner.plan("someone","meena's passport"); assert RUN[-1][1] is False; P.KEY=""
P.MODEL="off"; assert not a.planner.ready("owner") and not w.settings.shown()["code"]; P.MODEL="m"
# a model of your own at home reads documents and messages; nothing is started here
Q("/settings",{"mode":"local","own_url":U+"/v1","own_model":"eyes","passphrase":PW}); read={"kind":"passport","country":"India","name":"ARUN TEST","number":"Z4817263","expiry_printed":"14/03/2031","code_lines":""}
SAY["form"]=read; GOT.clear(); r=Q("/settings/test?own=true",{**hyb,"token":"","own_url":U+"/v1","own_model":"eyes"}); assert r["good"] and GOT[0][2]["model"]=="eyes" and "image_url" in str(GOT[0][2]) and "Authorization" not in GOT[0][1]
SAY["form"]={**read,"number":"Z481"}; assert not Q("/settings/test?own=true",{"mode":"local","own_url":U,"own_model":"eyes"})["good"]; SAY["form"]={}; Q("/settings/test?own=true",{"mode":"local","own_url":U,"own_model":"eyes"},400)
SAY["form"]={"want":"send"}; assert LM.LocalModel.own()["model"]=="eyes"
with LM.LocalModel() as m: assert m.ask("s","u",{"type":"object","properties":{}},50)=={"want":"send"}
assert LM.LocalModel.process is None and LM.LocalModel.users==0
SAY["code"]=500
with LM.LocalModel() as m: no(m.ask,"s","u",{},5)
print("settings: all passed")
