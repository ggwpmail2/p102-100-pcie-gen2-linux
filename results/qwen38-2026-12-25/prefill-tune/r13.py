import sys
sys.path.insert(0,"/root/qwen38")
from pf import *
X={"exe":"/root/dev/Strata-v0242/build-flash-sm61/strata-lean"}
e={**TURBO,"STRATA_PF_HC_REGION":"1","STRATA_PF_I8_LEAN":"3072"}
S=(7000,10500,14000,17500,22000)
for n,x in (("m_def",{}),("m_5000",{"STRATA_PREFILL_CPU_SHARE_MAX":"5000"}),("m_7000",{"STRATA_PREFILL_CPU_SHARE_MAX":"7000"})):
    run(n,{**e,**x},{"--prefill":"10240"},rm=("--prefill-pipe",),cfg=X,sizes=S+(() if n=="m_def" else (66000,)))
