import sys,time,fcntl
sys.path.insert(0,"/root/qwen38")
f=open("/root/qwen38/bench.lock","a"); fcntl.flock(f,fcntl.LOCK_EX); f.close()
from pf import *
Z=(22000,66000); P={"--prefill":"auto:16384","--prefill-pipe":"8000"}
e={**TURBO,"STRATA_PREFILL_TIMING":"1","STRATA_PF_HC_REGION":"1","STRATA_PREFILL_ROUTED_STREAM":"1"}
run("L1_routed",e,P,sizes=Z)
e["STRATA_PREFILL_RING"]="128"; run("L2_ring128",e,P,sizes=Z)
e["STRATA_PF_R16"]="1"; run("L3_r16",e,P,sizes=Z)
run("L4_mmap",e,{**P,"--ple-io":"mmap"},sizes=Z)
