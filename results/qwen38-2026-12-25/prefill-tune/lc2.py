import sys,subprocess,threading,time,os
sys.path.insert(0,"/root/qwen38")
import json,lc
def guard():
    while True:
        o=subprocess.run("nvidia-smi --query-gpu=temperature.gpu --format=csv,noheader",shell=True,capture_output=True,text=True).stdout.split()
        if any(int(x)>=93 for x in o if x.isdigit()):
            print("TEMP STOP",o,flush=True); subprocess.run([lc.B+"/srv.sh","stop"]); os._exit(1)
        time.sleep(2)
threading.Thread(target=guard,daemon=True).start()
def cool():
    for _ in range(60):
        t=int(subprocess.run("nvidia-smi -i 0 --query-gpu=temperature.gpu --format=csv,noheader",shell=True,capture_output=True,text=True).stdout)
        if t<=66: return
        time.sleep(2)
base=lc.B+"/tuned2.json"
lc.go("c131_kvram",{"--max-context":"131072","--kv-resident":"32768"},{},(8000,122000)); cool()
o=open(base).read(); c=json.loads(o); c["layer_split"]="23"
alt=lc.B+"/tuned2_s23.json"; json.dump(c,open(alt,"w"),indent=1)
src=open(lc.B+"/lc.py").read().replace('B+"/tuned2.json"','B+"/tuned2_s23.json"')
g={"__name__":"lcalt"}; exec(compile(src,"lcalt","exec"),g)
g["go"]("c131_s23",{"--max-context":"131072"},{},(8000,122000))
