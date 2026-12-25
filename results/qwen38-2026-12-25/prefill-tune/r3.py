import sys; sys.path.insert(0,"/root/qwen38")
from pf import *
t={**TURBO,"STRATA_PREFILL_TIMING":"1"}
S={"STRATA_PREFILL_CPU_SHARE_MAX":"20480","STRATA_PREFILL_CPU_SHARE_NT":"64"}
run("nt64",{**t,**S})
run("nt32",{**t,**S,"STRATA_PREFILL_CPU_SHARE_NT":"32"})
run("lm_nt64",{**t,**S,"STRATA_PREFILL_LAYER_MAJOR":"1"},rm=("--prefill-pipe",))
