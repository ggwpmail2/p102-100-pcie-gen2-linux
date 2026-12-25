from q3lib import *
c=json.load(open(B+"/q3base.json")); c["layer_split"]="25"
json.dump(c,open(f"{B}/q3v.json","w"),indent=1); cool()
mk("q3v.json")("q3_c131_s25",{"--prefill":"14336","--max-context":"131072"},{},(122000,))
