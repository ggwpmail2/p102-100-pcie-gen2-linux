import sys; sys.path.insert(0,"/root/qwen38")
from pf import *
run("base_t",{"STRATA_PREFILL_TIMING":"1"},full=True)
run("turbo_t",{**TURBO,"STRATA_PREFILL_TIMING":"1"},full=True)
