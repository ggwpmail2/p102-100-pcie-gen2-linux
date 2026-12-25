import sys,json,subprocess,threading,time,os
sys.path.insert(0,"/root/qwen38"); B="/root/qwen38"
def guard():
    while True:
        o=subprocess.run("nvidia-smi --query-gpu=temperature.gpu --format=csv,noheader",shell=True,capture_output=True,text=True).stdout.split()
        if any(int(x)>=93 for x in o if x.isdigit()):
            print("TEMP STOP",o,flush=True); subprocess.run([B+"/srv.sh","stop"]); os._exit(1)
        time.sleep(2)
threading.Thread(target=guard,daemon=True).start()
def cool(lim=68):
    for _ in range(40):
        if int(subprocess.run("nvidia-smi -i 0 --query-gpu=temperature.gpu --format=csv,noheader",shell=True,capture_output=True,text=True).stdout)<=lim: return
        time.sleep(2)
def mk(base,**kw):
    src=open(B+"/lc.py").read().replace('B+"/tuned2.json"','B+"/%s"'%base)
    g={"__name__":"lcalt"}; exec(compile(src,"lcalt","exec"),g); return g["go"]
