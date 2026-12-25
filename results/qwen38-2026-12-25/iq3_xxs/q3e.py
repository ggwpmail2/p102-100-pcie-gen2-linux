from q3lib import *
import io,re,contextlib
c=json.load(open(B+"/q3base.json")); best=(0,None)
class T(io.StringIO):
    def write(s,x): sys.__stdout__.write(x); sys.__stdout__.flush(); return super().write(x)
def v(name,split,t):
    d=json.loads(json.dumps(c)); d["layer_split"]=split
    json.dump(d,open(f"{B}/q3v.json","w"),indent=1); cool(); f=T()
    with contextlib.redirect_stdout(f): mk("q3v.json")("q3_"+name,{"--prefill":"14336","--max-context":"262144"},{},t)
    m=re.search(r'"cached": 0,.*?"pf": ([\d.]+)',f.getvalue()); return float(m[1]) if m else 0
for s in ("23","25","27"):
    r=v("c262_s"+s,s,(60000,))
    if r>best[0]: best=(r,s)
print("BEST",best,flush=True)
if best[1]!="23": v("c262_full_s"+best[1],best[1],(235000,))
