import json,sys,time,subprocess,threading,os,random,string,re,urllib.request,signal
B="/root/qwen38"; PORT=8095
base=json.load(open(B+"/tuned.json"))
import fcntl
LOCK=open("/root/qwen38/bench.lock","w"); fcntl.flock(LOCK,fcntl.LOCK_EX|fcntl.LOCK_NB)
def text():
    out=[]
    for f in ["docs/DETAILS.md","docs/MULTI_GPU.md","README.md","docs/SECOND_GPU.md"]:
        p="/root/dev/Strata-v0242/"+f
        if os.path.exists(p): out.append(open(p,errors="ignore").read())
    return "\n".join(out)
T=text()
def post(content,mt=1):
    b={"model":"q","messages":[{"role":"user","content":content}],"max_tokens":mt,"temperature":0,"stream":False,"chat_template_kwargs":{"enable_thinking":False}}
    r=urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/chat/completions",data=json.dumps(b).encode(),headers={"Content-Type":"application/json","Authorization":"Bearer x"})
    return json.loads(urllib.request.urlopen(r,timeout=1200).read())
class Mon:
    def __enter__(s):
        s.p=subprocess.Popen(["nvidia-smi","dmon","-s","pucmt","-d","1"],stdout=subprocess.PIPE,text=True); s.l=[]
        s.t=threading.Thread(target=lambda:[s.l.append(x) for x in s.p.stdout]); s.t.start()
        s.c0=open("/proc/stat").readline().split()[1:]; s.t0=time.time(); return s
    def __exit__(s,*a):
        s.p.terminate(); s.t.join(); c1=open("/proc/stat").readline().split()[1:]
        d=[int(b)-int(a) for a,b in zip(s.c0,c1)]; s.cpu=100*(sum(d)-d[3]-d[4])/max(1,sum(d))
    def rep(s):
        h=[x for x in s.l if x.startswith("#")][0].replace("#","").split(); o=[]
        for g in "01":
            rows=[dict(zip(h,x.split())) for x in s.l if x.split()[:1]==[g]]
            f=lambda k:round(sum(float(r[k]) for r in rows if r.get(k,"-")!="-")/max(1,len(rows)))
            o.append(f"gpu{g} sm={f('sm')}% pwr={f('pwr')}W clk={f('pclk')} rx={f('rxpci')} tx={f('txpci')} t={max(int(r['gtemp']) for r in rows)}")
        return " | ".join(o)+f" | cpu={s.cpu:.0f}%"
def run(*a,**k):
    try: run_(*a,**k)
    except Exception as e: print(a[0],"ERR",repr(e)[:200],flush=True)
def run_(name,env,args=None,rm=(),cfg=None,sizes=(22000,66000),full=False):
    c=json.loads(json.dumps(base)); c.setdefault("env",{}).update(env)
    if cfg: c.update(cfg)
    a=c["args"]
    for k,v in (args or {}).items():
        if k in a: a[a.index(k)+1]=v
        else: a+=[k,v]
    for k in rm:
        i=a.index(k); del a[i:i+2]
    c["log"]=f"{B}/logs3/{name}.log"; os.makedirs(B+"/logs3",exist_ok=True)
    if os.path.exists(c["log"]): os.remove(c["log"])
    p=f"{B}/logs3/{name}.json"; json.dump(c,open(p,"w"),indent=1)
    r=subprocess.run([B+"/srv.sh","start",p,f"{B}/logs3/{name}.out",str(PORT)],capture_output=True,text=True,pass_fds=())
    if "READY" not in r.stdout: print(name,"FAIL",r.stdout[-600:]); return
    post("warm "+T[5000:11000])
    rec={"name":name,"pf":[]}
    for n in sizes:
        nonce="".join(random.choices(string.ascii_lowercase,k=10)); off=random.Random(n).randrange(0,20000)
        code="ZEBRA-7419"
        body=T[off:off+n]; m=len(body)//3
        q=f"{nonce}\n{body[:m]}\nСекретный код склада: {code}.\n{body[m:]}\n\nКакой секретный код склада? Ответь только кодом."
        with Mon() as mon: d=post(q,12)
        t=d["timings"]; ok=code in d["choices"][0]["message"]["content"]
        rec["pf"].append((t["prompt_n"],round(t["prompt_per_second"],1),ok)); print(name,t["prompt_n"],round(t["prompt_per_second"],1),"needle",ok,mon.rep(),flush=True)
    dec=[]
    for q in ["Напиши короткий абзац о зимнем утре в деревне.","Напиши на Python функцию слияния двух отсортированных списков с пояснением."]:
        d=post(q,160); dec.append(round(d["timings"]["predicted_per_second"],1)); s=d["choices"][0]["message"]["content"]
        if full: print("   >",s[:300].replace("\n"," "))
    print(name,"decode",dec,flush=True); rec["dec"]=dec
    open(B+"/logs3/res.jsonl","a").write(json.dumps(rec)+"\n")
TURBO={'STRATA_DENSE_MMQ':'1','STRATA_HC_PREFILL_Q8_MMQ':'1','STRATA_MMQ_SWPIPE':'1','STRATA_GDN_PIPE':'1','STRATA_QSA_INT8_DP4A':'1','STRATA_SELECT_SIMT':'4','STRATA_PATTN_SM60':'1'}
