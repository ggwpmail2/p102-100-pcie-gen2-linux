import subprocess,time
while subprocess.run(["pgrep","-f","python q3c.p[y]"],capture_output=True).stdout.strip(): time.sleep(2)
from q3lib import *
c=json.load(open(B+"/q3base.json")); c["layer_split"]="23"
json.dump(c,open(f"{B}/q3v.json","w"),indent=1); cool()
mk("q3v.json")("q3_c262_14k",{"--prefill":"14336","--max-context":"262144"},{},(20000,240000))
