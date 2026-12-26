from q3lib import *
c=json.load(open(B+"/swbase.json"))
def mem(t):
    ev=dict(l.split() for l in open("/sys/fs/cgroup/memory.events")); print("MEM",t,subprocess.run("free -m | sed -n 2,3p",shell=True,capture_output=True,text=True).stdout.replace("\n"," | "),"oom_kill",ev["oom_kill"],flush=True)
def v(name,split,sets,t):
    d=json.loads(json.dumps(c)); d["layer_split"]=split; json.dump(d,open(B+"/swv.json","w"),indent=1); cool()
    try: mk("swv.json")(name,sets,{},t)
    except Exception as e: print(name,"ERR",repr(e)[:200],flush=True)
    mem(name)
mem("before")
v("sw_32k","auto",{},(3000,8000,28000))
if "sw_32k" in open(B+"/swa.out").read().split("MEM before")[-1]: v("sw_131k","25",{"--max-context":"131072"},(122000,))
