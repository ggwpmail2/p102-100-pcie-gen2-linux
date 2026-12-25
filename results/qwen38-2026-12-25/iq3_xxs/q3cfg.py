import json
B="/root/qwen38/"; M="/root/models-qwen38/"
c=json.loads(open(B+"tuned2.json").read()); a=c["args"]
def s(k,v): a[a.index(k)+1]=v
s("--pack",M+"packs/iq3_xxs")
s("--native",M+"IQ3_XXS/Qwen3.8-Flash-Next-GSQ-RCO-IQ3_XXS-00001-of-00002.gguf")
s("--ple-gguf",M+"IQ3_XXS/Qwen3.8-Flash-Next-GSQ-RCO-IQ3_XXS-00002-of-00002.gguf")
c["tokenizer"]=M+"packs/iq3_xxs/tokenizer"; c["model_name"]="qwen3.8-flash-next-iq3_xxs"; c["log"]=B+"server-q3.log"
json.dump(c,open(B+"q3base.json","w"),indent=1)
