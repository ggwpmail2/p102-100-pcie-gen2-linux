import sys; sys.path.insert(0,"/root/qwen38")
from pf import *
t={**TURBO,"STRATA_PREFILL_TIMING":"1","STRATA_PF_HC_REGION":"1"}; Z=(22000,66000,100000)
L={**t,"STRATA_PREFILL_LAYER_MAJOR":"1"}
run("lm4_16k",{**L,"STRATA_PREFILL_LM_TOKENS":"16384"},{"--prefill":"4096","--vram-reserve-mib":"900"},rm=("--prefill-pipe",),sizes=Z)
run("lm2_16k",{**L,"STRATA_PREFILL_LM_TOKENS":"16384"},{"--prefill":"2048","--vram-reserve-mib":"900"},rm=("--prefill-pipe",),sizes=Z)
run("c11_s26",t,{"--prefill":"auto:16384","--prefill-pipe":"8000"},cfg={"layer_split":"26"},sizes=Z[1:])
