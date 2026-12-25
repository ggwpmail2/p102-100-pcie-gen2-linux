import sys
sys.path.insert(0,"/root/qwen38")
from pf import *
print("text",len(T),"ctx",[base["args"][i+1] for i,x in enumerate(base["args"]) if "context" in x],flush=True)
X={"exe":"/root/dev/Strata-v0242/build-flash-sm61/strata-lean"}
e={**TURBO,"STRATA_PF_HC_REGION":"1","STRATA_PF_I8_LEAN":"3072"}
S=(1700,1750,3500,3550,7000,7050,10500)
L=min(len(T)-21000,200000)
run("s_base",{},sizes=S+(L,))
run("s_3072",e,{"--prefill":"10240"},rm=("--prefill-pipe",),cfg=X,sizes=S+(L,))
run("s_1024",{**e,"STRATA_PF_I8_LEAN":"1024","STRATA_PREFILL_CPU_SHARE":"0"},{"--prefill":"10240"},rm=("--prefill-pipe",),cfg=X,sizes=S)
