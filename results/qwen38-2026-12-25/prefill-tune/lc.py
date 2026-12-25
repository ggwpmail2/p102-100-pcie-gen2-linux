import sys,os,json,time,random,string,glob,subprocess,urllib.request
sys.path.insert(0,"/root/qwen38")
from pf import Mon,PORT
B="/root/qwen38"
fs=sorted(glob.glob("/root/dev/Strata-v0242/**/*.md",recursive=True)+glob.glob("/root/dev/Strata-v0242/terminal/**/*.py",recursive=True))
seen=set(); T=""
for f in fs:
    s=open(f,errors="ignore").read()
    if s[:300] in seen: continue
    seen.add(s[:300]); T+="\n\n### "+os.path.basename(f)+"\n"+s
    if len(T)>900000: break
def ask(msgs,mt):
    b={"model":"q","messages":msgs,"max_tokens":mt,"temperature":0,"stream":True,"stream_options":{"include_usage":True},"chat_template_kwargs":{"enable_thinking":False}}
    r=urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/chat/completions",json.dumps(b).encode(),{"Content-Type":"application/json","Authorization":"Bearer x"})
    t0=time.time(); t1=None; txt=""; u=None; tm=None
    with urllib.request.urlopen(r,timeout=1700) as h:
        for l in h:
            l=l.decode().strip()
            if not l.startswith("data: ") or l=="data: [DONE]": continue
            d=json.loads(l[6:]); u=d.get("usage") or u; tm=d.get("timings") or tm
            for c in d.get("choices",[]):
                x=c.get("delta",{}); x=(x.get("content") or "")+(x.get("reasoning_content") or "")
                if x: t1=t1 or time.time(); txt+=x
    t2=time.time(); n=u["completion_tokens"]; p=u["prompt_tokens"]; cc=(u.get("prompt_tokens_details") or {}).get("cached_tokens",0)
    return dict(p=p,cached=cc,n=n,ttft=round(t1-t0,2),pf=round((p-cc)/(t1-t0),1),tg=round((n-1)/max(1e-9,t2-t1),1)),txt
def go(name,sets,env,targets):
    c=json.load(open(B+"/tuned2.json")); a=c["args"]
    for k,v in sets.items():
        if v is None: 
            i=a.index(k); del a[i:i+2]
        elif k in a: a[a.index(k)+1]=v
        else: a+=[k]+([v] if v!="" else [])
    c["env"].update(env); c["log"]=f"{B}/logs3/{name}.log"
    if os.path.exists(c["log"]): os.remove(c["log"])
    p=f"{B}/logs3/{name}.json"; json.dump(c,open(p,"w"),indent=1)
    r=subprocess.run([B+"/srv.sh","start",p,f"{B}/logs3/{name}.out",str(PORT)],capture_output=True,text=True)
    if "READY" not in r.stdout: print(name,"FAIL",r.stdout[-700:],flush=True); return
    print("##",name,subprocess.run("nvidia-smi --query-gpu=memory.used --format=csv,noheader",shell=True,capture_output=True,text=True).stdout.split("\n")[:2],flush=True)
    ask([{"role":"user","content":"warm "+T[500000:520000]}],1)
    cpt=3.0
    for t in targets:
        code="".join(random.choices(string.ascii_uppercase,k=8)); L=int(t*cpt); d=T[:L]; m=L//3
        msg=code[::-1]+random.choice("abc")+"\n"+d[:m]+f"\nСекретный код: {code}.\n"+d[m:]+"\n\nНазови секретный код из текста, затем подробно, на 300 слов, перескажи по-русски, о чём этот текст."
        ms=[{"role":"user","content":msg}]
        try:
            with Mon() as M: r,x=ask(ms,300)
        except Exception as e: print(name,t,"ERR",repr(e)[:150],getattr(e,"read",lambda:b"")()[:200],flush=True); continue
        cpt=L/r["p"]
        print(name,json.dumps(r),"needle",code in x,M.rep(),flush=True)
        r,x=ask(ms+[{"role":"assistant","content":x},{"role":"user","content":"Перечисли пять главных тем текста, по два предложения на каждую."}],250)
        print(name,"  след. реплика",json.dumps(r),flush=True)
if __name__=="__main__":
    go("c131_int8",{"--max-context":"131072"},{},(8000,30000,60000,122000))
