import sys,json,subprocess,urllib.request
sys.path.insert(0,"/root/qwen38")
from pf import *
X={"exe":"/root/dev/Strata-v0242/build-flash-sm61/strata-lean"}
b={**TURBO,"STRATA_PREFILL_TIMING":"1","STRATA_PF_HC_REGION":"1"}
e={**b,"STRATA_PF_I8_LEAN":"3072"}
Z=(22000,66000,100000)
def det(tag):
    out=[]
    for a,n in ((3000,40000),(50000,24000)):
        q={"model":"x","messages":[{"role":"user","content":T[a:a+n]+"\n\nСделай подробное резюме текста выше."}],"temperature":0,"max_tokens":220}
        r=urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/chat/completions",json.dumps(q).encode(),{"Content-Type":"application/json","Authorization":"Bearer x"})
        m=json.load(urllib.request.urlopen(r,timeout=300))["choices"][0]["message"]; out.append((m.get("reasoning_content") or "")+"|"+(m.get("content") or ""))
    json.dump(out,open(f"/root/qwen38/logs3/det_{tag}.json","w"),ensure_ascii=False)
t1={**e,"STRATA_PF_I8_LEAN":"1024","STRATA_PREFILL_CPU_SHARE":"0"}
run("p10k_t1k",t1,{"--prefill":"10240"},rm=("--prefill-pipe",),cfg=X,sizes=Z)
run("p12k_t1k",t1,{"--prefill":"12288"},rm=("--prefill-pipe",),cfg=X,sizes=Z)
run("p10240b",e,{"--prefill":"10240"},rm=("--prefill-pipe",),cfg=X,sizes=Z)
S="/root/qwen38/srv.sh"
for tag,en,cf in (("orig",b,None),("lean",e,X),("orig2",b,None)):
    run("det_"+tag,en,rm=("--prefill-pipe",),cfg=cf,sizes=())
    subprocess.run([S,"start",f"/root/qwen38/logs3/det_{tag}.json.cfg" if 0 else f"/root/qwen38/logs3/det_{tag}.json","/root/qwen38/logs3/det.out",str(PORT)],capture_output=True)
    det("out_"+tag)
D={t:json.load(open(f"/root/qwen38/logs3/det_out_{t}.json")) for t in ("orig","lean","orig2")}
def cp(a,b):
    n=0
    for x,y in zip(a,b):
        if x!=y: break
        n+=1
    return f"{n}/{len(a)}"
for i in (0,1): print("common prefix orig-orig2",cp(D["orig"][i],D["orig2"][i]),"orig-lean",cp(D["orig"][i],D["lean"][i]))
print(D["orig"][0][:350]); print("---"); print(D["lean"][0][:350])
