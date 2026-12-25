import sys; sys.path.insert(0,"/root/qwen38")
from pf import *
t={**TURBO,"STRATA_PREFILL_TIMING":"1"}; Z=(66000,100000)
P={"--prefill":"auto:10240","--prefill-pipe":"8000"}
run("c10_s27",t,P,cfg={"layer_split":"27"},sizes=Z)
run("c10_s27_gs",{**t,"STRATA_PF_GROUP_SCRATCH":"1","STRATA_PF_HC_REGION":"1"},P,cfg={"layer_split":"27"},sizes=Z)
run("lm",{**t,"STRATA_PREFILL_LAYER_MAJOR":"1"},rm=("--prefill-pipe",),sizes=Z)
run("help",{**t,"STRATA_PREFILL_HELP":"1"},rm=("--prefill-pipe",),sizes=(22000,))
