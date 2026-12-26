import json
B="/root/qwen38/"; M="/root/models-qwen38/"
c=json.load(open(B+"q3base.json")); a=c["args"]
def s(k,v):
    if k in a: a[a.index(k)+1]=v
    else: a.extend([k,v])
N=M+"swift-IQ3_S/Swift-Qwen3.8-Flash-Next-GSQ-RCO-IQ3_S-0000%d-of-00002.gguf"
s("--pack",M+"packs/swift-iq3_s"); s("--native",N%1); s("--ple-gguf",N%1); s("--prefill","14336")
c["tokenizer"]=M+"packs/swift-iq3_s/tokenizer"; c["model_name"]="swift-1.5-flash-next-iq3_s"; c["layer_split"]="auto"
json.dump(c,open(B+"swbase.json","w"),indent=1)
