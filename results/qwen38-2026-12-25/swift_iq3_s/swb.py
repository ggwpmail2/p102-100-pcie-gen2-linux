from q3lib import *
c=json.load(open(B+"/swbase.json"))
for s in sys.argv[1:]:
    d=json.loads(json.dumps(c)); d["layer_split"]=s; json.dump(d,open(B+"/swv.json","w"),indent=1); cool()
    t=time.time()
    try: mk("swv.json")("swb_s"+s,{"--max-context":"131072"},{},(44000,))
    except Exception as e: print(s,"ERR",repr(e)[:200],flush=True)
    print("DONE",s,round(time.time()-t),flush=True)
