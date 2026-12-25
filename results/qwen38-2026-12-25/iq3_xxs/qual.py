import sys,json,re,random,subprocess,time,urllib.request
name=sys.argv[1]; R=random.Random(7)
def ask(p,mt=700):
    b={"model":"q","messages":[{"role":"user","content":p}],"max_tokens":mt,"temperature":0,"chat_template_kwargs":{"enable_thinking":False}}
    r=urllib.request.Request("http://127.0.0.1:8095/v1/chat/completions",json.dumps(b).encode(),{"Content-Type":"application/json","Authorization":"Bearer x"})
    d=json.load(urllib.request.urlopen(r,timeout=300)); return d["choices"][0]["message"]["content"] or "",d["usage"]["completion_tokens"]
Q=[]
def num(p,a): Q.append(("math",p+" Реши по шагам, последней строкой напиши: Ответ: <число>.",lambda t,a=a:(re.findall(r"Ответ:\D{0,6}(-?\d[\d \u00a0]*)",t.replace("*","").replace("$",""))or["x"])[-1].replace(" ","").replace("\u00a0","")==str(a)))
for _ in range(4):
    a,b,c=R.randint(213,989),R.randint(213,989),R.randint(1000,9999); num(f"Вычисли {a} * {b} - {c}.",a*b-c)
for _ in range(3):
    n,k=R.randint(300,900),R.randint(7,19); num(f"Сколько натуральных чисел от 1 до {n} делятся на {k} или на 5, но не на оба сразу?",sum((x%k==0)!=(x%5==0) for x in range(1,n+1)))
for _ in range(3):
    a=[R.randint(2,40) for _ in range(9)]; num(f"Дан список: {a}. Найди сумму квадратов нечётных элементов списка.",sum(x*x for x in a if x%2))
num("Поезд выехал из А в 9:40 со скоростью 72 км/ч, второй выехал следом в 10:30 со скоростью 96 км/ч. Через сколько минут после выезда второй догонит первый?",150)
num("В магазине цену подняли на 25%, потом снизили на 20%, потом подняли на 10%. Исходная цена 2400 рублей. Какая итоговая цена?",2640)
num("Сколько различных перестановок букв в слове МОЛОКО?",120)
num("Какой остаток от деления 7^2026 на 13?",pow(7,2026,13))
num("Бак наполняют две трубы: первая за 12 часов, вторая за 18 часов, а слив опустошает полный бак за 36 часов. За сколько минут наполнится пустой бак, если открыть всё сразу?",540)
C=[("def merge(iv): объединяет пересекающиеся и касающиеся отрезки [a,b], возвращает отсортированный список списков","assert merge([[5,8],[1,3],[3,4],[10,11],[7,9]])==[[1,4],[5,9],[10,11]];assert merge([])==[]"),
("def roman(n): переводит целое 1..3999 в римскую запись","assert roman(1994)=='MCMXCIV';assert roman(3888)=='MMMDCCCLXXXVIII'"),
("def lis(a): длина наибольшей строго возрастающей подпоследовательности за O(n log n)","assert lis([10,9,2,5,3,7,101,18])==4;assert lis([2,2,2])==1;assert lis([])==0"),
("def calc(s): вычисляет выражение с + - * / скобками, унарным минусом и пробелами без eval, возвращает float","assert abs(calc('-(2+3)*4 - 6/ (1 - 4)')+18)<1e-9;assert abs(calc('2*-3+10')-4)<1e-9"),
("def parse_dur(s): строку вида '1d 2h30m15s' (любые части могут отсутствовать) переводит в секунды, при неверном формате ValueError","assert parse_dur('1d 2h30m15s')==95415;assert parse_dur('45m')==2700\ntry:\n  parse_dur('5x');raise SystemExit(1)\nexcept ValueError: pass"),
("class LRU: LRU(cap), get(k) возвращает значение или -1, put(k,v)","c=LRU(2);c.put(1,1);c.put(2,2);assert c.get(1)==1;c.put(3,3);assert c.get(2)==-1;c.put(1,9);c.put(4,4);assert c.get(3)==-1 and c.get(1)==9"),
("def topo(n, edges): топологическая сортировка вершин 0..n-1 по рёбрам (a,b) a->b, лексикографически минимальная; при цикле None","assert topo(4,[(3,1),(1,0),(2,0)])==[2,3,1,0];assert topo(2,[(0,1),(1,0)]) is None"),
("def wmatch(s,p): сопоставление строки с шаблоном, где ? любой символ, * любая последовательность","assert wmatch('adceb','*a*b');assert not wmatch('acdcb','a*c?b');assert wmatch('','*')")]
def code(t,ts):
    m=re.findall(r"```(?:python)?\n(.*?)```",t,re.S)
    if not m: return False
    try: return subprocess.run(["python3","-I","-c",m[0]+"\n"+ts],capture_output=True,timeout=8).returncode==0
    except subprocess.TimeoutExpired: return False
for d,ts in C: Q.append(("code","Напиши на Python 3 "+d+". Ответь одним блоком кода, без пояснений и примеров вызова.",lambda t,ts=ts:code(t,ts)))
F=["Напиши рассказ на 250 слов о смотрителе маяка зимой.","Объясни простыми словами, как работает тепловой насос, 250 слов.","Напиши деловое письмо поставщику о задержке партии плитки, 200 слов.","Объясни разницу между TCP и UDP для начинающего администратора, 250 слов."]
for f in F: Q.append(("ru",f,None))
t0=time.time(); sc={}; bad=[]; art=[0,0]; out=[]
for k,p,ch in Q:
    t,n=ask(p,1500 if k=="math" else 700); out.append({"k":k,"p":p,"t":t,"n":n})
    if ch:
        ok=ch(t); s=sc.setdefault(k,[0,0]); s[0]+=ok; s[1]+=1
        if not ok: bad.append((k,p[:60],t[-60:]))
    else:
        art[0]+=len(re.findall(r"[\u3040-\u30ff\u4e00-\u9fff\uac00-\ud7af]",t)); art[1]+=len(re.findall(r"[а-яё][a-z]|[a-z][а-яё]",t,re.I))
json.dump(out,open(f"/root/qwen38/qual_{name}.json","w"),ensure_ascii=False,indent=1)
print(name,sc,"CJK/склейки",art,f"{time.time()-t0:.0f}s"); [print("  miss",b) for b in bad]
