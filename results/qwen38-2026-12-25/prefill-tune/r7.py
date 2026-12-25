import sys; sys.path.insert(0,"/root/qwen38")
from pf import *
t={**TURBO,"STRATA_PREFILL_TIMING":"1","STRATA_PF_HC_REGION":"1"}
run("help45",{**t,"STRATA_PREFILL_HELP":"1","STRATA_PREFILL_HELP_FRAC":"0.45"},rm=("--prefill-pipe",),sizes=(22000,66000))
run("peer",t,{"--peer-device":"1"},rm=("--prefill-pipe","--pipeline-windows"),cfg={"layer_split":""},sizes=(22000,66000,100000))
