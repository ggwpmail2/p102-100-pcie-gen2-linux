import sys,time,fcntl
sys.path.insert(0,"/root/qwen38")
f=open("/root/qwen38/bench.lock","a"); fcntl.flock(f,fcntl.LOCK_EX); f.close()
from pf import *
X={"exe":"/root/dev/Strata-v0242/build-flash-sm61/strata-lean"}
e={**TURBO,"STRATA_PREFILL_TIMING":"1","STRATA_PF_HC_REGION":"1","STRATA_PF_I8_LEAN":"3072"}
run("lean8k",e,rm=("--prefill-pipe",),cfg=X,sizes=(22000,66000,100000))
run("lean16k",e,{"--prefill":"auto:16384","--prefill-pipe":"8000"},cfg=X,sizes=(66000,100000))
