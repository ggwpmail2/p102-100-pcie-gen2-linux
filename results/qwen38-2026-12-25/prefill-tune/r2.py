import sys; sys.path.insert(0,"/root/qwen38")
from pf import *
t={**TURBO,"STRATA_PREFILL_TIMING":"1"}
run("share_auto",{**t,"STRATA_PREFILL_CPU_SHARE_AUTO":"1"})
run("lm",{**t,"STRATA_PREFILL_LAYER_MAJOR":"1"},rm=("--prefill-pipe",))
run("lm_share",{**t,"STRATA_PREFILL_LAYER_MAJOR":"1","STRATA_PREFILL_CPU_SHARE_AUTO":"1"},rm=("--prefill-pipe",))
run("help",{**t,"STRATA_PREFILL_HELP":"1"},rm=("--prefill-pipe",))
