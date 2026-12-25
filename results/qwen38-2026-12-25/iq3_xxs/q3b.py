from q3lib import *
c=json.load(open(B+"/q3base.json"))
def v(name,split=None,sets={},env={},t=(8000,28000)):
    d=json.loads(json.dumps(c))
    if split: d["layer_split"]=split
    json.dump(d,open(f"{B}/q3v.json","w"),indent=1); cool()
    mk("q3v.json")("q3_"+name,sets,env,t)
W=sys.argv[1:]
if "s23" in W: v("s23","23",{},{"STRATA_PREFILL_TIMING":"1"})
if "p14k" in W: v("p14k","23",{"--prefill":"14336"},{})
if "p8k" in W: v("p8k","23",{"--prefill":"8192"},{})
if "s22" in W: v("s22","22")
if "s24" in W: v("s24","24")
