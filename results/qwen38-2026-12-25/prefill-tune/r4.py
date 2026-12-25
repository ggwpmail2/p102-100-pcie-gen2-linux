import sys; sys.path.insert(0,"/root/qwen38")
from pf import *
t={**TURBO,"STRATA_PREFILL_TIMING":"1"}; Z=(22000,66000,100000)
run("c16",t,{"--prefill":"auto:16384","--prefill-pipe":"8000"},sizes=Z)
run("help",{**t,"STRATA_PREFILL_HELP":"1"},rm=("--prefill-pipe",),sizes=(22000,))
run("lm",{**t,"STRATA_PREFILL_LAYER_MAJOR":"1"},rm=("--prefill-pipe",),sizes=(66000,100000))
run("c12",t,{"--prefill":"auto:12288","--prefill-pipe":"8000"},sizes=Z)
