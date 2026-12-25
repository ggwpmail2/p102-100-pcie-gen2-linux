from q3lib import *
c=json.load(open(B+"/q3base.json"))
def v(name,split,sets,t):
    d=json.loads(json.dumps(c)); d["layer_split"]=split
    json.dump(d,open(f"{B}/q3v.json","w"),indent=1); cool()
    try: mk("q3v.json")("q3_"+name,sets,{},t)
    except Exception as e: print(name,"ERR",repr(e)[:200],flush=True)
P="--prefill"; X="--max-context"
v("auto14k","auto",{P:"14336"},(8000,28000))
v("auto20k","auto",{P:"20480"},(28000,))
v("c131_14k","23",{P:"14336",X:"131072"},(28000,122000))
v("c131_20k","23",{P:"20480",X:"131072"},(122000,))
