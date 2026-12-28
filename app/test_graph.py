"""python test_graph.py: nothing leaves this computer, even if its settings ask LangGraph's cloud tracing to run."""
import os,socket,tempfile,time
os.environ.update(LANGSMITH_TRACING="true",LANGCHAIN_TRACING_V2="true",LANGSMITH_API_KEY="made-up",LANGCHAIN_API_KEY="made-up",LANGSMITH_ENDPOINT="https://example.invalid",LANGSMITH_PROJECT="x")
WENT=[]
def no(name,keep):
    def f(*a,**k):
        where=a[1] if name.startswith("connect") else a[0]
        if str(where[0] if isinstance(where,tuple) else where) not in ("127.0.0.1","localhost","::1"): WENT.append((name,where)); raise OSError("no network in this test")
        return keep(*a,**k)
    return f
for n in ("connect","connect_ex"): setattr(socket.socket,n,no(n,getattr(socket.socket,n)))
socket.getaddrinfo=no("getaddrinfo",socket.getaddrinfo)
T=tempfile.mkdtemp(); os.environ.update(VAULT_PRIVATE=T+"/p")
import main as w, agent as A, graph, threading
from langsmith import utils
assert not utils.tracing_is_enabled() and "LANGSMITH_API_KEY" not in os.environ and "LANGSMITH_ENDPOINT" not in os.environ
v,a=w.vault,w.agent; v.create("four made up words"); a._tell=lambda **k:None
me=v.save_person(None,"Arjun",[],"",True); mom=v.save_person(None,"Meena",[],"919000000002"); v.set_calls(mom,{me:["mom"]}); v.save_doc(None,mom,"Aadhaar card",[],"4444 5555 6666")
class M:
    def __init__(s,linger=0): pass
    def __enter__(s): return s
    def __exit__(s,*x): pass
    def ask(s,sy,u,f,n): return {"person":"","want":"send","docs":[]}
A.LocalModel=M
os.environ["LANGSMITH_TRACING"]="true"; utils.get_env_var.cache_clear() if hasattr(utils.get_env_var,"cache_clear") else None   # switched on later: still off inside a run
for t in ("mom's aadhaar number","mom's blood group","how tall is everest","list","1"): a.run(who="owner",text=t,group="",id="")
a.run(who=mom,text="my aadhaar card",group="",id="")
time.sleep(3)
assert not WENT,WENT
assert not [t.name for t in threading.enumerate() if "langsmith" in t.name.lower() or "tracing" in t.name.lower()]
print("graph: all passed")
